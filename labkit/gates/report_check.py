"""report-check — the gate after the last step, before a number leaves the area.

    report-check <AREA> [--protocol PROTOCOL-*.md]
    report-check --if-reported [--staged] PATH ...  every protocol of an area
                                                    a path touches whose head
                                                    declares a result, and every
                                                    report among PATHS citing a
                                                    run (the stop hook; with
                                                    --staged the pre-commit: the
                                                    head and the report as the
                                                    index holds them, and the
                                                    area's tree must equal the
                                                    index)

Exit codes: 0 clean, 1 a blocker, 2 usage error.

This module holds the protocol's release stations and the entry points
(`hold_changed_paths`, `hold_declared_result`; the command line is
`tools.report_command`): the order and the conditions of
what runs stand here. The context every station reads is
`report_context.checked`; the replacement station lives in
`report_replacement`, the stations on the audit decisions (limits, reviews,
follow-up) in `report_decisions`. Finding the reports a change reaches and what holds
each lives in `report_hold`, which `hold_changed_paths` calls after the protocols.

`finalize` holds the run before the number is written back and comes
before the analysis audit; report-check comes last and holds the whole
chain, at every repeat cost (why each station holds what it holds:
docs/notes/2026-10-19-hooks-and-report-check.md). The stations, their
order and every condition under which one runs stand in one place,
`chain_gaps` — its docstring is the plan, its body keeps each `if` —; it
is the one list `report_check` prints and `next_step` reads. A blocker
does not stop later stations. The gate reads and runs checks; it does not
itself write the protocol or run records.

`--if-reported` is the gate that runs unasked: `claude-hook stop` runs it
on every changed path and sends the agent back once per stop (a hook that
never let a session end would trap it — `stop_hook_active`), the stamped
pre-commit runs it on every staged path and holds. So the commit is the
gate the agent cannot pass; the stop is the one it hears first. Both
select every protocol of every area one of those paths lies in
(`affected_protocols`). It checks those whose head declares a result
(`[result] run`, `protocol_block.declared_run`), written by
`protocol-fill --from-run`. The area, not the protocol
alone: a script edited after the answer was written back changes what the
analysis audit saw and what `--check` recomputes. A protocol declaring no
result owes nothing here but its registered report: an exploration ends
with no reported result, probes or not; a `[result]` that does not read
is held and blocks. A protocol whose head registers a report file
(`report = "REPORT.md"`) owes that file its result once the file is
delivered — in the tree at the stop, in the index at the commit —: the
result block of the declared run or the protocol's handover block,
declared or not (`registered_report.report_owed`, `hold_registered_report`); a
report with the run id removed, a run id typed in, or a discussion block
releases nothing.
The protocols registering a file among the paths are selected too
(`report_hold.registering_protocols`): the report at the repository root
lies in no area.

A report outside the protocol — a Markdown file among the paths that
cites a run, not a protocol, not under `runs/` or `data/`, tested at its
own path (`report_files`) — is held too (`hold_report`): a report that is
a symbolic link, wherever it points, is refused alone, one blocker naming
the copy that replaces it (`link_gap`: the file a link points to can lie
where no report is held), and its other checks wait for that copy; else
each generated result block equals what the
protocol it names declares now — the block's run — and renders for it
(`report_blocks.block_gaps`, written by
`protocol-fill --into`), each token that reads as a run id names a run of
the repo (`report_blocks.cited_gaps`) — blockers; the protocol declaring a
cited run joins the protocols the stations hold (`held_by_reports`); a
number outside every block is a warning, no source being assigned to it
(`report_blocks.unsourced_numbers`, static evidence). The paths given,
and what a changed declaration reaches: a protocol among them whose
declaration differs from HEAD's (`newly_declared`) holds every committed
report citing that run (`committed_reports`, `reached_reports`) — the
number such a report shows became a declared result in this state, so it
owes its block now. An old citation of a run whose declaration did not change
reopens nothing.

`--staged` is the pre-commit's form. The commit holds the index, the
stations read the working tree: so the declaration is read from the index
(`repo.state_text` — an answer only the tree carries is not in the commit), and
an area whose tree differs from the index (`report_hold.staged_area_gap`: a file modified
and not staged, or untracked) is a blocker before any station runs, since
the check would judge a state the commit does not hold.
"""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

from labkit.formats.repo import UNREAD_OBJECTS_WAY
from labkit.formats import commands
from labkit.formats.gate import TECHNICAL_RULE
from labkit.formats.gate import LAB_003, LAB_010, LAB_011, LAB_041, LAB_104
from labkit.formats.gate import GUARANTEED, NOT_EXECUTABLE
from labkit.formats.runs import NO_GIT, RunDir
from labkit.formats.gate import (
    BLOCKER,
    WARNING,
    Findings,
    GateFinding,
    blocker,
    outcome_of_failed_read,
    withdrawn_first,
)
from labkit.formats.answering_run import adopted_run
from labkit.formats.area_state import (
    FileState,
    file_state_of,
    AreaState,
    LOST_RUN_SENTENCE,
    PROPOSED,
    TREE,
    gone_run_restore,
    state_of,
)
from labkit.formats.repo import is_protocol_name, pending_adoption
from labkit.formats import evidence
from labkit.formats.protocol_history import (
    NO_COMMIT,
    UNKNOWN_COMMIT,
    UNREADABLE_COMMIT,
    committed_at,
    registration_missing,
)
from labkit.formats import (
    attempts,
    audit_gaps,
    console,
    handovers,
    protocol_block,
    runs,
)
from labkit.checks.audit_binding import (
    AuditError,
    analysis_now,
    covering_analysis,
)
from labkit.checks.recheck import NOT_VERIFIABLE
from labkit.gates.finalize import (
    UNREPORTABLE_RULES,
    finalize_area,
    UNREADABLE_RESULT_TABLE,
    UNREPORTABLE_NUMBER,
)
from labkit.gates.preflight import area_test_python, contract_hint
from labkit.gates import ways_out
from labkit.gates.registration_hold import UNREAD_HISTORY, unread_history_hold
from labkit.gates.report_hold import (
    Sources,
    discussing_reports,
    discussion_review_findings,
    held_by_reports,
    hold_report,
    reached_reports,
    registering_protocols,
    repo_sources,
    report_files,
    staged_area_gap,
)
from labkit.gates.registered_report import (
    formerly_registering,
    later_record_note,
    missing_report,
    missing_start_note,
    orphaned_report_duties,
    report_binding_gap,
    report_owed,
    unassigned_record_note,
    unread_start_note,
)
from labkit.formats.protocol_check import REPEATED_WAY_OUT, check_fields
from labkit.formats.repo import (
    area_protocols,
    choose_protocol,
    git_root,
    own_path,
    protocol_links,
    protocols_in,
    rel_posix,
)
from labkit.formats.commands import (
    ADOPT,
    ADOPT_TOOL,
    RENDER,
    adopt_command,
    area_slots,
    audit_command,
    freeze_command,
    gate_command,
    measure_command,
    preflight_command,
    withdraw_command,
)
from labkit.formats.runs import read_run_config, unreportable
from labkit.formats.scope_sha import area_files, areas_touched, inputs_not_compared
from labkit.formats.standard_contract import (
    ANALYSIS_AUDIT,
    CHECK_SCRIPT,
    PREFLIGHT_AUDIT,
    check_command,
    lane,
)
from labkit.gates.report_context import (
    Checked,
    checked,
    declaration,
)
from labkit.gates.report_decisions import followup_findings, limit_gaps, review_findings
from labkit.gates.report_replacement import replacement_gaps
from labkit.gates.report_exploration import link_gaps, use_after_audit_findings


#: how long `--check` may take inside the gate
CHECK_TIMEOUT_S = 300.0


class CheckUnfinished(RuntimeError):
    """The analysis script's check did not end within CHECK_TIMEOUT_S: no
    result was found, neither a pass nor a failure."""


def shown_check(area: Path, protocol: Path) -> str:
    """The check of PROTOCOL's result as report-check runs it
    (`standard_contract.check_command`), as a line to run from here."""
    script, *flags = check_command(area, protocol)
    return commands.script_check_command(Path(script), *flags).line


