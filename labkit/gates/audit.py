"""labkit-audit — the agent audits of an area, through any llm backend.

    labkit-audit <AREA> --mode preflight|analysis|clarity [--protocol FILE]
                 [--model ALIAS] [--timeout S] [--out FILE]
    labkit-audit <AREA> --mode analysis --run RUN_ID   (a run to adopt next)
    labkit-audit <AREA> --decide N STATUS --why REASON [--not-assessable IDS] [--record FILE]
    labkit-audit <AREA> --findings [--record FILE]
    labkit-audit <AREA> --review [--record FILE] [--again]   (`gates/decision_review`)
    labkit-audit <AREA> --report-review REPORT [--again] [--protocol FILE]
                                                     (`gates/report_review`)
    labkit-audit <AREA> --report-review REPORT --decide N false-positive --why REASON
                 [--record FILE]                     (`gates/claim_review`)
    labkit-audit <AREA> --review --record <report review file> [--again]
                                                     (`gates/claim_review`)

The agent audit of LAB-015 Preflight audit before freezing (preflight, before
freezing) and LAB-050 Analysis audit before reporting (analysis, before a
number leaves) as one command, the only runner. The instructions ship with the
package (`experiment-preflight.agent.md`); the files they tell the auditor to
read are gathered and inlined (`audit_prompt.gather`) — the area's protocol,
`scripts/*.py`, `analysis/*.py`, the files the promises declare as `scope`
and the repo modules these import directly, in full, deeper modules as an
index; the files the protocol declares in `[[evidence_file]]`; and from the
lab standard that ships with labkit exactly the rules the instructions cite
(`audit_prompt.cited_rules`, which reads them off the instructions; today
LAB-103 The audit reads by declared scope, not by import graph,
LAB-015 Preflight audit before freezing (the scar table, the severity legend),
LAB-017 The number of audits follows the cost tier,
LAB-004 Identifiers make the intent addressable,
LAB-050 Analysis audit before reporting,
LAB-003 No run without an intent paragraph and
LAB-009 Verdict only at the registered tier) — not the whole standard, which
costs ~30k tokens per read. In MODE analysis the answering run's rows come too —
before an adoption the newest completed run bound to the protocol that
reports an intent key, or the run
`--run` names, which must be one an adoption could take
(`audit_binding.audited_run`): the
first 50 and the last 20 lines of every output it registered, numbered, and its
`metrics.json` — the auditor has no tools, so what it is told to look at must
be on the page. One call goes through `labkit.run.llm` to the alias the lab's
`models.toml` names (`opus` by default, stamped as `claude-cli`). Synchronous,
with a timeout: on expiry the command fails, it never waits on in the
background.

Exit codes (`AUDIT_EXIT_CONTRACT`, the line --help ends with) are the
contract, made from one audit result (`audit_reply.parse`): the LAST verdict
line and the finding lines above it must count the same blockers and
warnings, else nothing is recorded and the exit is 2 — a finding withdrawn
in prose below its line would leave an open blocker in the record behind
exit 0:
    0  no blocker and no warning
    1  findings to decide — a blocker OR a warning (an auditor may grade a
       real fault as a WARNING; an exit 0 on warnings would let it by)
    2  no audit: a missing file, an unreadable report, a backend failure —
       a backend that did not answer leaves `audits/<date>-<mode>-failed.toml`
       (`failed_attempts.write_failed`): the evidence an acknowledged full run's
       LABKIT_UNFROZEN=1 rests on

The report is printed (and written to --out), and its findings are written
as data into the area — `audits/<date>-<mode>.toml`, one `[[finding]]` per
line, every one `open` (`labkit.formats.findings`); deciding each (fixed / limitation
/ false-positive, with reason; `audit_decisions`) and freezing the protocol
stays with the human (LAB-015 Preflight audit before freezing), and `preflight`
holds the file to that. The command prints the stamp's facts — date, scope
sha, counts — and, in mode preflight, the `protocol-fill … --freeze <record>`
line that names the record in the head once every finding is decided; and
what the call cost (`llm.last_usage()`:
prompt and output tokens, USD where the backend prices it) beside the
prompt size on stderr.

Mode `clarity` is the other reader: the code-clarity agent's
area mode (`code-clarity.agent.md`) reads README, protocol and the measure
script the way a newcomer opens them and reports what that reader would
get wrong — template residue, a term before its definition, a docstring
that omits a conjunct. Static evidence: exit 1 means findings to read, it
stamps nothing and it is no proof the area is clear. Before freezing, while
the prose can still change.
"""

