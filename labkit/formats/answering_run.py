"""answering_run — which run answers for a protocol, one choice for every reader.

The run facts a choice rests on (state, binding), the repeats of a run
and whether they are comparable (`repeats_of`, `repeat_mismatch`,
`next_draw`), the bound runs of a protocol and the newest one, a tie
within one second refused rather than guessed (`same_second_rival`),
the answering run — the adopted one, else the newest — with the reasons
the others were excluded (`bound_answering_run`), whether an audit may
read a run its command names (`named_run_refusal`), the first measurements in git's order
over given records (`first_measurement_groups`; the area state reads them,
`area_state.Measured`). intent-check, finalize, recheck and
labkit-params read the choice here; a run's own `derived_from` chain and
the run that recorded its model are a run record's question
(`runs.lineage`, `runs.model_provenance_run`). Read-only.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import cast

from labkit.formats.runs import metrics_path, run_path, runs_path
from labkit.formats import promises, protocol_block
from labkit.formats.gate import (
    BLOCKER,
    GUARANTEED,
    OPEN_RULE,
    TECHNICAL_RULE,
    GateFinding,
    RuleAssignment,
)
from labkit.formats.gate import LAB_004, LAB_043
from labkit.formats.repo import commit_known, earliest_commits
from labkit.formats.commands import Command, measure_command
from labkit.formats.digests import digest
from labkit.formats.runs import (
    COMPLETED,
    JsonObject,
    MEASUREMENT,
    ProtocolBinding,
    RECORD_TABLES,
    RunConfig,
    RunConfigError,
    RunDir,
    RunState,
    UNREADABLE,
    as_stored,
    binding_of,
    completed_runs,
    data_entries,
    read_metrics,
    read_run_config,
    read_run_dir,
    recorded_commit,
    run_dirs,
    run_state,
)


@dataclass(frozen=True)
class RunFacts:
    """What a run directory says about itself, read once: its state and its
    binding, and — for a run left out of a choice — why.

    Attributes:
        dir: The run directory.
        state: `unreadable` for a config.json that cannot be read (never
            `corrupt` — that word is completion.json without metrics.json),
            else `run_state` with liveness not asked: a run still
            finalizing in another process reads as `unfinalized`.
        binding: The protocol it was started under; unbound for an
            unreadable run, whose binding is unknowable.
        why: The reason it cannot answer — the RunConfigError's sentence for
            an unreadable run, the exclusion `bound_runs` gives — or None.
        repeat_of: The run this one repeats (`repeat_of` in its record), None
            for a run of its own or an unreadable one.
    """

    dir: Path
    state: RunState
    binding: ProtocolBinding
    why: str | None = None
    repeat_of: str | None = None

    @property
    def metrics(self) -> Path:
        """The run's metrics.json (it may not exist)."""
        return metrics_path(self.dir)


def run_facts(run_dir: Path) -> RunFacts | None:
    """The `RunFacts` of RUN_DIR, or None for a directory without
    config.json — not a run. An unreadable config.json is a run in state
    `unreadable` with the reason in `why`: it stays in the listing the
    operator reads instead of vanishing, and it is never chosen.
    `runlog.active` asks liveness."""
    return facts_of(read_run_dir(run_dir))


def facts_of(rd: RunDir) -> RunFacts | None:
    """The `RunFacts` of the record RD: its state read from the directory
    (liveness not asked), its binding and its repeat; None for a directory
    without a record. The area state reads every present run's facts once
    (`area_state.AreaState.run_facts`), and the choice runs over them."""
    if rd.error is not None:
        return RunFacts(rd.dir, UNREADABLE, ProtocolBinding(None, None), rd.error)
    if rd.config is None:
        return None
    return RunFacts(
        rd.dir,
        run_state(rd.dir, alive=False),
        rd.config.protocol,
        repeat_of=rd.config.repeat_of,
    )


def repeats_of(area: Path, run_id: str) -> list[Path]:
    """The completed repeats of RUN_ID in draw order (2, 3, …) — by the
    recorded `draw`, not by name: run ids carry the start second and a random
    suffix, so two repeats started in one second sort by chance."""
    return [d for _, d in _numbered_repeats(area, run_id)]


def _repeats(area: Path, run_id: str) -> list[tuple[int, RunDir]]:
    """(recorded draw, run) of every repeat of RUN_ID ever started.

    Raises RunConfigError for a run whose config.json cannot be read — it
    cannot say whether it is a draw of RUN_ID, and dropping it would show a
    spread over fewer draws than were taken, or hand its number out again —
    and for a repeat without an integer `draw`."""
    found: list[tuple[int, RunDir]] = []
    for rd in run_dirs(area):
        if rd.error is not None:
            raise RunConfigError(rd.error)
        if rd.config is None or rd.config.repeat_of != run_id:
            continue
        draw = rd.config.draw
        if draw is None:
            raise RunConfigError(
                f"{rd.dir}/config.json: a repeat without an integer `draw`"
            )
        found.append((draw, rd))
    return found


