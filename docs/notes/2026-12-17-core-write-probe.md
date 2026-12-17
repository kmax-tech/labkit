# Writing a run and noticing a later change

**Status:** probe, 2026-12-17. Second half of the attempt to refute the plan for the core ([plan](../design/path/PLAN.md), step 4); the first half is the [read probe](2026-12-17-core-read-probe.md). The code is on the branch `core`: `labkit/core/record.py` and `tests/test_record.py`.

## Question

Can a small module write the record of a run as the [contract](../design/path/record.md) describes it, and does a later change to a number, an output, the code record or a warning show when the number is asked for?

## What was built

One module of about 580 lines, standard library only. It imports three small modules of today's labkit that import nothing further (`digests`, `files`, `jsonl`): the repository's guard tests refused a second home for checksums, atomic writes and JSONL reading, and these are the first parts carried over. It starts a run (start, code, inputs), takes warnings, ends the run (outputs, numbers, one checksum per file of the record and one over these) and answers the question for a number with its run, commit, configuration, inputs, warnings and the run it replaces.

## Result

| Change after the run ended                                      | What asking for the number does                         |
|-----------------------------------------------------------------|---------------------------------------------------------|
| a number in the record                                          | refuses and names the file                              |
| the code record, or a copy of an untracked script               | refuses and names the file                              |
| a warning removed                                               | refuses and names the file                              |
| the checksum of the changed file corrected, not the overall one | refuses and names `checksums.json`                      |
| an output file                                                  | refuses                                                 |
| an input file                                                   | hands out the number and reports the input as differing |

25 tests pass. Each of ten checks was broken on purpose once; every time at least one test failed. A demo area was run twice, first with one id shared between `train` and `test`, then repaired and naming the first run as replaced: the answer for the second run lists the earlier warning as resolved.

A reader who had not written the code (`code-clarity`) read the diff and reported nine places a newcomer would misread; all nine are changed. Three of them were defects, not wording: untracked copies were not covered by the checksum, a second run copied the copies of the first, and a run that had ended still took warnings.

## What the probe found in the contract

1. **Outputs outside the run folder are overwritten by the next run.** Two runs of one script write the same output path. As soon as the content differs, the earlier run's number is refused, because its output no longer has the recorded checksum. This contradicts "the earlier run stays". Either a run writes its outputs into its own folder, or a differing output is reported beside the number and does not refuse it. Open ([plan](../design/path/PLAN.md), open decisions).
2. **The order of the checks.** The contract asked for the number before it checked the record's checksum. The number is now read only after the record is known to be unchanged; the contract follows.
3. **A named run that does not match needs its own state.** Otherwise the answer says "writing run not stated" beside a warning that a run was named. The record now keeps the named run apart from a confirmed one.
4. **"One checksum per part" was more than the code needs.** One checksum per file of the record names the file that differs; the contract says so now.

## Not covered

Code imported from a second repository; untracked files that are not Python; a size limit for copies; the refusal of a second open run of one script; a binary input; large outputs. The module was run on a demo area and in tests, not yet on an area of a lab. The fast tier of the whole suite ran green through the commit hook (commit `3fe3017e` on `core`); the whole suite did not run.
