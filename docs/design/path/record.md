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

| Question                      | What the record holds                                                                                                       | Written                                                          |
|-------------------------------|-----------------------------------------------------------------------------------------------------------------------------|------------------------------------------------------------------|
| When did it run?              | start and end                                                                                                               | the start before the code runs; the end last                     |
| Which code ran?               | the commit of every repository the run imported; the diff, if files were changed and not committed; untracked files, copied | at the start                                                     |
| With which configuration?     | every value the script was given                                                                                            | at the start                                                     |
| On which machine?             | the version of Python, the version of labkit and the name of the machine                                                    | at the start                                                     |
| From which inputs?            | each input file with its checksum, and the run that wrote it, if known (section 4)                                          | at the start                                                     |
| What was observed?            | the warnings (section 5)                                                                                                    | when each is found                                               |
| Which outputs, which numbers? | each output file with its checksum; the numbers the script reported                                                         | at the end                                                       |
| Which run does it replace?    | optionally one earlier run and a note (section 6)                                                                           | at the start                                                     |
| Which models answered?        | the models the run asked and every answer it used, each with its checksum (section 9)                                       | the models at the start and the end; each answer when it is used |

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

An error is the one other level: labkit cannot write a record that is true. Then the run does not start, or it ends without a number. Examples: a declared input file is missing; the run imports code that can be recorded neither by a commit nor as a copy; the start cannot be written. A second run of the same script that is still open is no error: each run writes into its own folder (section 3).

There is no third level and no step that accepts a warning.

## 6. A run that replaces an earlier one

A run may name one earlier run that it replaces, with a free note that says why. Both are optional. A repair is then a new commit and a new run that names the old one.

What the replacing run's answer says about the earlier run's warnings is derived from the two records whenever it is asked; nobody declares it, and the earlier record stays as it was. It depends on what the earlier record shows on that day:

| The earlier record                                                | What the answer says about its warnings                                                                                             |
|-------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------|
| is there, the run has ended, and its checksum is equal            | a warning counts as resolved if the replacing run has no warning of the same kind about the same thing; otherwise it is still found |
| is there, and the run never ended, for example because it crashed | each warning is listed as not confirmed, with whether the replacing run found it again; none counts as resolved                     |
| is gone, or was changed after the run ended                       | the answer says which, and lists none of its warnings                                                                               |

The same three cases hold for the run that wrote an input (section 4): the answer names it as the writing run and, unless its record is there and unchanged, says beside it that the record is gone or was changed.

## 7. The checksum of the record

When a run ends, labkit computes one checksum for every file of the record and one checksum over these. Computing them again shows whether the record is as it was when the run ended, and if not, which file differs.

The checksum shows that the record is unchanged. It does not show that the run happened as recorded or that the code computed the right thing, and it does not protect against someone who rewrites record and checksum together.

## 8. Asking for a number

A number is asked for by area, run and name. labkit hands it out if all of these hold, and otherwise says which one failed:

1. The record exists and reads.
2. The run has ended.
3. The checksum of the record, computed again, equals the stored one. The output files lie in the run folder (section 3), so this covers them.
4. The number is in the record.

With the number labkit prints the run, its code, configuration and inputs; for each input whether the file's content differs now and which run wrote it, if the record holds that reference, with what that run's record shows today; the warnings of the run; and, if the run replaces an earlier one, that run, what its record shows today, and its warnings as section 6 says.

Nothing is run again, and nothing else is checked at this layer.

## 9. Model answers

> Draft, 2026-12-17: nothing of this section is built.

A run that asks a model gets answers. An answer the model gave to a run is an output of that run and lies in its folder, as section 3 says of every output. labkit also keeps each answer in a cache that all runs of a lab share, under a key: a checksum of everything that changes the answer, which is the model, the prompts and the sampling values. Beside the answer the cache notes the run that stored it; that note is not part of the key. A later run with the same call reads the answer from the cache and does not ask the model. For that run the answer is an input.

An answer is the whole response as labkit stores it: the text, the reasoning trace if the model gave one, and why the model stopped. Its checksum is taken over these in one fixed form, so the same response has the same checksum in a run folder and in the cache.

The record holds three more files. The checksum of the record (section 7) covers them.

