# A model of the record's contract

**Status:** model check, 2026-12-17. Step 5 of the [plan](../design/path/PLAN.md). The model is [`RunRecord.tla`](../design/path/model/RunRecord.tla); `check-record.sh` beside it runs every check below in about two minutes.

## Question

Does the [contract of the record](../design/path/record.md) keep its promises under every order of the steps a person, a script or labkit can take, and does each check fail when the promise is broken on purpose?

## What the model holds

Up to three runs. Per run it holds the run folder (warnings, number, output, checksum, the run named as writer of the input, the run it replaces) and, apart from the folder, what happened to the run. labkit reads only the folder; each promise compares labkit's answer with what happened.

The steps are: start a run, add a warning, report outputs and numbers, write the checksum, abort, delete a run folder, and four changes from outside to a finished record (number, output, a warning removed, a warning inserted). A run that continues an earlier one is a start whose input names that run. Asking for a number changes nothing; the model computes the answer from the folders.

The header of the model lists what it leaves out. The largest omissions are the errors at the start, changes from outside before a run has ended, and the query for the newest finished run.

## Result

TLC 1.7.4 checked the contract with three runs: 5 640 613 distinct states, no promise violated. Each of the nine built-in faults, checked with two runs, was reported as a violation of the promise it was built against. TLC stops at the first violation, so this shows that each check can fail, not that a fault breaks nothing else. `check-record.sh` exited with status 0.

| Promise                                                                                             | Name in the model                                                                     | Built-in fault that violates it                                                                                                |
|-----------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------|
| A number goes out only if the run ended, its folder is there and the record is as it was at the end | `NumberOnlyFromUnchangedRecord`                                                       | asking skips the comparison of the checksum                                                                                    |
| No step of labkit changes a finished record                                                         | `FinishedRecordStays`                                                                 | a warning is added after the end                                                                                               |
| A warning stops neither the start, nor the end, nor the handing out                                 | `WarningNeverStopsStart`, `…StopsEnd`, `…Refuses`                                     | one fault per step: the step refuses when a warning is there                                                                   |
| "Resolved" follows from the two records alone                                                       | `ResolvedFromTheTwoRecords`                                                           | the replaced run's warnings are read without checking its record                                                               |
| A run that was deleted or has not ended never reads as confirmed                                    | `ReferenceConfirmedOnlyIfUnchanged`, `HeldOnlyFromEndedRun`, `UnconfirmedWriterWarns` | a deleted run reads as confirmed; the start holds a reference to an open run; a named run that does not hold leaves no warning |

Six further checks show that the interesting states are reachable: a number handed out, a number handed out with a warning, a warning that reads as resolved, a confirmed writing run, a replaced run that is gone, and a record refused as changed.

A reader who had not written the model (`code-clarity`) read it against the contract and reported nine places where it claimed more than it checked or left a deviation unstated; all nine are changed, and the numbers above are from the run after the changes. Two were weak checks: the promises about start and end tested a switch and now test whether the step can be taken, and the promise about finished records now names labkit's steps directly.

## What the model found in the contract

1. **The contract does not say when a run that another run refers to counts as confirmed.** Section 3 covers a deleted run. It is silent on a replaced run that never ended, and on a replaced or writing run whose record was changed after its end. The model takes one rule: such a run reads as confirmed under the same checks as its own number (folder there, ended, checksum equal); otherwise the answer names the reason and lists no warning as resolved. Without that rule the fourth promise fails: a warning inserted into the earlier record from outside reads as resolved although the earlier run never had it. A consequence the author has to weigh: a crashed run that is replaced by its repair never shows its warnings as resolved, because it has no end. Open decision 4 of the plan.
2. **One example of an error has lost its reason.** Section 5 names a second open run of the same script as an error, because both would write into the same output files. Since a run writes into its own folder (section 3), they no longer do.
3. **Check 5 of section 8 is check 3.** With the output in the run folder, the checksum of the record covers it. The plan already expects this (step 6).
4. **The check that the run has ended is implied by the checksum check.** A record without a checksum cannot equal one. The check stays for its message.

## The module read against the model

Read from `labkit/core/record.py` on the branch `core` (commit `3fe3017e`), not run.

1. `ask_number` reads the warnings of the replaced run without looking at that run's record. A deleted replaced run gives an empty list and no line that says it is gone; a run that never ended, or whose record was changed, has its warnings listed as resolved or still found. This is the fault "resolved from unchecked record" of the model.
2. `ask_number` prints the writing run of an input from the record and does not look whether that run is still there. Section 3 asks for the line that it is not.
3. The module agrees with the model on the rest that both cover: a warning after the end is refused, the end is two writes with the checksum last, a run without checksum gives no number, and a named run that has not ended is not held as writing run and leaves a warning.

Both differences belong to step 6 of the plan, with the outputs' move into the run folder.

## Not covered

The model checks the contract's logic on three runs with one warning kind, one input, one output and one number each. It says nothing about the code beyond the reading above, about file formats, or about checksums that collide. The earlier model `PathNumber.tla` describes the earlier design and was not touched.
