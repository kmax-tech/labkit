# The state model of one area

`AreaLifecycle.tla` models one area with one protocol and one registered report, as a TLA+ specification that TLC checks. Its constant `Lane` sets the repeat cost to `"low"` or `"high"`, its constant `Type` the protocol type to `"confirmatory"` or `"exploratory"`. Each run keeps its own record (what it was started under, its status, its analysis audit), so any completed run can be adopted, and the registration is compared with the first measurement's where the type asks for it. The charts in `charts/` draw it at three levels of resolution, each from its own view module over the same model. How the model was built and what it found: [the pilot note](../notes/2026-11-27-statechart-pilot.md).

## The charts

| Level      | View                 | Config            | Shows                                                                                                                                  | Arrows, low / high |
|------------|----------------------|-------------------|----------------------------------------------------------------------------------------------------------------------------------------|--------------------|
| 1 Overview | `view-1-overview.ts` | `LANE-1run`       | the phases: registering, registered, measured, audited, adopted, reported; no commit column                                            | 8 / 8              |
| 2 Gates    | `view-2-gates.ts`    | `LANE-1run`       | the commands of one repeat cost, and what the last commit holds                                                                        | 16 / 20            |
| 3a Detail  | `view-3a-detail.ts`  | `LANE-1run`       | as 2, with probes, crashes, a repeated audit, the progress account and the handover                                                    | 34 / 41            |
| 3b Changes | `view-3b-changes.ts` | `LANE-1run-1edit` | a change of the code, an input or the registration after the adoption, and the withdrawal; everything before the adoption is one state | 24 / 24            |

What two views ask alike (is the audit current, is it settled) is in `view-common.ts`. Each chart is in `charts/LEVEL-LANE/chart.mmd`, with its `report.md`: how many model states and steps TLC reached, how many the chart draws, which steps the view hides, and which rules hold. All 14 rules hold in every chart. The charts draw the confirmatory configs with one run.

What the levels leave out:

- Level 1 draws no probe, crash, preflight, freeze, commit or first analysis audit: each stays inside one phase.
- Levels 1 and 2 hide the withdrawal that lands back at "measured", which happens after the analysis audit was run again; level 3a draws it.
- Level 3b's "last commit" column has only "no adopted number" and "adopted number, reviewed": no state of the model commits a number on changed code or input.

## What the model holds

Each action is a command an author runs. Its guard is what that command checks. Where a gate numbers its stations, the guard names them as `docs/gate-stations.md` does, so each row can be compared with that page; the model leaves out the stations not named.

| Command                      | Action in the model | Guard: stations in `docs/gate-stations.md`, or the function where no gate numbers them                                                                                                                                                                                                                                                                                 |
|------------------------------|---------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| start a measurement          | `StartMeasurement`  | `runlog.Run.__init__` · 2. the start check, its call `start_check.freeze_gate`: an undecided preflight BLOCKER refuses; low needs the committed registration, high the freeze                                                                                                                                                                                          |
| start a probe                | `StartProbe`        | `runlog.Run.__init__` · 2. the start check, where `freeze_gate` applies to a full run only; `runs.unreportable` marks the probe                                                                                                                                                                                                                                        |
| `protocol-fill --freeze`     | `Freeze`            | no numbered gate: `audit_gaps.freeze_refusals` and `protocol_check.freeze_must_gaps`; in the model, registration written and preflight audit decided                                                                                                                                                                                                                   |
| `labkit-adopt AREA [RUN_ID]` | `Adopt`             | `report_check.chain_gaps` on the proposal · 1. declaration, 2. registration, 3. finalize, 4. full run, 5. analysis, 7. decisions; not 8. report                                                                                                                                                                                                                        |
| finalize, inside station 3   | `FinalizeClean`     | `finalize.finalize_area` · 1. answering run, 2. the registration as the first measurement recorded it, 4. the run's code and the declared scopes, 6. provenance (the recorded bytes, on every repeat cost)                                                                                                                                                             |
| `git commit`                 | `Commit`            | no numbered gate: `report_check.hold_changed_paths` for the areas `scope_sha.areas_touched` reaches, with `scope_sha.adopted_inputs`; a declared result is held to `report_check.chain_gaps` · 1–5, 7 and 8. report; an undeclared protocol with a run only to its registered report carrying a progress account or a handover (`report_check.hold_registered_report`) |

Not modelled: `chain_gaps` · 0. evidence and 6. recomputation; the other stations of `finalize_area`; `preflight.preflight_area` beyond its decided audit.

## The rules and where the workflow promises them

The fourteen INVARIANTs are the promises of `docs/workflow.md`. Except for one, they are stated on the last commit, because the commit hook is where labkit promises them. The exception, `NoMeasurementWithoutRegistration`, is stated on the working state. Every rule except `CommittedNumberFromAreaDataAsRun`, which shares the sentence of the rule above it, quotes its sentence in a comment in `AreaLifecycle.tla`. The first ten are stated only once a number is adopted.

