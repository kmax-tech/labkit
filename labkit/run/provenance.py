"""provenance — what a run records about where it came from.

The git state at start and end, the environment and its lock (pins, VCS
refs, drift between the lock and what is installed), the models resolved,
the data files described (path, digest, rows, ids) with the leakage check
across splits and control roles, and the script and untracked sources
snapshotted into the run directory. `runlog.Run` calls these when it
creates a run; they read the repo and the files and write only into the
run directory they are handed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import importlib.metadata
import json
import re
import sys
from pathlib import Path
from typing import cast

from labkit.formats.repo import SKIP_DIRS_AND_OUTPUT
from labkit.formats import requirements
from labkit.formats import console, jsonl, repo
from labkit.formats.files import write_atomic_bytes
from labkit.formats.gate import with_way_out
from labkit.formats.digests import DIGEST_CHARS, file_digest, tree_digest
from labkit.formats.tree_changes import TreeChanges, read_tree_changes
from labkit.formats.runs import (
    DIRTY_MARK,
    LEAKAGE_CHECK_KEY,
    RESERVED_DATA_KEYS,
    NO_GIT,
    RECORD_SHA_CHARS,
    recorded_path,
    script_copy_path,
    script_digest,
    NO_SCRIPT,
    untracked_copy_path,
)


SPLIT_KEYS = ("train", "dev", "test")


#: Roles for the leakage check beyond splits: a control set — anchors,
#: gates, placebos — must share no id with the measured set, or the gate and the measured arm hold the same
#: data point. Matched on the first `_`/`-` segment of the data key.
CONTROL_ROLES = (
    "anchor",
    "anchors",
    "gate",
    "gates",
    "placebo",
    "placebos",
    "control",
    "controls",
    "calibration",
)


MEASURED_ROLES = (
    *SPLIT_KEYS,
    "items",
    "measured",
    "cases",
    "prepared",
    "pairs",
    "pool",
)


def git_state(cwd: Path, untracked: bool = True) -> str:
    """HEAD's short commit, `+dirty` when the tree differs from it outside
    the run records; `no-git` outside a repository and before the first
    commit. Reads git (`read_tree_changes`); `marked_commit` alone
    decides the mark, here and for a run's start (`record_provenance`,
    which keeps the tree it read). Raises GitError when git fails."""
    rev = repo.head_sha(cwd, short=True)
    tree = read_tree_changes(cwd) if rev else None
    return marked_commit(rev, tree, untracked=untracked)


def marked_commit(rev: str, changes: TreeChanges | None, *, untracked: bool) -> str:
    """REV, HEAD's short commit, with `+dirty` when CHANGES — the tree's
    differences from it, None without a commit — names one outside the
    run records; `no-git` for an empty REV.

    A run record never sets the mark (`tree_changes.is_run_record_path`):
    the folder an earlier run left uncommitted, or a tracked record the
    working tree lacks, says nothing about the code, and a mark every run
    of a series carries would say nothing either.

    `untracked=True` (the state at start) counts untracked files too: a
    file git does not know may have been run. `untracked=False` (the state
    at the end) counts tracked files only — what the run wrote beside its
    record (`output/`) is untracked until committed and is not drift."""
    if not rev or changes is None:
        return NO_GIT
    return f"{rev}{DIRTY_MARK if changes.differs(untracked=untracked) else ''}"


def parse_lock(lock: Path) -> dict[str, str | None]:
    """requirements.lock -> {package: version}. None = pinned without a version.

    URL pins (`name @ https://...`, e.g. spaCy models) carry no `==` version;
    they count as pinned-any rather than as drift. Git pins with an explicit
    ref are the exception: `parse_vcs_pins` reads them and `lock_drift`
    compares them by commit.
    """
    out: dict[str, str | None] = {}
    for raw in lock.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        name = requirements.requirement_name(line)  # the one grammar of a pin line
        if name is None:
            continue
        if _EDITABLE_PIN.match(line) or "==" not in line:
            out[name] = None  # a VCS, editable or URL pin: no version to compare
        else:
            out[name] = line.partition("==")[2].strip()
    return out


# A VCS pin names a ref, not a version — `labkit @ git+file:///...@v0.14.0`.
# The version comparison in `lock_drift` cannot see it, and counting it as
# pinned-any would hide exactly the package that changes most often.
_VCS_PIN = requirements.VCS_REQUIREMENT


# An editable install freezes as `-e git+<url>@<commit>#egg=<name>`: pip
# reads the commit from the source checkout. Unread, it would count as
# "installed but not in the lock" — a lock written by `pip freeze` seconds
# earlier in the same venv would report drift on every run.
_EDITABLE_PIN = requirements.EDITABLE_REQUIREMENT


_HEX_REF = re.compile(r"^[0-9a-f]{7,40}$")


def parse_vcs_pins(lock: Path) -> dict[str, tuple[str, str]]:
    """Git pins that carry an explicit ref: {package: (url, ref)}."""
    out: dict[str, tuple[str, str]] = {}
    for raw in lock.read_text(encoding="utf-8").splitlines():
        m = _VCS_PIN.match(raw.strip()) or _EDITABLE_PIN.match(raw.strip())
        if m and m.group("ref"):
            out[requirements.pip_name(m.group("name"))] = (
                m.group("url"),
                m.group("ref"),
            )
    return out


def resolve_ref(url: str, ref: str) -> str | None:
    """The commit a lock ref points at — None when unknowable offline.

    A hex ref is its own answer. A tag/branch on a file:// URL is resolved
    against the local repo; an unresolvable ref returns "" — a lock that
    names a ref which does not exist is uninstallable, and that IS drift.
    Remote URLs are not fetched: a check that needs the network
    would fire on every offline run, and a check that always fires is a
    check nobody reads.
    """
    if _HEX_REF.match(ref.lower()):
        return ref.lower()
    local = repo.file_url_path(url)
    if local is not None:
        return (repo.commit_of(local, ref) or "").lower()
    return None


def _direct_url_commit(dist: importlib.metadata.Distribution) -> str | None:
    """The commit the installed code stands at, if knowable.

    A VCS install: the commit pip recorded (direct_url.json). An editable
    install from a local checkout: that checkout's HEAD now — its code is the
    working tree, so the install-time commit says nothing. Uncommitted edits
    in that checkout are not seen.
    """
    try:
        raw = dist.read_text("direct_url.json")
        info = json.loads(raw) if raw else None
    except (AttributeError, TypeError, ValueError, OSError):
        return None
    if not isinstance(info, dict):
        return None
    vcs = info.get("vcs_info")
    if isinstance(vcs, dict) and isinstance(vcs.get("commit_id"), str):
        return vcs["commit_id"].lower()
    url = info.get("url")
    editable = isinstance(info.get("dir_info"), dict) and info["dir_info"].get(
        "editable"
    )
    local = repo.file_url_path(url) if editable and isinstance(url, str) else None
    if local is not None:
        return checkout_head(local)
    return None


def checkout_head(path: Path) -> str | None:
    """HEAD of the git checkout at `path`; None when it is none."""
    try:
        sha = repo.head_sha(path)
    except repo.GitError:
        return None
    return sha.lower() or None


def vcs_mismatch(url: str, ref: str, installed_commit: str | None) -> bool:
    """Does the installed commit disagree with the lock's git ref?"""
    want = resolve_ref(url, ref)
    if want is None:
        return False  # remote tag/branch: unverifiable offline, pinned-any
    if not want:
        return True  # ref does not resolve locally: lock is uninstallable
    if not installed_commit:
        return True  # pinned to a commit, installed from something else
    return not (installed_commit.startswith(want) or want.startswith(installed_commit))


