"""The record of a run: write it, check it, and answer where a number comes from.

The contract is docs/design/path/record.md. A record is one folder
``<area>/runs/<run_id>/`` with these files:

- ``start.json``: start time, script, configuration, the run it replaces, and
  the environment: Python, labkit, the machine, every installed package
- ``code.json``: commit of the repository; with ``uncommitted.patch`` and
  copies of untracked Python files under ``untracked/`` when the working tree
  differed from the commit
- ``inputs.json``: every input with its checksum and the run that wrote it
- ``warnings.jsonl``: one warning per line, only if there is one
- ``outputs/``: the files the script wrote; labkit hands the script this folder
- ``end.json``: end time and the reported numbers

``checksums.json`` is written last and holds one checksum for every other file
in the folder, the outputs included, and one over these; a folder without it
belongs to a run that has not ended. A warning never stops a run. `RecordError` is raised only when
no true record can be written, `NumberRefused` when a number is asked for that
the record does not carry unchanged.

Not covered yet: code imported from a second repository, untracked files that
are not Python, and a size limit for the copies.
"""

import json
import os
import platform
import re
import secrets
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from importlib import metadata
from pathlib import Path
from typing import Any

from labkit.formats import console, digests, files, jsonl

RUNS = "runs"
OUTPUTS = "outputs"
CHECKSUMS = "checksums.json"

#: What the folder of a run shows today (`record_state`), in the order it is tested.
GONE = "gone"
NOT_ENDED = "not ended"
CHANGED = "changed"
UNCHANGED = "unchanged"

#: Whether an input file has today the bytes it had at the start (`InputAnswer.state`).
SAME_BYTES = "same bytes"
DIFFERS = "differs"
MISSING = "missing"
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
class RecordState:
    """What the folder of a run shows today.

    `state` is GONE (no record), NOT_ENDED (no checksum file), CHANGED (a file
    is not what the checksum file holds, or that file does not read) or
    UNCHANGED. `reason` is the sentence for every state but UNCHANGED.
    """

    state: str
    reason: str = ""


@dataclass(frozen=True)
class InputAnswer:
    """One input as `ask_number` reports it.

    `state` compares the file's bytes today with those at the start: SAME_BYTES,
    DIFFERS or MISSING. At most one of `written_by` (the
    run's checksum for the file equals the input's) and `named_not_matching`
    (path or person named a run, and it does not) is set; both None means no
    run was named. `writer_state` is what the record of `written_by` shows
    today (GONE, NOT_ENDED, CHANGED or UNCHANGED), None without `written_by`.
    """

    name: str
    path: str
    sha256: str
    state: str
    written_by: RunRef | None
    named_not_matching: RunRef | None
    writer_state: str | None = None


@dataclass(frozen=True)
class EarlierWarning:
    """A warning of the replaced run, and whether the replacing run found it again."""

    warning: RecordedWarning
    found_again: bool


@dataclass(frozen=True)
class RunNaming:
    """A run whose record names another run, and as what.

    `role` is "replaces", "input <name>" (the record holds the run as writing
    run) or "input <name> (named, does not match)".
    """

    by: RunRef
    role: str


@dataclass(frozen=True)
class ListedRun:
    """One run as a list of an area's runs shows it.

    `state` is what the folder shows today (NOT_ENDED, CHANGED or UNCHANGED).
    `script` and `started` are None if the start file is missing; `numbers`
    holds the names of the reported numbers and is empty unless the record is
    unchanged, since only then are they handed out.
    """

    run: RunRef
    script: str | None
    started: str | None
    state: str
    warnings: int
    numbers: list[str]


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
    #: Python version, labkit version, machine name and installed packages at the start.
    environment: dict[str, Any]
    inputs: list[InputAnswer]
    warnings: list[RecordedWarning]
    replaced: Replaced | None = None
    #: What the record of the replaced run shows today; None without `replaced`.
    replaced_state: str | None = None
    #: The warnings of the replaced run. With `replaced_state` UNCHANGED one that
    #: was not found again is resolved; with NOT_ENDED they are not confirmed;
    #: with GONE or CHANGED the list is empty.
    replaced_warnings: list[EarlierWarning] = field(default_factory=list)