def check_analysis_script(area: Path, repo: Path, protocol: Path) -> str | None:
    """Why the check of PROTOCOL's result (`standard_contract.check_command`:
    the area's analysis script's `--check` with the protocol named, stamped
    by every skeleton) does not pass, or None: no script, or a nonzero exit
    with the last lines it printed. Another protocol of the area is not
    checked here: its result is held by its own chain. Raises
    CheckUnfinished when the check does not end within CHECK_TIMEOUT_S."""
    script = CHECK_SCRIPT
    if area / script not in area_files(area):
        return (
            f"no {script} — the check that holds the note to the run is owed; "
            f"copy it from labkit/templates/: analyze-quick-script.py.template "
            f"for a computation, analyze-script.py.template for a fit or an "
            f"apply, as {script}"
        )
    # the check as told: the script from the area, the flags as run
    ran = " ".join([str(script), *check_command(area, protocol)[1:]])
    try:
        r = subprocess.run(
            [area_test_python(repo), *check_command(area, protocol)],
            cwd=repo,
            capture_output=True,
            text=True,
            errors="replace",  # the tail is quoted, not parsed: a byte no
            # codec reads must not raise out of the gate
            timeout=CHECK_TIMEOUT_S,
        )
    except subprocess.TimeoutExpired as exc:
        raise CheckUnfinished(f"{ran} did not finish in {CHECK_TIMEOUT_S:g} s") from exc
    if r.returncode == 0:
        return None
    tail = (r.stderr.strip() or r.stdout.strip() or "no output").splitlines()[-3:]
    return f"{ran} exits {r.returncode}: " + " | ".join(tail)


def freeze_gaps(ctx: Checked, *, repeated: bool) -> list[GateFinding]:
    """Why the freeze does not hold — the flag unset, or a must
    gap protocol-check names (the stamp's `<…>` promise sentences among them);
    REPEATED: a bound field written more than once too (`repeated_gaps`)."""
    name = ctx.protocol.name
    fields = contract_hint(ctx.protocol)
    gaps = (
        []
        if ctx.head.frozen
        else [
            blocker(
                f"{name}: not `frozen = true` — a reported number owes the freeze",
                fix=f"freeze it: `{preflight_command(ctx.area, ctx.protocol)}` "
                f"clean, the preflight audit run and decided "
                f"(`{audit_command(ctx.area, '--mode', PREFLIGHT_AUDIT, protocol=ctx.protocol)}`), "
                f"then `{freeze_command(ctx.protocol)}`",
                step=freeze_command(ctx.protocol),
                rule=LAB_104,
            )
        ]
    )
    report = check_fields(ctx.text)
    gaps += [
        blocker(f"{name}: {gap.label}", fix=f"{gap.repair}; {fields}", rule=gap.rule)
        for gap in report.must_gaps
    ]
    # a must field still holding its `<…>` placeholder blocks here as
    # protocol-check and preflight refuse it
    gaps += [
        blocker(
            f"{name}: line {n}: {label} still a placeholder",
            fix=f"replace it with this protocol's own text; {fields}",
            rule=LAB_011,
        )
        for n, label in report.must_holes
    ]
    return gaps + (repeated_gaps(ctx) if repeated else [])


def repeated_gaps(ctx: Checked) -> list[GateFinding]:
    """A blocker per bound field CTX's text writes more than once
    (`protocol_check.FieldReport.repeated`): which copy is registered
    cannot be told."""
    return [
        blocker(
            f"{ctx.protocol.name}: {twice}",
            fix=f"{REPEATED_WAY_OUT}; then `{gate_command('protocol-check', ctx.protocol)}`",
            rule=TECHNICAL_RULE,
        )
        for twice in check_fields(ctx.text).repeated
    ]


def registration_gaps(ctx: Checked) -> list[GateFinding]:
    """The committed registration where the lane owes it instead of the freeze
    (seconds): the registration stood in the protocol as committed at the
    first measurement — the commit its record names (`runs.recorded_commit`)
    — at each run `area_state.Measured.firsts` names: git's history
    orders the measurements, a run id (local time) only those at one
    commit; on diverged history, or for a run whose commit cannot be
    placed, more than one is first and each is held. Blockers per run: it
    recorded no commit, the repository does not hold that commit, the
    commit does not hold the protocol (nothing stood before the number),
    the fields the lane owes were not written there
    (`protocol_history.registration_in_commit`). runlog's start gate holds
    a first measurement to the same registration at HEAD
    (`start_check._committed_registration`), so this station catches what
    got past it — a commit rewritten after the run, a run started outside
    runlog; what stood before the number is what the commit holds. Outside a repository
    a warning, as the provenance station's (`file_record_check.provenance_findings`).
    Empty without a measurement (finalize names the missing run) and
    without a stamped id."""
    if ctx.head.id is None:
        return []
    root = git_root(ctx.protocol)
    first = ctx.area_state.measured_of(ctx.head.id).firsts
    if not first:
        return []
    if root is None:
        return [
            GateFinding(
                WARNING,
                "not a git repository — the registration cannot be held to the "
                "commit of the first measurement",
                evidence_kind=GUARANTEED,
                rule=TECHNICAL_RULE,
            )
        ]
    return [gap for rd in first for gap in _registration_at(ctx, root, rd, len(first))]


def _registration_at(
    ctx: Checked, root: Path, rd: RunDir, firsts: int
) -> list[GateFinding]:
    """`registration_gaps` for RD, one of FIRSTS first measurements, in the
    repository ROOT."""
    cfg = rd.config
    assert cfg is not None, "the first measurements are read runs only"
    at = f"the first measurement {rd.dir.name}"
    # several are first on diverged history or beside a run git cannot
    # place: without the why, a reader takes the second blocker for a bug
    among = (
        "" if firsts == 1 else f"; one of {firsts} that git's history does not order"
    )
    then = committed_at(ctx.protocol, rd, root)
    commit = then.commit
    # what stood before the number cannot be repaired afterwards: a new
    # registration, committed before its own first run, or the handover
    anew = (
        "when the missing choices can be made on grounds the new registration "
        f"states, {commands.register_anew(str(ctx.head.id))}; else "
        f"{ways_out.handover(ctx.protocol)}"
    )
    if then.cause == NO_COMMIT:
        # NO_GIT is the run's own word that it started outside the history;
        # a record that names no commit otherwise only leaves the check
        # without its basis, and its sentence cites no rule
        if cfg.git == NO_GIT:
            return [
                blocker(
                    f"{at} recorded no commit ({cfg.git!r}{among}) — it started "
                    f"outside the history, so the registration cannot be held to "
                    f"what stood before the number",
                    fix=anew,
                    rule=LAB_010,
                )
            ]
        return [
            blocker(
                f"{at} recorded no commit ({cfg.git!r}{among}) — what the run "
                f"started from is unknown, so the registration cannot be held to "
                f"what stood before the number",
                fix=anew,
                rule=TECHNICAL_RULE,
            )
        ]
    if then.cause == UNKNOWN_COMMIT:
        return [
            blocker(
                f"{at} ({commit}{among}) recorded a commit this repository does not "
                f"hold (a rewritten history, a shallow clone) — neither its place "
                f"among the measurements nor the registration it stood on can be "
                f"read",
                fix="fetch that commit from a clone that has it (`git fetch "
                "--unshallow` in a shallow clone)",
                rule=TECHNICAL_RULE,
            )
        ]
    assert commit is not None, "a recorded commit the repository holds"
    if then.cause == UNREADABLE_COMMIT:
        return [
            blocker(
                f"{ctx.protocol.name} at {at} ({commit[:12]}{among}) cannot be read: "
                f"{then.detail} — the registration that stood before the number "
                f"cannot be told",
                fix=f"{UNREAD_OBJECTS_WAY} "
                f"(`{gate_command('report-check', ctx.area)}`); "
                f"where they are lost, {anew}",
                rule=TECHNICAL_RULE,
            )
        ]
    if then.text is None:
        return [
            blocker(
                f"{ctx.protocol.name} was not committed at {at} ({commit[:12]}{among}) "
                f"— nothing stood before the number; the registration is what the "
                f"commit of the first measurement holds",
                fix=anew,
                rule=LAB_003,
            )
        ]
    missing = registration_missing(then.text, ctx.head.kind, ctx.head.type)
    if missing:
        return [
            blocker(
                f"the registration as committed at {at} ({commit[:12]}{among}) lacks "
                f"{', '.join(missing)} — the registration is what the commit of "
                f"the first measurement holds, not what the tree says now, so "
                f"that measurement is exploratory; a new run on the same data does "
                f"not restore what stood before the number",
                fix=anew,
                rule=LAB_003,
            )
        ]
    return []


