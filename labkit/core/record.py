"""The record of a run: write it, check it, and answer where a number comes from.

The contract is docs/design/path/record.md. A record is one folder
``<area>/runs/<run_id>/`` with these files:

- ``start.json``: start time, script, configuration, the run it replaces
- ``code.json``: commit of the repository; with ``uncommitted.patch`` and
  copies of untracked Python files under ``untracked/`` when the working tree
  differed from the commit
- ``inputs.json``: every input with its checksum and the run that wrote it
- ``warnings.jsonl``: one warning per line, only if there is one
- ``end.json``: end time, outputs with checksums, the reported numbers

``checksums.json`` is written last and holds one checksum for every other file
in the folder and one over these; a folder without it belongs to a run that
has not ended. A warning never stops a run. `RecordError` is raised only when
no true record can be written, `NumberRefused` when a number is asked for that
the record does not carry unchanged.

Not covered yet: code imported from a second repository, untracked files that
are not Python, a size limit for the copies, and the refusal of a second open
run of one script.
"""

import json
import os
import re
import secrets
import shutil
import subprocess
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from labkit.formats import digests, files, jsonl

RUNS = "runs"
CHECKSUMS = "checksums.json"
#: A path relative to the repository that lies in a run folder (an absolute path never matches).
_IN_RUN_FOLDER = re.compile(
    rf"^(?P<area>[^/].*)/{RUNS}/(?P<run_id>[^/]+)/(?P<file>.+)$"
)

WRITING_RUN_MISMATCH = "input differs from the output of the named run"
ENTERED_CHECKSUM_MISMATCH = "dataset differs from its entered checksum"


class RecordError(Exception):
    """No true record can be written; the run does not start or ends without a number."""


class NumberRefused(Exception):
    """A number is not handed out; the message names the check that failed."""


@dataclass(frozen=True)
class RunRef:
    """A run, named by its area (path relative to the repository) and its id."""

    area: str
    run_id: str


@dataclass(frozen=True)
class Input:
    """One input file as the script declares it.

    Args:
        path: The file to read.
        written_by: The run that wrote it, if the person names one. A file
            inside a run folder needs no name; the path says it.
        entered_sha256: The checksum the dataset was entered with, if any.
    """

    path: Path
    written_by: RunRef | None = None
    entered_sha256: str | None = None


@dataclass(frozen=True)
class Replaced:
    """The earlier run a run replaces, and a free note that says why."""

    run: RunRef
    note: str = ""


@dataclass(frozen=True)
class RecordedWarning:
    """An observation in a record: its kind, the thing it is about, the values, and when.

    `==` compares all four fields. Whether a later run still has the same
    observation is `same_observation`, which looks at kind and subject only.
    """

    kind: str
    about: str
    values: dict[str, Any]
    found: str

    def same_observation(self, other: "RecordedWarning") -> bool:
        """Same kind about the same thing; values and time may differ."""
        return (self.kind, self.about) == (other.kind, other.about)


@dataclass(frozen=True)
class InputAnswer:
    """One input as `ask_number` reports it.

    `state` is unchanged, differs or missing. At most one of `written_by` (the
    run's checksum for the file equals the input's) and `named_not_matching`
    (path or person named a run, and it does not) is set; both None means no
    run was named.
    """

    name: str
    path: str
    sha256: str
    state: str
    written_by: RunRef | None
    named_not_matching: RunRef | None


@dataclass(frozen=True)
class NumberAnswer:
    """A number with everything the record says about where it comes from."""

    name: str
    value: Any
    run: RunRef
    started: str
    finished: str
    commit: str
    tree_differed_from_commit: bool
    configuration: dict[str, Any]
    inputs: list[InputAnswer]
    warnings: list[RecordedWarning]
    replaced: Replaced | None = None
    #: The warnings of the replaced run, each with whether this run resolved it.
    replaced_warnings: list[tuple[RecordedWarning, bool]] = field(default_factory=list)


def sha256_of(path: Path) -> str:
    """The sha256 of a file's bytes, as full hex."""
    return digests.file_digest(path)


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _git(repo: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True
    )
    if done.returncode != 0:
        raise RecordError(
            f"git {' '.join(args)} failed in {repo}: {done.stderr.strip()}"
        )
    return done.stdout


def repository_of(path: Path) -> Path:
    """The root of the git repository that holds `path`. Raises RecordError outside one."""
    inside = path if path.is_dir() else path.parent
    return Path(_git(inside, "rev-parse", "--show-toplevel").strip())


def _write_json(path: Path, content: Any) -> None:
    """Write `content` as JSON, whole or not at all."""
    files.write_atomic(path, json.dumps(content, indent=2, sort_keys=True) + "\n")


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _recorded_path(repo: Path, path: Path) -> str:
    """`path` as the record names it: relative to the repository with links kept, so
    the record says where the script read; absolute for a file outside the repository."""
    relative = os.path.relpath(os.path.abspath(path), repo.resolve())
    return (
        os.path.abspath(path)
        if relative.startswith("..")
        else Path(relative).as_posix()
    )


