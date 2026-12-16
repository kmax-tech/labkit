# The code of an area and the way from a run to the paper

> Design decided by the author on 2026-12-15 and 2026-12-16, after three simulations and second opinions by Codex; nothing is built. The path, its deviations and what labkit promises about its record: [the path](2026-12-15-the-path.md). Plan: `PLAN-path-model.md`.

This note states the rules as the author decided them in conversation; the author's reading of this note checks that it renders them correctly. Why each rule holds, and what the simulations showed, is in the notes linked at the end of each section.

## The code of an area

Goal: a person who receives a run finds within minutes where to start reading, what happens in which order, and where a fault arises.

**Building blocks instead of kinds.** Today an area has exactly one kind (`kind = "compute | fit | apply"`). Instead, every area has a small core and adds the blocks it needs; blocks combine, for example LLM answers as features for a trained classifier. Whether a number is exploratory or confirmed is not stated by hand: labkit computes it from the record ([the path](2026-12-15-the-path.md)).

| Block      | Used when                         | The protocol states                                                     | Code                                       |
|------------|-----------------------------------|-------------------------------------------------------------------------|--------------------------------------------|
| Core       | always                            | question, data, reported number, criterion                              | `load`, a pure `evaluate`, `run.py`        |
| Compute    | a number from data alone          | nothing beyond the core                                                 | —                                          |
| Load model | a finished model is applied       | which model, which weights (checksum)                                   | load and predict                           |
| Fit        | a classifier or forest is trained | split into training and test, hyperparameters, seed, what is trained on | train, save the model                      |
| LLM        | model calls with prompts          | models, prompt templates, pipeline stages                               | stagekit stages through the shared backend |

**Protocol for people, configuration for machines.** The protocol leads a reader through question, method and result. Everything technical stands in one configuration in the area's folder: hyperparameters, models, stages, the values of the criteria, the run's artefacts. Nothing is copied from there into the protocol, so the TOML head of today's protocol goes away. Prompts are files of their own; the configuration refers to them, labkit binds them to the run by checksum, and the protocol links them; today's copying with `protocol-fill --prompts` goes away. A criterion has a sentence in the protocol and values in the configuration (metric, comparison, threshold); the sentence names the values instead of repeating them. Whether sentence and values fit together is read by the analysis audit, not by a mechanical check. Fixing the plan freezes with it the configuration values that determine the measurement (models, hyperparameters, criterion values, referenced prompts); a later change of one of them is deviation 8 of the path. labkit compares named metrics with the threshold, with fixed rules for missing or non-finite values and for groups ("every model"); the area computes the metric itself. One checked schema describes the configuration. stagekit is recommended for work with LLMs, not required. Its stages stay in its pipeline; `ask` is the adapter, and stagekit writes the stage outputs that looking reads.

**One function as the map.** `run.py` opens with a function `steps` that reads like a table of contents:

```python
def steps(cfg: Config, recorder: Recorder) -> Metrics:
    items, gold = load(cfg)
    answers = ask(items, cfg, recorder.cache)
    split = recorder.split(items, gold, cfg)
    model = recorder.learn(train, answers, gold, fit_on=split.train)
    return evaluate(apply(model, answers, split.test), gold)
```

Step names such as `load`, `prepare`, `ask`, `split`, `train`, `select`, `transform` and `evaluate` are recommended, not checked; loops and branches stay plain Python. `run.py` controls every side effect, including the cache it passes on; `evaluate` is a pure function. The module layout is a template, not a rule: code moves into its own file when it belongs together or is reused.

**The recorder.** The recorder (`split`, `step`, `learn(…, fit_on=)`, `ask`) gives each step only what it needs and gives each step a unique address (fold, candidate, occurrence), so equal names overwrite nothing. The split is recorded with its roles before anything is trained. Every step that fits or selects on data, with or without gold labels, records the ids it fitted on: training, selection and learned preprocessing such as a vocabulary; applying a processing fixed before records nothing; in cross-validation the held-out part of each fold counts. An overlap with the test set warns while working and is deviation 9 of the path at the report boundary: the number is at most exploratory. What labkit guarantees is narrow: the record states which sets were passed, not which data a function actually read.