# `pip freeze` omits its own bootstrapping packages, so they are never in the
# lock. Counting them would make drift permanently >= 1 — and a check that
# always fires is a check nobody reads. The exclusion must apply to BOTH sides:
# some pip versions do write setuptools into the freeze, and filtering it only
# out of the installed set would report it as "pinned but missing" forever.
FREEZE_OMITS = {"pip", "setuptools", "wheel", "distribute", "pkg-resources"}


def lock_drift(lock: Path) -> int:
    """How many installed packages disagree with the lock?

    "Re-freeze after every install" is a rule that gets violated SILENTLY: the
    lock falls behind, and every run keeps recording a hash that describes an
    environment which does not exist. A rule that fails without a sound has to
    become a check. Git pins are compared by commit (direct_url.json vs the
    lock's ref), not skipped as pinned-any.
    """
    from importlib.metadata import distributions

    pinned = {n: v for n, v in parse_lock(lock).items() if n not in FREEZE_OMITS}
    vcs = {n: uv for n, uv in parse_vcs_pins(lock).items() if n not in FREEZE_OMITS}
    installed: dict[str, str] = {}
    vcs_commit: dict[str, str | None] = {}
    for dist in distributions():
        name = requirements.pip_name(dist.metadata["Name"] or "")
        if name and name not in FREEZE_OMITS:
            installed[name] = dist.version
            if name in vcs:
                vcs_commit[name] = _direct_url_commit(dist)
    drift = sum(
        1
        for n, v in installed.items()
        if n not in pinned or (pinned[n] is not None and pinned[n] != v)
    )
    drift += sum(1 for n in pinned if n not in installed)
    drift += sum(
        1
        for n, (url, ref) in vcs.items()
        if n in installed and vcs_mismatch(url, ref, vcs_commit.get(n))
    )
    return drift


