# Reusing git answers within one hook call: the same calls under a real `git commit`, a rule by what an answer reads, and 15 to 42 % of the hook's time

2026-12-07. A measurement and a trial outside labkit, no change to labkit. It follows the [count of the same day](2026-12-07-hook-runtime.md), which estimated what reusing git answers within one hook call could save and left open what a real `git commit` does and which answers are safe to reuse. The author ordered both settled before any build (`TODO.md`, the row on reusing git answers within one hook call). Under a real `git commit` the hook makes the same git calls as from a shell, and every repeat gets the same answer. A rule that sorts each answer by what it reads reuses 74 to 95 % of the repeats and took 15 to 42 % off the hook's time in the trial, on a busy machine; in the cases measured no reuse changed what the hook printed or its exit status. A side finding weighs as much for the stop: on this machine each git call costs about 12 ms more from a shell than under `git commit`, because `/usr/bin/git` is a stand-in that looks up the real program every time. Measured on the hooks, calling the real program takes 3.5 s off a passing stop and 7.6 s off a held one, and nothing off a real `git commit`.

## What was measured

Two clones of a lab repo with fifteen areas (argmining27), one area of 41 MB with an adopted result, as in the count before. *Held*: the clone at `c902101`, one line added to the area's `README.md`; stop and commit end held, with one blocker. *Passing*: the clone at `1549793`, right after the adoption, the protocol changed and not committed. labkit main (`0.119.0`, commit `3974798d`).

Each clone's `.venv/bin/claude-hook` is a stand-in that starts labkit main's installed `claude-hook` and notes the time, and `core.hooksPath` points at the repo's own `.githooks`, so `git commit` starts the hook as it does in the lab. Four ways of calling, each held and passing:

- the stop, with the event on stdin;
- the commit hook from a shell, as the count before called it;
- `git commit` after `git add`;
- `git commit -- PATH`, the form the author's rules prescribe. git gives the hook an index of its own there.

## Under a real `git commit` the hook makes the same calls

One recorded call per case: every git call with its arguments, working directory, `GIT_*` variables, answer and time.

| Case           | git calls | of them repeats | repeats with another answer |
|----------------|----------:|----------------:|----------------------------:|
| held stop      |       565 |             424 |                           0 |
| held commit    |      1283 |             955 |                           0 |
| passing stop   |       236 |             151 |                           0 |
| passing commit |       456 |             302 |                           0 |

The three ways of calling the commit hook give the same counts, held and passing. What differs is the environment: `git commit` sets `GIT_INDEX_FILE` (`.git/index`, or with a path the absolute `.git/next-index-<pid>.lock`), `GIT_EXEC_PATH`, `GIT_PREFIX`, `GIT_EDITOR` and the author variables, and labkit passes them on to every git call. The counts of the earlier note stand for a real commit.

## What an answer reads, and what changes it within one hook call

Each repeat was sorted by the most changeable thing its answer reads.

| What the answer reads                                                                               | held stop | held commit | passing stop | passing commit |
|-----------------------------------------------------------------------------------------------------|----------:|------------:|-------------:|---------------:|
| only objects named by a full hash (`merge-base <sha> <sha>`, `diff <sha> <sha>`, `show <sha>:path`) |       116 |          95 |           65 |             65 |
| where the repository is (`rev-parse --git-dir`)                                                     |        20 |         142 |           14 |             24 |
| what HEAD names (`rev-parse HEAD`, `log -- path`, `show HEAD:path`)                                 |       283 |         230 |           70 |             71 |
| the index (`show :path`, `ls-files` of tracked paths, `diff --cached`)                              |         0 |         482 |            0 |            141 |
| files of the working tree (`status`, `ls-files --others`)                                           |         5 |           6 |            2 |              1 |

Three things can change an answer between two equal calls of one hook.

- **labkit's own process.** In the eight recorded calls it wrote no tracked file, no ref and not the repo's index (read before and after, see the next point). For the index git hands the hook with `git commit -- PATH` (`.git/next-index-<pid>.lock`) this rests on less: that file was not read before and after; no file opened for writing by the hook's process and no writing git subcommand named it. It wrote scratch indexes in a temporary directory (`read-tree`, `apply --cached`, `write-tree` under a `GIT_INDEX_FILE` of its own), the ignored lock files `.runs.tsv.lock` in the areas, and at the stop its own files in the git directory (`labkit-sessions.jsonl`, `labkit-stop-held/`). Searched by subcommand name, the package's source calls `git add` and `git commit` only in the usability probe, on probe repos it builds itself (`labkit/probes/usability.py`), and no `checkout`, `reset`, `update-index` or `update-ref` anywhere; the hook entries do not import the probe.
- **A program the hook starts.** Two per call ran here: the area's tests (`pytest`) and the area's analysis script with `--check`. Both are the lab's code and may do anything. The repo's files outside `.git`, its index, `HEAD` and the refs were read before and after each of them and at the hook's end (size and modification time): nothing changed in any of the eight calls.
- **Someone else** — the person, a second session — who edits, stages or commits while the hook runs. The hook reads at different moments already and is no snapshot; a reused answer is the answer of the first of those moments. With `git commit -- PATH` nobody else writes the commit's index.