**Looking at a run.** Looking reads only recorded outputs; it imports and runs no code of the area, reads no pickle, and no code change blocks it. It refuses only missing, broken or unsupported outputs. The price: every intermediate output one wants to look at must be recorded, and there is no breakpoint while looking. Computing again is a separate, explicit step, recomputation, with the run's own code and environment. Every measurement is a recorded run, even on a subset, because a subset can steer a choice too. Which recorded runs count as variants the path note defines (deviation 1): a repeat with unchanged code, data and settings does not, an evaluation of stored answers with changed code or settings does, and merely displaying stored items is not a measurement. Looking names the recorded run whose outputs it shows. There is no scratch mode for prompts.

**Data from another area.** What matters is whether the other area's results choose a method here; that is the leak path. A fixed dataset evaluated independently is not. A history that labkit does not know stays an uncertainty; it is not taken as clean.

Evidence: [area code simulation](2026-12-16-area-code-simulation.md), [steps layout simulation](2026-12-16-steps-layout-simulation.md).

## From a run to the paper

**The lookup.** labkit answers one question: for an area, a named metric or series and its selection (model, dataset, subset), what is the value, from which run and commit, is it confirmed or exploratory, which deviations with which justifications does it carry, and which earlier attempts belong to it: every earlier use of its test texts, and the test attempts of the plans and working note it links to as predecessors, with their outcomes? No hit or more than one hit is an error. This answer is what labkit checks at the report boundary; the paper's text it does not read. The lookup reads only the answering run and only recorded outputs: on the confirmed path the run the area's plan names, on the short path, which has no plan, the run the report names. Rounding, cells, LaTeX and the comparison of the table files stay in the paper's code; labkit has no table checker and prescribes no form for that code. A new scientific derivation, such as a new mean or a split by a new attribute, is a recorded run; the paper only formats. The data of figures follow the same rule; the image itself is not checked.

**The chain of trust.** Each link is a run on the path and refers to the runs whose outputs it reads, by run and checksum; runs of other areas are allowed where needed. The new area's configuration names only the source (area and answering run). When the run starts, labkit reads from the source's plan and audit record whether it is recorded, audited, and confirmed or exploratory, and warns if something is missing. If everything fits, the new run uses the data without checking its content again; only the checksums are compared. Each link's content is checked once, by its own audit. No mechanical check catches a wrong filter inside a link: exact would only be a comparison of every row with a recorded field of the source, and whether that field captures the question stays with the audit. Audited is not confirmed: a split decided after seeing results stays exploratory even when its run was audited. At the report boundary labkit walks the chain back, exactly: every link recorded, checksums equal. A missing link or a different checksum is a deviation (deviation 4 of the path: a record is missing, broken or contradicts another). What a link inherits depends on what it takes from its source, and both cases are read from the record. A derivation, a run that declares no test set of its own and computes its number from recorded numbers (a difference, a mean), is as confirmed as the weakest number it computes from, provided it adds no selection of its own after the sources' results: a subset, class filter or new attribute chosen after them makes it a decision after the result, and the derivation is exploratory. A run with its own fixed plan and its own declared test set does not inherit the status of the runs whose outputs it uses as data (training data, a fixed dataset, a model): its number is confirmed when its plan was fixed before its test and its test data are untouched, which deviations 6 and 9 of the path check. Exploring first and then testing on untouched data is the path itself, also across areas. The deviations of the sources travel with the number in the lookup's answer in both cases, so an exploratory origin stays disclosed. If the source has a newer answering run by then, labkit says so; the new run keeps its own. labkit stores no inherited "confirmed", forbids no start, and confirms no content by itself.

**The last link.** The lab's or paper's repository holds a script that takes the numbers through the lookup and writes a file of macros (`numbers.tex`); the text uses the macros instead of copied numbers, and a derived number such as a difference comes from the run as a macro of its own. This is a convention of the paper's repository, not a check of labkit: labkit does not read the paper's text, and a search for numbers without a macro could only warn.

Evidence: [paper-number lookup simulation](2026-12-16-paper-lookup-simulation.md). It showed that the lookup prevents a number from a run that is not the answering run and nothing else: hand-typed numbers, computations after the lookup and swapped subsets, bounds or classes went through in both versions, and the code did not get shorter.

## Not settled here

- Identity across areas: which run, which output, item ids that stay stable across transformations, groups and duplicates. Today `labkit/run/input_origins.py` looks up origins only within the same area, and `derived_from` requires a parent run of the same area.
- What remains of an aborted run, and how resuming differs from a new variant. Both belong to replaying the history against the path.
- Whether the simpler path keeps the effect the FORGE paper measured under result pressure (see [the path](2026-12-15-the-path.md), "What labkit promises about the record").