from __future__ import annotations

import argparse
import sys
import time
from collections.abc import Sequence
from pathlib import Path

from labkit.checks.audit_binding import AuditError
from labkit.formats import (
    attempts,
    console,
    digests,
    failed_attempts,
    findings,
    audit_files,
    audit_records,
    finding_line,
    followup,
    protocol_block,
)
from labkit.formats.gate import LAB_017
from labkit.formats.gate import (
    GUARANTEED,
    WARNING,
    GateFinding,
    coded,
    with_way_out,
)
from labkit.formats.repo import GivenOnce, resolve_area, shown
from labkit.formats.commands import audit_command, decide_command, freeze_command
from labkit.formats.runs import completed_runs, now_stamp
from labkit.formats.scope_sha import (
    area_stamp,
    validation_note,
)
from labkit.formats.standard_contract import (
    PREFLIGHT_AUDIT,
    lane,
)
from labkit.gates.audit_decisions import (
    decide,
    decide_shape,
    decision_lines,
    other_alias_way,
    show_findings,
)
from labkit.gates.audit_prompt import (
    ANALYSIS,
    BoundPrompt,
    Source,
    Stamp,
    bound_prompt,
    carried_of,
    decisions_moved,
    followup_size,
    gather,
    gather_clarity,
    render,
    shown_after,
)
from labkit.formats.standard_contract import CLARITY
from labkit.gates.audit_reply import parse, parse_clarity, parse_fixes, scope_mismatch
from labkit.gates.ways_out import (
    ANSWER_AGAIN,
    AUDIT_AGAIN,
)
from labkit.run import llm, llm_backends
from labkit.gates.audit_call import REFUSAL_ERRORS, report_room

DEFAULT_MODEL = "opus"  # without `[audit] model` in models.toml (`llm.audit_alias`)
DEFAULT_TIMEOUT_S = (
    failed_attempts.ATTEMPT_TIMEOUT_S
)  # one call reads the area, the rules, the rows
MODES = (*findings.MODES, CLARITY)  # the recorded modes and the readability read
#: the audit's exit contract — not `gate.EXIT_CONTRACT`: a warning is a
#: finding to decide here, so it exits 1 too (the module docstring says why)
AUDIT_EXIT_CONTRACT = (
    "exit codes: 0 no blocker and no warning, 1 findings to decide (a blocker "
    "OR a warning), 2 no audit (missing file, unreadable report, backend failure); "
    "--review (the state's, with --again too): 0 every decision reviewed is "
    "released, 1 after a draw at least one is held (a verdict other than upheld, "
    "this draw's or an earlier one's, or only --again draws said upheld), 2 no "
    "review; --report-review (the state's, with --again too): 0 the state is released "
    "(the commit counts the record once it is staged), 1 after a draw the commit "
    "holds it (a claim on it, this draw's or an earlier one's, or only --again "
    "draws saw it), 2 no review (a claimed state without --again is refused "
    "with no call); --report-review with --decide: 0 the decision on the claim "
    "is stored, 2 it is refused; --review --record <report review>: as --review, "
    "for the decided claims of that report review"
)


def early_for_tier(area: Path, protocol: Path, mode: str) -> list[GateFinding]:
    """One WARNING line when a preflight audit comes before the repeat cost
    asks for it: at `repeat_cost = "low"` the first run is the cheaper probe
    and ONE audit in mode analysis after it covers the preflight rows
    (LAB-017 The number of audits follows the cost tier). A
    head this labkit cannot read says nothing here — protocol-check does."""
    if mode != PREFLIGHT_AUDIT:
        return []
    try:
        head = protocol_block.head(protocol.read_text(encoding="utf-8"))
    except protocol_block.BlockError:
        return []
    if mode in lane(head.repeat_cost).audits or completed_runs(area, with_repeats=True):
        return []
    return [
        coded(
            WARNING,
            None,
            'repeat_cost = "low" and no completed run · the first run is the cheaper '
            "probe; one audit in --mode analysis after it covers the preflight rows too",
            rule=LAB_017,
            fix="run first, audit once",
            evidence_kind=GUARANTEED,
        )
    ]


