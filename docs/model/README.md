# The state model of one area

`AreaLifecycle.tla` models one area with one protocol and one registered report, as a TLA+ specification that TLC checks. Its constant `Lane` sets the repeat cost to `"low"` or `"high"`, its constant `Type` the protocol type to `"confirmatory"` or `"exploratory"`. Each run keeps its own record (what it was started under, its status, its analysis audit), so any completed run can be adopted, and the registration is compared with the first measurement's where the type asks for it. A review or an audit counts while what it read stands: the preflight record a freeze names, the decision review and the report review each carry what they saw. Its constant `Edits` names the kinds of change a config draws. Of the last commit its guards read only three flags ([below](#the-last-commit-as-far-as-a-guard-reads-it)). The charts in `charts/` draw it at three levels of resolution, each from its own view module over the same model. How the model was built and what it found: [the pilot note](../notes/2026-11-27-statechart-pilot.md).

## The charts

| Level      | View                 | Config            | Shows                                                                                                                                                   | Arrows, low / high |
|------------|----------------------|-------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------|--------------------|
| 1 Overview | `view-1-overview.ts` | `LANE-1run`       | the phases: registering, registered, measured, audited, adopted, reported; no commit column                                                             | 9 / 9              |
| 2 Gates    | `view-2-gates.ts`    | `LANE-1run`       | the commands of one repeat cost, and what the last commit holds                                                                                         | 16 / 21            |
| 3a Detail  | `view-3a-detail.ts`  | `LANE-1run`       | as 2, with probes (high only), crashes, a repeated audit, the progress account and the handover                                                         | 29 / 42            |
| 3b Changes | `view-3b-changes.ts` | `LANE-1run-1edit` | a change of the code, an input outside the area or the registration after the adoption, and the withdrawal; everything before the adoption is one state | 19 / 19            |

What two views ask alike (is the audit current, is it settled) is in `view-common.ts`. Each chart is in `charts/LEVEL-LANE/chart.mmd`, with its `report.md`: how many model states and steps TLC reached, how many the chart draws, which steps the view hides, and which rules hold. All 14 rules and the three comparisons with the whole-snapshot model hold in every chart. The charts draw the confirmatory configs with one run. The level-3b configs draw three kinds of change (`Edits`), not all five: the chart command does not draw from more states than that.

What the levels leave out:

- Level 1 draws no probe, crash, preflight, freeze, commit or first analysis audit: each stays inside one phase.
- From level 1 on, an analysis audit run again or decided under a reviewed report leads back from "reported" to "adopted": the report review read other audit records.
- Levels 1 and 2 hide the withdrawal that lands back at "measured", which happens after the analysis audit was run again; level 3a draws it.
- Level 3b's "last commit" column has only "no adopted number" and "adopted number, reviewed": no state of the model commits a number on changed code or input.

## What the model holds

Each action is a command an author runs. Its guard is what that command checks. Where a gate numbers its stations, the guard names them as `docs/gate-stations.md` does, so each row can be compared with that page; the model leaves out the stations not named.

