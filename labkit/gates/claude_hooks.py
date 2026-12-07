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
from labkit.gates import agent_hooks


def main(argv: list[str]) -> int:
    """Command line of `claude-hook`: dispatch the hook named in argv, the
    event JSON on stdin. A failed read no check caught (`files.Unread`) is
    told on stderr and exits 1."""
    if not argv or console.asks_help(argv):
        text = (
            (__doc__ or "").strip().splitlines()[0] + "\n"
            "usage: claude-hook pre-run | post-change | stop   (hook event JSON on stdin)\n"
            "       claude-hook pre-commit   (the commit's gates on the index, run by .githooks/pre-commit)\n"
            "       claude-hook sessions [--run RUN_ID]\n"
            "exit codes: pre-run 0 or 2 (block); stop 0 or 2 (keep working); "
            "post-change 0; pre-commit 0 or 1 (held); sessions 0 or 1 (none "
            "made the run); usage error 2; a failed read no check caught 1; "
            "settings of the machine that do not read (~/.labkit/config.toml) 2"
        )
        return console.usage("claude-hook", text, asked=bool(argv))
    try:
        return _dispatch(argv)
    except Unread as exc:
        # exit 1, never the 2 `console.exit_with` gives a failed read: 2
        # blocks a stop or a run on every turn for a check that could not
        # run, and 1 holds the commit. The machine's settings are the
        # exception and never come here: `console.exit_with` reads them
        # before this main and ends with 2 — no hook checks anything while
        # the git program is in doubt, and one line of the file ends it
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