def env_state(cwd: Path) -> str:
    """Interpreter + fingerprint of the nearest requirements.lock, plus drift.

    Ties a run to an *environment*, not just a Python version: a changed lock
    changes the hash, so runs from different environments stay distinguishable
    in the run index. The lock is searched from CWD upwards to the root of
    its git repository (`requirements.requirements_files`; outside a
    repository to the filesystem root): a lock above the repository is not
    the repository's. Records "unpinned" when no lock is found — visible,
    not silent.

    `drift:n` says how far the live environment has moved away from the lock.
    Only `drift:0` makes the hash a truthful description of what ran.
    """
    # NEVER .resolve() sys.executable: a venv's python is a symlink to the
    # base interpreter, so resolving it erases the very identity this field
    # records — every venv on the same pyenv base would look identical.
    # Use sys.prefix if you need to *test* for a venv.
    exe = sys.executable
    lock_name = requirements.REQUIREMENTS_LOCK
    lock = next(requirements.requirements_files(cwd.resolve(), (lock_name,)), None)
    if lock is not None:
        h = file_digest(lock)[:DIGEST_CHARS]
        try:
            drift = lock_drift(lock)
        except Exception:  # never let bookkeeping break a run
            return f"{exe} | {lock_name}:{h} | drift:unknown"
        if drift:
            console.progress(
                "runlog",
                f"WARNING — {drift} package(s) deviate from "
                f"{lock_name}. `pip freeze > {lock_name}`, "
                f"or this run's lock hash describes an environment "
                f"that does not exist.",
            )
        return f"{exe} | {lock_name}:{h} | drift:{drift}"
    console.progress(
        "runlog",
        f"WARNING — no {lock_name} found; env recorded as "
        f"'unpinned'. `pip freeze > {lock_name}` to pin, or this run "
        "cannot claim the environment it ran in.",
    )
    return f"{exe} | unpinned"


def resolve_models(config: dict) -> dict:
    """Alias -> resolved backend spec, for every model-naming config key.

    The alias is a pointer, the config must carry what it pointed to: a
    config holding only "model": "sonnet" leaves which weights answered to
    models.toml at the run's commit. Keys considered: "model"
    and *_model, string values only. Best-effort: a failed resolution is
    recorded as a string, never raised — bookkeeping must not break a run.
    """
    out: dict[str, object] = {}
    for key, val in config.items():
        if (key == "model" or key.endswith("_model")) and isinstance(val, str):
            try:
                from labkit.run import llm

                out[val] = llm.resolve(val)
            except Exception as e:
                out[val] = f"unresolved: {e}"
    return out