def audit_run_argument(ctx: Checked) -> str | None:
    """The run `labkit-audit --mode analysis` is told to read with `--run`
    so that it audits CTX's answering run, or None where the command reads
    that run without a name. A check of a proposed adoption names its run:
    the proposal adopts a run the protocol has not adopted — a refused
    adoption leaves the protocol as it stood before — so the audit command
    would read the answering run of that protocol, which is another one
    where a newer run completed. A check of the working tree or of the
    index reads the protocol the audit command reads, and names none."""
    if ctx.run is None or ctx.file_state != PROPOSED:
        return None
    return ctx.run.name


def analysis_audit_gap(
    ctx: Checked, *, link_unresolved: bool = False
) -> GateFinding | None:
    """Why no decided analysis record covers the code, the promise
    block, the answering run and what the audit was shown of it as they are
    now, as a blocker with its way out, or None. Without an answering run
    there is nothing the audit could be held to. When no record covers and
    the area's audit evidence is gone (`attempts.evidence_gaps`: a file an
    attempt of any mode ended with deleted, a journal cut), labkit-audit
    starts no audit (`attempts.begin`), so the blocker names the loss and
    its restore, or the handover, instead of an audit command; a covering
    record with findings open is decided, which needs no attempt.

    LINK_UNRESOLVED (the registration station holds CTX's `[explored_in]`
    link, `report_exploration.link_gaps`): where no record covers, the
    blocker stands and its way out is the link's, not an audit. The area
    stamp covers the exploration the link names
    (`scope_sha.exploration_basis`) and is one digest: while the id names
    no one protocol it differs from every audited stamp, whether or not
    anything else changed, and an audit run now would be held to that
    state and cover nothing once the link resolves.

    The audit command in the blocker names the run with `--run` on a
    proposed adoption (`audit_run_argument`)."""
    named_run = audit_run_argument(ctx)
    step = ["--mode", ANALYSIS_AUDIT, *(["--run", named_run] if named_run else [])]
    audit = (
        f"audit the answering run as it stands: "
        f"`{audit_command(ctx.area, *step, protocol=ctx.protocol)}`, "
        f"then decide its findings"
    )
    if ctx.run is None:
        return blocker(
            f"no answering run to hold it to — {ctx.why}",
            fix=f"measure: `{measure_command(ctx.area)}`, then audit that run",
            step=measure_command(ctx.area),
            rule=TECHNICAL_RULE,
        )
    try:
        gap = audit_gaps.audit_coverage(
            ctx.area,
            ANALYSIS_AUDIT,
            analysis_now(ctx.area, ctx.text, ctx.run),
            named_run=named_run,
        )
        covering = covering_analysis(ctx.area, ctx.text, ctx.run)
    except AuditError as exc:  # a registered output is gone
        return blocker(
            f"the analysis audit cannot be held to the run: {exc.why}",
            fix=exc.fix or audit,
            rule=TECHNICAL_RULE,
        )
    except (OSError, ValueError) as exc:
        # OSError: a file missing (violated) or refused (not executable,
        # `outcome_of_failed_read`); ValueError: nothing to stamp, a findings
        # file or the promise block unreadable (FindingsError, PromiseError)
        return blocker(
            f"the analysis audit cannot be held to the area: {exc}",
            fix=f"repair what the sentence names (a refused file: make it "
            f"readable), then {audit}",
            stated_outcome=outcome_of_failed_read(exc),
            rule=TECHNICAL_RULE,
        )
    if gap is None:
        return None
    # the way out is a new audit, and `attempts.begin` refuses every attempt
    # while one of these stands, so the blocker names the loss, never
    # "none has run yet" or `--mode analysis`
    lost = list(ctx.evidence.gaps) if not covering else []
    if lost:
        findings_command = audit_command(ctx.area, "--findings", protocol=ctx.protocol)
        return blocker(
            f"no analysis audit covers the area as it is now, and none can run — "
            f"{attempts.gone_line(lost)}",
            fix=f"(a) bring the evidence back — the line names the first "
            f"restore, `{findings_command}` lists every loss with its restore —, "
            f"then {audit}; (b) where nothing restores it, no audit covers the "
            f"area and no number leaves it: {ways_out.handover(ctx.protocol)}",
            rule=TECHNICAL_RULE,
        )
    # the rule of the lane: at low the cost tier's, which owes this one
    # audit at the promotion of the number; else the analysis audit's
    owed = lane(ctx.head.repeat_cost).analysis_rule
    if link_unresolved and not covering:
        # the blocker stays: the one digest cannot tell the link from another
        # change. Only the audit is not offered — it would not release
        return blocker(
            "no analysis audit covers the area as it is now, and none can "
            "until the exploration link resolves — the stamp an audit is held "
            "to covers the exploration the link names, and that is not read "
            "while its id names no one protocol; whether an audit on record "
            "covers the area shows once it does",
            fix=f"resolve the exploration link first, as its blocker names; "
            f"then `{gate_command('report-check', ctx.area)}` names the audit "
            f"where one is still owed. No audit before that: it would be held "
            f"to the area without the exploration and cover nothing once the "
            f"link resolves",
            rule=owed,
        )
    return blocker(gap, fix=audit, rule=owed)


def unreportable_gaps(ctx: Checked, freeze_owed: bool) -> list[GateFinding]:
    """Why the answering run's number cannot be reported
    (`runs.unreportable`), each a blocker. Without an answering run there is
    nothing to hold — finalize says so. FREEZE_OWED names the freeze in the
    sentence (high repeat cost); at low repeat cost a full run is owed, no freeze."""
    if ctx.run is None:
        return []
    run = measure_command(ctx.area)
    measure = f"`{run}`"
    cfg = read_run_config(ctx.run)
    if cfg is None:
        return [
            blocker(
                f"{ctx.run.name}: no config.json in this file state — the run's "
                f"record cannot be checked",
                fix=f"measure through runlog: {measure}",
                step=run,
                rule=TECHNICAL_RULE,
            )
        ]
    owed = "a full run (run_kind='measurement')" + (
        " on a frozen protocol" if freeze_owed else ""
    )
    return [
        blocker(
            f"the answering run {ctx.run.name}: {mark.why} — its number cannot be "
            f"reported; a reported number owes {owed}",
            fix=f"measure in full{' after the freeze' if freeze_owed else ''}: "
            f"{measure}, then audit that run",
            rule=UNREPORTABLE_RULES[mark.cause],
        )
        for mark in unreportable(cfg)
    ]


#: what names a finding of the nested finalize in this gate's output
FINALIZE = "finalize: "


#: where a gate's lines go as they are found: `print` on the console; a
#: hook that tells them elsewhere passes its own (`hold_changed_paths`)
Tell = Callable[[str], None]


@dataclass(frozen=True)
class ProtocolVerdict:
    """report-check's verdict on one protocol: EXIT (0 clean or warnings
    only, 1 a blocker, 2 no context) and CHAIN, what the chain found
    (`ReleaseChain`) — None where it did not run: an early end, a staged
    area whose tree differs from the index, a protocol that declares no
    result."""

    exit: int
    chain: ReleaseChain | None


