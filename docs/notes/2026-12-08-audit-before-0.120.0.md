# Audit before 0.120.0: the state holds; what remains is two wrong sentences in the agent's instructions, a few doubled readers, and wording

2026-12-08, at the author's request before the release, on `a8454e2f` with the changelog heading set. An audit reports; nothing was fixed. Three readers that did not write the code read in parallel: one read the package's diff since `v0.119.0` for places a newcomer misreads (the `code-clarity` agent), one checked the documentation against the code, one looked for the same logic in two places. The session opened every place named below before it went in. The two long reader reports are kept with the lab's internal evidence (`2026-12-08-audit-before-0.120.0/`).

## What was established first

- All 155 modules import from a clean copy of HEAD (`git archive`).
- The repo's fast check tier (ruff, format, pyright, the suite without the end-to-end scenarios) ended with exit 0 on this state. The whole suite ran with exit 0 on the commit before HEAD (`64469f9e`, 5004 passed, 1 skipped); on HEAD itself only its author's commit message says so. The release recipe runs it again.
- The tree carries one open change (the changelog heading) and untracked files of other sessions, which were left alone.
- The documentation reader ran `--help` of all 22 console commands (exit 0 each) and the README's quick-start commands in a throwaway lab, resolved the layer table of `docs/architecture.md` against the 149 modules in both directions and the 33 rows of its public API against the names and signatures.

## Findings a user or an agent in a lab repo can meet

- **The guide says an exploratory protocol still owes its criterion; the code and the stamped instructions say it does not.** `labkit/docs/agent-guide.md:48` ("Neither `low` nor `exploratory` removes the criterion") against `standard_contract.criterion_owed` (`labkit/formats/standard_contract.py:203`) and `labkit/templates/AGENTS.md.template:15` ("owed if confirmatory, optional if exploratory"). An agent reads two answers.
- **The instructions send every kind through `scripts/00_prepare.py` for the data counts; a computation has no such script.** `labkit/docs/agent-guide.md:68` and `labkit/templates/AGENTS.md.template:75` ("Never type a count") against `labkit/tools/scaffold.py:28`: a computation is stamped with `01_measure` and `02_analyze` only, and `protocol-fill --data-counts` ends there with exit 2 naming the missing script. The repo's own walkthrough types the count (`docs/examples/count-walkthrough.sh:45`).
- **A fresh area whose entry script has a non-ASCII name loses its copy of the untracked sources without a word.** `labkit/run/provenance.py:640` lists untracked files in git's text form, which quotes such a name, so the entry script is not found in the list and the function returns nothing; a failed git call returns nothing too. The other listing of the same question reads the NUL-separated form and raises (`labkit/run/code_repos.py:166`).
- **`codex-hook` still ends with exit 2 for a failed read other than the machine's settings.** `labkit/gates/codex_hooks.py:101` catches `MachineConfigError` only, `labkit/gates/claude_hooks.py:41` also `files.Unread`; the reason the Claude adapter gives for exit 1 holds for Codex alike. The Codex docstring says so; a reader of one file predicts the other wrongly.
- **The estimator skeleton carries its own copy of the measuring script's command line, already without one refusal.** `labkit/templates/measure-estimator-script.py.template:1010` against `lanes.Lanes.main` (`labkit/run/lanes.py:310`): the copy lacks the refusal for a missing items file, so `--show` and `--probe` there pass on no items.
- **A resumable output is rewritten in place when its torn last line is cut.** `labkit/run/batch.py:446` uses `write_text`, not `files.write_atomic`, which `docs/one-home.md` names as the home for every file a run leaves; a kill during the rewrite leaves the file shorter than the rows it kept.
- **At a stop and in `report-check`, an adopted run of another schema version narrows the gate without a line.** Only the commit hook prints which run was not compared (`labkit/gates/agent_hooks.py:510`); the docstrings in `labkit/formats/scope_sha.py:445` and `:535` read as if every caller told it, and the sentence "unreadable means touched" beside them no longer holds for this case.

## Where a reader misreads, with no effect on a result

- `labkit/formats/machine_config.py:64`: "The file need not exist" — it must when `LABKIT_CONFIG` names it.
- `labkit/gates/claude_hooks.py:31`: exit 1 means "held" for the commit hook, "none made the run" for `sessions`, and "checks skipped, work goes on" for the stop and the hook before a command; the help line lists it once.
- `labkit/gates/agent_hooks.py:453`: "its gates tell the record themselves" names no gate.
- `labkit/formats/scope_sha.py:538`: the Raises clause for a damaged run record is garbled.
- `labkit/gates/finalize.py:65`: the module docstring says provenance at repeat cost low only; the code holds the recorded bytes at high (`:1375`), as `docs/workflow.md:78` says.
- `docs/stagekit-areas.md:96` names two public names of `recheck`; `docs/architecture.md:142` lists three.
- `labkit/templates/AGENTS.md.template:27` quotes `next: nothing`; the command prints two spaces after the colon (`labkit/gates/next_step.py:137`).
- `protocol-check --help` and `usability --help` open with their module's name; `codex-hook --help` gives no exit codes; `README.md:194` writes `COMMAND` where `labkit-calltree --help` writes `TARGET`.

## The same logic in two places, without an effect seen today

`docs/one-home.md` holds: 22 claimed homes were checked by search, 19 without a bypass the home test would miss. What remains has shapes that test has no rule for.

- Copies that already differ: the one-line `key = "value"` pattern for a rewrite in place (`labkit/tools/protocol_edit.py:479`, `labkit/formats/audit_records.py:643`, narrower in `labkit/tools/protocol_result.py:54`); the two readers of a review record (`labkit/formats/reviews.py:237`, `labkit/formats/report_reviews.py:597`); the JSONL reader written out in both prepare skeletons without the `_meta` rule (`labkit/templates/prepare-script.py.template:76`); which files of a directory count (`labkit/run/provenance.py:316` recursive, `labkit/templates/measure-quick-script.py.template:70` top level only); the accuracy against permuted gold in two skeletons (`labkit/templates/measure-script.py.template:236`, `labkit/templates/measure-estimator-script.py.template:808`); the placeholder test of the Recorded results field by its own pattern (`labkit/checks/recheck.py:670`).
- Reader only: "run git and raise with git's message" written out at 31 call sites beside `repo.git`; the row keys `_prov` and `_instrument` as literals at 13 sites; the adapter's name defaulting to `claude-hook` in shared hook code, which names it under Codex too (`labkit/gates/hook_session.py:108`); a second, narrower shape of an area name (`labkit/checks/import_check.py:74`) and of a protocol file name (`labkit/gates/hook_pre_run.py:93`); the rule-id families by hand once (`labkit/formats/rules.py:368`); two readers of `models.toml` under a comment that claims one (`labkit/run/llm.py:203`, `:305`); `X.Y.Z` spelled five times.
- Solved well: the three hook checks, the project directory and the installer's merge are shared by both adapters; hex shapes, verdict lines and the JSON reads of a run were opened and answer different questions each.

## Limits

- No run with a model, no `finalize` on a real run, no audit call: statements about behaviour after a run were read against code and messages, not executed.
- The clarity reader read the diff since the last release, not the whole package; code older than `v0.119.0` was read only where the other two readers went.
- Not read: `labkit/docs/protocol-field-guide.md`, `docs/chain.md`, `docs/promise-block.md`, `docs/protocol-run-binding.md` beyond their anchors; the prose of the layer sections of `docs/architecture.md` beyond its names.
- Whether a person can follow a stamped experiment area was not tested; that needs a reader on a real area.
