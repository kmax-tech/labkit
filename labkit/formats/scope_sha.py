"""Stamp WHICH code an audit looked at — the stamp of
LAB-019 The stamp covers everything that determines the number (preflight and
analysis audit).

The audit fields in a protocol claim "this code was audited". A stamp that
covers less than the code determining the number is worse than none: it makes
a stale audit look current. The scope covers: `scripts/*.py` and
`analysis/*.py` of the area, the files its protocols' promises declare as
scope, the repo-local `lib/` and `src/` modules all of these import (shared
anchors and thresholds live there), and the `labkit==` pin line when one is
found — at least what `labkit-audit` reads in full — and, where a protocol
of the area names `[model] annotation_validity`, the evidence the audit is
shown of it (`validation_basis`: the bound apply protocol, its result, its
scripts and its `models.toml` entry; of a DOI only its string — the cited
content is bound by nothing). Where a protocol of the area replaces another
and calls itself confirmatory, the stamp also covers the predecessor's
evidence (`predecessor_basis`: its id and the records of its runs); where a
protocol names `[explored_in]`, the exploration it builds on
(`exploration_basis`: the records and outputs of the runs the link names,
the run that exploration adopts and its Conclusion); where a protocol
declares `[[evidence_file]]` tables, each declared file's bytes and its
declared sha256 (`evidence_file_basis`). NOT covered otherwise:
data files, prompt files, models.toml, the protocol — an unchanged stamp
says the code and the records and files named above are the same, not the
inputs; a changed stamp can mean a new run record or evidence file, not
new code. Sibling:
`promises.declared_scope_sha` is the same idea per promise, over its
declared scope.

Why a command and not a shell one-liner: a one-liner can hash no file
content at all (BSD xargs has no `-a`) and still print a stable-looking
stamp that a changed anchor file leaves untouched. A stamp that cannot go
wrong quietly has to be tested code.

The hash covers each file's PATH — relative to the repo root, so the working
directory and the spelling of the area do not move it — and its content
digest, plus the pin line: adding, removing, renaming or editing a scope file
all change the stamp. `area_stamp` is the one home of the scope: `scope-sha`,
`preflight` and `labkit-audit` all call it, so the stamp an audit prints is the
stamp a later check recomputes.
"""

from __future__ import annotations

import ast
import json
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from types import MappingProxyType

from labkit.formats.digests import digest, tree_digest
from labkit.formats.files import ReadError, read_cause
from labkit.formats.runs import (
    CONFIG_FILE,
    OUTPUTS_FILE,
    ArtefactError,
    RunConfigError,
    metrics_path,
    outputs_now,
    patch_path,
    other_schema_version,
    read_data,
    recorded_runs,
    resolve_recorded,
    run_dirs,
    run_path,
)
from labkit.formats.answering_run import adopted_run
from labkit.formats import console, protocol_block
from labkit.formats.exploration_state import ClosureRun, named_state
from pathlib import Path

from labkit.formats.repo import (
    OUTPUT_DIR,
    SKIP_DIRS_AND_OUTPUT,
    area_protocols,
    areas_of,
    AmbiguousArea,
    area_path,
    layout_root,
    own_path,
    resolves_under,
    resolve_area,
    protocols_in,
    rel_posix,
    repo_protocols,
)
from labkit.formats.requirements import requirement_lines, requirements_files


class SourceError(ReadError):
    """A file in the stamp's scope that cannot be read as Python; the message
    names it. A gate reports it as a blocker. CAUSE (`files.READ_CAUSES`):
    MISSING, ACCESS, or MALFORMED (not UTF-8, not Python) — the default."""


class NothingToStamp(ValueError):
    """No scope file to stamp: no script under the globs and none declared
    or given (`area_snapshot`); the message names the area."""


SCRIPT_GLOB = "scripts/*.py"
ANALYSIS_GLOB = "analysis/*.py"
AREA_GLOBS = (SCRIPT_GLOB, ANALYSIS_GLOB)


def area_files(area: Path, globs: tuple[str, ...] = AREA_GLOBS) -> list[Path]:
    """The area's own code: scripts, then analysis, each sorted by name
    (the order every check and the audit prompt list them in). The one
    spelling of where an area's code is; a check that wants the scripts
    alone passes `(SCRIPT_GLOB,)`."""
    out: list[Path] = []
    for pat in globs:
        out.extend(sorted(area.glob(pat)))
    return out


#: The repo-local roots a script reaches by import: `lib/` (the house
#: layout) and `src/` (a repo whose own package is the thing measured: with
#: lib/ alone neither the audit stamp nor the key search would see it).
LOCAL_ROOTS = ("lib", "src")


def read_source(path: Path) -> str:
    """The text of a source file of the area or the repo — the one reader
    behind every check that reads code (the scans, the bundle, the key
    search, the prompt check), so a check opens no file itself. Raises
    SourceError naming the file when it is gone or not UTF-8."""
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise SourceError(
            f"{path}: cannot be read ({exc})", cause=read_cause(exc)
        ) from exc


def parse_text(text: str, path: Path) -> ast.Module:
    """The syntax tree of TEXT, a source file's content read from PATH, or
    SourceError naming the file. The one parse behind every gate that reads
    code, so a broken script is a blocker in each of them, never a
    traceback."""
    try:
        return ast.parse(text, filename=str(path))
    except SyntaxError as exc:
        raise SourceError(f"{path}: cannot be read as Python ({exc})") from exc


def parse_source(path: Path) -> ast.Module:
    """`parse_text` of `read_source`: the syntax tree of a scope file, or
    SourceError naming the file."""
    return parse_text(read_source(path), path)


def import_target(name: str, area: Path, repo: Path) -> Path | None:
    """The repo file an import of dotted NAME resolves to when it lies
    outside LOCAL_ROOTS and outside the area's own scripts — None otherwise
    (a stdlib or third-party name resolves to nothing in the repo, a
    sibling in the area is stamped with it). A package without
    `__init__.py` resolves to its directory (a namespace package, or a path
    import). The import check's question of the repo's layout."""
    seg = name.split(".")[0]
    if not seg or seg in LOCAL_ROOTS:
        return None
    if (area / "scripts" / f"{seg}.py").is_file() or (
        area / "analysis" / f"{seg}.py"
    ).is_file():
        return None
    for candidate in (repo / f"{seg}.py", repo / seg / "__init__.py"):
        if candidate.is_file():
            return candidate
    if (repo / seg).is_dir() and seg not in ("data", "tests", "notes", "docs", "runs"):
        return repo / seg
    return None


def readme_text(area: Path) -> str | None:
    """The area's README.md as text, None without one (`readme_check`).
    Raises ReadError naming the file when it stands and cannot be read as
    UTF-8 text (its cause as `read_cause` gives it)."""
    readme = area / "README.md"
    if not readme.is_file():
        return None
    try:
        return readme.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ReadError(
            f"{readme}: cannot be read as UTF-8 text ({exc})", cause=read_cause(exc)
        ) from exc


