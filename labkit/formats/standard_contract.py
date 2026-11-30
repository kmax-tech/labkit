"""standard_contract — what the lab standard demands, of which run, at which occasion.

The one home of the obligations the standard puts on a number: what a
protocol owes before the run, what a full run owes at its start, what
finalize checks after it, what the release demands when the number is
written back — and which artefacts the skeleton stamps so those checks have
something to hold. Every consumer asks here; none decides for itself.

What stands here is doctrine (docs/architecture.md, "Core and doctrine"):
another lab could set the tiers differently without being less scientific.
It belongs to the pinned labkit, not to a configuration file per experiment:
the standard is versioned with the package, and the experiment supplies its
facts — the head's repeat cost, whether a model is named, whether the run
declared itself a full run.

This module reads no file, runs nothing and writes nothing. It takes facts
a caller already holds and answers what is owed; reading the protocol, the
run record or the audit records stays with their homes
(`protocol_block.head`, `runs.read_run_config`, `audit_records.area_records`),
and the checks themselves stay with their modules — the contract says WHEN
each is due, not HOW it is made.

Rules of the lab standard the table states: LAB-017 The number of audits
follows the cost tier (the tiers), LAB-003 No run without an intent
paragraph (the registration), LAB-015 Preflight audit before freezing and
LAB-050 Analysis audit before reporting (the audits),
LAB-041 Generate numbers, don't retype them (the check).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from labkit.formats import commands
from labkit.formats.gate import LAB_017, LAB_050, RuleAssignment
from labkit.formats.protocol_block import (
    DIMENSIONLESS,
    EXPLORATORY,
    PROTOCOL_KINDS,
    Kept,
)
from labkit.formats.protocol_block import head as head_of
from labkit.formats.protocol_block import reference as reference_of
from labkit.formats.repo import area_test_stem, split_area_name
from labkit.formats.runs import REPEAT_COSTS

LOW, HIGH = REPEAT_COSTS
COMPUTE_KIND, FIT_KIND, APPLY_KIND = PROTOCOL_KINDS

#: the agent audits, by the mode `labkit-audit` and `findings` name them
PREFLIGHT_AUDIT = "preflight"
ANALYSIS_AUDIT = "analysis"
#: the third mode of `labkit-audit`: the cold reader's read of an area, which
#: writes no audit record
CLARITY = "clarity"

#: the two forms of a protocol: the low cut (the fields marked in the
#: template) and the full form (every must; every should once frozen; the
#: report fields once a result is declared) — `protocol_check.owed` reads it
LOW_CUT = "low"
FULL_FORM = "full"


def effective_repeat_cost(declared: str | None) -> str:
    """The repeat cost a head's `repeat_cost` stands for: DECLARED itself, or `high` while
    it is unfilled — an undeclared tier owes the most, never the least."""
    if declared is None:
        return HIGH
    if declared not in REPEAT_COSTS:
        raise ValueError(
            f"repeat_cost {declared!r} is not one of {', '.join(REPEAT_COSTS)}"
        )
    return declared


@dataclass(frozen=True)
class Lane:
    """What one repeat cost owes, as the standard's table states it
    (LAB-017 The number of audits follows the cost tier): the lane
    `AGENTS.md` walks an agent along. One field per decision a component
    would otherwise make on its own; a consumer reads the field it needs and
    copies no rule.

    Attributes:
        repeat_cost: `low` or `high` (an unfilled repeat cost reads as high) — the record's `repeat_cost`.
        freeze: A full run owes `frozen = true` and the preflight audit line
            in the head — the preflight audit comes with the freeze
            (LAB-015 Preflight audit before freezing). At low repeat cost nothing
            freezes: a rerun costs nothing, so the freeze protects nothing.
        registration: A full run owes the written registration instead of
            the freeze — the question; for a number that judges a
            prediction (`kind` fit or apply) also the criterion, the
            quality check and the null condition; with a model
            also the data profile (`registration_fields`); and the repeat_cost
            declared (LAB-003 No run without an intent paragraph).
            runlog reads it off the tree at the start; the release holds
            it to the commit of the first measurement
            (`report_check.registration_gaps`): what stood before the
            number is what that commit holds.
        audits: The agent audits the number owes, by mode: the analysis
            audit at every tier, when the number is written back
            (LAB-050 Analysis audit before reporting); the preflight audit
            only where the freeze is owed.
        analysis_rule: The rule a gate cites when the analysis audit is
            missing: at low repeat cost the one audit of the lane, owed at the
            promotion of the number (LAB-017 The number of audits follows
            the cost tier); elsewhere LAB-050 Analysis audit before
            reporting.
        cut: Which fields the protocol owes — the low cut or the full
            form (`protocol_check.FIELDS` carries the marks).
        probe_allowed: A separate instrument probe may precede the measurement.
            False at low repeat cost: repeat the full measurement to check the instrument.
        foreground: A full run may start in an agent's foreground shell:
            it ends within the harness's limit. Elsewhere the detach gate
            refuses it (`runlog.Run`).
        provenance: `finalize` requires every source recorded (`data=`)
            and tracked in git or kept outside by an ignore rule;
            untracked outputs warn — at low repeat cost the machine
            checks what the audit would otherwise ask every time
            (LAB-017 The number of audits follows the cost tier). Each
            recorded source's bytes are held on every lane.
    """

    repeat_cost: str
    freeze: bool
    registration: bool
    audits: tuple[str, ...]
    analysis_rule: RuleAssignment
    cut: str
    probe_allowed: bool
    foreground: bool
    provenance: bool


LOW_LANE = Lane(
    repeat_cost=LOW,
    freeze=False,
    registration=True,
    audits=(ANALYSIS_AUDIT,),
    analysis_rule=LAB_017,
    cut=LOW_CUT,
    probe_allowed=False,
    foreground=True,
    provenance=True,
)


def lane(repeat_cost: str | None) -> Lane:
    """The lane of a head's `repeat_cost` — the one answer to "what does this tier
    owe"; no consumer reads `repeat_cost == "low"` for itself."""
    t = effective_repeat_cost(repeat_cost)
    if t == LOW:
        return LOW_LANE
    return Lane(
        repeat_cost=t,
        freeze=True,
        registration=False,
        audits=(PREFLIGHT_AUDIT, ANALYSIS_AUDIT),
        analysis_rule=LAB_050,
        cut=FULL_FORM,
        probe_allowed=True,
        foreground=False,
        provenance=False,
    )