def record_dir(repo: Path, run: RunRef) -> Path:
    """The folder that holds the record of `run`."""
    return repo / run.area / RUNS / run.run_id


def read_warnings(folder: Path) -> list[RecordedWarning]:
    """The warnings in a record folder, in the order they were found."""
    path = folder / "warnings.jsonl"
    if not path.exists():
        return []
    entries = jsonl.objects(path.read_text(encoding="utf-8"), str(path))
    return [RecordedWarning(**entry) for _, entry in entries]  # type: ignore[arg-type]  # objects() types a line as object


def _files_of(folder: Path) -> dict[str, str]:
    """Every file in a record folder except `checksums.json`, with its checksum."""
    return {
        path.relative_to(folder).as_posix(): sha256_of(path)
        for path in sorted(folder.rglob("*"))
        if path.is_file() and path.name != CHECKSUMS
    }


def _checksum_over(checksums: dict[str, str]) -> str:
    """One checksum over the checksums of a record's files."""
    return digests.digest(json.dumps(checksums, sort_keys=True).encode(), None)


def differing_files(folder: Path) -> list[str]:
    """The files of a finished record that are not what `checksums.json` holds.

    Every file in the folder is compared, also the copies under `untracked/`.
    A file that was changed, added or removed is named; `checksums.json` itself
    is named when its overall checksum does not fit its entries.
    """
    stored = _read_json(folder / CHECKSUMS)
    present = _files_of(folder)
    differing = sorted(
        name
        for name in set(stored["files"]) | set(present)
        if stored["files"].get(name) != present.get(name)
    )
    if stored["record"] != _checksum_over(stored["files"]):
        differing.append(CHECKSUMS)
    return differing


def recorded_checksum(repo: Path, run: RunRef, repo_relative_path: str) -> str | None:
    """The checksum `run` recorded for the file at this path: an output, or a file of its record.

    Returns None if the run has not ended or recorded no file at this path.
    """
    folder = record_dir(repo, run)
    if not (folder / CHECKSUMS).exists():
        return None
    for output in _read_json(folder / "end.json")["outputs"]:
        if output["path"] == repo_relative_path:
            return output["sha256"]
    inside = _IN_RUN_FOLDER.match(repo_relative_path)
    if inside and RunRef(inside["area"], inside["run_id"]) == run:
        return _read_json(folder / CHECKSUMS)["files"].get(inside["file"])
    return None


def _has_output_with_bytes(repo: Path, run: RunRef, sha256: str) -> bool:
    """Whether `run` has ended and recorded an output with this checksum, under any path."""
    folder = record_dir(repo, run)
    if not (folder / CHECKSUMS).exists():
        return False
    return any(
        output["sha256"] == sha256
        for output in _read_json(folder / "end.json")["outputs"]
    )


def writing_run_from_path(repo: Path, path: Path) -> RunRef | None:
    """The run in whose folder `path` lies, links followed; None for any other place."""
    inside = _IN_RUN_FOLDER.match(_recorded_path(repo, path.resolve()))
    return RunRef(inside["area"], inside["run_id"]) if inside else None


class OpenRun:
    """A run that has started. Made by `start_run`; `end` finishes its record."""

    def __init__(self, repo: Path, run: RunRef) -> None:
        self.repo = repo
        self.run = run
        self.folder = record_dir(repo, run)

    def _require_open(self) -> None:
        if (self.folder / CHECKSUMS).exists():
            raise RecordError(
                f"run {self.run.run_id} has ended; its record does not change"
            )

    def add_warning(self, kind: str, about: str, values: dict[str, Any]) -> None:
        """Add a warning to the record. The run goes on.

        Side effects:
            Appends one line to `warnings.jsonl`.
        Raises:
            RecordError: The run has ended.
        """
        self._require_open()
        entry = RecordedWarning(kind, about, values, _now())
        with (self.folder / "warnings.jsonl").open("a", encoding="utf-8") as lines:
            lines.write(json.dumps(asdict(entry), sort_keys=True) + "\n")

    def end(self, outputs: list[Path], numbers: dict[str, Any]) -> Path:
        """End the run: record outputs and numbers, then seal the record.

        Side effects:
            Writes `end.json` and `checksums.json`; after this the record is finished.
        Raises:
            RecordError: The run has ended already, or an output file does not
                exist. In the second case nothing is written: the run stays
                without an end and gives no number.
        """
        self._require_open()
        for output in outputs:
            if not output.is_file():
                raise RecordError(
                    f"output {output} does not exist; the run ends without a number"
                )
        output_entries = [
            {"path": _recorded_path(self.repo, output), "sha256": sha256_of(output)}
            for output in outputs
        ]
        _write_json(
            self.folder / "end.json",
            {"finished": _now(), "outputs": output_entries, "numbers": numbers},
        )
        files = _files_of(self.folder)
        _write_json(
            self.folder / CHECKSUMS, {"files": files, "record": _checksum_over(files)}
        )
        return self.folder


