# The statechart pilot: one area's lifecycle as a checked model

2026-11-27. This note records how the state model in `docs/model/` was built, what it found and how it was checked against weakened guards. The model, its charts and how to build them again are in [`docs/model/README.md`](../model/README.md). The two gaps it found and their repair are in [their own note](2026-11-27-adopted-input-gaps.md).

The pilot tried the `/statechart` skill of pstack (github.com/cursor/plugins, `pstack/skills/statechart`, commit `b7b93c36`). The skill checks a TLA+ model with TLC and draws it as a Mermaid statechart. The evidence below is kept in [`2026-11-27-statechart-pilot/`](2026-11-27-statechart-pilot/).

## Before the repair

Each data rule states the requirement at every repeat cost: an adopted number stays bound to the inputs it was measured on. The protection was a separate matter. finalize's byte comparison (provenance) ran at low only, and the model kept that guard as the code then had it.

| Config                                       | Rule or rules                      | States     | Result                                  |
|----------------------------------------------|------------------------------------|------------|-----------------------------------------|
| low, 1 run, no edits                         | all 14                             | 743        | hold                                    |
| high, 1 run, no edits                        | all 14                             | 4 649      | hold                                    |
| low, 2 runs, 1 edit each (`low-2runs.cfg`)   | `CommittedNumberFromDataAsRun`     | —          | breaks (`out-before/low-bug/`)          |
| low, 2 runs, 1 edit each                     | `CommittedNumberFromAreaDataAsRun` | 3 050 849  | holds (`tlc-area-low.log`)              |
| low, 2 runs, 1 edit each                     | the other 12                       | 3 050 849  | hold (`tlc-rest-low.log`)               |
| high, 2 runs, 1 edit each (`high-2runs.cfg`) | `CommittedNumberFromDataAsRun`     | —          | breaks (`out-before/high-bug/`)         |
| high, 2 runs, 1 edit each                    | `CommittedNumberFromAreaDataAsRun` | —          | breaks (`out-before/tlc-area-high.log`) |
| high, 2 runs, 1 edit each                    | the other 12                       | 28 232 777 | hold (`tlc-rest-high.log`)              |

Both broken rules were replayed against the real commands before anything changed; the replays and the repair are in [the gaps note](2026-11-27-adopted-input-gaps.md). The throwaway test and its log are kept outside this repo, in `labkit-evidence/2026-11-27-statechart-replay/`.

## After the repair

The author approved both changes on 2026-11-27. With the two guards in the model, all 14 rules hold on both lanes: 3 035 489 states at low and 27 752 137 at high (`out-after/`). The guards are:

- finalize compares each recorded input's bytes on every repeat cost (`file_record_check.recorded_bytes_findings`);
- the stop and the commit reach an area through the inputs its adopted run recorded (`scope_sha.adopted_inputs`).

Both replays are scenario tests: `Count.test_06_…` and `Estimator._a_changed_input_holds_the_adopted_number` in `tests/test_end_to_end.py`. Both fail on the code before the change.

## Mutation check

Four guards were weakened in the model, and TLC reported a broken rule each time:

| Guard weakened                             | Rule TLC reported broken                                                      |
|--------------------------------------------|-------------------------------------------------------------------------------|
| finalize's code comparison                 | `CommittedNumberFromCodeAsRun`                                                |
| the hold of a missing report               | `CommittedMeasurementHasReport`                                               |
| the freeze at a measurement's start (high) | `NoMeasurementWithoutRegistration`, and alone `CommittedNumberMeasuredFrozen` |
| the full-run station of the chain          | `CommittedNumberFromMeasurement`                                              |

## Three levels of resolution

The same evening the charts were split into levels of resolution, each from its own view module over the unchanged model. One chart with every edit drew 56 arrows at low and 63 at high, 20 of them withdrawals from the adopted states to up to four targets. So level 3 is two charts: 3a draws every command without edits, 3b merges everything before the adoption into one state, so that each withdrawal is one arrow. The 3b charts draw from 140 817 model states at low and 1 121 045 at high; the command draws no chart above its `CHART_STATES` (500 as shipped, 5 000 in the pilot), so `docs/model/build.sh` asks for at least 2 000 000.

## Two simplifications removed (2026-11-28)

The model compared an adopted number with the registration its newest run was started under, and it could adopt only the newest run. labkit compares a confirmatory protocol with the registration its first measurement recorded, and `labkit-adopt AREA RUN_ID` can adopt any completed run. A second opinion on the reading of the tables proposed both corrections, the anchor first; the author approved them on 2026-11-28.

The model now keeps a record per run (start state, status, analysis audit) and a record of the first measurement, and takes the protocol type as a constant. With one run the state counts are those of before (743 at low, 4 649 at high). With two runs they grew about fivefold: 15 178 117 states at low and 136 041 121 at high for the confirmatory configs, 15 413 405 and 136 996 841 for the exploratory ones; a high config took about 13 minutes on 8 workers. All 14 rules hold on all four.

Each guard was weakened back to the newest run on the low configs, and TLC reported a broken rule each time:

| Guard weakened back                                      | Confirmatory                                 | Exploratory                     |
|----------------------------------------------------------|----------------------------------------------|---------------------------------|
| the registration compared with the run's own text        | `CommittedNumberUnderItsRegistration` breaks | holds — the comparison it makes |
| finalize's code comparison with the newest run's code    | `CommittedNumberFromCodeAsRun` breaks        | the same                        |
| the chain's analysis station with the newest run's audit | `CommittedNumberAudited` breaks              | the same                        |

The second row also shows that adopting an older run is reachable in the model.
