"""report_review_inputs — what a report review reads and how its record
names report and protocol, without a model call: the reviewer's prompt is
rendered from `review_pieces`, the record's fingerprint is taken over it,
and report-check takes it again to tell whether a review saw the state it
holds. Model-free, so the release gate reads it without loading a model
backend.
"""

from __future__ import annotations

from collections.abc import Sequence

from pathlib import Path

from labkit.formats import evidence
from labkit.checks.audit_binding import AuditError
from labkit.formats.area_state import AreaState
from labkit.formats.repo import path_kind
from labkit.formats.runs import RunDir, metrics_text
from labkit.checks.report_blocks import (
    Discussion,
    block_protocol,
    blocks,
    cited_run_ids,
    discuss_command,
    through_blocks,
)
from labkit.formats import protocol_block
from labkit.formats import findings
from labkit.formats import failed_attempts
from labkit.formats.repo import layout_root, shown
from labkit.formats.runs import (
    MEASUREMENT,
    ArtefactError,
    RunConfigError,
    MetricsError,
    RunConfig,
    as_stored,
    metrics_path,
    read_data,
    read_metrics,
    read_run_config,
    run_path,
    run_state,
)


def review_keys(area: Path, report: Path, protocol: Path) -> tuple[str, str]:
    """(report, protocol) as a review record names them: relative to the
    repo AREA lies in (`layout_root`)."""
    root = layout_root(area)
    return shown(report, root), shown(protocol, root)


def numbered(text: str) -> str:
    """TEXT with each line as `<line>: <text>` — the numbers a claim cites."""
    return "\n".join(f"{n}: {line}" for n, line in enumerate(text.split("\n"), 1))


def audits_text(area: Path, held: evidence.AreaEvidence) -> str:
    """Every audit record of AREA (HELD, its evidence read once) with its
    findings and decisions, then every failed attempt with the backend's
    words — what the reviewer holds the report's statements against.
    Raises FindingsError on a record nobody can read."""
    for why in held.unreadable:
        raise findings.FindingsError(why)
    blocks: list[str] = []
    for r in held.records:
        lines = [f"{r.path.name} · {r.mode} · run {r.run_id or 'none'}"]
        for n, f in enumerate(r.findings, 1):
            lines.append(f"  #{n} · {f.grade} · {f.text}")
            lines.append(
                f"     status: {f.status}"
                + (f" · effect: {f.effect}" if f.effect else "")
            )
            if f.reason:
                lines.append(f"     reason: {f.reason}")
        if not r.findings:
            lines.append("  no findings")
        blocks.append("\n".join(lines))
    for f in failed_attempts.failed_attempts(area):
        blocks.append(
            f"{f.path.name} · {f.mode} · FAILED ({f.cause}) · {f.model}\n"
            f"  error: {f.error}"
        )
    return "\n\n".join(blocks) or "no audit records and no failed attempts"