def protocol_verdict(
    area: Path,
    protocol: Path | None = None,
    *,
    file_state: FileState = TREE,
    text: str | None = None,
    review: bool = True,
    tell: Tell = print,
    area_state: AreaState | None = None,
    area_evidence: evidence.AreaEvidence | None = None,
) -> ProtocolVerdict:
    """Check AREA before reporting (`ProtocolVerdict`: the exit code and what the
    chain found), every line through TELL.

    0. Choose the protocol and read Checked; missing or unreadable ends with 2
       — the only early end.
    1. The chain (`chain_gaps`: its stations, their order and conditions),
       every finding told; an adoption named beside other blockers is told
       as the last step (`tell_adoption_order`).
    2. Summary: 1 with any blocker, otherwise 0.

    FILE_STATE and TEXT name the declaration's file state: the tree by default,
    the index for the pre-commit, the written proposal for adoption. REVIEW
    false leaves the registered report's review out — `labkit-adopt`'s own
    check right after it wrote the block: the review reads the final text,
    which comes after. The nested finalize reads the context's state and
    evidence (`finalize_findings`); the analysis script reads its own
    inputs. AREA_STATE and AREA_EVIDENCE, when a hold over several paths
    built them (`report_hold.Sources`), are the context's
    (`report_context.checked`). A refusal before the chain goes to stderr
    (`console.refuse`), not through TELL.
    """
    # 0. protocol and context — the only early end
    if protocol is None:
        # an area without a protocol has no chain to run; the report a
        # protocol deleted from it owed is its finding, told before the
        # refusal "no PROTOCOL-*.md" would end the check
        area_state = state = area_state or state_of(area, file_state=file_state)
        orphaned = orphaned_duty_gaps(state) if not state.protocols else []
        for gap in orphaned:
            tell(f"  {gap.line}")
        if orphaned:
            return ProtocolVerdict(1, None)
    chosen = choose_protocol(area, protocol, "report-check")
    if chosen is None:
        return ProtocolVerdict(2, None)
    try:
        ctx = checked(
            area,
            chosen,
            file_state=file_state,
            text=text,
            area_state=area_state,
            area_evidence=area_evidence,
        )
    except (protocol_block.BlockError, AuditError) as exc:
        console.refuse("report-check", f"{chosen.name}: {exc}")
        return ProtocolVerdict(2, None)
    tell(
        f"  {chosen.name}: read from the {ctx.file_state}; the head has adopted "
        f"{ctx.declared or 'no run'}; the answering run is "
        f"{ctx.run.name if ctx.run is not None else 'none — ' + ctx.why}"
    )
    ln = lane(ctx.head.repeat_cost)
    findings = Findings(tell, **area_slots(ctx.area, ctx.protocol))
    if not ln.freeze:
        tell(
            f'  {ctx.protocol.name}: repeat_cost = "{ctx.head.repeat_cost}" — no freeze and no preflight '
            f"audit owed (LAB-017 The number of audits follows the cost tier); the "
            f"registration as committed at the first measurement, the full run, "
            f"the analysis audit and the check are owed instead"
        )
    # 1. the chain
    chain = chain_gaps(ctx, review=review)
    findings.take_all(chain.found)
    # adoption last — an adoption line beside other blockers is the last
    # step, not the fix
    tell_adoption_order(findings)

    # 2. summary — 1 with a blocker, otherwise 0
    if not findings.blocked:
        passed = ("frozen, " if ln.freeze else "") + "finalized, audited, checked"
        tell(f"  {chosen.name}: {passed}")
    return ProtocolVerdict(findings.report("report-check", "reporting"), chain)


def without_unreportable_warnings(
    finalized: list[GateFinding], run: Path | None
) -> list[GateFinding]:
    """FINALIZED, finalize's findings (`finalize_findings`), without the
    warnings it tells for the marks that make its answering run's number
    unreportable — picked out by their name (`finalize.UNREPORTABLE_NUMBER`),
    whatever their sentence says. The full-run station holds the same marks
    as blockers on RUN, the chain's answering run. Every such warning goes,
    not only RUN's: finalize's answering run is RUN wherever the chain has
    one, since both read the one choice off the one state and text
    (`area_state.Measured.told`). FINALIZED as it is without a run, where
    that station holds nothing."""
    if run is None:  # no full-run station: finalize's warning is the one telling
        return finalized
    return [
        f
        for f in finalized
        if not (f.grade == WARNING and f.known_as == UNREPORTABLE_NUMBER)
    ]


def without_declaration_blocker(
    finalized: list[GateFinding], ctx: Checked
) -> list[GateFinding]:
    """FINALIZED, finalize's findings (`finalize_findings`), without the
    blocker it tells for a `[result]` table that does not read — picked out
    by its name (`finalize.UNREADABLE_RESULT_TABLE`), whatever its
    sentence says. The declaration station holds the same table as its
    blocker (`declaration_gaps`); FINALIZED as it is where CTX's table
    reads and that station holds nothing. Only for a text finalize read
    too."""
    # finalize's blocker goes only where the declaration station tells the
    # table: on one text the two agree, and the guard keeps a blocker of
    # finalize's alone from vanishing should they ever read two texts
    if not ctx.declaration_gap:
        return finalized
    return [
        f
        for f in finalized
        if not (f.grade == BLOCKER and f.known_as == UNREADABLE_RESULT_TABLE)
    ]


def without_unread_history(finalized: list[GateFinding]) -> list[GateFinding]:
    """FINALIZED, finalize's findings (`finalize_findings`), without the
    blocker its registration station tells for a history git could not
    list — picked out by its name (`registration_hold.UNREAD_HISTORY`).
    The report duty's station holds the same history as its blocker
    (`report_binding_gaps`), with an answering run or without one; both
    read the one area state, in every file state."""
    return [
        f
        for f in finalized
        if not (f.grade == BLOCKER and f.known_as == UNREAD_HISTORY)
    ]


def cut_off_adoption_gaps(ctx: Checked) -> list[GateFinding]:
    """A blocker while an adoption was cut off during its check: the head may
    hold a proposal no check passed (`repo.pending_adoption`);
    never on the proposal itself, which that adoption is checking."""
    if ctx.file_state == PROPOSED or not ctx.area_state.adoption_pending_for(
        ctx.protocol
    ):
        return []
    return [
        blocker(
            f"{ctx.protocol.name}: an adoption was cut off during its check — "
            f"the protocol may hold a proposal no check passed "
            f"({pending_adoption(ctx.protocol).name} keeps it as it was before)",
            fix=f"`{adopt_command(ctx.protocol)}` puts it back first and adopts again",
            step=adopt_command(ctx.protocol),
            rule=TECHNICAL_RULE,
        )
    ]


def declaration_gaps(ctx: Checked) -> list[GateFinding]:
    """A blocker when CTX's `[result]` table does not read
    (`Checked.declaration_gap`)."""
    if not ctx.declaration_gap:
        return []
    return [
        blocker(
            f"{ctx.protocol.name}: {ctx.declaration_gap}",
            fix=f"`{withdraw_command(ctx.protocol)}` removes it; audit the run "
            f"that answers, then `{adopt_command(ctx.protocol)}` writes the "
            f"`[result]` table for it",
            step=withdraw_command(ctx.protocol),
            rule=TECHNICAL_RULE,
        )
    ]


def report_binding_gaps(ctx: Checked) -> list[GateFinding]:
    """The report duties of CTX's area that its state drops: the protocol's
    own, when its head registers no report though it owes one
    (`registered_report.report_binding_gap`), and those of protocols the
    area measured under and no longer holds
    (`registered_report.orphaned_report_duties`). Nothing outside a
    repository. With them, a WARNING for a record of the area whose
    protocol cannot be determined (`registered_report.unassigned_record_note`):
    the duty was read without it; one for a run without a record that
    started after a measurement that reads
    (`registered_report.later_record_note`): it was not the first
    measurement, and the duty was read without it too; one for a start file that does not
    read (`registered_report.unread_start_note`), and one for a start file a
    run's mark names and nobody finds (`registered_report.missing_start_note`).
    Before them, the BLOCKER for a history git could not list
    (`registration_hold.unread_history_hold`): a measurement a commit holds
    was not read back then, so "no duty" and "no start file missing" are
    not told."""
    state = ctx.area_state
    measured = state.measured_of(ctx.head.id)
    unread = unread_history_hold(
        ctx.area,
        state.history_unread,
        ways_out.handover(ctx.protocol),
        told_by="report-check",
    )
    gap = report_binding_gap(ctx.protocol, ctx.text, measured=measured)
    warnings = [
        later_record_note(measured),
        unassigned_record_note(measured),
        unread_start_note(measured),
        missing_start_note(measured),
    ]
    return (
        unread
        + ([] if gap is None else [gap])
        + [w for w in warnings if w is not None]
        + orphaned_duty_gaps(state)
    )