| Command                                       | Action in the model | Guard: stations in `docs/gate-stations.md`, or the function where no gate numbers them                                                                                                                                                                                                                                                                                                                                                         |
|-----------------------------------------------|---------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| start a measurement                           | `StartMeasurement`  | `runlog.Run.__init__` · 2. the start check, its call `start_check.freeze_gate`: an undecided preflight BLOCKER refuses; low needs the registration written and, for the first measurement, committed (`_committed_registration`); high the freeze, and the preflight record the head names saw this code and this registration (`audit_gaps.audit_record_gap`)                                                                                 |
| start a probe                                 | `StartProbe`        | `runlog.Run.__init__` · 2. the start check: refused at low, which has no separate probe stage; at high `freeze_gate` applies to a full run only, and `runs.unreportable` marks the probe                                                                                                                                                                                                                                                       |
| `protocol-fill --freeze`                      | `Freeze`            | no numbered gate: `audit_gaps.freeze_refusals` and `protocol_check.freeze_must_gaps`; in the model, registration written and the newest preflight record decided and covering this code and registration; on a frozen protocol it names a newer record. Stricter than labkit in two harmless ways: the model draws the freeze at high only, where something reads it, and not a second freeze naming the same record, which writes nothing new |
| `labkit-audit --mode preflight`               | `PreflightAudit`    | no numbered gate; in the model it runs once, and again when the code or the registration is no longer what the newest record saw                                                                                                                                                                                                                                                                                                               |
| `labkit-audit --mode analysis [--run RUN_ID]` | `AnalysisAudit`     | no numbered gate: `audit_binding.audited_run` — the answering run, or before an adoption any completed run given with `--run`; earlier undecided findings first (`audit._refuse_undecided`)                                                                                                                                                                                                                                                    |
| `labkit-audit --review`                       | `DecisionReview`    | `reviews.verdicts_on_state`: the review counts for the decision and the Conclusion as they stand                                                                                                                                                                                                                                                                                                                                               |
| `labkit-audit --report-review`                | `ReportReview`      | `report_hold.review_gap`: the review counts while its fingerprint stands (`report_review_inputs.review_pieces`): the report, the adopted run, the protocol's text, every run of the area, every audit record with its decisions                                                                                                                                                                                                                |
| `protocol-fill "Conclusion=..."`              | `EditClaim`         | no gate; drawn only where a review stands that it makes stale                                                                                                                                                                                                                                                                                                                                                                                  |
| `labkit-adopt AREA [RUN_ID]`                  | `Adopt`             | `report_check.chain_gaps` on the proposal · 1. declaration, 2. registration, 3. finalize, 4. full run, 5. analysis, 7. decisions; not 8. report                                                                                                                                                                                                                                                                                                |
| finalize, inside station 3                    | `FinalizeClean`     | `finalize.finalize_area` · 1. answering run, 2. the registration as the first measurement recorded it, 4. the run's code and the declared scopes, 6. provenance (the recorded bytes, on every repeat cost)                                                                                                                                                                                                                                     |
| `git commit`                                  | `Commit`            | no numbered gate: `report_check.hold_changed_paths` for the areas `scope_sha.areas_touched` reaches, with `scope_sha.adopted_inputs`; a declared result is held to `report_check.chain_gaps` · 1–5, 7 and 8. report; an undeclared protocol with a run only to its registered report carrying a progress account or a handover (`report_check.hold_registered_report`)                                                                         |

