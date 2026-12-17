# Design of the path

Everything for the redesign of labkit around the path of a number: the plan, the rules, the tests of the rules. Nothing here is built code; labkit's code does not change until step 6 of the plan.

| File or folder                                     | What it holds                                                                                                                    |
|----------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------|
| [`PLAN.md`](PLAN.md)                               | the plan (German): where the design stands, the steps, the decisions, what is open                                               |
| [`rules.md`](rules.md)                             | the rule table of the earlier design, one row per rule; since the new basis it describes only the optional third layer and rests |
| [`overview.md`](overview.md)                       | the basis since 2026-12-17: three layers (the record, the layout, stricter by choice), the loop of the work, the glossary        |
| [`overview.html`](overview.html)                   | the same picture to open in a browser; `overview.md` holds the text                                                              |
| [`record.md`](record.md)                           | the record of a run: five questions it answers, where it lies, three rules; the contract of the one hard layer                   |
| [`scenarios/header.md`](scenarios/header.md)       | what holds when a scenario does not say                                                                                          |
| [`scenarios/catalogue.md`](scenarios/catalogue.md) | the scenarios and the answer format                                                                                              |
| [`scenarios/key.md`](scenarios/key.md)             | the expected answer per scenario and field, and the rule that decides it                                                         |
| [`scenarios/coverage.md`](scenarios/coverage.md)   | which scenarios and model checks reach each rule row; the gaps                                                                   |
| [`model/`](model/)                                 | the TLA model of the path, its configuration, and `run.sh` for all checks                                                        |
| [`readings/README.md`](readings/README.md)         | each reading and model run: date, prediction, result, evidence                                                                   |

The reasons behind the rules are in the notes: [the path](../../notes/2026-12-15-the-path.md), [the code of an area and the way into the paper](../../notes/2026-12-16-area-and-report-design.md), and [the simulation of the rules](../../notes/2026-12-16-path-rules-simulation.md), which also says how a scenario test handles missing facts.

Order of work: change a rule in the notes and in `rules.md`; update the key and the coverage; have a second agent review new scenarios and key; then run a reading or the model.
