# Using the core: three calls in the script, five commands

> Design, 2026-12-17, a draft for the author to read before more code is written ([plan](PLAN.md), step 7). The three calls exist on the branch `core` (`labkit/core/record.py`) and are tested. The five commands are not built; their names and output are proposals. The contract behind every line is [the record of a run](record.md).

The core does two things. While a script runs, it writes the record of the run. Afterwards it answers questions from the records: which runs are there, where does a number come from, which run is the newest, and what happens if a run folder is deleted. The script calls labkit for the first; you type a command for the second.

## In the script: start, write, end

labkit does not start your script. You run it as you always do, and the script opens the run itself:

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
answers = run.outputs / "answers.jsonl"      # the run's own folder for outputs
answers.write_text(compute_answers())
run.add_warning("ids shared between data splits", "train, test", {"n": 40})
run.end({"accuracy": 0.75})
```

| Call               | What it does                                                                                                                              | When it fails                                                                                       |
|--------------------|-------------------------------------------------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------|
| `record.start_run` | creates `runs/<run_id>/` in the area and records start, code (commit, uncommitted changes, untracked Python files), configuration, inputs | an input file is missing, or the area lies in no git repository: no run folder stays, `RecordError` |
| `run.add_warning`  | adds one warning to the record; the run goes on                                                                                           | the run has ended: `RecordError`                                                                    |
| `run.end`          | records the numbers and writes one checksum for every file in the run folder, the outputs included; after this the record is finished     | the run has ended already: `RecordError`                                                            |

Three things follow from the contract and are easy to miss:

- **Write outputs only into `run.outputs`.** A file written elsewhere is not part of the record, and the next run may overwrite it.
- **A script that stops before `run.end` leaves a run that has not ended.** Its folder stays, it gives no number, and it can be deleted or named by the run that replaces it.
- **A warning never stops anything.** `start_run` adds warnings itself, for example when a dataset differs from the checksum it was entered with. They are printed beside every number of the run.

To use the output of an earlier run as input, pass the file in that run's folder. labkit reads the writing run from the path and records it:

```python
repo = record.repository_of(area)
earlier = record.newest_finished_run(repo, other_area, other_area / "run.py")
inputs = {"answers": Input(record.record_dir(repo, earlier) / "outputs" / "answers.jsonl")}
```

To replace an earlier run, for example after a repair, name it: `start_run(..., replaces=Replaced(earlier, "splits cleaned"))`.

## On the command line: five commands

All five read the records in the run folders. Only `labkit delete` changes anything. An area is given as its path relative to the repository, a run by its id.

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

Hands out one number with everything the record says about it, or refuses and says why.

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

| Line       | Read it as                                                                                                                                                                                                                  |
|------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `input`    | `same bytes`, `differs` or `missing` compares the file today with the file at the start. A differing input does not refuse the number; it tells you the file was touched.                                                   |
| `warning`  | one line per warning of the run; none in the example                                                                                                                                                                        |
| `replaces` | the run this run replaces, with its warnings: `resolved` or `still found` if that run's record is there unchanged; `not confirmed` if that run never ended; no warnings and the reason if its record is gone or was changed |

The command refuses, with exit status 1 and one sentence, when there is no record of the run, the run has not ended, a file of the record was changed after the end (the sentence names the file), or the run reported no number of that name. A warning never refuses a number, and the exit status is 0 with warnings.

### `labkit newest AREA SCRIPT`

Prints the run of this script in this area that started last among those that have ended, and the path of its folder.

```
$ labkit newest experiments/a run.py
2026-12-17T14-02-11_9c1e
experiments/a/runs/2026-12-17T14-02-11_9c1e
```

There is no fixed pointer to "the newest run". The answer of this command changes with the next run. If something must rest on one particular run, write that run's id down; a run that uses another run's output records which run it was in either case.

### `labkit names AREA RUN`

Lists the runs whose records name this run: as the run they replace, or as the writing run of an input.

```
$ labkit names experiments/a 2026-12-16T09-12-44_b2f0
experiments/a / 2026-12-17T14-02-11_9c1e   replaces
experiments/b / 2026-12-17T15-20-00_44d1   input answers
```

### `labkit delete AREA RUN...`

Deletes run folders as a whole, outputs included. Use it for runs that were only trying things out. It first prints what `labkit names` prints for each run and asks once; `--yes` skips the question.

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
- Entering a dataset with its checksum and checking its splits for shared ids is step 10 of the plan.
- A list of several numbers at once, for example for a paper's table.

## Open for the author

1. **One command with sub-words, or one command per question.** Today's labkit has separate commands (`labkit-next`, `labkit-audit`). The draft uses one, `labkit`, with the sub-words `runs`, `number`, `newest`, `names`, `delete`. With one command, `labkit --help` lists everything the core can do; with separate commands the existing naming continues.
2. **`labkit number` without a run.** The draft always asks for the run id. Allowing `labkit number AREA NAME` to take the newest finished run would save typing; the same line would then give another number after the next run, which is why the draft leaves it out.
3. **Deleting many trial runs at once.** The draft deletes the runs you list. A switch such as `--not-ended`, which deletes every run of the area that never ended, would clear crashed trials in one line; it would also delete a run that is still running.
