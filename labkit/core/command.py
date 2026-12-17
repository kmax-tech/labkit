"""labkit — the commands of the core: questions answered from the records of runs.

    labkit runs AREA
    labkit number AREA RUN NAME
    labkit newest AREA SCRIPT
    labkit names AREA RUN
    labkit delete AREA RUN... [--yes]

AREA is the path of an area's folder, absolute or relative to the current
folder; RUN the id of a run in it; SCRIPT a script's path inside the area. Every command reads the run folders
(`labkit.core.record`); only `delete` changes anything. How to use them:
docs/design/path/commands.md.

Exit 0 when the question is answered, also when a deletion was declined; 1 when a number is refused, a named run
has no record, a record that must be read does not read, no finished run is
found, or AREA is no folder in a git
repository, with the reason on standard error; 2 on a wrong command line.
"""

import argparse
import os
import sys
from collections.abc import Callable
from pathlib import Path
from typing import TextIO

from labkit.core import answers, record
from labkit.core.record import NumberRefused, RecordError, RunRef


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="labkit",
        description="Questions answered from the records of runs. Only delete changes anything.",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    def command(name: str, help_text: str) -> argparse.ArgumentParser:
        added = commands.add_parser(name, help=help_text, description=help_text)
        added.add_argument(
            "area",
            type=Path,
            help="the path of the area's folder, absolute or relative to the current folder",
        )
        return added

    command("runs", "List the runs of an area and what each record shows today.")
    number = command("number", "Hand out one number of a run with where it comes from.")
    number.add_argument("run", help="the id of the run")
    number.add_argument("name", help="the name of the number")
    newest = command(
        "newest", "Print the newest finished run of a script and its folder."
    )
    newest.add_argument("script", help="the script's path inside the area")
    names = command("names", "List the runs whose records name a run.")
    names.add_argument("run", help="the id of the run")
    delete = command(
        "delete", "Delete run folders as a whole, after showing which runs name them."
    )
    delete.add_argument("runs", nargs="+", metavar="run", help="the id of a run")
    delete.add_argument("--yes", action="store_true", help="delete without asking")
    return parser


def _runs_table(summaries: list[record.ListedRun]) -> list[str]:
    """The lines of `labkit runs`: a head and one line per run, columns aligned.

    The script is shown by its path inside the area.
    """
    rows = [("run", "script", "started", "record", "warnings", "numbers")] + [
        (
            summary.run.run_id,
            os.path.relpath(summary.script, summary.run.area)
            if summary.script
            else "-",
            summary.started[:16].replace("T", " ") if summary.started else "-",
            summary.state,
            str(summary.warnings),
            ", ".join(summary.numbers) or "-",
        )
        for summary in summaries
    ]
    widths = [max(len(row[column]) for row in rows) for column in range(6)]
    return [
        "  ".join(cell.ljust(width) for cell, width in zip(row, widths)).rstrip()
        for row in rows
    ]


def _naming(repo: Path, run: RunRef) -> list[record.RunNaming]:
    """The runs whose records name `run`: as replaced run, for an input, or for answers they read."""
    return record.runs_naming(repo, run) + answers.runs_reading(repo, run)


def _naming_lines(naming: list[record.RunNaming]) -> list[str]:
    return [f"{entry.by.area} / {entry.by.run_id}   {entry.role}" for entry in naming]


def _delete(
    repo: Path,
    runs: list[RunRef],
    yes: bool,
    out: TextIO,
    ask: Callable[[str], str],
) -> None:
    """Show which runs name each of `runs`, ask once unless `yes`, then delete them.

    No reply (the input is closed, or the question is interrupted) counts as no.

    Raises:
        RecordError: One of the runs has no folder, or the records that would
            say who names it do not read; then nothing is deleted.
    """
    named_by: dict[RunRef, list[record.RunNaming]] = {}
    try:
        for run in runs:
            _require_folder(repo, run)
            named_by[run] = _naming(repo, run)
    except RecordError as refusal:
        raise RecordError(f"{refusal}; nothing deleted") from refusal
    for run, naming in named_by.items():
        if naming:
            print(f"{run.area} / {run.run_id} is named by:", file=out)
            for line in _naming_lines(naming):
                print(f"  {line}", file=out)
        else:
            print(f"{run.area} / {run.run_id} is named by no run", file=out)
    count = f"{len(runs)} run folder{'' if len(runs) == 1 else 's'}"
    if not yes:
        try:
            reply = ask(f"Delete {count}? [y/N] ")
        except (EOFError, KeyboardInterrupt):
            reply = ""
        if reply.strip().lower() != "y":
            print("nothing deleted", file=out)
            return
    for run in runs:
        record.delete_run(repo, run)
    print(f"deleted {count}", file=out)


def _require_folder(repo: Path, run: RunRef) -> None:
    """Raise RecordError with the record's own sentence if `run` has no folder."""
    shown = record.record_state(repo, run)
    if shown.state == record.GONE:
        raise RecordError(shown.reason)


def main(
    argv: list[str],
    out: TextIO = sys.stdout,
    err: TextIO = sys.stderr,
    ask: Callable[[str], str] = input,
) -> int:
    """Run one command and return its exit status.

    Args:
        argv: The command line without the program name.
        out: Where the answer goes.
        err: Where the reason of a refusal goes.
        ask: Asks the question before a deletion and returns the reply.
    """
    args = _parser().parse_args(argv)
    try:
        if not args.area.is_dir():
            raise RecordError(f"{args.area} is no folder")
        repo = record.repository_of(args.area)
        area_name = record.path_in_repo(repo, args.area)
        if args.command == "runs":
            print("\n".join(_runs_table(record.listed_runs(repo, args.area))), file=out)
        elif args.command == "number":
            run = RunRef(area_name, args.run)
            answer = record.ask_number(repo, run, args.name)
            print(record.render_answer(answer), file=out)
            models = answers.model_answers(repo, run)
            if models is not None:
                print(answers.render_model_answers(models), file=out)
        elif args.command == "newest":
            script = args.area / args.script
            newest = record.newest_finished_run(repo, args.area, script)
            if newest is None:
                raise RecordError(
                    f"no finished run of {record.path_in_repo(repo, script)} in {area_name}"
                )
            print(newest.run_id, file=out)
            print(record.path_in_repo(repo, record.record_dir(repo, newest)), file=out)
        elif args.command == "names":
            run = RunRef(area_name, args.run)
            _require_folder(repo, run)
            naming = _naming_lines(_naming(repo, run))
            print("\n".join(naming) if naming else "named by no run", file=out)
        else:
            _delete(
                repo,
                [RunRef(area_name, run) for run in dict.fromkeys(args.runs)],
                args.yes,
                out,
                ask,
            )
    except (NumberRefused, RecordError) as refusal:
        print(refusal, file=err)
        return 1
    return 0


def cli() -> None:
    """The console entry `labkit`."""
    sys.exit(main(sys.argv[1:]))