#: the fields a full run at low repeat cost owes written (not a placeholder) before
#: it starts, by what the kept number asserts (`protocol_block.PROTOCOL_KINDS`): a
#: computation registers its question — it judges no prediction, so it has no bar
#: to clear; a fit or an apply registers the bar (criterion), what
#: must hold before it is read (quality check) and what it is held against
#: (the null condition or anchors, computed in the same run); with a model
#: answering through `models.toml` also the judged data profile — read
#: before the model is asked, or a cue in the data answers in its place
#: (LAB-003 No run without an intent paragraph). The criterion is owed
#: only where `criterion_owed` says so: an exploratory fit or apply may go
#: without one. The labels are the template's, held to
#: `protocol_check.FIELDS` by a test.
REGISTRATION_FIELDS = ("Question / hypothesis",)
#: the field that states the bar, owed with it (`criterion_owed`)
CRITERION_FIELD = "Inference criterion"
#: the field that names the quality checks; a computation's stamp carries
#: none, `protocol-fill "Quality check=…"` writes it once one is declared
QUALITY_CHECK_FIELD = "Quality check"
REGISTRATION_FIELDS_WITH_BAR = (
    CRITERION_FIELD,
    QUALITY_CHECK_FIELD,
    "Null condition / anchors",
)
REGISTRATION_FIELDS_WITH_MODEL = ("Data profile",)


def has_bar(kind: str) -> bool:
    """Does a number of KIND judge a prediction — so a trivial instrument
    could pass, and a bar is owed? Raises ValueError for a kind the head
    cannot carry: nothing falls back to a computation."""
    if kind not in PROTOCOL_KINDS:
        raise ValueError(f"kind {kind!r} is not one of {', '.join(PROTOCOL_KINDS)}")
    return kind != COMPUTE_KIND


def criterion_owed(kind: str, protocol_type: str | None) -> bool:
    """Does a protocol of KIND and PROTOCOL_TYPE owe a criterion — a bar its
    kept number is judged against? A computation never (it has no bar); a
    fit or an apply in confirmation, and while its type is undecided (the
    most, never the least); in exploration the criterion is an offer, the
    kept number reported without a success verdict. Raises ValueError for a
    kind the head cannot carry (`has_bar`)."""
    return has_bar(kind) and protocol_type != EXPLORATORY


