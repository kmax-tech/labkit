# A query on the unchanged state model tells which variants differ from it, and costs more than the runs it replaces

2026-12-07. A method test on the state model in `docs/model/`, following the [fault pilot](2026-12-07-model-fault-pilot.md). The fault pilot removed each of twenty conditions and ran every variant on its own; its note proposed to ask on the unchanged model instead whether a variant can differ at all. This test builds that query, checks it on cases fixed beforehand and compares its cost. The query answered correctly on every test case after one defect in its construction was found and repaired. It saves no effort: where it calls a variant the same as the model, it took 3.3 times as long as the variant's own run. What it adds is a stronger statement for 86 of 180 pairs of variant and config. Nothing in labkit's gates or in `docs/model/` changed.

## What was asked

The author's order of 2026-12-07: try the query as a method before it replaces any run. Show that it is built correctly on conditions known to refuse alone and on a case shown separately never to refuse alone, and show that it saves effort. The order came with one correction: "redundant in the checked model" is no case of "never refuses alone", since a removed condition can allow new steps without breaking a checked rule.

## The query

The fault pilot's note describes the question per condition, written by hand: is a state reached in which the step's other conditions hold and this one does not? This test asks a wider question that is built mechanically from the fault pilot's replacements. A query module extends the unchanged model and loads one variant beside it (`INSTANCE`). TLC walks the states of the unchanged model and checks two invariants in each state:

- **Steps.** The variant allows no step here that the model does not allow, and the reverse; where the model's initial condition holds, the variant's holds too.
- **Rules.** Every rule and property the config checks has the same value in the variant and in the model.

If both hold in every reached state, and the variant has no initial state of its own, the variant reaches the same states by the same steps and judges them alike, so its own run would repeat the unchanged model's run. "The same steps" means the same pairs of a state and its successor under the model's whole next-state relation, not the same named command. The answer is then "same". If one is violated, the answer is "differs", and TLC stops at the first such state. "Differs" says only that the variant needs a run of its own. It does not say that the condition protects anything.

The wider question also takes a variant that changes what a step writes or what a review is bound to, which the question per condition does not fit. For such a variant the answer is "differs" as soon as a reached step writes another value, whether or not anything follows from it.

## The test cases, fixed before the runs

The plan named three cases on which the method fails, the configs (`low-2runs` without a fault and under each of the eight faults that happen there), and a limit of thirty minutes per query run. No run reached the limit. The unchanged model as a variant ran under two configs before the series; under the other seven it ran after the series, six of them after the repair below.

| Test case                                                                                                                               | Outcome                                                                                               |
|-----------------------------------------------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------|
| The two variants that break a rule in the fault pilot must be called "differs" under the fault that breaks them                         | passed: both differ in their steps                                                                    |
| The unchanged model, loaded as a variant, must be called "same" under every config                                                      | failed under one config, then passed under all nine after the repair below                            |
| No pair called "same" may have a variant run in the fault pilot with other state counts than the unchanged model, or with a broken rule | passed: all 86 such pairs have the unchanged model's counts of distinct and generated states and hold |

The second case found a defect in how the query was built. Under the fault "run record of another schema version", the config replaces one definition of the model (`Stated <- AreaStated`). TLC applies such a replacement to the module it checks and not to a module loaded beside it, so the variant judged its rules by the other definition, and the unchanged model was called different from itself. The query now writes this replacement into the variant's text and refuses any other it recognises (see the limits). The ten answers "differs in the rules" that this config gave before the repair were artefacts; the config was run again for all twenty variants. The other eight configs replace no definition, and their rows are from before the repair.

The third case is a necessary condition only. It cannot catch a false "same" for a variant whose run has the unchanged model's state counts although its steps differ, and the last row of the results table shows that such a variant exists. What speaks for the query's answers "differs" is the other side: of the 94 pairs it calls different, 71 have a variant run in the fault pilot that ended with other state counts or a broken rule, 14 have a run that was stopped, and 9 are that one variant.

The fault pilot's variant runs used the model of two commits earlier (`8b52e612`), the query the model as it stands (`0cb72b86`). Between them the model gained the two properties on false holds and writes one property with a named definition instead of the same expression; steps and the compared rules are unchanged.

## Results

180 pairs of variant and config: 86 same, 94 differ.

