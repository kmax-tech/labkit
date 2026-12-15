"""repo — where things are: repo root, an area's protocols, git.

Small questions every gate asks, answered once: an area's protocols, the
repo root by one rule, and git — a git that fails to run raises, it never
reads as "working tree clean".

Two git calls, by what a non-zero exit means:

    git(args, cwd)      the output; None outside a repo; GitError otherwise
    git_run(args, cwd)  the completed process, for commands whose exit code
                        IS the answer (`ls-files --error-unmatch`,
                        `rev-parse --verify`, `show HEAD:path`)

Every git this module starts reads the objects the repository holds under
their own hashes: a replacement (`git replace`) is not followed
(`NO_REPLACE_ENV`). A recorded hash then names the content read, in this
clone as in any other that holds the object.
"""

from __future__ import annotations

import argparse
import fnmatch
import itertools
import os
import re
import subprocess
import tempfile
from collections.abc import Callable, Iterator, Mapping, Sequence
from datetime import datetime
from pathlib import Path, PurePath, PurePosixPath
from typing import Any, TypeVar

from labkit.formats import console, machine_config

GIT_TIMEOUT_S = 20

#: set for every git this module starts: an object is read under its own
#: hash, a replacement (`refs/replace/`, `git replace`) is not followed —
#: git's default follows it, and then a commit's tree, a file at a commit, a
#: blob and the history answer for another object than the hash a record
#: names, in this clone only (a replacement is not cloned)
NO_REPLACE_ENV = {"GIT_NO_REPLACE_OBJECTS": "1"}

T = TypeVar("T")


class GitError(RuntimeError):
    """git could not be run, or failed inside a repository."""


class AmbiguousArea(argparse.ArgumentTypeError):
    """A bare area name more than one area carries (`x` for `01-x` and
    `02-x`). An ArgumentTypeError, so argparse prints its sentence where a
    command parses the area with `type=area_path`; a command that calls
    `area_path` itself refuses with it."""


def area_path(arg: str) -> Path:
    """The area a command argument names: a directory as given, else the
    bare name as `labkit-init exp` prints it — `01-<name>` or `<name>`
    (`areas_named`) — under `experiments/` of the working directory or of
    its repository. Returns the argument unchanged when nothing matches,
    so the caller's "no such area" still speaks. Raises AmbiguousArea
    naming every candidate when more than one area matches: "no such area"
    for a name that exists twice would send the reader looking for a
    missing one."""
    given = Path(arg)
    if given.is_dir() or given.is_absolute() or "/" in arg:
        return given
    hits: set[Path] = set()
    for base in {Path.cwd(), git_root(Path.cwd()) or Path.cwd()}:
        hits.update(p.resolve() for p in areas_named(base / EXPERIMENTS, arg))
    if len(hits) > 1:
        names = ", ".join(sorted(shown(h, Path.cwd()) for h in hits))
        raise AmbiguousArea(
            f"area name {arg!r} matches {len(hits)} areas: {names} — give the "
            f"one you mean by its path or its numbered name"
        )
    return hits.pop() if hits else given


def rel_posix(path: Path, base: Path) -> str:
    """PATH relative to BASE as git names it: `/`-separated, BASE resolved,
    PATH's folders resolved when it does not lie below BASE as written (on
    macOS /var is /private/var) — its last component never: a symbolic
    link is named by its own name, not its target's (report-check names
    the link it refuses). Raises ValueError naming both when PATH does not
    lie below BASE — the caller claimed it does, and the sentence says
    where it lies instead. For a line a person reads, where a path outside
    BASE is shown absolute instead, `shown`."""
    b = base.resolve()
    p = path if path.is_absolute() else path.absolute()
    if not p.is_relative_to(b):
        p = p.parent.resolve() / p.name
    if not p.is_relative_to(b):
        raise ValueError(f"{p} does not lie below {b}")
    return p.relative_to(b).as_posix()


def shown(path: Path, base: Path) -> str:
    """PATH as a report line, a bundle header or a refusal names it: relative
    to BASE when it lies below it, else absolute; both resolved first (on
    macOS /var is /private/var, and a comparison of one resolved and one
    unresolved path finds nothing below), `/`-separated. A key as git
    names it — a link by its own name, loud outside BASE — is `rel_posix`;
    the key a stamp hashes is its own rule (`scope_sha._key`), not a
    display."""
    p, b = path.resolve(), base.resolve()
    return p.relative_to(b).as_posix() if p.is_relative_to(b) else p.as_posix()


def path_beside(target: Path, file: Path) -> str:
    """TARGET as a line inside FILE names it: relative to FILE's directory,
    `/`-separated, `..` where TARGET lies outside it. Nothing is resolved —
    a caller that wants links followed resolves both first
    (`report_blocks.path_from_report`). The one spelling of a path a
    report's block holds (the result block's owner, a handover block's
    protocol, record and audits folder)."""
    return Path(os.path.relpath(target, file.parent)).as_posix()


def next_after_run(protocol: Path, run_id: str) -> str:
    """`commands.next_after_run` under the name the stamped measure scripts
    import (`from labkit.formats.repo import next_after_run`): one
    implementation, in `commands`; this name only forwards to it, so a
    script stamped before the step commands left this module keeps running.
    It goes in a release that announces its end first (CHANGELOG)."""
    # commands imports this module: imported at the call, the one edge back
    # (`tests/test_architecture.py`, FORWARDING_EDGES)
    from labkit.formats.commands import next_after_run as steps_after_run

    return steps_after_run(protocol, run_id)


def no_such_area(area: Path) -> str:
    """The sentence for an area path that is not a directory, the one every
    command refuses with. A relative path resolves against the working
    directory, so the sentence names it and the way back: run from the
    repository root or give the path from there."""
    if area.is_absolute():
        return (
            f"no such area: {area} — give the area's path or its name "
            f"as `labkit-init exp` printed it (01-<name>)"
        )
    return (
        f"no such area: {area} (relative to {Path.cwd()}) — run from the "
        f"repository root or give the path from there, or the area's name as "
        f"`labkit-init exp` printed it (01-<name>)"
    )


def resolve_area(tool: str, given: str | Path) -> Path:
    """The area directory GIVEN names on TOOL's command line, as
    `area_path` resolves it: a directory as written, else a bare name
    under `experiments/`. Raises `console.Refused(TOOL, …)` for a name
    several areas carry (the candidates named) and for anything that is no
    directory (`no_such_area`). The one resolution of an area argument:
    every area command calls it after reading its line, whatever reads
    the line."""
    try:
        area = area_path(str(given))
    except AmbiguousArea as exc:
        raise console.Refused(tool, str(exc)) from exc
    if not area.is_dir():
        raise console.Refused(tool, no_such_area(area))
    return area


#: an area's directory name as `labkit-init exp` prints it: `NN-<slug>`
AREA_NAME = re.compile(r"^(\d+)-(.+)$")


class GivenOnce(argparse.Action):
    """An option that takes one value and is refused, by name, when given
    twice: argparse alone keeps the last value, so `--protocol A
    --protocol B` would run on B without a word. Its default must be None,
    which is how a second giving is told from the first."""

    def __init__(self, option_strings: Sequence[str], dest: str, **kw: Any) -> None:
        """argparse's; raises ValueError for a default other than None."""
        if kw.get("default") is not None:
            raise ValueError(f"GivenOnce: {dest} must default to None")
        super().__init__(option_strings, dest, **kw)

    def __call__(
        self,
        parser: argparse.ArgumentParser,
        namespace: argparse.Namespace,
        values: object,
        option_string: str | None = None,
    ) -> None:
        """Store VALUES; refuse through PARSER when the option holds one."""
        if getattr(namespace, self.dest) is not None:
            parser.error(f"{option_string} given twice — give it once")
        setattr(namespace, self.dest, values)


def area_parser(
    tool: str, description: str, *, protocol: bool = True, epilog: str | None = None
) -> argparse.ArgumentParser:
    """The argparse parser of TOOL's `<AREA> [--protocol PROTOCOL-*.md]`
    command line, for the command to add its own arguments to: the
    positional `area` as written (the command resolves it with
    `resolve_area` after `parse_args`) and, with PROTOCOL, `--protocol`
    (`GivenOnce`). Flags are read as written, not abbreviated. DESCRIPTION and EPILOG are printed as written. A
    refusal is argparse's: `usage: …` and `TOOL: error: …` on stderr,
    exit 2 by SystemExit; `--help` prints and exits 0 the same way."""
    # allow_abbrev off: a flag is read as written, `--proto` is no
    # `--protocol`, as in the hand loops this replaced
    ap = argparse.ArgumentParser(
        prog=tool,
        description=description,
        epilog=epilog,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        allow_abbrev=False,
    )
    ap.add_argument(
        "area",
        metavar="AREA",
        help="the experiment area: its path, or its name as `labkit-init exp` "
        "printed it (01-<name>)",
    )
    if protocol:
        ap.add_argument(
            "--protocol",
            type=Path,
            action=GivenOnce,
            metavar="PROTOCOL-*.md",
            help="the protocol to read (required once the area holds more than one)",
        )
    return ap


def split_area_name(name: str) -> tuple[str | None, str]:
    """(number, slug) of an area directory name; (None, name) when it
    carries no `NN-` prefix."""
    m = AREA_NAME.match(name)
    return (m.group(1), m.group(2)) if m else (None, name)


def area_test_stem(nn: str | None, slug: str) -> str:
    """The stem of an area's test file: `test_<NN>_<slug>`, or `test_<slug>`
    for an area without a number, dashes as underscores — the file the
    scaffolder stamps and preflight runs (`tests/<stem>.py`, split files
    `tests/<stem>_<part>.py`)."""
    return ((f"test_{nn}_" if nn else "test_") + slug).replace("-", "_")