def _record_code(repo: Path, folder: Path) -> None:
    """Write `code.json`; if the tree differs from the commit, also the patch and the untracked Python files.

    Untracked files inside run folders are left out: they are copies earlier runs made.
    """
    patch = _git(repo, "diff", "HEAD")
    untracked_python = [
        name
        for name in _git(
            repo, "ls-files", "--others", "--exclude-standard"
        ).splitlines()
        if name.endswith(".py") and not _IN_RUN_FOLDER.match(name)
    ]
    if patch:
        (folder / "uncommitted.patch").write_text(patch, encoding="utf-8")
    copies = {}
    for name in untracked_python:
        target = folder / "untracked" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(repo / name, target)
        copies[name] = sha256_of(target)
    commit = _git(repo, "rev-parse", "HEAD").strip()
    _write_json(
        folder / "code.json",
        {"commit": commit, "patch": bool(patch), "untracked": copies},
    )


def _record_input(
    repo: Path, open_run: OpenRun, name: str, declared: Input
) -> dict[str, Any]:
    """One entry of `inputs.json`; adds a warning when a stated checksum or a named run does not hold.

    The run is named by the person, or else by the path if the file lies in a
    run folder. It is kept as `written_by` if that run recorded the input's
    checksum for the file where it lies (links followed), or, when the person
    named the run, for any of its outputs: a copy lies under another path.
    """
    if not declared.path.is_file():
        raise RecordError(
            f"input {name!r} does not exist: {declared.path}; the run does not start"
        )
    found = sha256_of(declared.path)
    if declared.entered_sha256 is not None and declared.entered_sha256 != found:
        open_run.add_warning(
            ENTERED_CHECKSUM_MISMATCH,
            name,
            {"entered": declared.entered_sha256, "found": found},
        )
    named_by_person = declared.written_by is not None
    named = (
        declared.written_by
        if named_by_person
        else writing_run_from_path(repo, declared.path)
    )
    written_by = None
    named_not_matching = None
    if named is not None:
        recorded_at_path = recorded_checksum(
            repo, named, _recorded_path(repo, declared.path.resolve())
        )
        if recorded_at_path == found or (
            named_by_person and _has_output_with_bytes(repo, named, found)
        ):
            written_by = asdict(named)
        else:
            named_not_matching = asdict(named)
            values = {
                "named": asdict(named),
                "recorded_at_this_path": recorded_at_path,
                "found": found,
            }
            open_run.add_warning(WRITING_RUN_MISMATCH, name, values)
    return {
        "path": _recorded_path(repo, declared.path),
        "sha256": found,
        "written_by": written_by,
        "named_not_matching": named_not_matching,
    }


def start_run(
    area: Path,
    script: Path,
    configuration: dict[str, Any],
    inputs: dict[str, Input],
    replaces: Replaced | None = None,
) -> OpenRun:
    """Start a run in `area` and write everything the record holds from the start.

    0 repository · 1 run folder · 2 start · 3 code · 4 inputs. A checksum that
    does not hold is a warning. If no true record can be written (a missing
    input file, a git failure), the run folder is removed again: the run did
    not start.

    Side effects:
        Creates `<area>/runs/<run_id>/` with `start.json`, `code.json`,
        `inputs.json`, and `warnings.jsonl` if a warning was found.
    Raises:
        RecordError: `area` lies in no git repository, or an input file is missing.
    """
    repo = repository_of(area)  # 0
    started = datetime.now(UTC)  # one clock for the run's id and its start
    run = RunRef(
        _recorded_path(repo, area),
        f"{started.strftime('%Y-%m-%dT%H-%M-%S')}_{secrets.token_hex(2)}",
    )
    open_run = OpenRun(repo, run)
    open_run.folder.mkdir(parents=True)  # 1
    try:
        start = {
            "started": started.isoformat(timespec="seconds"),
            "script": _recorded_path(repo, script),
            "configuration": configuration,
            "replaces": None
            if replaces is None
            else {"run": asdict(replaces.run), "note": replaces.note},
        }
        _write_json(open_run.folder / "start.json", start)  # 2
        _record_code(repo, open_run.folder)  # 3
        input_entries = {
            name: _record_input(repo, open_run, name, declared)
            for name, declared in inputs.items()
        }
        _write_json(open_run.folder / "inputs.json", input_entries)  # 4
    except RecordError:
        shutil.rmtree(open_run.folder)
        raise
    return open_run