def _numbered_repeats(area: Path, run_id: str) -> list[tuple[int, Path]]:
    """(recorded draw, run dir) of RUN_ID's completed repeats, by draw. Two
    completed repeats with one draw number raise: the lock reserves each
    number once, so a second holder was copied or written by hand. So does
    a repeat whose seed is neither the parent's nor its derived one
    (`repeat_seed_problem`) — a seed no runlog wrote. Without the parent's
    config.json its seed is not known here and the seeds go unchecked; the
    missing parent is draw 1, refused where it is read. An unreadable one
    raises (`read_run_config`)."""
    held = [
        (draw, rd.dir, rd.config)
        for draw, rd in _repeats(area, run_id)
        if rd.config is not None and run_state(rd.dir, alive=False) == COMPLETED
    ]
    parent_run = read_run_config(run_path(area, run_id)) if held else None
    if parent_run is not None:
        parent = _table(parent_run.repeat_basis(), "config")
        for draw, rd_dir, cfg in held:
            why = repeat_seed_problem(
                parent, _table(cfg.repeat_basis(), "config"), run_id, draw
            )
            if why:
                raise RunConfigError(f"{rd_dir}/config.json: {why}")
    found = sorted((draw, rd_dir) for draw, rd_dir, _ in held)
    for (a, da), (b, db) in zip(found, found[1:]):
        if a == b:
            raise RunConfigError(
                f"{da.name} and {db.name} both record draw {a} of {run_id}"
            )
    return found


def next_draw(area: Path, run_id: str) -> int:
    """The draw number a new repeat of RUN_ID gets: the run itself is draw 1,
    every repeat ever started — completed, running or crashed — holds its
    number, so the next is one past the highest. runlog counts it under its
    index lock (Run.draw); a crashed draw leaves a gap, never a reuse."""
    return 1 + max([1, *(draw for draw, _ in _repeats(area, run_id))])


#: the one config key a repeat may change, and only when the script asks
#: runlog to draw it anew (`reseed`): the seed of a fit, set to `repeat_seed`
#: of the parent and the draw — a spread over seeds, with no seed the script
#: or the person chooses
REPEAT_SEED_KEY = "seed"


def repeat_seed(run_id: str, draw: int) -> int:
    """The seed draw DRAW of RUN_ID gets when its seed is drawn anew: the
    first four bytes of sha256("<run_id>:<draw>") (`digests.digest`, eight
    hex characters) as an unsigned integer —
    below 2**32, which numpy's and scikit-learn's `random_state` take.
    Anyone recomputes it from the repeat's record (`repeat_of`, `draw`);
    two draws of one run differ unless their digests collide in those four
    bytes. Raises ValueError for a draw below 2 (draw 1 is the run itself,
    with its own seed)."""
    if draw < 2:
        raise ValueError(f"draw {draw}: a repeat is draw 2 or later")
    return int(digest(f"{run_id}:{draw}".encode(), chars=8), 16)


def repeat_seed_problem(
    parent: JsonObject, repeat: JsonObject, run_id: str, draw: int
) -> str | None:
    """Why the config REPEAT of draw DRAW of RUN_ID carries a seed no
    repeat may carry, or None: REPEAT_SEED_KEY is the parent's (a repeat
    without `reseed`) or `repeat_seed(run_id, draw)` (with it), absent
    exactly when the parent's is. Pure; PARENT and REPEAT are config
    tables as recorded."""
    if REPEAT_SEED_KEY not in parent and REPEAT_SEED_KEY not in repeat:
        return None
    mine = repeat.get(REPEAT_SEED_KEY)
    if REPEAT_SEED_KEY in repeat and as_stored(mine) in (
        _shown(parent, REPEAT_SEED_KEY),
        as_stored(repeat_seed(run_id, draw)),
    ):
        return None
    return (
        f"config {REPEAT_SEED_KEY}: {_shown(repeat, REPEAT_SEED_KEY)} is neither the "
        f"parent's ({_shown(parent, REPEAT_SEED_KEY)}) nor the derived seed of draw "
        f"{draw} ({repeat_seed(run_id, draw)})"
    )


