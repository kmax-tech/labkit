# The workflow: from a registered question to a kept number

Use `labkit-next <AREA>` for the current next action. This page explains when each step applies, what may change, what the command writes, and what allows progress. It describes current behaviour; proposed simplifications are in the [plan](notes/2026-11-02-workflow-simplification.md).

Commands run from the repository root with its venv active, or through `.venv/bin/<command>`. `AREA` means an experiment directory; `PROTOCOL` means its protocol file. A **measurement** is a full run, not a probe or preparation. A check being clean establishes only the conditions it checks. Exact conditions, static hints and semantic audits have different limits; see [the evidence tiers](../README.md#what-the-checks-establish).

The [executable count walkthrough](examples/count-walkthrough.sh) takes a small task through these steps. Its audit record is explicitly a stand-in, so the example needs no model call. `tests/test_workflow_example.py` checks the real commands and the resulting artifacts.

## The steps at a glance

| Step               | Purpose                                        | Main command                                           |
|--------------------|------------------------------------------------|--------------------------------------------------------|
| 0. Area            | Create the question's workspace and skeleton.  | `labkit-init exp`                                      |
| 1. Code            | Implement and test the measurement.            | `code-check AREA`                                      |
| 2. Registration    | Record and commit the scientific choices.      | `protocol-fill`, `protocol-check`                      |
| 3. Run             | Measure with recorded inputs and code.         | The area's measurement script                          |
| 4. Finalize        | Check the completed run.                       | `finalize AREA`                                        |
| 5. Analysis audit  | Review the evidence and decide findings.       | `labkit-audit AREA --mode analysis`                    |
| 6. Decision review | Check decisions that require another reviewer. | `labkit-audit AREA --review`                           |
| 7. Adoption        | Select and generate the reported result.       | `labkit-adopt AREA`                                    |
| 8. Report          | Complete the text and its required review.     | `protocol-fill --into`, `labkit-audit --report-review` |
| 9. Stop and commit | Check the delivered state.                     | Hooks; `report-check`                                  |

Code and registration may be developed together before measurement. What may change afterwards depends on the protocol's `type`, which is part of the registration: no measurement starts while it is a placeholder. A `confirmatory` protocol is held to the registration of its first measurement. An `exploratory` protocol may change its registration between runs when each change is declared as a step before the next run ([step 2](#2-the-registration)). The type itself stays as the first measurement registered it. All other later changes use the [repair path](#repair-and-recovery); they do not rewrite the evidence of earlier work. The steps below describe repeat cost `low`, with additional `high` requirements where relevant.

## 0. The area

**When:** a new question needs its own experiment area.

**Allowed changes:** choose `compute`, `fit` or `apply` by what the number asserts. Choose the repeat cost and register a report path when the task requires one. The [field contract](../README.md#run-an-experiment) determines the skeleton and obligations.

**Command and output:** `labkit-init lab <dir>` creates the lab once; `labkit-init exp <name> --repeat-cost low --kind compute` creates the area, protocol, scripts and test. Add `--report-file REPORT.md` for a required report. Use the actual kind and any model options the task needs.

**Done / way out:** the numbered area exists. `protocol-check PROTOCOL --contract` explains its requirements. If numbering conflicts, run `labkit-init numbers` and resolve the named areas.

## 1. The measurement code

**When:** the area exists and its instrument is not yet implemented.

**Allowed changes:** fill the scripts and area tests. Test the functions that produce numbers with independently checked examples. A local `apply` uses an unchanged predictor; declare its loaded artifacts as run inputs. With its seeded permuted null, the null condition registers the calibration rule (`null_band_quantile`, `null_permutations`, `null_band_seed`), not a value: each run computes its permitted deviation from its own predictions and keeps it as `quality_check_2_null_band`; `--calibrate-null` previews it.

**Command and output:** edit the code, run the area tests, then `code-check AREA`. That command reads the code and promises and writes nothing unless a bundle is requested.

**Done / way out:** correct tests pass and required structural references are present. Fix missing keys, prompt declarations or parser fixtures as named. Structural checks do not establish scientific meaning. At `high`, complete the instrument probe where the skeleton provides one before freezing. Details: [checks and their limits](chain.md).

## 2. The registration

**When:** before the first measurement; scientific choices remain open.

**Allowed changes:** fill the fields required for this kind, the `type` among them (`exploratory` or `confirmatory`). Use `protocol-check PROTOCOL --contract` for the applicable list and `protocol-fill PROTOCOL --list` for missing values. Choose the kind correctly before measuring; `labkit-init exp NAME --kind KIND --change-kind` restamps an eligible unmeasured area.

**Command and output:** `protocol-fill PROTOCOL "Question / hypothesis=…"` fills the named field and `protocol-fill PROTOCOL type=exploratory` the type; `protocol-check PROTOCOL` validates registration. Commit the protocol and relevant implementation, naming only your paths in `git add` and `git commit -- <paths>` so other staged work stays out.

**Done / way out:** at `low`, the required registration stands in the commit of the first measurement. Register a required report with `protocol-fill PROTOCOL report=REPORT.md` and commit the entry before measuring. At both repeat costs, a report registered in the first measurement's commit creates a lasting delivery duty tied to the protocol id. The target can move: `protocol-fill PROTOCOL report=OTHER.md --force` changes the file that owes the delivery. Removing the entry or deleting the protocol does not end that duty; restore a target or hand over. A report first registered after the measurement may be removed again. While registered it is checked, and removing it does not release an adopted result, an existing report or audit evidence from their checks. The setter previews the same binding check as the gates.

A valid report draft can be committed before measurement; it owes no result block yet. After measurement, save its progress account. At `high`, additionally pass preflight, decide its audit, set the matching freeze evidence and freeze the protocol. Freeze does not establish the report duty.

**Between the runs of an exploratory protocol:** the question, the data, a filter, the analysis or a criterion may change. Declare the change before the next run: `protocol-fill PROTOCOL --builds-on RUN_ID --step-id STEP --occasion observation --why "REASON"` (the occasion is `observation`, `planned` or `repair`). `RUN_ID` is the basis, a completed run of this protocol that is no repeat; the command writes `[builds_on]` and computes the changed parts from the basis run's own text and the protocol as it stands. `finalize` holds a run measured under a change no step declares; the way on is the step and a new run. Once the protocol adopts a run, it stands as that run's text; withdraw the adoption to go on exploring. A confirmatory protocol that tests what an exploration of this repository found names it before its first measurement: `protocol-fill PROTOCOL --explored-in EXPLORATION_PROTOCOL`. Details: [agent guide](../labkit/docs/agent-guide.md#choose-the-experiment-three-separate-decisions).

See [the promise format](promise-block.md#the-block) for technical fields and [the chain](chain.md) for registration binding. A missed registered criterion is a valid result; it does not justify changing the bar.

## 3. The run

**When:** the registration and the lane's start requirements hold.

**Allowed changes:** run the instrument; let runlog write its records. Do not edit a completed run's metrics or outputs to repair the experiment.

**Command and output:** run `.venv/bin/python AREA/scripts/01_measure.py`. It records the run under `runs/<run_id>/`, its inputs, code and protocol binding, outputs and completion, and updates the run index. Before the script's block runs it writes the run's start file outside that directory, `run-starts/<run_id>.json` (run id, protocol id, UTC start, run kind). Commit the relevant source, outputs and records using explicit paths, the start file among them: until a commit holds it, it exists on this machine only, and git reports the tree as changed. Only the commit secures it: a run whose directory and start file both vanish before a commit holds either leaves labkit no evidence, and nothing is seen. A run that computes from another run's output (a comparison C over measurements A and B) records that run as the input's origin; the duty is that C can still reach exactly the bytes it read. The simplest way: each measurement run that feeds a computation writes its rows to a file of its own, so a later run of the same script does not overwrite them — otherwise C is held (the bytes it read are gone) and computed anew.

**Done / way out:** the measurement completed. With a registered report and nothing adopted, `labkit-next` names the progress account next, before the audit and before any gap: `protocol-fill PROTOCOL --discuss RUN_ID --why "WHAT WAS MEASURED, WHAT IS STILL OPEN" --into REPORT.md`. It saves the state and releases nothing; the next call names the remaining gap as before. A start refusal names the missing prerequisite before creating the run. A failed execution uses the repair path. For long commands use [detached execution and waiting](architecture.md#long-running-commands). Run-record details: [protocol/run binding](protocol-run-binding.md).

## 4. finalize

**When:** a completed run answers the protocol.

**Allowed changes:** none through this command; it only reads evidence.

**Command and output:** `finalize AREA` checks the selected answering run, registration, code, provenance (each data input the run recorded against the bytes it recorded; at repeat cost low also that every input is recorded and that git tracks it or an ignore rule keeps it out), input origins (each input that names an origin run is still that run's registered output), outputs, promises, area tests and audit evidence. It prints findings and writes no result declaration.

**Done / way out:** no blocker remains. This permits the next checks; it does not release a result. A real implementation repair needs a new run and affected follow-up checks. Restore source only for accidental changes. The [answering-run rules](protocol-run-binding.md#the-answering-run) select the run; [the chain](chain.md) lists the exact checks.

## 5. The analysis audit and the decisions

**When:** a completed run needs analysis review, or a decided correction needs follow-up. Both repeat costs require analysis review before release. A hold awaiting that follow-up is resolved through this step.

**Allowed changes:** record decisions on findings through the decision tool. Keep the original findings. A corrected setup description needs the exact field named in the finding, a `fixed` decision and the follow-up audit's `resolved` for this state. A fresh audit alone does not release it. A run measured again under the corrected field, after a code repair, is released only by a follow-up on that run whose `resolved` judges the correction again; the verdict on the earlier run does not carry over. Follow the repair path for changed code or scientific choices.

**Command and output:** `labkit-audit AREA --mode analysis` calls the auditor and writes its bound record under `audits/`. It audits the answering run: the adopted run, and before an adoption the newest completed run of the protocol that reports an intent key ([the answering run](protocol-run-binding.md#the-answering-run)). To audit an older run before adopting it, name it: `labkit-audit AREA --mode analysis --run RUN_ID`. The run must be one an adoption could take (completed, bound to this protocol, no repeat, reporting an intent key where the protocol registers ids); any other, and any run beside an adopted one, is refused before the call. Use `labkit-audit AREA --findings` to inspect it without a model call, then `labkit-audit AREA --decide N STATUS --why "REASON" --record FILE` for each decision.

**What the auditor reads:** the protocol, the area's `scripts/*.py` and `analysis/*.py`, the files the promises declare as `scope` and the repo modules these import directly, in full; deeper modules as an index. A data, output, prompt template or configuration file the audit must check — a classification a repair rests on, an output file — is shown only when the protocol declares it in an `[[evidence_file]]` table (`path` relative to the protocol, `sha256` of its bytes), written by `protocol-fill PROTOCOL --evidence-file PATH`, which refuses what the audit would refuse; a changed file's new digest only with `--replace-evidence-file`. It then appears in full under `===== EVIDENCE FILE: <path> (sha256 <hex>) =====`. The audit refuses before the call when a declared file leads out of the repository through a symlink (a link to another area's data inside it is read), is missing, unreadable, changed since its declaration, not UTF-8 text, over 200 000 bytes, or when all declared files together exceed 400 000 bytes. The stamp covers each declared file, so a record stops covering the area once one changes. The declaration is not part of the registration.

**Done / way out:** required decisions and follow-up evidence cover the current state. `fixed` records a repair decision, not proof that the old run is corrected. Earlier undecided BLOCKERs must be decided before the next analysis audit. A limitation must state what claims remain supported or which promises cannot be assessed. See [audit and follow-up contracts](chain.md) and [decision guidance](../labkit/docs/agent-guide.md#4-finalize-audit-and-decide).

## 6. The decision review — when a decision releases a BLOCKER

**When:** a BLOCKER was decided `limitation` with `stands`, decided `false-positive`, or, on the Conclusion, decided `fixed`; or another decision falls under the existing review rules. These include closing a previously unconfirmed decision and dismissing a carried finding.

**Allowed changes:** correct the Conclusion, decision or supporting evidence as required. Changing the reviewed claim or decision makes its review stale.

**Command and output:** write the Conclusion through `protocol-fill`, then run `labkit-audit AREA --review [--record FILE]`. It writes the second reviewer's verdicts under `audits/`.

**Done / way out:** required decisions are upheld. On `rejected`, change the claim, decision or faulty work; on `insufficient`, add the missing evidence to the decision's reason (`--decide` again) or the Conclusion, then review again. Repeated draws do not erase a rejection. Details and exceptional cases: [decision review in the chain](chain.md). An accepted WARNING with `stands` does not carry the general BLOCKER review duty.

## 7. The adoption

**When:** the run and decisions meet the release requirements.

**Allowed changes:** write the author's Conclusion; generate the numerical result and limitations from their sources through the tools.

**Command and output:** `labkit-adopt AREA [RUN_ID]` adopts the result, writes the registered report block — where the run's progress account stood, which it replaces — and checks the chain. For the protocol alone, `protocol-fill PROTOCOL --from-run RUN_ID` writes `[result]`, Recorded results, limitations and the Runs entry; a failed adoption check restores that protocol edit. The check includes the analysis audit of the run named; where none covers it, the blocker names the audit of that run, `--run RUN_ID` (step 5). This check is an early one: it refuses an adoption before it is written. The gate at the commit runs the chain again (step 9), and what holds for a committed number rests on that run.

**Done / way out:** the result is adopted and generated blocks agree with its sources. A registered report still needs its final text and review (step 8). If a later stage of `labkit-adopt` fails, read which earlier writes remain and resume after fixing the named issue. To repair an adopted result, withdraw first. See [the declared run](protocol-run-binding.md#the-declared-run).

## 8. The report block — the number outside the protocol

**When:** the result has been adopted, or the report discusses a run without adopting it.

**Allowed changes:** edit the report's prose. Use tools for generated blocks and values. Store measured quantities in the run rather than retyping them.

**Command and output:** `protocol-fill PROTOCOL --into REPORT.md` writes or updates that protocol's result block: the registered question (`Question:`), the Conclusion (`Answer:`), the Recorded results line, the Limitation lines and any earlier-rejection line, each as the protocol renders them; it refuses while the question or the Conclusion is not written. For a run only discussed, use `protocol-fill PROTOCOL --discuss RUN_ID --why "REASON" --into REPORT.md`. Then `labkit-audit AREA --report-review REPORT.md` writes the required semantic review for the final state. A claim it names holds that state: change the report or the source it goes against and review again — or, when the reviewer misread, decide the claim (`--report-review REPORT.md --decide N false-positive --why "REASON"`) and have a second reviewer confirm the decision (`--review --record <report review file>`).

**Done / way out:** generated blocks match their sources and any required review names no unsupported claim. A registered report takes its final form with a result block, a handover block or — for a measurement protocol whose runs an adopted analysis of the same area reads — a reported-through block (`protocol-fill PROTOCOL --reported-through RUN_ID --into REPORT.md`; it shows no number, decides no finding), and still owes review of its final text. Before the adoption, a discussion of the run the gates hold the protocol to is its progress account: the commit takes it without a review; it releases no result. Any other discussion, and a discussion in a report the head does not register, owes review under the applicable report rules. Correct the text or evidence and review the changed state. Do not redraw an unchanged claimed state until it passes. A missing registered report after measurement holds the stop.

The block guarantees exact rendering of bound values, not the meaning of prose beside it. Numbers outside blocks are static hints. Exact report, review, citation and file rules are in [the chain](chain.md).

## 9. The gate — at the stop and the commit

**When:** the agent ends its turn or commits changed work.

**Allowed changes:** none by the checks themselves. Fix the named issue through the appropriate command or repair path.

**Command and output:** hooks check automatically; `report-check AREA` runs the result gate explicitly. `report-check --if-reported [--staged] PATH...` checks affected delivered work. The stop reads the working tree; the commit reads staged evidence. These checks print findings and do not write approval.

**Done / way out:** the applicable checks have no blocker. A registered report carrying only the progress account passes the commit and the stop — an honest interim state; `labkit-next` names the audit and the adoption or the handover. The release requirements are unchanged. A clean commit check alone does not mean every scientific claim was assessed. If work must end without a result, record a handover through the commands below. Selection and enforcement: [run and hook enforcement](architecture.md#run-and-hook-enforcement).

## Repair and recovery

1. Inspect `labkit-next AREA` and `labkit-audit AREA --findings`. Their messages name the held evidence, allowed action and next command.
2. If repairing an adopted result, use `protocol-fill PROTOCOL --withdraw --why "REASON" --into REPORT.md` for the affected report. This withdraws the result and generated blocks; it does not restore source or delete the old run and audits.
3. Choose the repair that matches the change:
   - **Evaluation of unchanged answers:** the answers stand and only the code that computes the number from them was wrong — re-evaluate them in a derived run that declares its answer reading, with no model call ([below](#correcting-the-evaluation-of-unchanged-answers)).
   - **Implementation:** repair code and tests, record the decision, repeat
     the affected measurement, then finalize and obtain the required
     follow-up audit and reviews. Adopt the new result.
   - **Setup description of the same run:** correct the named field and
     decide its finding `fixed`. Obtain an explicit `resolved` on that
     finding in a follow-up audit of the current state; no new measurement
     is needed for this correction. A fresh audit without that verdict
     does not suffice, even for a WARNING. Whether it describes the same
     experiment is the auditor's judgement; see the [correction contract](notes/2026-11-02-registered-field-repair.md).
   - **Conclusion alone:** update the claim; this alone needs no new
     measurement or analysis audit. Required decision and report reviews
     still apply. A BLOCKER on the Conclusion decided `fixed` is released
     by the decision review of the claim as it stands (`labkit-audit AREA
     --review --record FILE`), not by a follow-up audit, which is not
     shown a rewritten claim.
4. In a confirmatory protocol, a changed registered scientific choice needs an explicit new registration with the departure and earlier results retained. In an exploratory protocol it needs a declared step and a new run ([step 2](#2-the-registration)). A changed `type` is held in either direction: put it back, or register a protocol of the other type. An accidental edit needs restoration from the named source, not a changed scientific explanation. Do not clear holds by deleting evidence or resetting the repository.

To end without a result, use `protocol-fill PROTOCOL --handover --why "REASON" --tried "WHAT WAS TRIED" --into REPORT.md`. It records the remaining state and writes its handover block. Stage the related protocol, report and evidence together. A handover does not approve a result or let new audits ignore lost evidence. Other citations may still need correction.

For failed audit calls and missing evidence, follow the specific recovery commands from `--findings`; an execution failure is not an audit verdict. The [handover recovery contract](notes/2026-10-27-handover-recovery.md) explains retained losses, open findings and when an acknowledgement expires. Detailed command options are in the [command reference](../README.md#command-reference) and [agent guide](../labkit/docs/agent-guide.md#when-you-are-stuck--both-repeat-costs).

### Correcting the evaluation of unchanged answers

Three repairs look alike and are not:

- **Reproducing an old result** with the code it ran: check out the run's commit and run its pinned labkit; nothing new is recorded.
- **Correcting the evaluation of unchanged answers:** a new run is recorded, but it asks no model: every call through `labkit.run.llm` is refused while it is open (a model reached by another client is not seen). It is a derived run (`derived_from`) that re-reads its parent's answer file and declares the module that reads an answer (`answer_reading`).
- **New answers:** a changed prompt, a changed rule that reads an answer, another model or other inputs change what was measured. That is a new measurement (`labkit-next` names it); a derived run cannot carry it.

A derived run without the declaration has its parent's whole script compared with what the parent ran: any fix in that script after the parent ran holds it, as before. With the declaration the parent is compared only in the declared module and the repo-local modules it imports.

**Prerequisites.** The parent is a completed measurement, no repeat. Its answer file is registered (`r.output`) and unchanged. The rule that reads an answer lives in a module of its own, which the measuring script imports, and neither it nor what it imports changed since the parent ran — a constant in it included. The prompts field of the protocol is as the parent's text held it. Only the evaluation changed.

**Commands.**

1. Repair the evaluation and its test; commit. In an exploratory protocol declare the step on the parent, naming the finding it repairs: `protocol-fill PROTOCOL --builds-on PARENT --step-id STEP --occasion repair --why "REASON"`. Decide the finding `fixed` (`labkit-audit AREA --decide N fixed --why "REASON"`).
2. Start the derived run from the measuring script: `runlog.run(..., run_kind="measurement", protocol=PROTOCOL.name, derived_from=PARENT, answer_reading=MODULE)`, reading the parent's answer file and registering it with `r.output(OUT)`. The start refuses a declaration without `derived_from`, a module outside the repository, and one the script does not import. While the run is open, every call through `labkit.run.llm` raises `CallRefused` before anything is sent, in every thread, as for every derived run; a model reached by another client is not seen. The run writes `runs/<run_id>/answer-reading.json` beside its record. Commit the run.
3. `finalize AREA`. Station 4 notes `<run> declares its answer reading MODULE: the code of PARENT is compared in that module and the modules it imports, not in its whole script`, and holds the prompts field and the answer file to the parent's.
4. `labkit-audit AREA --mode analysis` on the derived run; decide its findings. Whether all of the answer reading lies in the declared module is the auditor's judgement, not a mechanical check: reading code elsewhere in the script, loaded another way or depending on a value outside the module is not compared.
5. Write the Conclusion and adopt: `labkit-adopt AREA RUN`. The Recorded results line ends `re-reads the answers of run PARENT (commit …) with the code of commit …, its answer reading MODULE as PARENT ran it, step STEP (repair); changed against PARENT: KEY was → now, …` (`no number changed` when none moved).
6. `02_analyze.py --check` recomputes the run from the parent's rows with the code the derived run ran; `report-check AREA` holds the chain.

**Failure cases**, each a blocker at finalize and so at report-check, which runs it; the area's `--check` holds the code cases (the first, second and fifth row and the two on `answer-reading.json`) the same way:

| What happened                                                        | What is held                                                                               | Way out                                                                                      |
|----------------------------------------------------------------------|--------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------|
| no declaration                                                       | the parent's script and helpers whole: `… changed since PARENT ran it`                     | measure anew, restore an edit that was not meant, or a derived run that declares the reading |
| the declared module, a constant in it or a module it imports changed | `MODULE changed since PARENT ran`                                                          | measure anew                                                                                 |
| the prompts field differs from the parent's text                     | `the prompts field differs from the text PARENT was measured under`                        | measure anew                                                                                 |
| the answer file has other bytes than the parent registered           | `the answers changed after PARENT ran`                                                     | restore the file, or measure anew                                                            |
| the script no longer imports the declared module                     | `… no longer imports it, so it is not what reads the answers`                              | measure anew                                                                                 |
| `answer-reading.json` deleted                                        | the run counts as undeclared: the parent's script is compared whole — never a weaker check | restore the file from git                                                                    |
| `answer-reading.json` does not read                                  | a blocker naming the file, and the parent compared whole                                   | restore the file from git                                                                    |
| a labkit before this release reads the run                           | it does not know the file and compares the parent's script whole                           | raise the pin                                                                                |

## The questions a reader should be able to answer

- **Which run supplies this number?** The protocol's declared result must be its [answering run](protocol-run-binding.md#the-answering-run).
- **Which decision still needs review?** Follow the finding's printed command; the [chain](chain.md) states the review rules.
- **What does `--from-run` change?** The protocol only. `labkit-adopt` additionally writes the registered report block and checks the chain.
- **What remains scientific judgement?** Whether the method and claim are justified. Matching records and generated values establish narrower facts.