#: the folder of a lab repo that holds its experiment areas
EXPERIMENTS = "experiments"


def file_url_path(url: str) -> Path | None:
    """The local path a `file://` URL names — also after `git+`, as pip and
    a requirement pin write it —; None for any other URL. One reading for a
    lock's ref, an editable install and a pin's source."""
    plain = url.removeprefix("git+")
    return Path(plain.removeprefix("file://")) if plain.startswith("file://") else None


def experiment_areas(root: Path) -> list[Path]:
    """The areas under `experiments/` of ROOT, sorted: every directory named
    `NN-<name>` (`AREA_NAME`), and every other one that holds a protocol
    (`area_protocols`) — an area without a number is an area too, the
    scratch folder `experiments/explore/` without a protocol is none; []
    without the folder."""
    experiments = root / EXPERIMENTS
    if not experiments.is_dir():
        return []
    return sorted(
        p
        for p in experiments.iterdir()
        if p.is_dir() and (AREA_NAME.match(p.name) or area_protocols(p))
    )


def areas_named(experiments: Path, name: str) -> list[Path]:
    """Every area directory under EXPERIMENTS that the bare NAME names,
    sorted: the one called NAME and every `NN-<NAME>` (`AREA_NAME`) — the
    one rule of which areas a name matches, for a command's argument
    (`area_path`, NAME as given) and for the area `labkit-init exp` stamps,
    promotes or restamps (`scaffold.existing_area`, NAME spelled as its
    slug first). [] when EXPERIMENTS is no directory. Read by the grammar,
    not a glob: `[0-9]*-<name>` would also take `02-count-docs` for
    `docs`."""
    if not experiments.is_dir():
        return []
    return sorted(
        p
        for p in experiments.iterdir()
        if p.is_dir() and name in (p.name, split_area_name(p.name)[1])
    )


#: the one name shape of a protocol file, as a glob, as a pattern for a
#: file name inside a longer path pattern, and compiled, unanchored — a
#: whole name is tested with `.fullmatch` (`is_protocol_name`); `[^/]*`
#: as the glob's `*`, so `PROTOCOL-.md` is one on every route
PROTOCOL_GLOB = "PROTOCOL-*.md"
PROTOCOL_FILE = r"PROTOCOL-[^/]*\.md"
PROTOCOL_NAME = re.compile(PROTOCOL_FILE)


def is_protocol_name(name: str) -> bool:
    """Is NAME, a file name without its directory, a protocol's —
    `PROTOCOL-<name>.md` (`PROTOCOL_NAME`)? The one test of the shape; a
    name with a `/` is none."""
    return PROTOCOL_NAME.fullmatch(name) is not None


def protocol_file_name(slug: str) -> str:
    """The file name of the protocol stamped for SLUG, or found under an
    id: `PROTOCOL-<SLUG>.md`."""
    return f"PROTOCOL-{slug}.md"


#: directories a repo-wide scan never reads: nothing under them is a living
#: file of the lab — a protocol copied into `runs/<id>/` or shipped in
#: `.venv/` is a record or a package, not a second protocol. `cache` is the
#: stored model answers (`llm_cache.default_root`, `cache/llm/`): one file per
#: answer, soon hundreds of thousands, and a scan that lists them outruns
#: the stop hook's limit. A name counts at any depth and for every reader of
#: this set and of SKIP_DIRS_AND_OUTPUT: under a directory named `cache`
#: there is no protocol, no place for a report, and no script that enters
#: an area's scope digest or a run's copied code
SKIP_DIRS = frozenset(
    {".git", ".venv", "node_modules", "__pycache__", "runs", "data", "cache"}
)
#: an area's audit evidence directory (`audit_files.DIR` reads it): records,
#: the attempt journal, reviews — no report stands there
EVIDENCE_DIR = "audits"
#: an area's folder for what its scripts write outside a run directory
#: (a start log, rows a later stage reads)
OUTPUT_DIR = "output"
#: directories that hold no code of the lab: SKIP_DIRS and an area's
#: OUTPUT_DIR — what a search for an area's scripts and the copy of a run's
#: untracked code pass over
SKIP_DIRS_AND_OUTPUT = SKIP_DIRS | {OUTPUT_DIR}


def is_protocol_path(rel: PurePath) -> bool:
    """Is REL, a path relative to the repository's root, a protocol of the
    lab — a protocol's name (`is_protocol_name`) under none of SKIP_DIRS?
    A copy under `data/` or `runs/` is none. The test for a path git
    names; `repo_protocols` is the same selection over the tree."""
    return is_protocol_name(rel.name) and not SKIP_DIRS & set(rel.parts[:-1])


def entries_outside_skipped_dirs(root: Path) -> Iterator[Path]:
    """Walk ROOT and yield every entry outside SKIP_DIRS, in no fixed order.

    The one walk behind the repo-wide scans (`repo_protocols`,
    `markdown_files`). An entry is a file, a directory or a symbolic link;
    one whose own name or whose directory above is in SKIP_DIRS is left
    out, the selection `is_protocol_path` makes for one path. A skipped
    directory is not opened: a lab holds thousands of run folders and
    stored answers, and a walk that listed them and dropped the hits
    afterwards took a quarter of a minute per scan. A symbolic link to a
    directory is yielded and not followed.

    Raises:
        OSError: a directory outside SKIP_DIRS cannot be listed.
    """

    def fail(error: OSError) -> None:
        raise error

    for directory, subdirs, names in os.walk(root, onerror=fail):
        # in place: os.walk descends only into what stays in the list
        subdirs[:] = [d for d in subdirs if d not in SKIP_DIRS]
        here = Path(directory)
        for name in itertools.chain(subdirs, names):
            # a file or a link named like a skipped directory is left out too
            if name not in SKIP_DIRS:
                yield here / name


def repo_protocols(root: Path) -> list[Path]:
    """Every protocol anywhere under ROOT, outside SKIP_DIRS, sorted — the
    repo-wide form of `area_protocols`. By name alone: a directory or a
    link named like a protocol is returned too (`protocol_link` refuses a
    link). Raises OSError when a directory outside SKIP_DIRS cannot be
    listed."""
    return sorted(
        p
        for p in entries_outside_skipped_dirs(root)
        if fnmatch.fnmatchcase(p.name, PROTOCOL_GLOB)
    )


def protocols_at(root: Path, rev: str) -> list[Path]:
    """Every protocol the revision REV of the repository ROOT holds, outside
    SKIP_DIRS — the committed form of `repo_protocols` —, sorted by its
    path relative to ROOT. Raises GitError when REV names no state of ROOT
    (`files_at` None) or git fails."""
    names = files_at(root, root, rev)
    if names is None:
        raise GitError(f"{rev[:12]} names no state of the repository {root}")
    return [root / n for n in sorted(names) if is_protocol_path(PurePosixPath(n))]


#: the lab's model file at its repository root: aliases, endpoints, slots
MODELS_TOML = "models.toml"


def lab_root(start: Path) -> Path | None:
    """The nearest directory, START or above, holding `models.toml` — where
    a lab repo's layout starts for the scaffolder and the model backend;
    None when none does. One rule for both."""
    here = start.resolve()
    for d in (here, *here.parents):
        if (d / MODELS_TOML).is_file():
            return d
    return None


def area_protocols(area: Path, *, staged: bool = False) -> list[Path]:
    """Every protocol in the area (`PROTOCOL-*.md` directly in it),
    lexicographic — a list, not a first hit. STAGED lists the index's
    protocols, resolved, and raises ProtocolChoiceError outside a git repo.

    The series rule gives every follow-up its own `PROTOCOL-s<N>-<slug>.md`,
    so an area legitimately holds many. A first hit would pick one of them
    wordlessly, and lexicographic order is not temporal order: in an area
    running s1..s13 it is always s1. A green check against the wrong
    protocol is worse than no check, so the caller must choose.
    """
    if staged:
        root = git_root(area)
        if root is None:
            raise ProtocolChoiceError(f"{area}: no git repository to read the index")
        return [p for p in indexed_protocols(root) if p.parent == area.resolve()]
    return sorted(area.glob(PROTOCOL_GLOB))


def only_protocol(protocols: Sequence[Path]) -> Path | None:
    """The one protocol of PROTOCOLS (an area's, in whichever file state
    the caller read them), None when there are none or several — for a
    caller that then shows or checks nothing. A command that must hold the
    area to one asks `the_protocol`, which refuses instead."""
    return protocols[0] if len(protocols) == 1 else None


def indexed_files(repo: Path) -> list[Path]:
    """Every file git's index holds under REPO, outside SKIP_DIRS, sorted,
    as resolved paths — what the next commit carries (`git ls-files
    --cached`): a file deleted only in the working tree is still here, one
    only in the tree is not. Raises RuntimeError when git fails."""
    r = git_run(["ls-files", "-z", "--cached"], repo)
    if r.returncode != 0:
        raise RuntimeError(f"git ls-files failed in {repo}: {r.stderr.strip()}")
    root = repo.resolve()
    return sorted(
        root / rel
        for rel in r.stdout.split("\0")
        if rel and not SKIP_DIRS & set(Path(rel).parts)
    )


def protocols_in(repo: Path, *, staged: bool) -> list[Path]:
    """Every protocol of REPO as the file state holds it: the index's when
    STAGED (`indexed_protocols`, what the commit carries), else the tree's
    (`repo_protocols`) — the one reader a gate asks for the repo's
    protocols, so the index and the tree are never mixed."""
    return indexed_protocols(repo) if staged else repo_protocols(repo.resolve())