def draws(area: Path, run_id: str) -> list[tuple[int, Path]]:
    """(draw, run dir) for RUN_ID and its completed repeats, draw 1 first —
    what an analysis reads to show the spread of the number."""
    return [(1, run_path(area, run_id)), *_numbered_repeats(area, run_id)]


def repeat_mismatch(
    parent_run: RunConfig,
    new: JsonObject,
    reseed_of: tuple[str, int] | None = None,
) -> list[str]:
    """Why a run whose config.json would be NEW is no comparable repeat of
    PARENT_RUN, [] when it is — compared on `RunConfig.repeat_basis`, the keys
    NEW carries too: the same protocol, the
    same promise snapshot (block and every declared scope's digest), the same
    measure script, the same resolved model, the same experiment config
    (prompt digest, model alias, constants, sampling) and the same inputs
    (data= digests and rows) — the job set follows from these. A
    repeat that differs in any of these measures something else, and its
    spread would be noise of the change, not of the model.

    NEW may hold Python values not yet written: it is compared as
    config.json would store it (a tuple as a list), and values are compared
    by their JSON text, so `1` is not `true` and a missing config key is not
    `null`. A record table (`runs.RECORD_TABLES`) absent on one side, null
    on the other or an object on one only differs; a table that is neither
    raises RunConfigError.

    With RESEED_OF = (the parent's id, the draw) — a repeat whose seed runlog
    draws anew — the config key REPEAT_SEED_KEY is held to
    `repeat_seed(*RESEED_OF)`, derived here, instead of the parent's: the
    parent must record an integer one, NEW must carry exactly the derived
    value; every other key stays the parent's."""
    parent = parent_run.repeat_basis()
    new = json.loads(json.dumps(new, ensure_ascii=False))
    out: list[str] = [
        f"{key}: {_form(parent, key)} in the parent, {_form(new, key)} here"
        for key in RECORD_TABLES
        if _form(parent, key) != _form(new, key)
    ]
    pid = binding_of(parent).id
    if pid != binding_of(new).id:
        out.append(f"protocol {binding_of(new).id} is not {pid}")
    pp, np_ = _table(parent, "promises"), _table(new, "promises")
    if pp.get("block_sha") != np_.get("block_sha"):
        out.append("the promise block changed")
    elif as_stored(pp) != as_stored(np_):
        # same block, other code: a declared scope's digest moved
        out.append("the code a promise rests on changed (declared_scope_sha)")
    if parent.get("script_sha") != new.get("script_sha"):
        out.append("the measure script changed (script_sha)")
    if as_stored(_table(parent, "models_resolved")) != as_stored(
        _table(new, "models_resolved")
    ):
        out.append("the model resolved differently (models_resolved)")
    out += _config_mismatch(_table(parent, "config"), _table(new, "config"), reseed_of)

    def digests(cfg: JsonObject, which: str) -> JsonObject:
        entries = data_entries(_table(cfg, "data"), f"the {which} run's record")
        return {e.key: (e.sha256, e.rows) for e in entries}

    if digests(parent, "parent") != digests(new, "new"):
        out.append("the inputs (data=) differ")
    return out


def _table(cfg: JsonObject, key: str) -> JsonObject:
    """CFG[KEY] as an object; absent and null give an empty one — whether a
    side has the table at all is `_form`'s question. Raises RunConfigError
    for any other value: a damaged table is not an empty one."""
    value = cfg.get(key)
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise RunConfigError(f"{key} = {value!r}, not an object")
    return cast(JsonObject, value)


def _form(cfg: JsonObject, key: str) -> str:
    """How CFG holds table KEY: absent, null or an object (`_table` refuses
    any other value)."""
    if key not in cfg:
        return "absent"
    if cfg[key] is None:
        return "null"
    _table(cfg, key)
    return "an object"


def _config_mismatch(
    pc: JsonObject, nc: JsonObject, reseed_of: tuple[str, int] | None
) -> list[str]:
    """Why the config NC is not the parent's PC, key by key — with
    RESEED_OF, REPEAT_SEED_KEY held to `repeat_seed(*RESEED_OF)` instead (the
    parent must record an integer one); `repeat_mismatch` says the rest."""
    out = [
        f"config {key}: {_shown(pc, key)} → {_shown(nc, key)}"
        for key in sorted(set(pc) | set(nc))
        if not (reseed_of is not None and key == REPEAT_SEED_KEY)
        and (key not in pc or key not in nc or as_stored(pc[key]) != as_stored(nc[key]))
    ]
    if reseed_of is None:
        return out
    seed = pc.get(REPEAT_SEED_KEY)
    if not isinstance(seed, int) or isinstance(seed, bool):
        out.append(
            f"config {REPEAT_SEED_KEY}: the parent records {_shown(pc, REPEAT_SEED_KEY)}, "
            f"no integer seed — a repeat draws only a seed the parent had"
        )
    derived = repeat_seed(*reseed_of)
    if REPEAT_SEED_KEY not in nc or as_stored(nc[REPEAT_SEED_KEY]) != as_stored(
        derived
    ):
        out.append(
            f"config {REPEAT_SEED_KEY}: {_shown(nc, REPEAT_SEED_KEY)}, the derived "
            f"seed of this draw is {derived}"
        )
    return out


