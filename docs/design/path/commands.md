# Using the core: three calls in the script, five commands

> Design, 2026-12-17, a draft for the author to read before more code is written ([plan](PLAN.md), step 7). The three calls exist on the branch `core` (`labkit/core/record.py`) and are tested. The five commands are built on `core` as well (`labkit/core/command.py`), in the shape the author decided (last section). The contract behind every line is [the record of a run](record.md).

The core does two things. While a script runs, it writes the record of the run. Afterwards it answers questions from the records: which runs are there, where does a number come from, which run is the newest, and what happens if a run folder is deleted. The script calls labkit for the first; you type a command for the second.

## In the script: start, write, end

labkit does not start your script. You run it as you always do, with the labkit of the branch `core` installed in the environment, and the script opens the run itself. In the example, `data/items.jsonl` exists in the area and `compute_answers` stands for your own code:

```python
from pathlib import Path
from labkit.core import record
from labkit.core.record import Input

area = Path(__file__).parent
run = record.start_run(
    area,
    script=Path(__file__),
    configuration={"model": "m1", "k": 3},
    inputs={"items": Input(area / "data" / "items.jsonl")},
)
answers = run.outputs / "answers.jsonl"  # the run's own folder for outputs
answers.write_text(compute_answers())
run.add_warning("ids shared between data splits", "train, test", {"n": 40})
run.end({"accuracy": 0.75})
```

| Call               | What it does                                                                                                                                                                                | When it fails                                                                                                                               |
|--------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------|
| `record.start_run` | creates `runs/<run_id>/` in the area and records the start, the code, the configuration and the inputs                                                                                      | `RecordError` if an input file is missing, the area lies in no git repository, or a git command fails; the run folder is then removed again |
| `run.add_warning`  | adds one warning to the record; the run goes on                                                                                                                                             | `RecordError` if the run has ended                                                                                                          |
| `run.end`          | records the numbers and writes one checksum for every file that lies in the run folder at that moment, the outputs included, and one checksum over these; after this the record is finished | `RecordError` if the run has ended already                                                                                                  |

Two limits of the module as it stands:

- **The code record is narrower than the contract.** It holds the commit of the area's repository, the uncommitted changes as a patch, and copies of untracked Python files. Code imported from a second repository and untracked files of another kind are not recorded yet ([contract](record.md), section 2).
- **Only `RecordError` is handled.** If the disk is full, or a configuration value cannot be written as JSON, Python's own exception comes up, and a run folder without an end can stay behind. It reads as a run that has not ended.

Three things follow from the contract and are easy to miss:

- **Write outputs into `run.outputs`.** The checksum covers every file inside the run folder. A file written outside it is not part of the record, and the next run may overwrite it.
- **A script that stops before `run.end` leaves a run that has not ended.** Its folder stays, it gives no number, and it can be deleted or named by the run that replaces it.
- **A warning never stops anything.** `start_run` adds warnings itself, for example when a dataset differs from the checksum it was entered with. They are printed beside every number of the run.

To use the output of an earlier run as input, pass the file in that run's folder. labkit reads the writing run from the path and compares the file's checksum with the one that run recorded. If they are equal, the record holds the writing run; if not, or if that run has not ended, the record holds a warning and no writing run:

```python
repo = record.repository_of(area)
earlier = record.newest_finished_run(repo, other_area, other_area / "run.py")
if earlier is None:
    raise SystemExit(f"no finished run of run.py in {other_area}")
inputs = {
    "answers": Input(record.record_dir(repo, earlier) / "outputs" / "answers.jsonl")
}
```

To replace an earlier run, for example after a repair, name it by area and id, with a free note:

```python
from labkit.core.record import Replaced, RunRef

earlier = RunRef("experiments/a", "2026-12-16T09-12-44_b2f0")
run = record.start_run(
    area, script, configuration, inputs, replaces=Replaced(earlier, "splits cleaned")
)
```

## On the command line: five commands

All five read the records in the run folders. Only `labkit delete` changes anything. An area is given as the path of its folder, absolute or relative to the folder you are in; a run by its id, which is the name of its folder under `runs/`. Each command exits with status 0 when it has answered, with 1 and one sentence on standard error when it refuses, and with 2 on a wrong command line.

| Command                       | Question it answers                                |
|-------------------------------|----------------------------------------------------|
| `labkit runs AREA`            | Which runs does this area have, and in what state? |
| `labkit number AREA RUN NAME` | What is this number, and where does it come from?  |
| `labkit newest AREA SCRIPT`   | Which is the newest finished run of this script?   |
| `labkit names AREA RUN`       | Which runs name this run?                          |
| `labkit delete AREA RUN...`   | Delete these run folders.                          |

### `labkit runs AREA`

Lists every run folder of the area, newest first.

```
$ labkit runs experiments/a
run                        script    started           record      warnings  numbers
2026-12-17T14-02-11_9c1e   run.py    2026-12-17 14:02  unchanged   0         accuracy
2026-12-17T13-40-05_07aa   run.py    2026-12-17 13:40  not ended   1         -
2026-12-16T09-12-44_b2f0   run.py    2026-12-16 09:12  changed     1         accuracy
```

