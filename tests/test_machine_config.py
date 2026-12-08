"""The machine's settings file names the git program labkit starts, and nothing else.

`~/.labkit/config.toml` (`machine_config`) holds one setting, `git_program`:
the absolute path of the git executable for labkit's own git calls. Held
here: without the file or the line it is `git` on PATH, as before; a path
that names no executable file, a key labkit does not know and a file that
does not read end with a sentence naming the file; `repo.git_run` and
`repo.blob_bytes` start the named program and leave the environment of
every process as it is; settings that do not read end a command at its
first git call (exit 2, `claude-hook` and `codex-hook` exit 1) and leave a
command that calls no git alone.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from labkit.formats import console, files, machine_config, repo
import repo_fixture


def recording_git(folder: Path, name: str = "git") -> tuple[Path, Path]:
    """A stand-in for git under FOLDER: (the program, the file it writes).

    The program appends one line per call to the file — its own path, a tab,
    the PATH it was started with — and then runs the real git with its
    arguments.
    """
    real = shutil.which("git")
    assert real is not None, "the suite needs git on PATH"
    calls = folder / f"{name}.calls"
    program = folder / name
    program.write_text(
        f'#!/bin/sh\nprintf \'%s\\t%s\\n\' "$0" "$PATH" >> "{calls}"\nexec "{real}" "$@"\n',
        encoding="utf-8",
    )
    program.chmod(program.stat().st_mode | stat.S_IXUSR)
    return program, calls


class SettingsFile(unittest.TestCase):
    """What `machine_config.git_program` answers for a settings file."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.config = self.tmp / "config.toml"
        patched = mock.patch.dict(
            os.environ, {machine_config.CONFIG_ENV: str(self.config)}
        )
        patched.start()
        self.addCleanup(patched.stop)

    def refusal(self, text: str) -> str:
        """The sentence `git_program` raises for a settings file holding TEXT."""
        self.config.write_text(text, encoding="utf-8")
        with self.assertRaises(machine_config.MachineConfigError) as raised:
            machine_config.git_program()
        return str(raised.exception)

    def test_an_empty_file_leaves_git_on_path(self):
        self.config.write_text("", encoding="utf-8")
        self.assertEqual(machine_config.git_program(), "git")

    def test_the_named_executable_is_the_git_program(self):
        program, _ = recording_git(self.tmp)
        self.config.write_text(f'git_program = "{program}"\n', encoding="utf-8")
        self.assertEqual(machine_config.git_program(), str(program))

    def test_without_the_default_file_it_is_git_on_path(self):
        home = self.tmp / "home"
        home.mkdir()
        with mock.patch.dict(os.environ, {"HOME": str(home)}):
            del os.environ[machine_config.CONFIG_ENV]
            self.assertEqual(
                machine_config.config_path(), home / ".labkit" / "config.toml"
            )
            self.assertEqual(machine_config.git_program(), "git")

    def test_the_default_file_is_read(self):
        home = self.tmp / "home"
        (home / ".labkit").mkdir(parents=True)
        program, _ = recording_git(self.tmp)
        (home / ".labkit" / "config.toml").write_text(
            f'git_program = "{program}"\n', encoding="utf-8"
        )
        with mock.patch.dict(os.environ, {"HOME": str(home)}):
            del os.environ[machine_config.CONFIG_ENV]
            self.assertEqual(machine_config.git_program(), str(program))

    def test_a_file_named_by_the_variable_and_missing_is_refused(self):
        with self.assertRaises(machine_config.MachineConfigError) as raised:
            machine_config.git_program()
        self.assertIn(str(self.config), str(raised.exception))
        self.assertIn(machine_config.CONFIG_ENV, str(raised.exception))

    def test_a_path_that_names_no_file_is_refused(self):
        why = self.refusal(f'git_program = "{self.tmp / "absent"}"\n')
        self.assertIn(str(self.config), why)
        self.assertIn("git_program", why)
        self.assertIn("names no file", why)

    def test_a_folder_is_refused(self):
        self.assertIn("a folder", self.refusal(f'git_program = "{self.tmp}"\n'))

    def test_a_file_that_is_not_executable_is_refused(self):
        plain = self.tmp / "git"
        plain.write_text("#!/bin/sh\n", encoding="utf-8")
        self.assertIn("not executable", self.refusal(f'git_program = "{plain}"\n'))

    def test_a_bare_name_is_refused(self):
        # `git` alone would be looked up on PATH again: the setting names one file
        self.assertIn("absolute path", self.refusal('git_program = "git"\n'))

    def test_a_relative_path_is_refused(self):
        self.assertIn("absolute path", self.refusal('git_program = "bin/git"\n'))

    def test_a_home_shorthand_is_refused(self):
        self.assertIn("absolute path", self.refusal('git_program = "~/bin/git"\n'))

    def test_arguments_after_the_path_name_no_file(self):
        program, _ = recording_git(self.tmp)
        why = self.refusal(f'git_program = "{program} --no-pager"\n')
        self.assertIn("names no file", why)
        self.assertIn("takes no arguments", why)

    def test_a_link_to_nothing_is_refused(self):
        link = self.tmp / "git"
        link.symlink_to(self.tmp / "gone")
        self.assertIn("no file to execute", self.refusal(f'git_program = "{link}"\n'))

    def test_a_value_that_is_no_string_is_refused(self):
        self.assertIn("a string", self.refusal('git_program = ["/usr/bin/git"]\n'))

    def test_a_key_labkit_does_not_know_is_refused(self):
        why = self.refusal('git_programm = "/usr/bin/git"\n')
        self.assertIn("git_programm", why)
        self.assertIn("git_program", why.replace("git_programm", ""))

    def test_a_table_is_refused_as_an_unknown_key(self):
        self.assertIn("[git]", self.refusal('[git]\nprogram = "/usr/bin/git"\n'))

    def test_text_that_is_no_toml_is_refused(self):
        self.assertIn("TOML", self.refusal("git_program = /usr/bin/git\n"))

    def test_bytes_that_are_no_utf8_are_refused(self):
        self.config.write_bytes(b'git_program = "\xff"\n')
        with self.assertRaises(machine_config.MachineConfigError) as raised:
            machine_config.git_program()
        self.assertIn("UTF-8", str(raised.exception))

    def test_the_file_holds_the_git_program_and_nothing_else(self):
        # A setting of the machine is in no repository and in no run's record:
        # one that could change a reported number would make the number depend
        # on a file nobody can read back. Adding a key means deciding that.
        self.assertEqual(machine_config.KEYS, frozenset({"git_program"}))