def _shown(cfg: JsonObject, key: str) -> str:
    return as_stored(cfg[key]) if key in cfg else "(absent)"


def is_measurement(rd: RunDir) -> bool:
    """Is the run RD a measurement — `run_kind = "measurement"` in its
    record (`runs.MEASUREMENT`), or a record that cannot be read (it may be
    one)? A preparation or probe run measures nothing; a repeat is a
    measurement. A reader of a record that reads asks its `run_kind`
    against `runs.MEASUREMENT`. This one reads the record alone, so every
    record that does not read counts; a check that asks "may this run
    have measured" asks `area_state.Measured.may_have_measured`, which
    also reads the kind the run's start file names."""
    return rd.error is not None or (
        rd.config is not None and rd.config.run_kind == MEASUREMENT
    )


def is_unrepeated_measurement(rd: RunDir) -> bool:
    """Is the run RD a measurement whose record reads and that is no repeat
    (`run_kind = "measurement"`, no `repeat_of`)? Only such a run can be a
    first measurement. Not `is_measurement`, which counts a repeat and a record that
    does not read. The one home of the condition: the first measurements
    (`first_measurement_groups`) and the measurements a run without a
    record is ordered against (`area_state.measurements_without_record`)."""
    return (
        rd.config is not None
        and rd.config.run_kind == MEASUREMENT
        and rd.config.repeat_of is None
    )


def bound_runs(
    facts: Sequence[RunFacts], pid: str
) -> tuple[list[RunFacts], list[RunFacts]]:
    """(runs bound to `pid` and completed, everything else with its `why`),
    in FACTS' order — the facts of every present run of the area, oldest
    first (`area_state.Measured.bound`).

    Only the first list may feed an automatic choice. The second carries
    the reason it was left out, for the operator who has to look. The
    binding is the id and nothing else — `protocol.path` is a hint for
    humans, never a selection criterion: it goes stale by design.
    """
    taken: list[RunFacts] = []
    left: list[RunFacts] = []
    for f in facts:
        bound_to = f.binding.id
        if f.state != COMPLETED:
            why = f.why or f.state
        elif f.repeat_of is not None:
            why = f"a repeat of {f.repeat_of} — supporting evidence, never the answer"
        elif bound_to == pid:
            taken.append(f)
            continue
        elif bound_to:
            why = f"bound to {bound_to}"
        else:
            why = "unbound (no protocol id at run time)"
        left.append(replace(f, why=why))
    return taken, left


def first_measurement_groups(
    records: Sequence[RunDir], pid: str, repo: Path | None
) -> list[list[RunDir]]:
    """The first measurements of PID among RECORDS — where the registered
    question first met the data —, every run at each first position: all
    runs at each earliest commit, each run whose commit cannot be placed
    on its own; each group sorted by name, the groups by their first run's
    name. [] when PID has none. A measurement is a run bound to PID that
    declared itself one (`run_kind="measurement"`, no repeat), finished or
    not, present or read back from a commit (`RunDir.from_commit`); a run
    whose record cannot be read is not among them. The registration is held
    to the commit each of them recorded (`report_check.registration_gaps`):
    what stood before the number is what that commit holds. Read through
    the area state (`area_state.Measured.first_groups`, `firsts`).

    Git's history orders the measurements, not the clock: one precedes
    another when the commit it recorded (`runs.recorded_commit`) is an
    ancestor of the other's (`repo.earliest_commits` in REPO, the
    repository the area lies in). A run id is local time — a run started
    under another `TZ` sorts hours away — so it orders only runs at one
    commit, which share their verdict: the earliest by name stands for
    them. Every measurement no other one provably preceded is first:

    - on a linear history, the one at the oldest commit;
    - on diverged history (a rebase, an amend, a side branch: neither
      commit is an ancestor of the other), one per branch;
    - a run whose commit cannot be placed — none recorded, one REPO does
      not hold (`repo.commit_known`), or REPO None (no repository) — is
      first as well: nothing shows that another came before it.

    Runs at one commit share a committed protocol, not necessarily a
    promise block (the tree may have differed between them), so a reader of
    the registration they recorded reads every one; a run id does not
    choose among them. The rejected orders and the limits:
    docs/notes/2026-10-27-first-measurement-order.md. Raises RuntimeError
    when git fails."""
    measured = [
        (rd, cfg)
        for rd in records
        if (cfg := rd.config) is not None
        and cfg.protocol.id == pid
        and is_unrepeated_measurement(rd)
    ]
    if repo is None:
        return [[rd] for rd, _ in sorted(measured, key=lambda m: m[0].dir.name)]
    groups: list[list[RunDir]] = []
    at: dict[str, list[RunDir]] = {}  # each recorded commit: its runs
    for rd, cfg in measured:
        commit = recorded_commit(cfg)
        if commit is None:
            groups.append([rd])
        else:
            at.setdefault(commit, []).append(rd)
    known = [c for c in at if commit_known(repo, c)]
    groups += [at[c] for c in at if c not in known]
    groups += [at[c] for c in earliest_commits(repo, known)]
    groups = [sorted(g, key=lambda rd: rd.dir.name) for g in groups]
    return sorted(groups, key=lambda g: g[0].dir.name)


