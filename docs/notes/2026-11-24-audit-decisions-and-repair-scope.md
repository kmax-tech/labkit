# Audit decisions and bounded repair review — proposal

Status: proposal for the author, 2026-11-24; no implementation, contract change, audit decision, model call, or release. Revised 2026-11-29: the author decided the shape of the release with an objection (section 4); still not implemented. The three cases were replayed on today's labkit the same day (section 9). This develops the approved but unimplemented [release-policy direction](2026-11-16-audit-record-lifecycle.md#decisions-by-the-author--2026-11-16-not-implemented). It is not a way to release the current ArgMining experiments under today's rules.

The recommendation is to keep evidence and reproducibility checks strict, make each finding separately decidable, and give scientific disagreements an explicit human decision path. Start by replaying three recorded cases with fixed stand-in audit answers. Implement a contract change only after the author approves that replay and the decisions below.

## 1. Current contract and observed friction

The current [agent guide](../../labkit/docs/agent-guide.md#4-finalize-audit-and-decide) already distinguishes `implementation`, `statement`, and `undetermined`. An implementation finding alleges a departure of code, data handling, or execution from the registration. A statement finding concerns the description or claim. An undetermined finding needs a concrete diagnostic. These are an auditor's classifications, not mechanically established facts.

A `fixed` decision requires a follow-up judgement; a false-positive BLOCKER requires a second review. A changed decision or reviewed state cannot inherit unrelated approval. These safeguards remain useful. The failure mode is treating every disputed scientific reading as a confirmed implementation breach, then asking further reviewers until one agrees. A disagreement about what a sentence means need not have a diagnostic that settles it uniquely.

The examples are development observations, not an evaluation of labkit's error rate. Some loops came from genuine agent errors: wrong denominators, premature repair decisions, and stale descriptions. Some came from software limits, including whole-file checks and a repeated-history prompt exceeding its budget. The proposal must not treat all of them as unnecessary checks.

## 2. Three cases to replay before building

| Case and evidence                                                                                                                                                                                                                               | What must be separated                                                                                                                                                                           | Intended path under the proposal                                                                                                                                                                                                                                |
|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| ArgMining experiment 15: per-draw tables and answer counts included pairs that a revised classification excluded, although the main difference happened to remain unchanged.                                                                    | An actual counting error, versus an unchanged headline value.                                                                                                                                    | A hand-computed regression must fail on the faulty evaluator; repair and re-evaluate the same answers in a new recorded run; follow up on that repair. A human exception cannot make wrong counts correct.                                                      |
| Experiment 15: a scenario describes rare encephalitis with hospitalizations; the added context says increased emergency visits did not culminate in increased hospital admissions.                                                              | An individual event, an aggregate increase, and a causal reading of the context. The tested model's rejection is evidence of its behaviour, not proof that its scenario is logically impossible. | Retain both readings. The author may keep a disputed reading with an explicit limitation or change it to unclear in a declared post-hoc step; preserve the original analysis and show sensitivity. Do not label a confirmed contradiction a harmless ambiguity. |
| Experiment 12: one finding combined a supposedly missing served-instance record with unknown effective sampling. A contemporaneous commit reported the scenario-stage fingerprint before and after; effective server defaults remained unknown. | The existence and limits of a manual instance record, versus the separate sampling gap.                                                                                                          | Separate the claims in subsequent findings, retain the original finding, and evaluate each evidence gap against the result's claim. Finding one claim mistaken does not dismiss the other. A manual note is not upgraded to an automatic run record.            |

The source corpus is the retained ArgMining repository: experiment 15's audit records of 2026-11-24 19:33 and 23:04, original rating run `2026-11-24T19-21-21_4023`, revised classifications and regression tests; experiment 12's 11:28 audit and commit `a882dee`. Some audit records were uncommitted during this episode. Before executable replays, materialize the required excerpts as fixtures with source digests and clear synthetic/redacted boundaries; do not assume a live working-tree file is immutable evidence.

## 3. Decision procedure

**First, one claim per finding.** A finding states the alleged deviation, the registration or claim it affects, the supporting evidence, and what would settle or bound it. Independent faults receive separate findings. Splitting a later explanation must preserve links to the original finding; it must not edit the original auditor's text or silently drop a true component. Whether prose contains multiple scientific claims is semantic review, not a guaranteed parser check.

**Second, choose the action from the change.** Do not add another subject enum for every kind of uncertainty.

| What is established or still disputed              | Required work                                                                                                                              | What remains held                                                                                                                      |
|----------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------|
| Demonstrated code/data breach                      | Repair, a discriminating test, a recorded run and targeted follow-up. Reuse answers only when the supported unchanged-answer path applies. | Claims depending on the faulty computation.                                                                                            |
| Description is wrong but execution unchanged       | Correct the named field and obtain the existing follow-up.                                                                                 | Claims misstated by that field; no new model answers merely for a prose correction.                                                    |
| Evidence is insufficient and a check can settle it | Use the existing `undetermined` diagnostic, recording its result and scope.                                                                | Claims needing that evidence. A diagnostic result does not automatically choose a scientific interpretation.                           |
| Multiple readings remain defensible                | State the readings, their effect on inclusion and claims, the author's choice, and sensitivity where possible.                             | Clean approval remains unavailable while the audit objection stands; use only the author release (section 4) or the existing handover. |

Revising a classification after ratings were seen remains post-hoc even when the result does not change. It requires its own recorded step and input version; the earlier result is never relabelled as pre-specified. A disputed interpretation is not automatically a false positive.

## 4. Human decision with an explicitly retained objection

Decided by the author on 2026-11-29, after three rounds with Codex; not implemented. The aim is the smallest design that removes the reviewer loop without hiding an objection.

**Strict stays the default; the exception is an author release on one finding.** No global setting: a switch in a repository file could be flipped by the same agent, so it would make a change visible, which the release itself already is. A switch that refuses author releases for a whole laboratory is a small addition once a laboratory asks for it.

**The release reuses the decision `limitation`.** A `limitation` already keeps the finding among the result's limits with its reason and effect (`findings.CLOSING` does not contain it). The author release adds one thing to such a decision: who answers for the release, with its reason and the claims it affects, bound to the protocol, the result run, the decision and the final claim. A later change to any of these voids it. It goes through the existing decide command; no hand-written field, no new record type, no new command, no new finding states.

**It may also release a finding the auditor classified `implementation`.** Otherwise the disputed reading of case 2 is covered only when the auditor happened to choose `statement`. The auditor's classification, the finding's text, rejecting second reviews and both readings stay in the record.

**It takes effect only from its own commit.** Until then it is a request. A commit holds the decision history: a later version may only add entries (`decision_history.history_kept`, held by `evidence.record_changed`), so a committed release cannot be removed or rewritten without a refusal. Entries between two commits have no witness; this is why an uncommitted release releases nothing. The release and its reason must be added to the history's kept keys (today `status`, `reason`, `effect`, `until`).

**It is never counted as a confirmation.** `reviews.released_by` stays unchanged, since it also decides report claims. One shared rule decides "released with an objection"; `finalize`, adoption, the report, `report-check` and the commit hook show it on every check as its own line, apart from "every finding decided" and from a clean audit. The follow-up audit may still object; its objection is shown and kept, and it does not lift a valid author release. The report-review instruction must tell a disclosed objection from a hidden one or a deviation shown as clean, or the loop returns through the report review.

**Timing is read, not declared.** A released analysis finding was released after the results were known. For a preflight finding the release says "release of a preflight finding": the audit kind dates the finding, not the release, which may come after the run.

**The honest limit.** labkit cannot tell the author from the agent: the agent can run the command and commits under the author's name. What labkit guarantees is that a committed release is never silent and never removed unnoticed. That a demonstrated calculation error is repaired rather than released stays a duty of the author, not something the release proves. The house rule that the agent hands the command to the author, who runs it, is a rule, not a check.

Mechanical duties still hold: readable and retained records, available measurements, input/output integrity, declared changes, and a reproducible computation. Missing evidence is not manufactured by a release. Claims that the available provenance cannot support must be reduced or withheld. It must not require another model to agree with the disputed scientific reading, since that would recreate the same loop.

## 5. Bound follow-up to the repaired state

For each repair, present the original objection, current decision, changed evidence or code, regression result, and the exact affected claim. The reviewer checks this delta and the still-applicable obligations. A newly discovered fault must name new evidence or an independently checkable defect; repeating the previous disagreement does not become a new defect just because another model phrases it differently. Do not hide new faults or invalidate related obligations to meet a call budget.

One follow-up per coherent repair is the planning default, not a hard rule that suppresses discoveries. An unchanged rejected decision is not resubmitted for a more favourable draw. A continuing scientific disagreement goes to the author's documented decision path or handover. A further call needs a stated reason and user authorization, not an automatic retry-until-upheld loop.

Bind coverage to the evidence and claims actually checked. Do not restart a full analysis audit solely because an unrelated working report changed. Conversely, a change to answer reading, pair selection, or the result claim is relevant and must not inherit stale coverage. Use the existing [unchanged-answer correction workflow](../workflow.md#correcting-the-evaluation-of-unchanged-answers); do not build a second correction mechanism here.

## 6. Save work independently of result release

The [registered progress account](../workflow.md#3-measure) already permits some pre-adoption commits; improve its use before adding another checkpoint format. The remaining proposal is to allow an explicitly unreviewed work snapshot while continuing to refuse its use as an adopted result. The snapshot must display open findings and its unreviewed status; it does not satisfy audit, adoption, or report-release duties.

First reproduce an actual blocked evidence-saving case. If the current progress-account route already saves it, change guidance rather than the format. If it cannot, specify which draft/code/evidence paths the snapshot may contain, how reports identify the state, and how the gate distinguishes preservation from a released scientific claim. Never teach agents to omit findings or remove evidence to get a commit through.

History remains complete. Showing identical protocol field versions once with explicit references is a separate prompt-packaging task already in TODO. Tests can establish complete evidence and valid references; they cannot guarantee identical stochastic auditor judgements.

## 7. Bounded implementation sequence and acceptance

1. **Replay and proposed contract only:** prepare the three fixtures, map today's decisions and the intended paths, and enumerate the exact refusal or repeated work. No paid audit and no change to a live experiment.
2. **Smallest intervention first:** atomic-finding guidance and bounded follow-up evidence; use existing progress accounts and correction routes. Run fixtures with fixed reviewer answers that include disagreement and newly discovered real faults.
3. **Separate author-approved contract step:** implement the author release (section 4) and the work-snapshot change only if the replay shows they are still needed. Default strict, preserve existing review bindings, and announce any format/API change with the last compatible version. No rollout into laboratories as a side effect.

Acceptance cases:

- Wrong counts block release without an author release; a corrected evaluator and preserved original answers produce a new result with repair coverage. With an author release the number passes, shown on every check as released with an objection — the release does not prove the counts right.
- A mixed finding cannot be dismissed wholesale by evidence addressing only one component.
- A scientific disagreement retains the original objection, both readings, the author's decision, and post-hoc sensitivity; without an author release it stays held; with a committed one the report shows its open objection instead of a clean pass.
- Changed decisions or conclusions do not reuse stale confirmations. A genuinely new fault in follow-up still blocks the affected claim.
- A pending work snapshot is preservable but cannot be rendered as adopted evidence. An existing supported progress-account path is tested before any new format is added.
- Prompt deduplication preserves every required evidence version and its references without claiming unchanged model verdicts.

## 8. Author decisions still needed

1. Done 2026-11-29: the three-case replay (section 9); it authorizes no release-policy implementation.
2. Decided 2026-11-29 (section 4): no global setting; an author release on a `limitation`, also for an `implementation` finding, effective from its own commit; timing read off the audit kind. Technical prerequisites remain mandatory.
3. Decide whether existing progress accounts suffice for evidence preservation; specify a new snapshot contract only after a failing case is demonstrated.
4. Decided 2026-11-29 after the replay (section 9): adoption and `report-check` show when a second reviewer rejected an earlier version of the decision now released — visible, not forbidden. Separate claims stay guidance (section 3), no mechanism to split a finding until the case recurs. Order: that display first, then the author release (section 4), then section 5, which needs its own design first.

The proposal changes no existing audit, classification, or result. It supplies a reviewable work order; existing TODO priority and the author's subsequent decisions determine implementation.

## 9. Replay of the three cases on today's labkit — 2026-11-29

Step 1 of section 7, on the author's go of 2026-11-29. No contract change, no model call, no change to the ArgMining laboratory. The replay runs on labkit checkout `f540f05e` (0.118.0 and later commits), not on the pinned 0.115.0 the episode used.

**How.** `tests/test_release_objection_replay.py` (marked `slow`, 10 tests) replays each case on the count task in a staged lab. The auditor and the second reviewer give fixed answers through `tests/answer_audit.py`; every other step is a command an agent runs. The findings are synthetic and keep only the kind of finding, its subject and the order of decisions; no ArgMining data enters this repository. The fixed answers include rejecting reviews, a follow-up auditor who keeps the other reading, and a genuinely new fault found in a follow-up. The originals behind each case are kept with their sha256 digest, source path and commit in the internal evidence repository (`2026-11-29-release-objection-replay/SOURCES.tsv`). The counting case's finding lies in the 22:41 audit of the same commit `ea79373`, not in the 19:33 or 23:04 records named in section 2.

### Case 1: a counting fault (wrong denominator)

**What happened.** The 22:41 audit found that `evaluate_rows` took per-draw shares and their denominators over all 84 asked pairs, not over the 82 pairs of the classification it evaluated under; the kept difference was unaffected. The agent decided `fixed` with a hand-computed test that failed on the old code. It re-evaluated the same answers without a model call and had an independent recount agree on 205 keys.

**Today.**

- `limitation` is refused: "an implementation finding is no limitation" (`labkit/formats/finding_decisions.py:74`, through `subject_refusal`, `:47`).
- `false-positive` ("the mean is unchanged") holds the adoption until a second reviewer upholds it (`labkit/gates/report_decisions.py:402`). A rejecting review keeps it held (`reviews.released_by`, `labkit/formats/reviews.py:151`).
- While the BLOCKER is undecided, the commit hook refuses the commit (`labkit/gates/agent_hooks.py:491`).
- The repair route works: `fixed`, measure again, follow-up audit. A new fault that the follow-up finds holds the number again until it is decided and repaired.
- Repeated work: a follow-up verdict binds the state it saw. After a second repair, the first repair, already judged `resolved`, has to be judged again: "followed up in …, which no longer covers this state" (`labkit/formats/followup.py:429`). In the replay, one fault and the fault it uncovered took two further measurements and at least two follow-up audits, the second of which has to judge both repairs. The test's third follow-up shows why: one that judges only the second repair leaves the number held.

**Under the decided design.** Nothing changes without an author release, and that is the intent. With one, the number would pass, shown as released with an objection. The release would not make the counts right; section 4 leaves that duty with the author.

**Where today's route already suffices.** Repair, a discriminating test, and the unchanged-answer correction route (`docs/workflow.md`) cover this case; the experiment took that route. The replay used a new measurement instead of a derived run, so it does not exercise the derived-run route. Existing tests cover that route.

**Gap.** The author release does not touch the re-judging of an earlier repair after a later code change. That is section 5's subject (follow-up bound to the repaired state).

### Case 2: a disputed reading (the hospital scenario)

**What happened.** The 19:33 audit raised a BLOCKER classed `implementation`: two scenarios in which the vaccine causes hospital admissions were classified as compatible with the context sentence that admissions did not increase. The agent decided `false-positive` with a reasoned reading and a post-hoc sensitivity analysis. The follow-up audits judged the decision `unresolved` and carried the BLOCKER into the next record each time. In commit `ea79373` it appears in five analysis records (19:33, 21:34, 22:41, 23:04, and 2026-11-25 19:58). The author's post-hoc reclassification, decided `fixed` on the 23:04 record, was judged `not_assessable` by the follow-up of 2026-11-25 19:58 and carried again.

**Today.**

- `limitation` is refused, as in case 1. `--findings` offers three ways out: repair, `false-positive`, or a handover with the finding left open.
- After a rejection, a review of the same decision is refused: "another draw settles nothing" (`labkit/gates/decision_review.py:502`). An `--again` draw that upholds releases nothing; the adoption then reads "contested over 2 draws" (`labkit/formats/reviews.py:441`).
- A post-hoc change decided `fixed`, measured again, and judged `unresolved` by the follow-up: the BLOCKER is carried into the new record undecided ("carried from …#1 (unresolved)", `labkit/formats/followup.py:304`). Commit and adoption are held until it is decided again; this is the chain the experiment went through.
- **The loop door.** After a rejection, the agent rewrote the reason with nothing else changed. That owed a new review, and one upholding review released the number: the adoption passed, `report-check: all clear.`, and the protocol carries no line of the auditor's objection or the rejecting review. Only the audit record and `--findings` kept the replaced decision. Since the change decided in section 8, point 4, the protocol, the report and report-check show the earlier rejection; the test now holds that. In the replay, one rewording and two reviews sufficed; labkit sets no limit on how often a reason is reworded.

**Under the decided design.** The author could decide `limitation` on the `implementation` finding with a release. The objection would stay among the result's limits and be shown on every check as released with an objection. A follow-up audit could still object without lifting the release. This removes the need to call a defensible disagreement `false-positive`, and with it the repeated reviews and the carried chain.

**Where today's route already suffices.** The handover is an admissible end and keeps the finding open; experiment 12 ended that way. The post-hoc step with sensitivity was possible and was recorded.

**Gap.** The design adds a visible path but does not close the clean one. A reworded `false-positive` that a later reviewer upholds still yields a clean result, although a rejecting review of the same finding is on record. Whether an earlier rejection should be shown beside the release is a decision for the author.

### Case 3: a mixed finding (experiment 12)

**What happened.** The 11:28 audit combined two claims in one BLOCKER: the served instance of the scenario run was unrecorded, and its effective sampling was unknown. The agent decided `false-positive` with a reason that answered the first claim (the digest was read by hand before and after the run and named in commit `a882dee`) and conceded the second, which it had decided as a limitation on the separate sampling finding. The second reviewer rejected the decision because it answered "half of what the finding says". The author handed the experiment over without a result.

**Today.**

- A finding has one status. Decided `false-positive` on a reason that answers one claim, it is held by a rejecting review, as in the experiment. The replay fixes the reviewer's verdict, so it shows what each verdict does, not that a reviewer tells the halves apart.
- The twin: if the reviewer upholds, the whole finding closes and the adoption passes. No mechanical check sees that the reason concedes half of the finding; only the second reviewer does (agent audit).
- The honest split, one claim misread and one a limit, has no form. A decision names the whole finding, and `limitation` is refused for an `implementation` finding.

**Under the decided design.** The author release could keep the whole finding as a `limitation` whose reason names both parts. That is more honest than `false-positive`, but the claims are still not decided separately.

**Where today's route already suffices.** The reviewer caught the wholesale dismissal, and the handover kept the open question. When an auditor writes separate findings, as the 11:28 audit did for the sampling statement, each is decided on its own.

**Gap.** Separate decisions per claim exist only when the auditor writes separate findings (section 3, guidance only). That a mixed finding is not dismissed wholesale rests on the second reviewer, not on a guaranteed check.

### Acceptance cases of section 7, today

| Acceptance case                                                                 | Today (replayed)                                                                                                                                | With the author release                       |
|---------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------|-----------------------------------------------|
| Wrong counts block without an author release; the repair gets repair coverage   | met: held under `limitation` and an unreviewed or rejected `false-positive`; released after repair, new measurement and follow-up               | not built; the release would pass the number  |
| A mixed finding cannot be dismissed wholesale on one component's evidence       | not guaranteed: a rejecting reviewer holds it, an upholding one releases the whole finding                                                      | not addressed by the design                   |
| A disagreement keeps objection, readings, decision, sensitivity; held, or shown | partly: held while no reviewer upholds, and the record keeps replaced decisions; a reworded reason and one upholding review give a clean result | not built; would show the objection on checks |
| Changed decisions reuse no stale confirmation; a new fault in follow-up blocks  | met: a decision changed after a review owes a new one; a stale follow-up is judged again; a new fault holds                                     | unchanged                                     |
| A pending work snapshot is preservable but not adopted evidence                 | not replayed in this step                                                                                                                       | —                                             |
| Prompt deduplication keeps every evidence version                               | not replayed in this step                                                                                                                       | —                                             |

What the replay does not show: what a real auditor or reviewer would answer (the answers are fixed); the derived-run correction route; the report review, since the count lab registers no report; and labkit 0.115.0, the version the episode ran.

## Sources and relation to existing work

Current behaviour in sections 1–8 was checked in labkit checkout `8a00de6f`, the replay of section 9 on `f540f05e`; the ArgMining laboratory used pinned 0.115.0 during the episode. Current checkout features must not be described as available under that pin.

- [Agent guide: finalize, audit and decide](../../labkit/docs/agent-guide.md#4-finalize-audit-and-decide): subjects, decisions, follow-up and decision-review obligations.
- [Workflow: repair and recovery](../workflow.md#repair-and-recovery): correction routes and stage-specific checks.
- [Audit record lifecycle](2026-11-16-audit-record-lifecycle.md): retained evidence and the approved, unimplemented release-policy direction.
- [Analysis correction on unchanged answers](2026-11-24-analysis-correction-on-unchanged-answers.md): existing correction work, not re-opened here.
- Codex, three read-only second opinions on 2026-11-29 (not kept): the reuse of `limitation`, the dropped switch, and the commit as the point from which a release counts.
- [Keeping a decision taken back](2026-11-25-keep-decisions-taken-back.md): the parallel proposal for preserving superseded decisions; this note neither chooses its format nor changes its review digest.

Section 9 reports a synthetic replay with fixed answers; no external audit and no improvement in research validity is claimed by this document.
