"""labkit.formats.repo — repo root, an area's protocols and git, answered once.

Outside a repo is None, a failure inside one is loud — never "", which
preflight would read as "working tree clean" — and an exit code that IS the
answer goes through git_run.
"""

from __future__ import annotations

import contextlib
import fnmatch
import io
import itertools
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from labkit.formats import commands, console
from labkit.formats import requirements
from labkit.formats import repo  # noqa: E402
from labkit.run import provenance, runlog  # noqa: E402
from repo_fixture import git  # noqa: E402


def make_repo(commit: bool = True) -> Path:
    d = Path(tempfile.mkdtemp())
    subprocess.run(["git", "init", "-q"], cwd=d, check=True)
    if commit:
        (d / "f.txt").write_text("x")
        subprocess.run(["git", "add", "-A"], cwd=d, check=True)
        subprocess.run(
            ["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "x"],
            cwd=d,
            check=True,
        )
    return d


class Layout(unittest.TestCase):
    def test_area_protocols_is_the_sorted_list(self):
        area = Path(tempfile.mkdtemp())
        for n in ("PROTOCOL-s10-b.md", "PROTOCOL-s1-a.md", "notes.md"):
            (area / n).write_text("")
        self.assertEqual(
            [p.name for p in repo.area_protocols(area)],
            ["PROTOCOL-s1-a.md", "PROTOCOL-s10-b.md"],
        )

    def test_areas_of_names_each_touched_area_once_in_path_order(self):
        """The stop's reported numbers and the commit's undecided findings
        read the same answer: the nearest area above each path, each once,
        a path under no area contributing nothing."""
        root = Path(tempfile.mkdtemp())
        b, a = root / "experiments" / "02-b", root / "experiments" / "01-a"
        for area in (a, b):
            (area / "scripts").mkdir(parents=True)
            (area / f"PROTOCOL-{area.name[3:]}.md").write_text("")
        (root / "lib").mkdir()
        touched = repo.areas_of(
            [
                b / "scripts" / "01_measure.py",
                root / "lib" / "x.py",
                a / "PROTOCOL-a.md",
                b / "runs" / "r" / "metrics.json",
            ],
            stop=root,
        )
        self.assertEqual(touched, [b.resolve(), a.resolve()])
        self.assertEqual(repo.areas_of([root / "lib" / "x.py"], stop=root), [])

    def test_roots(self):
        plain = Path(tempfile.mkdtemp())
        self.assertIsNone(repo.git_root(plain))
        (plain / "tests").mkdir()
        area = plain / "experiments" / "01"
        area.mkdir(parents=True)
        self.assertEqual(
            repo.layout_root(area), plain.resolve()
        )  # stamped tree, no git
        self.assertEqual(
            repo.layout_root(Path(".")), repo.layout_root(Path.cwd())
        )  # "." climbs too
        r = make_repo()
        (r / "a").mkdir()
        self.assertEqual(repo.git_root(r / "a"), r.resolve())
        self.assertEqual(repo.layout_root(r / "a"), r.resolve())


class RepoWide(unittest.TestCase):
    """`repo_protocols` reads the repo outside SKIP_DIRS: a protocol copied
    under runs/<id>/ or shipped in .venv/ would make a false "two protocols
    carry id" blocker; `lab_root` is the
    one rule for the scaffolder and the model backend."""

    def test_repo_protocols_skips_records_and_packages(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            live = root / "experiments" / "01-x" / "PROTOCOL-x.md"
            live.parent.mkdir(parents=True)
            live.write_text("")
            for copy in (
                root / "experiments" / "01-x" / "runs" / "r1" / "PROTOCOL-x.md",
                root / ".venv" / "lib" / "PROTOCOL-x.md",
                root / "data" / "PROTOCOL-x.md",
            ):
                copy.parent.mkdir(parents=True)
                copy.write_text("")
            self.assertEqual(repo.repo_protocols(root), [live])
            self.assertTrue(repo.is_protocol_name("PROTOCOL-s2-foo.md"))
            self.assertFalse(repo.is_protocol_name("PROTOCOL-x.md.bak"))

    def test_the_repo_wide_scans_never_list_a_skipped_directory(self):
        """Neither scan opens a directory under SKIP_DIRS: a lab with
        thousands of run folders is read as fast as one with none. Both
        still return every file outside them."""
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            live = root / "experiments" / "01-x" / "PROTOCOL-x.md"
            report = root / "experiments" / "01-x" / "REPORT.md"
            for f in (
                live,
                report,
                root / "experiments" / "01-x" / "runs" / "r1" / "PROTOCOL-x.md",
                root / "experiments" / "01-x" / "runs" / "r1" / "deep" / "note.md",
                root / ".venv" / "lib" / "site" / "README.md",
                root / "data" / "raw" / "PROTOCOL-x.md",
                root / "cache" / "llm" / "f2" / "answer.md",
            ):
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text("")
            for scan, expected in (
                (repo.repo_protocols, [live]),
                (repo.markdown_files, [live, report]),
            ):
                with self.subTest(scan=scan.__name__):
                    listed: list[Path] = []
                    scandir = os.scandir

                    def recording(path, listed=listed, scandir=scandir):
                        listed.append(Path(os.fspath(path)))
                        return scandir(path)

                    with mock.patch("os.scandir", recording):
                        found = scan(root)
                    self.assertEqual(found, expected)
                    if scan is repo.repo_protocols:
                        # the walk and the test of one path select the same
                        self.assertEqual(
                            found,
                            sorted(
                                f
                                for f in root.rglob("*")
                                if repo.is_protocol_path(f.relative_to(root))
                            ),
                        )
                    # the known positive: the scan did list directories
                    self.assertIn(root / "experiments" / "01-x", listed)
                    self.assertEqual(
                        [
                            p
                            for p in listed
                            if repo.SKIP_DIRS & set(p.relative_to(root).parts)
                        ],
                        [],
                    )

    def test_a_protocol_path_is_a_protocol_name_outside_the_skipped_dirs(self):
        """The selection of `repo_protocols`, asked of one relative path."""
        for rel, is_one in (
            ("experiments/01-x/PROTOCOL-x.md", True),
            ("PROTOCOL-x.md", True),
            ("data/reference/PROTOCOL-x.md", False),
            ("experiments/01-x/runs/r1/PROTOCOL-x.md", False),
            ("experiments/01-x/data/PROTOCOL-x.md", False),
            ("cache/llm/PROTOCOL-x.md", False),
            ("experiments/01-x/notes.md", False),
            # a directory named like a skipped one only in part is none
            ("experiments/01-database/PROTOCOL-x.md", True),
        ):
            with self.subTest(rel=rel):
                self.assertEqual(repo.is_protocol_path(Path(rel)), is_one)

    def test_the_name_test_and_the_glob_agree(self):
        for name in (
            "PROTOCOL-x.md",
            "PROTOCOL-.md",
            "PROTOCOL-x.md\n",
            "PROTOCOL-x.md.bak",
            "protocol-x.md",
            "PROTOCOL-x.txt",
        ):
            with self.subTest(name=name):
                self.assertEqual(
                    repo.is_protocol_name(name),
                    fnmatch.fnmatchcase(name, repo.PROTOCOL_GLOB),
                )

    def test_split_area_name(self):
        self.assertEqual(
            repo.split_area_name("01-docs-per-case"), ("01", "docs-per-case")
        )
        self.assertEqual(repo.split_area_name("100-foo"), ("100", "foo"))
        self.assertEqual(repo.split_area_name("explore"), (None, "explore"))

    def test_area_test_stem_with_and_without_a_number(self):
        self.assertEqual(repo.area_test_stem("01", "count-docs"), "test_01_count_docs")
        self.assertEqual(repo.area_test_stem(None, "count-docs"), "test_count_docs")
        self.assertEqual(repo.area_test_stem("", "count-docs"), "test_count_docs")

    def test_lab_root_is_the_nearest_models_toml(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "models.toml").write_text("")
            deep = root / "experiments" / "01-x" / "scripts"
            deep.mkdir(parents=True)
            self.assertEqual(repo.lab_root(deep), root.resolve())
            self.assertIsNone(repo.lab_root(Path(tempfile.mkdtemp())))


class ProtocolChoice(unittest.TestCase):
    """`the_protocol` never guesses; `choose_protocol` says the same and returns None."""

    def setUp(self):
        self.area = Path(tempfile.mkdtemp())

    def test_the_only_protocol_is_the_choice(self):
        only = self.area / "PROTOCOL-a.md"
        only.write_text("")
        self.assertEqual(repo.the_protocol(self.area, None), only)
        self.assertEqual(repo.choose_protocol(self.area, None, "t"), only)

    def test_none_or_several_refuse_and_say_why(self):
        with self.assertRaisesRegex(repo.ProtocolChoiceError, "no PROTOCOL-"):
            repo.the_protocol(self.area, None)
        (self.area / "PROTOCOL-a.md").write_text("")
        (self.area / "PROTOCOL-b.md").write_text("")
        with self.assertRaisesRegex(
            repo.ProtocolChoiceError, r"2 protocols (.|\n)*PROTOCOL-b"
        ):
            repo.the_protocol(self.area, None)
        with self.assertRaisesRegex(repo.ProtocolChoiceError, "no such protocol"):
            repo.the_protocol(self.area, self.area / "PROTOCOL-c.md")
        err = io.StringIO()
        with contextlib.redirect_stderr(err):  # a refusal to run: stderr
            self.assertIsNone(repo.choose_protocol(self.area, None, "t"))
        self.assertIn("t: 2 protocols", err.getvalue())

    def test_a_named_protocol_wins(self):
        (self.area / "PROTOCOL-a.md").write_text("")
        named = self.area / "PROTOCOL-b.md"
        named.write_text("")
        self.assertEqual(repo.the_protocol(self.area, named), named)

    def test_a_bare_file_name_names_the_areas_protocol(self):
        # `preflight <AREA> [--protocol PROTOCOL-*.md]` and the pre-run hook's
        # label name it so, so the name is read in the area from any working
        # directory
        (self.area / "PROTOCOL-a.md").write_text("")
        named = self.area / "PROTOCOL-b.md"
        named.write_text("")
        elsewhere = Path(tempfile.mkdtemp())
        with contextlib.chdir(elsewhere):
            self.assertEqual(repo.the_protocol(self.area, Path("PROTOCOL-b.md")), named)
            with self.assertRaisesRegex(
                repo.ProtocolChoiceError,
                re.escape(
                    f"no such protocol: PROTOCOL-c.md (not in {self.area.resolve()} either)"
                ),
            ):
                repo.the_protocol(self.area, Path("PROTOCOL-c.md"))
            # a path keeps being read from the working directory
            with self.assertRaisesRegex(repo.ProtocolChoiceError, "no such protocol"):
                repo.the_protocol(self.area, Path("sub") / "PROTOCOL-b.md")

    def test_a_name_there_as_given_is_read_as_given(self):
        # the twin: what the working directory holds under the name is taken
        # — from inside the area that is the area's own file
        (self.area / "PROTOCOL-a.md").write_text("")
        (self.area / "PROTOCOL-b.md").write_text("")
        with contextlib.chdir(self.area):
            self.assertEqual(
                repo.the_protocol(self.area, Path("PROTOCOL-b.md")),
                Path("PROTOCOL-b.md"),
            )


class IndexProtocolChoice(unittest.TestCase):
    """Protocol choice judges the index independently of tree entries."""

    def setUp(self) -> None:
        self.root = make_repo().resolve()
        self.addCleanup(shutil.rmtree, self.root)
        self.area = self.root / "experiments" / "01-x"
        self.area.mkdir(parents=True)

    def _stage(self, *paths: Path) -> None:
        """Stage PATHS in the fixture's repository."""
        subprocess.run(
            ["git", "add", "--", *map(str, paths)], cwd=self.root, check=True
        )

    def test_two_indexed_protocols_require_a_name_and_ignore_an_untracked_one(self):
        first = self.area / "PROTOCOL-first.md"
        second = self.area / "PROTOCOL-second.md"
        untracked = self.area / "PROTOCOL-untracked.md"
        for path in (first, second, untracked):
            path.write_text("# protocol\n", encoding="utf-8")
        self._stage(first, second)
        first.unlink()
        with self.assertRaisesRegex(repo.ProtocolChoiceError, "2 protocols"):
            repo.the_protocol(self.area, None, staged=True)
        with contextlib.chdir(self.root):
            self.assertEqual(
                repo.the_protocol(self.area, Path(first.name), staged=True), first
            )
        with self.assertRaisesRegex(
            repo.ProtocolChoiceError, "no such protocol in the index"
        ):
            repo.the_protocol(self.area, untracked, staged=True)

    def test_an_indexed_link_is_refused_even_when_the_tree_has_a_regular_file(self):
        target = self.area / "text.txt"
        target.write_text("# protocol\n", encoding="utf-8")
        protocol = self.area / "PROTOCOL-x.md"
        protocol.symlink_to(target.name)
        self._stage(protocol)
        protocol.unlink()
        protocol.write_text("# now regular\n", encoding="utf-8")
        with self.assertRaisesRegex(repo.ProtocolChoiceError, "symbolic link.*index"):
            repo.the_protocol(self.area, None, staged=True)

    def test_a_tree_link_does_not_replace_the_regular_protocol_in_the_index(self):
        protocol = self.area / "PROTOCOL-x.md"
        protocol.write_text("# protocol\n", encoding="utf-8")
        self._stage(protocol)
        protocol.unlink()
        protocol.symlink_to("missing.txt")
        self.assertEqual(repo.the_protocol(self.area, None, staged=True), protocol)


class RequirementLines(unittest.TestCase):
    """One grammar for a pin: every spelling pip writes names its package."""

    def test_every_spelling_names_the_package(self):
        for line, name in (
            ("labkit @ git+https://github.com/x/labkit@v0.89.0", "labkit"),
            ("labkit @ git+file:///home/x/labkit@abc1234  # dev", "labkit"),
            ("-e git+https://github.com/x/labkit@abc1234#egg=labkit", "labkit"),
            (  # pip's freeze of an editable install in a git worktree
                "-e git+https://github.com/x/labkit@abc1234#egg=labkit&subdirectory=../../labkit-wt",
                "labkit",
            ),
            ("-e /Users/x/projects/labkit", "labkit"),
            ("labkit==0.89.0", "labkit"),
            ("Lab_Kit==1.0", "lab-kit"),
            ("en_core_web_sm @ https://x.invalid/en_core_web_sm.whl", "en-core-web-sm"),
            ("# a comment", None),
            ("", None),
            ("pytest", None),
        ):
            with self.subTest(line):
                self.assertEqual(requirements.requirement_name(line), name)

    def test_requirement_lines_filters_a_file(self):
        text = "pytest==8.0\nlabkit @ git+https://g/x/labkit@v1\n# labkit old\n"
        self.assertEqual(
            requirements.requirement_lines(text, "labkit"),
            ["labkit @ git+https://g/x/labkit@v1"],
        )
        self.assertEqual(requirements.requirement_lines(text, "numpy"), [])

    def test_the_vcs_grammar_reads_url_and_ref(self):
        m = requirements.VCS_REQUIREMENT.match("labkit @ git+https://g/x/labkit@v0.1.0")
        assert m is not None
        self.assertEqual(
            (m["name"], m["url"], m["ref"]), ("labkit", "https://g/x/labkit", "v0.1.0")
        )
        unpinned = requirements.VCS_REQUIREMENT.match("labkit @ git+https://g/x/labkit")
        assert unpinned is not None
        self.assertIsNone(
            unpinned["ref"]
        )  # a VCS line without a ref is read, not a pin


class RequirementsFiles(unittest.TestCase):
    """One search for a repository's requirements files: nearest directory
    first, the lock before the declared list, up to the git root and not
    above it; outside a repository on upwards."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        # not resolved: on macOS the temp dir is reached through a symlink,
        # and a yielded path keeps the caller's spelling
        self.outside = Path(tmp.name)
        self.repo = self.outside / "lab"
        self.area = self.repo / "experiments" / "01-x"
        self.area.mkdir(parents=True)
        for d in (self.outside, self.repo, self.area):
            for name in requirements.PIN_FILES:
                (d / name).write_text("labkit==0.1.0\n")

    def test_in_a_repository_the_search_stops_at_its_root(self):
        (self.repo / ".git").mkdir()
        self.assertEqual(
            list(requirements.requirements_files(self.area)),
            [
                self.area / "requirements.lock",
                self.area / "requirements.txt",
                self.repo / "requirements.lock",
                self.repo / "requirements.txt",
            ],
        )

    def test_the_names_choose_the_files(self):
        (self.repo / ".git").mkdir()
        (self.area / "requirements.lock").unlink()
        got = requirements.requirements_files(
            self.area, (requirements.REQUIREMENTS_LOCK,)
        )
        self.assertEqual(list(got), [self.repo / "requirements.lock"])

    def test_outside_a_repository_the_search_goes_on_upwards(self):
        # the first six only: the directories above the temp dir are not ours
        got = list(itertools.islice(requirements.requirements_files(self.area), 6))
        self.assertEqual(
            got,
            [
                d / name
                for d in (self.area, self.repo, self.outside)
                for name in requirements.PIN_FILES
            ],
        )


class Git(unittest.TestCase):
    def test_outside_a_repo_is_none(self):
        self.assertIsNone(repo.git(["status", "--porcelain"], Path(tempfile.mkdtemp())))

    def test_failure_inside_a_repo_is_loud(self):
        with self.assertRaises(repo.GitError) as cm:
            repo.git(["rev-parse", "--verify", "no-such-ref"], make_repo())
        self.assertIn("failed", str(cm.exception))

    def test_exit_code_as_answer(self):
        r = make_repo()
        self.assertEqual(
            repo.git_run(["ls-files", "--error-unmatch", "f.txt"], r).returncode, 0
        )
        self.assertNotEqual(
            repo.git_run(["ls-files", "--error-unmatch", "nope"], r).returncode, 0
        )

    def test_clean_and_dirty(self):
        r = make_repo()
        self.assertEqual(repo.git(["status", "--porcelain"], r), "")
        (r / "g.txt").write_text("y")
        self.assertIn("g.txt", repo.git(["status", "--porcelain"], r) or "")


class KeptWithinACommand(unittest.TestCase):
    """Inside one command a question about an object named by its full hash
    starts git once (`repo._once_by_hash`): a blob's content, "is this
    commit known", the tree a run saw. Outside a command, for a name that
    can move, and after a failed reading, git is asked every time."""

    def _commit(self, d: Path, text: str) -> str:
        (d / "f.txt").write_text(text)
        git(d, "commit", "-qam", text)
        return git(d, "rev-parse", "HEAD")

    @contextlib.contextmanager
    def _git_starts(self) -> Iterator[mock.Mock]:
        """The processes `repo` starts inside the block (`call_count`)."""
        with mock.patch.object(repo.subprocess, "run", wraps=subprocess.run) as run:
            yield run

    def _questions(self, d: Path) -> dict[str, object]:
        """One question per reader that keeps its answer, each about HEAD's
        commit or the blob of `f.txt`, as (name → a call that asks it)."""
        commit = git(d, "rev-parse", "HEAD")
        blob = git(d, "rev-parse", "HEAD:f.txt")
        patch = (
            "diff --git a/f.txt b/f.txt\n--- a/f.txt\n+++ b/f.txt\n"
            "@@ -1 +1 @@\n-x\n\\ No newline at end of file\n+y\n"
        )
        return {
            "blob_text": lambda: repo.blob_text(d, blob),
            "blob_bytes": lambda: repo.blob_bytes(d, blob),
            "commit_of": lambda: repo.commit_of(d, commit),
            "commit_known": lambda: repo.commit_known(d, commit),
            "tree_then": lambda: repo.tree_then(d, commit, patch),
            "blobs_then": lambda: repo.blobs_then(d, commit, patch, [d / "f.txt"]),
        }

    def test_the_second_same_question_in_a_command_starts_no_git(self):
        d = make_repo()
        for name, ask in self._questions(d).items():
            with self.subTest(name), console.one_command(), self._git_starts() as run:
                first = ask()  # type: ignore[operator]  # a call, see _questions
                asked = run.call_count
                self.assertGreater(asked, 0)
                self.assertEqual(ask(), first)  # type: ignore[operator]
                self.assertEqual(run.call_count, asked)

    def test_outside_a_command_every_question_starts_git(self):
        d = make_repo()
        for name, ask in self._questions(d).items():
            with self.subTest(name), self._git_starts() as run:
                first = ask()  # type: ignore[operator]  # a call, see _questions
                asked = run.call_count
                self.assertEqual(ask(), first)  # type: ignore[operator]
                self.assertEqual(run.call_count, 2 * asked)

    def test_two_commands_share_no_answer(self):
        d = make_repo()
        blob = git(d, "rev-parse", "HEAD:f.txt")
        with self._git_starts() as run:
            for _ in range(2):
                with console.one_command():
                    self.assertEqual(repo.blob_text(d, blob), "x")
                    self.assertEqual(repo.blob_text(d, blob), "x")
            self.assertEqual(run.call_count, 2)

    def test_the_kept_answers_are_the_ones_git_gives(self):
        """A kept answer per question, not one per object: the text and the
        bytes of a blob, two patches on one commit, two file lists."""
        d = make_repo()
        commit = git(d, "rev-parse", "HEAD")
        blob = git(d, "rev-parse", "HEAD:f.txt")
        (d / "f.txt").write_text("y\n")
        patch = repo.tree_patch(d)
        git(d, "checkout", "-q", "--", "f.txt")
        with console.one_command():
            for _ in range(2):
                self.assertEqual(repo.blob_text(d, blob), "x")
                self.assertEqual(repo.blob_bytes(d, blob), b"x")
                self.assertEqual(repo.commit_of(d, commit), commit)
                clean = repo.tree_then(d, commit, "")
                self.assertEqual(clean, git(d, "rev-parse", "HEAD^{tree}"))
                self.assertNotEqual(repo.tree_then(d, commit, patch), clean)
                self.assertEqual(
                    repo.blobs_then(d, commit, "", [d / "f.txt"]), {d / "f.txt": blob}
                )
                self.assertEqual(
                    repo.blobs_then(d, commit, "", [d / "g.txt"]), {d / "g.txt": None}
                )
                changed = repo.blobs_then(d, commit, patch, [d / "f.txt"])
                self.assertNotEqual(changed, {d / "f.txt": blob})
                self.assertEqual(repo.blob_text(d, changed[d / "f.txt"] or ""), "y\n")

    def test_a_blob_that_could_not_be_read_is_read_again(self):
        """The failed reading is not kept; the twin: once the blob is in the
        object store, the same command reads it."""
        d = make_repo()
        (d / "new.txt").write_text("not stored yet")
        blob = git(d, "hash-object", "new.txt")
        with console.one_command():
            for _ in range(2):
                with self.assertRaises(RuntimeError), self._git_starts() as run:
                    repo.blob_text(d, blob)
                self.assertEqual(run.call_count, 1)
                with self.assertRaises(RuntimeError):
                    repo.blob_bytes(d, blob)
            git(d, "hash-object", "-w", "new.txt")
            self.assertEqual(repo.blob_text(d, blob), "not stored yet")
            self.assertEqual(repo.blob_bytes(d, blob), b"not stored yet")

    def test_a_tree_that_could_not_be_built_is_built_again(self):
        d = make_repo()
        commit = git(d, "rev-parse", "HEAD")
        foreign = (
            "diff --git a/f.txt b/f.txt\n--- a/f.txt\n+++ b/f.txt\n"
            "@@ -1 +1 @@\n-no such line\n+y\n"
        )
        with console.one_command():
            for _ in range(2):
                with self.assertRaises(repo.GitError), self._git_starts() as run:
                    repo.tree_then(d, commit, foreign)
                self.assertGreater(run.call_count, 0)

    def test_an_unknown_commit_is_asked_again_and_known_once_it_arrived(self):
        """ "Not known" is not kept: the commit a clone made is unknown here
        until it is fetched, inside the same command."""
        d = make_repo()
        clone = Path(tempfile.mkdtemp()) / "clone"
        subprocess.run(["git", "clone", "-q", str(d), str(clone)], check=True)
        elsewhere = self._commit(clone, "made elsewhere")
        with console.one_command():
            self.assertFalse(repo.commit_known(d, elsewhere))
            self.assertIsNone(repo.commit_of(d, elsewhere))
            git(d, "fetch", "-q", str(clone), "HEAD")
            self.assertTrue(repo.commit_known(d, elsewhere))
            self.assertEqual(repo.commit_of(d, elsewhere), elsewhere)

    def test_a_name_that_can_move_is_asked_every_time(self):
        """A branch, `HEAD` and a short hash are not kept: after a commit
        inside the command `HEAD` names the new one."""
        d = make_repo()
        first = git(d, "rev-parse", "HEAD")
        with console.one_command():
            self.assertEqual(repo.commit_of(d, "HEAD"), first)
            second = self._commit(d, "second")
            self.assertEqual(repo.commit_of(d, "HEAD"), second)
            with self._git_starts() as run:
                self.assertEqual(repo.commit_of(d, first[:12]), first)
                self.assertEqual(repo.commit_of(d, first[:12]), first)
            self.assertEqual(run.call_count, 2)

    def test_one_repository_spelled_two_ways_is_asked_once(self):
        d = make_repo()
        blob = git(d, "rev-parse", "HEAD:f.txt")
        with console.one_command(), self._git_starts() as run:
            self.assertEqual(repo.blob_text(d, blob), "x")
            self.assertEqual(repo.blob_text(d / ".git" / "..", blob), "x")
            self.assertEqual(run.call_count, 1)

    def test_the_same_hash_in_another_repository_is_another_question(self):
        d, other = make_repo(), make_repo()
        (d / "new.txt").write_text("only in the first repository")
        blob = git(d, "hash-object", "-w", "new.txt")
        with console.one_command():
            self.assertEqual(repo.blob_text(d, blob), "only in the first repository")
            with self.assertRaises(RuntimeError):
                repo.blob_text(other, blob)


class ReplacedObjects(unittest.TestCase):
    """labkit reads an object under its own hash (`repo.NO_REPLACE_ENV`): a
    replacement (`git replace`) changes no reading, fresh or kept within a
    command. In each test plain git first shows that the replacement is in
    force."""

    def setUp(self) -> None:
        self.d = d = make_repo()  # f.txt holds "x"
        self.first = git(d, "rev-parse", "HEAD")
        (d / "f.txt").write_text("second\n")
        git(d, "commit", "-qam", "second")
        self.second = git(d, "rev-parse", "HEAD")

    def _replace_the_second_commit(self) -> None:
        git(self.d, "replace", self.second, self.first)
        self.assertEqual(git(self.d, "show", f"{self.second}:f.txt"), "x")

    def _replace_the_blob(self) -> str:
        """The blob of f.txt at the second commit, replaced by another."""
        blob = git(self.d, "rev-parse", f"{self.second}:f.txt")
        (self.d / "other.txt").write_text("the replacement")
        other = git(self.d, "hash-object", "-w", "other.txt")
        git(self.d, "replace", blob, other)
        self.assertEqual(git(self.d, "cat-file", "blob", blob), "the replacement")
        return blob

    def test_every_git_started_is_told_not_to_follow_replacements(self):
        blob = git(self.d, "rev-parse", "HEAD:f.txt")
        with mock.patch.object(repo.subprocess, "run", wraps=subprocess.run) as run:
            repo.git_run(["status"], self.d)
            repo.git_run(["status"], self.d, env={"GIT_NO_REPLACE_OBJECTS": "0"})
            repo.tree_then(self.d, self.second, "")  # a caller's own environment
            repo.blob_bytes(self.d, blob)
        self.assertGreater(run.call_count, 3)
        for call in run.call_args_list:
            self.assertEqual(call.kwargs["env"]["GIT_NO_REPLACE_OBJECTS"], "1", call)
            self.assertIn("PATH", call.kwargs["env"])  # the process's own stays

    def test_a_replaced_blob_reads_as_itself(self):
        blob = self._replace_the_blob()
        self.assertEqual(repo.blob_text(self.d, blob), "second\n")
        self.assertEqual(repo.blob_bytes(self.d, blob), b"second\n")

    def test_a_replaced_commit_reads_as_itself(self):
        d, f = self.d, self.d / "f.txt"
        tree = git(d, "rev-parse", f"{self.second}^{{tree}}")
        blob = git(d, "rev-parse", f"{self.second}:f.txt")
        self._replace_the_second_commit()
        self.assertNotEqual(git(d, "rev-parse", f"{self.second}^{{tree}}"), tree)
        self.assertEqual(repo.tree_then(d, self.second, ""), tree)
        self.assertEqual(repo.blobs_then(d, self.second, "", [f]), {f: blob})
        self.assertEqual(repo.text_at(d, f, self.second), "second\n")
        # the history and the working tree against HEAD are the real ones:
        # replaced, the second commit has the first one's content, no parent
        with self.assertRaises(subprocess.CalledProcessError):
            git(d, "merge-base", "--is-ancestor", self.first, self.second)
        self.assertTrue(repo.is_ancestor(d, self.first, self.second))
        self.assertNotEqual(git(d, "status", "--porcelain", "-uno"), "")
        self.assertFalse(repo.tree_dirty(d, untracked=False))
        self.assertEqual(repo.tree_patch(d), "")

    def test_a_replacement_made_in_mid_command_changes_no_reading(self):
        """Kept and first asked after it: both the object itself."""
        d, f = self.d, self.d / "f.txt"
        blob = git(d, "rev-parse", f"{self.second}:f.txt")
        tree = git(d, "rev-parse", f"{self.second}^{{tree}}")
        with console.one_command():
            self.assertEqual(repo.blob_text(d, blob), "second\n")  # kept from here
            self.assertEqual(repo.tree_then(d, self.second, ""), tree)
            self.assertEqual(self._replace_the_blob(), blob)
            self._replace_the_second_commit()
            self.assertEqual(repo.blob_text(d, blob), "second\n")
            self.assertEqual(repo.tree_then(d, self.second, ""), tree)
            # asked for the first time after the replacements
            self.assertEqual(repo.blob_bytes(d, blob), b"second\n")
            self.assertEqual(repo.blobs_then(d, self.second, "", [f]), {f: blob})
        self.assertEqual(repo.blob_text(d, blob), "second\n")  # and with none kept


class CommittedSince(unittest.TestCase):
    """`paths_committed_since`: what the commits after a base touched — the
    stop's second source beside git status."""

    def _commit(self, d: Path, msg: str) -> None:
        subprocess.run(["git", "add", "-A"], cwd=d, check=True)
        subprocess.run(
            ["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", msg],
            cwd=d,
            check=True,
        )

    def test_added_deleted_and_both_sides_of_a_rename(self):
        d = make_repo()
        (d / "g.txt").write_text("y")
        self._commit(d, "g")
        base = repo.head_sha(d)
        (d / "f.txt").rename(d / "moved.txt")
        (d / "g.txt").unlink()
        (d / "new.txt").write_text("z")
        self._commit(d, "move, delete, add")
        self.assertEqual(
            sorted(p.name for p in repo.paths_committed_since(d, base)),
            ["f.txt", "g.txt", "moved.txt", "new.txt"],
        )
        self.assertEqual(repo.paths_committed_since(d, repo.head_sha(d)), [])
        self.assertEqual(repo.fork_point(d, base), base)

    def test_an_empty_base_is_every_path_head_holds(self):
        d = make_repo()
        self.assertEqual([p.name for p in repo.paths_committed_since(d, "")], ["f.txt"])

    def test_an_unborn_head_is_nothing_yet(self):
        d = make_repo(commit=False)
        self.assertEqual(repo.head_sha(d), "")
        self.assertEqual(repo.paths_committed_since(d, ""), [])

    def test_a_base_git_does_not_know_has_no_fork_point(self):
        self.assertIsNone(repo.fork_point(make_repo(), "0" * 40))


class CommitOrder(unittest.TestCase):
    """`commit_known`, `is_ancestor`, `earliest_commits`: the order git's
    history gives the commits runs recorded — the first measurement is
    ordered by it, not by a run id's local time."""

    def _commit(self, d: Path, msg: str) -> str:
        (d / "f.txt").write_text(msg)
        subprocess.run(["git", "add", "-A"], cwd=d, check=True)
        subprocess.run(
            ["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", msg],
            cwd=d,
            check=True,
        )
        return repo.head_sha(d)

    def _diverged(self) -> tuple[Path, str, str, str]:
        """A base and two branches from it: (repo, base, x, y)."""
        d = make_repo()
        base = repo.head_sha(d)
        x = self._commit(d, "left")
        subprocess.run(["git", "checkout", "-q", base], cwd=d, check=True)
        y = self._commit(d, "right")
        return d, base, x, y

    def test_a_linear_history_has_one_earliest(self):
        d = make_repo()
        a = repo.head_sha(d)
        b = self._commit(d, "b")
        c = self._commit(d, "c")
        self.assertTrue(repo.is_ancestor(d, a, c))
        self.assertFalse(repo.is_ancestor(d, c, a))
        self.assertTrue(repo.is_ancestor(d, b, b))
        self.assertEqual(repo.earliest_commits(d, [c, a, b, a]), [a])
        self.assertEqual(repo.earliest_commits(d, [c]), [c])
        self.assertEqual(repo.earliest_commits(d, []), [])

    def test_diverged_history_has_one_earliest_per_branch(self):
        d, base, x, y = self._diverged()
        self.assertFalse(repo.is_ancestor(d, x, y))
        self.assertFalse(repo.is_ancestor(d, y, x))
        self.assertEqual(repo.earliest_commits(d, [y, x]), [y, x])
        # the shared base precedes both
        self.assertEqual(repo.earliest_commits(d, [y, x, base]), [base])

    def test_an_amended_commit_and_its_replacement_are_not_ordered(self):
        d = make_repo()
        first = self._commit(d, "first")
        subprocess.run(
            ["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q"]
            + ["--amend", "-m", "amended"],
            cwd=d,
            check=True,
        )
        amended = repo.head_sha(d)
        self.assertEqual(repo.earliest_commits(d, [first, amended]), [first, amended])

    def test_a_file_url_names_its_path_also_after_git_plus(self):
        # the one reading of a file:// URL, which several callers share
        self.assertEqual(repo.file_url_path("file:///src/labkit"), Path("/src/labkit"))
        self.assertEqual(
            repo.file_url_path("git+file:///src/labkit"), Path("/src/labkit")
        )
        self.assertIsNone(repo.file_url_path("git+https://github.com/x/labkit.git"))

    def test_a_ref_names_its_commit_or_none(self):
        # one "ref → commit" for the lab-pin check, a lock's ref and a pin's
        # tag
        d = make_repo()
        head = repo.head_sha(d)
        subprocess.run(["git", "tag", "v1.0.0"], cwd=d, check=True)
        self.assertEqual(repo.commit_of(d, "v1.0.0"), head)
        self.assertEqual(repo.commit_of(d, "HEAD"), head)
        self.assertIsNone(repo.commit_of(d, "v9.9.9"))  # not echoed back

    def test_only_a_full_sha_the_repository_holds_is_known(self):
        d = make_repo()
        head = repo.head_sha(d)
        self.assertTrue(repo.commit_known(d, head))
        self.assertFalse(repo.commit_known(d, "0" * 40))  # never fetched or pruned
        self.assertFalse(
            repo.commit_known(d, head[:7])
        )  # resolves to what it names now
        branch = repo.git(["branch", "--show-current"], d) or "?"
        self.assertFalse(repo.commit_known(d, branch))
        self.assertFalse(repo.commit_known(d, "HEAD"))
        tree = repo.git(["rev-parse", "HEAD^{tree}"], d) or "?"
        self.assertFalse(repo.commit_known(d, tree))  # an object, not a commit

    def test_a_failing_git_is_loud(self):
        with self.assertRaises(RuntimeError):
            repo.is_ancestor(make_repo(), "0" * 40, "HEAD")


class HeadBefore(unittest.TestCase):
    """`head_before`: the commit HEAD's line stood on before a time, by
    commit dates — the stop's base when the kept one is gone."""

    T = 1_800_000_000  # the session's start, in whole seconds

    def _commit_at(self, d: Path, msg: str, epoch: int) -> str:
        (d / f"{msg}.txt").write_text(msg)
        subprocess.run(["git", "add", "-A"], cwd=d, check=True)
        stamp = f"@{epoch} +0000"
        subprocess.run(
            ["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", msg],
            cwd=d,
            check=True,
            env={**os.environ, "GIT_COMMITTER_DATE": stamp, "GIT_AUTHOR_DATE": stamp},
        )
        return repo.head_sha(d)

    def _at(self, epoch: int) -> datetime:
        return datetime.fromtimestamp(epoch, tz=timezone.utc)

    def test_the_parent_of_the_oldest_commit_dated_since(self):
        d = make_repo(commit=False)
        root = self._commit_at(d, "old", self.T - 60)
        self._commit_at(d, "first", self.T)  # the same second counts
        head = self._commit_at(d, "second", self.T + 60)
        self.assertEqual(repo.head_before(d, self._at(self.T)), root)
        # a naive time is local time, the same instant
        naive = self._at(self.T).astimezone().replace(tzinfo=None)
        self.assertEqual(repo.head_before(d, naive), root)
        self.assertEqual(repo.head_before(d, self._at(self.T + 61)), head)

    def test_a_root_commit_dated_since_is_every_commit(self):
        d = make_repo(commit=False)
        self._commit_at(d, "first", self.T + 1)
        self.assertEqual(repo.head_before(d, self._at(self.T)), "")

    def test_an_unborn_head_is_none(self):
        self.assertIsNone(repo.head_before(make_repo(commit=False), self._at(self.T)))


class GitHomes(unittest.TestCase):
    """The git questions asked in one place: HEAD, a
    dirty tree, a path in the git directory, the files a state holds."""

    def _commit(self, d: Path) -> None:
        subprocess.run(["git", "add", "-A"], cwd=d, check=True)
        subprocess.run(
            ["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "c"],
            cwd=d,
            check=True,
        )

    def test_head_sha_short_and_outside_a_repository(self):
        d = make_repo()
        full, short = repo.head_sha(d), repo.head_sha(d, short=True)
        self.assertEqual(len(full), 40)
        self.assertTrue(full.startswith(short) and 4 <= len(short) < 40)
        self.assertEqual(repo.head_sha(Path(tempfile.mkdtemp())), "")

    def test_tree_dirty_counts_untracked_files_unless_told_not_to(self):
        d = make_repo()
        self.assertFalse(repo.tree_dirty(d))
        (d / "new.txt").write_text("y")
        self.assertTrue(repo.tree_dirty(d))
        self.assertFalse(repo.tree_dirty(d, untracked=False))
        (d / "f.txt").write_text("changed")
        self.assertTrue(repo.tree_dirty(d, untracked=False))
        self.assertFalse(repo.tree_dirty(Path(tempfile.mkdtemp())))

    def test_git_dir_path_is_the_worktrees_own_or_the_common_one(self):
        d = make_repo()
        self.assertEqual(repo.git_dir_path(d, "x"), d / ".git" / "x")
        wt = Path(tempfile.mkdtemp()) / "wt"
        subprocess.run(
            ["git", "worktree", "add", "-q", "--detach", str(wt)], cwd=d, check=True
        )
        own = repo.git_dir_path(wt, "x")
        self.assertIsNotNone(own)
        assert own is not None
        self.assertEqual(
            own.parent.parent.resolve(), (d / ".git" / "worktrees").resolve()
        )
        common = repo.git_dir_path(wt, "x", common=True)
        assert common is not None
        self.assertEqual(common.resolve(), (d / ".git" / "x").resolve())
        self.assertIsNone(repo.git_dir_path(Path(tempfile.mkdtemp()), "x"))

    def test_files_at_the_index_and_a_revision_under_a_folder(self):
        d = make_repo()
        (d / "audits" / "sub").mkdir(parents=True)
        (d / "audits" / "r.toml").write_text("a")
        (d / "audits" / "sub" / "s.toml").write_text("b")
        (d / "other.toml").write_text("c")
        self.assertEqual(repo.files_at(d, d / "audits"), set())  # nothing staged yet
        self.assertEqual(repo.files_at(d, d / "audits", "HEAD"), set())
        subprocess.run(["git", "add", "audits"], cwd=d, check=True)
        self.assertEqual(repo.files_at(d, d / "audits"), {"r.toml", "sub/s.toml"})
        self.assertEqual(repo.files_at(d, d / "audits", "HEAD"), set())
        self._commit(d)
        self.assertEqual(
            repo.files_at(d, d / "audits", "HEAD"), {"r.toml", "sub/s.toml"}
        )
        # the repository itself as the folder: every file, named from its root
        self.assertEqual(
            repo.files_at(d, d),
            {"f.txt", "other.toml", "audits/r.toml", "audits/sub/s.toml"},
        )
        self.assertEqual(
            repo.files_at(d, d, "HEAD"),
            {"f.txt", "other.toml", "audits/r.toml", "audits/sub/s.toml"},
        )

    def test_text_at_reads_a_paths_own_entry_and_indexed_links_names_links(self):
        """A link in the tree is not followed to another entry, and a link
        git holds reads as the target it writes; `indexed_links` lists the
        links with their targets (a report linked into data/)."""
        d = make_repo()
        (d / "data").mkdir()
        (d / "data" / "R.md").write_text("behind the link\n")
        (d / "R.md").write_text("own entry\n")
        (d / "L.md").symlink_to(Path("data") / "R.md")
        subprocess.run(["git", "add", "-A"], cwd=d, check=True)
        self.assertEqual(repo.text_at(d, d / "L.md"), "data/R.md")
        self.assertEqual(repo.indexed_links(d), {d.resolve() / "L.md": "data/R.md"})
        (d / "R.md").unlink()
        (d / "R.md").symlink_to(Path("data") / "R.md")  # the tree only
        self.assertEqual(repo.text_at(d, d / "R.md"), "own entry\n")
        self.assertEqual(repo.own_path(d / "R.md"), d.resolve() / "R.md")
        self.assertEqual(repo.indexed_links(make_repo()), {})

    def test_under_root_holds_a_link_where_it_lies(self):
        d = make_repo()
        elsewhere = Path(tempfile.mkdtemp())
        (elsewhere / "x.md").write_text("x")
        (d / "in.md").symlink_to(elsewhere / "x.md")
        (elsewhere / "back.md").symlink_to(d / "f.txt")
        self.assertTrue(repo.under_root(d, d / "in.md"))
        self.assertFalse(repo.under_root(d, elsewhere / "back.md"))
        self.assertTrue(repo.under_root(d, d / "f.txt"))

    def test_files_at_says_none_for_no_state_and_raises_for_a_failure(self):
        unborn = make_repo(commit=False)
        (unborn / "audits").mkdir()
        self.assertIsNone(repo.files_at(unborn, unborn / "audits", "HEAD"))
        self.assertEqual(
            repo.files_at(unborn, unborn / "audits"), set()
        )  # the index exists
        bare = Path(tempfile.mkdtemp())
        (bare / ".git").mkdir()  # a `.git` git does not take for a repository
        (bare / "audits").mkdir()
        self.assertIsNone(repo.files_at(bare, bare / "audits"))
        d = make_repo()
        self.assertIsNone(repo.files_at(d, d / "audits", "no-such-rev"))


class AuditCommand(unittest.TestCase):
    """`commands.audit_command`: the one builder of a printed audit step — paths
    as the working directory reaches them, quoted, `--protocol` where the
    area holds several."""

    def test_quoted_from_here_and_the_protocol_where_several(self):
        root = Path(tempfile.mkdtemp()) / "my lab"
        area = root / "experiments" / "01-x"
        area.mkdir(parents=True)
        (area / "PROTOCOL-a.md").write_text("# a\n")
        one = commands.audit_command(
            area,
            "--review",
            "--record",
            "r 1.toml",
            protocol=area / "PROTOCOL-a.md",
            base=root,
        )
        self.assertEqual(
            one.line, "labkit-audit experiments/01-x --review --record 'r 1.toml'"
        )
        (area / "PROTOCOL-b.md").write_text("# b\n")
        two = commands.audit_command(
            area, "--mode", "analysis", protocol=area / "PROTOCOL-b.md", base=root
        )
        self.assertEqual(
            two.line,
            "labkit-audit experiments/01-x --mode analysis "
            "--protocol experiments/01-x/PROTOCOL-b.md",
        )
        self.assertEqual(
            commands.audit_command(area, base=root.parent).line,
            "labkit-audit 'my lab/experiments/01-x'",
        )
        # runs as printed: the words read back to the area and the protocol from there
        words = shlex.split(two.line)
        self.assertTrue((root / words[1]).is_dir() and (root / words[-1]).is_file())

    def test_the_slot_values_are_the_area_and_the_audit_head(self):
        # `area_slots` fills `gate.Findings` and `gate.fill_slots` alike
        root = Path(tempfile.mkdtemp())
        area = root / "experiments" / "01-x"
        area.mkdir(parents=True)
        (area / "PROTOCOL-a.md").write_text("# a\n")
        self.assertEqual(
            commands.area_slots(area, area / "PROTOCOL-a.md", base=root),
            {"area": "experiments/01-x", "audit": "labkit-audit experiments/01-x"},
        )
        (area / "PROTOCOL-b.md").write_text("# b\n")
        self.assertEqual(
            commands.area_slots(area, area / "PROTOCOL-a.md", base=root)["audit"],
            "labkit-audit experiments/01-x --protocol experiments/01-x/PROTOCOL-a.md",
        )


class RunlogGitState(unittest.TestCase):
    def test_unborn_head_is_a_state_not_an_error(self):
        self.assertEqual(provenance.git_state(make_repo(commit=False)), "no-git")

    def test_committed_and_dirty(self):
        r = make_repo()
        clean = provenance.git_state(r)
        self.assertNotIn("+dirty", clean)
        (r / "g.txt").write_text("y")
        self.assertEqual(provenance.git_state(r), clean + "+dirty")

    def test_the_end_state_ignores_untracked_files_but_not_tracked_drift(self):
        r = make_repo()
        clean = provenance.git_state(r)
        (r / "g.txt").write_text("y")  # untracked: counts at start, not at the end
        self.assertEqual(provenance.git_state(r, untracked=False), clean)
        (r / "f.txt").write_text("changed")  # tracked drift counts at both
        self.assertEqual(provenance.git_state(r, untracked=False), clean + "+dirty")

    def test_a_run_in_a_clean_tree_is_indexed_clean_despite_its_own_products(self):
        import json

        r = make_repo()
        clean = provenance.git_state(r)
        old_argv = sys.argv[0]
        sys.argv[0] = str(r / "f.txt")
        try:
            with runlog.run("t", config={}, base_dir=r) as run:
                run.metrics(n=1)
        finally:
            sys.argv[0] = old_argv
        comp = json.loads((run.dir / "completion.json").read_text(encoding="utf-8"))
        self.assertEqual(comp["git"], clean)  # runs/<id>/ and runs.tsv are its own
        row = (r / "runs.tsv").read_text(encoding="utf-8").splitlines()[1].split("\t")
        self.assertEqual(row[1], clean)


class Shown(unittest.TestCase):
    def test_below_the_base_relative_else_absolute(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d).resolve() / "repo"
            (base / "lib").mkdir(parents=True)
            self.assertEqual(repo.shown(base / "lib" / "a.py", base), "lib/a.py")
            outside = Path(d).resolve() / "elsewhere.py"
            self.assertEqual(repo.shown(outside, base), outside.as_posix())

    def test_a_path_below_the_base_only_through_a_link_is_still_below(self):
        """One side resolved, the other not, found nothing below (macOS
        /var is /private/var)."""
        with tempfile.TemporaryDirectory() as d:
            real = Path(d).resolve() / "real"
            (real / "lib").mkdir(parents=True)
            link = Path(d).resolve() / "link"
            link.symlink_to(real)
            self.assertEqual(repo.shown(link / "lib" / "a.py", real), "lib/a.py")
            self.assertEqual(repo.shown(real / "lib" / "a.py", link), "lib/a.py")


class AdoptCommand(unittest.TestCase):
    """The adopt line names the protocol as the working directory reaches
    it: a bare file name would fail from the repo root."""

    def test_the_protocol_is_named_from_the_working_directory(self):
        import os

        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            proto = root / "experiments" / "01-x" / "PROTOCOL-x.md"
            proto.parent.mkdir(parents=True)
            old = Path.cwd()
            try:
                os.chdir(root)
                at_root = commands.adopt_command(proto, "R1")
                os.chdir(proto.parent)
                in_area = commands.adopt_command(proto)
                os.chdir(root.parent)
                above = commands.adopt_command(proto)
            finally:
                os.chdir(old)
        self.assertEqual(at_root.line, "labkit-adopt experiments/01-x R1")
        self.assertEqual(in_area.line, "labkit-adopt . <run_id>")
        self.assertEqual(
            above.line, f"labkit-adopt {root.name}/experiments/01-x <run_id>"
        )


class StampedImports(unittest.TestCase):
    """A measure script stamped before the step commands moved imports
    `next_after_run` from repo: it still runs, on the one implementation."""

    def test_the_old_import_forwards_to_commands(self):
        from labkit.formats import commands

        protocol = Path("experiments/01-x/PROTOCOL-x.md")
        self.assertEqual(
            repo.next_after_run(protocol, "r1"),
            commands.next_after_run(protocol, "r1"),
        )


class CheckoutCommand(unittest.TestCase):
    """Every restore from git a way out names is one line, its path quoted:
    a path with a space gave an unquoted, broken command."""

    def test_a_path_is_quoted_and_a_placeholder_stays_bare(self):
        from labkit.formats import commands

        self.assertEqual(
            str(commands.checkout_command("my area/REPORT.md")),
            "git checkout HEAD -- 'my area/REPORT.md'",
        )
        self.assertEqual(
            str(commands.checkout_command("<path>")), "git checkout HEAD -- <path>"
        )
        self.assertEqual(
            str(commands.checkout_command("a.md", "abc123")),
            "git checkout abc123 -- a.md",
        )
        self.assertEqual(commands.checkout_command("a.md").name, commands.RESTORE)


if __name__ == "__main__":
    unittest.main()


class EveryBuilderIsACommand(unittest.TestCase):
    """Every builder returns a `commands.Command` whose `str()` is its
    line — so a finding's text embeds it — and whose name and kind are the
    table's."""

    def test_names_kinds_and_lines(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            area = root / "experiments" / "01-x"
            area.mkdir(parents=True)
            proto = area / "PROTOCOL-x.md"
            proto.write_text("# x\n")
            old = Path.cwd()
            os.chdir(root)
            try:
                built = {
                    commands.ADOPT: commands.adopt_command(proto, "R1"),
                    commands.WITHDRAW: commands.withdraw_command(proto),
                    commands.MEASURE: commands.measure_command(area),
                    commands.CHECK: commands.gate_command("finalize", area),
                    commands.INTO: commands.into_command(proto, root / "REPORT.md"),
                    commands.HANDOVER: commands.handover_command(proto),
                    commands.AUDIT: commands.audit_command(area, "--mode", "analysis"),
                    commands.DECIDE: commands.decide_command(
                        area, 1, "fixed", "<why>", "r.toml"
                    ),
                    commands.REVIEW: commands.report_review_command(
                        area, root / "REPORT.md", proto
                    ),
                    commands.RENDER: commands.render_command(),
                }
            finally:
                os.chdir(old)
        for name, command in built.items():
            with self.subTest(name=name):
                self.assertIsInstance(command, commands.Command)
                self.assertEqual(command.name, name)
                self.assertEqual(str(command), command.line)
                self.assertEqual(command.kind, commands.COMMAND_KIND[name])
        self.assertEqual(commands.contract_command(proto).name, commands.CHECK)
        self.assertEqual(
            built[commands.MEASURE].line,
            ".venv/bin/python experiments/01-x/scripts/01_measure.py",
        )
        self.assertEqual(
            built[commands.RENDER].line, "protocol-fill <PROTOCOL> --render"
        )
        self.assertEqual(
            commands.render_command(from_run=True).line,
            "protocol-fill <PROTOCOL> --from-run",
        )


class BuildersUnderAPathWithASpace(unittest.TestCase):
    """A builder's line reads back (`shlex.split`) as the words it means
    under a path with a space, and a `<PROTOCOL>` placeholder or an area
    slot stays bare. The twin: a plain path is printed bare."""

    AREA = Path("my lab") / "01 x"
    PROTOCOL = AREA / "PROTOCOL-x.md"

    def test_each_line_reads_back_as_its_words(self):
        named = "my lab/01 x/PROTOCOL-x.md"
        for command, words in (
            (commands.list_command(self.PROTOCOL), ["protocol-fill", named, "--list"]),
            (commands.wait_command(self.AREA), ["runlog", "my lab/01 x", "--wait"]),
            (commands.gate_command("runlog", self.AREA), ["runlog", "my lab/01 x"]),
            (
                commands.detached_start_command(self.AREA, "python x.py"),
                ["runlog", "start", "my lab/01 x", "--", "python", "x.py"],
            ),
            (
                commands.reported_check_command(Path("my lab") / "REPORT.md"),
                ["report-check", "--if-reported", "my lab/REPORT.md"],
            ),
            (
                commands.gate_command("intent-check", self.PROTOCOL),
                ["intent-check", named],
            ),
            (
                commands.freeze_command(
                    self.PROTOCOL, "2026-01-01T10-00-preflight.toml"
                ),
                ["protocol-fill", named, "--freeze", "2026-01-01T10-00-preflight.toml"],
            ),
            (
                commands.into_command(self.PROTOCOL, Path("my lab") / "REPORT.md"),
                ["protocol-fill", named, "--into", "my lab/REPORT.md"],
            ),
            (
                commands.fill_command(None, "report=my report.md"),
                ["protocol-fill", "<PROTOCOL>", "report=my report.md"],
            ),
        ):
            with self.subTest(line=command.line):
                self.assertEqual(shlex.split(command.line), words)

    def test_a_placeholder_and_a_slot_stay_bare(self):
        self.assertEqual(
            commands.freeze_command(None, "r.toml").line,
            "protocol-fill <PROTOCOL> --freeze r.toml",
        )
        self.assertEqual(
            commands.into_command(None, Path("my lab") / "REPORT.md").line,
            "protocol-fill <PROTOCOL> --into 'my lab/REPORT.md'",
        )
        slot = commands.measure_slot_command("<area>")
        self.assertEqual(slot.line, ".venv/bin/python <area>/scripts/01_measure.py")
        self.assertEqual(slot.name, commands.MEASURE)
        # filled as a gate fills it (`gate.Findings.take`), the line runs
        self.assertEqual(
            shlex.split(slot.line.replace("<area>", shlex.quote("my lab/01 x"))),
            [".venv/bin/python", "my lab/01 x/scripts/01_measure.py"],
        )

    def test_the_lines_in_the_repos_environment(self):
        """Every printed line that names a command under `.venv/bin`, as it
        was spelled at its sites before it had one home."""
        self.assertEqual(commands.HOOKS_INSTALL, ".venv/bin/labkit-hooks install")
        self.assertEqual(
            commands.PIP_INSTALL, ".venv/bin/pip install -r requirements.txt"
        )
        self.assertEqual(
            commands.LOCK_WRITE, ".venv/bin/pip freeze > requirements.lock"
        )
        tests = commands.pytest_command("tests/test_01_x.py", "my lab/test_02_y.py")
        self.assertEqual(
            tests.line,
            ".venv/bin/python -m pytest tests/test_01_x.py 'my lab/test_02_y.py'",
        )
        self.assertEqual(tests.name, commands.CHECK)
        with self.assertRaises(ValueError):
            commands.pytest_command()
        check = commands.script_check_command(
            Path.cwd() / "my lab" / "02_analyze.py", "--check", "--protocol", "P x.md"
        )
        self.assertEqual(
            check.line,
            ".venv/bin/python 'my lab/02_analyze.py' --check --protocol 'P x.md'",
        )
        self.assertEqual(check.name, commands.CHECK)
        listed = commands.runlog_placeholder_command()
        self.assertEqual(listed.line, "runlog <area>")
        self.assertEqual(listed.name, commands.CHECK)
        waiting = commands.runlog_placeholder_command(wait=True)
        self.assertEqual(waiting.line, "runlog <area> --wait")
        self.assertEqual(waiting.name, commands.WAIT)
        self.assertEqual(
            commands.lab_stamp_command().line, ".venv/bin/labkit-init lab ."
        )
        named = commands.lab_stamp_command("my lab")
        self.assertEqual(named.line, ".venv/bin/labkit-init lab . --name 'my lab'")
        self.assertEqual(named.name, commands.INIT)

    def test_a_stage_line_names_every_path_after_the_dashes(self):
        line = commands.stage_command(self.AREA / "a b.txt", self.AREA / "c.txt").line
        self.assertEqual(
            shlex.split(line),
            ["git", "add", "--", "my lab/01 x/a b.txt", "my lab/01 x/c.txt"],
        )
        self.assertEqual(
            commands.stage_command(Path("area") / "c.txt").line,
            "git add -- area/c.txt",
        )
        with self.assertRaises(ValueError):
            commands.stage_command()

    def test_the_twin_a_plain_path_is_printed_bare(self):
        protocol = Path("area") / "PROTOCOL-x.md"
        self.assertEqual(
            commands.list_command(protocol).line,
            "protocol-fill area/PROTOCOL-x.md --list",
        )
        self.assertEqual(
            commands.wait_command(protocol.parent).line, "runlog area --wait"
        )
        start = commands.detached_start_command(protocol.parent)
        self.assertEqual(start.line, "runlog start area -- <the same command>")
        self.assertEqual(start.name, commands.MEASURE)
        self.assertEqual(commands.list_command(protocol).name, commands.CHECK)
        self.assertEqual(commands.wait_command(protocol.parent).name, commands.WAIT)
        self.assertEqual(
            commands.freeze_command(protocol).line,
            "protocol-fill area/PROTOCOL-x.md --freeze",
        )


class OnlyProtocol(unittest.TestCase):
    """`repo.only_protocol` is the one answer to "the area's one protocol,
    else none" (the audit of 2026-11-08, H8: three hand copies)."""

    def test_the_one_protocol_else_none(self):
        one, two = Path("a/PROTOCOL-x.md"), Path("a/PROTOCOL-y.md")
        self.assertEqual(repo.only_protocol([one]), one)
        self.assertIsNone(repo.only_protocol([]))
        self.assertIsNone(repo.only_protocol([one, two]))

    def test_no_reader_spells_it_by_hand(self):
        import labkit

        root = Path(labkit.__file__).parent
        spelled = re.compile(r"protocols\[0\] if len\(\w*protocols\) == 1")
        by_hand = [
            str(f.relative_to(root))
            for f in root.rglob("*.py")
            if f.name != "repo.py" and spelled.search(f.read_text(encoding="utf-8"))
        ]
        self.assertEqual(by_hand, [])