def stamp_facts(stamp: Stamp, grades: Sequence[str], counted_notes: int) -> str:
    """The stamp summary line: date, scope sha, the findings to decide as
    the record lists them, and the notes the auditor tallied but did not
    list. The sha is `scope_sha.area_stamp`, the same a later `scope-sha`
    recomputes and the record carries as `scope_sha`. GRADES are the
    record's findings' grades in the order `--decide` numbers them (carried
    ones included); COUNTED_NOTES the notes of the auditor's verdict line —
    at repeat cost low a tally only, never listed or recorded
    (`experiment-preflight.agent.md`, LAB-017 The number of audits follows
    the cost tier), so nothing to decide."""
    b, w, n = (sum(1 for g in grades if g == grade) for grade in finding_line.GRADES)
    # the auditor counts notes loosely and no gate holds the tally
    # (`findings.verdict_disagrees`): fewer tallied than listed adds nothing
    unlisted = counted_notes - n
    return (
        f"{time.strftime('%Y-%m-%d')} · scope sha {stamp.sha} · {len(grades)} "
        f"findings to decide ({b} blockers, {w} warnings, {n} notes — decide "
        f"each: {findings.DECIDED_LIST})"
        + (
            f" · {unlisted} more note(s) tallied by the auditor, not listed or "
            "recorded — nothing to decide"
            if unlisted > 0
            else ""
        )
    )


def _answer_or_record(
    args: argparse.Namespace,
    argv: list[str],
    prompt: str,
    stamp: Stamp,
    block_sha: str,
    protocol: Path,
    reading_began: str,
) -> tuple[str, attempts.Running]:
    """(the auditor's report, its attempt in the area's journal — the
    caller ends it with the record). The attempt, on BLOCK_SHA and the
    PROTOCOL audited (its start names both, and READING_BEGAN as its
    time: when the command began reading the area, before the prompt was
    built), is begun right before the
    call (`attempts.begin`: refused while another audit of the area runs
    or a record the journal or HEAD names is gone; an earlier attempt
    without an end is marked interrupted and named). When the backend does not answer (the CLI died,
    the server was down, the retries ran out) there is no audit, and the
    evidence that one was tried — on this code, these promises, with this
    much time — goes next to the records (`failed_attempts.write_failed`) before
    the AuditError that ends the command with exit 2. That file is what a
    LABKIT_UNFROZEN=1 rests on. A usage
    error (an alias models.toml does not know) is not an unavailable audit
    and propagates as it is, so none is written for it.

    An answer the model did not write whole (`llm_backends.UnprovenAnswer`)
    is recorded with cause `unproven`, and from then on this prompt is not
    sent to this model again (`failed_attempts.stopped_attempt`): the next try
    with the same prompt is refused before any call; another prompt (a newer
    run, changed code) is sent."""
    prompt_sha = digests.digest(prompt.encode())
    stopped = failed_attempts.stopped_attempt(
        args.area, args.mode, args.model, prompt_sha
    )
    if stopped is not None:
        raise AuditError(
            f"{stopped.path}: {args.model} did not write its {args.mode} audit "
            f"whole when sent this prompt (`{stopped.command}`) — {stopped.error}"
            f"\nlabkit-audit: no further try "
            f"with the same prompt and model; each costs as much and was stopped "
            f"again",
            fix=other_alias_way(args.area, args.mode, args.model, args.protocol)
            + ", or leave the number unreported (report-check refuses it without an "
            "audit)",
        )
    # the alias is resolved before the attempt begins: an alias models.toml
    # does not know is a usage error (KeyError), not an attempt
    room = report_room(args.model)
    running = attempts.begin(
        args.area,
        args.mode,
        args.model,
        stamp.sha,
        block_sha=block_sha,
        protocol=protocol.name,
        started=reading_began,
    )
    for note in running.notes:
        console.progress("labkit-audit", note)
    try:
        answer = llm.complete(args.model, prompt, timeout=args.timeout, max_tokens=room)
        # kept before anything reads it: an answer that does not read is
        # evidence of what the auditor said, and the end names it
        running.keep_answer(answer)
        return answer, running
    except llm_backends.UnprovenAnswer as exc:
        tried = failed_attempts.write_failed(
            args.area,
            args.mode,
            args.model,
            stamp.sha,
            block_sha,
            args.timeout,
            str(exc),
            " ".join(["labkit-audit", *argv]),
            prompt_sha=prompt_sha,
            cause="unproven",
        )
        running.end("failed", file=tried.name)
        raise AuditError(
            f"{exc}\nlabkit-audit: no audit — {args.model} did not write the answer "
            f"whole; recorded as {tried}. Do not send this prompt to {args.model} "
            f"again: the next try with the same prompt is refused",
            fix=other_alias_way(args.area, args.mode, args.model, args.protocol)
            + ", or leave the number unreported",
        ) from exc
    except llm_backends.BackendError as exc:
        tried = failed_attempts.write_failed(
            args.area,
            args.mode,
            args.model,
            stamp.sha,
            block_sha,
            args.timeout,
            str(exc),
            " ".join(["labkit-audit", *argv]),
            prompt_sha=prompt_sha,
            cause="unavailable",
        )
        running.end("failed", file=tried.name)
        raise AuditError(
            f"{exc}\nlabkit-audit: no audit — the backend did not answer; recorded "
            f"as {tried}. A full run at high repeat cost may acknowledge it with "
            f"LABKIT_UNFROZEN=1; its number cannot be reported (report-check "
            f"refuses it)",
            fix="run the audit again when the backend answers",
        ) from exc
    except BaseException as exc:
        running.end("none", error=f"{type(exc).__name__}: {exc}")
        raise


