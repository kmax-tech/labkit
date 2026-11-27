# The state model of one area

`AreaLifecycle.tla` models one area with one protocol and one registered report, as a TLA+ specification that TLC checks. Its constant `Lane` sets the repeat cost to `"low"` or `"high"`. The charts in `charts/` draw it at three levels of resolution, each from its own view module over the same model. How the model was built and what it found: [the pilot note](../notes/2026-11-27-statechart-pilot.md).

## The charts

| Level      | View                 | Config            | Shows                                                                                                                                  | Arrows, low / high |
|------------|----------------------|-------------------|----------------------------------------------------------------------------------------------------------------------------------------|--------------------|
| 1 Overview | `view-1-overview.ts` | `LANE-1run`       | the phases: registering, registered, measured, audited, adopted, reported; no commit column                                            | 8 / 8              |
| 2 Gates    | `view-2-gates.ts`    | `LANE-1run`       | the commands of one repeat cost, and what the last commit holds                                                                        | 16 / 20            |
| 3a Detail  | `view-3a-detail.ts`  | `LANE-1run`       | as 2, with probes, crashes, a repeated audit, the progress account and the handover                                                    | 34 / 41            |
| 3b Changes | `view-3b-changes.ts` | `LANE-1run-1edit` | a change of the code, an input or the registration after the adoption, and the withdrawal; everything before the adoption is one state | 24 / 24            |

What two views ask alike (is the audit current, is it settled) is in `view-common.ts`. Each chart is in `charts/LEVEL-LANE/chart.mmd`, with its `report.md`: how many model states and steps TLC reached, how many the chart draws, which steps the view hides, and which rules hold. All 14 rules hold in every chart.

What the levels leave out:

- Level 1 draws no probe, crash, preflight, freeze, commit or first analysis audit: each stays inside one phase.
- Levels 1 and 2 hide the withdrawal that lands back at "measured", which happens after the analysis audit was run again; level 3a draws it.
- Level 3b's "last commit" column has only "no adopted number" and "adopted number, reviewed": no state of the model commits a number on changed code or input.

## What the model holds

Each action is a command an author runs. Its guard is what that command checks, read from `docs/gate-stations.md` and the code:

| Command                    | Guard taken from                                                                                                         |
|----------------------------|--------------------------------------------------------------------------------------------------------------------------|
| start a measurement        | `start_check.freeze_gate`: an undecided preflight BLOCKER refuses; low needs the committed registration, high the freeze |
| start a probe              | nothing; `runs.unreportable` marks it                                                                                    |
| `protocol-fill --freeze`   | registration written, preflight audit decided                                                                            |
| `labkit-adopt`             | `report_check.chain_gaps` on the proposal, without the report station                                                    |
| `git commit`               | `report_check.hold_changed_paths`, for the areas `scope_sha.areas_touched` reaches, with `scope_sha.adopted_inputs`      |
| finalize, inside the chain | answering run, registration, code, and each recorded input's bytes on every repeat cost                                  |

The fourteen INVARIANTs are the promises of `docs/workflow.md`. Except for one, they are stated on the last commit, because the commit hook is where labkit promises them. The exception, `NoMeasurementWithoutRegistration`, is stated on the working state.

`check/LANE-2runs.txt` holds the full check: two runs and one edit of each kind, every rule of the config, on both repeat costs.

## What it leaves out

- exploratory steps between runs and `[builds_on]`
- derived runs
- `LABKIT_UNFROZEN=1`
- several protocols or areas
- `--no-verify` commits and the stop hook
- rejected reviews and the report review's verdicts
- unfreezing, and editing a frozen protocol before its first run

The model is not the code. A path that breaks a rule here counts as a finding only after it is replayed against the real commands. The model checks recorded inputs only; that a run records every input it reads is not shown by it.

## Reading the high lane

At the commit, the chain asks only whether the protocol is frozen *now* (station 2, `freeze_gaps`). That the measurement *ran* on a frozen protocol rests on the start check in runlog alone. Without that guard, the model reaches a committed number from a measurement started before the freeze. This is a design observation, not a replayed finding: a run record is trusted to have passed its start check.

## Build it again

`just model` runs `build.sh`: it draws the eight charts and runs the two full checks, about 7 minutes. It needs:

- Java ≥ 11 and Node ≥ 22.18 on `PATH`;
- `TLA2TOOLS`: `tla2tools.jar` v1.7.4, sha256 `936a262061c914694dfd669a543be24573c45d5aa0ff20a8b96b23d01e050e88`;
- `STATECHART`: `pstack/skills/statechart/scripts/statechart` from a checkout of github.com/cursor/plugins (built with commit `b7b93c36`), with `CHART_STATES` in `scripts/ir.ts` raised from 500 to 2000000 — the level-3b charts draw from 1.1 million model states.

```sh
STATECHART=/path/to/plugins/pstack/skills/statechart/scripts/statechart \
TLA2TOOLS=/path/to/tla2tools.jar just model
```

The script refuses when an input is missing or wrong, when a chart's report lists a broken or unchecked rule, and when TLC finds an error. It writes only `charts/` and `check/`.
