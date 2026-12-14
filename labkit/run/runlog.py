"""runlog — minimal per-experiment run tracking (stdlib-only, no service).

Convention (LAB-043 Runs go through `runlog`,
LAB-079 Self-contained experiment areas): every run — pilots included — goes
through `with runlog.run(...)`. Each run gets a self-contained dir and one
append-only run-index row; PROTOCOL-<task>.md cites run_ids instead of pasting
numbers.

    runs/<run_id>/config.json      the record at start: config, data, git state,
                                   env, models resolved, the binding (protocol id),
                                   `run_kind` (preparation, probe or measurement), `unfrozen_ack`
                                   and the failed audit attempt it rests on
    runs/<run_id>/metrics.json     the numbers reported via r.metrics()
    runs/<run_id>/outputs.json     the files registered via r.output(), as the
                                   run left them (sha, lines, rows_from, continues)
    runs/<run_id>/completion.json  confirmed completion: finish time, end git
                                   state, note, the runs this one continues
    runs/<run_id>/script-source.py  the script AS IT RAN (untracked or dirty
                                   code is in no commit and in no diff)
    runs/<run_id>/uncommitted.patch  the tracked files' diff against the commit,
                                   run records left out (`tree_changes`);
                                   written when the record's `git` carries
                                   `+dirty`, empty when only untracked
                                   files differed
    runs/<run_id>/run-records-left-out.json  how many tracked run records
                                   were missing or changed at the start;
                                   written when there is one to count
    runs/<run_id>/source-untracked/  untracked files next to the script, verbatim
    runs/<run_id>/code.json        the code the run imported, per git repository:
                                   commit, patch (the lab repo's is
                                   `uncommitted.patch`, another repo's lies
                                   in code/), untracked files copied to
                                   code/ (`code_repos`)
    runs/<run_id>/<raw files>      verbatim model output etc. (save_raw)
    runs/<run_id>/start-file       the mark that a start file was written for
                                   the run, holding its path (`run_starts`)
    run-starts/<run_id>.json       the run's start file, outside `runs/`: run id,
                                   protocol id, start in UTC, run kind — written
                                   last at every start, never overwritten
    runs.tsv                       run index, one row per completed run
                                   (columns: RUN_INDEX_COLS) — derived, never a source

Three ways a run depends on another run's rows — not one:

    _prov          per row; the SCRIPT sets it (`batch.Store(prov=...)`), it
                   names the run and model that wrote the row; read by
                   `batch.row_runs`, held by `finalize`
    continues      per run; runlog RECORDS it at finalize from the rows a
                   .jsonl output held when `r.output()` registered it (outputs.json per
                   file, completion.json as the union) — a resumed file;
                   the earlier run need not be completed; carries no model
    derived_from   per run; the SCRIPT declares it (`runlog.run(...,
                   derived_from=ID)`), config.json holds it; the parent must
                   be completed and no repeat (else the best draw could
                   answer through it); the run makes no model call and records no
                   model — `runs.model_provenance_run` walks this key alone.
                   Every model call through `llm` is refused while the run
                   is open (`run`); an answer the cache holds is still read,
                   and a model reached by another client is not seen.
                   With `answer_reading=MODULE` it declares the module that
                   reads an answer (`answer_reading`, a file of its own in the
                   run's directory): the parent's code is then compared in
                   that module and its imports only
    repeat_of      per run; `runlog.run(..., repeat_of=ID)`: the same measurement
                   asked again — new model calls, its own model record, the
                   same protocol, block, config and inputs as ID or a
                   refusal (`answering_run.repeat_mismatch`); `draw` numbers it (2,
                   3, …). With `reseed=True` (a fit's spread over seeds) runlog
                   sets the config's `seed` to `answering_run.repeat_seed` of
                   ID and the draw and records that value — the seed the
                   script passed is not used, every other key stays ID's;
                   the script measures with `Run.config` and writes to
                   `Run.draw_output`. Supporting evidence: it never answers the protocol

Apart from these, an input FILE has an origin: the completed run of the
area that registered it as an output with the same bytes, looked up at
start (`input_origins`); where several did, the script names one with
`runlog.RunOutput(path, run=ID)`. The input's entry in config.json records
the origin (`origin_run`, `origin_chosen`, `origin_unreadable_runs`).

Usage:
    import runlog
    with runlog.run("bt-oracle",
                    config={"model": "haiku", "seed": 42},
                    data={"train": TRAIN, "dev": DEV, "test": TEST}) as r:
        ...
        r.save_raw("responses.jsonl", raw_text)   # raw output, verbatim
        r.metrics(acc=0.83, n=100)
        r.note("pilot: threshold 0.5 too strict")  # optional

`data` uses the standard split keys "train" / "dev" / "test" (any other key is
recorded too, just not split-checked). For each file runlog records path,
sha256 and row count, and it checks the three splits for overlapping `id`s —
a leak raises before the run starts, rather than inflating a score nobody can
explain later. Recording the files is what makes "which data was that?"
answerable six weeks on; the split keys are what make it answerable by a tool.

A run directory exists only with its config.json and its start mark, and
only when the run's start file was written (every start check refuses
before mkdir; a failure while writing the record, the mark or the start
file removes the directory). An incomplete run leaves its dir with config.json but
without the required completion markers — visible, not silent. The run-index row is written on
clean exit only. States: completed · running · unknown · crashed ·
unfinalized · corrupt · unreadable (config.json damaged, or written before
schema 5 — read with its pinned labkit).
"""

from __future__ import annotations

import contextlib
from dataclasses import dataclass
import json
import os
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path
from types import TracebackType