def orphaned_duty_gaps(state: AreaState) -> list[GateFinding]:
    """The report duties of protocols STATE's area measured under and no
    longer holds, in STATE's file state
    (`registered_report.orphaned_report_duties`, the ids carried read from
    the state's protocol texts) — the one reading for report-check's
    station, its area form on an area without a protocol
    (`protocol_verdict`), and the stop's and the commit's hold
    (`hold_changed_paths`). [] outside a repository."""
    if state.repo is None:
        return []
    carried = {protocol_block.id_of(t) for t in state.protocol_texts.values()}
    return orphaned_report_duties(
        state.area, state.measured, {c for c in carried if c}, state.repo
    )


def finalize_findings(
    area: Path, protocol: Path, state: AreaState, held: evidence.AreaEvidence
) -> list[GateFinding]:
    """Finalize's blockers and warnings, each named here with its prefix
    (`FINALIZE`) — a hook that says "run it to see them" asks for a round
    trip the agent does not take, and a warning dropped here would reach
    no one who ran report-check, the stop or the commit. finalize runs on a
    silent collector (`Findings(tell=None)`): its findings arrive as data
    and its headers and notes reach nothing, so finalize puts every reason
    into the finding itself (the runs it looked at, intent-check's lines,
    the test counts) and keeps its exit-2 reason (no protocol to hold) as a
    blocker too. A non-zero exit without a blocker is a bug in finalize,
    not a state to report around. STATE and HELD, the area's state and
    audit evidence the check built once, are finalize's too."""
    collected = Findings(tell=None)  # the data, not the console
    finalized = finalize_area(area, protocol, collected, state=state, held=held)
    if finalized != 0 and not collected.blocked:
        raise RuntimeError(
            f"finalize {area} exits {finalized} and kept no blocker — every "
            f"reason finalize has must be a finding"
        )
    return [replace(f, text=FINALIZE + f.text) for f in collected.found]


def analysis_findings(
    ctx: Checked, *, result_section: bool = True, link_unresolved: bool = False
) -> list[GateFinding]:
    """Coverage and rendered-result blockers for an analysis stage already due.

    The entry point decides whether this stage runs. Missing coverage and
    result differences are all kept; RESULT_SECTION False leaves the
    rendered result out (before an adoption, which writes it). Where an
    audit covers, a confirmation that names its exploration is warned of
    every run of that exploration's area sharing an input digest that the
    audit was not shown (`report_exploration.use_after_audit_findings`);
    a link that names no one protocol is the registration station's
    blocker and is not told here (`chain_gaps`, station 2). While that
    blocker stands (LINK_UNRESOLVED), missing coverage names the link's
    way out, not an audit (`analysis_audit_gap`).
    """
    out: list[GateFinding] = []
    gap = analysis_audit_gap(ctx, link_unresolved=link_unresolved)
    if gap:
        out.append(replace(gap, text=f"analysis audit: {gap.text}"))
    else:
        # an audit covers: what it was not shown of the exploration a
        # confirmation names — warnings, static evidence
        out.extend(use_after_audit_findings(ctx))
    # the rendered result section is held here too, named as what it is:
    # under "analysis audit:" a retyped Recorded results line reads as a
    # record problem
    if result_section:
        out.extend(
            replace(gap, text=f"result section: {gap.text}") for gap in limit_gaps(ctx)
        )
    return out


def recomputation_findings(area: Path, repo: Path, protocol: Path) -> list[GateFinding]:
    """Run the analysis script's check for PROTOCOL and return its failure as a blocker;
    a check that did not end (`CheckUnfinished`) and one that ended "not
    verifiable" (`recheck.NOT_VERIFIABLE`: nothing shows that the code here
    is the code the run ran) as a check not executed — no number was
    compared, and the release waits all the same."""
    check = f"`{shown_check(area, protocol)}`"
    try:
        failed = check_analysis_script(area, repo, protocol)
    except CheckUnfinished as exc:
        return [
            blocker(
                f"{exc} — no result, the numbers are not held to the run",
                fix=f"run {check} by hand and make it end, then "
                f"`{gate_command('report-check', area)}`",
                stated_outcome=NOT_EXECUTABLE,
                rule=TECHNICAL_RULE,
            )
        ]
    if failed is None:
        return []
    # a substring of the script's last lines: recheck alone writes the clause
    if NOT_VERIFIABLE in failed:
        # a missing proof, not a failed comparison: nothing in the protocol
        # is wrong to fix, and today's code agreeing would not supply it.
        # NOT_EXECUTABLE is the gate's outcome for a comparison that could
        # not be made — the script ran and ended, the recalculation did not
        return [
            blocker(
                failed,
                fix=f"restore the code and its record as the check names them, "
                f"or measure anew, audit and adopt that run; then "
                f"`{gate_command('report-check', area)}` — the recalculation "
                f"is owed for the adopted result, another run is not held by it",
                stated_outcome=NOT_EXECUTABLE,
                rule=LAB_041,
            )
        ]
    return [
        blocker(
            failed,
            fix=f"fix what the check names until {check} exits 0; a number "
            f"in the protocol comes from `protocol-fill`, never typed",
            rule=LAB_041,
        )
    ]


@dataclass(frozen=True)
class ReleaseChain:
    """What report-check's chain found for one protocol in one file state
    (`chain_gaps`): FOUND, every blocker and warning in the chain's order;
    HELD_BY, the protocol whose declaration every later hold withdraws
    first (`held_declaration`; None when none does)."""

    found: list[GateFinding]
    held_by: Path | None

    @property
    def blockers(self) -> list[GateFinding]:
        """The blockers of FOUND, in the chain's order."""
        return [f for f in self.found if f.grade == BLOCKER]


