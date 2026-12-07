# Faults in the state model: three of twenty conditions show what they protect

2026-12-07. A bounded pilot on the state model in `docs/model/`. On 2026-11-28, twenty conditions of the model could each be removed without breaking one of its fourteen rules. The model then knew only steps taken through labkit's commands. The pilot adds ten named faults made past the commands and removes each of the twenty conditions again. Under a fault, three of the twenty break a rule: two at low repeat cost, one at high. For the others the result is "redundant in the checked model" or no statement, each with the configs and faults it was checked under. A second part states a property against false holds. Nothing in labkit's gates changed, and no result here removes a check.

## What was asked

The author's order of 2026-12-04: add fault classes to the model (a run record readable, damaged or missing, or of another schema version; an artefact changed; an artefact deleted), check the twenty conditions again on the two configs with two runs (`low-2runs`, `high-2runs`), then state a property against false holds, starting from the cases replayed on 2026-12-04 ([unreadable records](2026-12-04-unreadable-records.md)). The limits were fixed beforehand: a run whose state count passes ten times the config's count without a fault is stopped and reported as a limit of means, not as a finding (2 965 860 states at low, 649 859 320 at high); no prediction of how many conditions prove necessary.

## The fault model

A constant `Faults` switches each fault on per config; every config in the repo sets `Faults = {}`, and without a fault the model reaches exactly the states it reached before (296 586 at low, 64 985 932 at high). At most one fault happens on a path.

| Fault                                | Name in `Faults`             | What happens                                                                                         |
|--------------------------------------|------------------------------|------------------------------------------------------------------------------------------------------|
| freeze by hand                       | `"head frozen by hand"`      | the protocol head is set to frozen without the command; it names the newest preflight record or none |
| result by hand                       | `"head result by hand"`      | the head names a run as the result without the command                                               |
| result block by hand                 | `"report block by hand"`     | the report's number block is written without the command                                             |
| registration field emptied           | `"registration emptied"`     | a field of the written registration is emptied                                                       |
| preflight record deleted             | `"preflight record deleted"` | the record of the preflight audit is removed                                                         |
| audit record deleted                 | `"audit record deleted"`     | the record of an analysis audit is removed                                                           |
| report deleted                       | `"report deleted"`           | the report file is removed                                                                           |
| run record missing                   | `"run record missing"`       | the record of a run is removed                                                                       |
| run record damaged                   | `"run record damaged"`       | the record of a run no longer parses                                                                 |
| run record of another schema version | `"run record incompatible"`  | the pinned labkit version moves; the record itself is unchanged                                      |

Two properties state what the commit must not let through: no adopted number passes the commit while a fault stands on its history that no command has rewritten since (`HeldWithoutViolation`, and `AreaCommitWithoutViolation` for commits that touch the area). A fault counts as standing only where the command would not have written the same: a head set by hand to what `freeze` would have written is not one. Before a result counts, two probes show per fault and config that the fault happens at all and that a state with an adopted number and a standing fault is reached.

Four counterexamples on the unchanged model were gaps of the model, none a finding on labkit. In each case labkit holds the state and the model did not know the check: a result block without an adopted run (`labkit/checks/report_blocks.py`), a deleted audit or preflight record, also before the first commit (`labkit/formats/attempts.py`), a freeze by hand that names no record, and the fourteen rules at a commit outside the area beside records of another schema version. The model has these checks now.

The unchanged model under each fault alone:

| Fault                                | Low: happens | Low: standing fault reached | Low: rules and properties | Low: states | High: happens | High: standing fault reached | High: rules and properties |
|--------------------------------------|--------------|-----------------------------|---------------------------|------------:|---------------|------------------------------|----------------------------|
| freeze by hand                       | no           | no                          | hold, vacuously           |     296 586 | yes           | no                           | hold, 180 755 982 states   |
| result by hand                       | yes          | yes                         | hold                      |   1 922 504 | yes           | yes                          | not run                    |
| result block by hand                 | yes          | no                          | hold                      |     748 418 | yes           | not run                      | not run                    |
| registration field emptied           | yes          | yes                         | hold                      |     930 674 | yes           | yes                          | not run                    |
| preflight record deleted             | no           | no                          | hold, vacuously           |     296 586 | yes           | yes                          | hold, 182 559 626 states   |
| audit record deleted                 | yes          | yes                         | hold                      |     562 930 | yes           | yes                          | not run                    |
| report deleted                       | yes          | yes                         | hold                      |     683 048 | yes           | yes                          | not run                    |
| run record missing                   | yes          | yes                         | hold                      |   1 657 264 | yes           | yes                          | not run                    |
| run record damaged                   | yes          | yes                         | hold                      |   1 657 264 | yes           | yes                          | not run                    |
| run record of another schema version | yes          | yes                         | hold                      |     791 620 | yes           | yes                          | not run                    |