def main(argv: list[str]) -> int:
    """Command line of `labkit-audit`: audit one area in one mode, store a
    decision the person gives on one of its findings (`--decide`), or show
    what there is to decide (`--findings`). An area argument that names
    no directory, or several areas, is refused before any step, with exit
    2 and the sentence every command uses (`repo.resolve_area`)."""
    ap = argparse.ArgumentParser(
        prog="labkit-audit",
        description=(__doc__ or "").splitlines()[0],
        epilog=AUDIT_EXIT_CONTRACT,
    )
    ap.add_argument("area")
    ap.add_argument("--mode", choices=MODES)
    ap.add_argument(
        "--decide",
        nargs=2,
        metavar=("N", "STATUS"),
        help="store your decision on finding N of the newest record: STATUS "
        f"({' | '.join(s for s in findings.STATUSES if s != findings.OPEN)}), its reason "
        f"with --why (owed for {', '.join(findings.REASON_OWED)}), or "
        f"{findings.OPEN} to take a decision back (--why owed); no audit runs. "
        "With --report-review REPORT: your decision on claim N of the report "
        "review (--record, else the one review of this state that names a "
        "claim) — false-positive, the counter-evidence with --why (open takes "
        "the decision back; limitation and fixed are refused); a "
        "second reviewer confirms it (--review --record <that review>)",
    )
    ap.add_argument(
        "--why",
        default="",
        metavar="REASON",
        help="with --decide: why — the change for fixed, the limit for limitation, the "
        "counter-evidence (file, line, value) for false-positive, and for open after "
        "a decided status why that decision no longer holds (owed)",
    )
    ap.add_argument(
        "--not-assessable",
        default="",
        metavar="IDS",
        help="with --decide N limitation: the promises this run does not judge, "
        "comma-separated (`quality-check-2`); without it a limit's verdicts "
        "stand, read within it",
    )
    ap.add_argument(
        "--findings",
        action="store_true",
        help="show what there is to decide: every record with an open BLOCKER and "
        "the newest, the evidence problems, and where a BLOCKER or a problem "
        "stands the --decide and handover commands; a failed audit call — a "
        "-failed.toml, or an attempt that ended without a record, with its kept "
        "answer — is named with its error and the handover until a later "
        "completed audit of its mode, protocol and promise block supersedes it, "
        "also after a code change (then it is shown as superseded; a historical "
        "call, of labkit 0.103.0 or earlier, with the audit that supersedes it); "
        "no audit runs; exit 2 on such a call, on evidence that does not read, or "
        "with no record at all",
    )
    ap.add_argument(
        "--review",
        action="store_true",
        help="a second auditor on the decisions of the newest analysis record (or "
        "--record) that owe one — a finding decided `limitation` with effect `stands`, a "
        "BLOCKER decided `false-positive`, a BLOCKER on the Conclusion decided `fixed`, a "
        "finding closed after a review did not uphold a decision on it, a carried finding "
        "closed false-positive: does the reported claim stand? writes "
        "audits/<minute>-review.toml. With --record naming a report review "
        "(audits/report-reviews/<minute>-review.toml): a second reviewer on its "
        "claims decided false-positive — did the first reviewer misread? writes "
        "audits/report-reviews/<minute>-claim-review.toml",
    )
    ap.add_argument(
        "--report-review",
        type=Path,
        metavar="REPORT",
        help="a cold reader on REPORT, which discusses a run of the area (a "
        "discussion block): does it state such a run's numbers as results, or what "
        "the audits contradict? writes audits/report-reviews/<minute>-review.toml, "
        "bound to the inputs it read; report-check holds the report until a review "
        "of its state names no claim, or every claim named is decided "
        "false-positive (with --decide) and upheld by a second reviewer",
    )
    ap.add_argument(
        "--again",
        action="store_true",
        help="with --review or --report-review: draw once more on a state already "
        "reviewed, to see the reviewer's spread; the draw is recorded and counts — "
        "a verdict other than upheld, or a claim, holds the state like any review's "
        "— and it releases nothing: it lifts no hold an earlier review placed, and "
        "its upheld or clean verdict alone releases no decision and no report; "
        "exit: the state's, with or without --again — 1 while a BLOCKER's "
        "decision is not upheld and holds the number, else 0",
    )
    ap.add_argument(
        "--record",
        type=Path,
        help="with --decide, --findings or --review: this record, not the newest",
    )
    ap.add_argument(
        "--run",
        metavar="RUN_ID",
        help="with --mode analysis, before an adoption: audit this run, not the "
        "newest one — a completed run bound to the protocol and no repeat, the "
        "run to adopt next (`labkit-adopt AREA RUN_ID`); refused, with no call, "
        "for a run that cannot answer and once the protocol has adopted another "
        "run",
    )
    ap.add_argument(
        "--protocol",
        type=Path,
        action=GivenOnce,
        help="the protocol, in an area holding several",
    )
    ap.add_argument(
        "--model",
        default=None,
        help=f"models.toml alias (default: `[audit] model` of models.toml, else {DEFAULT_MODEL})",
    )
    ap.add_argument(
        "--timeout",
        type=int,
        default=DEFAULT_TIMEOUT_S,
        help="seconds for the one call",
    )
    ap.add_argument("--out", type=Path, help="also write the report here")
    # before argparse: with two values it would take `--effect` for the
    # reason and refuse "unrecognized arguments: stands", never naming the
    # reason
    shape = decide_shape(argv)
    if shape is not None:
        ap.error(shape)
    args = ap.parse_args(argv)
    _check_args(ap, args)
    # before any step: `--findings` from a subdirectory with the
    # repo-relative path would read "no audit record yet", `--review` end
    # in a traceback
    try:
        args.area = resolve_area("labkit-audit", args.area)
    except console.Refused as exc:
        console.refuse(exc.tool, exc.why)
        return 2
    if args.mode is None:
        return _without_audit(args)
    if args.mode == CLARITY:
        return _clarity(args)
    # before anything of the area is read: the attempt's start states this
    # time, and a run started after it counts as not shown to the audit
    # (`report_exploration.audit_began`)
    reading_began = now_stamp()
    try:
        reading = gather(args.area, args.protocol)
        protocol, code = reading.protocol, reading.code
        for finding in early_for_tier(args.area, protocol, args.mode):
            console.progress("labkit-audit", finding.line)
        bound = bound_prompt(args.mode, args.area, reading, named_run=args.run)
        if args.mode == ANALYSIS:
            _refuse_undecided(args.area, bound, protocol)
        console.progress(
            "labkit-audit",
            f"{args.mode} · {protocol.name} · {len(code)} code file(s) "
            f"in full, {len(bound.indexed)} indexed · "
            f"{args.model} · {len(bound.prompt) // 1000} kB",
        )
        report, running = _answer_or_record(
            args,
            argv,
            bound.prompt,
            bound.stamp,
            bound.state.block_sha,
            protocol,
            reading_began,
        )
    except REFUSAL_ERRORS as exc:
        console.refuse("labkit-audit", str(exc).strip(chr(39)))
        return 2
    try:
        return _record(args, report, running, bound)
    finally:
        if not running.ended:
            running.end("none", error="the command ended before the record")