def script_candidates(
    area: Path, repo: Path | None, named: Path, script: str
) -> Path | None:
    """Where the run's script stands now: NAMED (the command's first word,
    else the recorded SCRIPT name) under the area, the repo or the area's
    scripts/, resolved, when a file of SCRIPT's name stands there; None
    when none does (`scripts_named` then searches the area)."""
    bases = [area, *([repo] if repo else []), area / "scripts"]
    for p in [named] if named.is_absolute() else [b / named for b in bases]:
        if p.is_file() and p.name == script:
            return p.resolve()
    return None


def scripts_named(area: Path, script: str) -> list[Path]:
    """Every file of SCRIPT's name under AREA outside `repo.SKIP_DIRS_AND_OUTPUT`,
    resolved — the search behind a run whose script moved."""
    return [
        p.resolve()
        for p in area.rglob(script)
        if p.is_file()
        and not SKIP_DIRS_AND_OUTPUT.intersection(p.relative_to(area).parts)
    ]


def area_test_globs(stem: str) -> tuple[str, str]:
    """The names of one area's tests under `tests/`: `<stem>.py` and the
    split files `<stem>_<part>.py` — the one spelling of which files the
    area-test station runs (`area_test_files`) and the commit's hold
    compares (`report_hold.tree_differs`)."""
    return f"{stem}.py", f"{stem}_*.py"


def area_test_files(repo: Path, stem: str) -> list[Path]:
    """The repo's tests of one area (`area_test_globs`), sorted; [] without
    a tests directory."""
    tests_dir = repo / "tests"
    if not tests_dir.is_dir():
        return []
    return sorted({p for g in area_test_globs(stem) for p in tests_dir.glob(g)})


def test_files(repo: Path) -> list[Path]:
    """The repo's `tests/test_*.py`, sorted; [] without a tests directory
    (`prompt_check`: which parsers a test calls)."""
    tests_dir = repo / "tests"
    return sorted(tests_dir.glob("test_*.py")) if tests_dir.is_dir() else []


def _lib_names(path: Path, libdir: Path) -> set[str]:  # noqa: C901 complexity baseline 2026-10-08
    """Dotted module paths under `libdir` that `path` may import, read from
    its syntax tree: `import a.b`, `from a.b import c` (c may be a module),
    `from a import b`, the root's own name as a prefix (`from lib import x`)
    and relative imports inside the root. Candidates, not facts: the caller
    keeps those that are files. Raises SourceError naming the file when it
    does not parse — a stamp over code it cannot read would be a guess."""
    tree = parse_source(path)
    prefix = libdir.name
    package: list[str] = []
    if libdir in path.parents:
        package = list(path.relative_to(libdir).parent.parts)
    names: set[str] = set()

    def strip(parts: list[str]) -> list[str]:
        if parts and parts[0] == prefix:
            # `import lib.x` runs lib/__init__.py first: it is code too
            names.add(ROOT_INIT)
            return parts[1:]
        return parts

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                parts = strip(alias.name.split("."))
                if parts:
                    names.add(".".join(parts))
        elif isinstance(node, ast.ImportFrom):
            if node.level:  # relative: only meaningful inside the root
                if libdir not in path.parents:
                    continue
                base = (
                    package[: len(package) - (node.level - 1)]
                    if node.level > 1
                    else package
                )
                parts = base + ((node.module or "").split(".") if node.module else [])
            else:
                parts = strip((node.module or "").split("."))
            if parts:
                names.add(".".join(parts))
            for alias in node.names:  # `from a import b`: b may be a module
                names.add(".".join([*parts, alias.name]))
    return names


#: The name `_lib_names` gives the root's own `__init__.py`, which an import
#: through the root's name (`from lib import x`) executes; `_lib_files`
#: resolves it to `<root>/__init__.py` when that file exists.
ROOT_INIT = "__init__"


def _lib_files(name: str, libdir: Path) -> list[Path]:
    """The files importing dotted `name` executes under `libdir`: the
    module (`a/b.py`, or a package's `a/b/__init__.py`) and the
    `__init__.py` of every package on the way. A name that is no module
    there (a function, a stdlib module) gives nothing. A package import
    takes the package's `__init__.py`, not its other files."""
    parts = name.split(".")
    if not parts or not parts[0]:
        return []
    target = libdir.joinpath(*parts)
    if target.with_suffix(".py").is_file():
        found = [target.with_suffix(".py")]
    elif (target / "__init__.py").is_file():
        found = [target / "__init__.py"]
    else:
        return []
    for i in range(1, len(parts)):
        init = libdir.joinpath(*parts[:i]) / "__init__.py"
        if init.is_file():
            found.append(init)
    return found


def declared_scope_files(protocols: list[Path]) -> list[Path]:
    """The files the `[[promise]]` tables of `protocols` declare as scope
    (`file` or `file:function`, relative to the protocol's directory), each
    once, resolved, in order; no tables, none. A missing file is returned
    as it is — the caller names it; a malformed block raises
    `promises.PromiseError` (a ValueError). The audit reads these in full
    for its protocol; the stamp covers them for every protocol of the area."""
    out: list[Path] = []
    for f in _declared_scope_links_kept(protocols):
        if f.resolve() not in out:
            out.append(f.resolve())
    return out


def _declared_scope_links_kept(protocols: list[Path]) -> list[Path]:
    """The scope files of `declared_scope_files` as declared, a link kept
    (`own_path`), each once, in order: what `areas_touched` compares a
    changed link with. Raises as `declared_scope_files`."""
    from labkit.formats import promises  # layer 1 both; promises imports this module

    out: list[Path] = []
    for protocol in protocols:
        block = promises.parse_block(protocol.read_text(encoding="utf-8"))
        if block is None:
            continue
        for p in block.promises:
            for entry in p.scope:
                f = own_path(protocol.parent / entry.split(":", 1)[0])
                if f not in out:
                    out.append(f)
    return out


def imported_repo_helpers(area: Path, repo: Path) -> list[Path]:
    """The helper files elsewhere in the repo that the area's scripts import —
    repo-local files (under LOCAL_ROOTS) the area's code reaches by
    import, transitively —
    shared anchors and thresholds live there, so they determine the number
    (LAB-019 The stamp covers everything that determines the number).
    `from lib import scoring` and `import lib.scoring` both reach
    lib/scoring.py, and a lib module's own imports are followed."""
    return _import_closure(list(area_files(area)), repo)