Not modelled: `chain_gaps` · 6. recomputation, and 0. evidence beyond what a fault action reaches ([Faults past the commands](#faults-past-the-commands)); the other stations of `finalize_area`; `preflight.preflight_area` beyond its decided audit; the promise block and the registration fields a record binds, for which the model has one registration version.

## The rules and where the workflow promises them

The fourteen INVARIANTs are the promises of `docs/workflow.md`. Except for one, they are stated on every state the commit hook lets through (`Hold`), because the commit hook is where labkit promises them: each state a commit takes, and the last commit itself. The exception, `NoMeasurementWithoutRegistration`, is stated on the working state. Every rule except `CommittedNumberFromAreaDataAsRun`, which shares the sentence of the rule above it, quotes its sentence in a comment in `AreaLifecycle.tla`. The first ten are stated only once a number is adopted.

| Rule                                     | In words                                                                                                                                                          | Where it is promised                                                                                                                                                           |
|------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `CommittedNumberFromCompletedRun`        | an adopted number comes from a completed run, any of the area's                                                                                                   | [step 7](../workflow.md#7-the-adoption); [the declared run](../protocol-run-binding.md#the-declared-run) and [the answering run](../protocol-run-binding.md#the-answering-run) |
| `CommittedNumberFromMeasurement`         | ... from a measurement, not a probe                                                                                                                               | [the introduction](../workflow.md) ("A measurement is a full run")                                                                                                             |
| `CommittedNumberFromCodeAsRun`           | ... on the code the run recorded                                                                                                                                  | [step 4](../workflow.md#4-finalize) ("A real implementation repair needs a new run")                                                                                           |
| `CommittedNumberFromDataAsRun`           | ... on the bytes of each input outside the area the run recorded                                                                                                  | [step 4](../workflow.md#4-finalize), provenance                                                                                                                                |
| `CommittedNumberFromAreaDataAsRun`       | ... and of each input inside the area                                                                                                                             | [step 4](../workflow.md#4-finalize), provenance                                                                                                                                |
| `CommittedNumberUnderItsRegistration`    | ... under the registration its type holds it to: confirmatory, the first measurement's; exploratory, the adopted run's own                                        | [the steps at a glance](../workflow.md#the-steps-at-a-glance) ("A `confirmatory` protocol is held to ...")                                                                     |
| `CommittedNumberOnCommittedRegistration` | at low, the registration stood committed when the first measurement started                                                                                       | [step 2](../workflow.md#2-the-registration), "Done / way out"                                                                                                                  |
| `CommittedNumberMeasuredFrozen`          | at high, the protocol is frozen at the commit, and the adopted run started frozen, its preflight decided, under a named record that saw its code and registration | [step 2](../workflow.md#2-the-registration) ("At `high`, additionally pass preflight ..."); `docs/chain.md`, the freeze                                                        |
| `CommittedNumberAudited`                 | an analysis audit bound to the adopted run and the current code is decided                                                                                        | [step 5](../workflow.md#5-the-analysis-audit-and-the-decisions)                                                                                                                |
| `CommittedReleasedBlockerReviewed`       | a decision that released a BLOCKER has its decision review, of the Conclusion the commit holds                                                                    | [step 6](../workflow.md#6-the-decision-review--when-a-decision-releases-a-blocker); [repair path](../workflow.md#repair-and-recovery), "Conclusion alone"                      |
| `CommittedReportNumberAdopted`           | a report's result block exists only with an adoption                                                                                                              | [step 7](../workflow.md#7-the-adoption); LAB-104 A number leaves the area only through its adoption                                                                            |
| `CommittedResultReportReviewed`          | a report with a result block has its report review, and that review read the adopted run, registration, Conclusion and audit decisions the commit holds           | [step 8](../workflow.md#8-the-report-block--the-number-outside-the-protocol) ("still owes review ...")                                                                         |
| `CommittedMeasurementHasReport`          | after any run, a probe included, the registered report has a block                                                                                                | [step 8](../workflow.md#8-the-report-block--the-number-outside-the-protocol) ("A missing registered report ...")                                                               |
| `NoMeasurementWithoutRegistration`       | no measurement starts before the registration is written                                                                                                          | [the steps at a glance](../workflow.md#the-steps-at-a-glance) ("no measurement starts while it is a placeholder")                                                              |

## The last commit, as far as a guard reads it

No guard and no rule reads a copy of the last commit. `cm` holds three flags: `regHeld`, the registration as it stands is the committed one; `changed`, a variable other than the outside data input changed since the commit; `dataChanged`, the outside data input changed since the commit. The guards ask no more of the commit: the start check whether the registration is committed, `Commit` whether anything changed at all and whether a change reaches the area. So the rules are stated on each state the hook lets through, one step before `Commit` records it, rather than on a copy of the commit.

The whole last commit is kept beside the flags as `commit`, which no step reads. The charts show it in their "Last commit" column. The full check does not count it: its configs set `VIEW checked`, which leaves `commit` out, so TLC reaches as many states as without the variable. That is sound because `commit` constrains no step: two states that differ only in it have the same successors, up to `commit`.

A value that returns to its committed one leaves `changed` set: a withdrawal sets `adopted` back to 0, the report goes from progress account to handover and back, a review flag flips back. The model then allows a commit that records the last commit again. That it refuses no commit a full copy of the commit would allow is checked by `NoCommitRefused` below.

With `commit`, the model states three comparisons with the whole-snapshot model, its earlier form, which kept the copy as `cm`, read it in its guards and stated the rules on it ([the note](../notes/2026-11-28-model-state-space.md)):

| Comparison                  | Says                                                                                           |
|-----------------------------|------------------------------------------------------------------------------------------------|
| `SameRegistrationCommitted` | the registration counts as committed exactly when the whole commit holds it                    |
| `NoCommitRefused`           | every commit the whole-snapshot model takes is one here: something differs and the hook passes |
| `HeldStateIsCommitted`      | a state the hook lets through is the last commit, or one the whole-snapshot model commits      |

Together they give: both forms reach the same working states with the same last commits, and each rule is stated on the same set of values of the working variables: the old form on each last commit, this one on each state the hook lets through. The charts check them on their four configs at every build. On the two-run configs at low they were checked once without `VIEW`, when the model was reduced; the two-run configs at high are too large for that, as the model with `commit` counted has at least as many states as the whole-snapshot model.

## Faults past the commands

Every action above is a command. The constant `Faults` adds steps an author takes past the commands, one name per fault; at most one fault happens on a path. Every config here sets `Faults = {}`, and then the model reaches the states it reached without the fault actions.

| Name in `Faults`                               | Action                        | What happens                                                                                                                                                 |
|------------------------------------------------|-------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `"head frozen by hand"`                        | `FaultHeadFrozen`             | the head is set to frozen, naming the newest preflight record or none; none is left out where the model could not tell it from a record of the current state |
| `"head result by hand"`                        | `FaultHeadResult`             | the head names a run as the result                                                                                                                           |
| `"report block by hand"`                       | `FaultReportBlock`            | the report's result block is written                                                                                                                         |
| `"registration emptied"`                       | `FaultRegistrationEmptied`    | a field of the written registration is emptied                                                                                                               |
| `"preflight record deleted"`                   | `FaultPreflightDeleted`       | the preflight record is removed                                                                                                                              |
| `"audit record deleted"`                       | `FaultAuditDeleted`           | the record of an analysis audit is removed                                                                                                                   |
| `"report deleted"`                             | `FaultReportDeleted`          | the report is removed                                                                                                                                        |
| `"run record missing"`, `"run record damaged"` | `FaultRunRecord`              | the record of a closed run is removed or no longer parses                                                                                                    |
| `"run record incompatible"`                    | `FaultRunRecordsIncompatible` | the pinned labkit version moves: the records are unchanged and no longer read                                                                                |

With the faults the commit holds three more things, as labkit does: a changed or removed record of a closed run (completed or crashed) or of an audit (`formats/evidence.py`; for an audit or preflight record also before its first commit, `formats/attempts.py`, `unstaged_losses`), and a result block without an adopted run (`checks/report_blocks.py`, `block_gaps`). The model has no restoring: a deleted record that was held once stays held.

Two properties, not among the fourteen rules, state what the commit must not let through under a fault: `HeldWithoutViolation` and `AreaCommitWithoutViolation` (no adopted number passes while a fault stands on its history that no command has rewritten). What counts as rewritten is kept in values no guard reads: `taint`, and the field `tainted` of each run record and of the first measurement's record. An adopted run whose record is not readable is a standing fault whatever these say: no command writes a record again. A fault whose result equals what the command would have written, such as a head frozen by hand over a decided record of this state, is not a standing fault. Two further properties state when the commit must and must not hold beside an unreadable record: `OutsideCommitPasses` and `UnreadableRecordHeld`. Under `"run record incompatible"` the rules are stated on commits that touch the area only (`Stated <- AreaStated` in the config): a commit outside the area passes there and takes nothing of the area.

What was checked with the faults is in the [pilot's note](../notes/2026-12-07-model-fault-pilot.md). The configs that switch a fault on are not in this repo; a config does it with `Faults = {"NAME"}`.

## The full check and its limits

`check/CONFIG.txt` holds the full check, every rule with two runs and each kind of change drawn at most once:

| Config                   | Repeat cost, type  | Kinds of change |
|--------------------------|--------------------|-----------------|
| `low-2runs`              | low, confirmatory  | all five        |
| `low-2runs-exploratory`  | low, exploratory   | all five        |
| `high-2runs`             | high, confirmatory | all five        |
| `high-2runs-exploratory` | high, exploratory  | all five        |

The five kinds are registration, code, an input outside the area, an input inside it and the Conclusion. `MaxEdits` bounds each kind on its own, so a path with several kinds of change in one area, such as a registration change and a changed input, is checked on both repeat costs.

The comparisons the model now makes are pinned at the real code by rule tests: a confirmatory run compared with the first measurement and an exploratory one with its own text (`tests/test_registration_station.py`, `test_in_confirmation_both_compare_with_the_first_measurement`, `test_in_exploration_both_compare_with_the_answering_runs_own_text`); the adopted run answers though a newer run exists (`tests/test_answering_run.py`, `test_the_adopted_run_answers_past_a_newer_name`). Weakening each guard back to the newest run makes TLC report a broken rule: the registration anchor `CommittedNumberUnderItsRegistration` (confirmatory only), the code comparison `CommittedNumberFromCodeAsRun`, the audit record `CommittedNumberAudited`.

## What it leaves out

- exploratory steps between runs and `[builds_on]`: with `Type = "exploratory"`, every registration change after a measurement counts as declared
- derived runs
- `LABKIT_UNFROZEN=1`
- several protocols or areas
- runs without the intent keys: every run reports them, so at high a completed probe can be the answering run before an adoption (the chain refuses it at station 4), and can be audited by name, which labkit refuses where the protocol registers ids
- the first measurement's check at high that the report the protocol registers is the one `HEAD` registers (`start_check._committed_registration`)
- a report review that counts again: labkit accepts an old review once the state returns to the one it read; in the model a changed input ends the review for good — stricter than labkit
- the report review's inputs the model has no variable for: the report's own text beyond its block, the runs' metrics, the review brief
- more than two runs, and the warning about eligible runs newer than the adopted one
- what an audit record is bound to beyond the run and the code: labkit also binds the promises, the registration and what the audit was shown (`audit_gaps.audit_coverage`), so a later change there makes labkit's record stale and leaves the model's covering — looser than labkit. This is sound for the rules as the model states them, and no evidence that labkit binds an audit fully: `CommittedNumberAudited` asks only for a decided record on the same code, so whether the audit covers today's registration, promises and what it was shown is checked by no rule of the model
- which run an analysis audit reads before an adoption: in the model any completed run; labkit reads the newest one that reports an intent key, and with `--run` only a run bound to the protocol that is no repeat and reports an intent key — looser than labkit
- older audit records of one run: the model keeps only the newest, and a new audit of the run replaces a decided record; labkit accepts any record that covers the state as it is now — stricter than labkit
- `--no-verify` commits and the stop hook
- rejected reviews and the report review's verdicts
- unfreezing, and editing a frozen protocol before its first run
- index and working tree as two states: the model commits every change at once, while the commit hook reads declarations and reports from the index and refuses an area whose tree differs from it

The model is not the code. A path that breaks a rule here counts as a finding only after it is replayed against the real commands. The model checks recorded inputs only; that a run records every input it reads is not shown by it.

## Reading the high lane

At the commit, the chain asks only whether the protocol is frozen *now* (station 2, `freeze_gaps`). That the measurement *ran* on a frozen protocol rests on the start check in runlog alone. Without that guard, the model reaches a committed number from a measurement started before the freeze. This is a design observation, not a replayed finding: a run record is trusted to have passed its start check. The same holds for the preflight record: that the named record saw the run's code and registration is asked at the start and at the freeze, not at the commit.

## Build it again

`just model` runs `build.sh`: it draws the eight charts and runs the four full checks. The high configs reach 65 million states each (`check/`), about 7 minutes and 4.5 GB of memory each on 11 cores on 2026-11-29; the charts took most of the 13 minutes the build took on 2026-11-28, most of it for the high level-3b chart. It needs:

- Java ≥ 11 and Node ≥ 22.18 on `PATH`;
- `TLA2TOOLS`: `tla2tools.jar` v1.7.4, sha256 `936a262061c914694dfd669a543be24573c45d5aa0ff20a8b96b23d01e050e88`;
- `STATECHART`: `pstack/skills/statechart/scripts/statechart` from a checkout of github.com/cursor/plugins (built with commit `b7b93c36`), with `CHART_STATES` in `scripts/ir.ts` raised from 500 to 2500000 — the high level-3b chart draws from 2.1 million model states, for which `build.sh` gives node a 12 GB heap (`NODE_OPTIONS` overrides it).

```sh
STATECHART=/path/to/plugins/pstack/skills/statechart/scripts/statechart \
TLA2TOOLS=/path/to/tla2tools.jar just model
```

The script refuses when an input is missing or wrong, when a chart's report lists a broken or unchecked rule, and when TLC finds an error. It writes only `charts/` and `check/`.