def first_registrations(
    groups: Sequence[Sequence[RunDir]],
) -> dict[str, tuple[RunDir, JsonObject]]:
    """Every promise block the first measurements recorded — GROUPS, every
    run at each first position (`area_state.Measured.first_groups`): its
    digest → (the first run by name that recorded it, its snapshot). One
    entry is the registration that stood before the number; several are a
    registration that cannot be told (the contract that a registration
    stands as it stood at its first measurement:
    docs/notes/2026-10-27-new-registration-contracts.md, section K3).
    A run that recorded no block is left out."""
    out: dict[str, tuple[RunDir, JsonObject]] = {}
    for rd in (rd for group in groups for rd in group):
        snap = rd.config.promises if rd.config is not None else None
        if snap is not None:
            out.setdefault(snap["block_sha"], (rd, snap))
    return out


def newest_with_intent_keys(
    cands: list[RunFacts],
) -> tuple[Path | None, int, bool]:
    """Among already-eligible runs: (metrics path, newer runs skipped for
    reporting no intent key, whether the chosen one reports any).

    A producer or probe run writes a metrics.json too, and holding the
    promises against THAT file reports every promise as unimplemented.
    When NO candidate reports an intent key, the newest is returned with
    skipped = 0 and reports_intent_keys = False — the caller says so,
    instead of a probe run passing as the answer.
    """
    skipped = 0
    for facts in reversed(cands):
        if promises.reported_ids(read_metrics(facts.metrics)):
            return facts.metrics, skipped, True
        skipped += 1
    return (cands[-1].metrics, 0, False) if cands else (None, 0, False)


def start_second(run_dir: Path) -> str:
    """The start second a run id carries (everything before the suffix):
    two runs that share it sort by their random suffix, not by start."""
    return run_dir.name.rsplit("_", 1)[0]


def same_second(a: Path, b: Path) -> bool:
    """Whether two DIFFERENT runs started in the same second — the one rule
    for a tie the run ids cannot break: the answering choice, its
    unreadable-run guard and `newest_completed` all ask here; no caller
    compares the seconds itself."""
    return a != b and start_second(a) == start_second(b)


def _not_older(run_dir: Path, chosen: Path) -> bool:
    """Whether RUN_DIR may have started after CHOSEN: newer by name, or
    started in the same second — the random suffix orders those by
    chance."""
    return run_dir.name > chosen.name or same_second(run_dir, chosen)


def newest_completed(area: Path, *, with_repeats: bool) -> Path | None:
    """The newest completed run of the area (`completed_runs`), None without
    one — refusing a tie: when the last two started in the same second the
    run ids cannot say which is newest. The scorer's run and runlog's
    "last finished" line read here; the answering choice adds the binding
    and the intent keys (`bound_answering_run`).

    Raises:
        RunConfigError: An unreadable run, or two newest runs in one second.
    """
    done = completed_runs(area, with_repeats=with_repeats)
    if len(done) >= 2 and same_second(done[-1], done[-2]):
        raise RunConfigError(
            f"{done[-2].name} and {done[-1].name} started in the same second — "
            f"the run ids cannot say which is newest; move the one that does "
            f"not count out of runs/"
        )
    return done[-1] if done else None