def measured_code(script: Path, repo: Path) -> list[Path]:
    """The files a measurement SCRIPT runs, sorted: SCRIPT, the modules
    beside it that it imports, and the repo-local helpers (LOCAL_ROOTS
    under REPO) these reach, transitively — the code that produced a run's
    number. Analysis code and the pin are not in it (`area_stamp` covers
    both): an analysis fix or a pin raise leaves it as it was. Code loaded
    another way (a path built at run time, `importlib`) is not in it.
    Raises SourceError like the stamp."""
    return sorted({script, *_import_closure([script], repo, (script.parent,))})


def measured_code_sha(script: Path, repo: Path) -> str:
    """One digest over the code a measurement SCRIPT runs (`measured_code`):
    each file's path under REPO and its bytes. What a measurement's rows
    depend on beside their inputs — the estimator skeleton's row identity
    (`instrument()`) carries it, so a resume never continues rows another
    code wrote. Raises SourceError like the stamp, ValueError for a file
    outside REPO."""
    base = repo.resolve()
    return digest(
        b"\0\0".join(
            f.resolve().relative_to(base).as_posix().encode() + b"\0" + f.read_bytes()
            for f in measured_code(script, repo)
        )
    )


def _import_closure(
    start: list[Path], repo: Path, more_roots: tuple[Path, ...] = ()
) -> list[Path]:
    """The repo-local files START reach by import, transitively, sorted;
    MORE_ROOTS are searched beside LOCAL_ROOTS (a script's own directory)."""
    roots = [*more_roots, *(repo / r for r in LOCAL_ROOTS if (repo / r).is_dir())]
    seen: set[Path] = set()
    todo = list(start)
    while todo:
        path = todo.pop()
        for libdir in roots:
            for name in _lib_names(path, libdir):
                for f in _lib_files(name, libdir):
                    if f not in seen:
                        seen.add(f)
                        todo.append(f)
    return sorted(seen)


def import_reach(area: Path, repo: Path) -> set[Path]:
    """Every repo-local path the area's code reaches by import, transitively:
    the files `imported_repo_helpers` stamps, and the paths an import names
    that do not exist (`a.py`, `a/__init__.py`) — a helper deleted under
    the area is still one it depends on. Raises SourceError like the stamp."""
    reach = {f.resolve() for f in imported_repo_helpers(area, repo)}
    roots = [repo / r for r in LOCAL_ROOTS if (repo / r).is_dir()]
    for path in [*area_files(area), *imported_repo_helpers(area, repo)]:
        for libdir in roots:
            for name in _lib_names(path, libdir):
                target = libdir.joinpath(*name.split("."))
                reach.add(target.with_suffix(".py").resolve())
                reach.add((target / "__init__.py").resolve())
    return reach


def areas_touched(paths: list[Path], repo: Path, *, staged: bool) -> list[Path]:
    """The areas PATHS touch: the area each path lies in (`repo.areas_of`),
    every area whose promises declare a path in their scope
    (`_declared_scope_links_kept`) — a rubric or a label file read at run time
    determines the number though no code imports it — every area whose
    stamp covers the path as bound validation evidence
    (`validation_sources`: a changed validation stales the audit of the
    computation resting on it), every area whose adopted run recorded the
    path, or a directory holding it, as an input (`adopted_inputs`: a data
    file changed under an adopted number reopens it wherever it lies), and
    for a path under
    a LOCAL_ROOT every area whose code imports it (`import_reach`): a
    shared helper changed or deleted reopens the numbers that rest on it as
    a script in the area does. A changed path counts where it lies: a link
    added, bent or deleted is a change of the link, not of the file it names
    (`_reaches`). The protocols are the file state's
    (`repo.protocols_in`): the index's when STAGED — a protocol deleted
    only in the tree is still in the commit —, else the tree's; their text
    is read from the working tree, as the area's code is. An area whose protocol
    or code cannot be read counts as touched: whether it rests on the path
    cannot be told, and the gate is the safer answer; the other areas
    answer as if it were not there. The one exception is an adopted run
    whose record is of another schema version: the labkit that wrote it
    reads it, its inputs are not known here, and a path outside its area
    does not reach the area through it. `inputs_not_compared` lists these
    runs; the commit hook and `report-check --if-reported` print them
    (`report_check.inputs_not_compared_lines`), the stop does not.
    The one answer for the stop, the commit's undecided gate and
    report-check."""
    root = repo.resolve()
    protocols = protocols_in(root, staged=True) if staged else None
    out = areas_of(paths, root, protocols)
    # a changed path where it lies: a link added, bent or deleted is a
    # change of the link, not of the file it names (`_reaches`)
    changed = {own_path(p) for p in paths}
    shared = [p for p in changed if any((root / r) in p.parents for r in LOCAL_ROOTS)]
    every = protocols if protocols is not None else repo_protocols(root)
    for area in sorted({p.parent for p in every}):
        if area in out:
            continue
        own = [p for p in every if p.parent == area]
        if reached_from_outside(area, own, changed, shared, root):
            out.append(area)
    return out


def reached_from_outside(
    area: Path,
    protocols: list[Path],
    changed: set[Path],
    shared: list[Path],
    root: Path,
) -> bool:
    """Whether CHANGED paths outside AREA reach it, in this order: a file
    its PROTOCOLS' promises declare in scope, bound validation evidence its
    stamp covers, an input its adopted runs recorded (the file, or one under
    a recorded directory), and — for the SHARED paths under a LOCAL_ROOT
    of ROOT — a module its code imports. True as well when what decides
    cannot be read (a promise block, a protocol or its `[result]` table,
    an adopted run's record, the area's code): the gate is the safer answer
    (`areas_touched`). An adopted run's record of another schema version
    is not such a failed read: its inputs count as none (`adopted_inputs`)."""
    try:
        declared = _declared_scope_links_kept(protocols)
    except (ValueError, OSError):
        return True
    if _reaches(changed, declared):
        return True
    if _reaches(changed, validation_sources(area)):
        return True
    try:
        inputs = adopted_inputs(area, protocols)
    except (
        protocol_block.BlockError,
        ArtefactError,
        RunConfigError,
        OSError,
        UnicodeError,
    ):
        return True
    if _reaches(changed, inputs, under=True):
        return True
    if not shared:
        return False
    try:
        reach = import_reach(area, root)
    except SourceError:
        return True
    # an import names the module through a link in a LOCAL_ROOT: a bent
    # link there is a changed module, so the target counts as well
    return any(p in reach or p.resolve() in reach for p in shared)


def _reaches(changed: set[Path], deps: Iterable[Path], *, under: bool = False) -> bool:
    """Whether a CHANGED path (each taken where it lies, `own_path`) is one
    of DEPS — or, with UNDER, lies below one (a recorded directory). Each
    dependency counts twice: where it lies, so a link it names that is
    added, bent or deleted reaches it, and resolved, so a change of the
    file a link names reaches it as well. A changed link is never taken
    for its target: the target's bytes did not change."""
    for dep in deps:
        ids = {own_path(dep), dep.resolve()}
        for path in changed:
            if path in ids or (under and any(i in path.parents for i in ids)):
                return True
    return False


