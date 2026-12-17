# One steps() function with named steps, tried on four synthetic cases

Status: second simulation for `docs/design/path/PLAN.md`, section "Klare Ordnung ohne feste Dateien", 2026-12-16. Nothing in labkit was built or changed. The first simulation is `2026-12-16-area-code-simulation.md`.

## Question

Each area wires its steps in one function `steps(cfg, recorder)` with a fixed vocabulary of step names (`load`, `prepare`, `ask`, `split_ids`, `fit_transformer`/`transform`, `train`, `apply`, `select`, `evaluate`); a recorder records the split by role, the ids every learning step learned from, outputs and calls; a look entry (`look.py --until <step> --run <id> --items …`) replays a recorded run without refitting. Does this help a reader who did not write the code, and does it pass three rejection criteria: inspection needs no second copy of the wiring; no step name hides learning; the machinery has an observable benefit?

## Method

Four agents each wrote one synthetic area twice, in the `steps()` layout and as a careful single script with the same recording contracts: A compute (Cohen's kappa), B fit (scikit-learn, nested cross-validation with scaler and selection), C LLM (two stages through the real stagekit 0.2.0, offline, with fixed answers), D LLM plus fit on answers from another area. Each injected 2 to 4 faults into copies of both versions, with a clean twin, and wrote each fault's symptom only. A fifth agent, which wrote none of the code, located the faults from the symptoms alone, without the answers, without diffing against the clean twin, alternating which version it searched first.

## Findings

1. **The reader located all 12 faults in both versions** and correctly found nothing in the clean twin.
2. **Inspection needed no second wiring in any case.** `look.py` calls the area's own `steps()` with a look recorder that loads what was learned and re-runs the steps assumed to be pure.
3. **The benefit comes from the recorder, not from the names.** In B, the `steps()` version warned on 3 of 3 faults, the single script on 1 of 3, with identical metrics: the recorder takes the learning ids from what a step returns and checks every fitted object passed directly as an argument against the held-out ids where it is used (provenance through a non-learning step such as `transform` was lost), while the single script's hand-written fit records stayed unchanged under the fault and claimed correct sets. The case agents say a single script using the same recorder would close most of this gap.
4. **For faults in the learning chain the layout cut the reading** (a cold read of 25 to 40 lines, led by a warning, against the whole main loop; the reader credits mainly the warnings, which the comparison scripts lacked, so this is no controlled effect of the layout); **for bugs inside one function there was no difference.**
5. **Look helped once and was fooled once.** It showed a stripped prompt text without opening code; its refit check passed a stale encoder because refitting hit the same hidden disk cache.
6. **For compute and LLM, look adds little beyond the recorded outputs** (A, C): its changed-code guard and step addressing are convenience; every fact that localised a fault was also in the single version's run folder.
7. **The record shows what a step claims, not what it reads.** Names misled three times: an `evaluate` documented as pure wrote a file; a `fit_transformer` hid a disk cache while the record showed the current learning ids; a `select` used another area's accuracy over this area's test items while recording the validation ids. A learning step called past the recorder is silently re-run in look.
8. **Friction:** every call names its step twice (`rec.learn("train", train, …)`); nothing checks that a step marked pure is pure; duplicate step names overwrite a checkpoint; any code edit, even a comment, or a labkit change blocks look on older runs; checkpoints pickled under `__main__` cannot be loaded; look must not write bytecode.

## What follows for the plan

- Keep: one `steps()` as the map of an area; the recorder interface (`split`, `step`, `learn(…, fit_on=)`, `ask`) that records learning ids from return values and checks them where used; look as replay of recorded state.
- Not needed: a fixed vocabulary enforced by checks; the names help reading but caught nothing.
- Open: how far "what a step reads" can be made visible (caches keyed by learning ids; inputs from other areas passed through `steps()`); whether look may re-run pure steps or only read recorded outputs; whether a code change that does not touch a step should block looking at old runs.

## Limits

Agents wrote, injected and judged; one reader agent, no human; synthetic data (30 to 60 items); the single scripts had the same function boundaries; reading counts are approximate, and only the version searched first gives a cold count. The case reports, symptoms, answers and the reader's table are kept in the author's internal evidence repository (`labkit-evidence`, folder `2026-12-16-steps-layout-simulation/`).