def sha256_of(path: Path) -> str:
    """The sha256 of a file's bytes, as full hex."""
    return digests.file_digest(path)


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="microseconds")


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


def path_in_repo(repo: Path, path: Path) -> str:
    """`path` as the record names it: relative to the repository with links kept, so
    the record says where the script read; absolute for a file outside the repository."""
    relative = os.path.relpath(os.path.abspath(path), repo.resolve())
    return (
        os.path.abspath(path)
        if relative.startswith("..")
        else Path(relative).as_posix()
    )


def record_dir(repo: Path, run: RunRef) -> Path:
    """The folder that holds the record of `run`.

    Raises:
        RecordError: The id is no plain folder name; a path such as `..` would
            name another folder than a run's.
    """
    if run.run_id in ("", ".", "..") or Path(run.run_id).name != run.run_id:
        raise RecordError(f"{run.run_id!r} is no run id")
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


def record_state(repo: Path, run: RunRef) -> RecordState:
    """What the folder of `run` shows today: gone, not ended, changed or unchanged.

    The one test behind asking for a number and behind what an answer says
    about a run another run names.
    """
    folder = record_dir(repo, run)
    if not folder.is_dir():
        return RecordState(GONE, f"no record of run {run.run_id} in {run.area}")
    if not (folder / CHECKSUMS).exists():
        return RecordState(NOT_ENDED, f"run {run.run_id} has not ended")
    try:
        differing = differing_files(folder)
    except (json.JSONDecodeError, KeyError, TypeError, AttributeError) as exc:
        # not JSON, or JSON of another shape than the checksum file has
        return RecordState(
            CHANGED, f"{CHECKSUMS} of run {run.run_id} does not read: {exc!r}"
        )
    if differing:
        return RecordState(
            CHANGED,
            f"the record of run {run.run_id} was changed after the run ended: {', '.join(differing)}",
        )
    return RecordState(UNCHANGED)


def recorded_checksum(repo: Path, run: RunRef, repo_relative_path: str) -> str | None:
    """The checksum `run` recorded for the file at this path in its folder.

    Returns None if the run has not ended, or the path lies outside its folder,
    or the run recorded no file there.
    """
    folder = record_dir(repo, run)
    if not (folder / CHECKSUMS).exists():
        return None
    inside = _IN_RUN_FOLDER.match(repo_relative_path)
    if inside and RunRef(inside["area"], inside["run_id"]) == run:
        return _read_json(folder / CHECKSUMS)["files"].get(inside["file"])
    return None


def _has_output_with_bytes(repo: Path, run: RunRef, sha256: str) -> bool:
    """Whether `run` has ended and recorded an output with this checksum, under any name."""
    folder = record_dir(repo, run)
    if not (folder / CHECKSUMS).exists():
        return False
    return any(
        name.startswith(f"{OUTPUTS}/") and recorded == sha256
        for name, recorded in _read_json(folder / CHECKSUMS)["files"].items()
    )


def writing_run_from_path(repo: Path, path: Path) -> RunRef | None:
    """The run in whose folder `path` lies, links followed; None for any other place."""
    inside = _IN_RUN_FOLDER.match(path_in_repo(repo, path.resolve()))
    return RunRef(inside["area"], inside["run_id"]) if inside else None


