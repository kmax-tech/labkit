"""Tests for `runs.is_alive` — the question "is this run still going?".

Why this deserves tests: the working standard says what is currently running
gets **looked up, not asked about**. A wrong answer is therefore more
expensive than none — it keeps a dead run from being restarted.

The OS recycles PIDs: a dead run's PID may belong to another process (a
macOS service, say), and an existence check via `os.kill(pid, 0)` cannot
notice that in principle.
"""

import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # the package under test

from labkit.run import runlog  # noqa: E402
from labkit.formats.runs import _command_of, is_alive  # noqa: E402


#: the real `ps` integration needs `ps`; where it is missing (a sandbox) the
#: test is skipped, not failed — the logic around it is tested without it
PS = _command_of(os.getpid()) is not None


class TestIsAlive(unittest.TestCase):
    @unittest.skipUnless(
        PS, "ps unavailable here — the integration has nothing to read"
    )
    def test_our_own_process_counts_as_alive_for_its_own_script(self):
        cmd = _command_of(os.getpid())
        assert cmd is not None
        token = next(t for t in cmd.split() if t)  # any real token
        self.assertTrue(is_alive(os.getpid(), token))

    def test_a_recycled_pid_is_not_reported_as_running(self):
        """A recycled PID: alive, but a different process."""
        self.assertFalse(is_alive(os.getpid(), "05_refusal.py"))

    def test_a_dead_pid_is_false(self):
        dead = 999_999  # practically surely free
        try:
            os.kill(dead, 0)
        except ProcessLookupError:
            self.assertFalse(is_alive(dead, "irgendein_skript.py"))
        except PermissionError:
            self.skipTest("PID unexpectedly taken")

    def test_unknown_is_none_not_true(self):
        """Without a script name the question is undecidable — better `None`
        than a false `True`."""
        self.assertIsNone(is_alive(os.getpid(), None))
        self.assertIsNone(is_alive(os.getpid(), ""))

    def test_a_missing_pid_field_is_none(self):
        self.assertIsNone(is_alive(None, "x.py"))
        self.assertIsNone(is_alive("81892", "x.py"))  # string, not int

    def test_a_pid_larger_than_any_process_id_is_none(self):
        """A record with a PID the system cannot hold names no process:
        undecidable, not a traceback and not a "dead" that frees a lease."""
        self.assertIsNone(is_alive(2**31, "x.py"))
        self.assertIsNone(is_alive(2**70, "x.py"))


if __name__ == "__main__":
    unittest.main()


class TestOutputsJson(unittest.TestCase):
    """runlog.Run.output: whoever stands inside the run dir must be able to
    answer where the run wrote WITHOUT reading source code — config.json
    freezes only the INPUTS."""

    def test_registered_output_lands_in_outputs_json_with_hash(self):
        import json
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            out = d / "output" / "x.jsonl"
            out.parent.mkdir()
            with runlog.run("t", config={}, base_dir=d) as r:
                out.write_text("a\nb\n", encoding="utf-8")
                r.output(out)
            oj = json.loads(
                next((d / "runs").glob("*/outputs.json")).read_text(encoding="utf-8")
            )
            self.assertEqual(oj[0]["lines"], 2)
            self.assertEqual(len(oj[0]["sha256"]), 16)

    def test_a_missing_file_is_named_not_silenced(self):
        import json
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            with runlog.run("t", config={}, base_dir=d) as r:
                r.output(d / "output" / "nie-geschrieben.jsonl")
            oj = json.loads(
                next((d / "runs").glob("*/outputs.json")).read_text(encoding="utf-8")
            )
            self.assertIsNone(oj[0]["sha256"])
            self.assertIn("absent", oj[0]["note"])