def registration_fields(kind: str, model: bool) -> tuple[str, ...]:
    """The labels the registration records for a number of KIND, with or
    without a model answering through `models.toml` — what the
    registration stamp digests and the registration locks compare
    (`protocol_check.registration_stamp`), the criterion field included
    at every fit and apply. What a run owes written before it starts is
    `registration_owed_before_run`."""
    return (
        REGISTRATION_FIELDS
        + (REGISTRATION_FIELDS_WITH_BAR if has_bar(kind) else ())
        + (REGISTRATION_FIELDS_WITH_MODEL if model else ())
    )


def registration_owed_before_run(
    kind: str, model: bool, protocol_type: str | None
) -> tuple[str, ...]:
    """The labels a run owes written before it starts, for a number of KIND
    and PROTOCOL_TYPE, with or without a model: `registration_fields`
    without the criterion field where no criterion is owed
    (`criterion_owed`)."""
    owed = criterion_owed(kind, protocol_type)
    return tuple(
        label
        for label in registration_fields(kind, model)
        if owed or label != CRITERION_FIELD
    )


#: the one public recheck of every area, relative to the area: the analysis
#: script's `--check` pins the output to the run, recomputes the metrics
#: and holds the note to them (`recheck.holds`; LAB-041 Generate numbers,
#: don't retype them). Every skeleton stamps it (`Skeleton.scripts`), and
#: report-check runs it for recomputation, once per protocol: the protocol
#: is named (`CHECK_PROTOCOL_FLAG`), so the result of one protocol is held
#: by its own run and script and by nothing of another protocol of the area.
CHECK_SCRIPT = Path("scripts") / "02_analyze.py"
CHECK_FLAG = "--check"
CHECK_PROTOCOL_FLAG = "--protocol"


def check_command(area: Path, protocol: Path) -> list[str]:
    """The recheck of PROTOCOL's result in AREA as a command line, without
    its interpreter (the caller picks the repo's own,
    `preflight.area_test_python`). The protocol is named by its file name:
    the script never chooses one of several itself."""
    return [str(area / CHECK_SCRIPT), CHECK_FLAG, CHECK_PROTOCOL_FLAG, protocol.name]


@dataclass(frozen=True)
class Skeleton:
    """What `labkit-init exp` stamps for one instrument, and what the stamped
    area then has: the script skeletons (template, destination under
    `scripts/`), the area's test template, and whether a `--probe` stage
    comes before the run. Every skeleton stamps `CHECK_SCRIPT`, so the
    release's check (`check_command`) is one command for every area and
    protocol.

    Attributes:
        instrument: `compute`, `estimator` or `model` — the three instruments
            (README, Terms).
        scripts: (template name, destination under scripts/), in order.
        test: The template of `tests/test_<NN>_<name>.py`.
        probe: The skeleton has a throwaway instrument check (`--probe`).
            The compute skeleton has none: its run is the instrument check. Whether
            the probe precedes a run is the lane's answer too — at low repeat cost
            a separate probe is not allowed (`Lane.probe_allowed`).
    """

    instrument: str
    scripts: tuple[tuple[str, str], ...]
    test: str
    probe: bool
    # the `[kept] key` the stamp writes for the number this skeleton
    # computes — the registered lane's score; the measure script reads the
    # key from the head, so a key set before the first measurement needs no
    # code edit. None for the compute skeleton: what a computation keeps
    # only its author can name. One home: the stamp and the probes read it
    # here, never by hand
    kept_key: str | None = None


COMPUTE = Skeleton(
    instrument="compute",
    scripts=(
        ("measure-quick-script.py.template", "01_measure.py"),
        ("analyze-quick-script.py.template", "02_analyze.py"),
    ),
    test="test-quick.py.template",
    probe=False,
)
ESTIMATOR = Skeleton(
    instrument="estimator",
    scripts=(
        ("prepare-estimator-script.py.template", "00_prepare.py"),
        ("measure-estimator-script.py.template", "01_measure.py"),
        ("analyze-script.py.template", "02_analyze.py"),
    ),
    test="test-estimator.py.template",
    probe=True,
    kept_key="score",
)
MODEL = Skeleton(
    instrument="model",
    scripts=(
        ("prepare-script.py.template", "00_prepare.py"),
        ("measure-script.py.template", "01_measure.py"),
        ("analyze-script.py.template", "02_analyze.py"),
    ),
    test="test-area.py.template",
    probe=True,
    kept_key="accuracy",
)
SKELETONS = (COMPUTE, ESTIMATOR, MODEL)

