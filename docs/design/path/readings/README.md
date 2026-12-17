# Readings and model runs

Each scenario reading: an agent that reads only the notes answers the scenarios; the session compares the answers with the key fixed before. The results and what was decided from them are in [the simulation note](../../../notes/2026-12-16-path-rules-simulation.md); the agents' answers, the scenario and key versions as run, Codex's reviews and the model logs are in the evidence repo under `2026-12-16-path-rules-simulation/`.

| Reading | Date       | Scenarios | Prediction (fixed before)                   | Result                                                                                                        | Evidence folder             |
|---------|------------|-----------|---------------------------------------------|---------------------------------------------------------------------------------------------------------------|-----------------------------|
| 1       | 2026-12-16 | 13        | —                                           | status 13 of 13; 12 needed interpretation                                                                     | `cases/`, `answers.md`      |
| 2       | 2026-12-16 | 13        | at most 6 interpreted, status at most 1 off | status 13 of 13; 9 interpreted                                                                                | `scenarios-after-table/`    |
| 3       | 2026-12-17 | 13        | at most 4 interpreted                       | status 13 of 13; 12 interpreted (partly the test's fault)                                                     | `scenarios-third-reading/`  |
| 4       | 2026-12-17 | 20        | status 20 of 20; at most 3 unclear by rules | status 18 of 20, 2 left open; 5 unclear by rules, 3 real gaps in scenarios                                    | `scenarios-fourth-reading/` |
| 5       | 2026-12-17 | 42        | [5-plan.md](5-plan.md)                      | [5-result.md](5-result.md): status 40 of 42; 10 unclear by rules besides the quality check, against at most 4 | `scenarios-fifth-reading/`  |

| Model run  | Result                                                                                               | Evidence folder                                                 |
|------------|------------------------------------------------------------------------------------------------------|-----------------------------------------------------------------|
| 2026-12-16 | first model, then after the decisions; a repair gap and a selection gap found and fixed              | `tlc/`, `tlc-after-decisions/`, `tlc-repair/`, `tlc-rule-gaps/` |
| 2026-12-17 | deviation 3 never blocks; a criterion changed after the test never confirmed (red first, then holds) | `tlc-2026-12-17/`                                               |

Next: the author decides the rule points of reading 5; the scenario gaps of 26, 29 and 30 are fixed in the catalogue.