| Rule                                     | In words                                                                                                                   | Where it is promised                                                                                                                                                           |
|------------------------------------------|----------------------------------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `CommittedNumberFromCompletedRun`        | an adopted number comes from a completed run, any of the area's                                                            | [step 7](../workflow.md#7-the-adoption); [the declared run](../protocol-run-binding.md#the-declared-run) and [the answering run](../protocol-run-binding.md#the-answering-run) |
| `CommittedNumberFromMeasurement`         | ... from a measurement, not a probe                                                                                        | [the introduction](../workflow.md) ("A measurement is a full run")                                                                                                             |
| `CommittedNumberFromCodeAsRun`           | ... on the code the run recorded                                                                                           | [step 4](../workflow.md#4-finalize) ("A real implementation repair needs a new run")                                                                                           |
| `CommittedNumberFromDataAsRun`           | ... on the bytes of each input outside the area the run recorded                                                           | [step 4](../workflow.md#4-finalize), provenance                                                                                                                                |
| `CommittedNumberFromAreaDataAsRun`       | ... and of each input inside the area                                                                                      | [step 4](../workflow.md#4-finalize), provenance                                                                                                                                |
| `CommittedNumberUnderItsRegistration`    | ... under the registration its type holds it to: confirmatory, the first measurement's; exploratory, the adopted run's own | [the steps at a glance](../workflow.md#the-steps-at-a-glance) ("A `confirmatory` protocol is held to ...")                                                                     |
| `CommittedNumberOnCommittedRegistration` | at low, the registration stood committed when the first measurement started                                                | [step 2](../workflow.md#2-the-registration), "Done / way out"                                                                                                                  |
| `CommittedNumberMeasuredFrozen`          | at high, the protocol is frozen at the commit, and the adopted run started frozen with its preflight decided               | [step 2](../workflow.md#2-the-registration) ("At `high`, additionally pass preflight ...")                                                                                     |
| `CommittedNumberAudited`                 | an analysis audit bound to the adopted run and the current code is decided                                                 | [step 5](../workflow.md#5-the-analysis-audit-and-the-decisions)                                                                                                                |
| `CommittedReleasedBlockerReviewed`       | a decision that released a BLOCKER has its decision review                                                                 | [step 6](../workflow.md#6-the-decision-review--when-a-decision-releases-a-blocker)                                                                                             |
| `CommittedReportNumberAdopted`           | a report's result block exists only with an adoption                                                                       | [step 7](../workflow.md#7-the-adoption); LAB-104 A number leaves the area only through its adoption                                                                            |
| `CommittedResultReportReviewed`          | a report with a result block has its report review                                                                         | [step 8](../workflow.md#8-the-report-block--the-number-outside-the-protocol) ("still owes review ...")                                                                         |
| `CommittedMeasurementHasReport`          | after any run, a probe included, the registered report has a block                                                         | [step 8](../workflow.md#8-the-report-block--the-number-outside-the-protocol) ("A missing registered report ...")                                                               |
| `NoMeasurementWithoutRegistration`       | no measurement starts before the registration is written                                                                   | [the steps at a glance](../workflow.md#the-steps-at-a-glance) ("no measurement starts while it is a placeholder")                                                              |

`check/CONFIG.txt` holds the full check: two runs and one edit of each kind, every rule, on both repeat costs and both types (`LANE-2runs` confirmatory, `LANE-2runs-exploratory`).

The comparisons the model now makes are pinned at the real code by rule tests: a confirmatory run compared with the first measurement and an exploratory one with its own text (`tests/test_registration_station.py`, `test_in_confirmation_both_compare_with_the_first_measurement`, `test_in_exploration_both_compare_with_the_answering_runs_own_text`); the adopted run answers though a newer run exists (`tests/test_answering_run.py`, `test_the_adopted_run_answers_past_a_newer_name`). Weakening each guard back to the newest run makes TLC report a broken rule: the registration anchor `CommittedNumberUnderItsRegistration` (confirmatory only), the code comparison `CommittedNumberFromCodeAsRun`, the audit record `CommittedNumberAudited`.

## What it leaves out

- exploratory steps between runs and `[builds_on]`: with `Type = "exploratory"`, every registration change after a measurement counts as declared
- derived runs
- `LABKIT_UNFROZEN=1`
- several protocols or areas
- runs without the intent keys: every run reports them, so a completed probe can be the answering run before an adoption (the chain refuses it at station 4)
- more than two runs, and the warning about eligible runs newer than the adopted one
- what an audit record is bound to beyond the run and the code: labkit also binds the promises, the registration and what the audit was shown (`audit_gaps.audit_coverage`), so a later change there makes labkit's record stale and leaves the model's covering — looser than labkit
- older audit records of one run: the model keeps only the newest, and a new audit of the run replaces a decided record; labkit accepts any record that covers the state as it is now — stricter than labkit
- `--no-verify` commits and the stop hook
- rejected reviews and the report review's verdicts
- unfreezing, and editing a frozen protocol before its first run

The model is not the code. A path that breaks a rule here counts as a finding only after it is replayed against the real commands. The model checks recorded inputs only; that a run records every input it reads is not shown by it.

## Reading the high lane

At the commit, the chain asks only whether the protocol is frozen *now* (station 2, `freeze_gaps`). That the measurement *ran* on a frozen protocol rests on the start check in runlog alone. Without that guard, the model reaches a committed number from a measurement started before the freeze. This is a design observation, not a replayed finding: a run record is trusted to have passed its start check.

## Build it again

`just model` runs `build.sh`: it draws the eight charts and runs the four full checks: 136 million states for each high config, about 30 minutes in all with TLC on 8 workers. It needs:

- Java ≥ 11 and Node ≥ 22.18 on `PATH`;
- `TLA2TOOLS`: `tla2tools.jar` v1.7.4, sha256 `936a262061c914694dfd669a543be24573c45d5aa0ff20a8b96b23d01e050e88`;
- `STATECHART`: `pstack/skills/statechart/scripts/statechart` from a checkout of github.com/cursor/plugins (built with commit `b7b93c36`), with `CHART_STATES` in `scripts/ir.ts` raised from 500 to 2000000 — the level-3b charts draw from 1.1 million model states.

```sh
STATECHART=/path/to/plugins/pstack/skills/statechart/scripts/statechart \
TLA2TOOLS=/path/to/tla2tools.jar just model
```

The script refuses when an input is missing or wrong, when a chart's report lists a broken or unchecked rule, and when TLC finds an error. It writes only `charts/` and `check/`.
