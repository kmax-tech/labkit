# Coarse inventory: today's labkit against the three layers

2026-12-17. Step 4 of `docs/design/path/PLAN.md`, the coarse pass. It asks how much of labkit 0.122 each layer of [the overview](../design/path/overview.md) needs. Nothing is built or removed.

**How it was made.** The session assigned each of the 150 modules under `labkit/` (without the `__init__.py` files) to one group, from the first sentence of the module's docstring and its name. No module's code was read for this. The lines are counted at HEAD. A module counted under "no case left" can hold parts a smaller labkit still needs, and the other way round; the shares say where the code is, not what a rewrite would delete.

## The shares

| Group                            | What it holds                                                                                                                             | Modules | Lines  | Share  |
|----------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------|---------|--------|--------|
| Layer 1: the record              | writing a run, reading a run folder, checksums, the code of a run, a run held to its own record                                           | 28      | 12 257 | 14.9 % |
| Run mechanics                    | model backend, answer cache, resumable output, endpoint lock; independent of the redesign                                                 | 9       | 4 383  | 5.3 %  |
| Layer 2: the layout              | stamping a repo and its areas, the protocol's text fields, README and note checks, the pin                                                | 11      | 4 663  | 5.7 %  |
| Layer 3: stricter by choice      | the audits and what they read, promises and criteria, the mechanical code checks, the stamp of audited code, the one next step of an area | 26      | 16 709 | 20.3 % |
| No case left in the simple model | the gates that block, holds, adoption, decisions on findings, reviews of decisions, handovers, hooks                                      | 60      | 35 665 | 43.3 % |
| labkit's own upkeep              | the generated overviews of checks, stations and rules; the usability probes                                                               | 16      | 8 775  | 10.6 % |
| Total                            |                                                                                                                                           | 150     | 82 452 |        |

Layers 1 and 2 with the run mechanics are 21 303 lines, 26 % of the package. The tests (102 929 lines, 4 926 test functions) were not assigned.

The author moved one thing on 2026-12-17: asking labkit for the next step of an area stays, as guidance (`labkit-next`). It is counted under layer 3. Today it reads the gates; what it reads in the simple model is open.

## The gates

| Gate today                              | In the simple model                                                                                          |
|-----------------------------------------|--------------------------------------------------------------------------------------------------------------|
| `preflight`, before freezing a protocol | layer 3: the mechanical code checks and the audit stay as feedback before a run; nothing is frozen by a gate |
| the start of a run (`start_check`)      | layer 1 keeps what the record needs to be written; every other refusal becomes a warning or goes             |
| opening a run (`runlog.Run`)            | layer 1, as it is                                                                                            |
| `finalize`, after a run                 | layer 1 keeps the completion of the record and the checks of a run against its own record; the holds go      |
| `report-check`, before a number leaves  | replaced by the lookup of layer 1; on the stricter way the lookup adds the facts of layer 3                  |

## The ways out

Of the 21 ways out in [the inventory of ways out](2026-12-15-ways-out-inventory.md), 19 lead out of a block that the simple model does not have: nothing blocks but a number without a recorded run, and its remedy is to run the code. Two describe something that stays:

- A run that reads the stored answers of an earlier run and evaluates them again (way out 19) is an ordinary run of layer 1 that names its source run.
- The link from a confirming measurement to its exploration (way out 21) is a fact of layer 3.

## Which module went where

- **Layer 1:** `run/` runlog, runlog_command, code_repos, provenance, input_origins, detached; `formats/` runs, run_index, run_starts, run_code, digests, files, jsonl, tree_changes, answer_reading, repo, console, shell, machine_config, requirements, commands; `checks/` file_record_check, kept_number_check, row_check, origin_check, model_check; `tools/` params, run_diff.
- **Run mechanics:** `run/` batch, llm, llm_backends, llm_cache, llm_specs, endpoint_lease, lanes, served_instrument, profile.
- **Layer 2:** `tools/` scaffold, area_numbers, protocol_cuts, protocol_edit, repo_check; `formats/` markdown, protocol_fields, prompts, timebox; `checks/` readme_check, notes_check.
- **Layer 3:** `gates/` audit, audit_prompt, audit_reply, audit_call, next_step; `tools/next_command`; `checks/` code_check, code_scan, gate_label_scan, import_check, intent_check, prompt_check, recheck, run_code_check, data_counts; `formats/` promises, protocol_block, criterion_bar, reference, exploration_link, scope_sha, findings, finding_line, audit_files, audit_records, protocol_check.
- **No case left:** every other module of `gates/`; `run/start_check`; `formats/` answering_run, area_state, attempts, audit_gaps, comment_blocks, decision_history, evidence, exploration_state, failed_attempts, finding_decisions, finding_limits, followup, gate, handovers, protocol_history, protocol_then, report_reviews, required_check, reviews, standard_contract, deliverable; `checks/` audit_binding, protocol_report, protocol_runs, report_blocks, report_review_inputs, result_render; `tools/` adopt, protocol_fill, protocol_result, protocol_step, protocol_evidence, protocol_exploration, report_command.
- **Upkeep:** `tools/` check_inventory, check_overview, gate_stations, method_receivers, rules_map, test_inventory, calltree; `formats/rules`; all of `probes/`.

## What the count does not show

- How much of layer 3 is needed once an audit is feedback with one firm question. The 15 792 lines include the full protocol contract and the stamp of audited code.
- Which labs use which part. The pinned labs keep their version either way.

## What the core imports

Read statically from the `import` lines on 2026-12-17, with the assignment above; an import inside a function counts like one at the top.

| Starting from                         | Modules it reaches | Lines  | Of these outside the record, the layout and the run mechanics                  |
|---------------------------------------|--------------------|--------|--------------------------------------------------------------------------------|
| reading a run (`formats/runs.py`)     | 10                 | 6 633  | 1 352 (the protocol's TOML block)                                              |
| the model backend (`run/llm.py`)      | 15                 | 9 071  | 1 352 (the same module)                                                        |
| writing a run (`run/runlog.py`)       | 56                 | 33 482 | 21 018, through the start check, the answering run and the standard's contract |
| stamping a repo (`tools/scaffold.py`) | 102                | 61 461 | 43 082                                                                         |

Reading a run and calling a model stand almost alone. Writing a run and stamping a repo pull in most of the package. Of the 48 modules counted under the record, the layout and the run mechanics, 22 import a module outside these groups; for 8 of them the only such import is `formats/gate.py`, the type a check reports a finding with, which a smaller labkit would keep in some form.
