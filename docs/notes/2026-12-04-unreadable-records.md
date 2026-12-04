# A run record that does not read: three separate faults — 2026-12-04

Status: built on 2026-12-04, unreleased. Decided by the author on 2026-12-04 after a probe; what was left as it is stands under "Left unchanged".

A lab whose pin moved to 0.119.0 could not commit: areas measured under an older labkit carry run records of schema 4, which 0.119.0 does not read. The same hook output ended in a traceback, and the hook checked a protocol copy under `data/`. The first reading took the three for one fault with one cause. A probe on a lab built by `docs/examples/count-walkthrough.sh` showed three causes that share nothing but the occasion.

## What the probe showed

One area, one adopted run, one report with a result block; labkit `479b1590`. "Old protocol" is `standard = "0.26"` in the head, "old run" is `schema_version` 4 in `config.json`, both committed past the hook as the state an older labkit leaves.

| Case                                                         | Before                                                      | After                                        |
|--------------------------------------------------------------|-------------------------------------------------------------|----------------------------------------------|
| Unrelated commit, old run                                    | held, 3 blockers                                            | passes; one line names the run               |
| Unrelated commit, old protocol, current run                  | passes                                                      | passes                                       |
| Commit changes an input of the area with the old run         | held, with the text of the unrelated commit                 | passes; the same line (the price, see below) |
| Commit changes an input of a current area                    | held: "is not the bytes the run read"                       | held                                         |
| `report-check`, `finalize`, `labkit-next` on the old area    | refused, exit 2                                             | refused, exit 2                              |
| Commit of a report whose block shows the old run's number    | blocker "cannot be rendered", then a traceback              | the blocker, no traceback                    |
| Commit of that report, the current record damaged            | traceback                                                   | held, no traceback                           |
| Unrelated commit, current record damaged                     | held, with the file and the way out                         | held                                         |
| Commit that edits a current record's schema field            | held: "the closed run's config.json (changed) … since HEAD" | held                                         |
| Commit that edits a current protocol's standard field        | held: the head's MUST check                                 | held                                         |
| Commit adds a protocol copy under `data/`, complete          | held: duplicate protocol id                                 | passes                                       |
| Commit adds a protocol copy under `data/`, a MUST field open | held: the field                                             | passes                                       |

## The three causes

**The traceback.** `runs.read_data` raises `RunConfigError` for a record that does not read, damaged or of another schema version alike. Its docstring promised `None`, and of sixteen callers that guard it fifteen caught only `ArtefactError`, the error of the `data=` table. The fault was never about old formats.

**The held commit.** `scope_sha.reached_from_outside` counted an area as touched whenever the adopted run's record did not read, whatever the cause. The reason behind it — whether the run read the changed path cannot be told, so the gate is the safer answer — holds for damage. It does not hold for a record another labkit wrote: that record is whole, and the lab's rule is that such a run is reproduced with the labkit that wrote it, at its own commit, where its inputs lie as it read them.

**The protocol copy.** The commit hook chose protocols by file name; every other command leaves out `repo.SKIP_DIRS`.

## What was built

- A failed read ends in a finding or a refusal. `files.Unread` is the base of `files.ReadError` and `runs.RunConfigError`; `console.exit_with` turns one that no check caught into a refusal with exit 2. `claude-hook` gives exit 1 instead, as it did with the traceback: exit 2 there would block a stop or a run on every turn for a check that could not run. `report_hold.drawn_citations` and `report_review_inputs.sources_text` catch the unreadable record.
- `RunConfigError` did not become a `ReadError`. The sites that derive "check not executable" from a read's cause (`gate.outcome_of_failed_read`) would then report a refused access to `config.json` differently — a change of what findings say, and no by-product of a traceback fix.
- An adopted run whose record names another schema version gives no input to the reach (`scope_sha.adopted_inputs`); `scope_sha.inputs_not_compared` names it, and the commit hook prints one line per run. A record without an integer `schema_version` stays a failed read: an emptied record cannot be told from one written before versions.
- The commit hook selects with `repo.is_protocol_path`, which the committed state's listing uses too.

## The price, decided

A commit that changes an input of a run of another schema version is not held: the input list stands in the record this labkit does not read. Reading it would be a reader for an old format, which the repo does not carry. The line the hook prints says that the comparison did not happen; it claims no check.

An edited schema field does not lead out of the gates this way. The edit is a change inside the area, which reaches the area by its own path, and the hold on a closed run's changed record reads git, not the record.

## Left unchanged

- A report whose block shows a number of a run of another schema version is held at every commit of that report. A state "a number of labkit X, not checked here" that warns would be a new contract; it waits for a lab that is stuck on the hold.
- Thirteen further callers of `read_data` catch only `ArtefactError`. Whether an unreadable record reaches them was not probed; since the refusal at the entry they no longer end in a traceback.
- `hook_post_change.wants_check` and one place in `report_check.hold_changed_paths` still select a protocol by name alone.

## Evidence

The script and every command's output, before and after, lie in the internal evidence repository under `2026-12-04-unreadable-records-probe/` (seventeen cases after, fourteen before). An independent reader (`code-clarity`) read the diff before the commit; two of its five findings were faults of the first version and are in what was built: a record without a schema version had counted as another schema, and the refusal's exit 2 would have blocked every stop.