def chain_gaps(
    ctx: Checked, *, undeclared: bool = False, review: bool = True
) -> ReleaseChain:
    """Every finding report-check holds CTX to, in the order of the chain —
    the one list `report_check` prints and `next_step` reads (`ReleaseChain`):

    0. Evidence: an adoption cut off during its check, then a change of the
       area's committed evidence that breaks its rule
       (`evidence.change_blockers`; in the index for INDEX, else in the
       tree) — its restore comes before any other step.
    1. Declaration: an unreadable `[result]` blocks.
    2. Registration: the freeze where the lane owes it, else the first
       measurement's committed registration where the lane owes that; a
       declared replacement's changes; the report duties the state drops
       (`report_binding_gaps`: a head without the report it owes, a
       measured protocol gone from the area), and before them a history
       git could not list; a link to an exploration (`[explored_in]`)
       whose id names no one protocol of the repo
       (`report_exploration.link_gaps`) — a blocker with or without an
       answering run, so the adoption's check of its proposal holds it
       before the result is declared.
    3. Finalize: its blockers and warnings, always (`finalize_findings`).
    4. Full run: reportability, only when an answering run exists.
    5. Analysis: coverage and rendered results where the lane owes it,
       with an answering run, and without one on an adoption's proposal;
       without one elsewhere (where finalize reads CTX's text) finalize's
       run choice is the one blocker; under a covering
       audit, the warnings for a named exploration's runs it was not
       shown (`report_exploration`).
    6. Recomputation: the analysis script's `--check` for CTX's protocol
       (its own run, that run's script), unless UNDECLARED.
    7. Decisions: reviews and follow-ups where the lane owes the analysis.
    8. Report: the registered report, once delivered in CTX's state, and
       the review every report discussing a run of the protocol owes
       (`report_hold.discussion_review_findings` — the hold the stop and
       the commit hold such a report with, named here so that `next`
       names the same step; REVIEW False leaves it out).

    Every applicable station runs despite earlier blockers; a declared run
    whose code changed puts the withdrawal before every later hold
    (`withdrawn_first`). One cause is one blocker: where finalize reads the
    text CTX holds (every state but the adoption's proposal, `on_proposal`),
    a cause finalize already holds is not held a second time — no answering
    run (left out of station 5), a field written twice (left out of station
    2), the marks that make a run unreportable (finalize's warning left out
    beside station 4's blocker), a `[result]` table that does not read
    (finalize's blocker left out beside station 1's), a history git could
    not list (finalize's blocker left out beside station 2's, in every
    state: both read one area state). A link to an exploration that names
    no one protocol (station 2) leaves station 5's blocker for missing
    coverage standing — the area stamp is one digest and cannot tell the
    link from another change — and that blocker names the link's way out,
    never an audit, which could not release while the link does not
    resolve (`analysis_audit_gap`). Every station number in this
    docstring and in this function's comments is this chain's (0–8 above):
    finalize and preflight number their own stations, and theirs are named
    here by what they check, never by number.
    UNDECLARED (no run adopted yet, the one a next step asks about):
    the stations the adoption writes and holds on its proposal — the result
    section (`report_decisions.limit_gaps`), the recomputation, the report —
    are left out, since the tree cannot pass them before the adoption
    writes them; `protocol_fill.adopt` checks the whole proposal. That
    check is an early one: it refuses an adoption before it is written. The
    gate at the commit runs this chain again on the index, and a rule about
    a committed number rests on that run, not on the adoption's. Prints
    nothing."""
    ln = lane(ctx.head.repeat_cost)
    # finalize reads the protocol as the tree holds it — the text CTX holds
    # in every state but the proposal an adoption checks: for INDEX the
    # tree equals the index, since `hold_declared_result` and `next_step` hold an
    # area whose tree differs from it before the chain (`staged_area_gap`)
    on_proposal = ctx.file_state == PROPOSED
    # 0. evidence — an adoption cut off, then committed evidence changed
    out = cut_off_adoption_gaps(ctx)
    out += ctx.evidence.change_blockers()
    # 1. declaration
    out += declaration_gaps(ctx)
    # 2. registration — the freeze where the lane owes it, else the
    # committed registration where the lane owes that
    if ln.freeze:
        # a field written twice: finalize's open-fields station holds it on
        # the text it reads
        out += freeze_gaps(ctx, repeated=on_proposal)
    elif ln.registration:
        out += registration_gaps(ctx)
    out += replacement_gaps(ctx)
    out += report_binding_gaps(ctx)
    # every lane, with or without an answering run: a link to an
    # exploration that names no one protocol
    link = link_gaps(ctx)
    out += link
    # 3. finalize — always; where it read this text, what this chain's own
    # stations hold is not told again as finalize's: the `[result]` table
    # that does not read (station 1) and the unreportable marks (station 4)
    finalized = finalize_findings(ctx.area, ctx.protocol, ctx.area_state, ctx.evidence)
    # the history git could not list is station 2's blocker, whatever the text
    finalized = without_unread_history(finalized)
    if not on_proposal:  # finalize read the text CTX holds
        finalized = without_declaration_blocker(finalized, ctx)
        finalized = without_unreportable_warnings(finalized, ctx.run)
    out += finalized
    held_by = held_declaration(ctx, finalized)
    # while the declared run's code changed, every later hold names the
    # withdrawal first (`gate.withdrawn_first`, the datum `withdraw_first`)
    withdrawal = withdraw_command(held_by) if held_by is not None else None
    # 4. full run — only with an answering run
    if ctx.run is not None:
        out += withdrawn_first(unreportable_gaps(ctx, ln.freeze), withdrawal)
    # 5. analysis — where the lane owes it and an answering run exists;
    # without one, finalize's run-choice station holds it where it reads
    # this text
    if ANALYSIS_AUDIT in ln.audits and (ctx.run is not None or on_proposal):
        # while the link holds, the audit is not the next step (station 2's is)
        analysis = analysis_findings(
            ctx, result_section=not undeclared, link_unresolved=bool(link)
        )
        out += withdrawn_first(analysis, withdrawal)
    # 6. recomputation — always, unless `undeclared`
    if not undeclared:
        out += withdrawn_first(
            recomputation_findings(ctx.area, ctx.repo, ctx.protocol), withdrawal
        )
    # 7. decisions — where the lane owes the analysis
    if ANALYSIS_AUDIT in ln.audits:
        out += withdrawn_first(review_findings(ctx), withdrawal)
        out += withdrawn_first(followup_findings(ctx), withdrawal)
    # 8. report — unless `undeclared`; its review not on the proposal:
    # its text is in every review's fingerprint, so the adoption would hold
    # itself (`report_findings` says why)
    if not undeclared:
        out += report_findings(ctx, review=review)
    if review and ctx.file_state != PROPOSED:
        out += discussion_review_findings(
            ctx.protocol,
            ctx.text,
            ctx.repo,
            staged=ctx.staged,
            state=ctx.area_state,
            held=ctx.evidence,
        )
    return ReleaseChain(out, held_by)


def adoption_state(area: Path, protocol: Path, text: str) -> handovers.RunAccount:
    """Where PROTOCOL of AREA, as TEXT holds it, stands for an adoption —
    the account a handover records (`handovers.RunAccount`):

    - NOT_MEASURED: no run bound to it that may have measured (completed
      or not; `area_state.Measured.may_have_measured`) — a preparation or
      probe run measures nothing, by its record or, where that does not
      read, by its start file; a record that does not read counts as a
      possible measurement where no start file names the run's kind (none
      is found, or it does not read);
    - UNUSABLE: a measurement of it, and no number from it — the run choice
      holds (no completed run, an unreadable or same-second rival:
      `answering_run.bound_answering_run`), it chose a run that is no
      measurement, the metrics.json does not read, or every measurement's
      directory is gone (a commit holds it, or only the local index names
      it); the run is the newest measurement, WHY the sentences that put
      it there;
    - HELD: the answering run, and the blockers report-check holds its
      adoption with (`chain_gaps`, the adoption pending; an audit that
      cannot be held to the run among them);
    - ADOPTABLE: the answering run, and nothing holds it.

    Prints nothing. Raises `protocol_block.BlockError` on a head that does
    not read, `runs.RunConfigError` from a run's config.json,
    `run_index.RunIndexError` from a run index that does not read."""
    pid = protocol_block.head(text).id
    if not pid:
        return handovers.RunAccount(None, handovers.NOT_MEASURED, ())
    state = state_of(area)
    of_protocol = state.measured_of(pid)
    measured = [rd for rd in of_protocol.present if of_protocol.may_have_measured(rd)]
    if not measured:
        # measured and deleted since: git or the index keeps them, so a
        # handover never says "no run of it was measured" over deleted runs
        gone = (
            {
                rd.dir.name: f"{rd.dir.name}: measured, and runs/{rd.dir.name}/ is gone — "
                f"{gone_run_restore(rd)}"
                for rd in of_protocol.deleted
                if of_protocol.may_have_measured(rd)
            }
            | {
                r: f"{r}: measured (runs.tsv lists it), and runs/{r}/ is gone — "
                f"{LOST_RUN_SENTENCE}"
                for r in of_protocol.lost_measurements
            }
            | {
                r: f"{r}: started (its start file stands), and runs/{r}/ is gone — "
                f"{LOST_RUN_SENTENCE}"
                for r in of_protocol.started_only_measurements
            }
        )
        if gone:
            return handovers.RunAccount(
                max(gone), handovers.UNUSABLE, tuple(gone[r] for r in sorted(gone))
            )
        return handovers.RunAccount(None, handovers.NOT_MEASURED, ())
    choice = of_protocol.answering(adopted_run(text))
    if choice.run_dir is None or not any(rd.dir == choice.run_dir for rd in measured):
        # why each measurement was left out of the choice
        _, left = of_protocol.bound()
        ours = {rd.dir for rd in measured}
        why = [f"{f.dir.name}: {f.why or f.state}" for f in left if f.dir in ours]
        why += [choice.blocker] if choice.blocker else []
        if choice.run_dir is not None:
            why.append(f"{choice.run_dir.name}, the run chosen, is no measurement")
        newest = max(rd.dir.name for rd in measured)
        return handovers.RunAccount(newest, handovers.UNUSABLE, tuple(why))
    run = choice.run_dir.name
    try:
        runs.read_metrics(runs.metrics_path(choice.run_dir))
    except runs.MetricsError as exc:
        return handovers.RunAccount(run, handovers.UNUSABLE, (str(exc),))
    try:
        ctx = checked(area, protocol, text=text, area_state=state)
    except AuditError as exc:
        # the audit cannot be held to the run: that holds the adoption too
        return handovers.RunAccount(run, handovers.HELD, (str(exc),))
    blocker_texts = tuple(
        g.text
        for g in chain_gaps(ctx, undeclared=ctx.declared is None, review=False).blockers
    )
    account = handovers.HELD if blocker_texts else handovers.ADOPTABLE
    return handovers.RunAccount(run, account, blocker_texts)


