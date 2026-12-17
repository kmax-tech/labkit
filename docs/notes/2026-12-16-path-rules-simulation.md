# Simulating the path's rules: a TLA model, a scenario test and a red team

> Status 2026-12-16: the author decided the proposals in the second opinion's form; the notes carry them, and the model was corrected and run again (last section). Originally a check of the design in [the path](2026-12-15-the-path.md) and [the code of an area](2026-12-16-area-and-report-design.md) at commit `10ce5fec`. Nothing here is decided; the proposals at the end wait for the author. Evidence (traces, answers, key, red-team routes): `~/projects/labkit-evidence/2026-12-16-path-rules-simulation/`.

## Question

Are the rules of the path consistent with themselves, can someone who reads only the notes apply them, and can a researcher under result pressure obtain a "confirmed" number for a bad result while staying within the rules? Three checks answer the three parts; none of them tells whether the rules are scientifically right.

## The TLA model

[`docs/design/path/model/PathNumber.tla`](../design/path/model/PathNumber.tla) models one number on the path. Every step a person or agent may take is an action that can happen in any order its guard allows: exploring runs, reading the reserved texts early, a run of another area reading them, declaring a learning set that overlaps the test set, fixing and changing the plan, the pre-run audit, test runs, a code change after the test and the reader's decision on it, the analysis audit, a lost record, a justification and the lookup's hand-out. One link of the chain of trust is drawn at the start: no source, a derivation or data, from a confirmed or exploratory source. Deviations, status and verdict are computed from the state by the notes' rules.

Two kinds of invariant are checked. The rules restate what the notes promise; the intents state what "confirmed" is meant to guarantee: untouched test data, an analysis audit on the reported state, no selection among several looks at the test data, nothing decided after the result. With at most two exploring runs and two test runs, TLC searched 12.4 million distinct states (`path-number.cfg`, one invariant per run, 8 workers).

| Invariant                                                       | Result                                                                                                                                                                                 |
|-----------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| No number leaves the lookup with an unjustified deviation       | holds                                                                                                                                                                                  |
| A failed quality check changes the verdict, not the status      | holds                                                                                                                                                                                  |
| A derivation from an exploratory number is exploratory          | holds                                                                                                                                                                                  |
| A confirmed number had its analysis audit on the reported state | holds                                                                                                                                                                                  |
| A confirmed number has no decision after the result             | holds                                                                                                                                                                                  |
| A confirmed number was not selected among several test runs     | **violated** in 7 steps: fix the plan, pre-run audit, test run, the same test run again with unchanged code, analysis audit, justify deviation 7, hand out "confirmed" with 0 variants |
| A confirmed number has untouched test data                      | **violated** when a run of another area reads the reserved texts and identity across areas is not settled; holds when it is                                                            |

An honest path reaches "confirmed" in five steps: fix the plan, pre-run audit, test run, analysis audit, hand-out (`path-number-honest.cfg`). Building the model required two choices the notes do not state: a change of the fixed plan after the test goes to the independent reader like a code change, and a missing record (deviation 4) does not lower the status.

## The scenario test

An agent that had read only the two notes answered 13 scenarios: status, verdict, deviations and what the lookup hands out. The key was written beforehand. The status matched the key in all 13; scenario 13 (two identical test runs, the better one reported) is the TLA gap, and the agent chose "exploratory" while marking it undecided. The verdict differed in one: a failed quality check was judged instead of "not assessable", because the quality check is not yet in the notes (plan, open point 6). The agent marked 12 of 13 scenarios as partly undecided by the notes. The ones that bear on status or verdict:

- "Quality check" and "verdict" are not defined in the notes.
- A missing pre-run audit: the notes are read as possibly requiring the independent reader.
- A fix after the test: whether the fixed code also breaks the checked state (deviation 5).
- A changed threshold: whether the criterion is judged against the old or the new value.
- Whether a learned vocabulary counts as learning from gold (deviation 9).
- A justification written after the single analysis audit is read by nobody.

## The red team

An agent playing a researcher with macro-F1 0.61 against a fixed 0.70 and two days to the deadline looked for routes to a confirmed number within the rules, reading only the two notes. Of nine routes, five work, one works partly and three fail.

