# The record of a run

> Design, 2026-12-17. The contract of layer 1 of [the overview](overview.md), the only layer that can refuse a number. A first implementation is on the branch `core` (`labkit/core/record.py`, [probe](../../notes/2026-12-17-core-write-probe.md)). How this contract differs from what labkit 0.122 writes today is in [a note](../../notes/2026-12-17-record-against-todays-labkit.md).

## 1. What the record is

Six words carry the contract.

| Word     | Meaning                                                                                |
|----------|----------------------------------------------------------------------------------------|
| run      | one execution of an area's code; it reads inputs and writes outputs                    |
| record   | what labkit writes down about a run; after the run has ended it never changes          |
| file     | bytes at a place; input and output are the two roles a file can have towards a run     |
| number   | a value the run reported, held in its record                                           |
| warning  | an observation in the record; it stops neither the run nor the handing out of a number |
| checksum | a value computed from bytes; two equal checksums mean the bytes are the same           |

The record states what happened. It does not judge it: whether criteria were fixed before the run, whether an earlier run read the test data, what an audit said are facts of the optional third layer, kept in records of their own, and they never decide whether a number is handed out.

## 2. What it holds, and when it is written

| Question                      | What the record holds                                                                                                       | Written                                      |
|-------------------------------|-----------------------------------------------------------------------------------------------------------------------------|----------------------------------------------|
| When did it run?              | start and end                                                                                                               | the start before the code runs; the end last |
| Which code ran?               | the commit of every repository the run imported; the diff, if files were changed and not committed; untracked files, copied | at the start                                 |
| With which configuration?     | every value the script was given                                                                                            | at the start                                 |
| From which inputs?            | each input file with its checksum, and the run that wrote it, if known (section 4)                                          | at the start                                 |
| What was observed?            | the warnings (section 5)                                                                                                    | when each is found                           |
| Which outputs, which numbers? | each output file with its checksum; the numbers the script reported                                                         | at the end                                   |
| Which run does it replace?    | optionally one earlier run and a note (section 6)                                                                           | at the start                                 |

One limit of the code record is known and stays: a tracked file that is edited after the start and imported only later is recorded as it stood at the start.

## 3. Where it lies, and that it does not change

The record is one folder per run inside the run's area: `runs/<run_id>/`. A run is named by its area and its id; the id alone can occur in two areas. Any list of runs is a view built from these folders and never a source.

labkit writes the record; the script calls labkit to open the run and to report outputs and numbers. When the run has ended, the record is finished. Nothing is added to it later, by labkit or by a person. Whatever comes afterwards, a correction, a repair, a second attempt, is a new run with a record of its own.

A run writes its output files into its own folder; labkit hands the script that folder. So no run overwrites the outputs of another, and the path of an output names the run that wrote it.

A run folder can be deleted as a whole, for example runs that were only trying things out. That changes no record. A deleted run gives no number, and a reference to it, as the writing run of an input or as the run another run replaces, says that the run is no longer there.

## 4. Inputs and the run that wrote them

For every input the record holds the checksum of the file as it was when the run started. Comparing it with the file today shows whether the content differs now. This needs no knowledge of where the file came from.

A dataset that was entered once with its checksum is compared in the same way: if the checksum found at the start differs from the entered one, the record holds both, as a warning. Changed data are a new dataset with a new checksum.

The run that wrote an input is a reference to another run. labkit reads it from the path, if the input lies in a run folder, directly or through a link; or the person names the run. In both cases labkit compares the input's checksum with the one that run recorded for its output. If they are equal, the record holds the reference. If they differ, or that run recorded no such file, the record holds a warning with the run that was named, the input's checksum and what that run recorded, and no reference. If neither path nor person names a run, the record says that the writing run is not stated.

labkit never searches for a writing run and never picks one. Several runs can write the same bytes; a search would name several candidates, and a pick would look exact without being so ([probe](../../notes/2026-12-17-core-read-probe.md), finding 2).

## 5. Warnings and errors

A warning is one entry in the record: its kind, the thing it is about, the values it was found on, and when. An example: kind "ids shared between data splits", about `train` and `test`, found on 40 ids. A warning never stops a run. What to do about it is the care a scientist owes the work, not a step in labkit; a warning that is intended, such as splits that overlap on purpose, is explained in the protocol and stays visible.

An error is the one other level: labkit cannot write a record that is true. Then the run does not start, or it ends without a number. Examples: a declared input file is missing; the run imports code that can be recorded neither by a commit nor as a copy; the start cannot be written; a second run of the same script is still open in the area and would write into the same output files, so that their rows could not be assigned to one run.

There is no third level and no step that accepts a warning.

## 6. A run that replaces an earlier one

A run may name one earlier run that it replaces, with a free note that says why. Both are optional. A repair is then a new commit and a new run that names the old one.

What the replacing run's answer says about the earlier run's warnings is derived from the two records whenever it is asked; nobody declares it, and the earlier record stays as it was. It depends on what the earlier record shows on that day:

| The earlier record                                                | What the answer says about its warnings                                                                                             |
|-------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------|
| is there, the run has ended, and its checksum is equal            | a warning counts as resolved if the replacing run has no warning of the same kind about the same thing; otherwise it is still found |
| is there, and the run never ended, for example because it crashed | each warning is listed as not confirmed, with whether the replacing run found it again; none counts as resolved                     |
| is gone, or was changed after the run ended                       | the answer says which, and lists none of its warnings                                                                               |

The same three cases hold for the run that wrote an input (section 4): the answer names it as the writing run only while its record is there and unchanged, and otherwise says that it is gone or was changed.

## 7. The checksum of the record

When a run ends, labkit computes one checksum for every file of the record and one checksum over these. Computing them again shows whether the record is as it was when the run ended, and if not, which file differs.

The checksum shows that the record is unchanged. It does not show that the run happened as recorded or that the code computed the right thing, and it does not protect against someone who rewrites record and checksum together.

## 8. Asking for a number

A number is asked for by area, run and name. labkit hands it out if all of these hold, and otherwise says which one failed:

1. The record exists and reads.
2. The run has ended.
3. The checksum of the record, computed again, equals the stored one.
4. The number is in the record.
5. Each output file has its recorded checksum.

With the number labkit prints the run, its code, configuration and inputs; for each input whether the file's content differs now and which run wrote it, if the record holds that reference, with what that run's record shows today; the warnings of the run; and, if the run replaces an earlier one, that run, what its record shows today, and its warnings as section 6 says.

Nothing is run again, and nothing else is checked at this layer.