At high, the unchanged model ran in full only under the two faults that do not happen at low. The others multiply the states by 1.9 to 6.5 at low; at high a run at 2.8 times already took about 20 GB of disk, so they were not started.

## The twenty conditions

Each condition was removed alone. At low, each variant ran without a fault and under each of the eight faults that happen there (180 runs, one version of the model): 164 hold, 2 break a rule, 14 were stopped above the limit.

| Nr. | Condition removed                                           | Result at low                                                                                                                   |
|-----|-------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------|
| 1   | start, low: the registration is written                     | **protects:** after a field of the committed registration is emptied, a measurement starts (`NoMeasurementWithoutRegistration`) |
| 6   | finalize: the run is completed                              | **protects:** a running run, named as the result by hand, is audited, adopted and committed (`CommittedNumberFromCompletedRun`) |
| 0   | start: an undecided preflight finding refuses               | holds; the condition acts only at high (below)                                                                                  |
| 23  | freeze: the registration is written                         | holds; acts only at high (below)                                                                                                |
| 24  | freeze: the preflight record saw this code and registration | holds; acts only at high (below)                                                                                                |
| 37  | report review bound to freeze and preflight record          | holds; acts only at high (below)                                                                                                |
| 2   | start, low: first measurement on the committed registration | redundant under 7 faults; stopped above the limit under the result by hand                                                      |
| 5   | start, low: a probe run is refused                          | redundant under 3 faults; stopped under 5                                                                                       |
| 27  | adopt: the chain on the proposal, nothing kept              | stopped under all 8 faults; no statement                                                                                        |
| 11  | chain: first registration committed                         | redundant in the checked model                                                                                                  |
| 14  | chain: the audit saw this code                              | redundant in the checked model                                                                                                  |
| 25  | analysis audit: earlier undecided findings first            | redundant in the checked model                                                                                                  |
| 26  | adopt: the chain on the proposal, only finalize kept        | redundant in the checked model                                                                                                  |
| 28  | withdraw: removes the report's result block                 | redundant in the checked model                                                                                                  |
| 29  | progress account: only without an adoption                  | redundant in the checked model                                                                                                  |
| 30  | handover: only without an adoption                          | redundant in the checked model                                                                                                  |
| 31  | decision review: a new decision asks for a new review       | redundant in the checked model                                                                                                  |
| 34  | report review bound to the report's block                   | redundant in the checked model                                                                                                  |
| 35  | report review bound to the registration                     | redundant in the checked model                                                                                                  |
| 38  | report review bound to every run of the area                | redundant in the checked model                                                                                                  |

"Redundant in the checked model" means here: at `low-2runs`, without a fault and under each of the eight faults alone, neither one of the fourteen rules nor `HeldWithoutViolation` or `AreaCommitWithoutViolation` breaks. The two properties on false holds below were not checked on the variants.

At high, ten runs covered the five conditions around freeze and preflight under the two faults that happen only there. Condition 11 is one condition of the chain with a branch per repeat cost: the first registration is committed at low, the protocol is frozen now at high. All other pairs of condition and fault are unchecked at high.

