# labkit agent guide — the workflow in full

This guide is the reference behind the stamped `AGENTS.md`: every step, its conditions and the reason for each rule. Read the part for your current step only. `labkit-next <area>` names that step.

`labkit-next` reads the current state and runs the applicable checks, including area tests and recomputation where needed. It prints the next action but does not execute it. Exit 0 means it printed guidance, not that a result is released. Take the named action, then run `labkit-next` again; with several protocols, pass `--protocol <PROTOCOL>`.

## Writing protocols and documentation

Write for readers who know the field but have not seen this experiment or its discussions. Choose the writing approach by the passage's purpose, including within a mixed document:

- **Scientific writing:** protocols, research notes, evaluations and research claims in reports. Explain the question and the purpose of the comparison before execution details. Give each paragraph one main point and make the reasoning explicit. Define necessary terms before using them and keep their names consistent with tables and code. Distinguish planned work, observations, interpretation and limitations. State the comparison and conditions behind a finding; keep conclusions within the evidence. Remove repetition without losing the explanation needed to assess the method or result.
- **Technical writing:** README instructions, setup and usage guides, API references and operational explanations. State the task and prerequisites before the actions. Give actions in the order readers need them, with expected outputs and the relevant failure or recovery steps. In references, make behaviour, inputs, outputs and limitations easy to find. Preserve exact commands, paths, field labels and interface names. A research claim about software still needs scientific writing.

Review a protocol's research prose before its first run and again before adopting its result, when writing the Conclusion and report explanation. Review other authored documentation when drafting or revising it. First check the content and reasoning, then the structure and wording. Check the revision against the original: preserve attribution, conditions, uncertainty and technical distinctions. A missing fact or unresolved meaning needs clarification, not a more confident sentence. Keep generated result blocks, recorded evidence and registered scientific commitments intact; a prose edit is not permission to change them.

If the agent environment provides `scientific-writing` or `technical-writing` skills, read and use the relevant skill for these passes. Without them, apply the guidance above; personal files and skills are not prerequisites. Follow the project's language conventions; write field labels and machine-readable identifiers exactly as the format requires.

These are instructions for the writing agent, whether Codex, Claude or another agent. Labkit does not invoke these skills or certify prose quality. `labkit-audit <area> --mode clarity` separately checks concrete misunderstandings; it does not replace either writing pass or enforce a style.

## When a gate stops you

Run `labkit-audit <area> --findings`. Without a model call, it prints the open BLOCKERs, the evidence problems and the complete decision and handover commands. Use those commands. Do not invent flags. If it names a failed audit call, that call left no findings to decide. A superseded call needs nothing more, but recorded BLOCKERs still need their follow-up.

Hand over only when a way out needs a prerequisite that is missing (see "When you are stuck"). This holds with an audit or without one. labkit gives the mechanical next steps. You decide the cause, and whether a claim is scientifically justified.

## Deliver an external task's outputs

The run's metrics do not replace the files the task names. The answering run writes each one:

- `DELIVERABLES` in the measuring script names the path. `labkit-init exp --deliverable <path>` stamps it. Else, set it yourself.
- `DELIVERABLE_COLUMNS` names the task's columns in its order (`--deliverable-columns`). The write refuses a missing, unnamed or misplaced column.
- `deliverable_rows()` gives the rows from the kept rows and the metrics.

A result no longer holds when a gate refuses it, or when an audit BLOCKER against its code or data stays unfixed. Then remove the output file at once. Write it again from the next adopted run. Until then, keep the file away. Say in the report which you did, and why.