from labkit.formats.commands import checkout_command, wait_command
from labkit.formats.run_index import (
    RUN_INDEX,
    RunIndexError,
    append_row,
    index_lock,
    index_refusal,
    index_row,
    read_index,
    read_index_now,
)
from labkit.formats.run_starts import (
    RunStart,
    start_path,
    utc_now,
    write_start,
    write_start_mark,
)
from labkit.formats.runs import (
    DERIVED_RUN_CONTRACT,
    NO_INPUTS_DECLARED,
    NO_INPUTS_KEY,
    metrics_path,
    patch_path,
    run_path,
)
from labkit.run import batch, code_repos, detached, llm, served_instrument
from labkit.formats.answer_reading import AnswerReading, write_answer_reading
from labkit.run.detached import DetachedStart
from labkit.formats import console, repo, runs
from labkit.formats.files import write_atomic
from labkit.formats.gate import with_way_out
from labkit.formats.standard_contract import lane
from labkit.formats.tree_changes import (
    code_patch,
    large_patch_warning,
    missing_records_warning,
    write_records_left_out,
)
from labkit.formats.runs import (
    COMPLETED,
    COMPLETION_FILE,
    CONFIG_FILE,
    DIRTY_MARK,
    MEASUREMENT,
    OUTPUTS_FILE,
    PROBE,
    RECORD_SHA_CHARS,
    RUN_ID_TIME,
    RUN_SCHEMA,
    RunConfig,
    RunConfigError,
    RunKind,
    RunState,
    UNREADABLE,
    completion_state,
    is_alive,
    next_output_name,
    now_stamp,
    read_completion,
    read_failure,
    read_metrics,
    recorded_path,
    run_dirs,
    run_state,
    write_failure,
)
from labkit.formats.answering_run import (
    REPEAT_SEED_KEY,
    next_draw,
    repeat_mismatch,
    repeat_seed,
)
from labkit.run.input_origins import (
    InputOrigin,
    OriginRefused,
    input_origins,
    unreadable_warning,
    with_origins,
)
from labkit.run.provenance import RunOutput as RunOutput  # public: runlog.RunOutput
from labkit.run.provenance import (
    Provenance,
    describe_data,
    git_state,
    record_provenance,
    script_sha,
    source_digest,
    snapshot_script,
    snapshot_untracked_sources,
)
from labkit.run.start_check import (
    Prepared,
    completed_parent,
    require_detached,
    freeze_gate,
    prepare,
    require_answer_reading,
    require_registration,
    require_valid_reseed,
    foreground_timeout,
)


#: public: the run metrics labkit records itself, whose values need not
#: agree when the results are recomputed (`runs.LABKIT_METRIC_KEYS`, the
#: one definition)
LABKIT_METRIC_KEYS: frozenset[str] = runs.LABKIT_METRIC_KEYS


