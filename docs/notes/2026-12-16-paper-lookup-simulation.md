# The paper-number lookup tried on three synthetic cases

> Simulation by agents on synthetic data, 2026-12-16; no person has read the cases. labkit is unchanged. Plan: `docs/design/path/PLAN.md`, section "Tabellen und Abbildungen fürs Paper". Evidence (internal): `labkit-evidence/2026-12-16-paper-lookup-simulation/`.

## Question

The author decided that labkit returns a named metric or series of an area's answering run, with run, commit and status (confirmed or exploratory), and that rounding, cells, LaTeX and the check of the table files stay with the paper. Does that lookup help a person avoid or find a wrong number in a paper table or figure, compared with a paper script that finds its runs itself, as in argmining27-paper today?

## Setup

Three agents each built one synthetic lab and the paper code for it twice: version A finds its runs itself, version B uses a stand-in of the lookup (`sim3/common/paperquery.py` in the evidence). The cases were a main table from several areas, tables with derived numbers (a difference with an interval, a split by strength of preference), and figure data as series with caption numbers. Each builder put the same four mistakes into both versions: a number from a run that is not the answering run, a number typed by hand, a new evaluation computed in the table or figure code, and a confused subset, bound or class. A fourth agent, which had built no case, got only the reviewer's symptoms and looked for each cause in both versions.

Prediction, written before the run: B prevents the wrong-run mistake; the hand-typed number goes through in both; a new evaluation in the table code shows in B when the lookup lacks the metric; B's table code is about a quarter shorter. The lookup was to be changed or dropped if B did not let the reader find at least one more mistake, if B's code was not shorter, or if formatting in B needed a second wiring.

## Result

| Mistake                                    | A                           | B                                                                                     |
|--------------------------------------------|-----------------------------|---------------------------------------------------------------------------------------|
| Number or series from a non-answering run  | in 3 of 3 cases, 5 symptoms | prevented in 3 of 3: the lookup takes no run name                                     |
| Number typed by hand into text or caption  | 3 of 3                      | 3 of 3, same                                                                          |
| New evaluation in the table or figure code | 3 of 3                      | 3 of 3; in one case moved into a recorded derived run, where the lookup cannot see it |
| Confused subset, interval bound or class   | 3 of 3                      | 3 of 3, same                                                                          |

The reader found the cause of all 13 symptoms in A and of all 8 in B, at the places the builders' answer keys name. Every `--check` of the paper code exited 0 on the faulty state; none caught a mistake.

Code lines without blanks and comments, A against B (B counting the extra code it needed in the lab): main table 122 against 122, derived numbers 100 against 112, figure 71 against 71. The lookup does not shorten the code; it moves work into the area.

Against the prediction: the wrong-run mistake was prevented, as predicted. The new evaluation did not show in B; it was either computed from looked-up values or moved into a derived run. The code did not get shorter, so the stop criterion on length applies: the lookup is kept for what it prevents, not for saving code. In B the reader was misled twice by docstrings saying that every number comes from the lookup, while one cell computed its value.

## What would have caught the rest

The reader named a mechanical check for most of the remaining mistakes; all lie after the value has left the lookup:

- hand-typed numbers: every number in the results text and the captions comes from a generated file of numbers (static evidence: a search for numbers in prose can warn, not prove);
- swapped bounds: series with named elements (`lo`, `hi`) instead of bare lists;
- a derived run that computes a split differently from its source: a check of its counts against the source run's recorded field;
- swapped classes: record class names, not codes.

The author's follow-up idea, a chain of trust, addresses the derived run: each step uses only confirmed outputs of an earlier run, named by run and checksum, and is itself checked before the paper uses it. The last link, from the run into the paper text, remains outside that chain.

## Limits

Agents wrote and judged the cases; data are synthetic; one reader, one round. The reader did the second version of each case knowing the first, so its effort figures favour whichever version came second.
