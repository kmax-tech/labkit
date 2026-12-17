# The code of an area, tried on four synthetic cases

Status: simulation for `docs/design/path/PLAN.md`, section "Durchspielen an Fällen", 2026-12-16. Nothing in labkit was built or changed.

## Question

The author proposed a fixed module layout for an experiment area: `load`, `prepare`, `predict`, `evaluate` and `run` as separate files, data classes between them, a `main` entry per module for a debugger, a config for machines beside a protocol for people, building blocks (compute, load model, fit, LLM), and a look mode that records nothing and stops on a cache miss. Does this layout help a person understand a run and find a fault, and where is it only scaffolding?

## Method

Four agents each wrote one synthetic area in the proposed layout, in a scratch folder, with a stub of labkit's recording:

| Case | Blocks    | Area                                                                                 |
|------|-----------|--------------------------------------------------------------------------------------|
| A    | compute   | Cohen's kappa of two annotators, 40 items                                            |
| B    | fit       | logistic regression and random forest (scikit-learn), 48 items, train/val/test split |
| C    | LLM       | 30 arguments, two prompt files, two stub models, three repeats, answer cache         |
| D    | LLM + fit | stub LLM answers from another area become features for a classifier                  |

Each agent injected one realistic fault and played the same five scenarios: find a wrong number; answer an audit question; change shared code; look at a module on a few items; take data from another area. A fifth agent, which wrote none of the cases, compared the four reports and spot-checked one decisive claim per case against the code. The main session checked three of those claims again (B's role-carrying split, C's call report, D's recorded fit sets).

## Findings

1. **In these cases, separate files gave no shorter path to the fault.** A simulated reader reached each injected fault in about as many steps as in one script of the same code, while the layout doubled or nearly tripled the line count (A: 225 lines in 5 files against 81 in one script; C: 416 against 188 to 223). The readers were the authoring agents, the paths were counted, not timed, and the one-script versions were generated from the modules; this shows no shorter navigation, not that modules give a human reader no benefit.
2. **What found faults was the record, not the files.** Three properties settled every audit question:
   - a pure `evaluate(rows) -> metrics` that can be run again on recorded rows and tested on a few rows in memory (all four cases);
   - one place that writes the run's outputs (all four);
   - ids in the record: the split's parts with their role (B), the ids every learner was fitted on (D), the key of the model call behind every answer (C).
3. **Two leaks became guaranteed checks.** In B, a split whose parts carry their role and refuse overlap, and a fit function that refuses the test part, made both injected leaks raise before training. In D, recording the ids each learner was fitted on (`fit_on`) let a one-line check on the record show the overlap with the test items (40 fitted, 12 of them test) without reading code.
4. **"Were the repeats separate calls?" can be answered from records, but C's report does not yet do it.** C's generic report (about 50 lines) reads the run's call log and the origin run's log. Codex found on 2026-12-16 that it also returns zero findings on an empty log and never reads the evaluated rows: a guarantee needs a check that every expected call is in the log and a link from each evaluated row through its answer to its call. It also needs the origin run's folder.
5. **Recurring friction:**
   - The config's schema was copied into a hand-written data class, and in every case at least one config key was read by no code or overridden by a hard-coded value.
   - The per-module `main` entries were 16 to 19 % of the code and repeated the wiring.
   - `--sample N` changed the computation (degenerate kappa, a flipped model choice, an empty test set).
   - `prepare` was near-empty for LLM work and, in D, invited the fault: fitting the feature encoder before the split.
   - `predict` meant two things (an LLM call, a classifier's prediction).
6. **Look mode:** good for debugging a parser or a metric on stored answers (C). It bounds nothing where there is no cache (A computes the full number unrecorded), served a stale fitted model (B), refits instead of showing the recorded model (D), and cannot iterate on a prompt, since any prompt edit misses every cache entry (C).
7. **Data from another area:** the data sheets lacked the facts that mattered most: whether labels were made independently (A), which item ids upstream used to decide anything (B, D), whether a model judges its own output (C), and which run made the calls behind cached answers (D). In D, a prompt variant was written after reading the other area's accuracies over all items, including this area's later test items: a leak across areas through history.

## Proposals that follow

For an area's code:

1. The module layout is a template, not a requirement. Core for every area: `run.py` with the loading, a pure importable `evaluate` and the single writer; split into files above about 200 lines or when a block adds a stage. Fit brings `fit.py` with `train` and `apply`; LLM brings `ask.py` with the calls and a pure `parse`, or a stagekit adapter.
2. No hand-written config class; labkit interprets the criterion itself.
3. One generic look entry (`labkit look <area> --until <step> --items …`) instead of a `main` per module; `--items` reuses the recorded split and model instead of cutting a new sample.

For labkit, ranked by exact checking per added complexity:

1. **Fit-set contract.** The split is recorded by role before anything is trained; every learner, selections included, records the ids it learned from; labkit checks that none overlaps the test ids. It guarantees only the declared sets: whether a function honours its `fit_on` is that function's test.
2. **labkit owns the criterion:** metric, comparison and threshold from the config, `criterion_met` computed from `metrics.json`.
3. **A generic report on model calls:** separate calls per repeat, origin of every cache hit.
4. **Use what today's cache already records.** labkit's cache already puts a version into every key and records the origin run of every hit (`labkit/run/llm_cache.py`); what is missing is a readable summary per run, the link from evaluated rows to calls, and a cache-miss message naming the item and the prompt file.
5. **A data sheet in three tiers** (recorded by labkit, computed by the area, stated by the author), with a recorded field "items judged against gold, by which step".

## Conflicts with decisions in the plan

These are the author's to decide; each side's cost is in `docs/design/path/PLAN.md`.

1. Look mode never changes anything, against a scratch mode for prompt iteration.
2. Look mode is unrecorded, against counting variants: compute and fit variants tried in look mode go uncounted.
3. "The new area's audit checks only the use", against leaks that sit upstream or run through history.
4. "Only `run` writes", against the answer cache, which writes from inside the call path.

## Limits

Each area was written and judged by the same agent; the comparison agent re-ran nothing. The data are synthetic (30 to 48 items, stub models, stub recording), so one item moves a macro-F1 by about 0.2. The one-script comparisons were generated from the modules and are tidier than a script grown by hand, which favours the one script. stagekit did not run. No human reader took part: the simulation shows where the layout creates friction, not whether people understand a run faster with it.

The brief and the four case reports are kept in the author's internal evidence repository (`labkit-evidence`, folder `2026-12-16-area-code-simulation/`); the synthetic area code was not kept.