A protocol head can register a report (`report = "REPORT.md"`, stamped by `labkit-init exp --report-file`, or set by `protocol-fill <PROTOCOL> report=REPORT.md`). If your task asks for a report file, register and commit it before you measure. The target in the first measurement's commit creates a lasting duty to deliver a report. You may move the target with `protocol-fill <PROTOCOL> report=OTHER.md --force`; the new target owes the delivery. Removing the entry or the protocol does not end that duty. A target first entered after the measurement may be removed again. While a target is registered, the stop and the commit check its report; adopted results, existing reports and audit evidence keep their own checks even if a later target is removed. The report carries the adopted run's generated result block or the handover block, or the progress account described below while nothing is adopted. A number without its run id or a typed run id releases nothing. Other notes owe nothing.

Write the progress account right after the measurement, before the audit: `labkit-next` names `protocol-fill <PROTOCOL> --discuss <run_id> --why "<what was measured, what is still open>" --into REPORT.md`. While nothing is adopted, the commit and the stop take that account as an honest interim state; it releases no result and owes no report review yet, and `labkit-next` names the next step: the audit and the adoption, or the handover. The adoption puts the result block where the account stood.

## Choose the experiment: three separate decisions

`AGENTS.md` gives the table of `kind`, `repeat_cost` and `type`. These points add to it:

- Decide `kind` first, by what the reported result claims (`AGENTS.md`): a computed quantity is `compute`. A claim about predictions is `fit` if this experiment trained, tuned or selected the model, else `apply`. A tuning rule registered in advance still tunes. Document and audit a training under `compute` like any other code.
- Evaluate a `fit` on held-out labelled rows. Judge a tuned detector on rows kept apart from the tuning.
- A RandomForest fitted in seconds is `fit`, usually at `low`. A threshold of k times each signal's own noise, with k fixed in advance, tunes nothing. Scored against annotations, it is `apply`. A count of its detections is `compute`. An unchanged LLM judged against labels is `apply`.
- `repeat_cost` is the cost of the measurement, not of the audit or the whole task.
- Neither `low` nor `exploratory` removes the audits of a fit or an apply, and `low` does not remove its criterion. The criterion is owed in a confirmatory protocol and while the type is undecided; an exploratory protocol may register one and does not owe it.
- For `confirmatory`, the plan stood before the results. For a fit or an apply, it includes the criterion. For a computation, it is quantity, unit and exclusions. A written type does not make a claim valid.
- State the `type` before the first measurement: without it no measurement starts. It stays as that measurement registered it; a change afterwards is held in either direction, and another way of working is a protocol of its own.
- In an `exploratory` protocol the registration may change between runs: the question, the data, a filter, the analysis, a criterion. Declare each change as a step on the run it builds on, before the next run: `protocol-fill <PROTOCOL> --builds-on <run_id> --step-id <step> --occasion <observation | planned | repair> --why "<reason>"` computes the changed parts from the two texts. The basis is a completed measurement of the same protocol, no repeat. A run measured under an undeclared change is held at `finalize`; the way on is the step and a new run, since a run keeps the text it ran under. Once the protocol adopts a run, it stands as that run's text; to go on exploring, withdraw the adoption with its reason.
- To confirm what an exploratory protocol of this repository found, stamp a protocol of its own with `type = "confirmatory"` and link it before its first measurement: `protocol-fill <PROTOCOL> --explored-in <EXPLORATION_PROTOCOL>`. The exploration must have adopted its run; the command writes that protocol's id and that run into `[explored_in]`. Measure on data the exploration did not evaluate, and say in Data / scope why they are unseen. The audits are shown the exploration's adopted run, the runs it rests on and its Conclusion; change one of them later and the confirmation's audit is owed again. No gate finds a confirmation that leaves the link out: write it.

Take the area's obligations from `protocol-check <PROTOCOL> --contract`, not from an older lab's instructions. The pin is the `labkit` line of `requirements.lock`, else of `requirements.txt`, for the whole repository. `labkit-check` prints it beside the installed version. If you raise the pin, no earlier audit covers any area.

Do not convert old protocols and runs to pass current gates. To reproduce an old run, use its commit and a venv from its `requirements.lock`. Stamp a fresh area for new work. A new area does not discard an earlier result.

