# The record of a run: what is stored, where and when

> Design, 2026-12-17. The contract of layer 1 of [the overview](overview.md), the only layer that can refuse a number. Nothing is built. The column "Today" names the file labkit 0.122 writes for the same fact, read from the module docstring of `labkit/run/runlog.py`, not from a test of the code.

## Five questions a record answers

| Question                      | What is stored                                                                                                              | Written                                                | Today                                                                     |
|-------------------------------|-----------------------------------------------------------------------------------------------------------------------------|--------------------------------------------------------|---------------------------------------------------------------------------|
| When did it run?              | start and end, in UTC                                                                                                       | start before the code runs; end when the run completes | `run-starts/<run_id>.json`, `completion.json`                             |
| Which code ran?               | the commit of every repository the run imported; the diff, if files were changed and not committed; untracked files, copied | at the start                                           | `code.json`, `uncommitted.patch`, `script-source.py`, `source-untracked/` |
| With which configuration?     | every value the script was given, with the models as resolved                                                               | at the start                                           | `config.json`                                                             |
| From which inputs?            | each input file with its checksum, and the run that wrote it, if a run did                                                  | at the start                                           | `config.json`                                                             |
| Which outputs, which numbers? | each output file with its checksum; the numbers the script reported                                                         | at the end                                             | `outputs.json`, `metrics.json`, the raw files                             |

## Where

One folder per run inside its area: `runs/<run_id>/`. The area's index of runs (`runs.tsv`) is a view built from these folders; it is never a source.

## Three rules

1. **labkit writes the record.** The script calls labkit to open the run and to report numbers and output files; one code path writes every file of the record.
2. **A finished run never changes.** A correction, a repair or a second attempt is a new run. The old one stays.
3. **A number comes from a finished run.** labkit hands out a number only if the run exists, has ended, holds the number, and its output files still have the recorded checksums.

## What labkit checks when asked for a number

- The run folder exists and reads.
- The run has an end.
- The number is among the numbers the run reported.
- Each output file has its recorded checksum.
- For an input that another run wrote: that run exists, and the checksum it recorded for the file equals the input's.

Nothing is run again, and nothing else is checked at this layer.

## What follows

- **The files can stay, the field set cannot.** Today's run folder already stores an answer to each of the five questions, in the files named above. But the start record (`config.json`) requires fields that exist only for the gates: `unfrozen_ack`, `audit_failed`, `repeat_cost`, `promises`, the kind of run and the binding to a protocol (`labkit/formats/runs.py`, `_FIELDS`), and the reader refuses a record that lacks one. The core defines its own small field set; runs of the old format stay with the labkit version their lab pins.
- **One gap is known.** Today labkit finds the run that wrote an input only inside the same area (`labkit/run/input_origins.py`). Following a number back through runs of other areas needs that lookup across areas.
- **One command is missing.** Nothing today answers "this number, from which run, commit and configuration" in one call. `labkit-params` prints the values a run ran with; the lookup would add the number and the chain of runs.

## The checksum of a run

One checksum per run, computed when the run ends, over everything the record holds: the commit and the diff of each repository, the copied untracked files, the configuration, the checksums of the inputs and of the outputs, the reported numbers, and the start and end. A command computes it again and says "unchanged" or names the part that differs. It shows that the record is as it was when the run ended. It does not prove that the run happened, or that the code computed the right thing.

One limit of the code record is known and stays: a tracked file that is edited after the start and imported only later is recorded as it stood at the start (`labkit/run/code_repos.py`, module docstring).

## Not part of the record

Whether a plan existed before the run, whether an earlier run read the test data, what an audit said: these are facts of the optional third layer. They are read from records of their own and never decide whether a number is handed out.