#: a directory part that holds what the interpreter writes, never data
BYTECODE_DIR = "__pycache__"


def visible_files(directory: Path, *, nested: bool = True) -> list[Path]:
    """Every regular file below `directory` that no hidden path component
    hides and that is not the interpreter's bytecode (a `__pycache__` part) —
    the files a directory source's digest and row count cover
    (`source_digest`, `_data_rows`), and so the ones finalize holds to git.
    A `.DS_Store` would move a mean by a whole document; a run that imports
    modules shipped in its source writes `.pyc` there, and its digest would
    never match the registered one. With NESTED false only the files of
    `directory` itself, none of a directory below it: what the quick
    skeleton counts (`visible`), which registers nested directories as not
    counted. Sorted by path."""
    entries = directory.rglob("*") if nested else directory.iterdir()
    return sorted(
        p
        for p in entries
        if p.is_file()
        and not any(
            part.startswith(".") or part == BYTECODE_DIR
            for part in p.relative_to(directory).parts
        )
    )


def source_digest(path: Path) -> str:
    """Read PATH and return its source digest without changing any files.

    A file uses `digests.file_digest`. A directory uses a full tree digest
    of each visible file's relative path and content; hidden path components
    are excluded. Adding, removing, renaming or editing a visible file changes
    the digest. Filesystem errors propagate to the caller.
    """
    if path.is_dir():
        return tree_digest(
            (
                (f.relative_to(path).as_posix(), f.read_bytes())
                for f in visible_files(path)
            ),
            chars=None,
        )
    return file_digest(path)


def _data_rows(path: Path) -> int:
    """Count non-empty lines, excluding the ``_meta`` header in .jsonl files;
    for a directory, its visible files.
    """
    if path.is_dir():
        return len(visible_files(path))
    count = 0
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            if path.suffix == ".jsonl":
                try:
                    # streamed: a count that must not refuse a file the
                    # leakage check (`_ids`) will name; home: jsonl.objects
                    if jsonl.is_meta(json.loads(line)):
                        continue
                except (json.JSONDecodeError, TypeError):
                    pass
            count += 1
    return count


def _ids(path: Path) -> set | None:
    """Row ids of a .jsonl file, or None if they can't be read.

    None means "not checkable", never "no overlap" — the caller records the
    reason so a skipped leakage check stays visible.  The ``_meta`` header
    written by write_dataset() is not a data row and is skipped — without it,
    every standard-generated dataset would bail out on a missing "id" key and
    the leakage check would be silently skipped for exactly the files it is
    meant to protect.
    """
    if path.suffix != ".jsonl":
        return None
    ids = set()
    # a line that is not JSON names file and line, through the one reader
    for _, row in jsonl.objects(path.read_text(encoding="utf-8"), str(path)):
        if jsonl.is_meta(row):
            continue
        if not isinstance(row, dict) or "id" not in row:
            return None
        ids.add(row["id"])
    return ids


@dataclass(frozen=True)
class BinaryInput:
    """A declared binary artifact whose bytes carry provenance, not dataset rows.

    Pass this wrapper as a value of runlog's ``data`` mapping for model
    weights or other binary dependencies. PATH may also be a directory;
    its digest covers the visible files under it, as ``source_digest``
    specifies. Metadata records path and digest with ``rows=None``. The
    artifact is excluded from text decoding and row-id leakage checks;
    ordinary dataset paths keep both checks.
    """

    path: Path


@dataclass(frozen=True)
class RunOutput:
    """An input file the script names as the output of one run of its area.

    Pass it as a value of runlog's ``data`` mapping
    (``runlog.RunOutput(path, run=RUN_ID)``; for a binary file
    ``runlog.RunOutput(provenance.BinaryInput(path), run=RUN_ID)``). It
    states the file's origin and nothing about its handling: FILE is read
    exactly as it would be without the wrapper. At start, RUN must be a
    completed run of the area whose outputs.json holds that file with the
    file's present digest (`input_origins.decide_origin`), else the run is
    refused. A chosen origin means chosen by the script, not confirmed by an
    auditor. Not `derived_from`, which re-reads a parent's rows.
    """

    file: str | Path | BinaryInput
    run: str = field(kw_only=True)


