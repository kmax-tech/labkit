"""tree_changes — how a working tree differs from HEAD, the run records
apart from everything else.

A run keeps what its commit does not cover: the mark `+dirty` in its
record and the tracked changes as a patch (`uncommitted.patch`). Both
answer one question — which code produced the number. A run record is no
part of that answer: a file in a run's folder (`runs/<run_id>/…`), a run's
start file (`run-starts/<run_id>.json`) and an area's run index
(`runs.tsv`) are what earlier runs wrote. So the mark and the patch leave
them out, and this module is the one home of which paths those are
(`is_run_record_path`) and of the tree's changes sorted by them
(`TreeChanges`, `read_tree_changes`, `code_patch`).

Left out is not unseen: the tracked run records that differ are counted,
the count is kept beside the run's record (`write_records_left_out`) and
the missing ones are told at the run's start (`missing_records_warning`).
A patch above `PATCH_WARN_BYTES` is told too (`large_patch_warning`) and
written whole.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from labkit.formats import repo
from labkit.formats.commands import checkout_command
from labkit.formats.files import write_atomic
from labkit.formats.run_index import RUN_INDEX
from labkit.formats.run_starts import is_start_file
from labkit.formats.runs import run_of

#: the file beside a run's record that counts the tracked run records its
#: patch left out; written only when there is one to count
RECORDS_LEFT_OUT_FILE = "run-records-left-out.json"

#: a run's patch above this size is told at its start, with its largest
#: parts, and written whole. The number is where a push to GitHub starts
#: to warn about a file (50 MiB; it refuses one above 100 MiB:
#: https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github,
#: read 2026-12-14) — a run's folder is committed, its patch with it.
PATCH_WARN_BYTES = 50 * 1024 * 1024
#: how many of a large patch's parts the warning names
LARGEST_PARTS_TOLD = 5

#: how a patch opens the part of one file (`repo.TREE_PATCH_ARGS`)
_PART_HEAD = "diff --git "


def is_run_record_path(rel: str) -> bool:
    """Is REL, a `/`-separated path relative to a repository's root, a run
    record of one of its areas: a file in a run's folder
    (`runs.run_of`), a run's start file (`run_starts.is_start_file`)
    or a run index (`run_index.RUN_INDEX`)?

    Decided by the path's shape alone, at any depth: every leading part
    of REL is tried as the area, the root included, and no directory is
    asked whether it is one — the folders that would say so may be the
    missing ones. So a file named `runs.tsv` is a run index wherever it
    lies, `data/runs.tsv` too; a run's folder and a start file carry a
    run id and are not met by chance. Nothing else under an area is a run
    record — not its `output/`, its data or its scripts."""
    parts = rel.split("/")
    for start in range(len(parts)):
        in_area = "/".join(parts[start:])
        if (
            run_of(in_area) is not None
            or is_start_file(in_area)
            or in_area == RUN_INDEX
        ):
            return True
    return False


@dataclass(frozen=True)
class TreeChanges:
    """A working tree's differences from HEAD, sorted (`sorted_changes`).
    Every path is relative to the repository's root.

    Attributes:
        tracked: The tracked paths outside the run records that differ —
            changed, added, deleted, both sides of a rename; code,
            protocols, data alike. What a run's patch holds.
        untracked: The files git neither tracks nor ignores, outside the
            run records.
        records_missing: The run records HEAD holds and the working tree
            lacks.
        records_changed: The tracked run records that differ otherwise.
    """

    tracked: tuple[str, ...]
    untracked: tuple[str, ...]
    records_missing: tuple[str, ...]
    records_changed: tuple[str, ...]

    def differs(self, *, untracked: bool) -> bool:
        """Does the tree differ from HEAD outside the run records — in a
        tracked path, or with UNTRACKED in a file git does not know?"""
        return bool(self.tracked) or (untracked and bool(self.untracked))

    @property
    def records_left_out(self) -> int:
        """How many tracked run records differ: what a patch leaves out."""
        return len(self.records_missing) + len(self.records_changed)


def sorted_changes(status: Iterable[tuple[str, str, str | None]]) -> TreeChanges:
    """The TreeChanges of STATUS, git's status entries as
    `repo.status_records` gives them: (XY, path, the source of a rename or
    copy or None). An untracked run record is in none of the four: no
    commit holds it. A run record counts as missing when HEAD holds it
    and it is gone: git names it deleted (a `D` in XY) and did not add it
    to the index only now, or it is the old path of a rename. A copy's
    source stands unchanged and is not sorted."""
    tracked: list[str] = []
    untracked: list[str] = []
    missing: list[str] = []
    changed: list[str] = []
    for xy, path, source in status:
        if xy == "??":
            if not is_run_record_path(path):
                untracked.append(path)
            continue
        # XY's first letter is the index against HEAD: A, R and C name a
        # path HEAD does not hold, which therefore cannot be missing
        paths = [(path, "D" in xy and xy[0] not in "ARC")]
        if source is not None and xy[0] == "R":
            paths.append((source, True))  # HEAD holds it, the tree no longer
        for rel, gone in paths:
            if not is_run_record_path(rel):
                tracked.append(rel)
            elif gone:
                missing.append(rel)
            else:
                changed.append(rel)
    return TreeChanges(
        tuple(sorted(tracked)),
        tuple(sorted(untracked)),
        tuple(sorted(missing)),
        tuple(sorted(changed)),
    )


def read_tree_changes(cwd: Path) -> TreeChanges:
    """The TreeChanges of the repository CWD lies in, read from one `git
    status` of the whole repository. Raises GitError outside a repository
    and when git fails."""
    root = repo.git_root(cwd)
    if root is None:
        raise repo.GitError(f"{cwd} lies in no git repository")
    return sorted_changes(repo.status_records(root, ()))


def code_patch(cwd: Path, changes: TreeChanges) -> str:
    """The patch a run keeps of the repository CWD lies in: its tracked
    changes against HEAD without the run records, "" when CHANGES (the
    repository's `read_tree_changes`) names none. git is read again here,
    after the status CHANGES came from: a file changed in between is in
    the patch as it stands now. Raises GitError when git fails."""
    if not changes.tracked:
        return ""
    if changes.records_left_out == 0:
        # no tracked run record differs, so the whole diff holds none (an
        # untracked one is in no diff): taken without a path list — a
        # tree with many changed files then does not meet the limit of a
        # command line's length
        return repo.tree_patch(cwd)
    return repo.tree_patch(cwd, changes.tracked)


def write_records_left_out(run_dir: Path, changes: TreeChanges) -> Path | None:
    """Write RUN_DIR's `run-records-left-out.json` — how many tracked run
    records were `missing` and how many `changed` when the run started —
    and return its path; write nothing and return None when CHANGES names
    none. Raises OSError when it cannot be written."""
    if changes.records_left_out == 0:
        return None
    path = run_dir / RECORDS_LEFT_OUT_FILE
    counts = {
        "missing": len(changes.records_missing),
        "changed": len(changes.records_changed),
    }
    write_atomic(path, json.dumps(counts, indent=1) + "\n")
    return path


def missing_records_warning(changes: TreeChanges) -> str | None:
    """The sentence a run's start tells when the working tree lacks
    tracked run records, None when it lacks none: how many, the first of
    them, where the count is kept (`write_records_left_out` writes the
    file whenever one is missing) and how to get them back. They are left
    out of the run's patch and its mark, so nothing else would name them."""
    missing = changes.records_missing
    if not missing:
        return None
    return (
        f"runlog: WARNING — {len(missing)} tracked run record file(s) are missing "
        f"in the working tree (the first: {missing[0]}). The run's patch and "
        f"its +dirty mark leave run records out; the count is kept in the "
        f"run's {RECORDS_LEFT_OUT_FILE}. Get them back with "
        f"`{checkout_command('<path>')}`, or commit their removal."
    )


def patch_parts(patch: str) -> list[tuple[str, int]]:
    """The parts of PATCH, a patch as `repo.tree_patch` writes it: per
    file its head line without `diff --git ` (`a/<path> b/<path>`) and
    the part's size in characters, in the patch's order."""
    parts: list[tuple[str, int]] = []
    name: str | None = None
    size = 0
    for line in patch.splitlines(keepends=True):
        if line.startswith(_PART_HEAD):
            if name is not None:
                parts.append((name, size))
            name, size = line[len(_PART_HEAD) :].rstrip("\n"), 0
        size += len(line)
    if name is not None:
        parts.append((name, size))
    return parts


def large_patch_warning(
    patch: str, patch_bytes: int, *, limit: int = PATCH_WARN_BYTES
) -> str | None:
    """The sentence a run's start tells when its patch of PATCH_BYTES is
    above LIMIT, None at or below it: the size and the largest parts
    (`LARGEST_PARTS_TOLD` of `patch_parts`). The patch is written whole
    either way — it is the record of what ran."""
    if patch_bytes <= limit:
        return None
    largest = sorted(patch_parts(patch), key=lambda part: -part[1])
    told = "".join(
        f"\n  {size / (1024 * 1024):8.1f} MB  {name}"
        for name, size in largest[:LARGEST_PARTS_TOLD]
    )
    return (
        f"runlog: WARNING — the run's patch of uncommitted changes is "
        f"{patch_bytes / (1024 * 1024):.1f} MB (told above "
        f"{limit / (1024 * 1024):.0f} MB) and is written whole. Its largest "
        f"parts:{told}\n  Commit what belongs to the repository before the "
        f"next run: the patch is committed with the run's folder, and a push "
        f"to GitHub warns of a file above 50 MB and refuses one above 100 MB."
    )
