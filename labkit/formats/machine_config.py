"""machine_config — what one machine sets for every lab repo on it.

The file is `~/.labkit/config.toml`; a person writes it by hand, labkit only
reads it. It holds one setting:

    git_program = "/absolute/path/to/git"

the executable labkit starts for its own git calls (`repo.git_run`,
`repo.blob_bytes`). Without the file or without the line labkit starts `git`
as PATH finds it. The value is the path of one executable file — no
arguments, no name to look up, no `~`. On macOS `git` on PATH is a launcher
that finds the real program at every call; `xcrun -f git` prints that
program's path.

The setting changes which program labkit starts and nothing in any
process's environment: a program labkit starts beside git (an area's tests,
its analysis script) finds on PATH what it found before.

A setting of the machine is in no repository and in no run's record, so the
file holds nothing that can change a reported number (`KEYS`).

`LABKIT_CONFIG` names another file instead; that file must exist. labkit's
test suite sets it to an empty file: the variable reaches the commands the
suite starts as processes of their own, so neither a test nor such a command
reads the settings of the machine the suite runs on.

The file is read at every git call and at no other time, and nothing is
kept: a change holds from the next git call on, and a command that calls no
git — one that only prints its help — runs whatever the file holds. Settings
that do not read end the first git call with `MachineConfigError`.
"""

from __future__ import annotations

import os
import tomllib
from pathlib import Path
from typing import Final

#: the environment variable that names another settings file
CONFIG_ENV: Final = "LABKIT_CONFIG"
#: the one setting: the git executable for labkit's own git calls
GIT_PROGRAM_KEY: Final = "git_program"
#: what labkit starts without the setting: `git`, looked up on PATH
GIT_ON_PATH: Final = "git"
#: every key the settings file may hold
KEYS: Final = frozenset({GIT_PROGRAM_KEY})


class MachineConfigError(Exception):
    """The machine's settings file does not read, or names a git program
    that is no executable file. The sentence names the file.

    Deliberately no `files.Unread` and no `ValueError`: a check that makes a
    git call catches its own reader's error (`except ReadError`, `except
    ValueError`) and turns it into a finding about the file it read; the
    machine's settings are none of those files, so this error passes every
    such catch and ends the console command (`console.exit_with`: the sentence
    and exit 2; `claude_hooks.main` and `codex_hooks.main`: exit 1). A script
    that calls the library with no such entry around it gets the exception."""


def config_path() -> Path:
    """The machine's settings file: the one `LABKIT_CONFIG` names, else
    `~/.labkit/config.toml`. The second need not exist; a file
    `LABKIT_CONFIG` names must (`settings`)."""
    named = os.environ.get(CONFIG_ENV)
    return Path(named) if named is not None else Path.home() / ".labkit" / "config.toml"


def settings() -> dict[str, object]:
    """The settings file's keys and values; empty when `LABKIT_CONFIG` is
    not set and `~/.labkit/config.toml` does not exist.

    Raises:
        MachineConfigError: a file `LABKIT_CONFIG` names does not exist; the
            file cannot be read, is not UTF-8 or not TOML; it holds a key
            that is not one of KEYS.
    """
    path = config_path()
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        if os.environ.get(CONFIG_ENV) is None:
            return {}
        raise MachineConfigError(
            f"{path}: no such file, and {CONFIG_ENV} names it as the machine's "
            f"settings — create it (it may be empty) or unset {CONFIG_ENV}"
        ) from None
    except OSError as exc:
        raise MachineConfigError(
            f"{path}: the machine's settings cannot be read — {exc}"
        ) from exc
    try:
        found = tomllib.loads(raw.decode("utf-8"))
    except UnicodeDecodeError as exc:
        raise MachineConfigError(
            f"{path}: the machine's settings are not UTF-8 — {exc}"
        ) from exc
    except tomllib.TOMLDecodeError as exc:
        raise MachineConfigError(
            f"{path}: the machine's settings are not TOML — {exc}"
        ) from exc
    unknown = sorted(set(found) - KEYS)
    if unknown:
        shown = ", ".join(
            f"[{key}]" if isinstance(found[key], dict) else key for key in unknown
        )
        raise MachineConfigError(
            f"{path}: {shown} is no setting this labkit knows — it knows "
            f"{', '.join(sorted(KEYS))}"
        )
    return found


def git_program() -> str:
    """The program labkit starts for its own git calls: the executable the
    settings file names under `git_program`, else `git` (GIT_ON_PATH), which
    PATH resolves.

    Raises:
        MachineConfigError: the settings do not read (`settings`), or
            `git_program` is no string, no absolute path, names nothing
            that exists, a folder, something that is no file (a link to
            nothing), or a file this user may not execute.
    """
    found = settings()
    if GIT_PROGRAM_KEY not in found:
        return GIT_ON_PATH
    value = found[GIT_PROGRAM_KEY]
    way_out = (
        f"name the git executable by its absolute path, or remove the line "
        f"to start `{GIT_ON_PATH}` as PATH finds it"
    )
    said = f"{config_path()}: {GIT_PROGRAM_KEY} = {value!r}"
    if not isinstance(value, str):
        raise MachineConfigError(f"{said} is not a string — {way_out}")
    if not os.path.isabs(value):
        raise MachineConfigError(f"{said} is not an absolute path — {way_out}")
    if not os.path.lexists(value):
        raise MachineConfigError(
            f"{said} names no file (the value is one path; it takes no "
            f"arguments) — {way_out}"
        )
    if os.path.isdir(value):
        raise MachineConfigError(f"{said} is a folder, not a program — {way_out}")
    if not os.path.isfile(value):
        # a link whose target is gone, a socket, a device
        raise MachineConfigError(f"{said} is no file to execute — {way_out}")
    if not os.access(value, os.X_OK):
        raise MachineConfigError(f"{said} is not executable — {way_out}")
    return value
