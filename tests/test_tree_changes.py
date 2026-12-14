"""Run records are not code (`tree_changes`): which paths are a run record,
how a tree's differences from HEAD are sorted by that, what the mark and
the patch then say, and what a run's start keeps and tells of the records
it left out.

The rules are held from data in memory; the patch and one run's start are
held in a temporary repository, since git writes the one and the start
puts the parts together.
"""

from __future__ import annotations

import contextlib
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from labkit.formats import repo, tree_changes
from labkit.formats.runs import CONFIG_FILE, DIRTY_MARK, NO_GIT, patch_path
from labkit.formats.tree_changes import (
    RECORDS_LEFT_OUT_FILE,
    TreeChanges,
    code_patch,
    is_run_record_path,
    large_patch_warning,
    missing_records_warning,
    patch_parts,
    sorted_changes,
    write_records_left_out,
)
from labkit.run import runlog
from labkit.run.provenance import marked_commit
from repo_fixture import git

RUN = "2026-12-13T22-10-05_ab12"
AREA = "experiments/01-x"


def changes(
    tracked: tuple[str, ...] = (),
    untracked: tuple[str, ...] = (),
    missing: tuple[str, ...] = (),
    changed: tuple[str, ...] = (),
) -> TreeChanges:
    return TreeChanges(tracked, untracked, missing, changed)


class RunRecordPaths(unittest.TestCase):
    def test_the_three_shapes_are_run_records_in_any_area(self) -> None:
        for rel in (
            f"{AREA}/runs/{RUN}/config.json",
            f"{AREA}/runs/{RUN}/code/lab/topic.py",
            f"{AREA}/run-starts/{RUN}.json",
            f"{AREA}/runs.tsv",
            f"runs/{RUN}/metrics.json",  # the repository's root as the area
            "runs.tsv",
            "data/runs.tsv",  # by its name alone: no directory is asked
            f"a/b/c/runs/{RUN}/config.json",
        ):
            with self.subTest(rel=rel):
                self.assertTrue(is_run_record_path(rel))

    def test_everything_else_under_an_area_is_not(self) -> None:
        for rel in (
            f"{AREA}/scripts/01_measure.py",
            f"{AREA}/output/answers.jsonl",
            f"{AREA}/runs/notes.md",  # in runs/, in no run's folder
            f"{AREA}/runs/not-a-run-id/config.json",
            f"{AREA}/run-starts/readme.md",
            f"{AREA}/run-starts/{RUN}.txt",
            f"{AREA}/runs.tsv.bak",
            "src/runs/helper.py",  # code in a folder named runs
            f"{AREA}/PROTOCOL-x.md",
        ):
            with self.subTest(rel=rel):
                self.assertFalse(is_run_record_path(rel))


class SortedChanges(unittest.TestCase):
    def test_each_status_entry_lands_in_its_one_place(self) -> None:
        found = sorted_changes(
            [
                (" M", "src/tool.py", None),
                ("A ", "src/new.py", None),
                (" D", "src/gone.py", None),
                ("R ", "src/now.py", "src/before.py"),
                ("??", "scratch.py", None),
                (" D", f"{AREA}/runs/{RUN}/config.json", None),
                ("D ", f"{AREA}/run-starts/{RUN}.json", None),
                (" M", f"{AREA}/runs.tsv", None),
                ("??", f"{AREA}/runs/2026-12-14T01-00-00_cd34/config.json", None),
                # added to the index and gone again: HEAD never held it
                ("AD", f"{AREA}/runs/{RUN}/extra.json", None),
                # a tracked record moved away: its old path is missing
                ("R ", "kept/config.json", f"{AREA}/runs/{RUN}/metrics.json"),
                # a copy's source stands unchanged
                ("C ", "src/copy.py", "src/tool.py"),
            ]
        )
        self.assertEqual(
            found,
            changes(
                tracked=(
                    "kept/config.json",
                    "src/before.py",
                    "src/copy.py",
                    "src/gone.py",
                    "src/new.py",
                    "src/now.py",
                    "src/tool.py",
                ),
                untracked=("scratch.py",),
                missing=(
                    f"{AREA}/run-starts/{RUN}.json",
                    f"{AREA}/runs/{RUN}/config.json",
                    f"{AREA}/runs/{RUN}/metrics.json",
                ),
                changed=(f"{AREA}/runs.tsv", f"{AREA}/runs/{RUN}/extra.json"),
            ),
        )
        self.assertEqual(found.records_left_out, 5)

    def test_a_clean_tree_has_no_change(self) -> None:
        self.assertEqual(sorted_changes([]), changes())