The rule that follows, by what an answer reads:

1. Only objects named by full hash, or where the repository is: kept until the hook call ends. This is the ground labkit already stands on for what it keeps per command (`repo._once_by_hash`).
2. HEAD or an index: kept until a git call of labkit writes that index or moves HEAD (none of the recorded calls moves HEAD; the trial drops every kept answer on a git subcommand it does not know), and dropped after every program that is not git. What such a program may have done is not known, and asking again after it costs little.
3. Files of the working tree: never kept. The lock files labkit writes would otherwise have to be shown not to matter, for 1 to 6 repeats per call.

Under this rule 395 of 424 repeats are reused at the held stop, 760 of 955 at the held commit, 143 of 151 at the passing stop and 223 of 302 at the passing commit.

## What the rule saves

The trial replaces `subprocess.run` in the measuring script, not in labkit. Three variants ran in alternation, five times each per case: the installed hook unchanged; every repeat reused unless a git call wrote the same index between (the upper bound, the rule the count before fixed); the rule above. Wall seconds of the hook, median with minimum and maximum; the saving is the median of the five differences within one repetition.

| Case                         |             unchanged |   every repeat reused |              the rule | saved by the rule (share of unchanged) |
|------------------------------|----------------------:|----------------------:|----------------------:|---------------------------------------:|
| held stop                    | 29.9 s (25.1 to 37.5) | 14.2 s (13.5 to 16.0) | 15.7 s (14.2 to 18.2) |           12.2 s (10.9 to 19.8) — 41 % |
| held, hook from a shell      | 46.7 s (39.7 to 50.3) | 18.6 s (17.1 to 20.8) | 23.1 s (21.5 to 27.0) |           19.6 s (17.5 to 27.2) — 42 % |
| held `git commit`            | 27.3 s (25.1 to 30.8) | 13.4 s (12.8 to 14.1) | 16.9 s (14.8 to 19.1) |            10.4 s (7.5 to 13.8) — 38 % |
| held `git commit -- PATH`    | 26.5 s (25.9 to 29.3) | 13.5 s (12.8 to 18.0) | 16.9 s (14.6 to 18.4) |            10.8 s (8.7 to 12.4) — 41 % |
| passing stop                 | 17.4 s (15.9 to 18.9) | 12.1 s (10.5 to 13.0) | 12.1 s (10.9 to 14.8) |              5.0 s (1.8 to 7.3) — 29 % |
| passing, hook from a shell   | 20.6 s (20.0 to 23.8) | 13.2 s (11.7 to 15.2) | 15.7 s (14.0 to 18.4) |              5.4 s (4.2 to 6.6) — 26 % |
| passing `git commit`         | 15.2 s (13.5 to 15.9) |  10.6 s (9.7 to 16.3) | 11.7 s (10.7 to 12.9) |              4.1 s (1.5 to 4.6) — 27 % |
| passing `git commit -- PATH` | 14.2 s (13.2 to 15.3) |  10.4 s (9.8 to 12.6) | 12.0 s (10.9 to 12.8) |              2.2 s (1.2 to 4.1) — 15 % |

The share is that saving over the unchanged median. The order within a repetition was fixed (unchanged, every repeat reused, the rule), not drawn. The whole `git commit` took 0.4 to 0.6 s more than its hook.

**The seconds are too high; what a quiet machine would show is not measured.** The machine was busy with other work during the series (load average 4 to 6 on 11 cores, a search of another program and the file system service at a full core each). The unchanged hook took about 1.6 times what the count before measured in the morning (a held stop 18.4 s, a passing stop 10.8 s). Whether the share carries over to a quiet machine was not shown. A first series the same afternoon ran beside the session's own work and gives no reading for the rule: in its first two repetitions, the least disturbed, the unchanged hook was near the morning's times (a held stop 19.6 and 18.5 s, a held `git commit` 17.8 and 17.9 s) and reusing every repeat about halved them (10.0 and 9.7 s, 8.9 and 8.9 s), but the rule's calls were slower than the unchanged ones in three cases (a held `git commit` 21.4 and 24.7 s).

In both series the hook printed the same text and ended with the same exit status in every variant of a case: 240 calls, 80 of them the unchanged hook, 30 of them the passing stop, which prints nothing. This shows that the trial changed no output in these cases. It does not test the rule's drops: no answer changed in any recorded call, so no reused answer could have been wrong here.

## Side finding, then measured: calling git's real program takes a quarter to a third off a stop