def review_pieces(
    area: Path,
    report: Path,
    text: str,
    protocol: Path,
    protocol_text: str,
    discussed: list[Discussion],
    state: AreaState,
    held: evidence.AreaEvidence,
) -> list[tuple[str, str]]:
    """The (label, text) the reviewer reads of REPORT (its TEXT) under
    PROTOCOL (its PROTOCOL_TEXT) in AREA, in order: the report numbered,
    the run the protocol has adopted (or none), its DISCUSSED blocks (or
    none), where the report shows them the other protocols' result blocks,
    this protocol's reported-through block and the adopted run's sources,
    the protocol, the `metrics.json` of every run of AREA the
    review concerns — the adopted one, each discussed one, each one the
    report cites — labelled with what it is (STATE, the area's state as
    the caller built it once), every run of AREA in one line
    each (`runs_text`), the audits (`audits_text`).
    The one home of what a review saw: the prompt is rendered from it,
    the record's fingerprint is taken over it, and the gate takes it again
    to tell whether a review saw the state it holds; HELD is the area's
    audit evidence (`audits_text`). Raises AuditError when a discussed run
    is not among STATE's runs (the index's at the commit); FindingsError on an
    unreadable audit file; BlockError on a head that does not read."""
    repo = layout_root(area)
    adopted = protocol_block.declared_run(protocol_text)
    pieces: list[tuple[str, str]] = [
        (f"REPORT {shown(report, repo)}", numbered(text)),
        (
            "ADOPTED",
            f"run {adopted} — the protocol's adopted result"
            if adopted is not None
            else "none — the protocol has adopted no result",
        ),
        (
            "DISCUSSED",
            "\n".join(
                f"line {d.first}: run {d.run_id} — why: {d.why}" for d in discussed
            )
            or "none — the report discusses no run",
        ),
    ]
    # only when the report shows a block of another protocol file: a report
    # without one keeps the inputs, and the review fingerprint, it had
    others = other_results_text(report, text, protocol)
    if others is not None:
        pieces.append(("OTHER PROTOCOLS' RESULTS", others))
    # likewise only for a report saying this protocol's runs are reported
    # through another protocol's analysis
    through = reported_through_text(report, text, protocol)
    if through is not None:
        pieces.append(("REPORTED THROUGH", through))
    # likewise only for an adopted run that computes from other runs
    drawn = sources_text(area, adopted) if adopted is not None else None
    if drawn is not None:
        pieces.append(("SOURCES OF THE ADOPTED RUN", drawn))
    pieces.append((f"FILE: {shown(protocol, repo)}", protocol_text))
    present = {rd.dir.name for rd in state.runs}
    for d in discussed:
        run_dir = run_path(area, d.run_id)
        if d.run_id not in present:
            raise AuditError(
                f"{report.name} discusses run {d.run_id}, and there is no "
                f"{run_dir.relative_to(area)}/ in {shown(area, repo)}",
                fix="discuss a run the area holds: "
                f"`{discuss_command('<PROTOCOL>', '<run>', '<FILE>', '…')}` writes the block again",
            )
    said = {d.run_id for d in discussed}
    runs = [adopted] if adopted is not None else []
    runs += [d.run_id for d in discussed]
    runs += [r for _, r in cited_run_ids(text) if r in present]
    for run_id in dict.fromkeys(runs):
        what = (
            "adopted"
            if run_id == adopted
            else "discussed"
            if run_id in said
            else "cited, not adopted"
        )
        run_dir = run_path(area, run_id)
        metrics = metrics_path(run_dir)
        shown_metrics = metrics_text(run_dir) if run_id in present else None
        pieces.append(
            (
                f"FILE: {shown(metrics, repo)} ({what})",
                shown_metrics
                if shown_metrics is not None
                else "no metrics.json in this run"
                if run_id in present
                else f"no {run_dir.relative_to(area)}/ — the run's directory is gone",
            )
        )
    cited = {r for _, r in cited_run_ids(text)}
    pieces.append(
        (
            "RUNS",
            runs_text(
                state.runs, protocol_block.id_of(protocol_text), adopted, said, cited
            ),
        )
    )
    pieces.append(("AUDITS", audits_text(area, held)))
    return pieces


def other_results_text(report: Path, text: str, protocol: Path) -> str | None:
    """The result blocks of REPORT (its TEXT) whose protocol path, resolved
    against the report's directory (`block_protocol`), is not PROTOCOL's —
    another protocol file, in this area or another —, one line each — where they stand, the protocol
    (relative to REPO) and the run it shows —, or None when there is none.
    A report one protocol hands over and its successor adopts in carries
    the successor's number: its reviewer is told whose result that is.
    Whether the block agrees with that protocol's adoption is not checked
    here; report-check holds every result block to its own protocol
    (`report_blocks.block_gaps`). None keeps
    the inputs, and so the fingerprint, of a report without such a block."""
    own = protocol.resolve()
    lines = [
        f"lines {b.first}–{b.last}: {b.protocol}, "
        f"run {b.run_id} — a block protocol-fill writes for that protocol "
        "file; not a result of the protocol under review"
        for b in blocks(text)
        if block_protocol(report, b) != own
    ]
    return "\n".join(lines) or None


def reported_through_text(report: Path, text: str, protocol: Path) -> str | None:
    """The reported-through blocks of REPORT (its TEXT) that belong to
    PROTOCOL (the block's path resolved against the report's directory),
    one line each — where it stands, the runs it names as inputs, the
    analysis run and the protocol that adopted it, and what that means for
    the review: the protocol under review reports no result of its own —,
    or None when there is none. Whether the block is true is not checked
    here; report-check holds it to the analysis run's record and adoption
    (`report_hold.through_gaps`). None keeps the inputs, and so the
    fingerprint, of a report without such a block. Raises
    `report_blocks.ReportBlockError` on a block that does not read."""
    own = protocol.resolve()
    lines = [
        f"lines {b.first}–{b.last}: {', '.join(b.sources)} of the protocol under "
        f"review — inputs of run {b.run_id}, which {b.through} adopted as its "
        "result; report-check holds that statement. The protocol under review "
        "reports no result of its own: the block shows no number, and a line "
        "that presents one of these runs' numbers or a verdict on its criterion "
        "as what the experiment found is a result"
        for b in through_blocks(text)
        if (report.parent / b.protocol).resolve() == own
    ]
    return "\n".join(lines) or None