def _refuse_undecided(area: Path, bound: BoundPrompt, protocol: Path) -> None:
    """Refuse an analysis audit, before the call, while an earlier analysis
    record of the same protocol and another state holds a BLOCKER undecided: the follow-up is
    shown decided BLOCKERs only, so the call would judge none of them and
    leave one more audit owed. Raises AuditError naming each
    with the command that decides it."""
    records = [
        r
        for r in followup.protocol_records(area, bound.protocol_id)
        if r.mode == ANALYSIS
    ]
    open_heads = followup.undecided_earlier(records, lambda r: r.state == bound.state)
    if not open_heads:
        return
    raise AuditError(
        f"{len(open_heads)} BLOCKER(s) of an earlier analysis audit stand "
        f"undecided ({', '.join(m.ref for m in open_heads)}) — a follow-up "
        f"judges decided ones only, so this call would follow nothing up",
        fix="decide each first ("
        + "; ".join(
            f"`{decide_command(area, m.n, 'STATUS', '<why>', m.record.path.name, protocol=protocol)}`"
            for m in open_heads
        )
        + "), then run the audit again",
    )


def _record(
    args: argparse.Namespace,
    report: str,
    running: attempts.Running,
    bound: BoundPrompt,
) -> int:
    """Read REPORT, written to BOUND's prompt, write its record (bound to
    what BOUND shows) and end RUNNING with it; print what the
    person decides. Exit 1 on a blocker or a warning, 0 on none, 2 when the
    report does not read, its FIX lines do not (`audit_reply.parse_fixes`), or a shown
    decision changed while the auditor read it (`audit_prompt.decisions_moved`) — the
    attempt ends without a record, said why and with the way on
    (`_refusal_without_record`)."""
    console.progress("labkit-audit", f"tokens · {llm.last_usage().describe()}")
    try:
        result = parse(report)
        fixes = parse_fixes(report, bound.earlier_repairs)
        moved = decisions_moved(bound.earlier_repairs.entries, args.area)
        if moved:
            raise AuditError(
                f"the decision on {', '.join(moved)} changed while the auditor read "
                f"it — its verdict would judge a decision that no longer stands",
                fix=AUDIT_AGAIN,
            )
    except (AuditError, ValueError) as exc:
        running.end("none", error=str(exc))
        console.refuse("labkit-audit", _refusal_without_record(exc, args, running))
        return 2
    b, w, _ = result["verdict"]
    try:
        recorded = audit_records.write(
            args.area,
            args.mode,
            args.model,
            bound.state.scope_sha,
            bound.state.block_sha,
            result["verdict"],
            result["findings"],
            registration=bound.state.registration,
            protocol_id=bound.protocol_id,
            run_id=bound.state.run_id,
            shown_sha=shown_after(args.area, bound, fixes),
            fix_verdicts=fixes,
            carried=carried_of(bound.earlier_repairs, fixes),
            followup_size=followup_size(bound.earlier_repairs)
            if args.mode == ANALYSIS
            else None,
        )
    # verdict and finding lines disagree, or a finding's field does not read
    except ValueError as exc:
        running.end("none", error=str(exc))
        console.refuse("labkit-audit", _refusal_without_record(exc, args, running))
        return 2
    running.end("record", file=recorded.name)
    # the report only once its record stands: printed before a refused
    # write, it would read as an audit, and the refusal on stderr go unseen
    print(report)
    if args.out:
        args.out.write_text(report, encoding="utf-8")
    _stamp_report(args.area, args.mode, bound.stamp, result["verdict"], recorded)
    # the auditor lists what it read in full; the indexed modules are the
    # caller's to add before the list is held to the stamp (LAB-103 The audit reads by declared scope)
    listed_scope = result["scope"] + [str(p) for p in bound.indexed]
    for gap in scope_mismatch(args.area, listed_scope, bound.stamp.files):
        print(f"scope WARNING: {gap}", file=sys.stderr)
    # last, on stdout after the report: what the person acts on. On stderr
    # it would come out before the buffered report in a pipe, and `| tail`
    # cut it off
    print()
    for line in decision_lines(
        audit_records.read(recorded), args.area, report, args.protocol
    ):
        print(line)
    for line in fix_lines(bound.earlier_repairs.entries, fixes):
        print(line)
    return 1 if b or w or carried_of(bound.earlier_repairs, fixes) else 0