class Mark(unittest.TestCase):
    def test_run_records_alone_never_set_the_mark(self) -> None:
        only_records = changes(
            missing=(f"{AREA}/runs/{RUN}/config.json",), changed=(f"{AREA}/runs.tsv",)
        )
        for untracked in (True, False):
            with self.subTest(untracked=untracked):
                self.assertEqual(
                    marked_commit("abc1234", only_records, untracked=untracked),
                    "abc1234",
                )

    def test_a_tracked_change_of_code_sets_it_at_start_and_end(self) -> None:
        code = changes(tracked=("src/tool.py",))
        for untracked in (True, False):
            with self.subTest(untracked=untracked):
                self.assertEqual(
                    marked_commit("abc1234", code, untracked=untracked),
                    "abc1234" + DIRTY_MARK,
                )

    def test_an_untracked_file_outside_the_records_sets_it_at_the_start_only(
        self,
    ) -> None:
        loose = changes(untracked=("scratch.py",))
        self.assertEqual(
            marked_commit("abc1234", loose, untracked=True), "abc1234" + DIRTY_MARK
        )
        self.assertEqual(marked_commit("abc1234", loose, untracked=False), "abc1234")

    def test_without_a_commit_there_is_no_git_state(self) -> None:
        self.assertEqual(marked_commit("", None, untracked=True), NO_GIT)


class Warnings(unittest.TestCase):
    def test_missing_records_are_told_with_their_count_and_the_first(self) -> None:
        self.assertIsNone(missing_records_warning(changes(changed=("runs.tsv",))))
        told = missing_records_warning(changes(missing=("b/runs.tsv", "c/runs.tsv")))
        assert told is not None
        self.assertIn("2 tracked run record file(s) are missing", told)
        self.assertIn("b/runs.tsv", told)
        self.assertIn(RECORDS_LEFT_OUT_FILE, told)

    def test_a_patch_is_told_above_the_limit_and_not_at_it(self) -> None:
        small = "diff --git a/s.py b/s.py\n+x\n"
        big = "diff --git a/data/big.bin b/data/big.bin\n" + "+y\n" * 50
        patch = small + big
        size = len(patch.encode())
        self.assertIsNone(large_patch_warning(patch, size, limit=size))
        told = large_patch_warning(patch, size, limit=size - 1)
        assert told is not None
        self.assertIn("written whole", told)
        # the largest part first
        self.assertLess(told.index("data/big.bin"), told.index("s.py b/s.py"))

    def test_the_parts_of_a_patch_add_up_to_it(self) -> None:
        patch = "diff --git a/a b/a\n+1\n+2\ndiff --git a/b c b/b c\n-3\n"
        parts = patch_parts(patch)
        self.assertEqual([name for name, _ in parts], ["a/a b/a", "a/b c b/b c"])
        self.assertEqual(sum(size for _, size in parts), len(patch))
        self.assertEqual(patch_parts(""), [])


class LeftOutCount(unittest.TestCase):
    def test_the_count_is_written_only_when_a_record_was_left_out(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp)
            self.assertIsNone(
                write_records_left_out(run_dir, changes(tracked=("a.py",)))
            )
            self.assertEqual(list(run_dir.iterdir()), [])
            path = write_records_left_out(
                run_dir, changes(missing=("x", "y"), changed=("z",))
            )
            self.assertEqual(path, run_dir / RECORDS_LEFT_OUT_FILE)
            assert path is not None
            self.assertEqual(json.loads(path.read_text()), {"missing": 2, "changed": 1})


