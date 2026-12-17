# Design of the path

Everything for the redesign of labkit: the plan, the basis, the contract of the record, and the earlier design with its tests. The basis since 2026-12-17 is one hard rule (the record of a run), one layout and everything stricter by choice. The core is built on the branch `core`; nothing here is built code.

| File or folder                                     | What it holds                                                                                                                                       |
|----------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------|
| [`PLAN.md`](PLAN.md)                               | the plan (German): the basis, what is decided, the steps, the open decisions                                                                        |
| [`earlier-plan.md`](earlier-plan.md)               | the plan of the earlier design, 15 to 17 December (German); rests                                                                                   |
| [`rules.md`](rules.md)                             | the rule table of the earlier design, one row per rule; since the new basis it describes only the optional third layer and rests                    |
| [`overview.md`](overview.md)                       | the basis since 2026-12-17: three layers (the record, the layout, stricter by choice), the loop of the work, the glossary                           |
| [`overview.html`](overview.html)                   | the same picture to open in a browser; `overview.md` holds the text                                                                                 |
| [`record.md`](record.md)                           | the contract of the one hard layer: what the record of a run holds, inputs, warnings and errors, replacing a run, the checksum, asking for a number |
| [`scenarios/header.md`](scenarios/header.md)       | what holds when a scenario does not say                                                                                                             |
| [`scenarios/catalogue.md`](scenarios/catalogue.md) | the scenarios and the answer format                                                                                                                 |
| [`scenarios/key.md`](scenarios/key.md)             | the expected answer per scenario and field, and the rule that decides it                                                                            |
| [`scenarios/coverage.md`](scenarios/coverage.md)   | which scenarios and model checks reach each rule row; the gaps                                                                                      |
| [`model/`](model/)                                 | the TLA model of the path, its configuration, and `run.sh` for all checks                                                                           |
| [`readings/README.md`](readings/README.md)         | each reading and model run: date, prediction, result, evidence                                                                                      |

The rule table, the scenarios, the model and the readings belong to the earlier design and rest: they are not kept up to date with the basis. Their reasons are in the notes: [the path](../../notes/2026-12-15-the-path.md), [the code of an area and the way into the paper](../../notes/2026-12-16-area-and-report-design.md), and [the simulation of the rules](../../notes/2026-12-16-path-rules-simulation.md).

Order of work today: a decision goes into `PLAN.md` and, where it concerns the record, into `record.md`; `overview.md` follows when the picture changes.