def report_findings(ctx: Checked, *, review: bool = True) -> list[GateFinding]:
    """The registered report's obligation (`registered_report.report_owed`): the
    file the head's `report` names, as the state holds it, carries the
    result block of the declared run or the protocol's handover block —
    else one blocker; nothing registered: []. Not delivered: held where a
    result is adopted, or where the commit removes a report HEAD holds
    (`registered_report.missing_report`); else [] — before the adoption the stop
    names a report not yet written. The file is read relative to the area's layout root (`Checked.repo`: the git
    repository where there is one), from the index when the state is the
    index. Not held on the PROPOSED state — the adoption's own check of the
    protocol it is about to write: the result block can only be written
    after the declaration (`--into`), so holding the report there would
    hold the adoption against itself; the stop and the commit hold the
    delivered report. REVIEW: the released report
    owes a clean report review of its state too (`report_owed`)."""
    if ctx.file_state == PROPOSED:
        return []
    # before the adoption the tree's missing report is the stop's to name
    # (`agent_hooks.missing_reports`); a commit removing it is held here
    staged = ctx.staged
    gone = (
        missing_report(
            ctx.protocol,
            ctx.text,
            ctx.repo,
            measured=ctx.area_state.measured_of(ctx.head.id),
            staged=staged,
            declared=ctx.declared,
        )
        if staged or ctx.declared is not None
        else None
    )
    if gone is not None:
        return [gone]
    gap = report_owed(
        ctx.protocol,
        ctx.text,
        ctx.declared,
        Sources.blank(
            ctx.repo,
            staged=staged,
            states={ctx.area: ctx.area_state},
            held={ctx.area: ctx.evidence},
        ),
        review=review,
    )
    return [] if gap is None else [gap]


def adoption_order_note(blockers: list[GateFinding]) -> str | None:
    """The order to tell when BLOCKERS name an adoption (a finding whose
    step is `commands.ADOPT`) beside blockers that are not themselves
    projections of one (an adoption, or a rewrite of the result section,
    step `commands.RENDER`): adoption runs this check and is refused while any
    of them stands, so they come first. None otherwise — then the adoption
    line is the way out as printed. Printed bare, the adoption line beside
    an open BLOCKER on that run reads as the fix. Read from the steps,
    never from the words."""
    adoption = [f for f in blockers if f.step is not None and f.step.name == ADOPT]
    other = [
        f for f in blockers if f.step is None or f.step.name not in (ADOPT, RENDER)
    ]
    if not adoption or not other:
        return None
    return (
        f"  adoption comes last: `{ADOPT_TOOL}` runs report-check itself and is "
        f"refused while any of the {len(other)} other blocker(s) above stands — "
        f"clear them first, or hand the area over; the `{ADOPT_TOOL}` line names "
        f"the last step, not the fix"
    )


def held_declaration(ctx: Checked, finalized: list[GateFinding]) -> Path | None:
    """The protocol of CTX when it declares the run that answers and one of
    finalize's blockers (FINALIZED) found the code of that run, or of a run
    it derives from, or a declared scope changed since it ran
    (`GateFinding.changed_since`, the comparison's own datum, never its
    words; code that could not be compared sets none); None otherwise.
    While so, every later hold
    names the withdrawal first (`gate.withdrawn_first`): the declared
    number no longer holds for the code, the commit hook holds the code to
    it, and an audit made while it stands declared does not cover the next
    run. Not on the PROPOSED state: the adoption's own check sees its
    proposal declare the run, and "withdraw the adoption first" would name
    an adoption that does not stand."""
    if ctx.file_state == PROPOSED or ctx.run is None or ctx.declared != ctx.run.name:
        return None
    code_changed = any(f.changed_since is not None for f in finalized)
    return ctx.protocol if code_changed else None


def tell_adoption_order(findings: Findings) -> None:
    """Tell `adoption_order_note` through FINDINGS when it applies."""
    order = adoption_order_note([f for f in findings.found if f.grade == BLOCKER])
    if order:
        findings.note(order)


def affected_protocols(
    paths: list[Path], repo: Path, *, staged: bool = False
) -> list[Path]:
    """Every protocol of every area PATHS touch, each once, by area: a
    changed script, run or audit record reopens the area's reported numbers
    as a changed protocol does, and so does a file its promises declare in
    scope, a shared helper its code imports, or the validation its
    `annotation_validity` binds (`scope_sha.areas_touched`,
    the stop and the commit's undecided gate read the same answer). STAGED:
    areas and protocols are the index's (`repo.indexed_protocols`) — a
    protocol deleted only in the tree is still in the commit."""
    areas = areas_touched(paths, repo, staged=staged)
    if not staged:
        # the tree's protocols in the form the area was reached in: the
        # stations compare them with the paths as given, not resolved
        return [p for area in sorted(areas) for p in area_protocols(area)]
    indexed = protocols_in(repo, staged=True)
    return [p for area in sorted(areas) for p in indexed if p.parent == area]


@dataclass(frozen=True)
class Touched:
    """What the state a change holds reaches (`reached_by`): PROTOCOLS,
    each once; REPORTS, the (path, text) of every report among the changed
    paths (`report_hold.report_files`); SOURCES, the repo's protocols and
    runs read for them (`repo_sources`; empty when no report is among the
    paths)."""

    protocols: list[Path]
    reports: list[tuple[Path, str]]
    sources: Sources


def reached_by(paths: list[Path], repo: Path, *, staged: bool) -> Touched:
    """Every protocol the state PATHS change reaches, each once, with the
    reports among PATHS and the sources read for them (`Touched`): the
    protocols of the areas PATHS touch (`affected_protocols`), those whose
    head registers a path among them as their report
    (`report_hold.registering_protocols`), those whose first measurements
    did (`formerly_registering`), and those a report among PATHS shows a
    result of (`held_by_reports`: a block names it, or its prose cites a
    run the protocol declares) — the index's when STAGED, the tree's
    otherwise. The one reader for the gate (`hold_changed_paths`) and for the
    step printed beside its hold (`next_step.steps_for`): read apart, a
    protocol the index holds and the tree deleted, or a report at the root
    citing an adopted run, would be held with no step beside it."""
    protocols = affected_protocols(paths, repo, staged=staged)
    reports = report_files(paths, repo, staged=staged)
    sources = (
        repo_sources(repo, staged=staged)
        if reports
        else Sources.blank(repo, staged=staged)
    )
    for p in [
        *registering_protocols(paths, repo, staged=staged, sources=sources),
        *formerly_registering(paths, repo, sources),
    ]:
        if p not in protocols:
            protocols.append(p)
    for p in held_by_reports(reports, sources):
        if p not in protocols:
            protocols.append(p)
    return Touched(protocols, reports, sources)


def inputs_not_compared_lines(
    repo: Path, paths: list[Path], *, staged: bool
) -> list[str]:
    """A line per adopted run of REPO whose record is of another schema
    version (`scope_sha.inputs_not_compared`; STAGED: the index's
    protocols), for an area none of PATHS lies in: PATHS were not compared
    with that run's inputs, so the area was not reached through them
    (`scope_sha.areas_touched`). An area a path lies in is reached by that
    path, and the gates that read the run's record there tell that it does
    not read (`runs.read_run_config` raises for such a record). A note,
    never a hold. The one sentence for the commit hook
    (`agent_hooks.commit_gates`) and `report-check --if-reported`
    (`report_command.main`); the stop does not print it."""
    changed = {own_path(p) for p in paths}
    return [
        f"{rel_posix(area, repo)}: the adopted run {run_id} carries a record "
        f"of another schema version — whether a changed file is an input of "
        f"it was not compared; the run is reproduced with the labkit that "
        f"wrote it"
        for area, run_id in inputs_not_compared(repo, staged=staged)
        if not any(area in p.parents for p in changed)
    ]


@dataclass(frozen=True)
class HoldVerdict:
    """What `hold_changed_paths` found: EXIT, the worst exit code of every hold;
    CHAINS, per protocol whose chain ran (a declared result), what it found
    — the chain a step printed beside the hold reads instead of running it
    again (`next_step.steps_for`)."""

    exit: int
    chains: dict[Path, ReleaseChain]