class LabkitsOwnGitCalls(unittest.TestCase):
    """`repo` starts the configured program and changes no environment."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.root = self.tmp / "repo"
        self.root.mkdir()
        repo_fixture.init_repo(self.root)
        (self.root / "a.txt").write_text("a\n", encoding="utf-8")
        repo_fixture.git(self.root, "add", "a.txt")
        repo_fixture.git(self.root, "commit", "-qm", "one")
        self.config = self.tmp / "config.toml"
        self.config.write_text("", encoding="utf-8")
        patched = mock.patch.dict(
            os.environ, {machine_config.CONFIG_ENV: str(self.config)}
        )
        patched.start()
        self.addCleanup(patched.stop)

    def configure(self, program: Path) -> None:
        self.config.write_text(f'git_program = "{program}"\n', encoding="utf-8")

    def test_git_run_starts_the_configured_program(self):
        program, calls = recording_git(self.tmp)
        self.configure(program)
        head = repo.head_sha(self.root)
        self.assertEqual(head, repo_fixture.git(self.root, "rev-parse", "HEAD"))
        self.assertEqual(calls.read_text().split("\t")[0], str(program))

    def test_blob_bytes_starts_the_configured_program(self):
        program, calls = recording_git(self.tmp)
        self.configure(program)
        sha = repo_fixture.git(self.root, "rev-parse", "HEAD:a.txt")
        self.assertEqual(repo.blob_bytes(self.root, sha), b"a\n")
        self.assertEqual(calls.read_text().split("\t")[0], str(program))

    def test_the_configured_program_gets_the_path_of_the_process(self):
        # the setting changes which program labkit starts, not the PATH: a
        # program labkit starts beside git (an area's tests, its analysis
        # script) finds what it found before
        program, calls = recording_git(self.tmp)
        self.configure(program)
        before = dict(os.environ)
        repo.head_sha(self.root)
        self.assertEqual(dict(os.environ), before)
        self.assertEqual(
            calls.read_text().rstrip("\n").split("\t")[1], os.environ["PATH"]
        )

    def test_without_the_setting_a_git_put_first_on_path_is_started(self):
        # a wrapper someone chose by putting it on PATH stays in force
        chosen = self.tmp / "chosen"
        chosen.mkdir()
        program, calls = recording_git(chosen)
        with mock.patch.dict(
            os.environ, {"PATH": f"{chosen}{os.pathsep}{os.environ['PATH']}"}
        ):
            repo.head_sha(self.root)
        self.assertEqual(calls.read_text().split("\t")[0], str(program))

    def test_the_setting_wins_over_a_git_put_first_on_path(self):
        chosen, named = self.tmp / "chosen", self.tmp / "named"
        chosen.mkdir()
        named.mkdir()
        _, on_path_calls = recording_git(chosen)
        program, calls = recording_git(named)
        self.configure(program)
        with mock.patch.dict(
            os.environ, {"PATH": f"{chosen}{os.pathsep}{os.environ['PATH']}"}
        ):
            repo.head_sha(self.root)
        self.assertEqual(calls.read_text().split("\t")[0], str(program))
        self.assertFalse(on_path_calls.exists())

    def test_a_caller_that_answers_for_a_failed_git_raises_for_broken_settings(self):
        # `head_sha` answers "" where git fails (no commit yet); settings
        # that do not read are no such answer and no GitError
        self.config.write_text('git_program = "/no/such/git"\n', encoding="utf-8")
        with self.assertRaises(machine_config.MachineConfigError) as raised:
            repo.head_sha(self.root)
        self.assertNotIsInstance(raised.exception, repo.GitError)


class ACommandUnderBrokenSettings(unittest.TestCase):
    """Settings that do not read end a command at its first git call, not
    at its start."""

    BROKEN = 'git_program = "/no/such/git"\n'

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.root = self.tmp / "repo"
        self.root.mkdir()
        repo_fixture.init_repo(self.root)
        self.config = self.tmp / "config.toml"
        self.config.write_text(self.BROKEN, encoding="utf-8")

    def exit_of(self, calls_git: bool) -> tuple[int, str, list[str]]:
        """(exit code, stderr, what main did) of a command under the broken
        settings file whose main makes a git call (CALLS_GIT) or none."""
        ran: list[str] = []

        def main(argv: list[str]) -> int:
            ran.append("main")
            if calls_git:
                repo.head_sha(self.root)
                ran.append("after git")
            return 0

        err = io.StringIO()
        with (
            mock.patch.dict(os.environ, {machine_config.CONFIG_ENV: str(self.config)}),
            mock.patch.object(sys, "argv", ["some-command"]),
            contextlib.redirect_stderr(err),
            self.assertRaises(SystemExit) as left,
        ):
            console.exit_with(main)
        code = left.exception.code
        assert isinstance(code, int)
        return code, err.getvalue(), ran

    def module_run(
        self, module: str, *args: str, stdin: str = ""
    ) -> subprocess.CompletedProcess[str]:
        """`python -m MODULE ARGS` in the repo, under the broken settings file."""
        return subprocess.run(
            [sys.executable, "-m", module, *args],
            input=stdin,
            cwd=self.root,
            capture_output=True,
            text=True,
            env={**os.environ, machine_config.CONFIG_ENV: str(self.config)},
        )

    def test_a_command_that_calls_no_git_runs(self):
        self.assertEqual(self.exit_of(calls_git=False), (0, "", ["main"]))

    def test_the_first_git_call_ends_the_command_with_exit_2(self):
        code, told, ran = self.exit_of(calls_git=True)
        self.assertEqual(code, 2)
        self.assertEqual(ran, ["main"])
        self.assertIn("some-command:", told)
        self.assertIn("git_program", told)
        self.assertIn("/no/such/git", told)
        self.assertNotIn("Traceback", told)

    def test_the_error_is_none_of_the_classes_a_check_catches_for_its_reader(self):
        # a check catches its reader's error (`except ReadError`, `except
        # ValueError`) and makes a finding of it; held here is the class
        # only — that the settings error is none of them — not a check run
        for caught in (files.Unread, files.ReadError, ValueError, OSError):
            self.assertFalse(issubclass(machine_config.MachineConfigError, caught))

    def test_a_hook_prints_its_help(self):
        asked = self.module_run("labkit.gates.claude_hooks", "--help")
        self.assertEqual(asked.returncode, 0, asked.stderr)
        self.assertIn("usage: claude-hook", asked.stdout)

    def test_the_claude_stop_hook_ends_with_1_not_2(self):
        # the hooks' own rule for a check that could not run
        # (`claude_hooks.main`): 2 would hold every stop until the file is
        # repaired
        hook = self.module_run(
            "labkit.gates.claude_hooks",
            "stop",
            stdin=json.dumps({"cwd": str(self.root), "session_id": "s"}),
        )
        self.assertEqual(hook.returncode, 1, hook.stderr)
        self.assertIn("claude-hook stop: could not check", hook.stderr)
        self.assertIn("git_program", hook.stderr)
        self.assertNotIn("Traceback", hook.stderr)

    def test_the_claude_hook_before_a_command_ends_with_1_not_2(self):
        # 1 lets the agent's command start, without the hook's check
        hook = self.module_run(
            "labkit.gates.claude_hooks",
            "pre-run",
            stdin=json.dumps(
                {
                    "cwd": str(self.root),
                    "session_id": "s",
                    "tool_name": "Bash",
                    "tool_input": {"command": "ls"},
                }
            ),
        )
        self.assertEqual(hook.returncode, 1, hook.stderr)
        self.assertIn("claude-hook pre-run: could not check", hook.stderr)
        self.assertIn("git_program", hook.stderr)
        self.assertNotIn("Traceback", hook.stderr)

    def test_the_commit_hook_holds_the_commit_with_1(self):
        hook = self.module_run("labkit.gates.claude_hooks", "pre-commit")
        self.assertEqual(hook.returncode, 1, hook.stderr)
        self.assertIn("claude-hook pre-commit: could not check", hook.stderr)
        self.assertIn("git_program", hook.stderr)
        self.assertNotIn("Traceback", hook.stderr)

    def test_codex_hooks_report_broken_settings_without_blocking_the_agent(
        self,
    ) -> None:
        for action, event_name in (
            ("pre-run", "PreToolUse"),
            ("post-change", "PostToolUse"),
            ("stop", "Stop"),
        ):
            with self.subTest(action=action):
                event = {
                    "hook_event_name": event_name,
                    "cwd": str(self.root),
                    "session_id": "config-test",
                    "stop_hook_active": False,
                    "tool_name": "Bash",
                    "tool_input": {"command": "ls"},
                }
                self.config.write_text(self.BROKEN, encoding="utf-8")
                hook = self.module_run(
                    "labkit.gates.codex_hooks", action, stdin=json.dumps(event)
                )
                self.assertEqual(hook.returncode, 1, hook.stderr)
                self.assertIn(f"codex-hook {action}: could not check", hook.stderr)
                self.assertIn(str(self.config), hook.stderr)
                self.assertIn("git_program", hook.stderr)
                self.assertNotIn("Traceback", hook.stderr)
                self.assertEqual(hook.stdout, "")

    def test_codex_pre_run_recovers_after_the_settings_are_repaired(self) -> None:
        event = json.dumps(
            {
                "hook_event_name": "PreToolUse",
                "cwd": str(self.root),
                "session_id": "config-recovery-test",
                "tool_name": "Bash",
                "tool_input": {"command": "ls"},
            }
        )
        broken = self.module_run("labkit.gates.codex_hooks", "pre-run", stdin=event)
        self.assertEqual(broken.returncode, 1, broken.stderr)
        self.config.write_text("", encoding="utf-8")
        repaired = self.module_run("labkit.gates.codex_hooks", "pre-run", stdin=event)
        self.assertEqual(repaired.returncode, 0, repaired.stderr)
        self.assertEqual(repaired.stderr, "")

    def test_an_empty_settings_file_lets_the_git_call_through(self):
        self.config.write_text("", encoding="utf-8")
        self.assertEqual(self.exit_of(calls_git=True), (0, "", ["main", "after git"]))


class TheSuiteReadsNoMachine(unittest.TestCase):
    def test_the_suite_names_its_own_empty_settings_file(self):
        # tests/conftest.py: a settings file on the developer's machine must
        # not decide which git the suite, or a command it starts, runs
        named = Path(os.environ[machine_config.CONFIG_ENV])
        self.assertEqual(named.read_text(encoding="utf-8"), "")
        self.assertNotEqual(named, Path.home() / ".labkit" / "config.toml")


if __name__ == "__main__":
    unittest.main()