def notify_desktop(title: str, body: str) -> None:
    """Best-effort macOS notification — session-independent, never raises.

    The monitor of record for an overnight run must not be tomorrow's status
    question.
    Opt-out with LABKIT_NOTIFY=0; anything else leaves it on.
    """
    if os.environ.get("LABKIT_NOTIFY") == "0" or sys.platform != "darwin":
        return
    try:
        subprocess.run(
            [
                "osascript",
                "-e",
                'display notification "{}" with title "{}"'.format(
                    body.replace('"', "'")[:200], title.replace('"', "'")[:60]
                ),
            ],
            capture_output=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        pass


_NOTIFY_MIN_S = 120  # a pilot finishing under 2 min needs no banner


def _check_run_index(base_dir: Path) -> None:
    """Refuse to run against a run index that does not read (`read_index`:
    other columns, a row cut short), before the run, with its way out.
    Raises RuntimeError."""
    try:
        read_index_now(base_dir / RUN_INDEX)
    except RunIndexError as exc:
        raise RuntimeError(exc.why) from exc


def _runs_held(path: Path) -> set[str] | None:
    """The runs whose rows PATH holds now (`batch.row_runs`): empty for a
    file not yet there, None when its rows cannot be read."""
    if not path.exists():
        return set()
    try:
        return set(batch.row_runs(path).runs)
    except ValueError:
        return None


def _completed_among(runs_dir: Path, ids: set[str]) -> list[str]:
    """The runs among IDS whose directory under RUNS_DIR holds a completed
    run (`runs.completion_state`), sorted; a run without a directory is not
    known to be completed. Raises RunConfigError on a run record that does
    not read."""
    return sorted(
        rid
        for rid in ids
        if (runs_dir / rid / CONFIG_FILE).is_file()
        and completion_state(runs_dir / rid) == COMPLETED
    )


def continued_warning(path: Path, done: list[str]) -> str:
    """What a run that writes into PATH, holding rows of the completed runs
    DONE, is told: those rows count as its own, and the way to a
    measurement of its own."""
    return (
        f"runlog: WARNING — {path.name} holds the rows of the completed run(s) "
        f"{', '.join(done)}: this run continues it, and those rows count as its "
        f"own. A new measurement that must not reuse them — the code that wrote "
        f"them was repaired — writes an output file of its own (a new name for "
        f"the output in the measuring script, e.g. `{next_output_name(path)}`), "
        f"and {path.name} and its runs stay as they are."
    )


def _repeat_parent(base_dir: Path, repeat_of: str) -> RunConfig:
    """The config of REPEAT_OF, a completed primary run of this area, or a
    refusal: missing, not completed, unreadable, or itself a repeat."""
    pcfg = completed_parent(base_dir, "repeat_of", repeat_of)
    if pcfg.repeat_of is not None:
        raise SystemExit(
            with_way_out(
                f"runlog: {repeat_of} is itself a repeat of {pcfg.repeat_of}",
                f"repeat the primary run: `repeat_of={pcfg.repeat_of!r}`",
            )
        )
    return pcfg


def _repeat_draw(
    base_dir: Path,
    repeat_of: str | None,
    reseed: bool,
    prepared: Prepared,
    data: dict,
    models: dict,
) -> tuple[str | None, int | None, dict]:
    """(repeat_of, draw, config) for config.json, before mkdir and under the
    index lock the caller holds: a repeat draws a completed primary run of
    this area again, comparable in protocol, promise block, config and
    inputs (`answering_run.repeat_mismatch`) — else a refusal. Draw 1 is the
    run itself; its repeats count on from 2. RESEED (its conditions held
    before, `start_check.require_valid_reseed`) sets the config's REPEAT_SEED_KEY
    to `repeat_seed(repeat_of, draw)`, and the comparison holds it to that
    value. (None, None, the config) for a run that repeats none."""
    if repeat_of is None:
        return None, None, prepared.config
    if prepared.derived_from is not None:
        raise SystemExit(
            with_way_out(
                "runlog: repeat_of and derived_from exclude each other — a repeat "
                "asks the model again, a derived run re-reads old rows",
                "pass the one this run is: `repeat_of=` to ask again, "
                "`derived_from=` to re-read",
            )
        )
    pcfg = _repeat_parent(base_dir, repeat_of)
    try:
        draw = next_draw(base_dir, repeat_of)
    except RunConfigError as exc:
        raise SystemExit(
            with_way_out(
                f"runlog: repeat_of={repeat_of!r}: the next draw number cannot be "
                f"counted — {exc}",
                "restore the run record the sentence names as runlog wrote it "
                f"(`{checkout_command('<path>')}` where git holds it)",
            )
        ) from exc
    config = prepared.config
    if reseed:
        config = {**config, REPEAT_SEED_KEY: repeat_seed(repeat_of, draw)}
    mine = {
        "protocol": prepared.bound.binding,
        "promises": prepared.promises,
        "config": config,
        "data": data,
        "script_sha": script_sha(),
        "models_resolved": models,
    }
    try:
        differs = repeat_mismatch(
            pcfg, mine, reseed_of=(repeat_of, draw) if reseed else None
        )
    except RunConfigError as exc:
        raise SystemExit(
            with_way_out(
                f"runlog: repeat_of={repeat_of!r}: {exc}",
                "restore the run record the sentence names as runlog wrote it "
                f"(`{checkout_command('<path>')}` where git holds it)",
            )
        ) from exc
    if differs:
        raise SystemExit(
            with_way_out(
                f"runlog: this run is no repeat of {repeat_of} — it measures "
                f"something else:\n  " + "\n  ".join(differs),
                "run it as the same measurement, or as a run of its own "
                "without `repeat_of`",
            )
        )
    return repeat_of, draw, config


#: how often a run id is drawn when the drawn one is taken — 16^4 suffixes
#: per second make a third collision in a row a sign of something else
RUN_ID_DRAWS = 8


def _make_run_dir(base_dir: Path) -> tuple[str, Path]:
    """A new run's id and its directory, created: `<second>_<4 hex>`
    (`RUN_ID_TIME`). The suffix is drawn again when the directory exists —
    two starts in the same second can draw the same four hex digits. More than
    `RUN_ID_DRAWS` taken in a row is an error, not a loop."""
    for _ in range(RUN_ID_DRAWS):
        run_id = time.strftime(RUN_ID_TIME) + "_" + uuid.uuid4().hex[:4]
        run_dir = run_path(base_dir, run_id)
        try:
            run_dir.mkdir(parents=True, exist_ok=False)
        except FileExistsError:
            continue
        return run_id, run_dir
    raise RuntimeError(
        f"{base_dir}: {RUN_ID_DRAWS} run ids drawn this second and every one taken"
    )


def _declared_under() -> str:
    """The installed labkit's version, which a run's declared answer
    reading records (`AnswerReading.labkit`). Raises SystemExit with the
    way out where labkit runs from a source tree that is not installed:
    the declaration would name no version."""
    installed = console.installed_version()
    if installed is None:
        raise SystemExit(
            with_way_out(
                "runlog: labkit runs from a source tree that is not installed, "
                "so the version this run's answer reading is declared under "
                "cannot be recorded",
                "install labkit (`pip install -e .` in its checkout, or the "
                "lab's pinned requirements), then start the run again",
            )
        )
    return installed


class NoInputs:
    """The type of NO_INPUTS: `data=runlog.NO_INPUTS` declares that a run
    reads no input file — told apart, in the run's record
    (`runs.NO_INPUTS_KEY`), from a `data=` left out or empty, which declare
    nothing. The author's word, not a check of the script."""

    def __repr__(self) -> str:
        return "runlog.NO_INPUTS"


NO_INPUTS = NoInputs()


def _decide_origins_and_warn(
    base_dir: Path, data: dict, described: dict
) -> dict[str, InputOrigin]:
    """The origin of every input in DATA (`input_origins`), DESCRIBED as
    `describe_data` made it; the automatic decisions made without the
    area's unreadable runs are warned of once (`unreadable_warning`).
    Raises SystemExit for an origin that cannot be decided or a chosen one
    that does not hold."""
    try:
        origins = input_origins(base_dir, data, described)
    except OriginRefused as exc:
        raise SystemExit(str(exc)) from exc
    skipping = [
        (key, described[key]["path"], origin)
        for key, origin in origins.items()
        if origin.origin_unreadable_runs
    ]
    if skipping:
        print(unreadable_warning(skipping))
    return origins


class Run:
    """One measure run: its directory, its frozen config, the outputs it
    registers and the metrics it reports.

    `__init__` is three phases; every refusal of phases 1 and 2 comes
    BEFORE the directory exists:

      1. preparation (`prepare`): the parent a derived run names, the
         protocol binding, the promise snapshot, the config frozen
      2. the start check, in this order: the registration (tables owed,
         constants unchanged); a reseed's conditions
         (`require_valid_reseed`); a declared answer reading's conditions
         (`require_answer_reading`); the detach gate only for a declared
         long run whose lane forbids the foreground, whose harness sets a
         limit and which is not already detached; the run index header;
         for a full run that no run of the same script is still open
         (`_require_no_open_twin`); when data is supplied, data leakage
         and the origin of each input among the area's completed runs
         (`input_origins` — one eligible run is the origin, several need
         a `RunOutput` choice, a wrong choice is refused, none is a plain
         input; a run whose record does not read is never an origin, a
         choice that names it is refused, and an automatic decision made
         without it is warned of, `unreadable_warning`); for a full run
         the freeze gate (undecided blockers, the freeze or the
         registration, the acknowledgement over a failed audit); the
         imported code read per repository (`code_repos.read_code`), and
         for a full run refused when part of it cannot be recorded
      3. creation: git, environment and models read (`record_provenance` — a
         derived run resolves no model anew), then under one lock for a
         repeat: the draw counted and, with RESEED, its seed derived
         (`_repeat_draw`), mkdir, the record written (`_write_record`),
         a declared answer reading (`write_answer_reading`), the start
         mark (`write_start_mark`) and last the run's start file
         (`_write_start_file`, `run-starts/<run_id>.json`); a failure of
         any of them removes the directory

    A refusal in 1 or 2 is a SystemExit (a RuntimeError for the index
    header and a leak), and leaves no run directory behind. A start file
    that cannot be written, or exists already, is a SystemExit in 3 after
    mkdir, and the directory is removed. A listing of the untracked
    sources that git refuses is a SystemExit in 3 too
    (`_untracked_sources`), the directory removed.
    `class run` is the context manager around this."""

    #: the run's id: its directory's name and its row in the run index
    run_id: str
    #: a repeat's draw number (2, 3, …); None for a run that repeats none
    draw: int | None

    def __init__(
        self,
        experiment: str,
        config: dict,
        base_dir: Path,
        data: dict | NoInputs | None = None,
        run_kind: RunKind = PROBE,
        protocol: str | Path | None = None,
        derived_from: str | None = None,
        repeat_of: str | None = None,
        reseed: bool = False,
        answer_reading: str | Path | None = None,
    ) -> None:
        # 1. preparation — what the run is held to, read once
        prepared = prepare(base_dir, config, run_kind, protocol, derived_from)
        # 2. the start check — the order and every skip are visible here;
        #    helpers check the facts without reading a partly built Run
        require_registration(
            prepared.bound,
            prepared.block,
            prepared.config,
            prepared.run_kind == MEASUREMENT,
        )
        require_valid_reseed(prepared, repeat_of, reseed)
        # a declared answer reading: the module the script imports, under the
        # repository root, beside derived_from — refused otherwise
        reading = (
            AnswerReading(
                module=require_answer_reading(
                    base_dir, Path(sys.argv[0]).resolve(), answer_reading, derived_from
                ),
                labkit=_declared_under(),
            )
            if answer_reading is not None
            else None
        )
        obligations = lane(prepared.repeat_cost)
        if prepared.run_kind == MEASUREMENT and not obligations.foreground:
            limit = foreground_timeout()
            if limit is not None and os.environ.get("LABKIT_DETACHED") != "1":
                require_detached(base_dir, limit)
        _check_run_index(base_dir)
        if prepared.run_kind == MEASUREMENT:
            _require_no_open_twin(base_dir)
        # NO_INPUTS: the author's declaration, recorded as such; a data= left
        # out or empty records nothing, and a check holds that apart
        if isinstance(data, NoInputs):
            described: dict = {NO_INPUTS_KEY: NO_INPUTS_DECLARED}
        else:
            described = describe_data(data, base_dir) if data else {}
            if data:
                origins = _decide_origins_and_warn(base_dir, data, described)
                described = with_origins(described, origins)
        unfrozen_ack, audit_failed = False, None
        if prepared.run_kind == MEASUREMENT:
            unfrozen_ack, audit_failed = freeze_gate(base_dir, prepared)
        code = code_repos.read_code(tuple(sys.modules.values()))
        if prepared.run_kind == MEASUREMENT:
            code_repos.require_recordable(code)
        # 3. creation — the record, whole or not at all; the id and the
        # directory are drawn together under the guard below
        self.experiment = experiment
        self.script = Path(sys.argv[0]).name if sys.argv[0] else "<interactive>"
        self.base = base_dir
        self._protocol = prepared.bound.binding
        self._repeat_cost = prepared.repeat_cost
        self._promises = prepared.promises
        #: the completed run this one derives from, as the start check
        #: accepted it and config.json records it; None for a run that is
        #: not derived
        self.derived_from = prepared.derived_from
        #: the module a derived run declared it reads an answer with, None
        #: when it declared none (`answer_reading`)
        self.answer_reading = reading
        self._run_kind = prepared.run_kind
        self._data = described
        self._unfrozen_ack = unfrozen_ack
        self._audit_failed = audit_failed
        self._code = code
        #: the repository the area lies in, None outside one: its patch is
        #: the run's `uncommitted.patch`, which code.json names
        self._own_root = repo.git_root(base_dir)
        self._outputs: list[Path] = []
        # per .jsonl output: the runs its rows named at registration, None
        # when they could not be read
        self._held_before: dict[Path, set[str] | None] = {}
        self._metrics: dict = {}
        self._note = ""
        self._t0 = time.monotonic()
        provenance = record_provenance(
            base_dir, prepared.config, derived=prepared.derived_from is not None
        )
        # Count a repeat's draw and write its record under the same lock:
        # concurrent starts must not receive the same number, and `self.draw`
        # is the one number the script names its file by.
        guard = (
            index_lock(base_dir) if repeat_of is not None else contextlib.nullcontext()
        )
        with guard:
            self._repeat_of, self.draw, self._config = _repeat_draw(
                base_dir, repeat_of, reseed, prepared, described, provenance.models
            )
            self.run_id, self.dir = _make_run_dir(base_dir)
            try:
                self._write_record(provenance)
                if reading is not None:
                    write_answer_reading(self.dir, reading)
                # the mark says a start file is written for this run,
                # then it is: a failure of either leaves no run directory
                write_start_mark(self.dir)
                # the last step of the start, after every refusal and after
                # the record: a start that was refused left no start file,
                # and a start file names a run whose record was written.
                # Durable before the script's block runs; a failed write
                # refuses the start. Every kind: a probe can produce
                # numbers too.
                self._write_start_file(prepared.run_kind)
            except BaseException:
                shutil.rmtree(self.dir, ignore_errors=True)  # no half-made run
                raise

    def _write_start_file(self, run_kind: RunKind) -> None:
        """The run's start file (`run_starts`): its id, the protocol id it
        is bound to ("" unbound), the time now in UTC and RUN_KIND, whole
        and synced to disk, outside the run's directory.

        Side effects:
            Creates <area>/run-starts/<run_id>.json.

        Raises SystemExit naming the file when it cannot be written, or
        when a start file of this run id exists already — it is never
        overwritten: a run whose start is recorded nowhere outside its own
        directory does not start."""
        start = RunStart(
            self.run_id, self._protocol.get("id") or "", utc_now(), run_kind
        )
        path = start_path(self.base, self.run_id)
        try:
            write_start(self.base, start)
        except FileExistsError as exc:
            raise SystemExit(
                with_way_out(
                    f"runlog: {path} exists — a run with the id {self.run_id} "
                    f"started before, and its start file is never overwritten; "
                    f"this run did not start, and no run directory is left",
                    "start the run again: it draws a new id; the earlier start "
                    "file stays as it is",
                )
            ) from exc
        except OSError as exc:
            raise SystemExit(
                with_way_out(
                    f"runlog: the start of {self.run_id} could not be recorded in "
                    f"{path}: {exc} — the run did not start, and no run directory "
                    f"is left",
                    "make the area's run-starts/ writable, then start the run again",
                )
            ) from exc

    @property
    def config(self) -> dict:
        """The config as config.json records it — in its stored form (a
        tuple as a list), a reseeded repeat's derived seed included: what
        the script measures with. A new object each time; the record is not
        changed through it."""
        return json.loads(json.dumps(self._config, ensure_ascii=False))

    def draw_output(self, out: Path) -> Path:
        """OUT for a run that repeats none, else the repeat's own file
        `<stem>_draw<N><suffix>` beside it — the one name of a draw's
        output (`lanes`, the estimator skeleton)."""
        return (
            out
            if self.draw is None
            else out.with_name(f"{out.stem}_draw{self.draw}{out.suffix}")
        )

    def _untracked_sources(self) -> list[str]:
        """The untracked files beside the script, copied into the run's
        directory (`provenance.snapshot_untracked_sources`). Raises
        SystemExit naming git's refusal when git cannot list them, as every
        other refusal of a start reads: the copy would be missing where the
        record says nothing is untracked."""
        try:
            return snapshot_untracked_sources(self.dir)
        except repo.GitError as exc:
            raise SystemExit(
                with_way_out(
                    f"runlog: the untracked files beside the script could not "
                    f"be listed, so they cannot be copied into the run — {exc}; "
                    f"the run did not start, and no run directory is left",
                    "repair what git names, then start the run again",
                )
            ) from exc

    def _write_record(self, provenance: Provenance) -> None:
        """config.json — what this run was, written once at start — plus the
        script snapshot, the patch of a tree that carries the mark
        (`uncommitted.patch`), the count of the tracked run records it
        leaves out (`tree_changes.write_records_left_out`) and the imported
        code (`code_repos.write_code`); a patch above
        `tree_changes.PATCH_WARN_BYTES` and missing tracked run records are
        warned of. Not the protocol's settings
        head (protocol_block.PROTOCOL_HEAD_KEYS). Every field but the two
        snapshots is set on the run before this is called."""
        frozen = {
            "schema_version": RUN_SCHEMA,
            "experiment": self.experiment,
            "script": self.script,
            "protocol": self._protocol,
            "derived_from": self.derived_from,
            "repeat_of": self._repeat_of,
            "draw": self.draw,
            "run_kind": self._run_kind,
            "unfrozen_ack": self._unfrozen_ack,
            "audit_failed": self._audit_failed,
            "repeat_cost": self._repeat_cost,
            "promises": self._promises,
            "script_sha": snapshot_script(self.dir),
            "untracked_sources": self._untracked_sources(),
            "pid": os.getpid(),  # lets `active()` tell running from crashed
            "git": provenance.git,
            "git_full": provenance.git_full,
            "python": sys.version.split()[0],
            "env": provenance.env,
            "models_resolved": provenance.models,
            "started": now_stamp(),
            "command": list(sys.argv),  # how to start this run again
            "data": self._data,
            "config": self._config,
        }
        # whole or not at all, like every record file: a listing reading
        # config.json mid-write would see a damaged run (CODE-013 Publish
        # state atomically)
        write_atomic(
            self.dir / CONFIG_FILE, json.dumps(frozen, ensure_ascii=False, indent=2)
        )
        # A dirty tree makes the commit hash a lie: save what it doesn't
        # cover. Written exactly when the record carries the mark — a reader
        # holds the two against each other (`runs.patch_lost`,
        # `runs.patch_contradicts_record`) —, from the tree the mark was
        # decided from; empty when only untracked files differed.
        tree = provenance.tree
        if tree is not None and provenance.git.endswith(DIRTY_MARK):
            patch = code_patch(self.base, tree)
            write_atomic(patch_path(self.dir), patch)
            self._warn(large_patch_warning(patch, patch_path(self.dir).stat().st_size))
        if tree is not None:
            write_records_left_out(self.dir, tree)
            self._warn(missing_records_warning(tree))
        code_repos.write_code(self.dir, self._code, own_root=self._own_root)

    @staticmethod
    def _warn(sentence: str | None) -> None:
        """Print SENTENCE, a warning of the run's start, when there is one."""
        if sentence is not None:
            print(sentence)

    def output(self, *paths: str | Path) -> None:
        """Register the files this run WRITES.

        config.json freezes the inputs; without this, where a run wrote its
        data lives only in the script's code — whoever stands inside
        runs/<id>/ cannot answer "where did the data go?" without reading
        source. Registered
        paths land in `outputs.json` at finalize, with sha256 and line count
        taken AFTER the run, so the record describes the file as the run left
        it. Register the batch.Store target right next to opening it.

        A .jsonl output's rows of other runs are read HERE, at registration:
        those are the rows the run continues (`continues`). A foreign row
        that appears later was written during the run by something else,
        and stays foreign for finalize to hold. Continuing a completed run
        is said, never silent (`continued_warning`): its rows count as this
        run's. Where those rows depend on code, the row identity refuses a
        resume across a change (the estimator skeleton's `instrument()`
        carries the code) — a repair measured again into the faulty run's
        file would append nothing and report its rows as its own. A model's
        answers do not depend on the parser: a parser
        fix measured again re-reads them, and that stays possible. A derived
        run re-reads its parent's rows by design and is not told.
        """
        for p in map(Path, paths):
            held = _runs_held(p) if p.suffix == ".jsonl" else set()
            if held and self.derived_from is None:
                done = _completed_among(self.dir.parent, held - {self.run_id})
                if done:
                    print(continued_warning(p, done))
            self._outputs.append(p)
            if p.suffix == ".jsonl":
                self._held_before[p] = held

    def save_raw(self, name: str, content: str) -> Path:
        """Write a raw text artefact into the run's directory and return its path."""
        p = self.dir / name
        write_atomic(p, content)
        return p

    def metrics(self, **kv: object) -> None:
        """Add numbers to the run's metrics.json (written when the run
        finishes). Raises TypeError naming the key for a value JSON cannot
        hold (a numpy `bool_`): checked here, the run breaks off with its
        reason recorded; at the end it would fail as a bare json error naming
        no key and leave no failure.json."""
        for key, value in kv.items():
            try:
                json.dumps(value, allow_nan=True)
            except (TypeError, ValueError) as exc:
                raise TypeError(
                    f"run.metrics({key}=…): a {type(value).__name__} is not a JSON "
                    f"value ({exc}) — pass a plain number, bool, string, list or dict "
                    f"(e.g. bool(x), float(x))"
                ) from exc
        self._metrics.update(kv)

    def note(self, text: str) -> None:
        """Set the run's one-line note for the run index."""
        self._note = text

    def _finalize(self) -> None:
        """outputs.json, metrics.json, the served instruments compared,
        code.json completed with the modules imported during the run,
        completion.json, the index row — in that order (a break after
        metrics leaves `unfinalized`). An output problem (file absent at the
        end, a damaged row) is a NOTE in outputs.json and does not stop
        completion: `completed` vouches for the run's record, not for its
        outputs — `finalize` reads outputs.json and holds them.

        A run that is not derived reads, for every openai alias this PROCESS
        resolved behind a vllm-swap proxy — not only the aliases this run
        called: an alias resolved for an earlier run of the same process is
        compared too —, its `/health` once more (`llm.served_readings`).
        When the configuration digest changed or the end reports none, or
        when both the first answer and the end name a vLLM version and they
        differ (`served_instrument.instrument_changes`), the run writes failure.json
        and raises ServedInstrumentChanged: it stays `unfinalized`, its
        numbers on disk, because `completed` would vouch for one instrument.
        Otherwise completion.json records the readings (`served_instruments`)."""
        self._metrics.setdefault("duration_s", round(time.monotonic() - self._t0, 1))
        continues: set[str] = set()
        if self._outputs:
            rows = []
            for p in self._outputs:
                if p.exists():
                    with p.open("rb") as fh:
                        text_lines = sum(1 for _ in fh)
                    entry: dict = {
                        "path": recorded_path(p, self.dir),
                        "sha256": source_digest(p)[:RECORD_SHA_CHARS],
                        "lines": text_lines,
                    }
                    # A resumed file holds rows of the run that broke off:
                    # name it, so "this run continues that one" is in the
                    # record — the runs the file held when it was
                    # registered, never one whose rows came in meanwhile.
                    if p.suffix == ".jsonl":
                        held = self._held_before.get(p, set())
                        try:
                            rr = batch.row_runs(p)
                        except ValueError as exc:
                            entry["note"] = f"rows unreadable: {exc}"
                        else:
                            entry["rows_from"] = dict(sorted(rr.runs.items()))
                            entry["continues"] = sorted(
                                r
                                for r in rr.runs
                                if r != self.run_id and held is not None and r in held
                            )
                            if held is None:
                                entry["note"] = (
                                    "rows unreadable at registration: no run "
                                    "is continued"
                                )
                            continues.update(entry["continues"])
                    rows.append(entry)
                else:
                    rows.append(
                        {
                            "path": recorded_path(p, self.dir),
                            "sha256": None,
                            "lines": None,
                            "note": "registered, but absent at end of run",
                        }
                    )
            write_atomic(
                self.dir / OUTPUTS_FILE,
                json.dumps(rows, ensure_ascii=False, indent=2),
            )
        write_atomic(
            metrics_path(self.dir),
            json.dumps(self._metrics, ensure_ascii=False, indent=2),
        )
        # a derived run makes no model call: an alias the process resolved
        # for another run is not this run's instrument
        served = llm.served_readings() if self.derived_from is None else {}
        changes = [
            f"{alias}: {change}"
            for alias, at_end in served.items()
            for change in served_instrument.instrument_changes(
                at_end.start_digest, at_end.first_version, at_end.end
            )
        ]
        if changes:
            changed = served_instrument.ServedInstrumentChanged(
                with_way_out(
                    f"runlog: the served instrument of {self.run_id} changed during "
                    f"the run — {'; '.join(changes)}. The run stays unfinalized, "
                    f"its numbers on disk: the answers may come from two instruments",
                    "serve one configuration for the whole run (one vllm-swap "
                    "session, swap-models.toml unchanged), then run it again",
                )
            )
            write_failure(self.dir, type(changed), changed)
            raise changed
        # Order matters, and this is the reason for it: results first, then
        # the confirmed completion, then the index. A break after metrics
        # leaves `unfinalized` (numbers on disk, run not finished); a break
        # after completion.json leaves a run the index missed but `reindex`
        # can rebuild in full.
        code_repos.write_code(
            self.dir,
            self._code,
            code_repos.read_code(tuple(sys.modules.values())),
            own_root=self._own_root,
        )
        # tracked files only: the run's own untracked products are not drift
        git_end = git_state(self.base, untracked=False)
        write_atomic(
            self.dir / COMPLETION_FILE,
            json.dumps(
                {
                    "schema_version": RUN_SCHEMA,
                    "finished": now_stamp(),
                    "git": git_end,
                    "git_full": repo.head_sha(self.base),
                    "note": self._note,
                    "continues": sorted(continues),
                    # per openai alias behind vllm-swap: start digest, first
                    # vLLM version, and the reading at the end
                    "served_instruments": {
                        alias: {
                            "start_digest": at_end.start_digest,
                            "first_vllm_version": at_end.first_version,
                            "digest": at_end.end.digest,
                            "tool": at_end.end.tool,
                            "vllm_version": at_end.end.vllm_version,
                        }
                        for alias, at_end in sorted(served.items())
                    },
                },
                ensure_ascii=False,
                indent=2,
            ),
        )
        row = index_row(
            self.run_id,
            git_end,
            self.script,
            self._data,
            self._config,
            self._metrics,
            self._note,
            self._protocol.get("id") or "",
        )
        with index_lock(self.base):
            append_row(self.base / RUN_INDEX, row)
        dur = self._metrics.get("duration_s", 0)
        if os.environ.get("LABKIT_NOTIFY") == "1" or dur >= _NOTIFY_MIN_S:
            notify_desktop(
                f"run finished: {self.experiment}",
                f"{self.run_id} · {dur}s · {len(self._metrics)} metric(s)",
            )


@dataclass(frozen=True)
class ActiveRun:
    """A run of the area that is not completed, as `active` sees it: what it
    is (`state`, `alive` from the recorded pid) beside what it recorded
    (`config`). An unreadable record has no config and says why (`error`).
    The two are kept apart — merged into one dict, a record key named like
    a computed one would have overwritten it."""

    run_id: str
    dir: Path
    state: RunState
    alive: bool | None  # None: unreadable, or liveness undecidable
    config: RunConfig | None  # None exactly when `error` is set
    error: str | None

    def __post_init__(self) -> None:
        if (self.config is None) == (self.error is None):
            raise ValueError(
                f"{self.dir}: an ActiveRun has a config or an error, exactly one"
            )


def active(base_dir: str | Path) -> list[ActiveRun]:
    """Runs in this area that are not completed, each with its `state`.

    This is what makes parallel work cheap — before starting an experiment you
    LOOK instead of asking: which runs are live, and which files do they read
    and write (their config). `alive` distinguishes a running process from a
    crashed one by checking the recorded pid; `state` says what the run
    directory is (see `run_state`).

        runlog <area>        (the installed console command)
    """
    out: list[ActiveRun] = []
    for rd in run_dirs(Path(base_dir)):
        d, cfg = rd.dir, rd.config
        if rd.error is not None:
            out.append(ActiveRun(d.name, d, UNREADABLE, None, None, rd.error))
            continue
        if cfg is None:
            continue
        alive = is_alive(cfg.pid, cfg.script)
        state = run_state(d, alive)
        if state == COMPLETED:
            continue
        out.append(ActiveRun(d.name, d, state, alive, cfg, None))
    return out


class run:
    """Context manager: `with runlog.run("name", config={...}, data={...}) as r:`
    — every refusal and every record is `Run.__init__` (see its docstring);
    `__exit__` finalizes on a clean exit, a crash leaves the dir without
    metrics.json (visible). A derived run (`derived_from`), with or without
    a declared answer reading, refuses every model call through `llm` from
    `__enter__` to the end of `__exit__`, in every thread
    (`llm.refusing_calls`). A run that is not derived opens no refusal of
    its own; the refusal is process-wide, so while a derived run is open a
    call made for any other run of the process is refused as well."""

    def __init__(
        self,
        experiment: str,
        config: dict,
        base_dir: str | Path | None = None,
        data: dict | NoInputs | None = None,
        run_kind: RunKind = PROBE,
        protocol: str | Path | None = None,
        derived_from: str | None = None,
        repeat_of: str | None = None,
        reseed: bool = False,
        answer_reading: str | Path | None = None,
    ) -> None:
        # `protocol`, `derived_from`, `repeat_of`, `reseed`, `answer_reading`
        # last: no existing positional call shifts.
        base = Path(base_dir) if base_dir else Path(sys.argv[0]).resolve().parent
        self._run = Run(
            experiment,
            config,
            base,
            data,
            run_kind=run_kind,
            protocol=protocol,
            derived_from=derived_from,
            repeat_of=repeat_of,
            reseed=reseed,
            answer_reading=answer_reading,
        )
        self._held = contextlib.ExitStack()

    def __enter__(self) -> Run:
        parent = self._run.derived_from
        if parent is not None:
            self._held.enter_context(
                llm.refusing_calls(
                    self._run.run_id,
                    f"it derives from {parent} (derived_from), and "
                    f"{DERIVED_RUN_CONTRACT}",
                )
            )
        return self._run

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        _tb: TracebackType | None,
    ) -> bool:
        with self._held:  # the call refusal ends with the run
            if exc_type is None:
                self._run._finalize()  # crash -> dir stays without metrics.json (visible)
                return False
            try:
                write_failure(
                    self._run.dir, exc_type, exc
                )  # the reason stays with the run
            except OSError as err:  # never mask the exception that ended the run
                console.progress(
                    "runlog",
                    f"could not record why {self._run.run_id} broke off: {err}",
                )
            return False