def newer_unreadable(chosen: Path, rest: list[RunFacts]) -> str | None:
    """Why the choice must not stand: a run NEWER than the chosen one, or
    started in the same second, whose config.json cannot be read. Its
    binding is unknowable, so it may be the run that answers — choosing an
    older one past it is what `runs.read_run_config` says must not
    happen."""
    bad = [f for f in rest if f.state == UNREADABLE and _not_older(f.dir, chosen)]
    if not bad:
        return None
    return f"{len(bad)} newer run(s) cannot say which protocol they belong to — " + (
        "; ".join(f.why or UNREADABLE for f in bad)
    )


def same_second_rival(
    chosen: Path, taken: list[RunFacts], has_keys: bool
) -> str | None:
    """Why the choice must not stand: another bound run of the same standing
    (reporting an intent key, if the chosen one does) started in the same
    second. The run id carries the second and a random suffix, so which of
    the two is newest is chance."""
    rivals = [
        f.dir.name
        for f in taken
        if same_second(f.dir, chosen)
        and (not has_keys or promises.reported_ids(read_metrics(f.metrics)))
    ]
    if not rivals:
        return None
    return (
        f"{chosen.name} and {', '.join(rivals)} started in the same second — "
        "the run ids cannot say which is newest"
    )


#: the first step out of an adopted run that may not answer: while
#: `[result]` names it, no other run is chosen (`_adopted_choice`)
WITHDRAW_ADOPTION = (
    'withdraw the adoption (`protocol-fill <PROTOCOL> --withdraw --why "<why>"`)'
)


@dataclass(frozen=True)
class RunExclusion:
    """A run that could not answer, and why (for the operator who has to look)."""

    run_dir: Path
    why: str


@dataclass(frozen=True)
class AnsweringRun:
    """The outcome of choosing the run that answers for a protocol.

    Attributes:
        run_dir: The chosen run; None whenever `blocker` is set, so a caller
            that reads only run_dir cannot take a run that must not answer.
        skipped_newer: Newer bound runs passed over for reporting no intent
            key (a probe or producer run).
        reports_intent_keys: False when no bound run reports an intent key
            and the newest was taken anyway — a probe or producer run, not
            an answer; the caller names it.
        exclusions: Every run left out, with its reason.
        blocker: Why no choice stands — no completed bound run, a newer
            run whose binding cannot be read, or an adopted run that cannot
            answer — or None.
        way_out: What closes `blocker` (`GateFinding.fix`); set with it.
        rule: The rule assignment of `blocker`'s cause, set with it: the
            technical contract where nothing is measured yet, a newer run
            does not read or two runs started in one second; for an adopted
            run that cannot answer, what `cannot_answer_rule` says. A
            blocker without its way out or its rule is refused (ValueError).
        step: The command the way out names, as data (`GateFinding.step`):
            the measurement where no run stands yet.
        adopted: The run is the protocol's `[result] run`, not the newest
            by name.
        newer_by_name: Bound runs of the adopted run's standing whose ids
            sort after it — a suggestion to look, never a verdict: a run id
            is local time without a zone.
    """

    run_dir: Path | None
    skipped_newer: int
    exclusions: tuple[RunExclusion, ...]
    blocker: str | None
    reports_intent_keys: bool = True
    way_out: str | None = None
    step: Command | None = None
    rule: RuleAssignment | None = None
    adopted: bool = False
    newer_by_name: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.blocker is not None and (self.way_out is None or self.rule is None):
            raise ValueError(
                f"a choice that names why no run stands names its way out "
                f"(way_out) and the rule of its cause (rule): {self.blocker!r}"
            )

    def reports_no_intent_key(self, ids_registered: bool) -> bool:
        """Is the chosen run no answer: the protocol registers ids
        (IDS_REGISTERED) and the run reports no intent key? The one
        condition behind `explain`'s blocker and the refusal of a run
        named for an audit (`audit_binding.audited_run`)."""
        return ids_registered and not self.reports_intent_keys

    def explain(self, ids_registered: bool) -> tuple[GateFinding | None, list[str]]:
        """(why no run may answer as a BLOCKER with its way out, or None; the
        lines that say what was looked at) — ONE telling for finalize,
        intent-check, recheck, params and the audit, who ask it through
        `area_state.Measured.told`, so none tells it its own way; a caller
        that tells a sentence tells its `message`. A chosen run that reports
        no intent key while the protocol registers ids is a blocker here,
        everywhere: it is no answer, whether it was a probe or producer run
        or its script reports no registered key — which, is not read."""
        if self.run_dir is None:
            assert self.blocker is not None and self.rule is not None, (
                "bound_answering_run sets a blocker whenever no run stands, "
                "and a blocker carries its way out and its rule"
            )
            return GateFinding(
                BLOCKER,
                self.blocker,
                fix=self.way_out,
                evidence_kind=GUARANTEED,
                step=self.step,
                rule=self.rule,
            ), [f"{x.run_dir.name}: {x.why}" for x in self.exclusions]
        if self.reports_no_intent_key(ids_registered):
            area = self.run_dir.parent.parent
            standing = (
                "is the adopted run ([result] run), and it reports no intent key"
                if self.adopted
                else "is the newest bound run, and no bound run reports an intent key"
            )
            # which of the two causes holds is not read here, so the way out
            # names the step for each
            measure = (
                f"measure in full: `{measure_command(area)}` (no `--probe`, "
                f"`--show` or `--eval-only`) — where a full run reports no "
                f"intent key either, report the registered keys in the measure "
                f"script first"
            )
            # the adoption decides, not the newest run: a full run alone
            # leaves an adopted probe the answering run
            way_out = (
                f"{WITHDRAW_ADOPTION}, {measure}, audit that run, then adopt it"
                if self.adopted
                else measure
            )
            return (
                GateFinding(
                    BLOCKER,
                    f"{self.run_dir.name} {standing} — no answer: a probe or "
                    f"producer run, or a script that reports no registered key",
                    fix=way_out,
                    evidence_kind=GUARANTEED,
                    rule=LAB_004,
                ),
                [],
            )
        lines: list[str] = []
        if self.adopted:
            lines.append("adopted in [result]")
        if self.skipped_newer:
            lines.append(
                f"skipped {self.skipped_newer} newer bound run(s) without intent keys"
            )
        return None, lines