| Nr. | Condition removed                                           | Freeze by hand                                                                                                                                                                                                                                                                                                                                                 | Preflight record deleted  |
|-----|-------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|---------------------------|
| 0   | start: an undecided preflight finding refuses               | **protects:** after a preflight audit with an undecided finding the head is set to frozen by hand, the measurement starts, and its number is audited, adopted and reviewed; the state the commit would take holds a number whose run started under a freeze with the preflight finding still undecided (`CommittedNumberMeasuredFrozen`, after 108 784 states) | holds, 194 309 872 states |
| 11  | chain: frozen now                                           | holds, 180 755 982 states                                                                                                                                                                                                                                                                                                                                      | holds, 182 559 626 states |
| 23  | freeze: the registration is written                         | holds, 180 755 982 states                                                                                                                                                                                                                                                                                                                                      | holds, 182 559 626 states |
| 24  | freeze: the preflight record saw this code and registration | no statement: stopped at 144 659 728 states, below 20 GB of free disk                                                                                                                                                                                                                                                                                          | holds, 195 411 134 states |
| 37  | report review bound to freeze and preflight record          | no statement: stopped at 157 258 455 states, below 20 GB of free disk                                                                                                                                                                                                                                                                                          | holds, 182 559 626 states |

The two stopped runs are a limit of means. They had not passed the limit of ten times the states; the disk ran short, since one such run takes 18 to 27 GB and other use of the volume varied. The unchanged model reaches 180 755 982 states under the freeze by hand and 182 559 626 under the deleted preflight record.

Where a variant holds with exactly the state count of the unchanged model under the same fault (conditions 11 and 23 under both faults, condition 37 under the deleted preflight record), this suggests that the variant reaches the same states; it does not show it, since two different state spaces can have the same size. What is shown is that the rules, `HeldWithoutViolation` and `AreaCommitWithoutViolation` hold in both.

## False holds

Two further properties, checked at low only and on the unchanged model only. After the schema version moved, a commit that changes no file of the area passes although the adopted run's record is no longer readable (`OutsideCommitPasses`, under the fault "run record of another schema version", 791 620 states). With the area selection from before 2026-12-04 in place, the same property breaks at the replayed case, after 69 058 states. Its counterpart holds too: an adopted run whose record is damaged or missing stays held (`UnreadableRecordHeld`, 1 657 264 states under each of the two faults).

## Limits of the model

- Two runs per area, one fault per path, only the ten faults named. A fault does not change what a run recorded at its start, and a deleted record that was held once stays held: the model has no restoring.
- Not in the model: a commit past the hook, the stop hook, a consistent forgery across several files, several areas, an audit record made by hand (which the journal does not list).
- The model is written by hand from the code. The four gaps above were found because a counterexample showed them; others may remain.
- "Redundant" is a statement about this model at the configs and faults named in each row. It is no statement about labkit, and no ground alone to remove a check.

## Resource use

TLC 1.7.4 on 11 cores, called as in `docs/model/build.sh`.

| Runs                                          | States per run             | Time per run               | Memory, peak | Disk           |
|-----------------------------------------------|----------------------------|----------------------------|--------------|----------------|
| low, no fault                                 | 296 586                    | 8 s                        | 1.0 GB       | not measurable |
| low, 180 variant runs                         | up to 5 972 720 (stopped)  | up to 166 s, 81 min in all | up to 3.8 GB | below 1 GB     |
| high, no fault                                | 64 985 932                 | 555 s                      | 4.5 GB       | 2.8 GB         |
| high, one fault (2.8 to 3.0 times the states) | 180 755 982 to 195 411 134 | 50 to 108 min              | 5.5 GB       | 18 to 27 GB    |

The times of the ten variant runs at high give an order of magnitude only: the machine slept for parts of the night to 2026-12-07. State counts are not affected.

## An untested proposal for the next round

Tried on 2026-12-07 in a wider, mechanically built form: [the query pilot](2026-12-07-model-query-pilot.md). It answers correctly on its test cases and costs more than the runs it would replace; the question per condition, as proposed here, was tried for one condition only.

Most of the cost is one full run per condition and fault. For a removed transition condition, one run on the unchanged model could ask instead, for all such conditions at once: is a state reached in which the step's other conditions hold and this one does not? If no such state is reached, removing the condition changes no transition, and the variant needs no run of its own. This was not tried in the pilot.

The question fits only a variant that removes a condition of a step. A variant that changes what a step writes (withdraw keeps the result block) or what a review is bound to (the four report-review bindings, the decision review) changes the next state or a compared value; such a variant keeps its own run. Equal state counts of variant and unchanged model do not replace either check.

## Where the data is

Raw tables, the configs that switch a fault on, scripts and every TLC log are kept outside this repo, with the lab's internal evidence (`2026-12-04-model-fault-pilot/`); one row per run with verdict, states, time, memory, disk and exit status.