#: The stamped scripts' stages that open no run: each script's usage says
#: so ("no write", "no fit", "throwaway output", "No run, nothing
#: written"). The prompt skeleton's are `lanes.Lanes`'s, the estimator's
#: and the producers' their templates'. The pre-run hook lets a command
#: carrying one pass (`hook_pre_run.THROWAWAY_FLAGS`); a test holds every
#: flag those scripts define to this list or to the run's own flags.
NO_RUN_FLAGS = (
    "--show",
    "--probe",
    "--eval-only",
    "--audit",
    "--calibrate-null",
)


#: the `[kept] unit` the stamp writes beside `Skeleton.kept_key`: the
#: registered lane's score (accuracy as a share, 0.85 not 85; auc, r2,
#: spearman) is dimensionless
STAMPED_KEPT_UNIT = DIMENSIONLESS


def stamped_kept_key(sk: Skeleton) -> str:
    """The `[kept] key` the stamp writes for SK's number
    (`Skeleton.kept_key`) — where a probe reads the number of an area it
    stamped. Raises ValueError for the compute skeleton: a computation's
    kept number is named by its author."""
    if sk.kept_key is None:
        raise ValueError(
            f"the {sk.instrument} skeleton stamps no [kept] key — its author names it"
        )
    return sk.kept_key


def stamped_kept(sk: Skeleton) -> Kept:
    """The `[kept]` the stamp writes for SK's number: its key
    (`stamped_kept_key`, which raises for the compute skeleton) and
    STAMPED_KEPT_UNIT."""
    return Kept(stamped_kept_key(sk), STAMPED_KEPT_UNIT)


def skeleton(repeat_cost: str | None, kind: str, model: bool) -> Skeleton:
    """The skeleton an area gets, by what its number asserts: a computation
    the compute skeleton at every tier (it has no bar); a fit the estimator
    at every tier too (a fit judges a prediction and owes the criterion the
    compute skeleton lacks); an apply the
    prompt skeleton when a model answers through `models.toml`, else the
    estimator template's apply path (the unchanged predictor, never
    fitted; its null lane scores the same predictions against labels
    permuted with the seed). The fit path alone trains estimators, its
    null lane fitted on permuted labels.
    REPEAT_COST decides nothing here; the lane decides the cut and whether a
    probe may precede the run. Raises ValueError for a kind the head cannot
    carry."""
    if not has_bar(kind):
        return COMPUTE
    if kind == APPLY_KIND and model:
        return MODEL
    return ESTIMATOR


def describe(repeat_cost: str | None, kind: str, model: bool) -> list[str]:
    """The contract of one tier and kind in sentences, by occasion — what
    `protocol-check --contract` prints, so an agent reads the obligations
    where it reads the fields, instead of learning them from a refusal."""
    ln, sk = lane(repeat_cost), skeleton(repeat_cost, kind, model)
    check = " ".join((CHECK_SCRIPT.as_posix(), CHECK_FLAG))
    before = (
        "the registration written and committed (the first measurement is held "
        "to what its commit holds): "
        + ", ".join(registration_fields(kind, model))
        + ", and the head's type (exploratory or confirmatory: the first "
        "measurement's type decides how later runs are bound)"
        # runlog checks these; the pre-commit hook every must field of the
        # cut, so the commit holds all of them
         + " — runlog checks these; the pre-commit hook holds every field the "
        "low cut owes (the first lines above name them), so the commit carries "
        "all of them"
        + (
            f"; {CRITERION_FIELD} and a criterion table only in confirmation — "
            'type = "exploratory" may leave them out and report the kept number '
            "without a success verdict"
            if has_bar(kind)
            else ""
        )
        if ln.registration
        else "`preflight` clean, the preflight audit decided and its record named "
        "in the head (`preflight_audit`), `frozen = true`"
    )
    return [
        f"repeat_cost = {ln.repeat_cost!r}"
        + (
            ' (unfilled — set it: `protocol-fill <PROTOCOL> "repeat_cost=low"` '
            'for a run you can repeat at will, `"repeat_cost=high"` for one that '
            "costs real time or money; until then the gates read it as high and "
            "the lines below are the high lane's)"
            if repeat_cost is None
            else ""
        )
        + f", kind = {kind!r}, {'a model named' if model else 'no model'}: the {sk.instrument} skeleton "
        + f"({', '.join(dest for _, dest in sk.scripts)}"
        + (
            ", a --probe stage before the run)"
            if sk.probe and ln.probe_allowed
            else "; the run is the instrument check)"
        ),
        *(
            [
                "instrument: the unchanged predictor, exposing predict(X); no training; "
                "its null lane scores the same predictions against labels permuted "
                "with the seed (or a registered null order, NULL_ORDER, or a registered fixed null predictor)"
            ]
            if kind == APPLY_KIND and not model
            else []
        ),
        f"before a full run: {before}"
        + (
            "; the run may start in the foreground"
            if ln.foreground
            else "; the run starts detached"
        ),
        "after the run: `finalize` clean — the answering run bound and cited, the "
        "promises answered, the scopes unchanged"
        + (
            ", every source frozen in the run, its bytes as the run recorded them, "
            "tracked in git or kept outside by an ignore rule"
            if ln.provenance
            else ", each input the run recorded with the bytes it recorded"
        ),
        "at the release (`protocol-fill --from-run`, the stop, the commit): "
        + (
            "frozen, "
            if ln.freeze
            else "no freeze owed, the registration as committed at the first "
            "measurement, "
        )
        + "finalize clean, a full run (no probe, no acknowledged run), a decided "
        + f"{ANALYSIS_AUDIT} audit of code, promises and that run (a BLOCKER accepted "
        + "with `stands` upheld by a decision review, `labkit-audit --review`), "
        + f"`{check}` passing",
    ]