def ask_number(repo: Path, run: RunRef, name: str) -> NumberAnswer:
    """Hand out the number `name` of `run` with where it comes from, or refuse.

    1 the record exists · 2 the run has ended · 3 the record is unchanged ·
    4 the number is in it · 5 every output file is unchanged. The number is
    read only after the record is known to be unchanged. Then the answer is
    read from the record; nothing is run again.

    Raises:
        NumberRefused: One of the five checks failed; the message names it.
    """
    folder = record_dir(repo, run)
    if not (folder / "start.json").exists():  # 1
        raise NumberRefused(f"no record of run {run.run_id} in {run.area}")
    if not (folder / CHECKSUMS).exists():  # 2
        raise NumberRefused(f"run {run.run_id} has not ended")
    try:
        differing = differing_files(folder)
    except (json.JSONDecodeError, KeyError) as exc:
        raise NumberRefused(
            f"{CHECKSUMS} of run {run.run_id} does not read: {exc!r}"
        ) from exc
    if differing:  # 3
        raise NumberRefused(
            f"the record of run {run.run_id} was changed after the run ended: {', '.join(differing)}"
        )
    end = _read_json(folder / "end.json")
    if name not in end["numbers"]:  # 4
        raise NumberRefused(f"run {run.run_id} reported no number {name!r}")
    for output in end["outputs"]:  # 5
        state = _state(repo, output)
        if state != "unchanged":
            raise NumberRefused(f"output {output['path']} of run {run.run_id}: {state}")

    start = _read_json(folder / "start.json")
    code = _read_json(folder / "code.json")
    inputs = [
        InputAnswer(
            name=key,
            path=entry["path"],
            sha256=entry["sha256"],
            state=_state(repo, entry),
            written_by=RunRef(**entry["written_by"]) if entry["written_by"] else None,
            named_not_matching=RunRef(**entry["named_not_matching"])
            if entry["named_not_matching"]
            else None,
        )
        for key, entry in _read_json(folder / "inputs.json").items()
    ]
    warnings = read_warnings(folder)
    replaced = None
    replaced_warnings: list[tuple[RecordedWarning, bool]] = []
    if start["replaces"] is not None:
        replaced = Replaced(
            RunRef(**start["replaces"]["run"]), start["replaces"]["note"]
        )
        # resolved: this run has no warning of the same kind about the same thing
        replaced_warnings = [
            (earlier, not any(earlier.same_observation(now) for now in warnings))
            for earlier in read_warnings(record_dir(repo, replaced.run))
        ]
    return NumberAnswer(
        name=name,
        value=end["numbers"][name],
        run=run,
        started=start["started"],
        finished=end["finished"],
        commit=code["commit"],
        tree_differed_from_commit=code["patch"] or bool(code["untracked"]),
        configuration=start["configuration"],
        inputs=inputs,
        warnings=warnings,
        replaced=replaced,
        replaced_warnings=replaced_warnings,
    )


def _state(repo: Path, entry: dict[str, Any]) -> str:
    """Whether a recorded file is unchanged, differs or is missing today."""
    path = repo / entry["path"]
    if not path.is_file():
        return "missing"
    return "unchanged" if sha256_of(path) == entry["sha256"] else "differs"


def _writer_line(entry: InputAnswer) -> str:
    if entry.written_by is not None:
        return f"written by {entry.written_by.area} / {entry.written_by.run_id}"
    if entry.named_not_matching is not None:
        named = entry.named_not_matching
        return f"named run {named.area} / {named.run_id} does not match"
    return "writing run not stated"


def render_answer(answer: NumberAnswer) -> str:
    """The answer as the lines a person reads."""
    changes = (
        ", with uncommitted changes (recorded)"
        if answer.tree_differed_from_commit
        else ""
    )
    lines = [
        f"{answer.name} = {answer.value}",
        f"  run       {answer.run.area} / {answer.run.run_id}   {answer.started} to {answer.finished}",
        f"  code      commit {answer.commit[:12]}{changes}",
        f"  config    {json.dumps(answer.configuration, sort_keys=True)}",
    ]
    for entry in answer.inputs:
        lines.append(
            f"  input     {entry.name}: {entry.path}  {entry.sha256[:16]}  {entry.state}; {_writer_line(entry)}"
        )
    for warning in answer.warnings:
        lines.append(
            f"  warning   {warning.kind}: {warning.about}  {json.dumps(warning.values, sort_keys=True)}"
        )
    if answer.replaced is not None:
        replaced = answer.replaced
        lines.append(
            f"  replaces  {replaced.run.area} / {replaced.run.run_id}: {replaced.note}"
        )
        for warning, resolved in answer.replaced_warnings:
            lines.append(
                f"            {'resolved' if resolved else 'still found'}: {warning.kind}: {warning.about}"
            )
    return "\n".join(lines)