def hold_changed_paths(
    paths: list[Path], repo: Path, *, staged: bool, tell: Tell = print
) -> HoldVerdict:
    """`report-check` for every protocol of an area one of PATHS touches
    whose head declares a result, and for every report among PATHS
    (`report_files`): the gate at the stop and the commit. A result declared
    reported is held to the whole chain; a protocol declaring none is not
    held to the chain (an exploration may end with no reported result),
    but its registered report, once delivered, is held all the same
    (`hold_registered_report`). A report
    that is a symbolic link is refused alone, naming the copy that replaces
    it; its other checks wait for that copy. A report's generated blocks
    are held to the protocols they name, which the stations hold too, its
    cited run ids to the repo's runs; its other numbers are hints. STAGED
    (the pre-commit): declarations and reports are
    read from the index, and an area whose tree differs from the index is a
    blocker — the stations read the tree, the commit holds the index.
    A protocol among them whose declaration differs from HEAD's
    (`newly_declared`) reaches the committed reports citing that run
    (`committed_reports`): they are held as if changed, since the number
    they show became a declared result in this very state. A committed report that
    discusses a run of an area PATHS touch is held too
    (`discussing_reports`): its review read that area. A protocol whose
    head registers a file among PATHS as its report is held too
    (`registering_protocols`): the report lies in no area, and a change
    of it reaches the protocol that owes it its result
    (`registered_report.report_owed`, through `hold_declared_result`). An area
    PATHS touch that measured under a protocol it no longer holds is held
    to the report that protocol owed (`orphaned_duty_gaps`), with or
    without a protocol left in it. Every line goes through TELL. Returns the worst exit code and the chains that ran
    (`HoldVerdict`)."""
    touched = reached_by(paths, repo, staged=staged)
    # a copy: the protocols the reports reach are appended below
    protocols, reports = list(touched.protocols), touched.reports
    reached = reached_reports(
        protocols, reports, repo, staged=staged, sources=touched.sources
    )
    report_paths = {p for p, _ in reports} | {p for p, _, _ in reached}
    reached += discussing_reports(paths, report_paths, repo, staged=staged)
    # touched.sources is blank when no report is among PATHS (`reached_by`);
    # the reports reached then need every protocol's citations read
    sources = (
        repo_sources(repo, staged=staged)
        if reached and not reports
        else touched.sources
    )
    for p in held_by_reports([(p, t) for p, t, _ in reached], sources):
        if p not in protocols:
            protocols.append(p)
    worst = 0
    chains: dict[Path, ReleaseChain] = {}
    for protocol in protocols:
        released = hold_declared_result(protocol, repo, sources, tell=tell)
        worst = max(worst, released.exit)
        if released.chain is not None:
            chains[protocol] = released.chain
    # a protocol deleted or replaced leaves no protocol to run a chain for;
    # its area is among those PATHS touch, and the duty is the area's — told
    # here where no chain of the area told it (`report_binding_gaps`)
    chained = {p.parent.resolve() for p in chains}
    # `areas_touched` knows an area by its protocols; one whose last
    # protocol is among PATHS, deleted, is named by that path
    root = repo.resolve()
    touched_areas = {a.resolve() for a in areas_touched(paths, repo, staged=staged)}
    touched_areas |= {
        (p if p.is_absolute() else root / p).parent.resolve()
        for p in paths
        if is_protocol_name(p.name)
    }
    for area in sorted(touched_areas):
        if area in chained:
            continue
        for gap in orphaned_duty_gaps(sources.held_state(area)):
            tell(f"  {gap.line}")
            worst = max(worst, 1)
    for path, text in reports:
        worst = max(worst, hold_report(path, text, repo, sources, tell=tell))
    for path, text, held_as in reached:
        worst = max(
            worst,
            hold_report(path, text, repo, sources, held_as=held_as, tell=tell),
        )
    return HoldVerdict(worst, chains)


def hold_declared_result(
    protocol: Path, repo: Path, sources: Sources, *, tell: Tell = print
) -> ProtocolVerdict:
    """`report-check` on PROTOCOL when its head declares a result, as the
    state holds it (the index when STAGED); for an exploration only its
    registered report's obligation (`hold_registered_report`); exit 0 for a
    protocol the commit does not hold, 2 for one that cannot be read or is
    a symbolic link in that state (`repo.protocol_links`). Every line goes
    through TELL, a refusal to stderr. The chain is the declared branch's
    (`protocol_verdict`), None on every other. SOURCES carry the file
    state (`Sources.staged`) and the area's state and evidence the chain
    reads too (`Sources.held_state`): one build per area and check run."""
    staged = sources.staged
    link = protocol_links(repo, [protocol], staged=staged)
    if link:
        console.refuse("report-check", link[protocol])
        return ProtocolVerdict(2, None)
    try:
        text = sources.text_of(protocol)  # the hold's one read of it
    except (OSError, UnicodeError) as exc:  # a refusal, never a traceback
        console.refuse("report-check", f"{protocol}: {exc}")
        return ProtocolVerdict(2, None)
    if text is None:
        if staged:
            return ProtocolVerdict(0, None)  # not in the commit: nothing declared there
        console.refuse("report-check", f"{protocol}: no such file")
        return ProtocolVerdict(2, None)
    declared, gap = declaration(text)
    if declared is None and gap is None:
        # an exploration: nothing declared; its registered report, once
        # delivered, is owed the handover or the result all the same
        try:
            return ProtocolVerdict(
                hold_registered_report(protocol, text, repo, sources, tell=tell),
                None,
            )
        except protocol_block.BlockError as exc:  # a refusal, never a traceback
            console.refuse("report-check", f"{protocol}: {exc}")
            return ProtocolVerdict(2, None)
    tell(
        f"═══ report-check {protocol} (its head has adopted "
        f"{declared or 'a result that does not read'}) ═══"
    )
    area = protocol.parent.resolve()
    if staged:
        # the one hold of this state, `next --staged`'s row too
        gap = staged_area_gap(repo, area, "the stations read", tests=True)
        if gap is not None:
            tell(f"  {gap.line}")
            return ProtocolVerdict(1, None)
    return protocol_verdict(
        area,
        protocol,
        file_state=file_state_of(staged=staged),
        text=text,
        tell=tell,
        area_state=sources.held_state(area),
        area_evidence=sources.held_evidence(area),
    )


def hold_registered_report(
    protocol: Path, text: str, repo: Path, sources: Sources, *, tell: Tell = print
) -> int:
    """The registered report's obligation of PROTOCOL, a protocol that
    declares no result (`registered_report.report_owed` with no declared run):
    0 when the head registers no report, the file is not delivered in the
    state (but for a commit that removes one HEAD holds,
    `registered_report.missing_report`), or it carries the protocol's handover block; 1 held, the
    blocker told under its own heading. The area's committed evidence
    changed against HEAD holds first (`evidence.change_blockers`): the
    report of a handover is released by the report reviews of that area.
    A current handover ends the report-path obligation without releasing
    a result; the report it delivers still owes its review. Raises
    `protocol_block.BlockError` on a head that does not read — the caller read
    the declaration off the same text first."""
    staged = sources.staged
    state = sources.held_state(protocol.parent)
    held = sources.held_evidence(protocol.parent)
    changed = held.change_blockers()
    measured = state.measured_of(protocol_block.head(text).id)
    ended = handovers.protocol_handed_over(
        protocol.parent, protocol, state, staged=staged
    )
    binding = None if ended else report_binding_gap(protocol, text, measured=measured)
    # the commit lacks the registered report while the area measured: that
    # is the finding, and report_owed finds no file to read
    missing = (
        missing_report(protocol, text, repo, measured=measured, staged=True)
        if staged
        else None
    )
    owed = missing or report_owed(protocol, text, None, sources)
    gaps = changed + [g for g in (binding, owed) if g is not None]
    if not gaps:
        return 0
    why = (
        "its area's committed evidence changed"
        if changed
        else "its registered report is delivered"
    )
    tell(f"═══ report-check {protocol} (its head has adopted no result; {why}) ═══")
    out = Findings(tell)
    out.take_all(gaps)
    return out.report("report-check", "reporting")