class InARepository(unittest.TestCase):
    """A lab repository with one committed run, as a machine holds it that
    was sent the code and not the run folders."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.lab = Path(tmp.name).resolve() / "lab"
        self.area = self.lab / "exp"
        self.area.mkdir(parents=True)
        git(self.lab, "init", "-q")
        (self.lab / "tool.py").write_text("VALUE = 1\n", encoding="utf-8")
        (self.area / ".keep").write_text("", encoding="utf-8")
        git(self.lab, "add", "-A")
        git(self.lab, "commit", "-q", "-m", "init")
        self.out = io.StringIO()
        self.enterContext(contextlib.redirect_stderr(io.StringIO()))
        with contextlib.redirect_stdout(io.StringIO()):
            with runlog.run("e", {}, self.area) as first:
                first.metrics(n=1)
        self.first = first
        git(self.lab, "add", "-A")
        git(self.lab, "commit", "-q", "-m", "the first run's record")

    def lose_the_first_run(self) -> int:
        """Remove the first run's folder and start file from the working
        tree; the number of tracked files that removes."""
        tracked = git(
            self.lab, "ls-files", "--", "exp/runs", "exp/run-starts"
        ).splitlines()
        shutil.rmtree(self.first.dir)
        shutil.rmtree(self.area / "run-starts")
        return len(tracked)

    def start(self) -> runlog.Run:
        with contextlib.redirect_stdout(self.out):
            with runlog.run("e", {}, self.area) as run:
                run.metrics(n=1)
        return run

    def git_of(self, run: runlog.Run) -> str:
        return json.loads((run.dir / CONFIG_FILE).read_text())["git"]

    def test_the_patch_holds_the_code_and_not_the_missing_run_records(self) -> None:
        lost = self.lose_the_first_run()
        (self.lab / "tool.py").write_text("VALUE = 2\n", encoding="utf-8")
        found = tree_changes.read_tree_changes(self.area)
        self.assertEqual(found.tracked, ("tool.py",))
        self.assertEqual(len(found.records_missing), lost)
        patch = code_patch(self.area, found)
        self.assertIn("+VALUE = 2", patch)
        self.assertNotIn("exp/runs/", patch)
        self.assertNotIn("run-starts", patch)
        # the whole diff holds them: what the patch would be without the rule
        self.assertIn("exp/runs/", repo.tree_patch(self.lab))
        # and it applies again to the commit, giving the code that ran
        git(self.lab, "stash", "-q")
        (self.lab / "kept.patch").write_text(patch, encoding="utf-8")
        git(self.lab, "apply", "kept.patch")
        self.assertEqual((self.lab / "tool.py").read_text(), "VALUE = 2\n")

    def test_without_a_record_to_leave_out_the_patch_is_the_whole_diff(self) -> None:
        (self.lab / "tool.py").write_text("VALUE = 2\n", encoding="utf-8")
        found = tree_changes.read_tree_changes(self.lab)
        self.assertEqual(found.records_left_out, 0)
        self.assertEqual(code_patch(self.lab, found), repo.tree_patch(self.lab))

    def test_a_run_started_with_code_changed_and_records_missing(self) -> None:
        lost = self.lose_the_first_run()
        (self.lab / "tool.py").write_text("VALUE = 2\n", encoding="utf-8")
        run = self.start()
        self.assertTrue(self.git_of(run).endswith(DIRTY_MARK))
        patch = patch_path(run.dir).read_text()
        self.assertIn("+VALUE = 2", patch)
        self.assertNotIn("exp/runs/", patch)
        self.assertEqual(
            json.loads((run.dir / RECORDS_LEFT_OUT_FILE).read_text()),
            {"missing": lost, "changed": 0},
        )
        self.assertIn(
            f"{lost} tracked run record file(s) are missing", self.out.getvalue()
        )

    def test_a_run_started_with_only_records_missing_carries_no_mark(self) -> None:
        lost = self.lose_the_first_run()
        run = self.start()
        self.assertFalse(self.git_of(run).endswith(DIRTY_MARK))
        self.assertFalse(patch_path(run.dir).exists())
        self.assertEqual(
            json.loads((run.dir / RECORDS_LEFT_OUT_FILE).read_text())["missing"], lost
        )

    def test_the_uncommitted_folder_of_an_earlier_run_sets_no_mark(self) -> None:
        second = self.start()  # its folder stays uncommitted
        third = self.start()
        for run in (second, third):
            with self.subTest(run=run.run_id):
                self.assertFalse(self.git_of(run).endswith(DIRTY_MARK))
                self.assertFalse(patch_path(run.dir).exists())
        # the tracked run index, which the second run wrote a row into, is a
        # changed run record for the third: counted, not told as missing
        self.assertFalse((second.dir / RECORDS_LEFT_OUT_FILE).exists())
        self.assertEqual(
            json.loads((third.dir / RECORDS_LEFT_OUT_FILE).read_text()),
            {"missing": 0, "changed": 1},
        )
        self.assertNotIn("are missing", self.out.getvalue())

    def test_an_untracked_file_outside_the_records_still_sets_the_mark(self) -> None:
        (self.lab / "scratch.py").write_text("X = 1\n", encoding="utf-8")
        run = self.start()
        self.assertTrue(self.git_of(run).endswith(DIRTY_MARK))
        # the mark stands, so the patch file does: empty, no tracked change
        self.assertEqual(patch_path(run.dir).read_text(), "")


if __name__ == "__main__":
    unittest.main()
