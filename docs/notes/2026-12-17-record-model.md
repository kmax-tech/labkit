# A model of the record's contract

**Status:** model check, 2026-12-17. Step 5 of the [plan](../design/path/PLAN.md). The model is [`RunRecord.tla`](../design/path/model/RunRecord.tla); `check-record.sh` beside it runs every check below; it needs Java (`JAVA=…` if `java` is not on the path).

## Question

Does the [contract of the record](../design/path/record.md) keep its promises under every order of the steps a person, a script or labkit can take, and does each check fail when the promise is broken on purpose?

## What the model holds

Up to three runs. Per run it holds the run folder (warnings, number, output, checksum, the run named as writer of the input, the run it replaces) and, apart from the folder, what happened to the run. labkit reads only the folder; each promise compares labkit's answer with what happened.

The steps are: start a run, read a model answer another run stored, add a warning, report outputs and numbers, write the checksum, abort, delete a run folder, and four changes from outside to a finished record (number, output, a warning removed, a warning inserted). A run that continues an earlier one is a start whose input names that run. A model answer read from the cache is an input whose reference the record takes while the run is open, under the same rule as at the start; the run that stored it can have started later than the run that reads it ([contract](../design/path/record.md), section 9). Asking for a number changes nothing; the model computes the answer from the folders.

The header of the model lists what it leaves out. The largest omissions are the errors at the start, changes from outside before a run has ended, the query for the newest finished run, and of section 9 everything but the reference to the storing run: the cache as a second place of an answer, replay, a call past the cache, a stand-in, and what a server reports.

## Result

TLC 1.7.4 checked the model with three runs: 36 270 697 distinct states, no promise violated (5 640 613 before the step that reads an answer was added). This is a check of the model's reading of the contract with the omissions its header lists, not of every sentence of the contract. Each of the eleven built-in faults, checked with two runs, was reported as a violation of the promise it was built against. TLC stops at the first violation, so this shows that each check can fail, not that a fault breaks nothing else. `check-record.sh` exited with status 0.

| Promise                                                                                                                                                                                                                  | Name in the model                                                                     | Built-in fault that violates it                                                                                                                       |
|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------|
| A number goes out only if the run ended, its folder is there and the record is as it was at the end                                                                                                                      | `NumberOnlyFromUnchangedRecord`                                                       | asking skips the comparison of the checksum                                                                                                           |
| No step of labkit changes a finished record                                                                                                                                                                              | `FinishedRecordStays`                                                                 | a warning is added after the end                                                                                                                      |
| A warning stops neither the start, nor the end, nor the handing out                                                                                                                                                      | `WarningNeverStopsStart`, `…StopsEnd`, `…Refuses`                                     | one fault per step: the step refuses when a warning is there                                                                                          |
| "Resolved" is exactly what the replaced run ended with and this run ended without, and only while the replaced record is there and unchanged; the warnings of a replaced run that never ended are shown as not confirmed | `ResolvedFromTheTwoRecords`, `UnendedWarningsShown`                                   | the replaced run's warnings are read without checking its record; resolved warnings are left out; the warnings of a run that never ended are left out |
| A run that was deleted or has not ended never reads as confirmed                                                                                                                                                         | `ReferenceConfirmedOnlyIfUnchanged`, `HeldOnlyFromEndedRun`, `UnconfirmedWriterWarns` | a deleted run reads as confirmed; the start holds a reference to an open run; a named run that does not hold leaves no warning                        |

Seven further checks show that the interesting states are reachable: a number handed out, a number handed out with a warning, a warning that reads as resolved, a warning shown as not confirmed, a confirmed writing run, a replaced run that is gone, and a record refused as changed.

A reader who had not written the model (`code-clarity`) read it against the contract and reported nine places where it claimed more than it checked or left a deviation unstated; all nine are changed. Codex then read model, contract and module (read only, without running TLC): it confirmed the two differences in the module and the error example below, proposed the three cases of finding 1, and named four places where the model checked less than this note said; these are changed too ("resolved" is checked in both directions, the script compares TLC's exit status, the header lists a folder that does not read and the comparison of an input with its bytes today as not modelled). The numbers above are from the run after all changes. Two were weak checks: the promises about start and end tested a switch and now test whether the step can be taken, and the promise about finished records now names labkit's steps directly.

The step that reads an answer was added the same day, after section 9 of the contract was drafted. Broken on purpose on a copy of the model, with two runs, it turned the check red through that step both times: a reference held to a storing run on equal bytes alone violated `HeldOnlyFromEndedRun`, and a storing run that was named and not held without a warning violated `UnconfirmedWriterWarns`. Nobody but its writer has read this addition.

## What the model found in the contract

1. **The contract did not say when a run that another run refers to counts as confirmed.** Section 3 covered a deleted run. Section 6 called a warning resolved whenever the replacing run lacked it, also for a replaced run that never ended or whose record was changed after its end. Then a warning inserted into the earlier record from outside reads as resolved although the earlier run never had it. The author decided on 2026-12-17, on Codex's proposal: an earlier run whose record is there, ended and unchanged gives "resolved"; one that never ended, such as a crashed run replaced by its repair, has its warnings listed as not confirmed, with whether the replacing run found them again; one that is gone or was changed gives no warnings. Section 6 of the contract says so now, and the model checks these three cases.
2. **One example of an error has lost its reason.** Section 5 names a second open run of the same script as an error, because both would write into the same output files. Since a run writes into its own folder (section 3), they no longer do.
3. **Check 5 of section 8 is check 3.** With the output in the run folder, the checksum of the record covers it. The plan already expects this (step 6).
4. **The check that the run has ended is implied by the checksum check.** A record without a checksum cannot equal one. The check stays for its message.

5. **Section 9 held a reference to a storing run that was still open.** The draft said that the record then holds the reference with a remark. Section 4 and the model hold a reference only to a run that has ended (`HeldOnlyFromEndedRun`). The draft was changed: a storing run that has not ended, because it still runs or crashed, leaves a warning that names it and no reference, as for any other input.

## The module read against the model

Read from `labkit/core/record.py` on the branch `core` (commit `3fe3017e`), not run.

1. `ask_number` reads the warnings of the replaced run without looking at that run's record. A deleted replaced run gives an empty list and no line that says it is gone; a run that never ended, or whose record was changed, has its warnings listed as resolved or still found, where section 6 now asks for "not confirmed" or for none. This is the fault "resolved from unchecked record" of the model.
2. `ask_number` prints the writing run of an input from the record and does not look whether that run is still there. Sections 3 and 6 ask for the line that it is gone or was changed.
3. The module agrees with the model on the rest that both cover: a warning after the end is refused, the end is two writes with the checksum last, a run without checksum gives no number, and a named run that has not ended is not held as writing run and leaves a warning.

Both differences belong to step 6 of the plan, with the outputs' move into the run folder.

## Not covered

The model checks the contract's logic on three runs with one warning kind, one input, one output and one number each; a folder that does not read, a number that is not in the record, and whether an input differs today are not in it. It says nothing about the code beyond the reading above, about file formats, or about checksums that collide. The earlier model `PathNumber.tla` describes the earlier design and was not touched.