@dataclass(frozen=True)
class DeclaredInput:
    """One `data=` value taken apart: which file, how it is read, and the
    origin run the script chose for it (`RunOutput`), None when it chose
    none. The one place that unwraps a `data=` value (`declared_input`)."""

    path: Path
    binary: bool
    chosen_run: str | None


def declared_input(key: str, value: object) -> DeclaredInput:
    """The file, its handling and its chosen origin of the `data=` value
    VALUE under KEY: `RunOutput` is unwrapped first, then `BinaryInput`; a
    plain path is a text input. Raises ValueError naming KEY for a nesting
    with no meaning — `RunOutput(RunOutput(…))` or `BinaryInput(RunOutput(…))`
    — and for a `RunOutput` whose run is no nonempty text."""
    chosen_run = None
    inner = value
    if isinstance(value, RunOutput):
        if not isinstance(value.run, str) or not value.run:
            raise ValueError(
                f"data[{key!r}]: RunOutput(…, run={value.run!r}) names no run — "
                f"pass the id of the run that wrote the file"
            )
        chosen_run, inner = value.run, value.file
        if isinstance(inner, RunOutput):
            raise ValueError(
                f"data[{key!r}]: RunOutput(RunOutput(…)) — one file has one "
                f"origin; pass `runlog.RunOutput(path, run=RUN_ID)`"
            )
    if isinstance(inner, BinaryInput):
        if isinstance(inner.path, RunOutput):
            raise ValueError(
                f"data[{key!r}]: BinaryInput(RunOutput(…)) — the origin wraps "
                f"the handling, not the other way round; pass "
                f"`runlog.RunOutput(provenance.BinaryInput(path), run=RUN_ID)`"
            )
        return DeclaredInput(Path(inner.path), True, chosen_run)
    return DeclaredInput(Path(cast("str | Path", inner)), False, chosen_run)


#: the way out of an ordinary data= input that is not UTF-8 text — the
#: decode decides, not the file type: a binary file whose bytes decode is
#: read as text, so a binary input is declared, never recognised
BINARY_INPUT_WAY = (
    "if the file is binary (.npz, .npy, model weights), pass it as "
    "`provenance.BinaryInput(path)` (`from labkit.run import provenance`): "
    "its sha256 is recorded, its rows stay null; a text dataset that does "
    "not decode is repaired, not wrapped"
)