## One workflow — every kind and both repeat costs

Follow the steps in order. **Additional at `high`** applies only when `repeat_cost = "high"`. A computation has no prediction criterion. Fill the fields its contract requests.

### 1. Create the area and register the question

`labkit-init exp <name> --repeat-cost <cost> --kind <kind>` stamps the protocol, the scripts and the area test. Add `--model <alias>` only if calls use `models.toml`. If the kind is wrong before the first measurement, run `labkit-init exp <name> --kind <kind> --change-kind`. After it, use the replacement route under "When you are stuck".

Fill the before-run fields, including `type` and each promise's sentence:

- For every kind, fill the question, Data / scope, the exclusions and the unit. In Data / scope, name the source, the selection and the producer script. A fit or an apply has a preparation script: after `scripts/00_prepare.py`, `protocol-fill <PROTOCOL> --data-counts` writes the counts into the field; never type them. A computation has no preparation script and no generated counts: its Data / scope names the source, the selection and the script that processes them, without a typed count. A count you report there comes from the run, computed into `metrics.json` like every reported quantity; a number typed by hand is not checked against anything.
- For a fit or an apply, also fill the inference criterion (owed unless the protocol is exploratory), the quality check and a null condition in the same run. The criterion decides which conclusion the result supports. The quality check tests whether the measurement can carry that conclusion.
- For a computation, name the kept number in the head's `[kept]` table: the metrics.json key the run must hold as a number, and its unit ("1" for a dimensionless number). `labkit-init exp --kind compute --kept KEY --unit UNIT` stamps it; else `protocol-fill <PROTOCOL> "kept.key=KEY" "kept.unit=UNIT"`. The skeleton reads the key from there; finalize refuses a run that does not hold it as a number.
- If a computation is compared with a value the task states ("0.62 within 0.01"), run this before the first measurement: `labkit-init exp --kind compute --kept KEY --reference VALUE[±TOL]`, or write the head's `[reference]` table yourself. The value is compared with the `[kept]` key. Register no criterion. A miss is a result, and the run writes the verdict.
- If the head contains a `[model]` table, also fill Data profile. Copy the skeleton's `PROMPT` constants with `protocol-fill <PROTOCOL> --prompts`: one block per constant, with exactly what the model receives. Then fill the sentence above each block, which begins with the constant's name: say what the prompt is for and how each `{placeholder}` is filled. The sentence is not sent to the model.

A promise id is its kind and a number:

- `criterion-1`: the condition that decides which conclusion the result supports.
- `quality-check-1`: what must hold for the measurement to carry that conclusion.
- `branch-1`: what follows from each outcome, such as `criterion-1 met → supported: reported as meeting the criterion; otherwise → missed: reported as a miss`.

Fill values with `protocol-fill <PROTOCOL> "type=exploratory" "criterion-1 sentence=<value>" "<Label>=<value>"`. A computation without promises omits the criterion-1 assignment. A computation's stamp has no Quality check field: when you add a `quality-check-1` table to its head, `protocol-fill <PROTOCOL> "Quality check=<what must hold, and why its failure makes the number uninterpretable>"` writes the field below the Intent's fields, with the declared id before the value. Set criteria and constants before you see results.

State each promise value in its sentence before the commit. `margin` is the smallest lead over the null lane that you call success. Where the task states the bar itself ("accuracy at least 0.90"), register it as `at_least` in place of `margin` in criterion-1's constants, its source named in the sentence: the run compares with exactly that value. A task's bar written as a margin moves with the predictions. The permitted deviation is how far the null lane's score may lie from its target, in score units; the null check passes inside that interval:

- At `apply` with the estimator skeleton, the target is the score against randomly assigned labels. Register the rule, not the value: `null_band_quantile`, `null_permutations` and `null_band_seed`, the calibration's seed, apart from the run's seed (the stamp gives 0.99, 200 and an example seed). Each run computes its permitted deviation from its own predictions and keeps it as `quality_check_2_null_band`; the same inputs give the same value. Predictions that give every item one answer get 0, an exact null check; an evaluation in which no item has a prediction, or at accuracy no prediction is a gold label, stops and says so — fix the predictor's output. Do not register `null_band` there. `.venv/bin/python <area>/scripts/01_measure.py --calibrate-null` previews the value and writes nothing. An apply area stamped with labkit 0.113.0 or earlier registers `null_band` and has `--calibrate-null --write`: if it has no measurement yet, stamp it anew in full and carry your choices over; if it has runs, keep its pin.
- At `fit`, the null lane refits on permuted labels in every fold: twice per fold at `low` (3 folds), five times at `high` (5 folds). The plan is in the measurement script's head (`FIT_PLAN`) and in the run's config. Register `null_band`, the permitted deviation, as a reasoned value. At `high`, you can use the spread of those refits over a few `--seed` values of `--probe`.
- Write the Timebox as a duration first (`45 min — then record and ask`). A fit times its first fold and stops before the budget when the projection exceeds it, with the numbers and the way out.

The area's `README.md` is stamped with a route block between `<!-- labkit:route -->` and `<!-- /labkit:route -->`. Keep the block, and keep these names in it: the protocol's file name, `runlog`, `labkit-params`, `scripts/01_measure.py:evaluate_rows` and `config.json`. They tell a reader where the contract, the runs, the effective values, the decision of each id and the record are. The block points and copies no question, answer, run id or threshold. `finalize` warns when the block or one of the names is missing.

In a `confirmatory` protocol, these values stay fixed after the first measurement, and so do the question, its terms, the data, the exclusions, the unit and the head's `[kept]` and `[reference]`: finalize holds a run whose protocol changed them. A changed question is a new protocol. In an `exploratory` protocol, such a change is declared as a step before the next run (`--builds-on`, under "Choose the experiment"); finalize holds a run measured under a change no step declares. In both, if the number misses, report the miss. Decide a finding about them by the ways under "When you are stuck".

### 2. Implement and test the instrument

For an estimator or prompt skeleton, read `.venv/bin/python
<area>/scripts/01_measure.py --show 3` before you measure. Run `code-check
<area>` after each code change. Use the scripts your area has. The prompt
skeleton's `00_prepare.py --audit` counts are hints for the data profile, not the judgement.

**Additional at `high`:** for an estimator or prompt skeleton, run `.venv/bin/python <area>/scripts/01_measure.py --probe` on the real pipeline. labkit discards its rows. For a computation, test the calculation. Test the evaluation on synthetic extremes before the freeze. The probe can correct the instrument. It must not change the hypothesis or the criteria. At `low`, no probe, no preflight audit and no freeze are owed. The full measurement checks the instrument.

### 3. Commit and run

**Additional at `high`, before the full run:**

1. Run `preflight <area>`, then `labkit-audit <area> --mode preflight`.
2. Decide its findings as in step 4.
3. Fill what the contract requires (`protocol-check PROTOCOL --contract`); the report fields come with the full form (`labkit-init exp <name> --report` appends them to an older area).
4. `protocol-fill PROTOCOL --freeze` names the decided record in the head and sets `frozen = true`; it refuses while a field is open, the record covers other code or a preflight BLOCKER is undecided.

If you fix code, audit the fixed code before the freeze.

Commit the code and the registration. Keep raw data under `data/raw/`. Prepare inputs with a script, `scripts/00_prepare.py`, into `data/prepared/`. Put small inputs into git if you can legally share them. Keep large or protected data outside git on purpose, by an ignore rule (a `.gitignore` or `.git/info/exclude`), or outside the repository (a model directory on scratch), and write their source or access route and version into Data / scope. Pass every input in `data=`: the run records its sha256. At `repeat_cost = low`, finalize holds each source, in git or outside it, to the bytes the run read, and a file in the repository neither tracked nor ignored blocks; one outside the repository is held by the checksum alone. At `high` it holds each recorded input to those bytes too, but neither asks for every input in `data=` nor checks git (the agent audit covers that there); the data counts in Data / scope and the registered outputs are still held to the run at both repeat costs. To resume a run, use the same measurement command.