def adopted_inputs(area: Path, protocols: list[Path]) -> list[Path]:
    """The inputs the runs PROTOCOLS of AREA have adopted (`[result] run`)
    recorded in `data=` — files and directories, as recorded with their
    links kept (`_reaches` compares them both ways), each once, in order.
    A protocol without an adopted run, and an adopted run whose
    directory holds no record, give none: the chain names a missing run
    where it reads the declaration. So does an adopted run whose record is
    of another schema version (`_of_another_schema`): the labkit that
    wrote it reads it; `inputs_not_compared` lists it, for the note of the
    commit hook and of `report-check --if-reported`. Reads the
    protocols and the runs' records, writes nothing. Raises OSError or
    UnicodeError when a protocol does not read, BlockError when its
    `[result]` table does not (`protocol_block.declared_run`),
    RunConfigError when an adopted run's record is damaged or carries no
    schema version, ArtefactError when its `data=` does not read
    (`runs.read_data`)."""
    out: list[Path] = []
    for protocol in protocols:
        run_id = protocol_block.declared_run(protocol.read_text(encoding="utf-8"))
        if run_id is None:
            continue
        run_dir = run_path(area, run_id)
        if _of_another_schema(run_dir):
            continue
        for entry in read_data(run_dir) or []:
            path = resolve_recorded(entry.recorded, run_dir)
            if path not in out:
                out.append(path)
    return out


def _of_another_schema(run_dir: Path) -> bool:
    """Does RUN_DIR's record name a schema version other than this
    labkit's (`runs.other_schema_version`)? False for a record that reads,
    for none, and for one that is damaged or names no version — those
    stay failed reads."""
    return other_schema_version(run_dir) is not None


def inputs_not_compared(repo: Path, *, staged: bool) -> list[tuple[Path, str]]:
    """(area, run id) of every adopted run in REPO whose record is of
    another schema version, by area: `areas_touched` does not know these
    runs' inputs, so a changed path was not compared with them. The
    protocols are the file state's, as `areas_touched` takes them (STAGED:
    the index's). A protocol or `[result]` table that does not read names
    no run here; `areas_touched` counts its area as touched. Judged per
    protocol: a run is named also where its area is touched for another
    cause. Reads the protocols and the runs' records, writes nothing."""
    out: list[tuple[Path, str]] = []
    for protocol in protocols_in(repo.resolve(), staged=staged):
        try:
            text = protocol.read_text(encoding="utf-8")
            run_id = protocol_block.declared_run(text)
        except (protocol_block.BlockError, OSError, UnicodeError):
            continue
        area = protocol.parent
        if run_id is not None and _of_another_schema(run_path(area, run_id)):
            out.append((area, run_id))
    return sorted(out)


def repo_imports(files: list[Path], repo: Path) -> list[Path]:
    """The repo-local files (under LOCAL_ROOTS) that `files` import DIRECTLY —
    one step of the graph `imported_repo_helpers` walks to the end. The
    audit reads these in full and the rest as an index (LAB-103 The audit
    reads by declared scope, not by import graph); the stamp keeps the
    whole graph."""
    roots = [repo / r for r in LOCAL_ROOTS if (repo / r).is_dir()]
    seen: set[Path] = set()
    for path in files:
        for libdir in roots:
            for name in _lib_names(path, libdir):
                seen.update(_lib_files(name, libdir))
    return sorted(seen)


def find_pin(start: Path, name: str = "labkit") -> tuple[str, str] | None:
    """(file, line) of the pin of `name`: the first line naming it in the
    first requirements file that has one, searched upwards from the area
    START to the root of its git repository, the lock before the declared
    list (`requirements.requirements_files`, which gives the stop rule and
    its reason)."""
    for p in requirements_files(start):
        lines = requirement_lines(p.read_text(encoding="utf-8"), name)
        if lines:
            return str(p), lines[0]
    return None


def _key(f: Path, root: Path) -> str:
    """The path as hashed: relative to the repo root, `/`-separated; a file
    outside the root keeps its absolute path."""
    f = f.resolve()
    try:
        return rel_posix(f, root)
    except ValueError:
        return f.as_posix()


@dataclass(frozen=True)
class Snapshot:
    """An area's stamped code as read ONCE: every file's bytes, and the sha
    over exactly these bytes. A reader that renders from `contents` shows
    what `sha` names; reading the paths again may see other bytes.

    Attributes:
        sha: The stamp (`DIGEST_CHARS` hex) over `contents`, the pin line and
            the `validation` evidence.
        files: The stamped files in the order the scope lists them, each once.
        contents: Resolved path → the bytes the sha covers.
        pin: (file, line) of the labkit pin, or None.
        validation: One sentence per `annotation_validity` the area's
            protocols declare, naming what of it the sha covers
            (`validation_basis`), one per confirmatory successor for
            its predecessor's run records (`predecessor_basis`), and one
            per confirmation for the exploration it names
            (`exploration_basis`); () when there is none of them.
        evidence_files: Resolved path → the bytes the sha covers of each
            file a protocol of the area declares in `[[evidence_file]]`
            and that stands (`evidence_file_basis`); empty without one.
    """

    sha: str
    files: tuple[Path, ...]
    contents: Mapping[Path, bytes]
    pin: tuple[str, str] | None
    validation: tuple[str, ...] = ()
    evidence_files: Mapping[Path, bytes] = MappingProxyType({})

    def text(self, path: Path) -> str:
        """The snapshot's text of PATH. Raises KeyError naming a path the
        snapshot does not hold — a reader asking for one would show bytes
        no sha covers."""
        key = path.resolve()
        if key not in self.contents:
            raise KeyError(f"{path} is not in the snapshot of the stamped code")
        return self.contents[key].decode("utf-8")