class TestUntrackedSourceSnapshot(unittest.TestCase):
    """source-untracked/: on the first run of a fresh area the WHOLE
    scripts/ folder is untracked, in no commit and no diff, so sibling
    modules are saved beside the script: patch = tracked drift,
    source-untracked/ = what git does not see."""

    def _repo(self, d):
        import subprocess

        for cmd in (
            ["git", "init", "-q"],
            ["git", "config", "user.email", "t@t"],
            ["git", "config", "user.name", "t"],
        ):
            subprocess.run(cmd, cwd=d, capture_output=True)

    def test_untracked_siblings_are_copied_tracked_ones_not(self):
        import json
        import subprocess
        import sys
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            self._repo(d)
            scripts = d / "scripts"
            scripts.mkdir()
            entry = scripts / "01_measure.py"
            entry.write_text("# entry\n")
            (scripts / "helper.py").write_text("# untracked sibling\n")
            tracked = scripts / "committed.py"
            tracked.write_text("# tracked\n")
            (scripts / "output").mkdir()
            (scripts / "output" / "x.jsonl").write_text("{}\n")
            subprocess.run(
                ["git", "add", "scripts/committed.py"], cwd=d, capture_output=True
            )
            subprocess.run(["git", "commit", "-qm", "x"], cwd=d, capture_output=True)
            old_argv = sys.argv[0]
            sys.argv[0] = str(entry)
            try:
                with runlog.run("t", config={}, base_dir=d):
                    pass
            finally:
                sys.argv[0] = old_argv
            run_dir = next((d / "runs").glob("*"))
            copied = sorted(
                p.name for p in (run_dir / "source-untracked").rglob("*.py")
            )
            self.assertIn("helper.py", copied)
            self.assertIn("01_measure.py", copied)  # the entry itself is untracked too
            self.assertNotIn("committed.py", copied)  # tracked -> the diff's business
            self.assertEqual(
                [],
                [p.name for p in (run_dir / "source-untracked").rglob("*.jsonl")],
                "output/ must not enter the source snapshot",
            )
            cfg = json.loads((run_dir / "config.json").read_text(encoding="utf-8"))
            self.assertIn("helper.py", cfg["untracked_sources"])

    def test_a_script_with_a_non_ascii_name_is_copied_too(self):
        # git's text listing quotes such a name ("gr\303\266\303\237e.py"),
        # so the entry was not found among the untracked files and nothing
        # was copied
        import sys
        import tempfile
        from pathlib import Path
        from unittest import mock

        from labkit.run import provenance

        with tempfile.TemporaryDirectory() as td:
            d = Path(td).resolve()
            self._repo(d)
            scripts = d / "scripts"
            scripts.mkdir()
            entry = scripts / "größe.py"
            entry.write_text("# entry\n", encoding="utf-8")
            (scripts / "helper.py").write_text("# sibling\n", encoding="utf-8")
            run_dir = d / "run"
            run_dir.mkdir()
            with mock.patch.object(sys, "argv", [str(entry)]):
                copied = provenance.snapshot_untracked_sources(run_dir)
            self.assertEqual(sorted(copied), ["größe.py", "helper.py"])

    def test_a_listing_git_refuses_is_no_empty_listing(self):
        # a failed git call must not read as "nothing untracked"
        import subprocess
        import sys
        import tempfile
        from pathlib import Path
        from unittest import mock

        from labkit.formats import repo
        from labkit.run import provenance

        with tempfile.TemporaryDirectory() as td:
            d = Path(td).resolve()
            self._repo(d)
            entry = d / "01_measure.py"
            entry.write_text("# entry\n", encoding="utf-8")
            refused = subprocess.CompletedProcess([], 128, "", "fatal: broken")
            with (
                mock.patch.object(sys, "argv", [str(entry)]),
                mock.patch.object(repo, "git_run", return_value=refused),
                self.assertRaises(repo.GitError) as raised,
            ):
                provenance.snapshot_untracked_sources(d)
            self.assertIn("fatal: broken", str(raised.exception))

    def test_a_run_start_tells_a_refused_listing_in_a_sentence(self):
        # the start refuses as its other refusals read, not with git's
        # error as a traceback, and leaves no run directory
        import tempfile
        from pathlib import Path
        from unittest import mock

        from labkit.formats import repo

        with tempfile.TemporaryDirectory() as td:
            d = Path(td).resolve()
            self._repo(d)
            refused = repo.GitError("git ls-files in scripts: fatal: broken")
            with (
                mock.patch.object(
                    runlog, "snapshot_untracked_sources", side_effect=refused
                ),
                self.assertRaises(SystemExit) as raised,
            ):
                runlog.Run("t", config={}, base_dir=d)
            said = str(raised.exception)
            self.assertIn("runlog: the untracked files beside the script", said)
            self.assertIn("fatal: broken", said)
            self.assertIn("the run did not start", said)
            self.assertEqual(list((d / "runs").glob("*")), [])

    def test_outside_a_git_repo_nothing_falls_over(self):
        import sys
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            entry = d / "x.py"
            entry.write_text("# e\n")
            old_argv = sys.argv[0]
            sys.argv[0] = str(entry)
            try:
                with runlog.run("t", config={}, base_dir=d) as r:
                    r.metrics(n=1)
            finally:
                sys.argv[0] = old_argv

    def test_a_tracked_entry_does_not_trigger(self):
        # Area committed once -> from then on "commit before the run" applies,
        # not copying; a snapshot that keeps firing would hoover up data
        # (output/ and old runs/ along).
        import subprocess
        import sys
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            self._repo(d)
            scripts = d / "scripts"
            scripts.mkdir()
            entry = scripts / "01_measure.py"
            entry.write_text("# entry\n")
            subprocess.run(["git", "add", "-A"], cwd=d, capture_output=True)
            subprocess.run(["git", "commit", "-qm", "x"], cwd=d, capture_output=True)
            (scripts / "later.py").write_text("# new untracked sibling\n")
            old_argv = sys.argv[0]
            sys.argv[0] = str(entry)
            try:
                with runlog.run("t", config={}, base_dir=d):
                    pass
            finally:
                sys.argv[0] = old_argv
            run_dir = next((d / "runs").glob("*"))
            self.assertFalse((run_dir / "source-untracked").exists())