def adopted_run(text: str) -> str | None:
    """The run the protocol TEXT has adopted (`[result] run`), as the choice
    takes it (`bound_answering_run`); None without a `[result]` table — and
    for one that does not read: finalize and report-check block on that
    table where they read the declaration (`finalize.declared_run_gaps`,
    report-check's declaration stage), so the choice does not fail a
    second time and the views show the newest bound run meanwhile."""
    try:
        return protocol_block.declared_run(text)
    except protocol_block.BlockError:
        return None


def bound_answering_run(
    area: Path, pid: str, adopted: str | None, facts: Sequence[RunFacts]
) -> AnsweringRun:
    """The run every check holds the protocol to, chosen over FACTS — the
    facts of every present run of AREA, read once by the area state, which
    is the one caller (`area_state.Measured.answering`).

    Once the protocol has adopted a run (ADOPTED, its `[result] run`), that
    run: it answers if it is a COMPLETED run bound to `pid` and no repeat,
    else no choice stands and `blocker` says why (`_adopted_choice`).

    Before the adoption, the newest COMPLETED run bound to `pid` that
    reports an intent key — what labkit-next proposes to adopt. The
    binding is the run's own record, so the choice is a filter, not a
    guess; an unfinalized or corrupt run has numbers and no finish, a run
    bound elsewhere answers another question. A newer run whose
    config.json cannot be read (`unreadable`) blocks the choice: it may be
    the one that answers — then run_dir is None and `blocker` says why. So
    does a rival started in the same second, whose order the run ids
    cannot tell.

    "Newest" is the order of the run ids, local time without a zone: a run
    measured on a machine in another zone sorts by its own clock. That is
    why the adoption, not the name, decides once it is made.
    """
    run = measure_command(area)
    measure = f"measure: `{run}` opens a run bound to {pid}"
    if not runs_path(area).is_dir():
        return AnsweringRun(
            None,
            0,
            (),
            f"no completed run bound to {pid} — no runs/ directory in {area}",
            way_out=measure,
            step=run,
            rule=TECHNICAL_RULE,
        )
    taken, rest = bound_runs(facts, pid)
    exclusions = tuple(RunExclusion(f.dir, f.why or f.state) for f in rest)
    if adopted is not None:
        return _adopted_choice(area, pid, adopted, taken, rest, exclusions)
    if not taken:
        return AnsweringRun(
            None,
            0,
            exclusions,
            f"no completed run bound to {pid}",
            way_out=measure,
            step=run,
            rule=TECHNICAL_RULE,
        )
    mpath, skipped, has_keys = newest_with_intent_keys(taken)
    assert mpath is not None, "taken is non-empty, so a metrics file exists"
    unreadable = newer_unreadable(mpath.parent, rest)
    rival = None if unreadable else same_second_rival(mpath.parent, taken, has_keys)
    if unreadable:
        return AnsweringRun(
            None,
            skipped,
            exclusions,
            unreadable,
            has_keys,
            way_out=f"repair or move them aside before {mpath.parent.name} may answer",
            rule=TECHNICAL_RULE,
        )
    if rival:
        return AnsweringRun(
            None,
            skipped,
            exclusions,
            rival,
            has_keys,
            way_out="move the one that does not answer out of runs/",
            rule=TECHNICAL_RULE,
        )
    return AnsweringRun(mpath.parent, skipped, exclusions, None, has_keys)