def area_snapshot(
    area: Path,
    extra: list[Path] | tuple[Path, ...] = (),
    globs: tuple[str, ...] = AREA_GLOBS,
    use_pin: bool = True,
) -> Snapshot:
    """The area's stamped code, read once: its scripts, the files its
    protocols' promises declare as scope, the repo-local lib modules all of
    these import, `extra` files, and the labkit pin — at least every file
    `labkit-audit` reads in full. The sha is a digest over (repo-relative
    path, content digest) per file plus the pin line, taken from the bytes
    the snapshot holds.

    Raises:
        FileNotFoundError: A scope file is missing.
        SourceError: A scope file (a script, a declared scope file, a lib
            module) does not read or parse; a ValueError.
        OSError: A file outside the scope that stands does not read — a
            protocol, the pin file, a registered output of a linked
            exploration (`exploration_basis`).
        RuntimeError: git fails on a linked exploration.
        NothingToStamp: Nothing to stamp; a ValueError.
        ValueError: A promise block is malformed (`promises.PromiseError`),
            or another record the stamp reads does not read."""
    root = layout_root(area)
    # the audit reads a declared file and its direct imports in full, so the
    # stamp walks from it too — every protocol's, so it needs no choice and
    # covers at least what any audit of the area reads
    declared = declared_scope_files(area_protocols(area))
    listed = (
        area_files(area, globs)
        + declared
        + _import_closure(
            [*area_files(area, globs), *(f for f in declared if f.is_file())], root
        )
        + list(extra)
    )
    missing = [str(f) for f in listed if not f.is_file()]
    if missing:
        raise FileNotFoundError(f"scope file(s) missing: {', '.join(missing)}")
    if not listed:
        raise NothingToStamp(
            f"no scope files under {area} ({', '.join(globs)}) and none named"
        )
    files: list[Path] = []
    contents: dict[Path, bytes] = {}
    for f in listed:
        if f.resolve() not in contents:
            files.append(f)
            # a scope file that stands and does not open is a source that
            # does not read, as `read_source` says it: without lib/ or src/
            # the walk parses nothing, and this read meets the script first
            try:
                contents[f.resolve()] = f.read_bytes()
            except OSError as exc:
                raise SourceError(
                    f"{f}: cannot be read ({exc})", cause=read_cause(exc)
                ) from exc
    pin = find_pin(area.resolve()) if use_pin else None
    entries = sorted((_key(f, root), contents[f]) for f in contents)
    basis, told = validation_basis(area)
    before, told_before = predecessor_basis(area)
    explored, told_explored = exploration_basis(area)
    declared_whole, evidence_bytes = evidence_file_basis(area)
    # appended after the files and only when declared: an area without an
    # `annotation_validity`, a confirmatory successor, an `[explored_in]` or
    # an `[[evidence_file]]` keeps the stamp it had
    sha = tree_digest(
        [*entries, *basis, *before, *explored, *declared_whole],
        trailer=[pin[1]] if pin else [],
    )
    return Snapshot(
        sha,
        tuple(files),
        MappingProxyType(contents),
        pin,
        told + told_before + told_explored,
        MappingProxyType(evidence_bytes),
    )


#: entry names of the evidence-file basis start so, apart from every file key
EVIDENCE_FILE_KEY = "evidence_file"
#: what an evidence-file entry name ends with when the declared file is not
#: a file (` \\ missing`), does not read (` \\ unreadable`) or leads out of
#: the repository (` \\ outside the repository`), its bytes
#: empty: `protocol_block.evidence_files` refuses a backslash in a path, so
#: no declared file's own entry can carry this name, whatever its content
EVIDENCE_NOT_READ = " \\ "


def evidence_file_basis(
    area: Path,
) -> tuple[list[tuple[str, bytes]], dict[Path, bytes]]:
    """(entries, contents): what the area stamp covers of the files the
    protocols of AREA declare in `[[evidence_file]]`
    (`protocol_block.evidence_files`), so an audit shown them
    (`audit_prompt.evidence_file_pieces`) goes stale when one changes —
    every protocol's, as with declared scopes, so the stamp needs no
    choice. Per declared file two entries, named by the protocol and the
    path as written (not resolved: a `data/` link to another area's data
    stays the link's path): the declared sha256, and the
    file's bytes — while it is not a file, does not read, or leads out of
    the repository (`evidence_target_outside_repo`; never read), an entry of
    its own instead (`EVIDENCE_NOT_READ`), so a missing file never stamps
    like any content, and no machine's path stands in the stamp. CONTENTS
    maps each declared file that read,
    resolved, to the bytes the entries took
    — what the prompt shows. Whether the bytes still have the declared
    digest is the audit's, not the stamp's. The audit shows only the
    audited protocol's files (`audit_prompt.evidence_file_pieces`): a file
    another protocol of the area declares is stamped and not shown, so its
    change stales the audit of every protocol of the area — the reach of
    a declared scope. Each declared file is read whole here; the size
    limit is the prompt's, not the stamp's.

    Raises:
        OSError: A protocol does not read (a declared file that does not
            read is stamped as such; the audit refuses it,
            `audit_prompt.checked_evidence_files`).
        protocol_block.BlockError: An `[[evidence_file]]` table of a block
            that reads is malformed (a ValueError): a declaration nobody
            can read is refused, never stamped as if absent; every caller
            of `area_snapshot` meets it, as it meets a malformed promise
            block. A block that
            does not read at all is skipped, as by the other bases — the
            head check names it."""
    root = layout_root(area)
    entries: list[tuple[str, bytes]] = []
    contents: dict[Path, bytes] = {}
    for p in area_protocols(area):
        text = p.read_text(encoding="utf-8")
        try:
            protocol_block.parse_toml_block(text)
        except protocol_block.BlockError:
            continue  # a block that does not read: the head check names it
        for ef, found in declared_evidence_bytes(p, text):
            name = f"{EVIDENCE_FILE_KEY} of {_key(p, root)}: {ef.path}"
            entries.append((f"{name} declared", ef.sha256.encode("utf-8")))
            if found is None:
                entries.append((f"{name}{EVIDENCE_NOT_READ}missing", b""))
            elif isinstance(found, EvidenceUnreadable):
                entries.append((f"{name}{EVIDENCE_NOT_READ}unreadable", b""))
            elif isinstance(found, EvidenceOutsideRepo):
                entries.append(
                    (f"{name}{EVIDENCE_NOT_READ}outside the repository", b"")
                )
            else:
                entries.append((name, found.data))
                contents[found.file] = found.data
    return entries, contents


@dataclass(frozen=True)
class EvidenceBytes:
    """A declared evidence file as read: FILE resolved, DATA its bytes."""

    file: Path
    data: bytes


@dataclass(frozen=True)
class EvidenceUnreadable:
    """A declared evidence file that is a file and does not read: FILE
    resolved, WHY the error (`PermissionError: …`)."""

    file: Path
    why: str


@dataclass(frozen=True)
class EvidenceOutsideRepo:
    """A declared evidence file whose path leads out of the repository
    (`evidence_target_outside_repo`): TARGET where it leads. Never read."""

    target: Path


def evidence_target_outside_repo(protocol: Path, path: str) -> Path | None:
    """Where the declared PATH of PROTOCOL leads, every symlink followed —
    the file itself or a folder on the way — when that is outside
    PROTOCOL's repository; None while it stays inside
    (`repo.resolves_under`), as a link to another area's data does. The
    repository is `layout_root` of PROTOCOL's directory: in a tree without
    git, `CLAUDE.md` or `tests/` that is the directory itself, so there
    every link out of it is refused. The one home of this rule and of its
    root, for the stamp and the audit (`declared_evidence_bytes`,
    `audit_prompt.checked_evidence_files`) and for `protocol-fill
    --evidence-file`: a file another clone of the repository does not hold
    is no evidence the protocol can declare. A link that leads nowhere
    resolves to where it points, so it is judged by that place."""
    declared = protocol.parent / path
    root = layout_root(protocol.parent)
    return None if resolves_under(root, declared) else declared.resolve()