def describe_data(paths: dict, base_dir: Path) -> dict:  # noqa: C901 complexity baseline 2026-10-08
    """path (as `runs.recorded_path` writes an input, links kept, against
    BASE_DIR's repo) +
    sha256 + rows per split, and the leakage verdict across splits.

    Each value is taken apart by `declared_input` first: a `RunOutput`
    changes nothing recorded here (its origin is checked by
    `input_origins`). BinaryInput values record bytes only, with rows None;
    ordinary path values remain text datasets and are checked for row-id
    overlap.
    Missing inputs and text decoding failures propagate before a run starts;
    a decoding failure names the key, the file and `BinaryInput`
    (`BINARY_INPUT_WAY`). A key labkit reserves (`runs.RESERVED_DATA_KEYS`)
    raises ValueError: it holds no input.
    """
    out: dict = {}
    text_paths = {}
    reserved = sorted(set(paths) & set(RESERVED_DATA_KEYS))
    if reserved:
        raise ValueError(
            f"data[{reserved[0]!r}]: a key labkit reserves in the run's record — "
            f"name the input otherwise"
        )
    for key, value in paths.items():
        declared = declared_input(key, value)
        binary, p = declared.binary, declared.path
        if not p.exists():
            raise FileNotFoundError(f"data[{key!r}] does not exist: {p}")
        try:
            rows = None if binary else _data_rows(p)
        except UnicodeDecodeError as exc:
            # refused, not guessed binary: that would excuse a corrupt text
            # dataset (docs/notes/2026-10-27-workflow-stages.md)
            raise repo.not_text(
                exc,
                with_way_out(
                    f"data[{key!r}] = {p}, an ordinary input runlog reads as text",
                    BINARY_INPUT_WAY,
                ),
            ) from exc
        out[key] = {
            "path": recorded_path(p, base_dir, keep_links=True),
            "sha256": source_digest(p)[:RECORD_SHA_CHARS],
            "rows": rows,
        }
        if not binary:
            text_paths[key] = p

    def role(key: str) -> str:
        return re.split(r"[_-]", key, maxsplit=1)[0].lower()

    known = {k: _ids(p) for k, p in text_paths.items() if k in SPLIT_KEYS}
    checkable = {k: v for k, v in known.items() if v is not None}
    verdicts: list[str] = []
    if len(checkable) >= 2:
        for a, b in ((x, y) for x in checkable for y in checkable if x < y):
            shared = checkable[a] & checkable[b]
            if shared:
                raise RuntimeError(
                    f"split leakage: {len(shared)} id(s) in both {a!r} and {b!r}, "
                    f"e.g. {sorted(shared)[:5]}. Fix the split before running."
                )
        verdicts.append(f"no shared ids across {sorted(checkable)}")
    controls = {k: _ids(p) for k, p in text_paths.items() if role(k) in CONTROL_ROLES}
    measured = {k: _ids(p) for k, p in text_paths.items() if role(k) in MEASURED_ROLES}
    controls = {k: v for k, v in controls.items() if v is not None}
    measured = {k: v for k, v in measured.items() if v is not None}
    for c, cids in controls.items():
        for m, mids in measured.items():
            shared = cids & mids
            if shared:
                raise RuntimeError(
                    f"control leakage: {len(shared)} id(s) in both {c!r} and {m!r}, "
                    f"e.g. {sorted(shared)[:5]} — the gate and the measured arm hold "
                    f"the same data point. Fix the sets before running."
                )
    if controls and measured:
        verdicts.append(
            f"no shared ids between {sorted(controls)} and {sorted(measured)}"
        )
    out[LEAKAGE_CHECK_KEY] = (
        ("ok: " + "; ".join(verdicts))
        if verdicts
        else (
            "skipped: need >=2 of train/dev/test, or a control (anchor/gate/placebo) "
            "and a measured set, as .jsonl with an 'id' field per row"
        )
    )
    return out


def snapshot_script(run_dir: Path) -> str:
    """Copy the running script into the run dir; return the content hash of
    the bytes copied (`script_sha`'s width), so record and copy agree.

    Not a nicety: a run's result belongs to the CODE that produced it, and
    neither the commit hash nor `git diff` pins that down. A dirty tree makes
    the hash a lie, and an UNTRACKED script (a fresh experiment area is always
    untracked) appears in no diff at all. Worse, editing a script does not
    reach an already-running process — so "the fix was in by then" can be false
    for a run that finished after it.
    """
    try:
        src = Path(sys.argv[0]).resolve()
        if not src.is_file():
            return NO_SCRIPT
        body = src.read_bytes()
        write_atomic_bytes(script_copy_path(run_dir, src.suffix), body)
        # the hash of the bytes copied, not of a second read: a save in
        # between would leave a record whose hash matches no stored script
        return script_digest(body)
    except OSError:
        return NO_SCRIPT


def script_sha() -> str:
    """The running script's content hash (config.json `script_sha`,
    `runs.script_digest`), or `runs.NO_SCRIPT` — read before mkdir too,
    for a repeat's comparison."""
    try:
        src = Path(sys.argv[0]).resolve()
        return script_digest(src) if src.is_file() else NO_SCRIPT
    except OSError:
        return NO_SCRIPT


_SNAPSHOT_CAP = 2 * 1024 * 1024  # a "source file" above 2 MB is data


