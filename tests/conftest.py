"""Suite-wide isolation: no test writes outside a temporary directory.

`llm.complete` takes an endpoint lease; without this, every test that calls
it would write into the real ~/.labkit/leases and fail with PermissionError
where home is read-only. Tests that need their own lease directory set
LABKIT_LEASE_DIR themselves.

Git's own variables are dropped for the same reason: inside a git hook (the
pre-commit hook runs this suite) git exports GIT_DIR, GIT_INDEX_FILE and
friends, and every `git init` / `git config` / `git commit` a test aims at its
temporary repo then lands in the real one: its config, its tags, its HEAD
(`tests/test_git_env_isolation.py`).

Every temporary path of a session lives under one directory, removed when the
session ends: `tempfile` and every subprocess (through TMPDIR) create theirs
there, so a test that never cleans up leaves nothing behind — preflight
reads an area's siblings as the repo's other areas, and leftovers in the
system temp directory would pile up there run after run
(docs/notes/2026-10-20-test-temp-dirs.md).

On macOS the suite calls git's own binary, not Apple's launcher: `/usr/bin/git`
looks the binary up at every call (12 ms against 4 ms, measured), and a
scenario test starts thousands of git processes
(docs/notes/2026-11-25-suite-runtime.md). `_direct_git` puts a folder that
holds one link, `git`, first on PATH — not the developer tools' whole folder,
which also holds a `python3` and a `pip3`. Where git is not the launcher,
PATH stays as it is.
"""

import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterator

import pytest

_SESSION_TMP = tempfile.mkdtemp(prefix="labkit-test-")
tempfile.tempdir = _SESSION_TMP
os.environ["TMPDIR"] = _SESSION_TMP


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    """Remove the session's temporary directory with everything the tests left in it."""
    shutil.rmtree(_SESSION_TMP)


#: Apple's launcher, which finds the developer tools' git at every call
_GIT_LAUNCHER = "/usr/bin/git"


def _direct_git() -> None:
    """On macOS, when `git` on PATH is Apple's launcher: put a folder with
    one link to the binary the launcher starts (`xcrun -f git`) first on
    PATH, for this process and every process it starts. Elsewhere nothing.

    Side effects:
        Creates a folder with the link under the session's temporary
        directory and changes `os.environ["PATH"]`.

    Raises:
        RuntimeError: `xcrun` is not on PATH or does not name a git binary
            — the launcher would not start one either.
    """
    if sys.platform != "darwin" or shutil.which("git") != _GIT_LAUNCHER:
        return
    if shutil.which("xcrun") is None:
        raise RuntimeError(
            f"git on PATH is {_GIT_LAUNCHER}, and `xcrun`, which names the binary "
            f"it starts, is not on PATH — install the command line tools: "
            f"xcode-select --install"
        )
    found = subprocess.run(["xcrun", "-f", "git"], capture_output=True, text=True)
    binary = found.stdout.strip()
    if found.returncode != 0 or not os.path.isfile(binary):
        raise RuntimeError(
            f"git on PATH is {_GIT_LAUNCHER}, and `xcrun -f git` names no binary "
            f"(exit {found.returncode}: {found.stderr.strip() or binary!r}) — "
            f"install the command line tools: xcode-select --install"
        )
    folder = tempfile.mkdtemp(prefix="labkit-test-git-")
    os.symlink(binary, os.path.join(folder, "git"))
    os.environ["PATH"] = folder + os.pathsep + os.environ["PATH"]


_direct_git()
os.environ["LABKIT_LEASE_DIR"] = tempfile.mkdtemp(prefix="labkit-test-leases-")
# The suite, and every command it starts, reads an empty settings file of its
# own (`machine_config`): which git runs must not depend on what the
# developer's ~/.labkit/config.toml names.
_fd, os.environ["LABKIT_CONFIG"] = tempfile.mkstemp(
    prefix="labkit-test-config-", suffix=".toml"
)
os.close(_fd)
for _name in [n for n in os.environ if n.startswith("GIT_")]:
    del os.environ[_name]
# A harness limit the developer exported for their own agent would turn every
# run_kind='measurement' test run into a detach refusal; the tests that want it set it.
os.environ.pop("LABKIT_FOREGROUND_TIMEOUT_S", None)


# A debugger stops where a test fails, not inside pytest's report: with
# LABKIT_TEST_RAISE=1 (set by the VS Code debug configs in .vscode/launch.json)
# a failure propagates out of pytest, and the debugger's "Uncaught Exceptions"
# breakpoint lands on it — the IDE's counterpart of `pytest --pdb`.
if os.environ.get("LABKIT_TEST_RAISE") == "1":

    @pytest.hookimpl(tryfirst=True)
    def pytest_exception_interact(call: pytest.CallInfo[object]) -> None:
        """Re-raise the test's exception so the attached debugger sees it uncaught."""
        if call.excinfo is not None:
            raise call.excinfo.value

    @pytest.hookimpl(tryfirst=True)
    def pytest_internalerror(excinfo: pytest.ExceptionInfo[BaseException]) -> None:
        """Re-raise pytest's own errors for the same reason."""
        raise excinfo.value


@pytest.fixture(autouse=True)
def _no_declared_model_slots(monkeypatch: pytest.MonkeyPatch) -> None:
    """No model slot declared unless a test says so: a test that hands `llm`
    a spec without a models.toml (patching `spec`) would otherwise make
    `llm.exclusive_slots` look for one. `models_fixture.serve` and the lease
    tests set `llm._SLOTS` themselves, so the declaration is read where it
    is under test."""
    from labkit.run import llm

    monkeypatch.setattr(llm, "_SLOTS", [frozenset()])


def pytest_configure(config: pytest.Config) -> None:
    """The marker `slow`: an end-to-end scenario file, run by the full
    suite before a push (`.githooks/checks full`), not by the commit hook
    (`.githooks/checks fast`)."""
    config.addinivalue_line(
        "markers",
        "slow: an end-to-end scenario file — runs before a push, not each commit",
    )
    config.addinivalue_line(
        "markers",
        "rule: a rule test — one condition from typed data in memory; it starts "
        "no process, enters no command and builds no repository (tests/check_guards.py)",
    )


@pytest.fixture(autouse=True)
def _rule_test_guard(request: pytest.FixtureRequest) -> Iterator[None]:
    """A test marked `rule` runs under `check_guards.no_process_or_command`:
    a rule test that reaches a process, a command or a repository, also
    through a helper, fails with ForbiddenAccess. Other tests run as they are."""
    if request.node.get_closest_marker("rule") is None:
        yield
        return
    from check_guards import no_process_or_command

    with no_process_or_command():
        yield
