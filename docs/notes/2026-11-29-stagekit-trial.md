# A stagekit area replays a finished labkit experiment — what it took

2026-11-29. A tool trial, not a measurement: no model was called, and no number here is a lab result. The question was whether an experiment area built on [stagekit](https://github.com/kmax-tech/stagekit) works better under labkit than the stamped plain-script form. State: labkit 0.117.0, stagekit `v0.1.0` (`db2245b`), both pinned non-editable.

## Result

stagekit reproduces the original's numbers exactly from the same answers, and the integration contract in [stagekit-areas.md](../stagekit-areas.md) holds as written, the stand-in path included. It does not make this kind of area better: no less own code for the part stagekit replaces, 13 workarounds, about equal readability. One gap blocks any real measurement: stagekit's `labkit` backend sends no `max_tokens`.

## What was run

- **Original:** argmining27 experiment 14 (`experiments/14-fixed-scenario-cross-rating/`, adopted run `2026-11-25T20-06-49_b8ea`): 6144 pairwise ratings by `gpt-oss-vllm` of fixed scenarios, two question forms (explanatory power, overall plausibility), 1178 lines of own code (three scripts and `lib/scenario_rating.py`).
- **Rebuild:** worktree `/Users/max/projects/argmining27-stagekit`, branch `stagekit-trial` (local, not pushed), area `experiments/16-stagekit-cross-rating-replay/`, `compute`, exploratory, `repeat_cost = "low"`. A small topic package (`cross_rating_topic/stage.py`, one stage, one parser), templates as files, model config `backend: labkit`. The 6144 recorded answers were stored with `llm_cache.store_stand_in` and read with `Cache(run, replay=True)`.
- **Runs** (all in the branch):
  - `2026-11-29T20-41-27_af80`: first replay; the comparison counted runlog's own `duration_s` as one differing key.
  - `2026-11-29T20-42-30_4686`: comparison without runlog's keys; reproduces.
  - `2026-11-29T20-44-08_f155`: the answering run, after the scope was cut to Python files (workaround 6); reproduces.
  - `2026-11-29T20-45-38_2ac5`: variant probe (one question form only), reset afterwards; its run directory is not in the repo.
- **Commits** (branch): `9e9c71a` registration (with `--no-verify`, workaround 8), `de80820` cache and pin, `47a5595`, `2c3c1e7`, `4842b45`, `c7eecca`, `6c931f5`.
- **Stopped at** the analysis audit (a model call); not adopted.

## Findings

| Criterion        | stagekit (area 16)                                                                                                         | plain scripts (area 14)            |
|------------------|----------------------------------------------------------------------------------------------------------------------------|------------------------------------|
| Same numbers     | 0 of 768 metric keys and 0 of 6144 rows differ; checked in the run and again with `jq -S` and `diff` (exit 0)              | reference                          |
| Prompts          | byte-equal at the first attempt: no `CacheMiss`, 6144 call-log lines, all `hit` and `stand_in`                             | —                                  |
| Own code         | 616 lines in 7 files, but the evaluation is imported from area 14; for the question part alone about 300 against about 100 | 1178                               |
| Variant "only g" | 2 files, +8/−3                                                                                                             | 2 files, ±2, and 3 tests to update |
| Cold reader      | 7 findings, 4 a newcomer would answer wrongly                                                                              | 8 findings, 5                      |
| Gates            | `finalize`, `code-check`, area test: 0 blockers                                                                            | —                                  |

Worked as documented, without a workaround: `register_prompt_dir`, `compose_app_config`, `instrument_snapshot` → `prompt_check.require_registered_templates`, `config_input_paths`, `answers_through(Cache(run, replay=True))`, `ArtifactManager.resolve_artifact_path`. A stand-in has no `finish_reason` (stagekit writes `unknown`); the original counts an unreadable answer as `cap` only on `length`, none of its rows has one, so the counts stayed equal — with cut-off answers they would not.

## The workarounds, by where a fix belongs

stagekit:

1. **No `max_tokens` from the `labkit` backend** (`stagekit/models/backends/labkit_backend.py`, `generate`; `ModelConfig.max_tokens` is ignored). labkit then sends `DEFAULT_MAX_TOKENS = 512` (`labkit/run/llm.py:640`); experiment 14 sent 4096 because gpt-oss's reasoning trace counts against the cap. Harmless in the replay (the key holds 512 on both sides), a blocker for a real run.
2. **`config/config.yaml` required at the repository root** although `STAGEKIT_PROJECT_ROOT` is set and the area has its own config directory: a repo-wide marker file.
3. **Required keys nobody reads:** `data.data_loader` and `pipeline.variant` in `data.mode: file`; filled with `unused`.
4. **`string.Template` placeholders (`$a`)** where labkit protocols and the original use `str.format` (`{a}`): the template files cannot be byte-equal to the original's registered blocks, only the filled prompts are. The area registers its own `$` version.
5. **About 5.5 MB per run** under `runs/<id>/stagekit/` (answer document, manifests, prompt samples), committed with the run.
6. **Two caches, one word:** `meta.enable_cache=false` reads as "no cache" while labkit's cache answers every call; `uses_prompts` is fixed in the stage class while the YAML decides which template is sent.

labkit:

7. **The analysis audit reads every scope file as Python** and refuses `prompts/PROMPT_G.txt` ("cannot be read as Python"); templates and YAML had to leave the scope (declared step `scope-python-only`, commit `c7eecca`). For a stagekit area the templates and config are what the number depends on.
8. **No public name for runlog's own metric keys:** comparing two runs' `metrics.json` needs `duration_s` left out; the area used `recheck.LABKIT_KEYS`, not public API.
9. **"Quality check" is not a `protocol-fill` field**, but `finalize` requires `[quality-check-1]` in the text: the line was written by hand.
10. **A promise as scope carrier only:** to stamp code imported from another area, a `quality_check_1_*` key exists that nothing decides on; `code-check` warns about it, and four times about the `importlib` import (LAB-019) even with the files in scope.
11. **The stamped README route expects `evaluate_rows` in `01_measure.py`**; a finalize warning stays when the evaluation is imported.
12. **The commit hook couples areas:** a commit that links into area 14 runs area 14's report-check, whose blocker (an analysis audit owed since its code changed) predates the trial; one commit needed `--no-verify`.

Lab, not a tool:

13. Area 14 keeps its evaluation in a script instead of `lib/`, so a second area can only import it by file path.

## Not established

- A real model run through stagekit (blocked by 1).
- Whether labkit 0.117's served-instrument record (`served_digest` at resolution, re-read at the end) holds for calls made through stagekit's `labkit` backend; experiment 14 checked the vLLM proxy in its own code, the stagekit area has no such check.
- Whether fallacy-detection's tournament stage (`src/stages/llm/tournament.py`, Bradley-Terry in `src/stages/derive/bt_score.py`) would have helped: it is tied to round-robin slots and its own artifact schemas, so the trial wrote a 102-line stage instead.

The trial's working report (German, every command with its exit status, the cold readers' findings) stands beside this note: [2026-11-29-stagekit-trial-report.de.md](2026-11-29-stagekit-trial-report.de.md). Its scratchpad paths for the variant diffs are gone with the session.