def indexed_protocols(repo: Path) -> list[Path]:
    """Every protocol git's index holds under REPO (`indexed_files`),
    sorted, as resolved paths — the commit's form of `repo_protocols`."""
    return [p for p in indexed_files(repo) if is_protocol_name(p.name)]


#: the suffix of a report the gates hold (`report_hold.report_files`) and
#: a handover may write: exactly `.md`, so a handover never writes where
#: report-check would not look
REPORT_SUFFIX = ".md"


def pending_adoption(protocol: Path) -> Path:
    """Where an adoption keeps PROTOCOL as it stood before, for as long as
    its proposal stands unchecked in the tree (`protocol_fill.adopt`). The
    file outlives only an adoption cut off during its check — a kill skips
    every `finally`, and the proposal would stay in the tree as if it had
    passed. While it stands, report-check refuses, and the next adoption
    puts it back first; the area state says whether it stands
    (`area_state.AreaState.adoption_pending`)."""
    return protocol.with_name(f".{protocol.name}.before-adoption")


def report_place_problem(rel: PurePosixPath) -> str | None:
    """Why REL, a path relative to the repository root, is no place a
    report may stand — or None when it is: a protocol file is no report, a
    file that is not Markdown (REPORT_SUFFIX) takes no result or handover
    block, under one of SKIP_DIRS (`runs/`, `data/`, …) no gate holds a
    report, and under EVIDENCE_DIR (`audits/`) it would stand among the
    evidence. The one rule for the head's `report` field
    (`protocol_block.report_field`), the gates' held places
    (`report_hold.held_place`, `report_files`) and the reports a former
    registration named (`registered_report.formerly_registering`) and the
    handover's report (`handovers.report_destination`)."""
    if is_protocol_name(rel.name):
        return "a protocol is no report; the report is the file that carries this protocol's result block"
    if rel.suffix != REPORT_SUFFIX:
        return f"a Markdown file ({REPORT_SUFFIX}); only such a file takes a result or a handover block"
    if SKIP_DIRS & set(rel.parts):
        return f"a place no gate holds a report at: under {', '.join(sorted(SKIP_DIRS & set(rel.parts)))}/"
    if EVIDENCE_DIR in rel.parts[:-1]:
        return f"a place among the audit evidence: under {EVIDENCE_DIR}/"
    return None


def report_place(rel: PurePosixPath) -> bool:
    """Is REL (relative to the repository root) a place a report may stand
    (`report_place_problem` None)?"""
    return report_place_problem(rel) is None


def protocol_link(path: Path, state: str) -> str:
    """The refusal of PATH, a protocol that is a symbolic link in STATE
    ("tree" or "index"). A protocol is a regular file: the tree's reader
    follows a link and the index's reads the name it stores, so the stop
    and the commit would judge different text."""
    return (
        f"{path}: a protocol must be a regular file, not a symbolic link (in the "
        f"{state}) — the stop would read the file it names and the commit the "
        "link itself; put the file there instead of the link"
    )


def protocol_links(
    repo: Path, protocols: list[Path], *, staged: bool
) -> dict[Path, str]:
    """Each of PROTOCOLS that is a symbolic link in the tree or, STAGED, in
    git's index (`indexed_links`, one listing), broken or not, → its refusal
    (`protocol_link`). Raises RuntimeError when git fails."""
    if staged:
        held = set(indexed_links(repo))
        return {p: protocol_link(p, "index") for p in protocols if own_path(p) in held}
    return {p: protocol_link(p, "tree") for p in protocols if p.is_symlink()}


def under_root(root: Path, path: Path) -> bool:
    """Does ROOT hold PATH (ROOT resolved, PATH at its own path,
    `own_path`)? A membership test for a gate that is given paths from
    anywhere — the stop hook's changed paths, a test's temporary area —
    and reads only those of its repo. A symbolic link is where it lies: a
    link in the repo to a file outside is held, a link outside to a file
    in the repo is not."""
    return own_path(path).is_relative_to(root.resolve())


def resolves_under(root: Path, path: Path) -> bool:
    """Do PATH's bytes lie in ROOT — PATH resolved, every link followed?
    The counterpart of `under_root`, which keeps a link where it lies: a
    link in the repo to a file outside is not held here. The question git
    can answer for a data source: what lies outside ROOT it can neither
    track nor ignore (`file_record_check.source_finding`)."""
    return path.resolve().is_relative_to(root.resolve())


def as_written_below(given: Path, home: Path) -> str | None:
    """GIVEN relative to the folder HOME, `/`-separated, the part below
    HOME as written: GIVEN is made absolute lexically (`os.path.abspath`,
    no link followed), and its nearest folder that resolves to HOME's
    resolved path is HOME, however the prefix is spelled (`/var` or
    `/private/var` on macOS, a link to the repo). Below it nothing is
    resolved, so a link on the way — a `data/` link, a file that is a
    link — stays as written. None when no folder above GIVEN is HOME
    (HOME itself included). The path an `[[evidence_file]]` and a run's
    input are bound to: what is read again later is read through the same
    links."""
    target = Path(os.path.abspath(given))
    resolved_home = home.resolve()
    folder = next((a for a in target.parents if a.resolve() == resolved_home), None)
    return None if folder is None else target.relative_to(folder).as_posix()


def own_path(path: Path) -> Path:
    """PATH with its directory resolved and its own name kept: a symbolic
    link stays the link, where `resolve()` would give the file it names.
    The path git keeps an entry under, and the one a gate tests before it
    reads through a link (`report_hold.report_files`)."""
    return path.parent.resolve() / path.name


#: the revision `text_at` reads the index as
INDEX_REV = ""


def text_at(repo: Path, path: Path, rev: str = INDEX_REV) -> str | None:
    """PATH's content as git holds it at REV under REPO — the index when
    REV is INDEX_REV (`git show :path`, what a commit now would carry),
    else that revision's (`HEAD:path`: the last commit's). None when that
    state does not hold the file (untracked, staged as deleted, new since
    HEAD) or there is no such revision (an unborn branch). PATH must lie
    under REPO. The entry at PATH's own path (`own_path`): a link in the
    working tree is not followed, and a symbolic link git holds reads as
    the target it stores (`indexed_links` names those). The one reading of
    a file at a git state: the pre-commit's declaration, the citing report
    as the index holds it, the protocol as HEAD last committed it. Raises
    UnicodeDecodeError naming `REV:path` when the bytes are not UTF-8."""
    rel = own_path(path).relative_to(repo.resolve()).as_posix()
    try:
        r = git_run(["show", f"{rev}:{rel}"], repo)
    except UnicodeDecodeError as exc:
        raise not_text(exc, f"{rev}:{rel}") from exc
    return r.stdout if r.returncode == 0 else None


def ever_committed(repo: Path, path: Path) -> bool:
    """Whether a commit in the history git has of HEAD under REPO contains
    a file at PATH's own path (`own_path`). False says only that: none of
    the available commits does — no commit yet, no git repository, a
    shallow clone's cut history, and a file written and removed without a
    commit in between all read False."""
    rel = own_path(path).relative_to(repo.resolve()).as_posix()
    r = git_run(["log", "-1", "--format=%H", "--", rel], repo)
    return r.returncode == 0 and bool(r.stdout.strip())


#: the way back when git cannot read objects a check needs — a journal, an
#: evidence comparison, a history: the objects first, then the check again.
#: One sentence for every gate; whether a finding is a check not executed is
#: said by the finding's own field, never read off this text
UNREAD_OBJECTS_WAY = (
    "restore the repository's missing objects (`git fsck` names them; a clone "
    "that holds them `git fetch`es them), then run the check again"
)


def unreadable_at(repo: Path, path: Path, rev: str) -> str:
    """Git's words when it cannot read PATH at REV (a revision: a sha,
    HEAD; or INDEX_REV) in REPO — its tree, or the file it lists there; ""
    when the state reads and does not hold PATH. Exit codes decide, not
    words. A revision that does not resolve (HEAD of a branch with no
    commit yet) holds nothing: "". For a reader of `text_at`, whose None is
    both "absent" and "git failed" (`protocol_history.committed_at`, the
    run's start check, the attempt journal)."""
    rel = own_path(path).relative_to(repo.resolve()).as_posix()
    if rev == INDEX_REV:
        listed = git_run(["ls-files", "-s", "--", rel], repo)
    elif git_run(["rev-parse", "--verify", "--quiet", rev], repo).returncode != 0:
        return ""
    else:
        listed = git_run(["ls-tree", rev, "--", rel], repo)
    if listed.returncode != 0:
        return (
            " ".join(listed.stderr.split()) or f"git ls-tree exits {listed.returncode}"
        )
    if not listed.stdout.strip():
        return ""
    shown = git_run(["show", f"{rev}:{rel}"], repo)
    return " ".join(shown.stderr.split()) or f"git show exits {shown.returncode}"


def state_holds(repo: Path, path: Path, *, staged: bool) -> bool:
    """Does the state hold PATH — the index (`text_at`) when STAGED, else
    the working tree (the file exists)? The one test a gate makes before
    it holds a file's absence against a registration."""
    return (text_at(repo, path) is not None) if staged else path.exists()


def tracked(repo: Path, path: Path) -> bool:
    """Is PATH tracked in REPO (`git ls-files --error-unmatch`)? The exit
    code is the answer — for a directory, yes once one file under it is
    (`tracked_under` holds a directory file by file)."""
    return git_run(["ls-files", "--error-unmatch", str(path)], repo).returncode == 0


