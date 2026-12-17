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
- The checksum of the run, computed again, equals the stored one: numbers, code record, configuration, inputs and warnings are as they were when the run ended.
- Each output file has its recorded checksum.
- For an input whose writing run the record names: that run exists, and the checksum it recorded for the file equals the input's.

Nothing is run again, and nothing else is checked at this layer.

## What follows

- **The files can stay, the field set cannot.** Today's run folder already stores an answer to each of the five questions, in the files named above. But the start record (`config.json`) requires fields that exist only for the gates: `unfrozen_ack`, `audit_failed`, `repeat_cost`, `promises`, the kind of run and the binding to a protocol (`labkit/formats/runs.py`, `_FIELDS`), and the reader refuses a record that lacks one. The core defines its own small field set; runs of the old format stay with the labkit version their lab pins.
- **One gap is known.** Today labkit finds the run that wrote an input only inside the same area, and only under the same path (`labkit/run/input_origins.py`). The core does not search instead; see the next section.
- **One command is missing.** Nothing today answers "this number, from which run, commit and configuration" in one call. `labkit-params` prints the values a run ran with; the lookup would add the number and the chain of runs.

## The inputs of a run

The checksum of an input is what the record relies on. It says: these are the bytes the run read. It is recorded for every input when the run starts, and comparing it later shows whether the file was touched since. This holds without knowing where the file came from.

The run that wrote an input is a second, weaker statement, and labkit never guesses it:

1. The input lies in a run folder, directly or through a link: labkit takes the run from the path.
2. The input is a copy: the person names area and run, and labkit checks that this run recorded an output with the same checksum.
3. Neither: the record says "origin not stated", and the run starts.

labkit does not search the repository for runs with the same checksum and never picks the earliest or the latest. Several runs can write identical bytes; a search would then name several candidates, and a pick would look exact without being so ([probe](../../notes/2026-12-17-core-read-probe.md), finding 2).

A dataset that is entered once with its checksum follows the same idea: a run that reads it records the checksum it found, and a difference to the entered one shows that the data were changed. Changed data are a new dataset with a new checksum, and the experiment names the new one.

## Warnings

A warning is part of the record. Whatever labkit warns about at the start or during a run is written into the run folder, one entry per warning: when, what was found, and the values it was found on (for changed data: the entered and the found checksum). An accepted warning also holds who accepted it and when. The run starts and ends as usual, whether a warning was accepted or not.

There are two levels and no third. A warning never stops a run; dealing with it is part of the care a scientist owes the work, not labkit's task. An error is only what makes the record itself impossible or untrue: no recorded run, or a record that does not read or was changed. At the start of a run that is four cases, each of which today's labkit already refuses (Codex's second opinion, 2026-12-17): a declared input file is missing (`labkit/run/provenance.py`, `describe_data`); the run imports code that can be recorded neither by a commit nor by a copy (`labkit/run/code_repos.py`); the start of the run cannot be written (`labkit/run/runlog.py`); a second run of the same script is still open in the area and would write into the same files, so that rows could not be assigned to one run (`labkit/run/runlog.py`, `_require_no_open_twin`). A writing run that the person named and that does not match is no error: the record says that the named run did not match and names no origin.

Three things follow. The warning is still there when the console output is gone. The checksum of the run covers it, so removing a warning later shows. And the lookup of a number prints the warnings of its run beside the number, so nobody has to open the folder to learn that something happened.

A dataset whose checksum differs from the entered one is such a warning, not a refusal (author, 2026-12-17).

## A run that replaces an earlier one

A repair is a new commit and a new run. At its start the new run may name the run it replaces, with a free note that says why (author, 2026-12-17). Both are optional. The earlier run is not touched: nothing is stamped onto it afterwards.

The lookup of a number then shows the run that was replaced and its warnings, and says for each whether the new run still carries it. A warning of the earlier run that the new run no longer carries reads as resolved. labkit derives this from the two records; nobody declares it.

## The checksum of a run

One checksum per run, computed when the run ends, over everything the record holds: the commit and the diff of each repository, the copied untracked files, the configuration, the checksums of the inputs and of the outputs, the reported numbers, and the start and end. The lookup of a number computes it again, and a command of its own does the same for a whole run; either says "unchanged" or names the part that differs. It shows that the record is as it was when the run ended. It does not prove that the run happened, or that the code computed the right thing.

One limit of the code record is known and stays: a tracked file that is edited after the start and imported only later is recorded as it stood at the start (`labkit/run/code_repos.py`, module docstring).

## Not part of the record

Whether a plan existed before the run, whether an earlier run read the test data, what an audit said: these are facts of the optional third layer. They are read from records of their own and never decide whether a number is handed out.