def _refusal_without_record(
    exc: AuditError | ValueError, args: argparse.Namespace, running: attempts.Running
) -> str:
    """The refusal `_record` prints when it writes no record (RUNNING ends
    `none`): EXC's cause and the ways on — the first by the cause, then the
    answer RUNNING kept, then `labkit-audit <area> --findings`, which names
    the call and offers the handover. The first way by the cause: an
    AuditError's own fix (each raised in `_record` carries one); for an
    area record that does not read (FindingsError, from `audit_prompt.decisions_moved`)
    `audit_records.record_way`, which names `--findings` itself; for any other
    ValueError — the answer's lines, refused by `audit_records.write`: the
    verdict count, a finding's field — ANSWER_AGAIN. ARGS gives the area
    and the protocol the command was run with."""
    answer = args.area / audit_files.DIR / running.answer
    kept = f"the answer is kept in {shown(answer, Path.cwd())}"
    listing = (
        f"`{audit_command(args.area, '--findings', protocol=args.protocol)}` "
        "names this call and offers the handover"
    )
    if isinstance(exc, AuditError):
        ways = [exc.fix, kept, listing] if exc.fix else [kept, listing]
        return with_way_out(exc.why, "; ".join(ways))
    if isinstance(exc, findings.FindingsError):
        return with_way_out(
            str(exc), f"{audit_records.record_way(args.area, args.protocol)}; {kept}"
        )
    return with_way_out(str(exc), f"{ANSWER_AGAIN}; {kept}; {listing}")