def tracked_under(repo: Path, base: Path) -> set[Path]:
    """Every file git tracks under BASE (resolved) in REPO, as REPO joined
    with git's path. Raises GitError when git fails."""
    listed = git_run(["ls-files", "-z", "--", str(base)], repo)
    if listed.returncode != 0:
        raise GitError(f"git ls-files in {repo}: {listed.stderr.strip()}")
    return {repo / p for p in listed.stdout.split("\0") if p}


def path_kind(path: Path) -> str | None:
    """What stands at PATH in the tree: "file", "dir", or None for nothing
    — the one existence test a check makes of a source or an output it
    names."""
    if path.is_file():
        return "file"
    if path.is_dir():
        return "dir"
    return None


def file_text(path: Path) -> str | None:
    """The text of the file at PATH in the working tree, None when no file
    stands there — for a file a gate reaches outside every area or every
    repository (a link's end, a results note named on the command line).
    Raises UnicodeDecodeError when its bytes are not UTF-8."""
    return path.read_text(encoding="utf-8") if path.is_file() else None


def ignoring_rules(repo: Path, paths: list[Path]) -> dict[Path, str]:
    """Each of PATHS in REPO that git ignores, as `own_path` gives it, with
    the rule that ignores it as `git check-ignore -v` names it
    (`<file>:<line>:<pattern>`); {} when no rule ignores one. A path outside
    REPO is left out: no rule of REPO's applies, and check-ignore refuses
    it. Raises GitError when git fails."""
    inside = [p for p in (own_path(p) for p in paths) if repo in p.parents]
    if not inside:
        return {}
    r = git_run(
        ["check-ignore", "-v", "-z", "--stdin"],
        repo,
        stdin="".join(f"{p}\0" for p in inside),
    )
    if r.returncode not in (0, 1):  # 1: no path is ignored
        raise GitError(f"git check-ignore in {repo}: {r.stderr.strip()}")
    # -z -v: four fields per matched path — rule file, line, pattern, path;
    # a pattern starting with `!` matched to un-ignore the path, so it is no
    # rule that ignores it
    fields = r.stdout.split("\0")
    records = [fields[i : i + 4] for i in range(0, len(fields) - 3, 4)]
    return {
        own_path(repo / rec[3]): ":".join(rec[:3])
        for rec in records
        if not rec[2].startswith("!")
    }


def markdown_files(root: Path) -> list[Path]:
    """Every Markdown file under ROOT in the working tree, outside
    SKIP_DIRS, sorted — the walk behind the reports a state holds
    (`report_hold.state_reports`). One under `runs/`, `data/` or another
    of SKIP_DIRS is not returned: no report stands there
    (`report_place_problem`). By name alone, a directory named `*.md`
    included; which of the entries returned is a report's place is
    `report_place`'s question. Raises OSError when a directory outside
    SKIP_DIRS cannot be listed."""
    return sorted(
        p for p in entries_outside_skipped_dirs(root) if p.name.endswith(REPORT_SUFFIX)
    )


def state_text(repo: Path, path: Path, *, staged: bool) -> str | None:
    """PATH's own entry as a gate's state holds it: the index when STAGED
    (`text_at`), else the working tree — in both a file's content, and for
    a symbolic link the target it stores, not the file it points to; None
    when that state does not hold the file. The one reading of a file in
    "the tree or the index" (report-check, the handover, the hooks). Raises
    UnicodeDecodeError naming PATH when the bytes are not UTF-8."""
    if staged:
        return text_at(repo, path)
    if path.is_symlink():
        return os.readlink(path)
    if not path.is_file():
        return None
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise not_text(exc, str(path)) from exc


def not_text(exc: UnicodeDecodeError, where: str) -> UnicodeDecodeError:
    """EXC with "in WHERE" appended to its reason: still a UnicodeError for
    every caller that catches one, and its sentence names the file that did
    not decode. WHERE is that file's name, or a sentence that locates it
    and may carry the way out (`provenance.describe_data`)."""
    return UnicodeDecodeError(
        exc.encoding, exc.object, exc.start, exc.end, f"{exc.reason} in {where}"
    )


#: git's mode of a symbolic link (`git ls-files --stage`)
LINK_MODE = "120000"


def indexed_links(repo: Path) -> dict[Path, str]:
    """Every symbolic link git's index holds under REPO, as its own path
    (under REPO resolved) → the target it stores, as stored (`../x.md`, an
    absolute path) — what a commit now would carry where `indexed_files`
    names a file. One listing of the index and one read per link. Raises
    RuntimeError when git fails."""
    r = git_run(["ls-files", "--stage", "-z"], repo)
    if r.returncode != 0:
        raise RuntimeError(f"git ls-files --stage failed in {repo}: {r.stderr.strip()}")
    root = repo.resolve()
    out: dict[Path, str] = {}
    for entry in r.stdout.split("\0"):
        meta, _, rel = entry.partition("\t")
        if not rel or meta.split(" ")[0] != LINK_MODE:
            continue
        out[root / rel] = blob_text(repo, meta.split(" ")[1])
    return out


def state_link(
    repo: Path,
    path: Path,
    *,
    staged: bool,
    index_links: dict[Path, str] | None = None,
) -> str | None:
    """The target PATH (its own path, `repo.own_path`) stores when the
    gate's state holds it as a symbolic link — the index's when STAGED
    (`indexed_links`; INDEX_LINKS when the caller listed them
    already), else the working tree's — None for a regular file or none.
    The one answer to "is this file a link" in a file state."""
    if staged:
        links = index_links if index_links is not None else indexed_links(repo)
        return links.get(path)
    return os.readlink(path) if path.is_symlink() else None


def linked_file(path: Path, link_target: str) -> Path:
    """The file a symbolic link at PATH storing LINK_TARGET points to:
    LINK_TARGET read against PATH's directory, `..` taken by its text — as
    a checkout of the commit resolves it."""
    return Path(os.path.normpath(path.parent / link_target))


def link_end(
    repo: Path,
    path: Path,
    *,
    staged: bool,
    index_links: dict[Path, str] | None = None,
) -> Path | None:
    """The file a chain of symbolic links starting at PATH ends at: in the
    tree as the system follows it; STAGED, hop by hop through the index's
    links (INDEX_LINKS, `indexed_links`) while the chain stays in REPO,
    then as the disk holds it. None when the chain runs in a circle."""
    if not staged:
        try:
            return Path(os.path.realpath(path, strict=True))
        except FileNotFoundError:  # a dangling link: where it points
            return Path(os.path.realpath(path))
        except OSError:  # a circle
            return None
    links = index_links if index_links is not None else indexed_links(repo)
    seen = {path}
    file = linked_file(path, links[path]) if path in links else path
    while file not in seen:
        if not under_root(repo, file) or file not in links:
            return file
        seen.add(file)
        file = linked_file(file, links[file])
    return None


def indexed_blobs(repo: Path, folder: Path) -> dict[Path, str]:
    """Index files below FOLDER and their blob ids, without decoding bytes.

    Raise GitError for an unmerged entry or a failed listing. Binary or
    malformed evidence can therefore be fingerprinted without parsing it.
    """
    rel = own_path(folder).relative_to(repo.resolve()).as_posix()
    result = git_run(["ls-files", "--stage", "-z", "--", rel], repo)
    if result.returncode:
        raise GitError(f"git ls-files in {repo}: {result.stderr.strip()}")
    out: dict[Path, str] = {}
    for entry in result.stdout.split("\0"):
        if not entry:
            continue
        meta, name = entry.split("\t", 1)
        mode, sha, stage = meta.split()
        if stage != "0" or mode == LINK_MODE:
            raise GitError(f"{name}: evidence must be a regular, merged index file")
        out[repo.resolve() / name] = sha
    return out


def blob_text(repo: Path, sha: str) -> str:
    """The text of blob SHA in REPO's object store (`git cat-file blob`).
    Read once per command when SHA is a full hash (`_once_by_hash`).
    Raises RuntimeError when git cannot read it."""

    def read() -> str:
        blob = git_run(["cat-file", "blob", sha], repo)
        if blob.returncode != 0:
            raise RuntimeError(
                f"git cat-file blob {sha} failed in {repo}: {blob.stderr.strip()}"
            )
        return blob.stdout

    return _once_by_hash(("blob_text", sha), repo, sha, read)