@dataclass(frozen=True)
class NamedRunRefusal:
    """Why an analysis audit may not read the run its command names, and
    the way out."""

    why: str
    way_out: str


def named_run_refusal(
    pid: str,
    named: str,
    adopted: str | None,
    taken: Sequence[RunFacts],
    rest: Sequence[RunFacts],
) -> NamedRunRefusal | None:
    """Why an analysis audit may not read the run NAMED (`labkit-audit
    --mode analysis --run`), or None when it may. Pure: TAKEN and REST are
    `bound_runs` for PID, ADOPTED the protocol's `[result] run`.

    The adoption decides first: once the protocol has adopted a run, every
    gate holds it to that run, so an audit of another one would cover
    nothing — only ADOPTED itself may be named. Before an adoption the run
    must be one an adoption could take: completed, bound to PID and no
    repeat (among TAKEN); any other is refused with the reason `bound_runs`
    left it out for, or that the area holds no such run. Whether the run
    reports an intent key is not asked here
    (`AnsweringRun.reports_no_intent_key`)."""
    if adopted is not None and adopted != named:
        return NamedRunRefusal(
            f"--run names {named}, but [result] names {adopted}: every check "
            f"holds the protocol to the adopted run, so an audit of another "
            f"run would cover nothing",
            f"audit {adopted} (leave out --run), or {WITHDRAW_ADOPTION}, then "
            f"audit {named}",
        )
    if any(f.dir.name == named for f in taken):
        return None
    why = next(
        (f.why or f.state for f in rest if f.dir.name == named),
        f"there is no runs/{named}/ in this area",
    )
    return NamedRunRefusal(
        f"--run names {named}, which cannot answer for {pid}: {why}",
        f"name a completed run bound to {pid} that is no repeat, or leave out "
        f"--run to audit the answering run",
    )


def cannot_answer_rule(left_out: RunFacts | None) -> RuleAssignment:
    """The rule assignment of an adopted run that cannot answer, by its
    cause — LEFT_OUT its facts as `bound_runs` left it out, None when the
    area holds no such run. LAB-043 Runs go through `runlog` for a run id
    without a run ("run_ids instead of typed-in numbers"), a run that did
    not complete ("no number is reported from an aborted run") and a run
    bound to another protocol or to none ("the checks pair protocol and run
    via this identifier"); the technical contract for a record that does
    not read; open for a repeat — no sentence states that a repeat never
    answers."""
    if left_out is None:
        return LAB_043
    if left_out.state == UNREADABLE:
        return TECHNICAL_RULE
    if left_out.state != COMPLETED:
        return LAB_043
    return OPEN_RULE if left_out.repeat_of is not None else LAB_043


def _adopted_choice(
    area: Path,
    pid: str,
    adopted: str,
    taken: list[RunFacts],
    rest: list[RunFacts],
    exclusions: tuple[RunExclusion, ...],
) -> AnsweringRun:
    """The adopted run ADOPTED as the choice, when it is among TAKEN (the
    completed runs bound to PID); else a blocker naming why it cannot
    answer — its exclusion (REST: the runs left out, EXCLUSIONS their
    reasons), or no such run directory — with the rule of that cause
    (`cannot_answer_rule`). The bound runs of the
    same standing (reporting an intent key, if the adopted one does) whose
    ids sort after it are `newer_by_name`."""
    hit = next((f for f in taken if f.dir.name == adopted), None)
    if hit is None:
        why = next(
            (x.why for x in exclusions if x.run_dir.name == adopted),
            f"there is no runs/{adopted}/ in this area — a run id is runlog's, "
            f"never typed",
        )
        return AnsweringRun(
            None,
            0,
            exclusions,
            f"[result] names {adopted}, which cannot answer for {pid}: {why}",
            way_out=f"{WITHDRAW_ADOPTION}, audit a completed run bound to {pid}, "
            f"then adopt it",
            rule=cannot_answer_rule(
                next((f for f in rest if f.dir.name == adopted), None)
            ),
            adopted=True,
        )
    has_keys = bool(promises.reported_ids(read_metrics(hit.metrics)))
    newer = tuple(
        f.dir.name
        for f in taken
        if f.dir.name > adopted
        and (not has_keys or promises.reported_ids(read_metrics(f.metrics)))
    )
    return AnsweringRun(
        hit.dir, 0, exclusions, None, has_keys, adopted=True, newer_by_name=newer
    )
