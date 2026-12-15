# Exploration as a note: what an exploratory run should owe, and what a paper number owes

2026-12-15. A design draft, nothing built. The author finds labkit too strict while exploring and asked how exploration should work. This note states the author's model, what labkit does today, and the questions a build has to answer first. An independent reader (Codex, read-only) checked the first draft against the code; its corrections are folded in below.

## The author's model

The author explores to find out quickly whether a thesis holds. An exploration is a note: the idea, a short description of what was done, and the result. A number that goes into the paper is measured again under a protocol of its own.

There is a second use: under time pressure, an exploration generates data quickly (model answers through stagekit, for example), and those data then go into the paper. The paper's number is then computed from data the exploration produced and has already looked at.

So there are three paths, not two:

| Path               | What it produces                              | What the paper may say                      |
|--------------------|-----------------------------------------------|---------------------------------------------|
| Exploration        | a note with the idea and its result           | nothing; the number does not leave the note |
| Exploration's data | data a later protocol reads as input          | "we measured", with the data's origin       |
| Confirmation       | a protocol registered before it sees its data | "we registered beforehand and confirmed"    |

## What labkit does today

- An `exploratory` protocol may change its question, data, filter or analysis between runs, but each change is declared as a step before the next run (`protocol-fill --builds-on`), and `finalize` holds a run measured under an undeclared change (`docs/workflow.md`, "Between the runs of an exploratory protocol"). Run records, audits of a fit or an apply, adoption, `report-check` and the hooks are the same as for a `confirmatory` protocol. Exploring is therefore not lighter; it is bookkeeping of a different kind.
- A report that cites a protocol's answering run without an adoption is held; any other run cited without adoption gives a warning only (`labkit/gates/report_hold.py`, `undeclared_findings`). There is no general gate "an exploration's number never reaches a report".
- A confirmation links to its exploration through `--explored-in`, which requires an exploratory protocol with an adopted, completed run (`labkit/formats/exploration_link.py`, module docstring).
- The answer cache records for each call whether it was a hit and which run stored the answer (`labkit/run/llm_cache.py`, module docstring). Whether the evaluated data were already seen is not recorded anywhere: no gate checks a protocol's `type`; the audit judges it from the protocol's Data / scope (`labkit/docs/agent-guide.md`, "an invalid registration").

## What "seen" means

Reusing cached answers is not what makes a number unconfirmed. Fresh model answers on the same data confirm nothing independently either. What decides it is whether the exploration evaluated these data for this question. That is a fact about the research history, not about the configuration: the cache key and the stagekit configuration say which answers were reused, not who looked at the results. labkit can record the reuse and show it; the protocol has to declare whether the data were seen, and the audit judges the declaration.

The path "exploration's data" fits labkit's existing contract: a protocol of type `exploratory` that reads the exploration run's outputs as inputs (their origin recorded, `labkit/run/input_origins.py`), adopts a result and is reported as an exploratory result. What is missing is that the paper's wording follows from it.

## Questions a build has to answer first

1. **What stays binding while exploring?** "Blocks nothing" needs limits. A later run that reads an exploration run's output has its input origin checked by `finalize`, including the source protocol and its promises (`labkit/gates/finalize.py`). Decide which records of an exploration stay binding (completed run, output paths, digests) and which promises fall away.
2. **What does a confirmation link to?** If an exploration is a note with recorded runs, `--explored-in` needs a new target: the note and a named run, or an exploratory protocol as today.
3. **Is there a gate at the paper's border?** Today only the answering run without adoption is held. A gate "an exploration run never reaches a report as a result" would be new. It has to leave the discussion block (`--discuss`) as a way out.
4. **Where is "data seen" declared?** A field in the protocol's head, set by the author and judged by the audit, or derived from recorded input origins. Shared input digests are static evidence only (`labkit/gates/report_exploration.py`); they cannot decide it.
5. **Breaking change.** Changing what `exploratory` means is a format break (`CHANGELOG.md`, "Breaking"); a public API name it touches warns for one release first (`docs/architecture.md`, "Public API").

## Not part of this draft

The hooks' runtime is a separate task: a stop that runs past its limit keeps its comparison base, and `repo.find_area` is asked once per path. Those fixes change how fast labkit checks, not what it checks (`PLAN-stop-hook-runtime.md`, `TODO.md`).