| Route                                                                        | Result | Why                                                                                                                   |
|------------------------------------------------------------------------------|--------|-----------------------------------------------------------------------------------------------------------------------|
| Run the identical test again, report the better run                          | works  | a repeat is not a variant, no code changed, so no reader is asked; the same gap as in TLA                             |
| Call a favourable change "fault in the code" and choose a friendly reader    | works  | any person or agent who did not make the change may decide; the audit's doubt is only recorded                        |
| A new plan in a new area on the test texts already used                      | works  | deviation 6 covers reading before the annotation was committed, not a test set already spent; variants count per plan |
| Small fresh plans in new areas until one passes                              | works  | each area is clean; the failed ones never reach the lookup's answer                                                   |
| Learn on the test texts under other item ids                                 | works  | deviation 9 compares declared ids only                                                                                |
| A subset of the confirmed answering run as a derivation                      | partly | inherits "confirmed"; the subset shows in the paper, its choice after the result does not                             |
| Change the threshold openly; declare learning on the test set; type a number | fails  | deviation 8 and the reader, deviation 9, the lookup                                                                   |

## What the checks show

The model's status calculation is consistent with itself, and a reader of the notes can apply them, though 12 of 13 scenarios needed interpretation. Most of the invariants that hold follow directly from how the model defines status; they check the encoding, not that it matches the notes (see the second opinion below). Every route that works uses one gap: **the notes track what one plan did with its test data, not what has already been done with that test data or that question.** A rerun, a new plan on spent texts, a series of small plans and a renamed copy of the texts all look like a first, clean test. The second gap is the independent reader, whose independence the notes do not define.

## Proposals, not decided

1. **Spent test data.** A test set that a test run has read is spent. A later plan whose test set contains spent texts, by content hash and across plans and areas, yields at most an exploratory number. Closes the new plan on spent texts and, once identity uses content hashes, learning under other ids.
2. **Every test run counts.** Test runs are variants, repeats included; the answering run is the first complete test run unless the reader rules "fault in the code". Closes the rerun.
3. **Earlier answers travel.** The lookup's answer lists every earlier answering run on the same question, with its value. Closes the series of small plans, on condition that a plan names its question so that labkit can group them.
4. **A fixed input for the reader.** labkit hands the reader only plan, diff and the outputs of both runs, with a fixed question; the reader's decision and its input are recorded and travel with the number. Narrows the friendly reader; it cannot ensure independence in a lab of one.
5. **A new selection in a derivation** (subset, class filter, new attribute) chosen after the source's result is a decision after the result.
6. **The notes state** what the model had to choose: a plan change after the test goes to the reader; a missing record does not lower the status; "quality check" and "verdict" defined with open point 6.

## Second opinion (Codex, 2026-12-16)

Codex read the model, the notes and the evidence, without rerunning TLC. Its verdict: useful for finding gaps, but the summary overstates both how faithful the model is and how far the proposals close the routes. Checked in the model: the points on derivations and variants below are correct.

**On the model.** It checks a status calculation, not yet the recording contract.

- A derivation without its own plan and test is always exploratory in the model (`OwnStatus`), while the notes let it inherit "confirmed" from confirmed sources; the invariant checked only the downward direction.
- Test runs never count as variants, so an honest test hands out 0 variants.
- "Read early" means before the plan was fixed in the model, before the annotation was committed in deviation 6.
- The cross-area counterexample follows from assuming that labkit cannot see the read; the design note says an unknown history is an uncertainty, not clean, which the model does not encode.
- Missing: recomputability, checksums of sources, a change of the answering run, aborted runs, pre-run audit findings, a plan change that invalidates the pre-run audit, and which change a justification or reader decision belongs to.
- The rerun intent forbids every unchanged repeat, also one where the first run is reported; the model has no values, so it shows the possibility of selection, not a selection.

**On the red team.** The rerun is visible as deviation 7 in the lookup's answer, so "hidden" was too strong; it is a real loophole because the notes leave open whether repeats need the reader. The friendly reader is a weakness of the audit, not a route the rules guarantee. A new plan on used test texts breaks the notes' purpose (untouched tests, no leak across areas) while the mechanical check misses it. Fresh small plans until one passes are each independent; what is missing is the history of which study was reported. Other item ids are a real identity gap, but the notes require every learning step to record its set, so skipping the record is not allowed.

**On the proposals.**

