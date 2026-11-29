# The state model compared with the contracts and the code

2026-11-28. The model in `docs/model/` was compared, guard by guard, with `docs/workflow.md`, `docs/chain.md`, `docs/protocol-run-binding.md` and the functions each guard cites. Where the three disagreed, the written contract decided. This note records what was wrong in the model, what was replayed against the real commands, and what a check of single removed conditions shows. The model's current state is in [its README](../model/README.md).

## Why

A first check on 2026-11-28 removed one condition at a time from the model and asked TLC which rule breaks. Fifteen of thirty removals broke no rule. Some of them pointed at places where the model asked another question than labkit does. A model that differs from the code there cannot say which gate logic could be simpler.

## What was wrong in the model

| Condition                         | The model before                                | Contract and code                                                                                                                                                    | Now                                                                          |
|-----------------------------------|-------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------|
| a probe at low repeat cost        | allowed                                         | refused: low has no separate probe stage (`docs/protocol-run-binding.md`, `run_kind`; `start_check`)                                                                 | refused                                                                      |
| the committed registration at low | owed by every measurement                       | owed by the first measurement; later ones use its binding (`start_check._committed_registration`)                                                                    | the first measurement only                                                   |
| the preflight record at high      | "no undecided finding", once, before the freeze | the record the head names saw the code, the promise block and the registration as they are at the start; a step that rewrites one owes a new audit (`docs/chain.md`) | the record carries what it saw; a new audit and a new freeze follow a change |
| the report review                 | a flag that four commands reset                 | counts while its fingerprint stands: the report, the adopted run, the protocol's text, every run, every audit record with its decisions (`report_hold.review_gap`)   | one definition of the inputs; any command that changes one ends the review   |
| the decision review               | bound to the decision                           | bound to the decision and to the Conclusion as they stand (`reviews.verdicts_on_state`)                                                                              | a rewritten Conclusion is a change of its own and ends the review            |

Before the change, the model let a registration change, a new run, a new audit or a new decision stand under a reviewed report. It also reached, at high and with an exploratory protocol, a committed number whose run had started under a registration no preflight record had seen. Both were errors of the model. That the code holds both is read from `report_hold.review_gap` and from `start_check._audit_line_findings`; neither path was replayed against the commands.

Three rules state more than before. `CommittedNumberMeasuredFrozen`: the adopted run started under a named record that saw its code and registration. `CommittedReleasedBlockerReviewed`: the decision review judged the Conclusion the commit holds. `CommittedResultReportReviewed`: the report review read the adopted run, the registration, the Conclusion and the audit decisions the commit holds.

## Replayed against the commands

Count task (`usability stage --task count`), low, exploratory, two measurements; only the model's answer was given (`tests/answer_audit.py`).

- `labkit-adopt AREA OLDER` and `protocol-fill --from-run OLDER` check the chain on the proposal and leave the protocol as it was when the chain refuses. The choice of a run cannot be written before its audit.
- `labkit-audit AREA --mode analysis` then wrote its record on the newer run.
- The chain on the older run names as its way out "audit the answering run as it stands", which audits the newer run again.
- In this task the older run is also held by a blocker of its own: both runs write the same output file.

So no action is missing in the model: before an adoption, the analysis audit reads the newest completed run, and an older run that was not audited before the newer one completed has no way to its audit. Whether `labkit-audit` should take a run is an open question for the author (`TODO.md`).

Not replayed: a second freeze after a new preflight audit. It is read from `protocol_fill._freeze_file`, which refuses nothing on a frozen protocol, and from the way out `start_check` names ("`protocol-fill --freeze` again").

## One condition removed at a time

Forty variants of the aligned model, each with one condition removed or one input of the report review's fingerprint left out. Each ran on one run with every kind of change, low on both protocol types, high in two groups of changes; selected survivors ran at low with two runs. Twenty break a rule. The other twenty break none, for five reasons:

| Why no rule breaks                              | Conditions                                                                                                                                                                                                |
|-------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| a second gate asks the same                     | the first measurement on the committed registration at the start and again in the chain; the freeze's own check of its record and the start's check of the named record                                   |
| it follows from another condition               | registration written (start, freeze); an undecided preflight finding refuses; the run completed; frozen at the commit; a probe at low                                                                     |
| the chain at the adoption                       | every rule is stated on a commit, and the commit runs the chain again                                                                                                                                     |
| the model cannot reach the case                 | the audit on this code (no change is taken back); a second decision on one record; the order of audits; the report's block after a withdrawal; a progress account or a handover while a number is adopted |
| the fingerprint reads more than the rule states | the report review's binding to the registration, the freeze, the runs of the area and the report's block                                                                                                  |

A condition that breaks no rule here is not shown to be superfluous in the code. The model has no lost or unreadable record, no commit past the hook and no stop hook, and it commits tree and index as one.

## Limits of the check

The full check runs every rule with two runs: at low with every kind of change, on both protocol types; at high in two groups, the protocol's side (registration, code, Conclusion) on both types and the inputs' side (code and both kinds of input). All five kinds together at high did not finish: TLC's states filled the disk at 24 GB. A path that needs a registration change and a changed input in one area at high is therefore not checked with two runs. Since 2026-11-29 the reduced model checks all five kinds at high in one config ([the state-space note](2026-11-28-model-state-space.md)).
