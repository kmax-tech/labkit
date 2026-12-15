"""git answers kept within one command (`repo.git_run`): a question that
reads refs, the index and objects only is asked once while HEAD, its
branch, `packed-refs` and the index stay as they were; a question that
reads the working tree is asked every time."""

from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from labkit.formats import console, repo
from repo_fixture import git as _git
from repo_fixture import init_repo


def _asked(calls: mock.MagicMock, *words: str) -> int:
    """How often git was started with WORDS among its arguments."""
    return sum(1 for c in calls.call_args_list if all(w in c.args[0] for w in words))


class StoreReaders(unittest.TestCase):
    """Which questions read refs, the index and objects only."""

    def test_the_rule(self):
        sha = "a" * 40
        cases = {
            ("rev-parse", "--verify", "-q", "HEAD"): True,
            ("rev-parse", "--verify", "-q", f"{sha}^1"): True,
            ("log", "--format=%H %T %P", f"{sha}..HEAD"): True,
            ("show", ":experiments/PROTOCOL-x.md"): True,
            ("show", "HEAD:notes.md"): True,
            ("diff", "--name-only", sha, "HEAD"): True,
            ("diff", "--cached", "--name-only"): True,
            ("ls-files", "-z", "--", "experiments"): True,
            ("diff", "HEAD"): False,  # against the working tree
            ("diff", "--name-only"): False,
            ("ls-files", "--others"): False,
            ("ls-files", "-m"): False,
            ("log", "-n", "5"): False,  # a value it cannot tell from a revision
            ("log", "main"): False,  # a branch other than HEAD's
            ("status", "--porcelain"): False,
            ("write-tree",): False,
            ("ls-files", "--eol"): False,  # an option outside the allowed ones
            ("ls-files", "-om"): False,
            ("ls-files", "--oth"): False,
            ("log", "--all"): False,  # refs the state does not see
            ("rev-list", "--al"): False,
            ("log", "-g", "--format=%H"): False,  # the reflog
            ("log", "--since=2.hours.ago"): False,  # the clock
            ("rev-list", "--first-parent", "--since=@1700000000", "HEAD"): True,
            ("show", ":/fix"): False,  # searches every ref
            ("diff-tree", "--root", "-r", "-m", "--first-parent", "a" * 40): True,
        }
        for args, expected in cases.items():
            with self.subTest(args=args):
                self.assertIs(repo._reads_the_store_only(list(args)), expected)


class KeptAnswers(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp()).resolve()
        init_repo(self.root)
        (self.root / "a.md").write_text("a\n", encoding="utf-8")
        _git(self.root, "add", "-A")
        _git(self.root, "commit", "-qm", "a")

    def _run(self, *args: str) -> str:
        r = repo.git_run(list(args), self.root)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def test_asked_once_while_head_stands(self):
        with (
            mock.patch.object(repo.subprocess, "run", wraps=subprocess.run) as calls,
            console.one_command(),
        ):
            first = self._run("rev-parse", "HEAD")
            second = self._run("rev-parse", "HEAD")
        self.assertEqual(first, second)
        self.assertEqual(_asked(calls, "rev-parse", "HEAD"), 1)

    def test_asked_again_after_a_commit(self):
        """The twin: HEAD moved, so the kept answer is not given."""
        with console.one_command():
            before = self._run("rev-parse", "HEAD")
            (self.root / "b.md").write_text("b\n", encoding="utf-8")
            _git(self.root, "add", "-A")
            _git(self.root, "commit", "-qm", "b")
            after = self._run("rev-parse", "HEAD")
        self.assertNotEqual(before, after)
        self.assertEqual(after, _git(self.root, "rev-parse", "HEAD"))

    def test_asked_again_after_the_index_changed(self):
        with console.one_command():
            self.assertEqual(self._run("ls-files"), "a.md")
            (self.root / "b.md").write_text("b\n", encoding="utf-8")
            _git(self.root, "add", "b.md")
            self.assertEqual(self._run("ls-files").split(), ["a.md", "b.md"])

    def test_the_working_tree_is_asked_every_time(self):
        with (
            mock.patch.object(repo.subprocess, "run", wraps=subprocess.run) as calls,
            console.one_command(),
        ):
            self._run("status", "--porcelain")
            (self.root / "c.md").write_text("c\n", encoding="utf-8")
            self.assertIn("c.md", self._run("status", "--porcelain"))
        self.assertEqual(_asked(calls, "status"), 2)

    def test_nothing_is_kept_outside_a_command(self):
        with mock.patch.object(repo.subprocess, "run", wraps=subprocess.run) as calls:
            self._run("rev-parse", "HEAD")
            self._run("rev-parse", "HEAD")
        self.assertEqual(_asked(calls, "rev-parse", "HEAD"), 2)