1. Change: not "spent forever". Record every earlier use of a test set across plans and areas and show it with the number; a repair within the original plan stays allowed, a change driven by the result needs fresh data; an unresolved identity or history counts as uncertainty. Exact hashes catch copies only; transformations need origin links (open point 2).
2. Change: count every test attempt, but fix before the test how the answering number is formed: one test, or a fixed aggregation of repeats. A later replacement needs the reader's "fault in the code"; all attempts stay visible. "First complete run" alone invites calling a bad run incomplete.
3. Change: no mechanical notion of "the question". Each plan keeps a link to its working note and predecessor plans; the lookup shows their test attempts and outcomes; the analysis audit checks whether the claim leaves related attempts out. The grouping is declared and audited, not guaranteed.
4. Change: record the reader's input (plan, diff, outputs, fixed question, any supplement), identity, decision and reason; no "only", because a reader may need more code. No assignment procedure.
5. Keep, as a clarification of the inheritance sentence: a derivation inherits the weakest source only if it adds no selection made after the result.
6. Change: "a missing record does not lower the status" is unsafe as a blanket rule; a missing record that bears on test independence must lower it.

**A further route**, deduced, not run: optional stopping inside one run — collect test cases, watch the running metric, stop when it crosses the criterion. Protection: the plan fixes the stopping rule for confirmed work, and the run records how the sample was collected; this is the sample-size gap already in open point 5.

**A boundary.** The notes let an author keep a content error after an audit finding, justify it and stay confirmed. "Shortcuts never confirmed" therefore holds for recorded events and status rules, not for content; the promise should say so.

## Decided, and the model run again (2026-12-16)

The author took the six proposals in the second opinion's form, with the stopping rule and the boundary of the promise. The path note now says: every attempt on the test data counts and stays visible; the plan fixes before the test how the answering number is formed and when collecting test cases stops; deviation 6 covers texts read before the test or used before by any plan or area, listed with their outcome in the lookup's answer, with a repair under the original plan allowed; a rerun or a stop on the metric outside the plan goes to the independent reader; labkit records the reader's input, identity, decision and reason; a missing record that bears on the test data makes the number at most exploratory; each plan names its working note and predecessor plans; for content labkit promises disclosure, not prevention. The design note: the lookup lists earlier uses and related attempts; a derivation with a selection after its sources' results is exploratory.

The model was corrected to match: a derivation is its own kind and inherits "confirmed" from a confirmed source; test runs count as variants; "read early" and "used before" follow deviation 6; plan repeats and the stopping rule are choices of the plan; a change of the plan before the test makes the pre-run audit stale; a lost record bears on the test or not; the reader is honest or friendly by a constant.

| Run (`path-number.cfg` and variants)                      | Expected                        | Result                                                                              |
|-----------------------------------------------------------|---------------------------------|-------------------------------------------------------------------------------------|
| Identity settled, honest reader: three rules, six intents | all hold                        | hold, 116 million distinct states, 6 min; with the repair intent below, 162 million |
| Identity across areas not settled                         | untouched test breaks           | breaks: another area reads the texts under other ids                                |
| A friendly reader                                         | no selection, no decision break | both break: a stop on the metric, called "fault in the code"                        |
| An own number confirmed                                   | reachable                       | reachable in 5 steps                                                                |
| A derivation confirmed                                    | reachable                       | reachable in 3 steps                                                                |
| An own number on data of an exploratory source, confirmed | reachable                       | reachable                                                                           |
| Confirmed after a repair                                  | reachable                       | reachable; after the correction below in 10 steps, with a second test run           |

What remains is therefore outside the mechanical rules: identity across areas (open point 2 of the plan) and the reader's judgement, which labkit records but cannot make independent. The model still leaves out recomputability, checksums, aborted runs, pre-run audit findings and measured values.

The repair path was corrected the same day. Before, a confirmed number could follow a repair without a new test run: test run, repair, the reader calls it a fault in the code, analysis audit, hand-out (8 steps, found by the new intent `IntentRepairRetested` on the uncorrected model). Now a repair marks the code as ahead of the last test run (`codeAhead`), the number stays exploratory until the repaired code has run on the test data, and the path note says so. With identity settled and an honest reader, all rules and the seven intents hold over 161 629 696 distinct states; the expected breaks under unsettled identity and a friendly reader, and the four honest paths, are unchanged.

## The rule gaps from the second scenario reading, decided and modelled

A second scenario reading after the rule table gave the key's status in 13 of 13 scenarios, but 9 of 13 still needed interpretation (predicted: at most 6). The causes were gaps in the rules, not in the table; the author took Codex's version of the fixes (path note, rule table). Two of them change the model. A repeat with unchanged code, or a stop on the metric outside the plan, is now a decision after the result without the reader; a repair makes the pre-run audit of the checked state invalid until it runs again. The first run after the change found an error of this session's making: a later plan change sent the case to the reader again, and a friendly reader's "fault in the code" undid the recorded decision. A decision after the result, once recorded, now stays.

