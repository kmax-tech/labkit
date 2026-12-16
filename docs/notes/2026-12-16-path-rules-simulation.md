# Simulating the path's rules: a TLA model, a scenario test and a red team

> Status 2026-12-16: a check of the design in [the path](2026-12-15-the-path.md) and [the code of an area](2026-12-16-area-and-report-design.md) at commit `10ce5fec`. Nothing here is decided; the proposals at the end wait for the author. Evidence (traces, answers, key, red-team routes): `~/projects/labkit-evidence/2026-12-16-path-rules-simulation/`.

## Question

Are the rules of the path consistent with themselves, can someone who reads only the notes apply them, and can a researcher under result pressure obtain a "confirmed" number for a bad result while staying within the rules? Three checks answer the three parts; none of them tells whether the rules are scientifically right.

## The TLA model

[`docs/model/PathNumber.tla`](../model/PathNumber.tla) models one number on the path. Every step a person or agent may take is an action that can happen in any order its guard allows: exploring runs, reading the reserved texts early, a run of another area reading them, declaring a learning set that overlaps the test set, fixing and changing the plan, the pre-run audit, test runs, a code change after the test and the reader's decision on it, the analysis audit, a lost record, a justification and the lookup's hand-out. One link of the chain of trust is drawn at the start: no source, a derivation or data, from a confirmed or exploratory source. Deviations, status and verdict are computed from the state by the notes' rules.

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

The rules are consistent, and a reader of the notes applies them as intended. Every route that works uses one gap: **the notes track what one plan did with its test data, not what has already been done with that test data or that question.** A rerun, a new plan on spent texts, a series of small plans and a renamed copy of the texts all look like a first, clean test. The second gap is the independent reader, whose independence the notes do not define.

## Proposals, not decided

1. **Spent test data.** A test set that a test run has read is spent. A later plan whose test set contains spent texts, by content hash and across plans and areas, yields at most an exploratory number. Closes the new plan on spent texts and, once identity uses content hashes, learning under other ids.
2. **Every test run counts.** Test runs are variants, repeats included; the answering run is the first complete test run unless the reader rules "fault in the code". Closes the rerun.
3. **Earlier answers travel.** The lookup's answer lists every earlier answering run on the same question, with its value. Closes the series of small plans, on condition that a plan names its question so that labkit can group them.
4. **A fixed input for the reader.** labkit hands the reader only plan, diff and the outputs of both runs, with a fixed question; the reader's decision and its input are recorded and travel with the number. Narrows the friendly reader; it cannot ensure independence in a lab of one.
5. **A new selection in a derivation** (subset, class filter, new attribute) chosen after the source's result is a decision after the result.
6. **The notes state** what the model had to choose: a plan change after the test goes to the reader; a missing record does not lower the status; "quality check" and "verdict" defined with open point 6.