def declared_evidence_bytes(
    protocol: Path, text: str
) -> list[
    tuple[
        protocol_block.EvidenceFile,
        EvidenceBytes | EvidenceUnreadable | EvidenceOutsideRepo | None,
    ]
]:
    """Each file TEXT (the text of PROTOCOL) declares in `[[evidence_file]]`
    (`protocol_block.evidence_files`), in the order declared, with its
    bytes read now — EvidenceOutsideRepo, unread, when the path leads out
    of the repository (`evidence_target_outside_repo`); else None while the
    path, resolved against PROTOCOL's directory, is not a file,
    EvidenceUnreadable when it is one and its read fails (an OSError, kept,
    never raised). The one read of declared evidence files: the
    stamp (`evidence_file_basis`) and `protocol-fill --evidence-file`,
    which checks a declaration before writing it
    (`audit_prompt.checked_evidence_files`), take the bytes from here.

    Raises:
        protocol_block.BlockError: TEXT's block or a table is malformed."""
    out: list[
        tuple[
            protocol_block.EvidenceFile,
            EvidenceBytes | EvidenceUnreadable | EvidenceOutsideRepo | None,
        ]
    ] = []
    for ef in protocol_block.evidence_files(text):
        f = protocol.parent / ef.path
        outside = evidence_target_outside_repo(protocol, ef.path)
        if outside is not None:
            out.append((ef, EvidenceOutsideRepo(outside)))
            continue
        if not f.is_file():
            out.append((ef, None))
            continue
        try:
            out.append((ef, EvidenceBytes(f.resolve(), f.read_bytes())))
        except OSError as exc:
            out.append(
                (
                    ef,
                    EvidenceUnreadable(
                        f.resolve(), f"{type(exc).__name__}: {exc.strerror}"
                    ),
                )
            )
    return out


#: entry names of the validation basis start so, apart from every file key
VALIDATION_KEY = "annotation_validity"


def validation_basis(
    area: Path,
) -> tuple[list[tuple[str, bytes]], tuple[str, ...]]:
    """(entries, sentences): what the area stamp covers of the evidence its
    protocols name in `[model] annotation_validity`, so an audit that was
    shown that evidence (`audit_prompt.validity_evidence`) goes stale when it
    changes. Per declaring protocol: the reference as written; for a
    protocol id that resolves to exactly one protocol of the repo
    (`protocol_block.repo_protocol_ids`), that protocol's bytes, its
    declared run's `metrics.json` (a marker while it is missing), the run
    records that say which model answered (`config.json`,
    `runs.recorded_runs`) and its area's `scripts/*.py` (where its
    `PROMPT` constants live; its `Prompt` blocks stand in the protocol).
    Today's models.toml is not stamped: it can change after the validation
    without changing what was validated. A DOI binds no document bytes: only its string
    is stamped. Whether the reference is a valid binding (an apply with a
    result) is the gate's (`protocol_history.bound_validation`), not the
    stamp's. Never raises for a protocol it cannot read — the head check
    names that."""
    root = layout_root(area)
    entries: list[tuple[str, bytes]] = []
    told: list[str] = []
    for p, ref, bound in _validation_refs(area):
        name = f"{VALIDATION_KEY} of {_key(p, root)}"
        entries.append((name, f"{ref.key} = {ref.value}".encode("utf-8")))
        if ref.key != "protocol":
            told.append(f"{_key(p, root)} names doi {ref.value} (its string only)")
            continue
        if bound is None:
            told.append(f"{_key(p, root)} names {ref.value}, bound to no one protocol")
            continue
        entries += _bound_entries(name, bound, root)
        told.append(
            f"{_key(p, root)} names {_key(bound, root)} (the protocol, its "
            f"adopted result, the run record of its model and its scripts)"
        )
    return entries, tuple(told)


#: entry names of the predecessor basis start so
PREDECESSOR_KEY = "predecessor"


def predecessor_basis(area: Path) -> tuple[list[tuple[str, bytes]], tuple[str, ...]]:
    """(entries, sentences): what the area stamp covers of the predecessor
    of a protocol that replaces another and calls itself confirmatory, so
    an audit that judged that claim from the predecessor's runs
    (`audit_prompt.predecessor_evidence`) goes stale when they change. Per
    such protocol: the predecessor's id as written; where it names exactly
    one protocol of the repo, the `config.json` of every run of that
    protocol's area bound to the id, and of every run there whose record
    does not read (its binding is unknowable). The record holds the inputs
    the run read and the commit it started from, which fixes the
    registration a first measurement saw; a new run of the predecessor adds
    an entry. That is all the stamp follows: it is no detection of every
    change in what is known about the data. Not covered: the predecessor's
    protocol file as it stands,
    its metrics and its report — the audit is not shown them. Never raises
    for a protocol it cannot read — the head check names that."""
    root = layout_root(area)
    entries: list[tuple[str, bytes]] = []
    told: list[str] = []
    ids: dict[str, list[Path]] | None = None
    for p in area_protocols(area):
        try:
            text = p.read_text(encoding="utf-8")
            rep = protocol_block.replaces(text)
            kind = protocol_block.head(text).type
        except (OSError, protocol_block.BlockError):
            continue
        if rep is None or kind != protocol_block.CONFIRMATORY:
            continue
        name = f"{PREDECESSOR_KEY} of {_key(p, root)}"
        entries.append((name, rep.protocol.encode("utf-8")))
        # the repo's ids, read at the first protocol that needs them; `known`
        # is never None (repo_protocol_ids returns a dict) — the type checker
        # does not narrow `ids` itself across the loop
        known = ids if ids is not None else protocol_block.repo_protocol_ids(area)
        ids = known
        hits = known.get(rep.protocol, [])
        if len(hits) != 1:
            told.append(
                f"{_key(p, root)} replaces {rep.protocol}, no one protocol of the repo"
            )
            continue
        records = _run_records(hits[0].parent, rep.protocol)
        entries += [(f"{name}: {_key(f, root)}", f.read_bytes()) for f in records]
        told.append(
            f"{_key(p, root)} replaces {_key(hits[0], root)} as confirmatory "
            f"(the records of its {len(records)} run(s))"
        )
    return entries, tuple(told)


#: entry names of the exploration basis start so
EXPLORED_IN_KEY = "explored_in"
#: the stamped value of a part the exploratory protocol does not hold
NOT_THERE = "(none)"