def snapshot_untracked_sources(run_dir: Path) -> list[str]:
    """Copy untracked *.py next to an UNTRACKED entry script into the run dir.

    The entry script imports siblings — helper modules in the same scripts/
    folder — and on the FIRST run of a fresh area all of them are untracked:
    in no commit and in no diff.

        uncommitted.patch          tracked drift — what git can see
        source-untracked/          what git cannot see, copied verbatim

    Deliberately narrow, so output/ and old runs/ stay out of the snapshot
    when the script dir is an area root:

      * fires ONLY when the entry script itself is untracked — the fresh-area
        case. A tracked entry means the area was committed once; from there,
        "commit before you run" is the practice, not a copy.
      * copies *.py only, skips output/ runs/ data/ __pycache__/, caps size.

    Committing the area empties this snapshot naturally. Cross-area untracked
    imports remain the documented gap — commit an area before others load it.

    Returns the copied files, relative to the script's folder; none outside
    a git repository. Raises GitError when git cannot list the folder's
    untracked files: a listing that failed is not an empty one.
    """
    script_dir = Path(sys.argv[0]).resolve().parent
    if repo.git_root(script_dir) is None:
        return []
    # NUL-separated (`-z`): the text form quotes a name with a non-ASCII
    # character, which then equals no file name
    r = repo.git_run(
        ["ls-files", "-z", "--others", "--exclude-standard", "."], script_dir
    )
    if r.returncode != 0:
        raise repo.GitError(f"git ls-files in {script_dir}: {r.stderr.strip()}")
    untracked = set(filter(None, r.stdout.split("\0")))
    entry = Path(sys.argv[0]).resolve().name
    if entry not in untracked:
        return []
    copied = []
    for rel in sorted(untracked):
        relp = Path(rel)
        if relp.suffix != ".py" or SKIP_DIRS_AND_OUTPUT.intersection(relp.parts):
            continue
        srcf = script_dir / relp
        try:
            if not srcf.is_file() or srcf.stat().st_size > _SNAPSHOT_CAP:
                continue
            dest = untracked_copy_path(run_dir, rel)
            dest.parent.mkdir(parents=True, exist_ok=True)
            write_atomic_bytes(dest, srcf.read_bytes())
            copied.append(rel)
        except OSError:
            continue
    if copied:
        print(
            f"runlog: entry script is UNTRACKED — copied {len(copied)} source "
            f"file(s) to source-untracked/. Best practice: commit BEFORE the "
            f"run, then the diff carries the provenance. ({', '.join(copied[:5])}"
            + (" ...)" if len(copied) > 5 else ")")
        )
    return copied


@dataclass(frozen=True)
class Provenance:
    """Phase 3's first step: what the record says about where the run
    started — git state and commit, the environment, the models resolved.

    Attributes:
        git: HEAD's short commit, `+dirty` when the tree differs outside
            the run records (`marked_commit`).
        git_full: HEAD's full commit, "" outside a repo.
        tree: The tree's differences from HEAD that GIT was decided from
            (`read_tree_changes`), None outside a repo and before the first
            commit: the paths of the run's patch and the run records it
            leaves out.
        env: Interpreter, lock fingerprint and drift (`env_state`).
        models: Alias → resolved spec (`resolve_models`); {} for a derived run.
    """

    git: str
    git_full: str
    tree: TreeChanges | None
    env: str
    models: dict


def record_provenance(base_dir: Path, config: dict, derived: bool) -> Provenance:
    """Phase 3, first step: everything the record says about where the run
    started, read BEFORE the directory exists — a failure here must leave
    no directory without config.json. A DERIVED run records no models: its
    rows were answered by its parent's model, and today's models.toml would
    record a provenance the rows never had (`runs.model_provenance_run`
    walks derived_from to the run that did)."""
    rev = repo.head_sha(base_dir, short=True)
    tree = read_tree_changes(base_dir) if rev else None
    return Provenance(
        git=marked_commit(rev, tree, untracked=True),
        git_full=repo.head_sha(base_dir),
        tree=tree,
        env=env_state(base_dir),
        models={} if derived else resolve_models(config),
    )