class OpenRun:
    """A run that has started. Made by `start_run`; `end` finishes its record.

    The script writes its output files into `outputs`, a folder of this run alone.
    """

    def __init__(self, repo: Path, run: RunRef) -> None:
        self.repo = repo
        self.run = run
        self.folder = record_dir(repo, run)
        self.outputs = self.folder / OUTPUTS
        self._before_end: list[Callable[[], None]] = []

    def require_open(self) -> None:
        """Raise RecordError if the run has ended: its record does not change."""
        if (self.folder / CHECKSUMS).exists():
            raise RecordError(
                f"run {self.run.run_id} has ended; its record does not change"
            )

    def before_end(self, step: Callable[[], None]) -> None:
        """Have `end` call `step` before it seals the record, in the order the steps were given.

        For what a part of the record writes last, such as what a model's
        server reports at the end. A step that raises RecordError refuses the
        end; the run stays open.
        """
        self._before_end.append(step)

    def add_warning(self, kind: str, about: str, values: dict[str, Any]) -> None:
        """Add a warning to the record. The run goes on.

        Side effects:
            Appends one line to `warnings.jsonl`.
        Raises:
            RecordError: The run has ended.
        """
        self.require_open()
        entry = RecordedWarning(kind, about, values, _now())
        with (self.folder / "warnings.jsonl").open("a", encoding="utf-8") as lines:
            lines.write(json.dumps(asdict(entry), sort_keys=True) + "\n")

    def end(self, numbers: dict[str, Any]) -> Path:
        """End the run: record the numbers, then seal the record with every file in its folder.

        The outputs are the files that lie in `outputs` now; the checksum file
        covers them like every other file of the record.

        Side effects:
            Writes `end.json` and `checksums.json`; after this the record is finished.
        Raises:
            RecordError: The run has ended already, or a step given to
                `before_end` refuses the end.
        """
        self.require_open()
        for step in self._before_end:
            step()
        _write_json(self.folder / "end.json", {"finished": _now(), "numbers": numbers})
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


def environment() -> dict[str, Any]:
    """The environment of this process: Python, labkit, the machine, every installed package.

    Recorded at the start of a run and checked against nothing: which version
    of a package a run had cannot be told later. The labkit version is None
    where labkit runs from a source tree that is not installed.
    """
    packages = {
        installed.metadata["Name"]: installed.version
        for installed in metadata.distributions()
        if installed.metadata["Name"] is not None
    }
    return {
        "python": platform.python_version(),
        "labkit": console.installed_version(),
        "machine": platform.node(),
        "packages": dict(sorted(packages.items())),
    }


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
            repo, named, path_in_repo(repo, declared.path.resolve())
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
        "path": path_in_repo(repo, declared.path),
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

    0 repository · 1 run folder with its folder for outputs · 2 start · 3 code · 4 inputs. A checksum that
    does not hold is a warning. If no true record can be written (a missing
    input file, a git failure), the run folder is removed again: the run did
    not start.

    Side effects:
        Creates `<area>/runs/<run_id>/` with `outputs/`, `start.json`, `code.json`,
        `inputs.json`, and `warnings.jsonl` if a warning was found.
    Raises:
        RecordError: `area` lies in no git repository, or an input file is missing.
    """
    repo = repository_of(area)  # 0
    started = datetime.now(UTC)  # one clock for the run's id and its start
    run = RunRef(
        path_in_repo(repo, area),
        f"{started.strftime('%Y-%m-%dT%H-%M-%S')}_{secrets.token_hex(2)}",
    )
    open_run = OpenRun(repo, run)
    open_run.outputs.mkdir(parents=True)  # 1
    try:
        start = {
            "started": started.isoformat(timespec="microseconds"),
            "script": path_in_repo(repo, script),
            "configuration": configuration,
            "environment": environment(),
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

    1 the record exists · 2 the run has ended · 3 the record is unchanged, its
    outputs included (`record_state`) · 4 the number is in it. The number is
    read only after the record is known to be unchanged. Then the answer is
    read from the record; nothing is run again. What the answer says about the
    writing run of an input and about the replaced run follows what their
    records show today (docs/design/path/record.md, section 6).

    Raises:
        NumberRefused: One of the four checks failed; the message names it.
    """
    folder = record_dir(repo, run)
    shown = record_state(repo, run)
    if shown.state != UNCHANGED:  # 1 to 3
        raise NumberRefused(shown.reason)
    end = _read_json(folder / "end.json")
    if name not in end["numbers"]:  # 4
        raise NumberRefused(f"run {run.run_id} reported no number {name!r}")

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
            writer_state=record_state(repo, RunRef(**entry["written_by"])).state
            if entry["written_by"]
            else None,
        )
        for key, entry in _read_json(folder / "inputs.json").items()
    ]
    warnings = read_warnings(folder)
    replaced = None
    replaced_state = None
    replaced_warnings: list[EarlierWarning] = []
    if start["replaces"] is not None:
        replaced = Replaced(
            RunRef(**start["replaces"]["run"]), start["replaces"]["note"]
        )
        replaced_state = record_state(repo, replaced.run).state
        # a record that is gone or was changed gives no warnings
        if replaced_state in (UNCHANGED, NOT_ENDED):
            replaced_warnings = [
                EarlierWarning(
                    earlier, any(earlier.same_observation(now) for now in warnings)
                )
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
        environment=start["environment"],
        inputs=inputs,
        warnings=warnings,
        replaced=replaced,
        replaced_state=replaced_state,
        replaced_warnings=replaced_warnings,
    )