def blob_bytes(repo: Path, sha: str) -> bytes:
    """The bytes of blob SHA in REPO's object store (`git cat-file blob`),
    as git stores them — no end-of-line or filter conversion. Read once
    per command when SHA is a full hash (`_once_by_hash`). Raises GitError
    when git cannot run, RuntimeError when it cannot read the blob,
    `machine_config.MachineConfigError` when the machine's settings name no
    git program that can be started."""
    args = ["cat-file", "blob", sha]

    def read() -> bytes:
        try:
            blob = subprocess.run(
                [machine_config.git_program(), *args],
                cwd=repo,
                capture_output=True,
                timeout=GIT_TIMEOUT_S,
                env=_git_env(None),
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise GitError(f"git {' '.join(args)} in {repo}: {exc}") from exc
        if blob.returncode != 0:
            raise RuntimeError(
                f"git {' '.join(args)} failed in {repo}: "
                f"{blob.stderr.decode('utf-8', 'replace').strip()}"
            )
        return blob.stdout

    return _once_by_hash(("blob_bytes", sha), repo, sha, read)


def blobs_in_history(repo: Path, path: Path) -> list[tuple[str, str]]:
    """(commit, blob id) for each distinct content PATH had in a commit any
    ref of REPO reaches, newest commit first, each content once with the
    newest commit that changed PATH to it. A commit that deleted PATH adds
    nothing; renames are not followed. PATH must lie under REPO. [] for a
    path never committed and a repository without a commit. Raises
    RuntimeError when git fails."""
    if not head_sha(repo):
        return []
    rel = rel_posix(path, repo)
    args = ["log", "--all", "--format=%H", "--", rel]
    log = git_run(args, repo)
    if log.returncode != 0:
        raise RuntimeError(
            f"git {' '.join(args)} failed in {repo}: {log.stderr.strip()}"
        )
    found: list[tuple[str, str]] = []
    seen: set[str] = set()
    for commit in log.stdout.split():
        blob = git_run(["rev-parse", "--verify", "--quiet", f"{commit}:{rel}"], repo)
        sha = blob.stdout.strip()
        if blob.returncode == 0 and sha and sha not in seen:
            seen.add(sha)
            found.append((commit, sha))
    return found


def first_added(repo: Path, path: Path) -> tuple[str, Path] | None:
    """(commit, path then): the one commit under REPO that added PATH,
    followed back through renames (`git log --follow`), and the path PATH
    had there. None when that is not one commit: PATH never committed,
    deleted and added again (its history holds two beginnings), or a
    shallow clone (its oldest commit shows every file as added). PATH must
    lie under REPO. Raises RuntimeError when git fails."""
    if not head_sha(repo):
        return None
    shallow = git_run(["rev-parse", "--is-shallow-repository"], repo)
    if shallow.returncode != 0 or shallow.stdout.strip() != "false":
        return None
    rel = rel_posix(path, repo)
    args = ["log", "--follow", "--name-status", "--format=%x00%H", "--", rel]
    r = git_run(args, repo)
    if r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed in {repo}: {r.stderr.strip()}")
    # one entry per commit, newest first: its hash, then the status line
    # of the followed file, tab-separated (`A\tpath`, `R100\told\tnew`);
    # a path git quotes (unusual characters) reads nowhere — no evidence
    entries = []
    for chunk in r.stdout.split("\0"):
        lines = [ln for ln in chunk.splitlines() if ln]
        if lines:
            entries.append((lines[0], lines[1].split("\t") if len(lines) > 1 else []))
    statuses = [fields[0][:1] for _, fields in entries if fields]
    if not entries or statuses.count("A") != 1 or "D" in statuses:
        return None
    commit, fields = entries[-1]
    if len(fields) != 2 or fields[0] != "A":
        return None
    return commit, repo / fields[1]


#: the options a run's patch is written with: every file in full (binary
#: ones too), whatever the user's diff settings say — so it applies again
TREE_PATCH_ARGS = (
    "diff",
    "--binary",
    "--full-index",
    "--no-color",
    "--no-ext-diff",
    "--no-textconv",
    "--no-relative",
    "--src-prefix=a/",
    "--dst-prefix=b/",
    "HEAD",
)


def tree_patch(cwd: Path, paths: Sequence[str] | None = None) -> str:
    """The working tree's tracked changes against HEAD as a patch that
    applies again (TREE_PATCH_ARGS), unstripped — whole, or with PATHS
    only the changes of those paths, each relative to the repository's
    root and taken literally. Which paths a run keeps as its
    `uncommitted.patch`: `tree_changes.code_patch`. Raises GitError when
    git fails."""
    # every path travels on git's command line: a list long enough to
    # pass the system's limit fails there, so a caller names paths only
    # when it leaves some out
    narrowed = [] if paths is None else ["--", *(f":(top,literal){p}" for p in paths)]
    r = git_run([*TREE_PATCH_ARGS, *narrowed], cwd)
    if r.returncode != 0:
        raise GitError(f"git diff HEAD in {cwd}: {r.stderr.strip()}")
    return r.stdout


def blobs_then(
    repo: Path, commit: str, patch: str, paths: list[Path]
) -> dict[Path, str | None]:
    """The blob id each of PATHS had in the working tree a run started
    from: COMMIT's tree with the part of PATCH (the run's `git diff HEAD`,
    "" when its tree was clean) that touches PATHS applied — read in a
    temporary index, the repository's own index untouched; the blobs land
    in the object store, so `git cat-file blob <id>` restores one. PATCH
    is read as `tree_patch` writes it (TREE_PATCH_ARGS, unstripped): a
    patch in another form — coloured, without the a/ b/ prefixes, its
    trailing blank lines stripped — is not applied and raises. None for a
    path that tree lacks: untracked when the run started, or not yet there. PATHS lie in
    REPO's own tree. Raises GitError when COMMIT is no commit of REPO or
    the part of PATCH for PATHS does not apply to it."""
    rels = {rel_posix(p, repo): p for p in paths}
    includes = [f"--include={rel}" for rel in rels]
    listed = _in_index_then(
        repo, commit, patch, includes, ["ls-files", "-s", "-z", "--", *rels]
    )
    found: dict[Path, str | None] = dict.fromkeys(rels.values())
    for entry in listed.split("\0"):
        if entry:
            meta, _, rel = entry.partition("\t")
            if rel in rels:
                found[rels[rel]] = meta.split()[1]
    return found


def tree_then(repo: Path, commit: str, patch: str) -> str:
    """The tree id of the working tree a run started from: COMMIT's tree
    with PATCH (the run's `git diff HEAD`, "" when its tree was clean)
    applied whole, read as `blobs_then` reads it, in a temporary index; the
    tree lands in the object store, so `git diff` compares two such trees.
    Files git did not track then are not in it. Raises GitError when COMMIT
    is no commit of REPO or PATCH does not apply to it."""
    return _in_index_then(repo, commit, patch, [], ["write-tree"]).strip()


def _in_index_then(
    repo: Path, commit: str, patch: str, includes: list[str], last: list[str]
) -> str:
    """The output of git LAST run on a temporary index holding COMMIT's tree
    with PATCH applied (only the paths INCLUDES names, `git apply
    --include`; all when empty) — the one reading of a run's tree then,
    shared by `blobs_then` and `tree_then`. Built once per command for the
    same COMMIT (a full hash), PATCH, INCLUDES and LAST (`_once_by_hash`):
    the objects the first build wrote stay in the object store. Raises
    GitError naming the step that failed."""
    key = ("in_index_then", commit, patch, tuple(includes), tuple(last))
    return _once_by_hash(
        key,
        repo,
        commit,
        lambda: _build_index_then(repo, commit, patch, includes, last),
    )


def _build_index_then(
    repo: Path, commit: str, patch: str, includes: list[str], last: list[str]
) -> str:
    """`_in_index_then`'s answer, built anew: the temporary index, PATCH
    applied, LAST run on it. A PATCH with a file header that lacks the a/
    b/ prefixes raises before git is asked: git would strip the first
    folder of each path instead, and with INCLUDES apply nothing and say
    nothing."""
    unprefixed = [
        line
        for line in patch.split("\n")  # not splitlines: \f and \x85 end no line
        if line.startswith("diff --git ")
        and not line.startswith(("diff --git a/", 'diff --git "a/'))
    ]
    if unprefixed:
        raise GitError(
            f"git apply at {commit[:12]}: the patch is not as a run writes it "
            f"(`{unprefixed[0]}` lacks the a/ b/ prefixes), so it is not applied"
        )
    with tempfile.TemporaryDirectory() as tmp:
        env = {"GIT_INDEX_FILE": str(Path(tmp) / "index")}
        steps: list[tuple[list[str], str | None]] = [(["read-tree", commit], None)]
        if patch.strip():
            # the two settings of the person's git a patch of `tree_patch`
            # still depends on: `apply.whitespace` here at the reading, and
            # `diff.context` at the writing (0 writes hunks without context,
            # which git applies only with --unidiff-zero)
            steps.append(
                (
                    [
                        "-c",
                        "apply.whitespace=nowarn",
                        "apply",
                        "--cached",
                        "--unidiff-zero",
                        *includes,
                        "-",
                    ],
                    patch,
                )
            )
        steps.append((last, None))
        out = ""
        for args, stdin in steps:
            r = git_run(args, repo, env=env, stdin=stdin)
            if r.returncode != 0:
                step = args[2] if args[0] == "-c" else args[0]
                raise GitError(f"git {step} at {commit[:12]}: {r.stderr.strip()}")
            out = r.stdout
    return out


#: the options two trees are compared with: plain text whatever the user's
#: diff settings say
TREE_DIFF_ARGS = ("diff", "--no-color", "--no-ext-diff", "--no-textconv")


def tree_diff(
    repo: Path, old: str, new: str, pathspecs: list[str], *, stat: bool = False
) -> str:
    """How tree NEW differs from tree OLD within PATHSPECS (git's pathspec
    magic, `:(exclude)…` included): the unified diff, or with STAT git's
    per-file summary (`--stat`, every file listed, no width cut). "" when
    they do not differ there. Raises GitError when git fails."""
    form = ["--stat=1000,800", "--stat-count=100000"] if stat else []
    args = [*TREE_DIFF_ARGS, *form, old, new, "--", *pathspecs]
    r = git_run(args, repo)
    if r.returncode != 0:
        raise GitError(f"git diff {old[:12]} {new[:12]}: {r.stderr.strip()}")
    return r.stdout


def blobs_now(repo: Path, paths: list[Path]) -> dict[Path, str]:
    """The blob id each of PATHS (existing files under REPO) would have if
    added now (`git hash-object`, the repository's filters applied as
    `git add` applies them). Raises GitError when git fails."""
    if not paths:
        return {}
    r = git_run(["hash-object", "--", *(str(p) for p in paths)], repo)
    if r.returncode != 0:
        raise GitError(f"git hash-object in {repo}: {r.stderr.strip()}")
    return dict(zip(paths, r.stdout.split(), strict=True))


def text_blob(repo: Path, path: Path, text: str) -> str:
    """The blob id git gives TEXT as the content of PATH under REPO
    (`git hash-object --stdin --path`, the filters applied as for PATH) —
    what `blobs_now` gives a file at PATH holding TEXT. Raises GitError
    when git fails."""
    r = git_run(["hash-object", "--stdin", f"--path={path}"], repo, stdin=text)
    if r.returncode != 0:
        raise GitError(f"git hash-object --stdin in {repo}: {r.stderr.strip()}")
    return r.stdout.strip()


def find_area(
    path: Path, stop: Path | None = None, protocols: list[Path] | None = None
) -> Path | None:
    """The nearest directory above PATH holding a PROTOCOL-*.md, or None;
    the walk ends at STOP (the repo root) without leaving it. PATH is taken
    where it lies (`own_path`): a symbolic link belongs to the area of its
    directory, not to the area of the file it names — a caller that wants
    the target's area passes the resolved path. PROTOCOLS,
    when given (resolved paths, such as `indexed_protocols`), are the
    protocols that make a directory an area instead of the working tree's."""
    homes = None if protocols is None else {p.parent for p in protocols}
    for d in own_path(path).parents:
        if (d in homes) if homes is not None else area_protocols(d):
            return d
        if stop is not None and d == stop.resolve():
            return None
    return None


def areas_of(
    paths: list[Path], stop: Path, protocols: list[Path] | None = None
) -> list[Path]:
    """The areas PATHS touch, each once, in path order: the nearest area
    above each path (`find_area`, the walk ends at STOP without leaving it);
    a path under no area contributes nothing. The first step of
    `scope_sha.areas_touched`, which is the one answer the gates ask (it
    adds the areas a declared scope, a validation or a shared import
    reaches); PROTOCOLS as in `find_area`. A path's area depends only on its
    directory, so each directory is searched once."""
    out: list[Path] = []
    by_directory: dict[Path, Path | None] = {}
    for path in paths:
        if path.parent not in by_directory:
            by_directory[path.parent] = find_area(path, stop=stop, protocols=protocols)
        area = by_directory[path.parent]
        if area is not None and area not in out:
            out.append(area)
    return out


def git_root(path: Path) -> Path | None:
    """The nearest ancestor (or `path`) holding `.git`; None outside a repo."""
    base = path if path.is_dir() else path.parent
    for parent in [base.resolve(), *base.resolve().parents]:
        if (parent / ".git").exists():
            return parent
    return None


def layout_root(path: Path) -> Path:
    """Where an area's repo layout starts: the git root, else the nearest
    ancestor with `CLAUDE.md` or `tests/` (a freshly stamped tree before
    `git init`), else `path` itself."""
    root = git_root(path)
    if root is not None:
        return root
    base = (path if path.is_dir() else path.parent).resolve()  # "." has no parents
    for parent in [base, *base.parents]:
        if (parent / "CLAUDE.md").is_file() or (parent / "tests").is_dir():
            return parent
    return base


def _git_env(added: Mapping[str, str] | None) -> dict[str, str]:
    """The environment of a git this module starts: the process's own as it
    is now, ADDED over it, `NO_REPLACE_ENV` over both."""
    return {**os.environ, **(added or {}), **NO_REPLACE_ENV}


#: the git subcommands whose answer reads refs, the index and objects only,
#: never the working tree — given the conditions of `_reads_the_store_only`
_STORE_READERS = frozenset(
    {
        "rev-parse",
        "rev-list",
        "merge-base",
        "cat-file",
        "ls-tree",
        "log",
        "show",
        "diff-tree",
        "ls-files",
        "diff",
    }
)
#: the only options `ls-files` and `diff` may carry for their answer to be
#: kept: both read the working tree under options a list of exclusions
#: would miss (`ls-files --eol`, bundled `-om`, git's abbreviations)
_INDEX_READER_OPTIONS = {
    "ls-files": frozenset({"-z", "-s", "--stage", "-c", "--cached", "--full-name"}),
    "diff": frozenset(
        {
            "--cached",
            "--staged",
            "--name-only",
            "--name-status",
            "-z",
            "--no-renames",
            "--quiet",
            "--exit-code",
            "--numstat",
            "--no-ext-diff",
            "--no-textconv",
            "--no-color",
            "--diff-filter",
        }
    ),
}
#: options that read refs other than HEAD's line, the reflog, or the clock:
#: what `_store_state` does not see change. A date given as `@<seconds>`
#: does not read the clock and is no reason to refuse
_OTHER_STATE_OPTIONS = (
    "--all",
    "--branches",
    "--tags",
    "--remotes",
    "--glob",
    "--exclude",
    "--reflog",
    "--walk-reflogs",
    "-g",
)
_DATE_OPTIONS = ("--since", "--until", "--after", "--before", "--max-age", "--min-age")
#: a revision whose meaning is fixed by HEAD, the index or a full hash:
#: HEAD or a full hash with ~ and ^ steps, a range of two, or a path read
#: from one of them or from the index (`:path`)
_REV = re.compile(
    r"(?:(?:HEAD|[0-9a-f]{40}|[0-9a-f]{64})(?:[~^]\d*)*)?"
    r"(?:\.\.\.?(?:HEAD|[0-9a-f]{40}|[0-9a-f]{64})(?:[~^]\d*)*|:.*)?"
)


def _names_option(word: str, options: Sequence[str]) -> bool:
    """Whether the option WORD (its name before `=`) is one of OPTIONS or,
    for a long option, an abbreviation git accepts for one of them."""
    name = word.split("=", 1)[0]
    if name in options:
        return True
    return (
        name.startswith("--")
        and len(name) > 3
        and any(o.startswith(name) for o in options)
    )


def _reads_the_store_only(args: list[str]) -> bool:
    """Whether git ARGS answer from refs, the index and objects alone, so
    that `_store_state` sees every change of what they read: a subcommand
    of `_STORE_READERS`; for `ls-files` and `diff` no option outside
    `_INDEX_READER_OPTIONS`; no option of `_OTHER_STATE_OPTIONS`, and a
    date option only as `@<seconds>`; every word before `--` that is no
    option a revision of `_REV`, none searching every ref (`:/text`); a
    `diff` only with `--cached` or two such revisions (else it reads the
    tree)."""
    if not args or args[0] not in _STORE_READERS:
        return False
    words = console.split_command(args[1:])[0]
    options = [w for w in words if w.startswith("-")]
    allowed = _INDEX_READER_OPTIONS.get(args[0])
    if allowed is not None and any(w.split("=", 1)[0] not in allowed for w in options):
        return False
    if any(_names_option(w, _OTHER_STATE_OPTIONS) for w in options):
        return False
    if any(
        _names_option(w, _DATE_OPTIONS) and not w.split("=", 1)[-1].startswith("@")
        for w in options
    ):
        return False
    revisions = [w for w in words if not w.startswith("-")]
    if not all(w and _REV.fullmatch(w) and not w.startswith(":/") for w in revisions):
        return False
    if args[0] == "diff":
        return "--cached" in words or "--staged" in words or len(revisions) >= 2
    return True


def _store_state(cwd: Path, env: Mapping[str, str]) -> tuple[object, ...] | None:
    """What an answer of `_reads_the_store_only` rests on under CWD: inode,
    change time and size of HEAD, the branch it names, `packed-refs` and
    the index git reads (`GIT_INDEX_FILE` when set) — git replaces each by
    renaming a new file over it. None outside a repository or when HEAD
    does not read. The limit: two rewrites of one file to the same size
    within one tick of the file system's clock, the second reusing the
    first's inode, look unchanged. Asks git where the repository is once per
    command (`console.once_per_command`): that does not move while one
    runs."""

    def where() -> tuple[str, str] | None:
        r = _git_run(
            ["rev-parse", "--absolute-git-dir", "--git-common-dir"],
            cwd,
            GIT_TIMEOUT_S,
            env,
            None,
        )
        lines = r.stdout.split("\n")
        return (lines[0], lines[1]) if r.returncode == 0 and len(lines) > 1 else None

    found = console.once_per_command(
        ("git-dirs", str(cwd), env.get("GIT_DIR", "")),
        where,
        keep=lambda w: w is not None,
    )
    if found is None:
        return None
    own = Path(found[0])
    common = Path(found[1]) if Path(found[1]).is_absolute() else cwd / found[1]
    try:
        head = (own / "HEAD").read_text(encoding="utf-8").strip()
    except OSError:
        return None
    index = Path(env["GIT_INDEX_FILE"]) if env.get("GIT_INDEX_FILE") else own / "index"
    if not index.is_absolute():
        index = cwd / index
    files_read = [own / "HEAD", common / "packed-refs", index]
    if head.startswith("ref: "):
        files_read.append(common / head[len("ref: ") :])
    state: list[object] = [head]
    for f in files_read:
        try:
            s = f.stat()
            state.append((str(f), s.st_ino, s.st_mtime_ns, s.st_size))
        except FileNotFoundError:
            state.append((str(f), None))
    return tuple(state)


def git_run(
    args: list[str],
    cwd: Path,
    timeout: float = GIT_TIMEOUT_S,
    env: Mapping[str, str] | None = None,
    stdin: str | None = None,
) -> subprocess.CompletedProcess[str]:
    """`_git_run` once per command for a question whose answer reads refs,
    the index and objects only (`_reads_the_store_only`): asked again when
    HEAD, its branch, `packed-refs` or the index changed since
    (`_store_state`) — by labkit, a program it started or anyone else —,
    never kept with STDIN or a failed answer, and kept by nothing outside
    a command (`console.once_per_command`). The parameters, result and
    errors are `_git_run`'s."""
    full_env = _git_env(env)
    if (
        stdin is not None
        or not console.keeps_answers()
        or not _reads_the_store_only(args)
    ):
        return _git_run(args, cwd, timeout, full_env, stdin)
    state = _store_state(cwd, full_env)
    if state is None:
        return _git_run(args, cwd, timeout, full_env, stdin)
    git_vars = tuple(
        sorted((k, v) for k, v in full_env.items() if k.startswith("GIT_"))
    )
    return console.once_per_command(
        ("git", tuple(args), str(cwd), git_vars, state),
        lambda: _git_run(args, cwd, timeout, full_env, stdin),
        keep=lambda r: r.returncode == 0,
    )


def _git_run(
    args: list[str],
    cwd: Path,
    timeout: float,
    full_env: Mapping[str, str],
    stdin: str | None,
) -> subprocess.CompletedProcess[str]:
    """Run git with STDIN given in FULL_ENV, the environment `_git_env`
    builds (the process's, the caller's additions, `NO_REPLACE_ENV`,
    which the additions cannot undo); the caller reads the exit code. The program started is the one the machine's
    settings name, else `git` on PATH (`machine_config.git_program`).
    Raises GitError only when git itself cannot run (missing binary,
    timeout); `machine_config.MachineConfigError` when the machine's
    settings do not read or name no executable file — no GitError, so a
    caller that takes a failed git for an answer does not take this for
    one."""
    try:
        return subprocess.run(
            [machine_config.git_program(), *args],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=dict(full_env),
            input=stdin,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise GitError(f"git {' '.join(args)} in {cwd}: {exc}") from exc


def status_entries(repo: Path, pathspec: tuple[str, ...] = ()) -> list[tuple[str, str]]:
    """`git status --porcelain` under REPO (PATHSPEC narrows it), untracked
    files included, as (XY, path) — NUL-separated (`-z`): the text form
    quotes a name with a non-ASCII character
    (`"notes/messung/gr\303\266\303\237e.md"`), which then names no file
    and goes unchecked. A rename or copy comes as its new path
    with the old one dropped. Raises RuntimeError when git fails."""
    return [(xy, path) for xy, path, _ in status_records(repo, pathspec)]


def touched_paths(repo: Path) -> list[Path]:
    """Every path `git status` names under REPO: modified, added, untracked,
    deleted, and both sides of a rename — what a gate holding "the areas
    this work touched" reads, since a file removed from an area changes it
    as an edit does. Raises RuntimeError when git fails."""
    out: list[Path] = []
    for _, path, source in status_records(repo, ()):
        out.append(repo / path)
        if source is not None:
            out.append(repo / source)
    return out


def indexed_changes(repo: Path, *, diff_filter: str | None = None) -> list[str]:
    """Every path the index changes against HEAD under REPO, relative to it
    and `/`-separated (`git diff --cached --name-only --no-renames`: a move
    is its old path deleted and its new one added) — what a commit would
    carry, the pre-commit's set. DIFF_FILTER narrows it as git's
    `--diff-filter` does (`"ACMR"`: added, copied, modified, renamed — the
    paths the commit keeps). Raises RuntimeError when git fails."""
    args = ["diff", "--cached", "--name-only", "--no-renames", "-z"]
    if diff_filter:
        args.append(f"--diff-filter={diff_filter}")
    r = git_run(args, repo)
    if r.returncode != 0:
        raise RuntimeError(f"git diff --cached failed under {repo}: {r.stderr.strip()}")
    return [p for p in r.stdout.split("\0") if p]


def head_sha(repo: Path, *, short: bool = False) -> str:
    """HEAD's commit under REPO — git's short form with SHORT —, "" outside
    a repository and before the first commit (an unborn HEAD is a state,
    not an error). Raises GitError only when git cannot run."""
    if git_root(repo) is None:
        return ""
    r = git_run(
        ["rev-parse", "--verify", "-q", *(["--short"] if short else []), "HEAD"], repo
    )
    return r.stdout.strip() if r.returncode == 0 else ""


def tree_dirty(repo: Path, *, untracked: bool = True) -> bool:
    """Does the working tree under REPO differ from HEAD (`git status
    --porcelain` names anything)? UNTRACKED counts files git does not know
    — a file nobody committed may have been run —, False counts tracked
    files only. False outside a repository; a git that fails inside one
    raises GitError, never reads as clean."""
    args = ["status", "--porcelain", *([] if untracked else ["--untracked-files=no"])]
    return bool(git(args, repo))


def git_dir_path(repo: Path, name: str, *, common: bool = False) -> Path | None:
    """NAME inside REPO's git directory — this worktree's own (each worktree
    has its own HEAD), or with COMMON the main repository's, which every
    worktree shares —; None outside a repository git takes. Local, never
    committed: where labkit keeps the audit locks, the stop base, the
    session log, the attempt journals' copies (`attempts.journal_copy`) and
    the evidence copies beside them (`attempts.evidence_copy`)."""
    r = git_run(["rev-parse", "--git-common-dir" if common else "--git-dir"], repo)
    if r.returncode != 0:
        return None
    d = Path(r.stdout.strip())
    return (d if d.is_absolute() else repo / d) / name


def local_dir(path: Path, name: str) -> Path:
    """The directory NAME for labkit's local state about PATH: in the git
    directory of PATH's repository (`git_dir_path`, local, never
    committed), else in the system's temp dir. Not created here."""
    root = git_root(path)
    inside = None if root is None else git_dir_path(root, name)
    return inside or Path(tempfile.gettempdir()) / name


def files_at(repo: Path, folder: Path, rev: str = INDEX_REV) -> set[str] | None:
    """The files REV holds under FOLDER (inside REPO), relative to FOLDER,
    `/`-separated — the index when REV is INDEX_REV (`ls-files --cached`,
    what a commit now would carry), else that revision's tree (`ls-tree
    -r`). None when there is no such state: REPO is no repository git takes
    (a bare `.git` directory), or REV names no revision (an unborn HEAD) —
    told by git's exit codes, not its words. Raises GitError (a
    RuntimeError) when git
    fails otherwise."""
    if git_run(["rev-parse", "--git-dir"], repo).returncode != 0:
        return None
    if (
        rev != INDEX_REV
        and git_run(["rev-parse", "--verify", "-q", f"{rev}^{{tree}}"], repo).returncode
        != 0
    ):
        return None
    rel = rel_posix(folder, repo)
    args = (
        ["ls-files", "-z", "--cached", "--", rel]
        if rev == INDEX_REV
        else ["ls-tree", "-r", "-z", "--name-only", rev, "--", rel]
    )
    r = git_run(args, repo)
    if r.returncode != 0:
        raise GitError(f"git {' '.join(args[:2])} failed in {repo}: {r.stderr.strip()}")
    names = [p for p in r.stdout.split("\0") if p]
    if rel == ".":  # FOLDER is REPO itself: git names its files without a prefix
        return set(names)
    return {p[len(rel) + 1 :] for p in names if p.startswith(rel + "/")}


def branch_refs(repo: Path) -> list[str]:
    """Every branch REPO's repository knows, local and remote-tracking, as
    full ref names (`refs/heads/main`, `refs/remotes/origin/x`) — a
    symbolic ref (`refs/remotes/origin/HEAD`) left out, it names one of the
    others. Only what this clone holds: a branch never fetched is not
    there. [] outside a repository; GitError when git fails inside one."""
    out = git(
        [
            "for-each-ref",
            "--format=%(if)%(symref)%(then)%(else)%(refname)%(end)",
            "refs/heads",
            "refs/remotes",
        ],
        repo,
    )
    return [ref for ref in (out or "").splitlines() if ref]


def worktree_roots(repo: Path) -> list[Path]:
    """The working directory of every worktree of REPO's repository, REPO's
    own among them, as `git worktree list` names them — a directory removed
    without `git worktree remove` is still named (git calls it prunable),
    so the caller checks it exists. [] outside a repository; GitError when
    git fails inside one."""
    out = git(["worktree", "list", "--porcelain", "-z"], repo)
    return [
        Path(field.removeprefix("worktree "))
        for field in (out or "").split("\0")
        if field.startswith("worktree ")
    ]


def fork_point(repo: Path, base: str) -> str | None:
    """The newest commit BASE and HEAD share — BASE itself when HEAD grew
    from it — or None when git knows no common one (BASE unknown, or
    unrelated histories)."""
    r = git_run(["merge-base", base, "HEAD"], repo)
    if r.returncode != 0:
        return None
    return r.stdout.strip() or None


#: a commit as a record names it: the full sha, SHA-1 or SHA-256
FULL_SHA = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")


def _once_by_hash(
    key: tuple[object, ...],
    repo: Path,
    sha: str,
    ask: Callable[[], T],
    *,
    keep: Callable[[T], bool] | None = None,
) -> T:
    """ASK's answer about the git object SHA under REPO, asked once per
    command (`console.once_per_command`) when SHA is a full hash: what a
    full hash names does not change, where a branch, `HEAD` or a short
    hash names something else after a commit — for those ASK is called
    every time, as it is with no command running. KEY tells this question
    from every other about the same object; REPO is added to it resolved,
    so one repository reached by two spellings is one. An exception out of
    ASK and an answer KEEP (when given) refuses are not kept.

    A full hash names one content because git reads the object itself
    (`NO_REPLACE_ENV`): a replacement made in mid-command changes neither a
    kept nor a fresh answer. Rests on the object store only gaining objects
    while a command runs: a `git gc --prune` in mid-command could remove an
    object a kept answer names."""
    if FULL_SHA.fullmatch(sha) is None:
        return ask()
    return console.once_per_command((*key, str(repo.resolve())), ask, keep=keep)


def commit_of(repo: Path, ref: str) -> str | None:
    """The commit REF (a tag, a branch, a sha) names under REPO, as its full
    sha; None when it names none. `--verify --quiet`: without them
    rev-parse echoes an unknown ref back on stdout instead of failing
    empty. The one "ref → commit" for the lab-pin check, a lock's ref and a
    pin's tag. Asked once per command when REF is a full hash and names a
    commit (`_once_by_hash`); "names none" is asked again, since the
    commit may arrive (a fetch, a commit). Raises GitError when git cannot
    run (REPO missing among them)."""

    def ask() -> str | None:
        r = git_run(["rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"], repo)
        return r.stdout.strip() if r.returncode == 0 else None

    return _once_by_hash(
        ("commit_of", ref), repo, ref, ask, keep=lambda commit: commit is not None
    )


def commit_known(repo: Path, commit: str) -> bool:
    """Does REPO hold COMMIT, a full sha, as a commit (`rev-parse --verify
    -q COMMIT^{commit}`)? False for a sha this clone never fetched or has
    pruned (a rewritten history, a shallow clone's cut), and for anything
    that is not a full sha: a branch name or a short sha would resolve to
    what it names now, not to what was recorded. Raises GitError only when
    git cannot run."""
    return (
        FULL_SHA.fullmatch(commit) is not None and commit_of(repo, commit) is not None
    )


def is_ancestor(repo: Path, older: str, newer: str) -> bool:
    """Is OLDER an ancestor of NEWER under REPO, or the same commit (`git
    merge-base --is-ancestor`)? Both must be commits REPO holds
    (`commit_known`). Raises RuntimeError when git fails."""
    args = ["merge-base", "--is-ancestor", older, newer]
    r = git_run(args, repo)
    if r.returncode not in (0, 1):
        raise RuntimeError(f"git {' '.join(args)} failed in {repo}: {r.stderr.strip()}")
    return r.returncode == 0


def earliest_commits(repo: Path, commits: list[str]) -> list[str]:
    """The commits of COMMITS that no other of them precedes — none of the
    others is an ancestor of it (`is_ancestor`) — in COMMITS' order, each
    once. One on a linear history; one per branch where the history
    diverged (a rebase, an amend, a side branch), since git cannot say
    which of two commits came first when neither is an ancestor of the
    other. Every commit must be one REPO holds (`commit_known`). Raises
    RuntimeError when git fails."""
    distinct = list(dict.fromkeys(commits))
    earliest: list[str] = []  # the earliest of the commits seen so far
    for commit in distinct:
        if any(is_ancestor(repo, e, commit) for e in earliest):
            continue
        earliest = [e for e in earliest if not is_ancestor(repo, commit, e)]
        earliest.append(commit)
    return [c for c in distinct if c in earliest]


def paths_committed_since(repo: Path, base: str) -> list[Path]:
    """Every path a commit after BASE up to HEAD touched, under REPO:
    added, modified, deleted, and both sides of a rename (`--no-renames`
    names a rename as its deletion and its addition) — `touched_paths` for
    the commits, not the tree. BASE "" (begun before the first commit):
    every path HEAD holds. [] while HEAD is unborn. Raises RuntimeError
    when git fails."""
    if not head_sha(repo):
        return []
    args = (
        ["diff", "--name-only", "-z", "--no-renames", base, "HEAD"]
        if base
        else ["ls-tree", "-r", "-z", "--name-only", "HEAD"]
    )
    r = git_run(args, repo)
    if r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed in {repo}: {r.stderr.strip()}")
    return [repo / p for p in r.stdout.split("\0") if p]


def head_before(repo: Path, when: datetime) -> str | None:
    """The commit HEAD's line stood on before WHEN (aware, or naive in
    local time), told by commit dates: the first parent of the oldest
    commit on HEAD's first-parent line whose committer date is at or after
    WHEN in whole seconds (`rev-list --since`) — HEAD itself when none is,
    "" when that oldest commit has no parent (every commit counts). None
    while HEAD is unborn. The date is the commit's own word: an amend or a
    rebase dates a commit anew, a set GIT_COMMITTER_DATE moves it. Raises
    RuntimeError when git fails."""
    head = head_sha(repo)
    if not head:
        return None
    args = ["rev-list", "--first-parent", f"--since=@{int(when.timestamp())}", "HEAD"]
    r = git_run(args, repo)
    if r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed in {repo}: {r.stderr.strip()}")
    since = r.stdout.split()
    if not since:
        return head
    parent = git_run(["rev-parse", "--verify", "-q", f"{since[-1]}^1"], repo)
    return parent.stdout.strip() if parent.returncode == 0 else ""


def status_records(
    repo: Path, pathspec: tuple[str, ...]
) -> list[tuple[str, str, str | None]]:
    """(XY, path, source of a rename or copy or None) per `git status`
    entry under REPO (PATHSPEC narrows it), every untracked file listed
    on its own — the one parse behind `status_entries`, `touched_paths`
    and `tree_changes.read_tree_changes`. Raises GitError when git fails."""
    r = git_run(
        ["status", "--porcelain", "-z", "--untracked-files=all", "--", *pathspec],
        repo,
    )
    if r.returncode != 0:
        raise GitError(f"git status failed in {repo}: {r.stderr.strip()}")
    entries = r.stdout.split("\0")
    out: list[tuple[str, str, str | None]] = []
    i = 0
    while i < len(entries):
        line = entries[i]
        i += 1
        if len(line) < 4:
            continue
        source = None
        if line[0] in "RC":
            source = entries[i]  # the entry after a rename or copy is its source
            i += 1
        out.append((line[:2], line[3:], source))
    return out


def git(args: list[str], cwd: Path, timeout: float = GIT_TIMEOUT_S) -> str | None:
    """git's stripped output; None when `cwd` is not inside a repository.

    Any other failure raises GitError with git's own message — an empty
    string here would read as "clean" whether or not git had run.
    """
    if git_root(cwd) is None:
        return None
    r = git_run(args, cwd, timeout)
    if r.returncode != 0:
        raise GitError(
            f"git {' '.join(args)} in {cwd} failed "
            f"(exit {r.returncode}): {r.stderr.strip()}"
        )
    return r.stdout.strip()


class ProtocolChoiceError(ValueError):
    """No protocol to hold the area to: none named and none or several there."""


def given_or_in(given: Path, directory: Path) -> Path:
    """A file a command line names: GIVEN as given (relative to the working
    directory) when something is there, else DIRECTORY's entry of that name
    when GIVEN is a bare file name and DIRECTORY holds it, else GIVEN
    unchanged — the caller's refusal names what was typed. The gates print
    a protocol and an audit record by their file name (`preflight <AREA>
    --protocol PROTOCOL-*.md`, `Limitation (audit <record> #N)`), so that
    name works from the repo root too."""
    if given.exists() or given.is_symlink() or given.parent != Path("."):
        return given
    inside = directory / given
    return inside if inside.exists() or inside.is_symlink() else given


def _named_tree_protocol(area: Path, protocol: Path) -> Path:
    """Resolve a named working-tree protocol, accepting a bare name in AREA.
    Raise ProtocolChoiceError when it is missing or is a symbolic link."""
    named = given_or_in(protocol, area)
    if named.is_symlink():
        raise ProtocolChoiceError(protocol_link(named, "tree"))
    if not named.is_file():
        where = (
            f" (not in {shown(area, Path.cwd())} either)"
            if named.parent == Path(".")
            else ""
        )
        raise ProtocolChoiceError(f"no such protocol: {named}{where}")
    return named


def the_protocol(area: Path, protocol: Path | None, *, staged: bool = False) -> Path:
    """The protocol a command holds the area to: the named one — a path, or
    a bare file name inside AREA (`given_or_in`) —, else the area's only
    one. STAGED selects from the index, including the resolution of a bare
    file name; otherwise selection uses the working tree.
    Raises ProtocolChoiceError (the message says why and lists the
    candidates) when there is none, or several and none is named — a gate
    never guesses, and when the one it holds is a symbolic link
    (`protocol_link`). `choose_protocol` is the printing form."""
    protocols = area_protocols(area, staged=staged)
    if staged and protocol is not None:
        named = own_path(protocol)
        if protocol.parent == Path(".") and named not in protocols:
            named = own_path(area / protocol)
        if named not in protocols:
            raise ProtocolChoiceError(f"no such protocol in the index: {protocol}")
        protocols = [named]
    elif protocol is not None:
        return _named_tree_protocol(area, protocol)
    if not protocols:
        raise ProtocolChoiceError(f"no PROTOCOL-*.md in {area}")
    if len(protocols) > 1:
        raise ProtocolChoiceError(
            f"{len(protocols)} protocols in {area} — name one with --protocol FILE:\n"
            + "\n".join(f"  {p}" for p in protocols)
        )
    if staged:
        links = protocol_links(layout_root(area), protocols, staged=True)
        if links:
            raise ProtocolChoiceError(links[protocols[0]])
    elif protocols[0].is_symlink():
        raise ProtocolChoiceError(protocol_link(protocols[0], "tree"))
    return protocols[0]


def choose_protocol(
    area: Path, protocol: Path | None, tool: str, *, staged: bool = False
) -> Path | None:
    """`the_protocol` for a command line: says why on stderr
    (`console.refuse`, prefixed with `tool`) and returns None instead of raising.
    STAGED selects from the index rather than the working tree."""
    try:
        return the_protocol(area, protocol, staged=staged)
    except ProtocolChoiceError as exc:
        console.refuse(tool, str(exc))
        return None