| Condition removed                                           | Same under | Differs under | Reading                                                                                          |
|-------------------------------------------------------------|-----------:|--------------:|--------------------------------------------------------------------------------------------------|
| start: an undecided preflight finding refuses               |          9 |             0 | acts only at high                                                                                |
| freeze: the registration is written                         |          9 |             0 | acts only at high                                                                                |
| freeze: the preflight record saw this code and registration |          9 |             0 | acts only at high                                                                                |
| report review bound to freeze and preflight record          |          9 |             0 | acts only at high                                                                                |
| chain: first registration committed                         |          9 |             0 | never decides in the checked configs                                                             |
| chain: the audit saw this code                              |          9 |             0 | never decides in the checked configs                                                             |
| decision review: a new decision asks for a new review       |          9 |             0 | the step never writes another value than the variant in the checked configs                      |
| start, low: the registration is written                     |          8 |             1 | differs only under the emptied registration field, where the fault pilot shows what it protects  |
| finalize: the run is completed                              |          8 |             1 | differs only under the result set by hand, where the fault pilot shows what it protects          |
| report review bound to the report's block                   |          7 |             2 | differs under the deleted report and under the result block written by hand                      |
| start, low: first measurement on the committed registration |          0 |             9 | other steps under every config                                                                   |
| start, low: a probe run is refused                          |          0 |             9 | other steps under every config                                                                   |
| analysis audit: earlier undecided findings first            |          0 |             9 | other steps under every config                                                                   |
| adopt: the chain on the proposal, only finalize kept        |          0 |             9 | other steps under every config                                                                   |
| adopt: the chain on the proposal, nothing kept              |          0 |             9 | other steps under every config                                                                   |
| withdraw: removes the report's result block                 |          0 |             9 | other steps under every config                                                                   |
| progress account: only without an adoption                  |          0 |             9 | other steps under every config                                                                   |
| handover: only without an adoption                          |          0 |             9 | other steps under every config                                                                   |
| report review bound to the registration                     |          0 |             9 | other steps under every config                                                                   |
| report review bound to every run of the area                |          0 |             9 | other steps under every config, with the unchanged model's state counts in all nine variant runs |

What this changes in the reading of the fault pilot's table:

- For three conditions the query shows more than the fault pilot's verdict "redundant in the checked model". With "chain: first registration committed", "chain: the audit saw this code" and "decision review: a new decision asks for a new review" removed, the variant is the same model under all nine configs: in no reached state does the condition change a step, or the value of one of the fourteen rules and two properties the configs name. The low configs with these eight faults therefore cannot tell whether the conditions protect anything. This is a statement about the model at these configs, not about labkit.
- The two conditions that protect a rule at low differ from the model under exactly the fault that shows it and under no other config.
- The last row shows by example what the fault pilot's note cautions: equal state counts do not show equal steps. The variant without the binding to every run of the area has the unchanged model's counts in all nine runs and differs from it in every one.
- All fourteen variant runs the fault pilot stopped above its state limit are among the pairs that differ. The query gives no statement for them either.

## Cost

One TLC run per pair, on 11 cores, as in `docs/model/build.sh`.

| Runs                                             | Wall time                           |
|--------------------------------------------------|-------------------------------------|
| 86 query runs that end "same"                    | 6 181 s in all; 23 to 139 s per run |
| the fault pilot's variant runs of those 86 pairs | 1 883 s in all                      |
| 94 query runs that end "differs"                 | 592 s in all; 6 to 8 s per run      |

A query run that ends "same" walks the whole state space of the unchanged model and evaluates both models' steps in each state. Over all 86 pairs it took 3.3 times the fault pilot's variant runs of those pairs and 2.9 times the unchanged model's runs under the same configs. The single times are rough: ten query runs over the same 562 930 states took 42 to 139 s, and the runs compared were timed two days apart, not in alternation. The smallest ratio of a single query run to the unchanged model's run is 1.7, so the direction is not in doubt. A variant that is the same as the model has the unchanged model's state space, so its own run costs what the unchanged model's run costs. The query is therefore dearer than the run it replaces wherever it could replace one, and where it ends early the variant's run is still owed. As built, it saves no effort.

At high the query was not run. Its cost there can only be estimated from these ratios: a few times the unchanged model's run under the same fault, which took 50 to 108 minutes and 18 to 27 GB of disk in the fault pilot.

One comparison with the question written by hand, for one condition: "start, low: the registration is written", as a state condition read off the model's start step. It gave the query's answers in the two configs tried (never alone without a fault; a state found under the emptied registration field). Without a fault TLC reports 8 s for each of its two runs, about the time of the unchanged model's run, against 23 s and 28 s for the query's two runs on this condition. This is one condition and two answers. It is in line with a question written by hand being cheap and with the query being able to check it; it shows neither.

## Limits

- `low-2runs` only, one fault per path, the eight faults that happen there. Nothing at high.
- That "same" means the same reachable states rests on TLC evaluating `ENABLED` over a module loaded beside the model as written here. The three test cases check this; they do not prove it.
- The query checks that the model's initial state is one of the variant's, not the reverse. None of the twenty replacements touches the initial condition; a variant that widened it would be called "same" wrongly.
- TLC counts states by the config's view, as in every run of the model, so each invariant is checked on one state per group the view joins. The view leaves out one variable, the copy of the last commit, which no step and no rule reads in the model or in a variant.
- A config's replacement of a definition is recognised in one written form (`NAME <- NAME` alone on a line), the form of the one replacement in the nine configs. Another form would be neither carried into the variant nor refused.
- The rules compared are those the config names: the fourteen rules and, under a fault, the two properties on standing faults. The two properties on false holds were not compared.
- The query stops at the first differing state. It does not count such states and does not say which step differs beyond the trace of that one state.

## Where the data is

Query runner, evaluation, the table of all 180 pairs, the control runs, the ten answers from before the repair and every TLC log are kept outside this repo, with the lab's internal evidence (`2026-12-07-model-query-pilot/`).