def _state(repo: Path, entry: dict[str, Any]) -> str:
    """Whether a recorded input file has its recorded bytes today, differs or is missing."""
    path = repo / entry["path"]
    if not path.is_file():
        return MISSING
    return SAME_BYTES if sha256_of(path) == entry["sha256"] else DIFFERS


#: What a line says about a named run whose record is not there unchanged.
_RECORD_TODAY = {
    GONE: "its record is gone",
    NOT_ENDED: "it has not ended",
    CHANGED: "its record was changed after its end",
}


def _record_today(state: str | None) -> str:
    """The words for the state of a named run's record. Raises ValueError without a state."""
    if state is None:
        raise ValueError("a run is named and the state of its record is not set")
    return _RECORD_TODAY[state]


def _writer_line(entry: InputAnswer) -> str:
    if entry.written_by is not None:
        written = f"written by {entry.written_by.area} / {entry.written_by.run_id}"
        if entry.writer_state == UNCHANGED:
            return written
        return f"{written}; {_record_today(entry.writer_state)}"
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
        f"  machine   {answer.environment['machine']}, Python {answer.environment['python']}, "
        f"labkit {answer.environment['labkit'] or 'not installed'}, {len(answer.environment['packages'])} packages",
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
        if answer.replaced_state != UNCHANGED:
            lines.append(f"            {_record_today(answer.replaced_state)}")
        for earlier in answer.replaced_warnings:
            lines.append(
                f"            {_earlier_warning_label(answer.replaced_state, earlier)}: "
                f"{earlier.warning.kind}: {earlier.warning.about}"
            )
    return "\n".join(lines)


def _earlier_warning_label(replaced_state: str | None, earlier: EarlierWarning) -> str:
    """Resolved or still found for a confirmed earlier run; not confirmed for one that never ended."""
    if replaced_state == UNCHANGED:
        return "still found" if earlier.found_again else "resolved"
    return (
        "not confirmed, found again"
        if earlier.found_again
        else "not confirmed, not found again"
    )


def all_runs(repo: Path) -> list[RunRef]:
    """Every run that has a folder in the repository, sorted by area and id.

    A view built from the folders `<area>/runs/<run_id>/`; hidden folders and
    the inside of a run folder are not searched.
    """
    found = []
    for current, folders, _ in os.walk(repo):
        folders[:] = [name for name in folders if not name.startswith(".")]
        if RUNS in folders:
            folders.remove(RUNS)
            area = path_in_repo(repo, Path(current))
            found.extend(
                RunRef(area, child.name)
                for child in (Path(current) / RUNS).iterdir()
                if child.is_dir()
            )
    return sorted(found, key=lambda run: (run.area, run.run_id))