def exploration_basis(area: Path) -> tuple[list[tuple[str, bytes]], tuple[str, ...]]:
    """(entries, sentences): what the area stamp covers of the exploration
    a protocol of AREA names in `[explored_in]`, so an audit that judged
    the confirmation from it (`audit_prompt.exploration_evidence`) goes
    stale when the named state changes — and only then. Per such protocol:
    the link as written; where its id names exactly one protocol of the
    repo, three parts of that protocol:

    - the basis: per run of the closure (`exploration_state.named_state`) its record,
      its `uncommitted.patch` (with the recorded commit, the text it
      started under), its outputs.json and the sha256 of each registered
      output as it stands (a marker for one that is gone and for one
      outputs.json recorded no digest of — a change of the latter is not
      seen); what of a run does not read as that sentence;
    - the selection: the run the exploratory protocol adopts now
      (`[result] run`), NOT_THERE once withdrawn;
    - the conclusion: its Conclusion field as it stands.

    A run of the exploratory protocol outside the closure adds no entry:
    an independent side run leaves the audit standing. Whether the link is
    valid is the start's (`exploration_link.linked_exploration`), not the
    stamp's. Never raises for a protocol it cannot read — the head check
    names that; raises RuntimeError when git fails, OSError when a
    registered output of the closure stands and does not read."""
    root = layout_root(area)
    entries: list[tuple[str, bytes]] = []
    told: list[str] = []
    ids: dict[str, list[Path]] | None = None
    for p in area_protocols(area):
        try:
            link = protocol_block.explored_in(p.read_text(encoding="utf-8"))
        except (OSError, protocol_block.BlockError):
            continue
        if link is None:
            continue
        name = f"{EXPLORED_IN_KEY} of {_key(p, root)}"
        entries.append((name, f"{link.protocol} {link.run}".encode("utf-8")))
        # the repo's ids, read at the first protocol that needs them; `known`
        # is never None (repo_protocol_ids returns a dict) — the type checker
        # does not narrow `ids` itself across the loop
        known = ids if ids is not None else protocol_block.repo_protocol_ids(area)
        ids = known
        hits = known.get(link.protocol, [])
        if len(hits) != 1:
            told.append(
                f"{_key(p, root)} names the exploration {link.protocol}, no one "
                f"protocol of the repo"
            )
            continue
        named = named_state(hits[0], link)
        entries += [
            (f"{name}: selection", (named.adopted or NOT_THERE).encode("utf-8")),
            (f"{name}: conclusion", (named.conclusion or NOT_THERE).encode("utf-8")),
        ]
        for member in named.closure:
            entries += _closure_entries(f"{name}: run {member.run_id}", member, root)
        told.append(
            f"{_key(p, root)} names the exploration {_key(hits[0], root)} (its "
            f"adopted run, its Conclusion, and run {link.run} with the runs it "
            f"rests on, {len(named.closure)} in all, each with its record and "
            f"outputs)"
        )
    return entries, tuple(told)


def _closure_entries(
    name: str, member: ClosureRun, root: Path
) -> list[tuple[str, bytes]]:
    """One run of an exploration's closure as stamp entries under NAME
    (`exploration_basis`): the bytes of its config.json, uncommitted.patch
    and outputs.json where each stands, the sha256 of each registered
    output as the tree holds it — a marker for one that is gone, and for
    one outputs.json recorded no digest of —, each output named relative
    to ROOT, and what of the run does not read as its sentences."""
    run_dir = member.rd.dir
    entries = [
        (f"{name}: {f.name}", f.read_bytes())
        for f in (run_dir / CONFIG_FILE, patch_path(run_dir), run_dir / OUTPUTS_FILE)
        if f.is_file()
    ]
    unread = list(member.unread)
    try:
        outputs = outputs_now(run_dir) or []
    except ArtefactError as exc:
        outputs = []
        unread.append(str(exc))
    entries += [
        (
            f"{name}: output {_key(o.entry.path, root)}",
            (o.sha256 or ("no recorded digest" if o.stands else "gone")).encode(
                "utf-8"
            ),
        )
        for o in outputs
    ]
    if unread:
        entries.append((f"{name}: unread", "\n".join(unread).encode("utf-8")))
    return entries


def _run_records(area: Path, pid: str) -> list[Path]:
    """The `config.json` of every run of AREA bound to the protocol id PID,
    and of every run whose record does not read, by run name
    (`runs.run_dirs`)."""
    return [
        rd.dir / CONFIG_FILE
        for rd in run_dirs(area)
        if rd.error is not None
        or (rd.config is not None and rd.config.protocol.id == pid)
    ]


def validation_sources(area: Path) -> list[Path]:
    """The files outside AREA's own code that its stamp covers through
    `[model] annotation_validity` (`validation_basis`): per bound protocol,
    the protocol, its declared run's `metrics.json`, the run records of its
    model (`config.json`) and its area's `scripts/*.py`. A path may not exist (a
    result not written yet). A DOI ties the area to no file. What
    `areas_touched` follows, so a change to the evidence reopens the area
    that rests on it."""
    out: list[Path] = []
    for _, _, bound in _validation_refs(area):
        if bound is not None:
            out += _bound_files(bound)
    return out


def _validation_refs(
    area: Path,
) -> Iterator[tuple[Path, protocol_block.Validity, Path | None]]:
    """(protocol, reference, bound protocol or None) per protocol of AREA
    that declares `[model] annotation_validity`; the bound protocol only for
    a protocol id naming exactly one protocol of the repo
    (`protocol_block.repo_protocol_ids`). A protocol that does not read is
    skipped — the head check names it."""
    ids: dict[str, list[Path]] | None = None
    for p in area_protocols(area):
        try:
            m = protocol_block.model(p.read_text(encoding="utf-8"))
        except (OSError, protocol_block.BlockError):
            continue
        if m is None or m.annotation_validity is None:
            continue
        ref = m.annotation_validity
        if ref.key != "protocol":
            yield p, ref, None
            continue
        # the repo's ids, read at the first protocol that needs them; `known`
        # is never None (repo_protocol_ids returns a dict) — the type checker
        # does not narrow `ids` itself across the loop
        known = ids if ids is not None else protocol_block.repo_protocol_ids(area)
        ids = known
        hits = known.get(ref.value, [])
        yield p, ref, hits[0] if len(hits) == 1 else None