#: the reading of the registered prose a step before the first measurement
#: names (`first_measurement_hint`): what it checks, so an agent without
#: the lab's own writing rules can do it; no gate checks the prose
REREAD_BEFORE_FIRST = (
    "; read the question, its terms and the criteria once more, sentence by "
    "sentence, while they can still change: each coined term defined before "
    "its first use, one word for one thing, a number and what it is compared "
    'with where a word like "clearly" stands — blocks nothing'
)


def first_measurement_hint(protocol: Path, text: str) -> str:
    """The sentences a step before the first measurement adds for what
    only the task can say and the run cannot change afterwards, each
    beginning "; ": with no report registered, how to register one if the
    task asks for it (the target in the first measurement's commit creates
    a lasting duty; a later one is allowed and creates none); for a
    computation, how to register a value the task states as the head's
    `[reference]` when none is, and that the area test's hand-checked case
    is filled now, its expected values found apart from the run; a reading
    of the question, its terms and the criteria (REREAD_BEFORE_FIRST); at a
    repeat cost that freezes nothing (`Lane.freeze`), the cold reader
    (LAB-102 Cold reader before freezing), which preflight names only where
    the freeze is owed. The report and the reference are worded "if the
    task asks", as not every task does; the hand-checked case is named for
    every computation, since finalize runs the area test of each; the
    reading is named always; the cold reader at a repeat cost that freezes
    nothing.
    "" without a stamped id. The caller says whether a first measurement
    exists; after one, none of this is to be added. Reads TEXT and lists
    the area's protocols (`commands.audit_command`), writes nothing."""
    head = head_of(text)
    if not head.id:
        return ""
    hint = ""
    if head.report is None:
        hint += (
            f"; if the task asks for a report file, register it now: "
            f"`{commands.fill_command(protocol, 'report=REPORT.md')}` — the target in the "
            f"first measurement's commit remains owed"
        )
    if head.kind == COMPUTE_KIND:
        if reference_of(text) is None:
            hint += (
                "; if the task states a value the kept number is to match "
                '("0.62 within 0.01"), register it now as the head\'s `[reference]` '
                "table (value, tolerance, relation, source) — it cannot change "
                "after the first measurement, and a miss is the run's verdict"
            )
        nn, slug = split_area_name(protocol.parent.name)
        hint += (
            f"; fill the hand-checked case in `tests/{area_test_stem(nn, slug)}.py` "
            f"before you measure, its expected values found apart from the run — "
            f"by hand from its rows or from an independent source; a value "
            f"copied from a run's output tests only that the code repeats itself"
        )
    hint += REREAD_BEFORE_FIRST
    if not lane(head.repeat_cost).freeze:
        # high hears it from preflight before the freeze; low runs no preflight
        clarity = commands.audit_command(
            protocol.parent, "--mode", CLARITY, protocol=protocol
        )
        hint += (
            f"; let a cold reader read the area while its prose can still change: "
            f"`{clarity.line}` (LAB-102 Cold reader before freezing) — static "
            f"evidence, blocks nothing; a plain count without analysis logic of "
            f"its own can skip it"
        )
    return hint
