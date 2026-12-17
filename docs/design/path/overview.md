# labkit in one picture: one hard rule, one layout, the rest by choice

> Design overview, 2026-12-17, the basis the author set in conversation that evening. Nothing is built, and the commands have no names yet. It replaces the earlier overview of the same day, which described eight numbered deviations with a required reason for each. Those rules ([`rules.md`](rules.md), the scenarios, the model) now describe only the optional part below and are not the core.

## What labkit is for

labkit keeps a scientific minimum: you write down what you measure and why, you measure, and later you still know what you measured and why. It must stay simple enough to iterate fast and often. It forces nobody into a stricter way of working than the use case needs.

## Three layers

| Layer                 | What it is                                                                                                                                   | How firm                                                |
|-----------------------|----------------------------------------------------------------------------------------------------------------------------------------------|---------------------------------------------------------|
| 1. The record         | Every run stores what produced its numbers: the commit of the code, the configuration, the inputs, the outputs. A stored run never changes.  | hard: a number without a recorded run is not handed out |
| 2. The layout         | Every area looks the same: a protocol, a configuration, code in one fixed shape, outputs in one fixed place. Learned once, found everywhere. | a template that labkit stamps; a habit, not a block     |
| 3. Stricter by choice | Fix the criteria before measuring and test on data set aside. Have an agent read the code against the protocol before the run.               | optional; chosen per use case; never blocks             |

Only layer 1 can refuse anything. Layers 2 and 3 help and recommend.

## The loop of the work

1. **Write the protocol:** what is to be measured, and why.
2. **Build:** an agent writes the code in the fixed shape.
3. **Read back** (optional): an audit answers one question: does the code do what the protocol says? A special case counts only if it changes the result. Everything else the audit reports is a recommendation.
4. **Fix** what was wrong or unclear, commit, and go back to step 3 if you want another reading.
5. **Run:** the run stores the commit, the configuration and the numbers.
6. **Look and iterate.** If it turns out that the wrong thing was measured, add to the protocol why you measure again, and go back to step 2. The old run stays as it is.

At any point you can ask labkit what the next step of the area is. The answer is guidance; nothing depends on following it.

A later change of the code touches no earlier number: each number belongs to its run and that run's commit. The commit history shows what changed in between.

## What comes back with a number

A number is always "number X from run R". Asked for it, labkit answers from the record: the value, the run, the commit, the configuration and the inputs. Each input carries its checksum, so it stays visible whether a file was touched since. Where another run wrote an input, the record names that run if the file lies in a run folder or the person named the run; otherwise it says that the writing run is not stated. labkit compares checksums along this chain, runs nothing again and searches for nothing. Warnings of the run are printed beside the number ([`record.md`](record.md)).

If you chose the stricter way, labkit adds three facts, read from the records and from git:

| Fact                          | What labkit reads                                                                                                                      | What it does not show                    |
|-------------------------------|----------------------------------------------------------------------------------------------------------------------------------------|------------------------------------------|
| the protocol at the run       | the protocol file in the run's commit, and the later commits that changed it                                                           | changes that were never committed        |
| earlier runs on the test data | for an input you marked as test data: the earlier runs, anywhere in the repository, whose record names an input with the same checksum | deleted runs; a changed copy of the data |
| the audit                     | the state of the code an audit read, whether that is the state the run ran, and the audit's report with its findings                   | whether the findings are right           |

Marking an input as test data is the one thing you declare for this. labkit states these facts and what each does not show. It gives a number no label such as confirmed or exploratory, and it asks for no justification: what you conclude from the facts belongs in the protocol.

## The layout of an area

| File or folder    | Holds                                                                         | Read by                            |
|-------------------|-------------------------------------------------------------------------------|------------------------------------|
| the protocol      | question, motivation, method, result; and why a measurement was made again    | people                             |
| the configuration | everything technical: models, hyperparameters, criterion values, prompt files | the code, and labkit's record      |
| `run.py`          | opens with a function `steps` that reads like a table of contents of the run  | people first, then the interpreter |
| the prompts       | one file each; the configuration refers to them                               | the code                           |
| the runs          | one folder per run with its record and outputs, in one fixed place            | labkit, and looking at a run       |

The details of this layout are in [the code of an area](../../notes/2026-12-16-area-and-report-design.md).

## Glossary

| Word          | Meaning                                                                                                                                                          |
|---------------|------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| area          | one folder for one question, in the fixed layout                                                                                                                 |
| protocol      | the text for people: what is measured, why, how, and what came out                                                                                               |
| configuration | the file with every technical value of a run                                                                                                                     |
| run           | one execution of an area's code; labkit writes its record: commit, configuration, inputs, outputs and warnings. The record never changes after the run has ended |
| number        | a value in the outputs of a run                                                                                                                                  |
| warning       | an observation in the record of a run; it stops nothing and is shown beside the number                                                                           |
| audit         | an agent's reading of the code against the protocol; feedback, not a block                                                                                       |

## Not settled

The open decisions are in the [plan](PLAN.md), section "Offene Entscheidungen". Drafts exist for the record of a run ([`record.md`](record.md)) and for how much of today's labkit each layer needs ([coarse inventory](../../notes/2026-12-17-coarse-inventory.md)).