def _bound_files(bound: Path) -> list[Path]:
    """The bound protocol, its declared run's `metrics.json`, the
    `config.json` of that run and of the run that recorded its model
    (`runs.recorded_runs`: which model answered is a record, not
    today's models.toml), and its area's scripts — paths even while missing,
    the files `_bound_entries` reads."""

    out = [bound]
    try:
        run = adopted_run(bound.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        run = None
    if run is not None:
        run_dir = run_path(bound.parent, run)
        out.append(metrics_path(run_dir))
        out += [r / CONFIG_FILE for r in recorded_runs(run_dir)]
    out += sorted((bound.parent / "scripts").glob("*.py"))
    return out


def validation_note(area: Path) -> str:
    """For a refusal of a stale audit: "" when the area stamp covers no
    `annotation_validity` evidence (or the area cannot be stamped — the
    refusal names that), else a clause saying the stamp covers the bound
    validation too, so a change there is why the audit no longer covers.
    The stamp is one digest: it cannot tell the code from the evidence."""
    try:
        told = area_snapshot(area).validation
    except (FileNotFoundError, ValueError):
        return ""
    if not told:
        return ""
    return (
        " — the stamp covers evidence outside the area too, so a change to it "
        "counts as well: " + "; ".join(told)
    )


def _bound_entries(name: str, bound: Path, root: Path) -> list[tuple[str, bytes]]:
    """The bytes of `_bound_files` as named stamp entries
    (`validation_basis`); a missing file as a marker."""
    try:
        data = bound.read_bytes()
    except OSError as exc:
        return [(f"{name}: {_key(bound, root)}", f"unreadable: {exc}".encode())]
    return [(f"{name}: {_key(bound, root)}", data)] + [
        (f"{name}: {_key(f, root)}", f.read_bytes() if f.is_file() else b"<missing>")
        for f in _bound_files(bound)[1:]
    ]


def area_stamp(
    area: Path,
    extra: list[Path] | tuple[Path, ...] = (),
    globs: tuple[str, ...] = AREA_GLOBS,
    use_pin: bool = True,
) -> tuple[str, list[Path], tuple[str, str] | None]:
    """(sha, files, pin) of `area_snapshot` — for a caller that needs the
    stamp, not the bytes.

    Raises:
        FileNotFoundError, SourceError, OSError, RuntimeError, ValueError:
            As `area_snapshot` does — a missing scope file, a file that
            does not read or parse, a file that stands and does not read,
            git failing, nothing to stamp or a malformed promise block."""
    snap = area_snapshot(area, extra, globs, use_pin)
    return snap.sha, list(snap.files), snap.pin


def main(argv: list[str]) -> int:  # noqa: C901 complexity baseline 2026-10-08
    """Command line of `scope-sha`: the stamp over an area's code, as a record's `scope_sha` names it."""
    if console.asks_help(argv):
        # the module docstring's first paragraph, joined to one line: its first
        # line alone stops mid-phrase
        print(" ".join((__doc__ or "").strip().split("\n\n")[0].split()))
        print(
            "usage: scope-sha [AREA | --area DIR] [--globs PAT,...] [--no-pin] [FILE ...]"
        )
        print("  --area DIR       area directory (default: cwd)")
        print(
            "  --globs PAT,...  comma-separated globs for area scripts "
            "(default: scripts/*.py,analysis/*.py)"
        )
        print(
            "  FILE ...         extra files that determine the number; the "
            f"repo-local {' and '.join(r + '/' for r in LOCAL_ROOTS)} modules "
            "the scripts import are included already"
        )
        print("  --no-pin         do not include the labkit pin line")
        return 0

    area = Path(".")
    use_pin = True
    globs = AREA_GLOBS
    extra: list[Path] = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--area":
            if i + 1 >= len(argv):
                console.refuse("scope-sha", "--area needs a directory")
                return 2
            area = Path(argv[i + 1])
            i += 2
            continue
        if a == "--globs":
            if i + 1 >= len(argv):
                console.refuse(
                    "scope-sha", "--globs needs a comma-separated pattern list"
                )
                return 2
            globs = tuple(p.strip() for p in argv[i + 1].split(","))
            i += 2
            continue
        if a == "--no-pin":
            use_pin = False
            i += 1
            continue
        # `scope-sha <AREA>`, like every other gate: a word that is no file
        # and names an area — a directory or a bare area name; any other
        # word is a scope file, refused below when it is missing
        if not Path(a).is_file():
            try:
                named = area_path(a)
            except AmbiguousArea as exc:
                console.refuse("scope-sha", str(exc))
                return 2
            if named.is_dir():
                area = named
                i += 1
                continue
        extra.append(Path(a))
        i += 1
    try:
        area = resolve_area("scope-sha", area)
    except console.Refused as exc:
        console.refuse(exc.tool, exc.why)
        return 2

    try:
        sha, files, pin_found = area_stamp(area, extra, globs, use_pin)
    except (FileNotFoundError, ValueError) as exc:
        console.refuse("scope-sha", str(exc))
        return 2
    root = layout_root(area)
    for key in sorted({_key(f, root) for f in files}):
        print(key)
    if pin_found:
        print(f"{pin_found[1]}   ({pin_found[0]})")
    elif use_pin:
        print("(no labkit pin found — stamp does not cover the shared helpers)")
    print(f"scope sha {sha}")
    return 0


def cli() -> None:
    """Entry point for the installed `scope-sha` command."""
    console.exit_with(main)


if __name__ == "__main__":
    cli()


def _harvest(obj: object, out: set[str], depth: int = 0) -> None:
    """Every dict key at every level, lists included.

    A file may keep its fields inside a list (`pairs: [...]`); reading only
    the outer keys would report them as unwritten.
    Over-approximating the known set is the safe direction — a field too many
    costs a missed finding the model still catches, a field too few costs a
    false blocker that gets the whole check switched off.
    """
    if depth > 6:
        return
    if isinstance(obj, dict):
        for k, v in obj.items():
            out.add(str(k))
            _harvest(v, out, depth + 1)
    elif isinstance(obj, list):
        for v in obj[:20]:
            _harvest(v, out, depth + 1)


def data_keys(area: Path) -> tuple[set[str], list[str]]:
    """Keys of every data row the area has on disk, at every nesting level.

    Every JSON(L) file, not just `data/prepared`: the pipeline is staged, so
    `03_evaluate` legitimately reads fields that `01_generate` invented and
    that never existed in the prepared data; holding a consumer against the
    prepared file alone reports false blockers.

    Several lines per file, not one: a producer may write a `_meta` header
    line first, and harvesting only that reports every real field as missing.
    """
    keys: set[str] = set()
    seen: list[str] = []
    for pattern in (
        "data/**/*.jsonl",
        "data/**/*.json",
        f"{OUTPUT_DIR}/**/*.jsonl",
        f"{OUTPUT_DIR}/**/*.json",
    ):
        for f in sorted(area.glob(pattern)):
            before = len(keys)
            try:
                with f.open(encoding="utf-8") as fh:
                    if f.suffix == ".json":
                        _harvest(json.load(fh), keys)
                    else:
                        for i, line in enumerate(fh):
                            if i >= 5:
                                break
                            line = line.strip()
                            if line:
                                # a peek at the first five lines of a data
                                # file, never the whole; home: jsonl.objects
                                _harvest(json.loads(line), keys)
            except (OSError, json.JSONDecodeError, RecursionError):
                continue
            if len(keys) > before:
                seen.append(f.name)
    return keys, seen