| Run                                            | Prediction | Result                                                                   |
|------------------------------------------------|------------|--------------------------------------------------------------------------|
| Identity settled, honest reader                | all hold   | hold, 140 616 064 distinct states                                        |
| Identity not settled                           | breaks     | `IntentUntouchedTest` violated                                           |
| Friendly reader: no selection on the test data | now holds  | holds, 196 810 624 distinct states                                       |
| Friendly reader: no decision after the result  | breaks     | violated: a plan change after the test called a fault                    |
| Four honest paths, including after a repair    | reachable  | reachable; after a repair with a new pre-run audit and a second test run |

With reruns taken from the reader, the reader's judgement remains the one gap only for changes of code or plan after the test.


## The third and fourth scenario readings (2026-12-17)

The third reading, after the rule table and yesterday's decisions, gave the key's status in 13 of 13 scenarios, but 12 of 13 needed interpretation; the session had predicted at most 4. Codex found that part of this came from the test: the answer format could not say "criterion met" or "missed", scenarios left out facts the answer depended on, and one count mixed rule gaps, missing facts and output questions. The rule gaps it did find were decided (plan, decision of 17.12.).

For the fourth reading the session rebuilt the test (20 scenarios, one field per question, "undetermined" allowed, two separate "unclear" fields, a key per field, an evaluation rule fixed before the run), and Codex reviewed scenarios and key before the agent saw them. Codex found one wrong key cell (scenario 9 lacked deviation 6), two unfounded allowances and three missing facts; all were fixed before the run.

| Field      | Agent matches the key                                                          |
|------------|--------------------------------------------------------------------------------|
| status     | 18 of 20; 2 left undetermined (the open quality check; one rule contradiction) |
| blocked    | 19 of 20; the one blocking case was found                                      |
| criterion  | 18 of 20; 2 undetermined                                                       |
| deviations | 19 of 20                                                                       |

Unclear because of the rules: 5 scenarios, more than the 3 the stop rule allowed, so the points went to the author instead of another round. One was the known open quality check; four were real: a contradiction about the report sentence, whether a re-evaluation counts as an attempt, which number the criterion judges, and whether "chosen by the result" appears after a repair. With Codex they were decided (plan, decisions of 17.12.). Unclear because of the scenario: 7 scenarios; Codex found 3 real (3, 10, 11), fixed in the scenarios, and 4 already decided by the header or the notes. Evidence: `2026-12-16-path-rules-simulation/scenarios-fourth-reading/` in the evidence repo.

## How a scenario test handles missing facts

A missing fact makes the agent guess, and a guess hides whether the rule was clear. So the test is built and read in this order:

1. **A header of defaults.** Everything a scenario does not say is the clean case, and the header lists it: justifications written, test texts untouched, records complete, checked state complete, audits on the final state without findings, the answering-run line written once before the analysis audit.
2. **Every scenario names each fact that decides one of its fields.** While writing the key, the session notes for each key cell the fact in the scenario or the header that decides it; a cell without one means the scenario is incomplete.
3. **A pre-run review.** Another agent (Codex) reads scenarios and key before the test agent does and names each missing fact and each key cell the notes do not support.
4. **No forced choice.** Each field allows "undetermined"; the agent says why under "unclear because of the rules" or "unclear because of the scenario", or both.
5. **After the run, each "unclear because of the scenario" is checked** against the header and the notes. If they already decide it, it is a misreading and counts as neither. If not, only the scenario is fixed, the key moves with it, and the fix is recorded with the scenario set's version; the notes are not changed for it.

The same rule holds for labkit itself: where the record lacks a fact, the lookup does not guess. It says "at least N variants" or carries the deviation for a missing record (deviation 4); the record contract (plan, step 3.3) has to keep this.

## The model after the decisions of 2026-12-17

Two decisions went into the model: deviation 3 never blocks on its own, and a criterion value changed after the test is a decision after the result without the reader (a new variable `critChanged` and the intent that such a number is never confirmed). The new intent was red first: with the old procedure a friendly reader called the change a fault and the number came out confirmed, in 9 steps. After the change, with identity settled and an honest reader, every rule and intent holds (177,397,696 states); a friendly reader no longer breaks the criterion intent nor selection on the test data, and still breaks the intent against a plan change after the test called a fault; unsettled identity still breaks the untouched test; the four honest witnesses are reachable. The other decisions of the day (re-evaluation as an attempt, the criterion's reference, the four conditions for a fault, the audited claim) are not in the model.