def listed_runs(repo: Path, area: Path) -> list[ListedRun]:
    """The runs of `area`, each with what its folder shows today, the newest id first.

    A start file that is missing or does not read gives no script and no start;
    the run is listed all the same, so that a damaged folder can be seen. The
    warnings are counted as lines, not read.
    """
    area_name = path_in_repo(repo, area)
    summaries = []
    for run in all_runs(repo):
        if run.area != area_name:
            continue
        folder = record_dir(repo, run)
        state = record_state(repo, run).state
        try:
            start = _read_json(folder / "start.json")
            script, started = start["script"], start["started"]
        except (OSError, json.JSONDecodeError, KeyError, TypeError):
            script, started = None, None
        warnings_file = folder / "warnings.jsonl"
        warnings = (
            sum(
                1
                for line in warnings_file.read_text(encoding="utf-8").splitlines()
                if line.strip()
            )
            if warnings_file.exists()
            else 0
        )
        numbers = (
            sorted(_read_json(folder / "end.json")["numbers"])
            if state == UNCHANGED
            else []
        )
        summaries.append(
            ListedRun(
                run,
                script,
                started,
                state,
                warnings,
                numbers,
            )
        )
    return sorted(summaries, key=lambda summary: summary.run.run_id, reverse=True)


def runs_naming(repo: Path, run: RunRef) -> list[RunNaming]:
    """The runs whose records name `run`: as the run they replace or for an input.

    Read before a run folder is deleted. After it the answer of a run that
    replaces `run`, or holds it as writing run of an input, says that the record
    of `run` is gone; an input that named `run` without matching reads as before.
    A run folder without start or inputs, left by a start that was cut off,
    names nothing.

    Raises:
        RecordError: The start or the inputs of some run do not read; which
            runs name `run` is then not known.
    """
    target = asdict(run)
    naming = []
    for other in all_runs(repo):
        try:
            naming.extend(_naming_of(record_dir(repo, other), other, target))
        except (json.JSONDecodeError, KeyError, TypeError, AttributeError) as exc:
            raise RecordError(
                f"start or inputs of run {other.run_id} in {other.area} do not read: {exc!r}"
            ) from exc
    return naming


def _naming_of(folder: Path, other: RunRef, target: dict[str, str]) -> list[RunNaming]:
    """How the record in `folder`, of the run `other`, names the run `target`."""
    naming = []
    if not (folder / "start.json").exists():
        return naming
    replaces = _read_json(folder / "start.json")["replaces"]
    if replaces is not None and replaces["run"] == target:
        naming.append(RunNaming(other, "replaces"))
    if not (folder / "inputs.json").exists():
        return naming
    for name, entry in _read_json(folder / "inputs.json").items():
        if entry["written_by"] == target:
            naming.append(RunNaming(other, f"input {name}"))
        if entry["named_not_matching"] == target:
            naming.append(RunNaming(other, f"input {name} (named, does not match)"))
    return naming


def delete_run(repo: Path, run: RunRef) -> None:
    """Delete the folder of `run` as a whole, outputs included. No other record changes.

    Side effects:
        Removes `<area>/runs/<run_id>/`.
    Raises:
        RecordError: There is no such folder.
    """
    folder = record_dir(repo, run)
    if not folder.is_dir():
        raise RecordError(f"no record of run {run.run_id} in {run.area}")
    shutil.rmtree(folder)


def newest_finished_run(repo: Path, area: Path, script: Path) -> RunRef | None:
    """The run of `script` in `area` that started last among those that have ended, or None.

    Ended means the checksum file is there; whether the record is unchanged is
    told when the run is used (`record_state`). The start is recorded to the
    microsecond; two runs with the same start are ordered by their ids. The caller names the returned
    run or a file in its folder as an input, so the record holds which run was
    chosen.
    """
    area_name = path_in_repo(repo, area)
    script_name = path_in_repo(repo, script)
    ended: list[tuple[datetime, str]] = []
    for run in all_runs(repo):
        folder = record_dir(repo, run)
        if run.area != area_name or not (folder / CHECKSUMS).exists():
            continue
        start = _read_json(folder / "start.json")
        if start["script"] == script_name:
            ended.append((datetime.fromisoformat(start["started"]), run.run_id))
    return RunRef(area_name, max(ended)[1]) if ended else None