def fix_lines(
    earlier: list[followup.Member], fixes: list[findings.FixVerdict]
) -> list[str]:
    """One line per earlier decided BLOCKER the audit was shown: its
    verdict, or that it has none and its follow-up stays unchecked."""
    given = {v.ref: v for v in fixes}
    out = []
    for e in earlier:
        v = given.get(e.ref)
        out.append(
            f"  fix {e.ref}: {v.verdict} — {v.why}"
            if v
            else f"  fix {e.ref}: no verdict — its follow-up stays unchecked"
        )
    return out


def _stamp_report(
    area: Path, mode: str, stamp: Stamp, verdict: tuple[int, int, int], recorded: Path
) -> None:
    """What the person copies and watches, on stderr after the report: the
    stamp's facts, counted from the record written (RECORDED); in mode
    preflight the head field that names the record
    (`preflight_audit = "<record>"`, once every finding is decided); and a
    NOTE when the code changed while the auditor read it."""
    grades = [f.grade for f in audit_records.read(recorded).findings]
    print(f"\nstamp: {stamp_facts(stamp, grades, verdict[2])}", file=sys.stderr)
    if mode == PREFLIGHT_AUDIT:
        print(
            f"freeze: once every finding is decided, "
            f"`{freeze_command(None, recorded.name)}` names this record in the head and sets "
            f"frozen = true (LAB-015 Preflight audit before freezing)",
            file=sys.stderr,
        )
    now = area_stamp(area)[0]
    if now != stamp.sha:
        print(
            f"stamp NOTE: the code changed while the auditor read it — it saw scope "
            f"sha {stamp.sha}, the code now stamps {now}; the record names {stamp.sha}, "
            f"and the change owes its own audit{validation_note(area)}",
            file=sys.stderr,
        )