Every run, of every kind, writes its start file `run-starts/<run_id>.json` in the area, outside `runs/`, before your script's block runs: the run id, the protocol id, the start in UTC and the run kind. Commit it with its run. Until a commit holds it, it exists on this machine only. The commit is held while a run's record is staged and its start file is not; the refusal names the `git add`. Never edit or delete a committed start file: the change is held.

### 4. Finalize, audit and decide

Before you report any result, run `finalize <area>`, then `labkit-audit
<area> --mode analysis`. Decide each finding with the command that
`labkit-audit <area> --findings` prints:

`labkit-audit <area> --decide <N> <STATUS> --why "<REASON>" --record <record>`

A decision can be replaced, also taken back with status `open`; taking a decision back owes `--why`. The record keeps each replaced decision with its reason (`replaced_decisions`), and `--findings` shows it. Do not edit these entries. A decision taken back and given again, even word for word, owes its review again, and the next follow-up audit judges a decided BLOCKER again.

READ lines are hints, not findings to decide. The third field of each finding is what it is about, the auditor's subject: `implementation` (code, data handling or run depart from the registration), `statement` (the run is right; the finding is about what the text says) or `undetermined` (a suspicion the auditor could not settle; its check settles it). `--decide` refuses `limitation` for an `implementation` and an `undetermined` finding. The sixth field is the rule the finding holds, `LAB-nnn` or `new class`; it is kept apart from the subject, and a decision never changes it.

| status           | what follows                                                                                                                                                        |
|------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `fixed`          | The next analysis audit judges the repair. Until it finds the fault resolved, the number is held. For an `undetermined` finding: its check is written and measured. |
| `limitation`     | `statement` findings only. The number carries a Limitation line. The verdict holds within the limit. A second auditor must uphold a BLOCKER.                        |
| `false-positive` | A BLOCKER needs a second auditor (`labkit-audit <area> --review --record <record>`) before the number leaves. A WARNING does not.                                   |

For a confirmed fault (`implementation` or `statement`), `fixed` means that you corrected the whole named fault; its confirmation is still owed. For `undetermined`, `fixed` means that you built and ran the required check; the follow-up audit decides whether its value clears the suspicion or confirms a fault, then carried as `implementation` or `statement`. If the finding ends in `check: <key> — <what it must show>`, show its diagnostic. The decision list prints this work order:

> extend the measuring script so that its kept rows carry what `<key>` (what it must show) needs and `evaluate_rows()` computes it from them, writing the value to metrics.json under that key — the check (`02_analyze.py --check`) recomputes every metrics key from the kept rows and refuses one computed beside them; a key written as a constant shows nothing