| File            | What it holds                                                                                                                                                                                                                                                                                                                                                                 | Written                                     |
|-----------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|---------------------------------------------|
| `models.json`   | for each model the script named: what was requested (backend, model name, endpoints) and what the server reported (the checksum of the weights, the checksum of the serving configuration, the server's version), read once at the start and once at the end                                                                                                                  | at the start; the second reading at the end |
| `calls.jsonl`   | one line per call: the key; the model; the sample name and the redraw number, if the call gave them; the temperature, the token limit and the stop strings as sent; the checksum of the answer the run used; whether the model was asked or the answer was read from the cache; for an answer that was read, the run that stored it, by area and id, or that it is a stand-in | when each call returns                      |
| `answers.jsonl` | every answer the model gave to this run, one line each, with its key                                                                                                                                                                                                                                                                                                          | when each answer arrives                    |

No file of the record holds a prompt. While the cache is there, the filled prompt stands in it beside the answer. Without the cache, an answer can be tied to its prompt again only if the script builds its prompts from nothing but the run's inputs and configuration, and those input files are still there: filling the template again gives the same key. A prompt that contains something made during the run, such as a random id or the time, cannot be built again, and its answer then stands in the record without its prompt.

labkit writes an answer and the line of its call before it hands the answer to the script. An answer that arrives and is lost before that, because the process dies, was never used: no line names it and no number rests on it. Several calls at once write their lines one after another, each whole. A run cannot end while one of its calls is still open.

Every call through labkit is recorded this way, also one that does not go through the cache.

An answer the run read is not copied into its folder. It lies in the folder of the run the model gave it to, as long as that folder exists, and in the cache.

A stand-in is an answer a person stored by hand to try a pipeline without a model. No model gave it, no run stored it, and it lies only in the cache.

For an answer that was read, section 4 holds with two differences.

1. **Its checksum is taken when the run reads it, not at the start.** A run does not know at the start which answers it will read.
2. **The run that stored it is read from the cache's note, not from a path or a person.** labkit confirms it as section 4 does: it looks in that run's own `calls.jsonl` for a line with the same key and the same checksum that says the model was asked. If the line is there, the record holds the reference. If the storing run has ended and has no such line, the record holds a warning and no reference. If the storing run is still open and the line is not there yet, the record holds the reference and says that the storing run had not ended. The three cases of section 6 hold for the storing run as for any writing run; a storing run that never ended leaves its answers as not confirmed.

Deleting a run folder (section 3) deletes its `answers.jsonl`. The answers stay in the cache, so no later run asks the model for them again; a run that read one of them then says that the storing run is no longer there. If the cache is lost, an answer is still in the folder of the run the model gave it to, if that folder exists. An answer whose run folder and cache entry are both gone is gone.

The cache has two modes, fixed when the run opens it. In the normal mode a stored answer is read, and for a missing one the model is asked and its answer stored. In replay only stored answers are read and no model is asked, also for a model whose weights labkit cannot tell (below). A call whose answer is missing then returns none and says so. What follows is the script's: it may go on without that answer, or stop, and a run whose script stops is recorded as one that never ended.

A new run with the same calls reads the same answers. A run that needs answers of its own, for a spread over independent answers, gives each call a sample name that no stored answer carries. Naming a run to replace (section 6) asks for no new answers.

Four kinds of warning come with model answers:

- what a server reported at the end differs from what it reported at the start;
- labkit cannot tell which weights answer for a model. Then it neither reads nor stores answers for that model in the cache, since a stored answer could be another model's; in the normal mode the model is asked on every call, and the answers lie in the run folder as always;
- an answer the run used is a stand-in;
- the run that stored an answer is not confirmed (difference 2).

Asking for a number (section 8) also prints the models of the run and three counts: how many answers the model gave in this run, how many the run read from the cache, and how many of those are stand-ins. For the answers that were read it names the runs that stored them, each with what its record shows today.

Not part of the record's contract: whether a lab allows the cache at all, how many runs may use a server at once, and what a call cost. A lab may note them; no number depends on them. What a pipeline tool such as stagekit knows about a call, for example which stage made it and whether its answer could be parsed, stays in that tool's own files in the run's outputs.