#: the states of a run still open: alive, or a pid that exists where its
#: command line cannot be read (`runs.run_state`)
OPEN_STATES = ("running", "unknown")


def still_open(r: ActiveRun) -> bool:
    """Is R, a run `active` lists, still open: in OPEN_STATES and without a
    failure.json — a run that broke off recorded why, even while the
    process that ran it lives on (a test, a notebook). The one rule
    `labkit-next`, the twin refusal and `runlog --wait` share. Raises
    RunConfigError on a failure.json that does not read."""
    return r.state in OPEN_STATES and read_failure(r.dir) is None


def open_runs(base_dir: str | Path) -> list[ActiveRun]:
    """The runs of BASE_DIR still open (`still_open`)."""
    return [r for r in active(base_dir) if still_open(r)]


@dataclass(frozen=True)
class Busy:
    """What keeps an area busy: its open runs (`still_open`) and the
    commands `runlog start` detached that still run and that no open run
    names by its pid (`unopened`) — a stamped script prepares its rows
    before `runlog.run` opens the record, a wrapper's run records another
    pid. Empty: the area is idle."""

    runs: list[ActiveRun]
    unopened: list[DetachedStart]

    def __bool__(self) -> bool:
        return bool(self.runs or self.unopened)


def busy_of(live: list[ActiveRun], starts: list[DetachedStart]) -> Busy:
    """The Busy of an area whose runs `active` lists as LIVE and whose
    detached starts are STARTS (`detached.starts`). Pure: `runlog --wait`
    reads both once per poll and tells the failures apart from them."""
    open_now = [r for r in live if still_open(r)]
    pids = {r.config.pid for r in open_now if r.config is not None}
    return Busy(open_now, [s for s in starts if s.running and s.pid not in pids])


