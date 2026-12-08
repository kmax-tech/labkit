"""claude-hook — Claude Code adapter for labkit's shared live-hook checks.

Reads Claude Code hook JSON from stdin. Pre-run and stop return exit 2
with findings on stderr to block; post-change returns additionalContext.
The shared checks also provide the git gate and session-log commands.
"""

import json
import sys

from labkit.gates import hook_post_change
from labkit.gates import hook_pre_run
from labkit.gates import hook_session
from labkit.formats import console
from labkit.formats.files import Unread
from labkit.formats.machine_config import MachineConfigError
from labkit.gates import agent_hooks


def main(argv: list[str]) -> int:
    """Command line of `claude-hook`: dispatch the hook named in argv, the
    event JSON on stdin. A failed read no check caught (`files.Unread`) is
    told on stderr and exits 1, and so are settings of the machine that do
    not read (`machine_config.MachineConfigError`, raised by the hook's
    first git call)."""
    if not argv or console.asks_help(argv):
        text = (
            (__doc__ or "").strip().splitlines()[0] + "\n"
            "usage: claude-hook pre-run | post-change | stop   (hook event JSON on stdin)\n"
            "       claude-hook pre-commit   (the commit's gates on the index, run by .githooks/pre-commit)\n"
            "       claude-hook sessions [--run RUN_ID]\n"
            "exit codes: pre-run 0 or 2 (block); stop 0 or 2 (keep working); "
            "post-change 0; pre-commit 0 or 1 (held); sessions 0 or 1 (none "
            "made the run); usage error 2; a check that could not run (a "
            "failed read no check caught, settings of the machine that do "
            "not read: ~/.labkit/config.toml) 1 — the commit is held, a stop "
            "passes and a command starts without this hook's checks"
        )
        return console.usage("claude-hook", text, asked=bool(argv))
    try:
        return _dispatch(argv)
    except (Unread, MachineConfigError) as exc:
        # exit 1, never the 2 `console.exit_with` gives a failed read: 2
        # blocks a stop or a run on every turn for a check that could not
        # run, and 1 holds the commit. Settings of the machine that do not
        # read are such a failed read: with exit 1 a run starts and a stop
        # passes without the hook's checks, told on stderr
        console.refuse(f"claude-hook {argv[0]}", f"could not check — {exc}")
        return 1


def _dispatch(argv: list[str]) -> int:
    """The hook ARGV names, run: its exit code. The event hooks read their
    JSON from stdin."""
    if argv[0] == "sessions":
        return hook_session.sessions(argv[1:])
    if argv[0] == "pre-commit":
        return agent_hooks.commit_gates(argv[1:])
    event = json.loads(sys.stdin.read() or "{}")
    if argv[0] == "pre-run":
        return hook_pre_run.pre_run(event)
    if argv[0] == "post-change":
        return hook_post_change.post_change(event)
    if argv[0] == "stop":
        return agent_hooks.stop(event)
    console.refuse("claude-hook", f"unknown event {argv[0]!r}")
    return 2


def cli() -> None:
    """Console entry point of `claude-hook`."""
    console.exit_with(main)


if __name__ == "__main__":
    cli()