If the finding ends in `check: file:<path>`, declare that file among the files the run reads (`PREDICTOR_FILES`, else runlog's `data=`). Then measure and audit again. Without that value or file, the follow-up judges the repair not assessable.

If the finding ends in `check: diff:<run>..<run>`, `check: diff:<run>..<run>:<path>` or `check: diff:<run>..<run>:<file>:old|new:<from>-<to>`, the auditor asks for a code diff it was shown cut: whole, one file's or folder's section, or lines of one file. With `check: code:<run>:<path>`, optionally `:<from>-<to>`, it asks for a file as that run started from it. Build and measure nothing: decide `fixed` and run the analysis audit again. Here `fixed` says only that the evidence is supplied; it confirms neither the code nor the claim. The follow-up audit judges the suspicion on it. It shows the evidence under `REQUESTED DIFF` or `REQUESTED CODE`, ahead of every other diff. Evidence past the audit's budget for diffs stays `not shown:`, and the judgement stays open.

Which repair a fix needs — decide before you run anything:

| what changed after the run                                                                 | what to do                                                                                                                                                                        |
|--------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| only the code that computes the number from the answers                                    | a derived run with no model call: `runlog.run(..., derived_from=PARENT, answer_reading=MODULE)`, the parent's answer file registered with `r.output`, then finalize, audit, adopt |
| a prompt, the rule that reads an answer (MODULE or what it imports), the model, the inputs | a new measurement, as below                                                                                                                                                       |
| nothing meant — an accidental edit                                                         | restore the code as the run ran it (the blocker names the command)                                                                                                                |

MODULE is the module of its own that reads an answer, imported by the measuring script and unchanged since the parent ran. finalize checks mechanically that it, its imports, the prompts field and the answer file are as the parent had them; whether all of the answer reading lies in MODULE is the analysis audit's judgement. Without `answer_reading` the parent's whole script is compared. Prerequisites, commands and failure cases: `docs/workflow.md`, "Correcting the evaluation of unchanged answers", in the labkit repository.

After a fix of the measurement code, repeat steps 2 to 4. Give the new output file a new name in the measuring script. Keep the earlier file and its runs. Decide the unresolved BLOCKERs that the new audit carries into its record. Editing code does not repair an old run. At `high`, first set `frozen = false`. Do not change the question, criteria or constants. Then take step 3 again.

If a quality check is recorded as unmet, every criterion is not assessable. A limitation leaves not assessable only the promises it names: name each criterion the fault prevents judging beside the quality check (`--not-assessable quality-check-2,criterion-1`); a criterion not named keeps its recorded verdict, a miss too, unless a quality check is recorded as unmet. The second auditor confirms each named promise. The measured values of a promise not assessable stay description.

### 5. Write the claim and obtain any decision review

Write the Conclusion before the adoption, not as a list of metric keys: the adoption owes it and refuses without it, and the report's result block shows it verbatim as `Answer:` beside the registered question. With a model, Raw output holds one real prompt and answer pair per finding, from the kept output that the finding names. To change the Conclusion after the adoption, add `--force`. The adoption stays valid, but the report's result block still shows the old answer: report-check refuses it until `protocol-fill <PROTOCOL> --into REPORT.md` writes the block again. Redo each decision review that is owed. A new measurement is not owed.

If you decide a BLOCKER `limitation` or `false-positive`, run `labkit-audit <area> --review --record <record>`. If the review rejects it, correct the decision, the evidence or the claim. Do not draw again until a review approves.

- A BLOCKER a review did not uphold, now decided `fixed` or `false-positive`, needs an upholding review before release.
- A carried BLOCKER closed as `false-positive` needs an upholding review.
- A changed Conclusion or decision makes its review stale. Review again where the decision needs a review.
- `--again` never supplies a missing approval or overrules a rejection.
- A decision that replaces one a review rejected stays marked, whatever its status: the protocol, the report and report-check show the earlier rejection with its review file. Rewording a reason until a reviewer agrees does not give a clean result.

### 6. Adopt and deliver

`labkit-adopt <area> <run_id>` needs the measurement, a decided covering analysis audit and a passing `02_analyze.py --check`. An analysis audit with no findings covers the run if it saw the current code, promises and run. It re-checks earlier decided BLOCKERs itself. You add nothing to the record.

If a result is adopted and you fixed something, withdraw the old adoption first: `protocol-fill <PROTOCOL> --withdraw --why "<why>"`. An audit made while another run is adopted does not cover the next adoption. Then:

1. Run the new run's analysis audit and decide its findings.
2. Write the Conclusion for it, with `--force` if one is filled.
3. Run `labkit-adopt <area> <new run_id>`.

Adoption is refused while any other blocker stands. Fix those first. Adoption is the last step, not the fix. A failed criterion under passed quality checks is a reportable miss.

After you change an audit decision, run `protocol-fill <PROTOCOL> --render`. Then write the report block again with `protocol-fill
<PROTOCOL> --into REPORT.md`.

To discuss a run without adoption, run `protocol-fill <PROTOCOL> --discuss
<run_id> --why "<what refused adoption, what you found>" --into
REPORT.md`. Say that the question stays open. A report holds one discussion block per protocol and run: the command rewrites that block, and a second one is refused. In a report the head does not register, a discussion owes `labkit-audit <area> --report-review REPORT.md` of the finished report, in this order:

1. Write the whole report.
2. Run `--discuss`.
3. Run the review.
4. Commit.

Any later change, a rewrite of the file included, owes a new review. If the reviewer names a claim that is true, correct the report and review again. A clean draw on the unchanged state releases nothing. If the reviewer misread — the line stands inside a discussion block, the number is the adopted one, the statement agrees with the record —, do not reword a correct text: decide the claim with `labkit-audit <area> --report-review REPORT.md --decide <n> false-positive --why "<the counter-evidence: line, record, number>"`, then run `labkit-audit <area> --review --record <report review file>`. Only a second reviewer's `upheld` releases the report. If it rejects the decision, correct the report or decide again with better evidence; do not draw again on the same decision. A claim cannot be decided `limitation` or `fixed`. If the area's audit evidence is gone, no review runs. Restore the evidence, or remove the run ids and the discussion block and keep the handover block.

Stage the required review records with the commit, and each run's start file (`run-starts/<run_id>.json`) with its run. `runlog reindex <area>` rebuilds the ignored run index `runs.tsv`.

## When you are stuck — both repeat costs

Name the cause before you change anything. An honest handover without a result is an admissible end. A refusal alone is no reason to hand over: it names its next step. Hand over only if a way out needs a prerequisite that is missing, and name it. `--no-verify` is never a way out. The decision list names this section; the ways out, one per cause:

- **an implementation error** — The code does not do what the registration says (the auditor's `implementation`; never a limitation). If the protocol has adopted a result, withdraw it first: `protocol-fill <PROTOCOL> --withdraw --why "<why>"`. Fix the code and decide `fixed`, naming the change. Measure again under the unchanged registration, and audit the new run; repeat what the repair owes until the follow-up finds it resolved. Example: if the code uses an excluded feature, remove it from the code, not from the exclusion rule. If the repair is not possible, hand the protocol over with the reason (**none of these**, below). The values measured so far may stay visible in a discussion block (`--discuss`), never as a result.
- **an unsettled suspicion** — The auditor suspects a fault but could not tell from what it was shown (its `undetermined`; never a limitation). The finding names the missing information and ends in `check: <key> — <what its value must show>`. Make the measuring code write that check, decide `fixed` naming the check, measure again under the unchanged registration, and audit the new run. The follow-up judges the value: `resolved` clears the suspicion; `unresolved` carries the finding on as an `implementation` or `statement` fault, decided like any other.
- **a missed criterion** — That is the result. Report the miss first. Example: held-out performance is below the registered margin. Lowering the margin is not a repair.
- **an unjudged promise** — If the run is right but cannot judge a promise (a `statement` finding), decide it `limitation` with `--not-assessable <ID>[,<ID>]`, naming each promise the fault prevents judging; a criterion not named keeps its recorded verdict, also beside a named quality check, unless a quality check is recorded as unmet. A second auditor confirms for each named promise that the fault prevents judging it (`labkit-audit <area> --review --record <record>`); unless it upholds the decision for all of them, every recorded verdict stands, a miss too, and you decide again: `stands`, a repair, or `false-positive` with counter-evidence. An `implementation` fault you cannot fix is handed over, not limited. Report the values as description, not as a pass. A `compute` without promises has none to leave unjudged, and `--decide` refuses every id. There, name the limit in the Conclusion (`limitation`), or hand the protocol over.
- **an invalid registration** — The question cannot be answered as written. Example: the definitions of what the criterion judges conflict. Explain the conflict. Then register anew with `labkit-init exp
  <new-name> --kind …`, `[replaces] protocol =
  "<id>"` and one `[[replaces.change]]` (what, from, to, why) per change. Set `type = "exploratory"`. A successor is `confirmatory` only if its data were not yet evaluated for the changed question and its registration is complete before its first measurement; new files alone do not show that, and equal files do not refute it. No gate checks the type: the audit judges it, so state in Data / scope why the data are unseen for this question. The list equals what report-check computes between the two registrations, no more and no fewer: the kind, each promise's sentence, key, constants and scope, a promise added or dropped, `[kept]`, `[reference]`, Question / hypothesis, Terms of this protocol, Data / scope, Exclusions / filters, Unit and Data profile. A difference in any other field is not declared there. Decide or hand over the predecessor. Its open BLOCKERs stay open. Its verdict is rendered first: a new approach never turns an earlier miss into a pass. A new question after a valid result, a miss included, is a protocol of its own without `[replaces]`. If it builds on an earlier protocol, name that protocol in its Question / hypothesis and make it `exploratory`. No gate checks that naming either. Use `[replaces]` only for a registration that cannot be answered as written, or one incomplete at its first measurement.
- **an incomplete registration** — report-check says that the committed registration lacked a field at the first measurement. That measurement is exploratory. If you can make the missing choice on stated grounds, register a successor with `[replaces]` as above. If not, hand over. If a setup description misdescribes what the unchanged run did, correct the text in the protocol. Examples are a count, a path or a name in Terms, Data / scope, Model / tool, Model I/O, Exclusions / filters or Unit. If the text stated a requirement the run failed, such as 14 cases required and 12 read, the run is wrong: repair it and measure again. Decide a correction `fixed`, naming it, and run the analysis audit again; only its `resolved` releases the change. If the data or code changes, measure anew; the follow-up on the new run judges the correction again, and only its `resolved` releases the field for that run. In place, never change a promise, the question (a typo included), the criterion, the quality checks or the null condition.
- **a wrong adoption** — The measurement stands, but the head adopted a run that does not answer; the finding names the one that does. Withdraw the adoption with `protocol-fill <PROTOCOL> --withdraw --why "<why>"`. Decide the BLOCKER `fixed`, naming that, and run the analysis audit again. Then adopt the answering run with `labkit-adopt <area> <run_id>`. Do not measure again.
- **none of these** — A way out above needs a prerequisite that is missing. Name it. First run `labkit-audit <area> --findings`. Decide each BLOCKER you can decide. An unresolved one stays `open`, and the handover records it. Then run the printed command: `protocol-fill <PROTOCOL> --handover --why "<what blocks>" --tried "<what you tried>" --into REPORT.md`. The handover leaves no `[result]` table in the protocol. It writes a handover block into REPORT.md: the report names the protocol, not its runs. Write no run ids in the reason or the tried steps. Remove or discuss each citation in other text or reports. The handover names each with its `--discuss` command. Stage the report, the protocol, the handover record and the remaining audit evidence together. New evidence or a changed block needs a new handover. The handover gives no number and no audit approval.

## Keep the evidence

Change a decision only with `--decide`. Update a generated result only with `protocol-fill`. Keep unsuccessful audits. They show the attempt but give no analysis coverage. If a later change made an audit outdated, keep it. Decide its BLOCKERs, `fixed` where the change repaired the fault, and stage the record with the change. If the change touched the measuring code or its inputs, measure again and audit the new run. If you delete a record before you stage it, the commit is held. The hold names how to restore it.

## Setup and layout

Treat prepared data as read-only. Import shared helpers from the pinned labkit (`from labkit.run import runlog`). Do not copy its modules. In `notes/`, `theorie/` holds independent knowledge, `messung/` instruments and protocols, and `results/` what runs showed.