def busy(base_dir: str | Path) -> Busy:
    """Is BASE_DIR busy (`Busy`)? The one answer `labkit-next` and `runlog
    --wait` give to "is a run still going here". The twin refusal reads
    only `open_runs`: it refuses a second writer of the same rows, and a
    start writes none before its run opens. Raises console.Refused on a
    start record that does not read (`detached.starts`)."""
    return busy_of(active(base_dir), detached.starts(Path(base_dir)))


def open_twins(base_dir: str | Path, script: str) -> list[ActiveRun]:
    """The runs of BASE_DIR still open (`open_runs`) that run SCRIPT in
    another process — a second writer comes from another process; one
    process opening its runs one after another (a sweep) is no twin."""
    return [
        r
        for r in open_runs(base_dir)
        if r.config is not None
        and r.config.script == script
        and r.config.pid != os.getpid()
    ]


def _require_no_open_twin(base_dir: str | Path) -> None:
    """Refuse a measurement while a run of the same script is still open in
    the area: a low-cost run that outlasts the agent's tool limit goes to
    the background, and the next start would resume into its rows —
    overlapping runs write rows another run made. A crashed or completed
    run holds nothing.
    Raises SystemExit naming the open run and the wait."""
    script = Path(sys.argv[0]).name if sys.argv[0] else "<interactive>"
    twins = open_twins(base_dir, script)
    if twins:
        named = ", ".join(
            f"{r.run_id} (pid {r.config.pid if r.config else '?'})" for r in twins
        )
        raise SystemExit(
            with_way_out(
                f"runlog: {script} is still measuring in {base_dir}: {named} — a "
                f"second measurement beside it would read and write the same files",
                f"wait for it (`{wait_command(Path(base_dir))}`), then read its result",
            )
        )