def sources_text(area: Path, adopted: str) -> str | None:
    """The origin runs of ADOPTED's inputs (`runs.read_data`), one line
    each — the run, the protocol it was bound to, and its role: an input
    of the adopted number, as the result's source line shows it
    (`result_render.source_phrases`), not a result of the protocol under
    review and none of its own here —, or None when the run draws on no
    other run, its directory is gone, or its record does not read (the
    record checks name that). None keeps the inputs, and so the
    fingerprint, of a report on a run without sources. An origin run
    whose own record is gone or does not read is named as such."""
    run_dir = run_path(area, adopted)
    try:
        entries = read_data(run_dir) or []
    except (ArtefactError, RunConfigError):
        return None
    origins = dict.fromkeys(e.origin_run for e in entries if e.origin_run is not None)
    lines: list[str] = []
    for run_id in origins:
        try:
            cfg = read_run_config(run_path(area, run_id))
        except RunConfigError:
            cfg = None
        bound = (
            f"protocol {cfg.protocol.id}"
            if cfg is not None and cfg.protocol.id is not None
            else "no protocol"
            if cfg is not None
            else "its record does not read"
        )
        lines.append(
            f"run {run_id} ({bound}) — an input of adopted run {adopted}, as "
            f"its result's source line shows it; not a result of the protocol "
            f"under review, and no result of its own here: only its own "
            f"protocol's result block in the report presents one"
        )
    return "\n".join(lines) or None


#: how a setting a measurement's config lacks is shown and compared — not
#: `null`: a key left out and one set to null can mean different things
ABSENT = "absent"


def runs_text(
    dirs: Sequence[RunDir],
    pid: str | None,
    adopted: str | None,
    discussed: set[str],
    cited: set[str],
) -> str:
    """Every run of DIRS (the area's runs as the state holds them), oldest
    first, one line each: its
    state, kind, the protocol it was bound to (PID: this one), what the
    report makes of it (ADOPTED, DISCUSSED, CITED, or nothing), its commit
    and script, a repeat's or a derived run's parent, for a measurement the
    settings that vary across the measurements bound to PID, and its
    scalar metrics. The history
    a statement about "the" measurement is held against: a search the
    report does not name shows as runs of one protocol under varying
    settings, which a review that sees the adopted run alone lets pass. An
    unreadable run is a line saying so, never left out."""
    bound = [
        rd.config.config
        for rd in dirs
        if rd.config
        and rd.config.protocol.id == pid
        and rd.config.run_kind == MEASUREMENT
    ]
    varying = sorted(
        k
        for k in {k for c in bound for k in c}
        if len({as_stored(c[k]) if k in c else ABSENT for c in bound}) > 1
    )
    lines: list[str] = []
    for rd in dirs:
        if rd.error is not None:
            lines.append(f"{rd.dir.name} · unreadable · {rd.error}")
        elif rd.config is not None:
            role = (
                "adopted"
                if rd.dir.name == adopted
                else "discussed"
                if rd.dir.name in discussed
                else "cited"
                if rd.dir.name in cited
                else "not in the report"
            )
            lines.append(_run_line(rd.dir, rd.config, pid, role, varying))
    return "\n".join(lines) or "no runs"


def _run_line(
    run_dir: Path, cfg: RunConfig, pid: str | None, role: str, varying: list[str]
) -> str:
    bound = cfg.protocol.id
    parts = [
        run_dir.name,
        run_state(run_dir, alive=False),
        cfg.run_kind,
        "this protocol"
        if bound == pid
        else f"bound to {bound}"
        if bound
        else "unbound",
        role,
        f"git {cfg.git}",
        cfg.script,
    ]
    if cfg.repeat_of is not None:
        parts.append(f"repeat of {cfg.repeat_of}")
    if cfg.derived_from is not None:
        parts.append(f"derived from {cfg.derived_from}")
    if cfg.run_kind == MEASUREMENT:
        settings = ", ".join(
            f"{k}={as_stored(cfg.config[k]) if k in cfg.config else ABSENT}"
            for k in varying
        )
        parts.append(
            f"settings varying across this protocol's measurements: {settings or 'none'}"
        )
    parts.append(_scalars(metrics_path(run_dir)))
    return " · ".join(parts)


def _scalars(metrics: Path) -> str:
    """The scalar entries of METRICS as `k=v` (`as_stored`), or why there
    are none."""
    if path_kind(metrics) != "file":
        return "no metrics.json"
    try:
        values = read_metrics(metrics)
    except MetricsError as exc:
        return f"metrics unreadable ({exc})"
    shown_values = ", ".join(
        f"{k}={as_stored(v)}"
        for k, v in values.items()
        if isinstance(v, (int, float, str))
    )
    return f"metrics: {shown_values or 'no scalar'}"
