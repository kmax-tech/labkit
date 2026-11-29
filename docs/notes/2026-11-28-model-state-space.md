# The state model keeps of the last commit only what a guard reads

2026-11-28. The state model in `docs/model/` kept a full copy of the last commit. That copy multiplied its reachable states, and the full check took about three hours. Now its guards and rules read three flags of the commit, and three invariants against the full copy, kept beside the flags, show that it reaches what the full-copy model reached. The model and the comparison are described in [`docs/model/README.md`](../model/README.md#the-last-commit-as-far-as-a-guard-reads-it).

## Why

After the analysis audit learnt to take a named run (`--run`), the five configs of the full check grew to 250–342 million states at high. All five kinds of change together at high had already failed earlier: TLC's states filled 24 GB of disk.

## What multiplies the states

A measurement projected the reachable states of small configs onto one variable at a time (factor = states divided by the states without that variable). Two variables drove the size: the commit copy `cm`, factor 10.7–20.6 with one run and 47–74 with two, and the analysis audit records `aud`, 2.6–3.4 and 7.2–11.3. No rule and no guard read more of the copy than the registration, the adopted run's record, the audit record of that run and a few single fields; only the comparisons of whole snapshots in `AreaTouched` and `Commit` read all of it.

## Three reductions, one taken

Three agents built one reduction each in its own worktree, on the same base:

| Reduction                                                                      | States, low with two runs and three kinds of change (before: 1 169 511) | Taken? |
|--------------------------------------------------------------------------------|-------------------------------------------------------------------------|--------|
| (a) the copy cut to the fields a rule or guard reads                           | 151 343                                                                 | no     |
| (b) no copy: three flags, the rules stated on each state the hook lets through | 39 419                                                                  | yes    |
| (c) an audit record dropped once its run can never be adopted                  | 151 078                                                                 | no     |

(b) was compared first, as decided beforehand, because it cut the most; (a) would have been compared only if (b) had failed. (c) changes which audit records the model keeps; it is not taken and stays open in `TODO.md` with two questions: a mutant run with two runs and the kinds registration, code and data was not completed, and the reduction's own mutant broke only an auxiliary invariant, none of the 14 rules.

Rejected without building: counters such as `regVer` cut to "same / changed" (estimated factor 1.0–1.35; with at most one change they already have two values), and checking each rule with only the actions that touch it (state count unchanged, 18 s against 17 s).

## The comparison

Mutant verdicts alone do not show that two models say the same. So the reduced model keeps the full copy beside the flags, as a variable `commit` that no step reads, and states three invariants on that pair (the README lists them). The full check leaves `commit` out of the states it counts (`VIEW`); the charts draw it. If the three invariants hold, both models reach the same working states with the same last commits, and each rule is stated on the same set of states. The argument:

- The commands read the commit only through `RegCommitted`; `SameRegistrationCommitted` makes it equal to the full model's.
- `NoCommitRefused`: every commit the full model takes is a commit of the reduced one, with the same next state. So every state the full model reaches, the pair reaches.
- `HeldStateIsCommitted`: a state the hook lets through is the last commit, or a state the full model commits. So a commit only the reduced model takes records the last commit again, and the pair reaches no other state. And the states on which the reduced model states its rules, those the hook lets through, are the states the full model holds as its last commit.

Checked by the main session (TLC 1.7.4, every run exit 0, all 14 rules and, where `commit` is counted, the three comparisons). The comparisons were first checked in a separate module beside the reduced model, then moved into the model itself, so that the charts keep their action names; on the configs run in both forms (the first three, and with `VIEW` the fifth and sixth) the counts are the same:

| Config                                          | Full model | Reduced model (`VIEW`) | With `commit` counted |
|-------------------------------------------------|-----------:|-----------------------:|----------------------:|
| `low-1run`                                      |        332 |                     48 |                   348 |
| `high-1run`                                     |      4 649 |                    751 |                 4 891 |
| `low-1run-1edit`                                |     13 403 |                  1 592 |                13 815 |
| `high-1run-1edit`                               |  2 059 126 |                103 151 |             2 086 998 |
| low, two runs, registration, code, outside data |  1 169 511 |                 39 419 |             1 180 055 |
| `low-2runs`                                     | 15 361 067 |                296 586 |            15 439 627 |
| `low-2runs-exploratory`                         | 18 152 349 |                339 962 |            18 232 925 |

On the first three configs the state dumps were also compared directly: the states with `commit` counted, projected onto the full model's variables (`commit` read as its `cm`), are exactly the full model's states, and projected onto the flags and working variables, exactly the reduced model's. The check of the comparison itself: each of the three invariants breaks once on a model broken on purpose — the flags forget a change of an audit record (`NoCommitRefused`), a commit marks an open registration as committed (`SameRegistrationCommitted`), the hook forgets the path through the outside data input (`HeldStateIsCommitted`). Two controls break as expected on the correct model: commits that record the last commit again exist, and so do states where `changed` is set though nothing differs.

The three guards the README weakens back to the newest run break the same rules as before, on `low-2runs` and `low-2runs-exploratory`: the registration anchor `CommittedNumberUnderItsRegistration` on the confirmatory config only, the code comparison `CommittedNumberFromCodeAsRun` and the audit record `CommittedNumberAudited` on both. The agent that built (b) reported the same verdicts as the base on 40 mutants at low with one run, and two mutants of its own that break a rule (`changed` not set by the variables that can return, `dataChanged` never set).

Not checked: the comparison on the two-run configs at high (with `commit` counted, the model has at least as many states as the full model there); the dump comparison above the third config (disk). The 14 rules on these configs are checked with `VIEW` at every build.

The build on the final state (`build.sh`, exit 0, 13 minutes on 11 cores, before about three hours): `high-2runs-protocol` 3 025 504 states, `high-2runs-exploratory-protocol` 3 034 716, `high-2runs-inputs` 4 311 190 (before 250 to 342 million), `low-2runs` 296 586, `low-2runs-exploratory` 339 962. The eight charts are byte for byte the ones of the full model; their reports count the states with `commit` and list the three comparisons as holding.

2026-11-29: with the flags, all five kinds of change at high fit in one config, so the two groups are replaced by `high-2runs` and `high-2runs-exploratory`. A path with a registration or Conclusion change and a changed input in one area at high is now checked. TLC 1.7.4, exit 0, every rule holds: 64 985 932 states (confirmatory) and 65 167 484 (exploratory), depth 34, 6.5 and 6.8 minutes, about 4.5 GB resident memory each, on 11 cores.

A subagent that had not built the reduction read the model diff and this argument twice, before and after the comparison moved into the model; it found no gap in the argument, and its four points on comments and README wording are fixed.

Scripts, configs and logs internal (labkit-evidence, `2026-11-28-model-size/`).