The same commit hook, with the same 1283 git calls, took 46.7 s from a shell and 27.3 s under `git commit` (passing: 20.6 s against 15.2 s). On this machine `git` on the `PATH` is `/usr/bin/git`, macOS's stand-in that finds the real program on every call. `git commit` puts its own program directory (`git --exec-path`) first on the `PATH` of its hooks, so the hook's git calls go to the real program directly. Measured apart, 100 calls of `rev-parse --git-dir`, three rounds: 17.6 to 21.0 ms per call through `/usr/bin/git`, 5.4 to 7.3 ms for the real program.

The author then ordered this measured on the hooks themselves, with no lasting change. One more variant: the installed hook, started with git's program directory first on its `PATH`. `git commit` does this for its hooks and sets `GIT_EXEC_PATH`, `GIT_INDEX_FILE` and other variables besides, which the variant does not. Against the hook as installed, five times each, the order swapped from one repetition to the next. Wall seconds, median with minimum and maximum; the saving is the median of the five differences within one repetition, its share taken of the installed median.

| Case                       |          as installed |    git's real program |                        saved |
|----------------------------|----------------------:|----------------------:|-----------------------------:|
| held stop                  | 23.9 s (21.5 to 27.8) | 15.8 s (15.1 to 16.3) |   7.6 s (5.7 to 12.7) — 32 % |
| held, hook from a shell    | 35.8 s (33.0 to 38.9) | 20.6 s (20.1 to 22.0) | 15.6 s (12.4 to 18.6) — 44 % |
| held `git commit`          | 21.2 s (20.3 to 23.2) | 20.7 s (20.2 to 22.3) |    1.1 s (-2.0 to 1.9) — 5 % |
| passing stop               | 13.3 s (13.2 to 13.9) |   9.8 s (9.5 to 10.4) |    3.5 s (3.4 to 3.8) — 26 % |
| passing, hook from a shell | 16.8 s (16.0 to 17.5) | 11.5 s (10.7 to 14.2) |    6.0 s (2.7 to 6.6) — 36 % |
| passing `git commit`       | 11.5 s (11.0 to 12.2) | 11.9 s (11.4 to 13.0) |  -0.5 s (-1.4 to 0.6) — -4 % |

