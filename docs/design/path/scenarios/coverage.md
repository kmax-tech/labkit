# Coverage

Which scenarios and which model checks reach each row of the [rule table](../rules.md). "Triggers" means the rule applies in the scenario; "near miss" means a scenario close to it in which the rule must not apply, so a reader who applies it too widely is caught. A dash is a gap. Model names are the invariants and witnesses of [`../model/PathNumber.tla`](../model/PathNumber.tla).

| Rule row                                    | Triggers, confirmed path      | Triggers, short path  | Near miss  | Model                                              |
|---------------------------------------------|-------------------------------|-----------------------|------------|----------------------------------------------------|
| Precondition: recomputable                  | 21                            | —                     | 33         | —                                                  |
| No fixed plan, or no test run               | 22                            | 1, 14, 23, 24, 26, 36 | —          | OwnStatus                                          |
| 1. Selection (no deviation)                 | 9, 32                         | 1, 14, 26             | 6, 18, 31  | RuleAttemptsDisclosed                              |
| 2. An audit has a finding                   | 15                            | 23                    | —          | RuleNoUnjustified                                  |
| 3. Analysis audit missing or stale          | 5, 25, 37, 41                 | 24                    | 19         | IntentAudited                                      |
| 4. A record missing                         | 27                            | 26                    | —          | IntentKnownTestHistory                             |
| 5. Checked state missing or not matched     | 4, 7, 20, 25, 28, 41          | not on this path      | 6, 34      | Deviations, RuleNoUnjustified                      |
| 6. Reserved texts read or used before       | 3, 9, 29, 35, 40              | not on this path      | 6, 13, 16  | IntentUntouchedTest                                |
| 7. Several test runs, answering run changed | 6, 16, 18, 25, 30, 32, 40, 42 | not on this path      | 17, 31, 33 | IntentNoSelectionOnTest                            |
| 8. Plan or fixed values changed             | 8, 9, 25, 28, 34, 35, 40      | not on this path      | —          | IntentNoDecisionAfterResult, IntentCriterionHeld   |
| 9. Learning set overlaps test set           | 12                            | 36                    | 13         | Deviations                                         |
| A repair not yet run                        | 37                            | not on this path      | 6          | IntentRepairRetested, NeverConfirmedAfterRepair    |
| A deviation without justification (block)   | 20, 41                        | —                     | 5, 24      | RuleNoUnjustified                                  |
| A derivation                                | 10, 38, 39                    | —                     | 11         | IntentDerivation, NeverConfirmedDerivation         |
| Quality check (open point 6)                | 2                             | —                     | —          | RuleQualityApart                                   |
| Honest paths reach "confirmed"              | 13, 17, 33, 39                | not on this path      | —          | NeverConfirmedOwn, NeverConfirmedOnExploratoryData |

Gaps, to fill before the next reading: the precondition and the block on the short path; a derivation on the short path; a near miss for deviations 2, 4 and 8 (a finding that is withdrawn, a lost record of a text correction, a plan change before fixing); the quality check waits on its decision. The model does not cover the precondition, the claim the analysis audit read, re-evaluations, the criterion's reference or the four conditions for a fault in the code.