@dataclass(frozen=True)
class Unindexed:
    """What the run folders hold that the run index does not
    (`unindexed`): the ROWS of completed runs without one, the INCOMPLETE
    runs' ids, the UNREADABLE runs' errors (damaged, or written before
    schema 4), and NO_RECORD, folders that hold no config.json."""

    rows: list[list[str]]
    incomplete: list[str]
    unreadable: list[str]
    no_record: list[str]  # folders under runs/ without config.json: no run


def unindexed(base_dir: Path, indexed: set[str]) -> Unindexed:
    """The runs of BASE_DIR not among INDEXED (`Unindexed`): a completed one
    as its index row, read from its record; reads, writes nothing."""
    rows: list[list[str]] = []
    incomplete: list[str] = []
    unreadable: list[str] = []
    no_record: list[str] = []
    for rd in run_dirs(base_dir):
        d, cfg = rd.dir, rd.config
        if d.name in indexed:
            continue
        if rd.error is not None:
            unreadable.append(rd.error)
            continue
        if cfg is None:
            no_record.append(d.name)
            continue
        if run_state(d, alive=False) != COMPLETED:
            incomplete.append(d.name)
            continue
        comp = read_completion(d)
        rows.append(
            index_row(
                d.name,
                str(comp.get("git", "")),
                cfg.script or "",
                cfg.data,
                cfg.config,
                read_metrics(metrics_path(d)),
                str(comp.get("note", "")),
                cfg.protocol.id or "",
            )
        )
    return Unindexed(rows, incomplete, unreadable, no_record)


