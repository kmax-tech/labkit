"""The machine's settings file names the git program labkit starts, and nothing else.

`~/.labkit/config.toml` (`machine_config`) holds one setting, `git_program`:
the absolute path of the git executable for labkit's own git calls. Held
here: without the file or the line it is `git` on PATH, as before; a path
that names no executable file, a key labkit does not know and a file that
does not read end with a sentence naming the file; `repo.git_run` and
`repo.blob_bytes` start the named program and leave the environment of
every process as it is; a command whose settings file does not read ends
before it checks anything.
"""

from __future__ import annotations

import contextlib
import io
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from labkit.formats import console, machine_config, repo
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


class ACommandsStart(unittest.TestCase):
    """`console.exit_with` reads the settings before the command's main runs."""

    def exit_of(self, config_text: str) -> tuple[int, str, list[str]]:
        """(exit code, stderr, what main did) of a command run under a
        settings file holding CONFIG_TEXT."""
        ran: list[str] = []

        def main(argv: list[str]) -> int:
            ran.append("main")
            return 0

        with tempfile.TemporaryDirectory() as d:
            config = Path(d) / "config.toml"
            config.write_text(config_text, encoding="utf-8")
            err = io.StringIO()
            with (
                mock.patch.dict(os.environ, {machine_config.CONFIG_ENV: str(config)}),
                mock.patch.object(sys, "argv", ["some-command"]),
                contextlib.redirect_stderr(err),
                self.assertRaises(SystemExit) as left,
            ):
                console.exit_with(main)
        code = left.exception.code
        assert isinstance(code, int)
        return code, err.getvalue(), ran

    def test_a_path_that_names_no_file_ends_the_command_before_main(self):
        code, told, ran = self.exit_of('git_program = "/no/such/git"\n')
        self.assertEqual(code, 2)
        self.assertEqual(ran, [])
        self.assertIn("some-command:", told)
        self.assertIn("git_program", told)
        self.assertIn("/no/such/git", told)

    def test_a_hook_ends_with_2_before_it_reads_its_event(self):
        # the hooks' own rule is exit 1 for a failed read (`claude_hooks.main`);
        # the machine's settings are refused before that main is reached
        with tempfile.TemporaryDirectory() as d:
            config = Path(d) / "config.toml"
            config.write_text('git_program = "/no/such/git"\n', encoding="utf-8")
            hook = subprocess.run(
                [sys.executable, "-m", "labkit.gates.claude_hooks", "stop"],
                input="this is no event JSON",
                capture_output=True,
                text=True,
                env={**os.environ, machine_config.CONFIG_ENV: str(config)},
            )
        self.assertEqual(hook.returncode, 2, hook.stderr)
        self.assertIn("git_program", hook.stderr)
        self.assertNotIn("Traceback", hook.stderr)

    def test_an_empty_settings_file_lets_the_command_run(self):
        code, told, ran = self.exit_of("")
        self.assertEqual((code, told, ran), (0, "", ["main"]))


class TheSuiteReadsNoMachine(unittest.TestCase):
    def test_the_suite_names_its_own_empty_settings_file(self):
        # tests/conftest.py: a settings file on the developer's machine must
        # not decide which git the suite, or a command it starts, runs
        named = Path(os.environ[machine_config.CONFIG_ENV])
        self.assertEqual(named.read_text(encoding="utf-8"), "")
        self.assertNotEqual(named, Path.home() / ".labkit" / "config.toml")


if __name__ == "__main__":
    unittest.main()