The column `record` is what the folder shows today: `unchanged`, `not ended`, or `changed` (a file is not what the checksum holds). Only an unchanged record gives a number.

### `labkit number AREA RUN NAME`

Hands out one number with everything the record says about it, or refuses and says why. The example is a run without warnings that replaces an earlier run, which had one:

```
$ labkit number experiments/a 2026-12-17T14-02-11_9c1e accuracy
accuracy = 0.75
  run       experiments/a / 2026-12-17T14-02-11_9c1e   2026-12-17T14:02:11.482913+00:00 to 2026-12-17T14:09:30+00:00
  code      commit 3fe3017e41aa
  config    {"k": 3, "model": "m1"}
  input     items: experiments/a/data/items.jsonl  9f2c41d07be3a5e1  same bytes; writing run not stated
  replaces  experiments/a / 2026-12-16T09-12-44_b2f0: splits cleaned
            resolved: ids shared between data splits: train, test
```

| Line       | Read it as                                                                                                                                                                                                                                                                                                                                                                |
|------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `input`    | `same bytes`, `differs` or `missing` compares the file today with the file at the start. A differing input does not refuse the number; it tells you the file was touched.                                                                                                                                                                                                 |
| `warning`  | one line per warning of the run; none in the example                                                                                                                                                                                                                                                                                                                      |
| `replaces` | the run this run replaces. If that run's record is there unchanged, each of its warnings is `resolved` (this run has no warning of the same kind about the same thing) or `still found`. If that run never ended, each is `not confirmed, found again` or `not confirmed, not found again`. If its record is gone or was changed, the line says so and lists no warnings. |

The module refuses in four cases: there is no record of the run; the run has not ended; the record is not as it was at the end, that is, a file in the run folder was changed, added or removed, or the checksum file does not read (the sentence names the file); the run reported no number of that name. A warning never refuses a number. A refusal prints that one sentence and exits with status 1; with warnings the exit status is 0.

### `labkit newest AREA SCRIPT`

Prints the run of this script in this area that started last among those that have ended, and the path of its folder.

```
$ labkit newest experiments/a run.py
2026-12-17T14-02-11_9c1e
experiments/a/runs/2026-12-17T14-02-11_9c1e
```

There is no fixed pointer to "the newest run". The answer changes as soon as a later run of the same script in the same area has ended. "Finished" means the run has ended; whether its record is still unchanged shows when the run is used, or in `labkit runs`. If something must rest on one particular run, write that run's id down; a run that uses another run's output records which run it was in either case.

### `labkit names AREA RUN`

Lists the runs whose records name this run: as the run they replace, or as the writing run of an input.

```
$ labkit names experiments/a 2026-12-16T09-12-44_b2f0
experiments/a / 2026-12-17T14-02-11_9c1e   replaces
experiments/b / 2026-12-17T15-20-00_44d1   input answers
```

### `labkit delete AREA RUN...`

Deletes run folders as a whole, outputs included. Use it for runs that were only trying things out. It first prints what `labkit names` prints for each run and asks once; `--yes` skips the question. Any reply but `y`, and no reply at all, deletes nothing; the exit status is 0 then too. If one of the listed runs has no folder, or a record that would say who names a run does not read, nothing is deleted.

```
$ labkit delete experiments/a 2026-12-16T09-12-44_b2f0
experiments/a / 2026-12-16T09-12-44_b2f0 is named by:
  experiments/a / 2026-12-17T14-02-11_9c1e   replaces
  experiments/b / 2026-12-17T15-20-00_44d1   input answers
Delete 1 run folder? [y/N]
```

Deleting changes no other record. Afterwards a deleted run gives no number, and the answer of a run that names it says that its record is gone. labkit cannot undo a deletion.

## Not in these commands

- The layout of an area, a new area from the template, and the optional stricter way (criteria fixed before the run, an audit) are layers 2 and 3 of [the overview](overview.md) and come later in the plan.
- Entering a dataset with its checksum and checking its splits for shared ids is step 9 of the plan.
- A list of several numbers at once, for example for a paper's table.
- The next step of an area (`labkit-next` today): guidance that belongs to layer 3 and stays optional ([plan](PLAN.md), step 12).

## Decided on the shape

The author decided these four points on 2026-12-17; Codex had recommended the first three as the draft had them.

1. **One command, `labkit`, with sub-words.** `labkit --help` lists everything the core can do. Today's separate commands (`labkit-next`, `labkit-audit`) are not continued in the core.
2. **`labkit number` always takes the run id.** There is no short form that picks the newest run: the same line must not give another number after the next run.
3. **`labkit delete` deletes the runs that are listed.** There is no switch that deletes every run that never ended; it would also hit a run that is still running.
4. **`labkit names` stays a command of its own**, so that one can look at who names a run without being on the way to deleting it.