A stop got shorter in every one of the ten pairs, by 3.4 to 3.8 s passing and by 5.7 to 12.7 s held. A real `git commit` gains nothing, as expected: its hook already reaches the real program (the stand-in in the clone found `git` in git's program directory there, in both variants, and `/usr/bin/git` elsewhere as installed). The hook printed the same text with the same exit status in all 60 calls; the ten passing stops print nothing. The machine was busier than during the series above (load average 9 to 22 on 11 cores at the start, 11 to 13 at the end); the installed hook's times lie between the morning's and the afternoon's.

What speaks against it, and what is not known:

- The gain is this machine's. A machine whose `git` on the `PATH` is the real program (Linux by the usual installation, a Homebrew git) gains nothing; none was measured.
- The variant changes the `PATH` of the whole hook, so the programs it starts (the area's tests, the analysis script) see git's program directory first too. Under `git commit` they do already. The directory holds only `git`, its `git-*` programs, `scalar` and `mergetools`, so it puts no other `python` or tool in front.
- Finding the directory costs one call of `git --exec-path` through the stand-in per command, taken to cost what the call measured apart did, about 18 ms; a command with one or two git calls gets slower by it. The series looked the directory up once, outside the timed part, so the table leaves this cost out. Not measured on the hooks before a command and after a change.
- That directory holds a `git` in the installation here (a link to the real program). Whether every installation's does was not checked; a build has to look and leave the `PATH` alone otherwise.
- The stand-in picks the developer directory anew at each call (`xcode-select`, `DEVELOPER_DIR`); a command that fixes the directory once keeps it until it ends. The stand-in also hands `SDKROOT`, `CPATH`, `LIBRARY_PATH` and `MANPATH` to what git starts, and the real program called directly does not (seen with an alias that prints the environment). labkit's git calls start no compiler; a git hook or alias of the person that builds something would miss them.
- A program named `git` that someone put earlier on the `PATH` on purpose (a wrapper) would be passed by. This machine has none.
- Outside labkit the same is reached for every program on this machine, labkit's hooks included, by putting that directory first on the shell's `PATH` or installing another git. Not tried.

**Built the same evening, at the author's order: `git_program` in `~/.labkit/config.toml`** (`labkit.formats.machine_config`, `CHANGELOG.md`, Unreleased). It names the program for labkit's own git calls and leaves every `PATH` alone, so the second point above does not apply to it, and a wrapper put first on `PATH` stays in force where the line is absent. Measured with the installed stop hook of that state, the setting naming `xcrun -f git` against no setting, five pairs each with the order swapped, the machine still busy (load average 7 to 8): a held stop 23.5 s (22.2 to 26.3) against 16.3 s (16.0 to 16.8), saved per pair 6.9 s (6.2 to 9.5); a passing stop 14.4 s (13.2 to 15.5) against 10.7 s (9.3 to 11.5), saved 3.9 s (1.7 to 5.5). The hook's output and exit status were the same in all twenty calls. Not measured with the setting: any lab repo's own installation — a lab repo gets the setting only with a labkit that has it.

The commit hook under a real `git commit` with the setting was measured the next morning (2026-12-08), in the same two clones, `git commit` after `git add`, the setting naming `xcrun -f git` against an empty settings file, five pairs each with the order swapped (load average 5 to 11 at the end). As expected the setting gains nothing there: a held commit took 20.9 s (19.8 to 22.0) without and 21.9 s (20.6 to 23.7) with it, the difference per pair -0.3 s (-2.9 to -0.1); a passing commit 12.5 s (11.3 to 13.5) against 12.7 s (11.6 to 13.1), per pair -0.1 s (-0.7 to 0.9). The hook's output was the same text in all ten held commits and in all ten passing ones, the exit status 1 and 0. That the hook reads the settings file under `git commit` was shown first with a file naming no program: the commit was held with the sentence that names the file. Not measured: `git commit -- PATH` with the setting.

The same morning the build was reworked after the author's reading of it: settings that do not read no longer end every command at its start. They end a console command at its first git call with exit 2, leave a command that calls no git alone (one that prints its help), and end `claude-hook` with exit 1 like any other failed read there; the error is no `ValueError`, so that no check's catch of its own reader's error makes a finding of it (`CHANGELOG.md`, Unreleased).

With git's real program a repeated call costs about a third of what it cost in the trial of the answer store for the stop, so what that store would still save at a stop is smaller than the table further up says and was not measured in combination. For a real `git commit` that table stands as it is. The author set the answer store aside on 2026-12-07 until this is decided; a build of it would also owe tests in which an answer changes and the kept value is dropped in time.

## What a build would take

Not built; the author decides. Nearly every git call of the package goes through one function (`repo.git_run`). A build that follows the rule above would need:

- a second store of answers in `console`, beside the one per command: on only while a hook entry runs (`claude_hooks`, `codex_hooks`), with a call that drops the answers of the second class. A command that runs for hours (`runlog`, `labkit-audit`) must not keep what HEAD names;
- the reuse stated at the functions that ask, each naming what its answer reads, not guessed from the arguments in `git_run`. Eight call forms carry 909 of the 955 repeats of the held commit: `show :path` (324), `rev-parse --git-dir` (136), `rev-parse HEAD` (125), `ls-files --cached` with and without a path (95 and 51), `log -- path` (93), `merge-base --is-ancestor` (49) and the two `diff <sha> <sha>` forms (36);
- the drop after each program a hook starts: the area's tests and the analysis check ran here; the source also calls `ps` in two places a hook can reach (`agent_hooks._end_descendants`, `runs._command_of`), and one git call goes past `git_run` (`repo.blob_bytes`);
- tests, each red once before it counts: per function that a hook call asks git once and asks again after a write to the same index and after a started program; that outside a hook nothing of the second class is kept; a guard that no module of the package calls a git subcommand that writes the repo's index or a ref; a scenario that holds the hook's output equal with and without the reuse.

No format, no check, no finding and no public name changes. The estimate of the session: one session's work, about eight functions in `labkit/formats/repo.py` and some 200 lines with tests.

## Limits

- One repo, one area with an adopted result, low repeat cost, two states. Another path through the hooks can repeat other calls.
- That nothing changed around the started programs was observed in eight calls by size and modification time, not derived; a file rewritten with the same size within the same clock tick would not show.
- The trial keeps a whole answer of `subprocess.run`; a build keeps values at the functions and will save somewhat more or less.
- The times were taken on a busy machine, in a fixed order of the variants; see above.
- An answer about an object named by full hash is taken never to change. "No such object" can change when the object arrives, which labkit's store per command already leaves out (`keep`); `diff <sha> <sha>` also reads `.gitattributes`. No sequence was found in the recorded calls where either changes a verdict.
- Two answers count as the same by output and exit status; what git wrote to stderr was not compared.
- The drop on a write to an index was checked on made-up sequences only: in the hooks no read under a scratch index repeats.
- Not measured: several areas in one turn, a merge commit (`pre-merge-commit`), a commit from a worktree, the hooks of `codex-hook`.
- Someone else changing HEAD or the index while a hook runs was reasoned about, not tried.

## Where the data is

The measuring script with its three variants, the check of its watching and its rules on sequences with a known outcome (11 expectations, all met), both series, every call's output and the eight recorded calls are kept outside this repo, with the lab's internal evidence (`2026-12-07-hook-git-reuse/`).
