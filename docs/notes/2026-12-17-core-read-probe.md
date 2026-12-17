# Reading a number and its origin from an existing run folder

**Status:** probe, 2026-12-17. First half of the attempt to refute the plan for the core ([plan](../design/path/PLAN.md), step 4). The second half, writing a minimal new run and detecting a change to it, is open.

## Question

Can a small reader answer "where does this number come from" from a run folder alone: the number, its run, the code, the configuration, the inputs and the run that wrote each input, also when that run belongs to another area?

## What was done

A script of 90 lines, standard library only, read two run folders of a lab pinned to labkit 0.122.0: one run whose inputs are files of another area, and the run of that other area. It imports nothing from labkit. For every recorded input and output it recomputed the sha256 of the file on disk. For every input it looked for the writing run in two ways: the path lies inside a run folder, or the checksum matches a recorded output of any run in the repository. The script, its output and the run ids are in the evidence repository under `2026-12-17-core-read-probe/`.

## Result

| Question                                     | Result                                                                                      |
|----------------------------------------------|---------------------------------------------------------------------------------------------|
| Number, run, start and end, commit           | read from `metrics.json`, `config.json`, `completion.json`, `code.json`; both commits exist |
| Inputs and outputs unchanged since the run   | 7 of 7 inputs and 2 of 2 outputs carry the recorded checksum                                |
| Writing run of an input from another area    | found for 4 of 4 such inputs; labkit 0.122.0 records none of them (`origin_run` is empty)   |
| Writing run of an input from the same area   | found for 2 of 2, the same run labkit records                                               |
| Fields of the start record the reader needed | 4 of 24 (`started`, `script`, `config`, `data`)                                             |

The reader was also run on a made-up folder with one changed and one missing input; it reported "changed" and "missing".

## What follows

1. The record answers the question. A reader for the hard layer is small.
2. A checksum alone does not always name one writing run. One input was a copy of a file that five runs of the other area had written with identical bytes. The run named which of them it meant only in its own configuration, as free text. The probe found writing runs by searching the recorded outputs of the repository; the author decided against that search for the core on the same day, because of this case. The core takes the writing run from the path or from the person, and otherwise records that the origin is not stated ([contract of the record](../design/path/record.md), "The inputs of a run").
3. The start record carries 20 fields this reader did not need. Which of them the core keeps is decided with the field set, not here; some describe the environment and may belong to the record.

## Not covered

Two runs of one lab. No run with uncommitted changes, with code from a second repository or with a binary input. The probe did not check that the recorded commit contains the recorded script, and it did not use labkit's own reader, so it says nothing about what carrying that reader over costs.