def reindex(base_dir: Path) -> int:
    """Rebuild the run index (runs.tsv) from the run folders: append a row for
    every completed run that has none (`unindexed`). Never rewrites.

    A row that exists stays untouched. Only runs with both completion
    markers are indexed; a run whose metadata cannot be read (damaged, or
    written before schema 4) is reported, never indexed — exit 2. An index
    that does not read (`read_index`: old columns, a row cut short) or
    lists a run twice (`index_refusal`) is refused, exit 2.
    """
    index = base_dir / RUN_INDEX
    with index_lock(base_dir):
        try:
            _, rows = read_index(index)
        except RunIndexError as exc:
            console.refuse(exc.tool, exc.why)
            return 2
        why = index_refusal(index, rows)
        if why is not None:
            console.refuse("runlog", why)
            return 2
        found = unindexed(base_dir, {row[0] for row in rows if row})
        for row in found.rows:
            append_row(index, row)
    print(f"runlog: {len(found.rows)} row(s) appended to {index}.")
    for name in found.incomplete:
        print(f"  {name}: not completed — nothing to index.")
    for err in found.unreadable:
        print(f"  NOT INDEXED: {err}")
    for name in found.no_record:
        print(f"  {name}: no config.json — no run record, nothing to index.")
    return 2 if found.unreadable else 0
