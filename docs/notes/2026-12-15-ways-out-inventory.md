# Today's ways out, and the case each handles

2026-12-15. Step 2 of `docs/design/path/PLAN.md`. A way out is what labkit tells a person or an agent to do so that a held step can go on. This note lists the ways out labkit 0.122 names, the case each handles, and where it is written down. It counts nothing anew; the sources are `labkit/gates/ways_out.py` (`WAYS_OUT` and the functions after it), `docs/workflow.md` ("Repair and recovery"), `labkit/docs/agent-guide.md` ("When you are stuck") and the command flags of `protocol-fill`, `labkit-audit` and `runlog`.

The last column says where the case would go on the path of [the path note](2026-12-15-the-path.md). It is a first reading, not a result: step 4 of the plan checks it against every rule and check site.

## Why the list matters

labkit 0.122 has 21 ways out. Each has its own command, its own preconditions and often its own follow-up audit or review. On the path, a held number has one way out: justify the deviation. The table shows which of today's ways become a justification, which stay because they do something the path still needs, and which have no case left.

## The ways out

Terms used in the table: a **BLOCKER** is an audit finding that holds the number until it is decided; to **decide** a finding is to record `fixed`, `limitation`, `false-positive` or `stands` with a reason (`labkit-audit --decide`); to **adopt** a run is to name it in the protocol's head as the run that answers the question; a **handover** ends a protocol without a result.

### A. Ways out of a BLOCKER, by its cause (`WAYS_OUT`)

| #   | Case                                                                  | Way out today                                                                                                            | On the path (first reading)                                                                                                    |
|-----|-----------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------|
| 1   | The code does not do what the registration says                       | withdraw the adoption, fix, decide `fixed`, measure again, audit the new run; a repair that is impossible is handed over | justification "fault in the code", decided by an independent reader; recomputation                                             |
| 2   | The auditor suspects a fault but cannot tell (`undetermined`)         | make the code write the check the finding names, decide `fixed`, measure again, follow-up audit judges the check         | an analysis-audit finding (deviation 2): justify it, or add the check and measure again                                        |
| 3   | The code is right and the criterion is missed                         | report the miss first                                                                                                    | no deviation: the miss is the result                                                                                           |
| 4   | The run is right but cannot judge a promise                           | decide `limitation` with `--not-assessable`, a second auditor confirms each promise named                                | justification, which the report names; no second auditor                                                                       |
| 5   | The registration cannot be answered as written                        | register anew (`[replaces]`) and hand the earlier protocol over                                                          | before the test result was seen: a new plan, no deviation; after it: "decision after the result", so fresh data or exploratory |
| 6   | The first measurement's commit lacked a choice that steers the result | the measurement counts as exploratory; register anew or hand over; a typo is corrected and released by a follow-up audit | the short path, labelled exploratory; a typo is a text correction                                                              |
| 7   | The protocol adopted a run that does not answer                       | withdraw, decide `fixed`, audit again, adopt the right run                                                               | the plan's line "answered by run X" is changed, which is recorded (deviation 7)                                                |
| 8   | None of these, because a way out needs a missing prerequisite         | hand over, the open BLOCKERs stay open                                                                                   | justify the deviation; a report without a number needs no way out                                                              |

### B. Ways out of a decision or a review

| #   | Case                                                              | Way out today                                                                           | On the path (first reading)                                 |
|-----|-------------------------------------------------------------------|-----------------------------------------------------------------------------------------|-------------------------------------------------------------|
| 9   | A finding is wrong                                                | decide `false-positive` with counter-evidence                                           | justification, which the report names                       |
| 10  | A review rejected a decision, or found its evidence insufficient  | decide again with more evidence in the reason or the Conclusion, then review that state | no review of justifications; the paper's readers judge them |
| 11  | A `fixed` finding names a place that fits several protocol fields | restore the field, or audit anew so that the finding names the field in full            | no case: findings no longer bind corrections to fields      |

### C. Ways out at the report

| #   | Case                                             | Way out today                                                             | On the path (first reading)                                                                     |
|-----|--------------------------------------------------|---------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------|
| 12  | The report talks about a run that is not adopted | `protocol-fill --discuss`: a discussion block, reviewed                   | an exploratory number with its status and count of variants                                     |
| 13  | A protocol ends without a result                 | `protocol-fill --handover`, with what stood in the way and what was tried | no number, so nothing to check; the report says it in words                                     |
| 14  | An adopted result is to be repaired              | `protocol-fill --withdraw` removes the result and its generated blocks    | no adoption to withdraw; the plan's answering run is changed (deviation 7)                      |
| 15  | The area's audit evidence is lost                | restore it, or the report cites no run of the area                        | deviation 4 (a record is missing), justifiable, unless it is the reported run's                 |
| 16  | Only the Conclusion changes                      | update the claim; a BLOCKER on it is released by a decision review        | a text correction; the analysis audit reads the report's sentence at the border                 |
| 17  | A described field of the same run is corrected   | correct the field, decide `fixed`, get `resolved` in a follow-up audit    | a text correction, no extra correction audit; the analysis audit still reads the reported state |

### D. Ways out at the run

| #   | Case                                                      | Way out today                                                                            | On the path (first reading)                                                 |
|-----|-----------------------------------------------------------|------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------|
| 18  | A full run starts while the preflight audit could not run | `LABKIT_UNFROZEN=1`; the number is unreportable                                          | deviation 5: reportable with a justification; labkit warns before the start |
| 19  | The answers stand, only the evaluation was wrong          | a derived run that re-reads the parent's answers and declares the module that reads them | stays: it is the cheap way to recompute after a fault in the code           |
| 20  | An exploration changes question, data or analysis         | declare a step on the run it builds on (`--builds-on`) before the next run               | no declaration: labkit records every run, the working note says why         |
| 21  | A confirmation follows an exploration                     | link it with `--explored-in` before the first measurement                                | the plan of station 2 names the working note and the runs it builds on      |

Not counted as ways out: running the same command again when a model answer lost its form or the audit's inputs moved while it read them. These are retries, not decisions.

## What the list shows

- Of the 21 ways out, 9 become a justification on the path (1, 2, 4, 5, 8, 9, 15, 18, and 10 through the readers). Four become a text correction or a plain change of what the report names (7, 16, 17, 6 partly). Five have no case left, because the state they manage does not exist on the path: decisions bound to fields (11), discussion blocks (12), handovers (13), adoption and withdrawal (14), declared steps (20).
- Two stay as they are: a missed criterion is the result (3), and re-reading unchanged answers is the cheap path to a recomputation (19). One stays in a simpler form: the link from a confirmation to its exploration (21).
- One change in what a number may do, decided by the author on 2026-12-15 after a second opinion from Codex: a full run without a pre-run audit becomes reportable with a justification (18). labkit warns before such a run starts and does not stop it. The findings of an audit that did run stay deviations of their own; a justification for a missing audit does not cover them. This replaces, for this case, LAB-017 The number of audits follows the cost tier.
- Adoption is today the centre of the chain: withdraw, discuss, handover and several reviews exist because of it. Decided by the author on 2026-12-15: adoption as a release process goes. On the confirmed path the plan names the answering run in one line after the test run, which every report and every recomputation reads; on the short path the report names the run. An explicit choice stays because otherwise a report could name one run while the recomputation checks a newer one, and two reports could use different runs. Adoption appears in 56 of 157 modules on 739 lines (Codex, lexical search, 2026-12-15); that is the area it touches, not what would be deleted.
