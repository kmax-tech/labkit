# What the hooks cost: a stop takes 11 to 19 s and a commit 14 to 28 s in an area with an adopted result, and a quarter to a half of that asks git for an answer the hook already had

2026-12-07. A measurement, no change to labkit. The author asked what the chain of checks costs where it runs often, after its cost at an adoption was measured the same day (`TODO.md`, the fault pilot's follow-up). Measured on a local clone of a lab repo with fifteen areas (argmining27 at `c902101`), one area of 41 MB with an adopted result. In the cases measured, the chain runs at a stop or commit only when a changed path lies in an area with an adopted result. There a stop takes 11 to 19 s and a commit 14 to 28 s. Counted under main by a rule fixed beforehand, 27 to 55 % of that time goes to git calls that repeat an earlier call and get the same answer.

> **Corrected the same day.** The first version of this note gave higher times (a stop 20 to 25 s, a commit 28 to 34 s) and a higher estimate. Its scripts called the hooks' `main` directly, past `console.exit_with`, and so ran without the answers labkit already keeps for the length of one command (`console.one_command`). An independent reader found this. Every number below is from runs inside `one_command`, as the installed entry runs them. The same error was in the adoption's times; the corrected ones are in the `TODO.md` entry.

## When the chain runs

The stop and the commit pass every changed path to `report_check.hold_changed_paths`: at the stop the paths changed in the tree or committed in the session, at the commit the staged paths. In the cases measured, the chain (`chain_gaps`) ran once, for the one protocol with an adopted result whose area held a changed path, and not at all for an unchanged tree, a `README.md` at the repo's root or a note file in an area without an adopted result. A path outside an area can still reach one (a helper under `lib/` that an area imports, a report); such a case was not measured. The hooks before a Bash command and after a change ran no chain.

## Times

labkit `v0.117.0`, the repo's pin. Median of three calls each, minimum and maximum in brackets; one line appended to the named file.

| What changed                                             | before a command | after a change |                  stop |                commit | of it the chain (stop, commit) |
|----------------------------------------------------------|-----------------:|---------------:|----------------------:|----------------------:|-------------------------------:|
| nothing                                                  |           0.13 s |              – |    0.4 s (0.4 to 0.4) |                     – |                              – |
| a file outside every area                                |           0.14 s |         0.68 s |    3.8 s (3.5 to 4.1) |    4.3 s (4.1 to 4.7) |                              – |
| a note file in an area without an adopted result (18 MB) |           0.14 s |         1.00 s |    4.9 s (4.7 to 5.5) |    7.5 s (6.1 to 8.2) |                              – |
| a note file in the area with the adopted result (41 MB)  |           0.17 s |         0.62 s | 18.9 s (17.9 to 19.9) | 28.0 s (27.6 to 28.4) |                   9.5 s, 9.9 s |
| the analysis script in the area with the adopted result  |           0.22 s |         0.62 s | 13.9 s (13.1 to 14.6) | 20.3 s (19.3 to 25.0) |                   9.3 s, 9.6 s |

In the last two rows every stop and commit ended held, with one blocker: no analysis audit saw the area as it is. The added line is not the cause. The area is held at `c902101` without any change, in the clone and in the repo itself (`report-check`, exit 1): the area's stamp includes the labkit pin, which that repo raised from 0.116.0 to 0.117.0 on 2026-11-27, after the audit. A line in the area's `README.md` leaves the stamp as it is (`dee016c40b31` before and after). A stop and a commit that pass are in the next table.

A scenario with five areas with an adopted result did not run: under `v0.117.0` the hook after a change ended in a traceback at an area whose run records are of an older schema version (`RunConfigError`, exit 1). Replayed on the same state, main (`0.119.0`) ends that hook with exit 0 and no traceback, and names what it could not tell. What several such areas cost in one turn, against the stop's own limit of 90 s (`agent_hooks.STOP_BUDGET_S`), is therefore not measured and cannot be read off one area.

## What remembering more of git's answers could save

labkit keeps some git answers for the length of one command (`console.once_per_command` in `repo.py`: a blob's text and bytes, a scratch index, a commit's hash). The count asks what is repeated beyond that.

The rule, fixed in the plan before the count: a repeated git call is saveable when it only reads, its answer (output and exit status) equals that of the most recent equal call, and no git call that writes the same index lies between the two. `read-tree`, `update-index`, `add`, `rm`, `reset` and `apply --cached` write their index; `apply` without it, `checkout` and `stash` count as writing everything.

Two cases under main (`0.119.0`), three calls each, median with minimum and maximum. Held: the clone at `c902101` with one line added to the area's README. Passing: the state right after the adoption, the protocol changed and not committed.

| Case           |                  wall | git calls | of them repeats | saveable | not saveable |      seconds saveable | wall less these | seconds in other programs |
|----------------|----------------------:|----------:|----------------:|---------:|-------------:|----------------------:|----------------:|--------------------------:|
| held stop      | 18.4 s (18.2 to 18.5) |       565 |             424 |      424 |            0 |    8.5 s (8.3 to 8.6) |           9.9 s |                     4.2 s |
| held commit    | 27.9 s (27.7 to 29.5) |      1283 |             955 |      955 |            0 | 15.4 s (15.2 to 16.5) |          12.5 s |                     4.4 s |
| passing stop   | 10.8 s (10.3 to 12.8) |       236 |             151 |      151 |            0 |    2.9 s (2.6 to 3.7) |           8.0 s |                     4.2 s |
| passing commit | 14.0 s (13.3 to 14.8) |       456 |             302 |      302 |            0 |    5.1 s (4.8 to 5.5) |           8.9 s |                     4.3 s |

No repeat gave another answer than its earlier call, and none had a write to its index between. The rule itself was checked on four sequences whose classification is known (a plain repeat, a repeat after `git add` of a new file, a repeat after `git add` of an unchanged file, a read under a scratch index across a write to the repo's index); it classified all four as expected.

So keeping every git answer for the length of one hook call would take about 3 s off a passing stop and 5 s off a passing commit, and about 9 s and 15 s off held ones. The other programs are the area's own recomputation by its analysis script, work of the check itself; at a passing stop it is now the largest single part.

This is an estimate with these conditions:

- One area in one repo, four cases. A path through the hooks that they do not take can repeat a read across a write.
- A lookup is taken to cost nothing.
- The rule watches writes to an index. It does not watch a write to a tracked file or to a ref; the hooks were taken to make none, which was not checked call by call.
- That a repeat gets the same answer was observed in these runs, not derived.
- The commit hook was called from a shell, not by `git commit`. A real commit sets `GIT_INDEX_FILE` and other variables, which labkit passes on to every git call; counts and times of a real commit were not taken. Taken since: the counts are the same, the times lower ([note](2026-12-07-hook-git-reuse.md)).
- Why the held cases take longer than the passing ones was not separated: the two differ in the commit they stand on as well as in the outcome.

## Limits

- One repo, one area with an adopted result, three calls per case, on a scratch clone under `/private/tmp`, not in alternation with anything.
- Low repeat cost only. An area at high adds the freeze and the preflight record to the chain.
- The times of the first table are from `v0.117.0`, those of the second from main.

## Where the data is

Scripts, the tables of all hook calls, every call's output and the superseded runs from before the correction (`before-cache-fix/`) are kept outside this repo, with the lab's internal evidence (`2026-12-07-hook-runtime/`).
