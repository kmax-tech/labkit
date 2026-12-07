# What the hooks cost: the stop and the commit take 20 to 34 s in an area with an adopted result, most of it in repeated git calls

2026-12-07. A measurement, no change to labkit. At an adoption, the chain of checks costs 14 s more than the closing check alone, once per result (measured the same day; `TODO.md`, the fault pilot's follow-up). The author asked what the same chain costs where it runs often. Measured on a local clone of a lab repo with fifteen areas (argmining27 at `c902101`, labkit `v0.117.0`, its pin), one area of 41 MB with an adopted result. The chain does not run at every stop and commit: it runs for each area with an adopted result in which a changed path lies. There a stop takes 20 to 25 s and a commit 28 to 34 s. About three quarters of that time is git processes, and two thirds of those calls repeat an earlier call exactly.

## When the chain runs

The stop and the commit pass every changed path to `report_check.hold_changed_paths`: at the stop the paths changed in the tree or committed in the session, at the commit the staged paths. The chain (`chain_gaps`) then runs once per protocol with an adopted result whose area holds one of these paths. A stop on an unchanged tree, a change outside every area and a change in an area without an adopted result run no chain. The hooks before a Bash command and after a change run none either.

## Times

Median of three calls each, minimum and maximum in brackets; one line appended to the named file.

| What changed                                             | before a command | after a change |                  stop |                commit | of it the chain (stop, commit) |
|----------------------------------------------------------|-----------------:|---------------:|----------------------:|----------------------:|-------------------------------:|
| nothing                                                  |           0.12 s |              – |    0.4 s (0.4 to 0.8) |                     – |                              – |
| a file outside every area                                |           0.13 s |         0.76 s |    4.2 s (4.1 to 4.2) |    4.4 s (3.7 to 5.9) |                              – |
| a note file in an area without an adopted result (18 MB) |           0.13 s |         0.63 s |    4.6 s (4.5 to 4.7) |    6.4 s (6.2 to 6.8) |                              – |
| a note file in the area with the adopted result (41 MB)  |           0.14 s |         0.67 s | 24.8 s (24.4 to 26.3) | 34.1 s (33.4 to 37.9) |                 14.9 s, 16.7 s |
| the analysis script in the area with the adopted result  |           0.17 s |         0.69 s | 20.3 s (20.2 to 21.4) | 27.6 s (26.6 to 30.2) |                 15.5 s, 16.5 s |

In the last two rows every stop and commit ended held, with one blocker: the change left the area without an analysis audit that saw it as it is. A stop or commit that passes was not measured.

The stop's own limit is 90 s (`agent_hooks.STOP_BUDGET_S`, 30 s under the 120 s the harness gives the hook). At 20 to 25 s per area, a turn that changes four areas of this size with an adopted result would reach it. This is an estimate from one area. The scenario with five such areas did not run: under `v0.117.0` the hook after a change ended in a traceback at an area whose run records are of an older schema version. Whether main does the same was not checked.

## Where the time goes

One stop and one commit each, the note file changed in the area with the adopted result, every `subprocess.run` timed.

| Hook, labkit           |   wall | git calls | seconds in git | other programs | git calls that repeat an earlier one |  their seconds |
|------------------------|-------:|----------:|---------------:|---------------:|-------------------------------------:|---------------:|
| stop, `v0.117.0`       | 25.6 s |       901 |         18.4 s | 2 calls, 4.5 s |                          not counted |              – |
| commit, `v0.117.0`     | 35.5 s |      1607 |         28.4 s | 2 calls, 4.3 s |                          not counted |              – |
| stop, main `0.119.0`   | 30.6 s |       957 |         22.8 s | 2 calls, 4.3 s |                           654 of 957 | 12.1 of 20.2 s |
| commit, main `0.119.0` | 37.5 s |      1664 |         29.8 s | 2 calls, 4.6 s |                         1174 of 1664 | 20.6 of 32.0 s |

The counts of repeats come from a second run of each hook under main, with its own git seconds. A call repeats an earlier one when arguments, working directory, stdin and the git variables given are equal. All repeats are calls that only read (`rev-parse`, `log`, `show`, `ls-files` lead). The two other programs are the recomputation by the area's analysis script and its like: work of the check itself.

So the check's own work is the smaller part. A git process costs about 20 ms here, and one hook starts 900 to 1700 of them. A profile of the stop under `v0.117.0` shows the same from the other side: the area's state (`area_state.state_of`) is built 48 times in one stop, the held state (`report_hold.held_state`) 55 times, and `repo.commit_of` asks git 195 times.

The repeated calls bound what a memory of git's answers within one hook call could save under main: about 12 s of a stop that takes about 31 s, and about 21 s of a commit that takes about 37 s. The bound is not a prediction. Between two equal reads a write can lie (the hooks build a scratch index with `read-tree`, `apply` and `write-tree`), and then the second read is owed; this count does not look at that. `repo.py` already keeps some answers per command (`console.once_per_command`); which calls escape it was not traced.

## Limits

- One repo, one area with an adopted result, three calls per case, on a scratch clone under `/private/tmp`, not in alternation with anything.
- Low repeat cost only. An area at high adds the freeze and the preflight record to the chain.
- The tallies and the profile are single runs; the profile's times include the profiler.
- Only held stops and commits in the area with the result.

## Where the data is

Scripts, the table of all hook calls, every call's output and the tallies are kept outside this repo, with the lab's internal evidence (`2026-12-07-hook-runtime/`).
