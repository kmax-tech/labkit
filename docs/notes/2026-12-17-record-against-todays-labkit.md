# The record of a run against what labkit 0.122 writes

**Status:** comparison, 2026-12-17, for the [contract of the record](../design/path/record.md). The file names are read from the module docstring of `labkit/run/runlog.py` and from two run folders of a lab ([probe](2026-12-17-core-read-probe.md)), not from a test of the code.

## Where each part of the record is today

| Part of the record         | Files of labkit 0.122 in `runs/<run_id>/`                                 |
|----------------------------|---------------------------------------------------------------------------|
| start and end              | `run-starts/<run_id>.json` beside `runs/`, `completion.json`              |
| code                       | `code.json`, `uncommitted.patch`, `script-source.py`, `source-untracked/` |
| configuration, inputs      | `config.json`                                                             |
| outputs, numbers           | `outputs.json`, `metrics.json`, the raw files                             |
| warnings                   | no file; most warnings go to the console only                             |
| the run it replaces        | `repeat_of` and `note` in `config.json` and `completion.json`             |
| the checksum of the record | none                                                                      |

## What differs

- **The files can stay, the field set cannot.** The start record (`config.json`) requires fields that exist only for the gates: `unfrozen_ack`, `audit_failed`, `repeat_cost`, `promises`, the kind of run and the binding to a protocol (`labkit/formats/runs.py`, `_FIELDS`), and the reader refuses a record that lacks one. The core defines its own small field set; runs of the old format stay with the labkit version their lab pins. Which of today's fields the core keeps is open ([plan](../design/path/PLAN.md), open decision 1).
- **The writing run of an input.** Today labkit finds it only inside the same area and only under the same path (`labkit/run/input_origins.py`); a copy is never matched. The contract reads it from the path or from the person, across areas.
- **Asking for a number.** Nothing today answers "this number, from which run, commit and configuration" in one call. `labkit-params` prints the values a run ran with.
- **Warnings and the checksum of the record** are new.

## Today's refusals at the start of a run

Codex compared the refusals with the rule "a warning never stops a run; an error is only that labkit cannot write a true record" (second opinion, 2026-12-17; five of the cited places were read again by the session).

Stay errors:

- a declared input file is missing (`labkit/run/provenance.py`, `describe_data`);
- the run imports untracked code above the size that is copied (`labkit/run/code_repos.py`);
- the start of the run cannot be written (`labkit/run/runlog.py`);
- a run of the same script is still open in the area (`labkit/run/runlog.py`, `_require_no_open_twin`).

Become warnings: ids shared between data splits or between a control set and a measured set (`labkit/run/provenance.py`); missing or differing registered constants, a missing protocol, freeze or audit, open audit findings, a predecessor that is not allowed, a foreground run beyond the time limit (`labkit/run/start_check.py`). Several of these belong to the optional third layer and may not exist in the core at all; that is decided with the inventory, not here.