def _check_args(ap: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    """Exactly one of --mode (audit), --decide (store a decision), --findings
    (show what there is to decide), --review (a second auditor on the
    decisions) and --report-review (a cold reader on a report) — but
    --decide with --report-review is one step, the decision on a report
    review's claim; --record never with --mode or with --report-review
    alone; --run only with --mode analysis; --not-assessable and --again
    never with a claim's decision; an
    unset --model becomes the
    lab's `[audit] model` (`llm.audit_alias`), else DEFAULT_MODEL. A usage
    error, an `[audit]` that does not read included, exits 2 through
    argparse."""
    if args.model is None:
        try:
            args.model = llm.audit_alias(DEFAULT_MODEL)
        except FileNotFoundError:
            args.model = DEFAULT_MODEL  # no models.toml: the call itself says so
        except ValueError as exc:
            ap.error(str(exc))
    claim_decision = args.decide is not None and args.report_review is not None
    chosen = [
        args.mode is not None,
        args.decide is not None and not claim_decision,
        args.findings,
        args.review,
        args.report_review is not None,
    ]
    if sum(chosen) != 1:
        ap.error(
            "give --mode to audit, --decide N STATUS --why REASON to decide, --findings "
            "to show what there is to decide, --review to review the decisions, or "
            "--report-review REPORT to read a finished report — one of them "
            "(--report-review REPORT with --decide decides a claim of its review)"
        )
    if args.record is not None and (
        args.mode is not None or (args.report_review is not None and not claim_decision)
    ):
        ap.error("--record goes with --decide, --findings or --review")
    if args.run is not None and args.mode != ANALYSIS:
        ap.error("--run goes with --mode analysis")
    if claim_decision and (args.not_assessable or args.again):
        ap.error(
            "a claim's decision takes --why and --record: --not-assessable belongs "
            "to a finding's limitation, --again to a review"
        )
    if (args.why or args.not_assessable) and args.decide is None:
        ap.error("--why and --not-assessable go with --decide")
    if args.again and not (args.review or args.report_review is not None):
        ap.error("--again goes with --review or --report-review")


def _without_audit(args: argparse.Namespace) -> int:
    """`--decide`, `--findings`, `--review` or `--report-review`: the calls
    that run no audit of the area (the reviews are one model call each: on a
    record's decisions, `decision_review.review`; on a finished report,
    `report_review.review_report`; on the decided claims of a report
    review, when `--record` names one, `claim_review.review_claims`).
    `--report-review` with `--decide` stores the decision on a claim
    (`claim_review.decide_claim`)."""
    from labkit.gates import claim_review

    if args.report_review is not None and args.decide is not None:
        return claim_review.decide_claim(
            args.area,
            args.report_review,
            args.decide,
            args.why,
            args.record,
            args.protocol,
        )
    report_review_path = claim_review.report_review_named(args.area, args.record)
    if args.review and report_review_path is not None:
        return claim_review.review_claims(
            args.area,
            args.protocol,
            report_review_path,
            args.model,
            args.timeout,
            args.out,
            again=args.again,
        )
    if args.report_review is not None:
        from labkit.gates.report_review import review_report

        return review_report(
            args.area,
            args.report_review,
            args.protocol,
            args.model,
            args.timeout,
            args.out,
            again=args.again,
        )
    if args.review:
        from labkit.gates.decision_review import review

        return review(
            args.area,
            args.protocol,
            args.record,
            args.model,
            args.timeout,
            args.out,
            again=args.again,
        )
    if args.decide is not None:
        return decide(
            args.area,
            args.decide,
            args.why,
            args.record,
            args.not_assessable,
            args.protocol,
        )
    return show_findings(args.area, args.record, args.protocol)


def _clarity(args: argparse.Namespace) -> int:
    """The clarity reading: README, protocol, measure script → findings to
    read. Exit 1 on any finding, 0 on none, 2 on no reading; no stamp, no
    scope — static evidence, not a gate."""
    try:
        protocol, files = gather_clarity(args.area, args.protocol)
        prompt = render(
            CLARITY,
            args.area,
            protocol,
            files,
            None,
            source=Source(
                protocol.read_text(encoding="utf-8"),
                lambda p: p.read_text(encoding="utf-8"),
            ),
        )
        console.progress(
            "labkit-audit",
            f"clarity · {protocol.name} · README + {files[1].name} · "
            f"{args.model} · {len(prompt) // 1000} kB",
        )
        report = llm.complete(
            args.model,
            prompt,
            timeout=args.timeout,
            max_tokens=report_room(args.model),
        )
        console.progress("labkit-audit", f"tokens · {llm.last_usage().describe()}")
        result = parse_clarity(report)
    except (
        AuditError,
        llm_backends.BackendError,
        llm_backends.PromptTruncated,
        KeyError,
    ) as exc:
        # KeyError: llm.resolve on an alias models.toml does not know
        console.refuse("labkit-audit", str(exc).strip(chr(39)))
        return 2
    print(report)
    if args.out:
        args.out.write_text(report, encoding="utf-8")
    n, m = result["findings"], result["wrong"]
    print(
        f"\nclarity: {n} finding(s), {m} would be answered wrong — a reading, "
        f"not a gate; fix what a newcomer would get wrong before freezing",
        file=sys.stderr,
    )
    return 1 if n else 0


def cli() -> None:
    """Entry point for the installed `labkit-audit` command."""
    console.exit_with(main)


if __name__ == "__main__":
    cli()
