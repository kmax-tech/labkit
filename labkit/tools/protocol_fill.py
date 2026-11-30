"""protocol-fill — fill protocol fields, adopt a run or render recorded results.

Filling protocol fields by full-text replacement fails in rounds: the quoted
placeholder block rarely matches exactly. The template stamps
every field as `- **Label †:** <placeholder>`, so the LABEL is the stable
handle; this tool matches it, replaces the `<...>` value (multi-line
placeholders included) and leaves everything else byte-identical. The text
edits stand in `protocol_edit`, the writers of the result section in
`protocol_result`; this module reads and writes the files and holds the
command line.

    protocol-fill PROTOCOL-x.md --list
    protocol-fill PROTOCOL-x.md "Meaning of the gold label=positive = ..."   the form AGENTS.md shows; several fields in one call
    protocol-fill PROTOCOL-x.md "Meaning of the gold label" "positive = ..."   the same, one field
    protocol-fill PROTOCOL-x.md --line 27 Question "does Y move X?"
    protocol-fill PROTOCOL-x.md "criterion-1 sentence=<the promise>"   a [[promise]]'s sentence, as a TOML string
    protocol-fill PROTOCOL-x.md "Quality check=<what must hold>"   written below the Intent's fields
                                               where the stamp carries none (a computation), once
                                               the head declares a quality check; its ids go before
                                               a value that names none of them (`protocol_edit.fill`)
    protocol-fill PROTOCOL-x.md type=exploratory repeat_cost=low kind=fit "model alias=haiku"   the TOML head's stamped placeholders
    protocol-fill PROTOCOL-x.md kept.key=HRV_MeanNN kept.unit=ms   a computation's [kept]: its kept number's key and unit
    protocol-fill PROTOCOL-x.md report=REPORT.md   the head's [protocol] report, before the first measurement
                                               only (another file: --force); after it the
                                               registered report is bound
    protocol-fill PROTOCOL-x.md --prompts      under the Prompt field, one block per `PROMPT` /
                                               `PROMPT_<VARIANT>` constant of the scripts
    protocol-fill PROTOCOL-x.md --prompts --prompt-file generate=prompts/generate.txt
                                               … and a template file under the name its pipeline registers
    protocol-fill PROTOCOL-x.md --render       the result section written again from its sources:
                                               Recorded results, Limitation lines (stray ones dropped), Prompt block
    protocol-fill PROTOCOL-x.md --into REPORT.md  the declared result as a generated block in a
                                               report outside the protocol (replaced in place,
                                               or appended); report-check holds the block to
                                               the protocol's rendering
    protocol-fill PROTOCOL-x.md --discuss RUN_ID --why "…" --into REPORT.md
                                               a run the report looks at without
                                               reporting it, as a discussion block
                                               (head: protocol, run, why; its line
                                               written from them)
    protocol-fill PROTOCOL-x.md --reported-through RUN_ID --into REPORT.md
                                               a measurement protocol whose runs are
                                               inputs of the analysis run RUN_ID another
                                               protocol of the area adopted: the block
                                               saying so, no number and no verdict
                                               (`report_blocks.with_through`)
    protocol-fill PROTOCOL-x.md --handover --why "…" --tried "…" --into REPORT.md
                                               the protocol's end without a result:
                                               `[result]` withdrawn, a handover record
                                               under audits/handovers/, its handover
                                               block in the report (`handovers`)
    protocol-fill PROTOCOL-x.md --freeze [RECORD]   the freeze, and its one writer: `frozen = true`
                                               and `preflight_audit` naming the decided
                                               record (default: the area's newest
                                               preflight record), refused while the
                                               freeze gate's checks do not pass
    protocol-fill PROTOCOL-x.md --withdraw --why "…" [--into REPORT.md]
                                               the declaration withdrawn: `[result]`
                                               gone, Recorded results and Limitation lines
                                               reset, the run's Runs entry marked
                                               `withdrawn <date>: <why>`, its result
                                               blocks in REPORT withdrawn; audit
                                               records and findings untouched, no
                                               result released
    protocol-fill PROTOCOL-x.md --data-counts [RUN_ID]
                                               the counts a preparation run recorded
                                               (the newest by default) as the
                                               generated end of Data / scope —
                                               the files it read, its items:
                                               labelled, unlabelled, per gold value
    protocol-fill PROTOCOL-x.md --from-run [RUN_ID]   adopt the run as the result: `[result] run`
                                               in the TOML head (the declaration), Recorded results and
                                               Runs lines from its metrics.json (by default the
                                               protocol's answering run, the one every gate
                                               holds it to), written only when report-check
                                               passes on them; the Summary's Conclusion — the
                                               question's answer in two sentences, within the
                                               Limitations — stays yours
    protocol-fill PROTOCOL-x.md --builds-on RUN_ID --step-id STEP --occasion OCCASION --why "…"
                                               the step the next runs make: `[builds_on]`
                                               naming RUN_ID as its basis and every change
                                               of the registration against RUN_ID's own
                                               text, computed (`protocol_step`); an
                                               earlier step replaced
    protocol-fill PROTOCOL-x.md --explored-in EXPLORATION_PROTOCOL
                                               a confirmation's link to its exploration:
                                               `[explored_in]` naming the exploratory
                                               protocol's id and the run it has adopted
                                               (`protocol_exploration`); an earlier link replaced

    protocol-fill PROTOCOL-x.md --evidence-file PATH [--replace-evidence-file]
                                               a data, output, prompt template or
                                               configuration file the audit reads
                                               in full: `[[evidence_file]]` with its
                                               path (relative to the protocol) and
                                               its sha256, computed; checked as the
                                               audit checks it (`protocol_evidence`);
                                               a path declared with another sha256
                                               only with --replace-evidence-file

A field that is already filled is refused without --force — overwriting an
answer silently is how two truths happen.

`--from-run` is the write-back LAB-041 Generate numbers, don't retype them
asks for: a number typed by hand into the protocol's lines is one `--check`
can fail on. The lines carry every metric key and value as the run recorded them, and the
run_id — exactly what `--check` (`recheck.cited`) holds the protocol to. Labels are matched with the †
marker and case ignored; an ambiguous label (same label in Summary and a
section) is refused with the line numbers, disambiguate with --line.

`--from-run` is also the one path by which a number becomes the result
(`adopt`): `[result].run` in the TOML head declares it reported, and
the declaration is not what makes it sound — the checks are. So the lines
are written, `report-check` runs on the written protocol (finalize clean, a
full run — no probe, no acknowledged run — a decided analysis audit of code,
promises and that run, `02_analyze.py --check` holding the written numbers;
frozen at high repeat cost), and a blocker puts the file back as it was. A
result adopted this way has passed every check labkit prescribes; the stop
hook and the pre-commit (`report-check --if-reported`) hold a hand-written or
later-changed answer to the same. A provisional number stays a sketch in
`runs/` and `output/`, never in Recorded results.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from collections.abc import Callable

from labkit.formats.area_state import state_of
from labkit.formats import area_state
from labkit.formats.repo import pending_adoption
from labkit.formats import evidence
from labkit.gates import registered_report
from labkit.formats import (
    attempts,
    audit_gaps,
    console,
    files,
    findings,
    audit_records,
    handovers,
    promises,
    protocol_block,
    runs,
)
from labkit.formats.standard_contract import ANALYSIS_AUDIT, PREFLIGHT_AUDIT
from labkit.checks.result_render import rendering
from labkit.formats.gate import with_way_out
from labkit.formats.repo import GitError, git_root, layout_root, shown, state_text
from labkit.formats.commands import (
    adopt_command,
    audit_command,
    contract_command,
    measure_command,
)
from labkit.checks import data_counts, recheck, report_blocks
from labkit.checks.run_code_check import code_since_run
from labkit.gates import report_check, report_hold
from labkit.gates.next_step import fill_line
from labkit.checks.prompt_check import prompt_constants, unreadable_prompt_constants
from labkit.formats.protocol_check import (
    adoption_owes,
    fields,
    not_owed,
    placeholder_fields,
)
from labkit.formats.protocol_fields import field_name
from labkit.checks.audit_binding import AuditError
from labkit.tools import protocol_evidence, protocol_exploration, protocol_step
from labkit.tools.protocol_edit import (
    HEAD_HINTS,
    as_filled,
    assignments_of,
    fill,
    fill_many,
    head_open,
    is_report_label,
    open_sentences,
    set_freeze,
)
from labkit.tools.protocol_result import (
    WRITTEN_AFTER_RUN,
    WRITTEN_BY_RUN,
    declared_run_dir,
    fill_prompts,
    from_run,
    render_result,
    withdraw,
    without_result,
)


def adopt(protocol: Path, before: str, after: str) -> int:
    """Adopt the result AFTER writes into PROTOCOL: write it, run report-check
    on the written protocol, and on a blocker put BEFORE back and return 1.
    The one path by which a number becomes the result: whatever stands in
    Recorded results through here has passed every check (the write-back is the
    declaration, the check is what makes it hold; a declaration the check
    refuses is no weaker kind of result, it is none). The gates at the stop
    and the commit (`report-check --if-reported`) hold the same line to a
    hand-written or later-changed answer. A check that ends in an exception
    puts BEFORE back too and re-raises, so no unchecked declaration stays.
    Both writes
    go whole or not at all (`files.write_atomic`): a reader, or the next
    check, sees the protocol as it was or as proposed, never half of
    either; the check is told it holds the proposal (`area_state.PROPOSED`).
    BEFORE is kept beside the protocol (`repo.pending_adoption`)
    until the check passed or BEFORE is back: a kill during the check skips
    both restores, and the file left behind is what report-check refuses on
    and the next adoption restores from (`restore_cut_adoption`)."""
    pending = pending_adoption(protocol)
    files.write_atomic(pending, before)
    files.write_atomic(protocol, after)
    try:
        rc = report_check.protocol_verdict(
            protocol.parent, protocol, file_state=area_state.PROPOSED, text=after
        ).exit
    except BaseException:
        files.write_atomic(protocol, before)
        pending.unlink(missing_ok=True)
        raise
    if rc == 0:
        pending.unlink()
        return 0
    files.write_atomic(protocol, before)
    pending.unlink()
    # the discussion owes a report review, which `attempts.begin` refuses
    # while the area's evidence is gone
    lost = report_hold.lost_evidence(
        protocol, evidence.read_evidence(protocol.parent, staged=False)
    )
    mention = (
        f"a report cannot discuss this run now — {lost.fix}"
        if lost is not None
        else f"a report that mentions this run without adopting it discusses it "
        f"— `{report_blocks.discuss_command(shown(protocol, Path.cwd()), '<run_id>', '<REPORT>')}` "
        f"— and leaves the question open; the run's numbers are not the result"
    )
    print(
        f"protocol-fill: not adopted — report-check refuses the written result "
        f"(above); {protocol.name} is as it was. Pass the checks first, or leave "
        f"the number a sketch in runs/ (an exploration reports no result). A "
        f"refusal is a finding to report, not an obstacle to route around: "
        f"{mention}."
    )
    return 1


def restore_cut_adoption(protocol: Path) -> str | None:
    """PROTOCOL as it stood before an adoption cut off during its check —
    written back, the kept copy removed, and the text returned; None when no
    adoption was cut off (`repo.pending_adoption`)."""
    pending = pending_adoption(protocol)
    if not pending.is_file():
        return None
    before = pending.read_text(encoding="utf-8")
    files.write_atomic(protocol, before)
    pending.unlink()
    print(
        f"protocol-fill: an earlier adoption of {protocol.name} was cut off during "
        f"its check; its unchecked proposal is withdrawn and the protocol is as it "
        f"was before it"
    )
    return before


def _write_back(args: argparse.Namespace, text: str) -> int:
    """`--from-run`: the number from the run's metrics.json into the protocol,
    adopted as the result only when report-check passes on it (`adopt`)."""
    protocol = args.protocol.resolve()
    restored = restore_cut_adoption(protocol)
    if restored is not None:
        text = restored
    # asked before this adoption's first write, so its refusal leaves the
    # protocol as it was (the one write above puts back an earlier adoption
    # cut off during its check) — the answer labkit-next names before it
    absent, holes = adoption_owes(text)
    if absent or holes:
        # an absent field is a line to write, not one protocol-fill fills
        fill = fill_line(protocol, (absent + holes)[0], absent=bool(absent))
        console.refuse(
            "protocol-fill",
            with_way_out(
                f"not adopted — the adoption owes {', '.join(absent + holes)}, "
                f"still open; {protocol.name} is as it was",
                (f"{fill}; " if fill else "")
                + f"`{contract_command(protocol)}` names what the adoption "
                "owes; then adopt again",
            ),
        )
        return 2
    try:
        new, filled, run_id = from_run(
            text,
            protocol.parent,
            None if args.from_run == "newest" else args.from_run,
            force=args.force,
        )
    except ValueError as exc:
        console.refuse("protocol-fill", str(exc))
        return 2
    print(
        f"filled from run {run_id}: {', '.join(filled) or 'nothing (all written already)'}"
        f" — adopting as the result:"
    )
    rc = adopt(protocol, text, new)
    if rc == 0:
        _name_yours(
            new, protocol.parent, recheck.chosen_run(protocol.parent, new, run_id)
        )
    return rc


def _name_yours(text: str, area: Path, run: Path) -> None:
    """After an adopted write-back: the after-run fields still open, which
    the author writes (Conclusion: the question's answer in two sentences within
    the Limitations; Raw output from the rows), and the run's output files —
    named now, so the author writes them before the commit, not in a second
    round. A field
    this protocol does not owe (`not_owed`: Raw output without a model) is
    not named."""
    spared = not_owed(text)
    open_ = [
        (n, label)
        for n, label in placeholder_fields(text)
        if label in WRITTEN_AFTER_RUN and label not in spared
    ]
    if not open_:
        return
    outputs = runs.read_outputs(run) or []
    where = ", ".join(shown(o.path, area) for o in outputs) or f"{shown(run, area)}/"
    print(f"still yours, after the run (its rows: {where}):")
    for n, label in open_:
        print(f"{n:4d}  {label}")


def _list_open(text: str) -> int:
    """`--list`: every open field, the TOML head's placeholders (`protocol_block.FILLABLE_HEAD_KEYS`)
    and open promise sentences first; then, each under its own line, the fields `--from-run`
    writes and the after-run fields the author writes. Listed among the rest
    they read as owed before the run, and a "pending run" written into one
    makes the write after the run refused without --force."""
    sentences: list[tuple[int | None, str]] = [
        (n, f"{label}  (TOML head: this promise in one sentence)")
        for n, label in open_sentences(text)
    ]
    head: list[tuple[int | None, str]] = [
        (
            n,
            f"{label}  (TOML head: "
            f"{' | '.join(choices) if choices else HEAD_HINTS[label]})",
        )
        for label, (key, choices) in protocol_block.FILLABLE_HEAD_KEYS.items()
        if (n := head_open(text, key)) is not None
    ]
    spared = not_owed(text)
    holes = (
        head
        + sentences
        + [(n, label) for n, label in placeholder_fields(text) if label not in spared]
    )
    spare = [(n, label) for n, label in placeholder_fields(text) if label in spared]
    if not holes:
        print("no placeholder fields left")
    after = WRITTEN_BY_RUN + WRITTEN_AFTER_RUN
    groups = (
        (None, [(n, label) for n, label in holes if label not in after]),
        (
            "after the run — `protocol-fill <PROTOCOL> --from-run` writes these; leave them:",
            [(n, label) for n, label in holes if label in WRITTEN_BY_RUN],
        ),
        (
            "after the run — yours, once its rows exist (`--from-run` names them); leave them now:",
            [(n, label) for n, label in holes if label in WRITTEN_AFTER_RUN],
        ),
        (
            "not owed by this protocol (its kind and model) — leave or delete them:",
            spare,
        ),
    )
    for title, group in groups:
        if title is not None and group:
            print(title)
        for n, label in group:
            # a sentence the table walk cannot place is named all the same
            print(f"{n:4d}  {label}" if n is not None else f"   ?  {label}")
    return 0


def prompt_files(specs: list[str]) -> dict[str, str]:
    """`--prompt-file NAME=PATH` values as {NAME: the file's text}: NAME is
    the name the pipeline registers the template under, given explicitly —
    a file name may differ from it. Raises ValueError for a value without
    `=`, an empty name or path, a name given twice, and a file that cannot
    be read."""
    out: dict[str, str] = {}
    for spec in specs:
        name, sep, path = spec.partition("=")
        name, path = name.strip(), path.strip()
        if not sep or not name or not path:
            raise ValueError(f"--prompt-file {spec!r}: expected NAME=PATH")
        if name in out:
            raise ValueError(f"--prompt-file names {name!r} twice")
        try:
            out[name] = Path(path).read_text(encoding="utf-8")
        except OSError as exc:
            raise ValueError(f"--prompt-file {name}={path}: {exc.strerror}") from exc
    return out


def _prompts_file(protocol: Path, text: str, specs: list[str]) -> int:
    """`--prompts` on PROTOCOL: the Prompt block from the PROMPT constants
    of the area's scripts that parse — all of them or none — and from the
    template files SPECS names (`--prompt-file NAME=PATH`, `prompt_files`).
    A constant the static reader cannot compute to a string
    (`unreadable_prompt_constants`) is named and nothing is written (exit
    2): a block with one variant of two reads as filled to every gate."""
    area = protocol.resolve().parent
    unreadable = unreadable_prompt_constants(area)
    if unreadable:
        console.refuse(
            "protocol-fill",
            f"{', '.join(unreadable)} not statically readable as a string — "
            "nothing written; write the Prompt block by hand from the "
            "script's `--show`",
        )
        return 2
    try:
        templates = prompt_files(specs)
        new = fill_prompts(text, prompt_constants(area), templates)
    except ValueError as exc:
        console.refuse("protocol-fill", str(exc))
        return 2
    files.write_atomic(protocol, new)
    named = f" and the template(s) {', '.join(templates)}" if templates else ""
    print(f"filled: Prompt (from the scripts' PROMPT constants{named})")
    return 0


def into_report(text: str, area: Path, report: str, protocol: str) -> tuple[str, str]:
    """`--into`: REPORT with the declared result as a generated block — the
    protocol's Recorded results and Limitation lines as rendered (`report_blocks.block_body`),
    replaced in place or appended (`report_blocks.with_block`).
    PROTOCOL is the protocol's path relative to the report, the block's
    owner: its blocks are replaced whichever run they showed. (report text,
    run id). Raises ValueError without a declared run or its metrics.json,
    and on a block in REPORT that does not read."""
    run = declared_run_dir(text, area, "a report shows an adopted result only")
    body = report_blocks.block_body(
        rendering(area, text, run, found=evidence.decision_reviews_in_tree(area))
    )
    return report_blocks.with_block(report, protocol, run.name, body), run.name


def _into_file(protocol: Path, text: str, report: Path) -> int:
    """`--into` on PROTOCOL: write REPORT's block when it differs, say so."""
    before = report.read_text(encoding="utf-8") if report.is_file() else ""
    try:
        new, run_id = into_report(
            text,
            protocol.resolve().parent,
            before,
            report_blocks.path_from_report(protocol, report),
        )
    except (ValueError, protocol_block.BlockError) as exc:
        console.refuse("protocol-fill", str(exc))
        return 2
    if new != before:
        files.write_atomic(report, new)
    print(
        f"{report}: the result block for run {run_id} "
        + ("written" if new != before else "unchanged — it says what its sources say")
    )
    return 0


def discuss_into(
    text: str, area: Path, report: str, protocol: str, run_id: str, why: str
) -> str:
    """`--discuss RUN_ID --why WHY --into`: REPORT with the block discussing
    RUN_ID of the protocol whose TEXT is given — its head holding PROTOCOL
    (the protocol's path relative to the report), the run and WHY, its
    line written from them (`report_blocks.with_discussion`): the block of
    that protocol and run replaced in place, or one appended; other
    discussions stay. Raises ValueError when the protocol declares RUN_ID
    as its result (the result block shows it: `--into` without
    `--discuss`), when AREA holds no `runs/<RUN_ID>/`, on a why or a head
    string the block cannot hold (`report_blocks.discussion_lines`), and on
    a block in REPORT that does not read or is there twice."""
    if protocol_block.declared_run(text) == run_id:
        raise ValueError(
            f"run {run_id} is the protocol's adopted result — an adopted result "
            f"is reported, not discussed: `--into` without `--discuss` writes its "
            f"result block"
        )
    if not runs.run_path(area, run_id).is_dir():
        raise ValueError(
            f"no runs/{run_id}/ in {area.name} — a discussion names a run of the "
            f"protocol's area"
        )
    return report_blocks.with_discussion(report, protocol, run_id, why)


def _discuss_file(
    protocol: Path, text: str, report: Path, run_id: str, why: str
) -> int:
    """`--discuss … --into` on PROTOCOL: write REPORT's discussion block of
    RUN_ID when it differs, say so."""
    before = report.read_text(encoding="utf-8") if report.is_file() else ""
    try:
        new = discuss_into(
            text,
            protocol.resolve().parent,
            before,
            report_blocks.path_from_report(protocol, report),
            run_id,
            why,
        )
    except (ValueError, protocol_block.BlockError) as exc:
        console.refuse("protocol-fill", str(exc))
        return 2
    if new != before:
        files.write_atomic(report, new)
    print(
        f"{report}: the discussion block of run {run_id} "
        + ("written" if new != before else "unchanged")
    )
    return 0


def _through_file(protocol: Path, report: Path, run_id: str) -> int:
    """`--reported-through RUN_ID --into` on PROTOCOL: write REPORT's
    reported-through block when it differs, say so. The statement is read
    from the working tree by the gate's own reader
    (`report_hold.stated_through`; the commit reads the protocols from the
    index, so an unstaged adoption makes the block stale there);
    refused with exit 2, the report untouched, when it cannot be made — the
    analysis run is not adopted by another protocol of the area, none of
    its inputs comes from a run of PROTOCOL, PROTOCOL has adopted a result
    of its own — or a block in REPORT does not read."""
    protocol = protocol.resolve()
    before = report.read_text(encoding="utf-8") if report.is_file() else ""
    try:
        stated = report_hold.stated_through(
            protocol,
            report,
            run_id,
            report_hold.Sources.blank(layout_root(protocol.parent), staged=False),
        )
        new = report_blocks.with_through(before, stated)
    except (ValueError, GitError) as exc:
        console.refuse("protocol-fill", f"no reported-through block written — {exc}")
        return 2
    if new != before:
        files.write_atomic(report, new)
    print(
        f"{report}: the block saying {', '.join(stated.sources)} of "
        f"{protocol.name} are reported through run {run_id} "
        + ("written" if new != before else "unchanged")
        + " — it shows no number; the analysis's result block carries them, "
        "and the report's review stays owed"
    )
    return 0


def _render_file(protocol: Path, text: str) -> int:
    """`--render` on PROTOCOL: write the rendering when it differs, say what changed."""
    try:
        new, written = render_result(text, protocol.resolve().parent)
    except (ValueError, protocol_block.BlockError) as exc:
        console.refuse("protocol-fill", str(exc))
        return 2
    if new != text:
        files.write_atomic(protocol, new)
    print(
        "rendered: "
        + (
            ", ".join(written)
            or "nothing changed — the result says what its sources say"
        )
    )
    return 0


def _list_file(text: str) -> int:
    """`--list`: the open fields, or a refusal naming an unreadable block."""
    try:
        return _list_open(text)
    except promises.PromiseError as exc:
        console.refuse("protocol-fill", str(exc))
        return 2


def _freeze_file(protocol: Path, text: str, named: str) -> int:
    """`--freeze [RECORD]`: write the freeze — `frozen = true`,
    `preflight_audit` naming RECORD (""; the area's newest preflight
    record) — when the proposed head passes the freeze gate's checks
    (`audit_gaps.freeze_refusals`); else refuse with them, exit 1, the file as
    it was. Exit 2 without a record to name or a head to freeze. The one
    writer of the freeze, so no protocol is frozen with its fields open or
    its audit undecided."""
    area = protocol.resolve().parent
    record = named
    try:
        if not record:
            records = [
                r for r in audit_records.area_records(area) if r.mode == PREFLIGHT_AUDIT
            ]
            if not records:
                console.refuse(
                    "protocol-fill",
                    f"{shown(area, Path.cwd())} holds no preflight audit record — "
                    f"`{audit_command(area, '--mode', PREFLIGHT_AUDIT, protocol=protocol)}` "
                    "writes one; decide its findings, then --freeze",
                )
                return 2
            record = records[-1].path.name
        proposed = set_freeze(text, record)
        gaps = audit_gaps.freeze_refusals(area, proposed, record)
    except (ValueError, findings.FindingsError) as exc:
        console.refuse("protocol-fill", str(exc))
        return 2
    if gaps:
        console.refuse(
            "protocol-fill",
            f"not frozen — {len(gaps)} hold(s); {protocol.name} is as it was:\n  "
            + "\n  ".join(gaps),
        )
        return 1
    files.write_atomic(protocol, proposed)
    print(f'frozen: {protocol.name} — frozen = true, preflight_audit = "{record}"')
    return 0


def _link_file(protocol: Path, text: str, exploration: Path) -> int:
    """`--explored-in`: PROTOCOL's one `[explored_in]` written, naming the
    protocol file EXPLORATION by its id and the run it has adopted
    (`protocol_exploration`). Refused with exit 2, the file untouched: an
    exploration that has adopted no run, a link the start of the first
    confirming measurement would refuse
    (`exploration_link.linked_exploration`), or a head that does not read."""
    try:
        link, new = protocol_exploration.link_to(protocol, text, exploration)
    except (ValueError, protocol_block.BlockError) as exc:
        console.refuse("protocol-fill", f"no link written — {exc}")
        return 2
    files.write_atomic(protocol, new)
    print(
        f"explored in {exploration.name} ({link.protocol}), its adopted run {link.run}"
    )
    return 0


def _evidence_file(args: argparse.Namespace, text: str) -> int:
    """`--evidence-file`: the file ARGS.evidence_file declared in the
    protocol's `[[evidence_file]]` (`protocol_evidence`), the protocol as
    it would be held to the audit's checks over every declared file first.
    Exit 0 when written or already declared with this sha256 (the file
    untouched); exit 2, the
    file untouched, on a path declared with another sha256 without
    --replace-evidence-file, a file the audit would refuse (leading out
    of the repository, missing, changed, not UTF-8, over a limit) or a
    head that does not read."""
    try:
        done = protocol_evidence.declare_evidence_file(
            args.protocol,
            text,
            args.evidence_file,
            replace=args.replace_evidence_file,
        )
    except (ValueError, OSError, protocol_block.BlockError) as exc:
        console.refuse("protocol-fill", f"no evidence file declared — {exc}")
        return 2
    except AuditError as exc:
        console.refuse(
            "protocol-fill",
            with_way_out(f"no evidence file declared — {exc.why}", exc.fix),
        )
        return 2
    # the one write, after every check passed; whole or not at all
    if done.outcome is not protocol_evidence.Outcome.UNCHANGED:
        files.write_atomic(args.protocol, done.text)
    was = f" (was {done.previous_sha256})" if done.previous_sha256 else ""
    print(
        f"evidence file {done.entry.path}: {done.outcome.value}{was} — sha256 "
        f"{done.entry.sha256}; {len(done.checked)} declared, {done.total_bytes} bytes in all"
    )
    return 0


def _step_file(args: argparse.Namespace, text: str) -> int:
    """`--builds-on`: the step on ARGS.builds_on written as the protocol's
    one `[builds_on]` (`protocol_step`). Refused with exit 2, the file
    untouched: a basis the start would refuse (the start's own rule,
    `start_check.require_step_basis`), a basis whose own text cannot be
    read back — the changes are never computed from today's text —, or a
    head that does not read."""
    try:
        step = protocol_step.step_with_changes(
            args.protocol, text, args.builds_on, args.step_id, args.occasion, args.why
        )
        new = protocol_step.with_step(text, step)
    except (ValueError, protocol_block.BlockError) as exc:
        console.refuse("protocol-fill", str(exc))
        return 2
    files.write_atomic(args.protocol, new)
    changed = (
        "; ".join(f"{c.what}: {c.from_} → {c.to}" for c in step.changes)
        or "no change of the registration"
    )
    print(f"step {step.id} on {step.run} ({step.occasion}): {changed}")
    return 0


def newest_preparation(area: Path) -> Path:
    """AREA's newest completed preparation run. Raises ValueError when it
    has none."""
    prepared = [
        r
        for r in runs.completed_runs(area, with_repeats=False)
        if (cfg := runs.read_run_config(r)) is not None
        and cfg.run_kind == runs.PREPARATION
    ]
    if not prepared:
        raise ValueError(
            f"{area.name} has no completed preparation run — run scripts/00_prepare.py first"
        )
    return prepared[-1]


def _data_counts_file(args: argparse.Namespace, text: str) -> int:
    """`--data-counts`: the counts of a preparation run (ARGS.data_counts, the
    newest by default) written as the generated end of Data / scope
    (`data_counts.with_counts`), the author's words before it kept."""
    protocol = args.protocol.resolve()
    area = protocol.parent
    try:
        run = (
            newest_preparation(area)
            if args.data_counts == "newest"
            else runs.run_path(area, args.data_counts)
        )
        counts = data_counts.counts_text(run)
        value = next(
            (f.value for f in fields(text) if f.name == field_name(data_counts.FIELD)),
            None,
        )
        if value is None:
            raise ValueError(f"{protocol.name} has no `{data_counts.FIELD}` field")
        new = fill(
            text, data_counts.FIELD, data_counts.with_counts(value, counts), force=True
        )
    except ValueError as exc:
        console.refuse("protocol-fill", str(exc))
        return 2
    files.write_atomic(protocol, new)
    print(f"{data_counts.FIELD}: {counts}")
    return 0


def _withdraw_file(args: argparse.Namespace, text: str) -> int:
    """`--withdraw`: the protocol's declaration withdrawn (`protocol_result.withdraw`) and,
    with --into, the protocol's result blocks in that report
    (`report_blocks.withdraw_result_blocks`); the protocol is written last,
    so a report that does not read leaves both as they were. Names the
    steps that remain and every report still citing the run."""
    protocol = args.protocol.resolve()
    try:
        new, run_id = withdraw(text, args.why, date.today().isoformat())
        report_after: tuple[Path, str] | None = None
        if args.into is not None:
            report = args.into.resolve()
            if not report.is_file():
                raise ValueError(f"no such report: {args.into}")
            before = report.read_text(encoding="utf-8")
            after = report_blocks.withdraw_result_blocks(before, protocol, report)
            if after != before:
                report_after = (report, after)
    except (ValueError, report_blocks.ReportBlockError) as exc:
        console.refuse("protocol-fill", str(exc))
        return 2
    if report_after is not None:
        files.write_atomic(*report_after)
    files.write_atomic(protocol, new)
    area = protocol.parent
    print(
        f"withdrawn: run {run_id} is no longer the result of {protocol.name} — its "
        f"Runs entry keeps why; audit records and findings are as they were, and "
        f"nothing is released"
        + (
            f"; its result blocks left {shown(report_after[0], Path.cwd())}"
            if report_after
            else ""
        )
    )
    # the order of the way out "a wrong declaration" (ways_out.WAYS_OUT), one
    # step a line, so the decision is not skipped
    print("next, in this order:")
    print(
        f"  1. a BLOCKER that named this adoption: decide it `fixed`, naming the "
        f"withdrawal — `{audit_command(area, '--findings', protocol=protocol)}` "
        f"prints its --decide command"
    )
    withdrawn = runs.run_path(area, run_id)
    measured_now = any(
        not code_since_run(area, rd.dir)[0] for rd in runs.run_dirs(area)
    )
    if withdrawn.is_dir() and code_since_run(area, withdrawn)[0] and not measured_now:
        # a code repair not measured yet: the withdrawn run's number came from
        # other code, so the run that answers is a new one
        print(
            f"  2. the measuring code changed since {run_id} ran: measure again "
            f"(`{measure_command(area)}`), then "
            f"`{audit_command(area, '--mode', ANALYSIS_AUDIT, protocol=protocol)}` on that "
            f"run — it follows earlier decided BLOCKERs and corrections up; decide "
            f"its findings"
        )
    else:
        print(
            f"  2. `{audit_command(area, '--mode', ANALYSIS_AUDIT, protocol=protocol)}` — the "
            f"state moved, so it audits the run that answers and follows earlier decided "
            f"BLOCKERs up; decide its findings"
        )
    print(f"  3. `{adopt_command(protocol)}` adopts the run that answers")
    root = git_root(area)
    if root is not None:
        _print_still_citing(protocol, run_id, root)
    return 0


def _handover_file(args: argparse.Namespace, text: str) -> int:
    """Write a handover without changing any audit or run evidence.

    Refuse open readable BLOCKERs and another protocol of the area that
    declares a result before writing. Bind the available audit bytes, the
    findings left open, known losses and the protocol
    (`handovers.build`); the report gets the record's handover block, the
    one of this protocol replaced in place, its result blocks in that
    report withdrawn, everything else kept (`handovers.with_handover_block`,
    `report_blocks.withdraw_result_blocks`). Other reports are not written.
    Write the immutable record first, protocol
    projection second, report last: interruption cannot grant permission
    before all three agree. No model is called and no decision is made for
    the author.
    """
    protocol = args.protocol.resolve()
    area = protocol.parent
    root = git_root(area)
    done: list[str] = []
    try:
        if root is None:
            raise ValueError("handover requires a git repository")
        report = handovers.report_destination(root, args.into)
        held = evidence.read_evidence(area, staged=False)
        withdrawn = protocol_block.declared_run(text)
        new = without_result(text)
        others = [p for p in handovers.declared_results(area, root) if p != protocol]
        if others:
            raise ValueError(
                f"{others[0]}: has adopted a result; an area handed over unresolved "
                "cannot also release another protocol's result"
            )
        expected, errors = attempts.expected_evidence(area)
        account = report_check.adoption_state(area, protocol, new)
        path = handovers.new_path(area)
        record = handovers.build(
            root,
            protocol,
            new,
            report,
            path,
            why=args.why,
            tried=args.tried,
            records=list(held.records),
            expected=expected,
            problems=[*held.problems, *errors],
            account=account,
        )
        before = state_text(root, report, staged=False) or ""
        before = report_blocks.withdraw_result_blocks(before, protocol, report)
        written = handovers.with_handover_block(before, record, root, path)
        handovers.write_record(path, record)
        done.append(shown(path, Path.cwd()))
        if new != text:
            files.write_atomic(protocol, new)
            done.append(shown(protocol, Path.cwd()))
        report.parent.mkdir(parents=True, exist_ok=True)
        files.write_atomic(report, written)
    except (ValueError, OSError, GitError) as exc:
        # what was written before the failure stays and grants nothing until
        # all three agree; said, so a rerun is not a surprise
        partly = (
            f" — written before it: {', '.join(done)}; they grant nothing until "
            "the report matches, and a rerun writes a new record beside them"
            if done
            else ""
        )
        console.refuse("protocol-fill", f"{exc}{partly}")
        return 2
    print(
        f"handover: its block in {shown(report, Path.cwd())}; "
        f"record: {shown(path, Path.cwd())}"
    )
    print(
        f"run: {account.run or 'none'} — {handovers.RUN_SENTENCE[account.state]}"
        + "".join(f"\n  {why}" for why in account.why)
    )
    if account.state == handovers.ADOPTABLE:
        print(
            "WARNING: "
            + with_way_out(
                f"nothing held the adoption of run {account.run}: a missed "
                "criterion is a result, not a reason to hand over",
                f"`{adopt_command(protocol, account.run or '<run_id>')}` "
                "reports it (the adoption ends this handover)",
            )
        )
    print(
        "stage the report, protocol, handover record and all remaining audit "
        "evidence together; this releases no number and approves no audit"
    )
    if withdrawn is not None:
        _print_still_citing(protocol, withdrawn, root)
    return 0


def _print_still_citing(protocol: Path, run_id: str, root: Path) -> None:
    """After a handover withdrew RUN_ID: every report that still cites it
    (`report_hold.reports_citing`), each with the `--discuss` command that
    keeps the citation honestly — or remove it; each holds the stop and the
    commit until then. While the area's audit evidence is gone the
    discussion's review cannot run (`attempts.begin`), so the restore or
    the removal is named instead (`report_hold.lost_evidence`). Silent when
    none cites it."""
    held = report_hold.reports_citing(run_id, root)
    if not held:
        return
    here = Path.cwd()
    lost = report_hold.lost_evidence(
        protocol, evidence.read_evidence(protocol.parent, staged=False)
    )
    if lost is not None:
        print(
            f"{len(held)} report(s) still cite the withdrawn run {run_id} and hold "
            f"the commit — {lost.fix}:"
        )
        for path in held:
            print(f"  {shown(path, here)}")
        return
    print(
        f"{len(held)} report(s) still cite the withdrawn run {run_id} and hold "
        "the commit until the citation is removed or discussed:"
    )
    for path in held:
        command = report_blocks.discuss_command(
            shown(protocol, here), run_id, shown(path, here)
        )
        print(f"  {shown(path, here)}: {command}")


# The flags that accompany an operation, by their attribute on the parsed
# arguments; `into` is also an operation of its own when nothing else is given.
COMPANION_FLAGS: dict[str, str] = {
    "into": "--into",
    "why": "--why",
    "tried": "--tried",
    "step_id": "--step-id",
    "occasion": "--occasion",
    "force": "--force",
    "line": "--line",
    "prompt_file": "--prompt-file",
    "replace_evidence_file": "--replace-evidence-file",
}


@dataclass(frozen=True)
class Operation:
    """One thing a protocol-fill call does, and what may accompany it.

    `attr` is the parsed argument that selects it; `takes` the companion
    attributes it accepts (keys of COMPANION_FLAGS), `needs` those of them it
    cannot do without (needs is part of takes; the rest of takes is
    optional, as `--into` for `--withdraw`); `usage` is the sentence a
    missing or refused companion is answered with. FIELD, the field fill,
    is a row like the others; main runs it after the operations."""

    flag: str
    attr: str
    takes: frozenset[str]
    needs: frozenset[str]
    usage: str


def _op(
    flag: str, attr: str, usage: str, takes: str = "", needs: str = ""
) -> Operation:
    """An Operation from space-separated companion attributes."""
    return Operation(
        flag, attr, frozenset(takes.split()), frozenset(needs.split()), usage
    )


# The one list of operations: a call names at most one of them
# (`operation_refusal`); `--into` alone is one, beside an operation whose
# `takes` names it, it is that operation's report.
OPERATIONS: tuple[Operation, ...] = (
    _op(
        "FIELD", "field", "a field fill goes with --force and --line only", "force line"
    ),
    _op("--list", "list", "--list goes alone: it lists the open fields"),
    _op(
        "--prompts",
        "prompts",
        "--prompts goes with --prompt-file NAME=PATH only: it writes the Prompt block",
        "prompt_file",
    ),
    _op("--render", "render", "--render goes alone: it writes the result section"),
    _op(
        "--into",
        "into",
        "--into REPORT alone writes the adopted result's block and goes alone",
    ),
    _op(
        "--discuss",
        "discuss",
        "--discuss RUN_ID goes with --why TEXT and --into REPORT",
        takes="why into",
        needs="why into",
    ),
    _op(
        "--reported-through",
        "reported_through",
        "--reported-through RUN_ID goes with --into REPORT only",
        takes="into",
        needs="into",
    ),
    _op(
        "--handover",
        "handover",
        "--handover requires --why TEXT, --tried TEXT and --into REPORT, nothing "
        "else; it writes its block in place and keeps the rest of the report, so "
        "--force does not go with it",
        takes="why tried into",
        needs="why tried into",
    ),
    _op(
        "--withdraw",
        "withdraw",
        "--withdraw requires --why TEXT (why the run is no longer the result) and "
        "goes with an optional --into REPORT only",
        takes="why into",
        needs="why",
    ),
    _op(
        "--data-counts",
        "data_counts",
        "--data-counts goes alone: it writes the end of Data / scope",
    ),
    _op("--from-run", "from_run", "--from-run goes with --force only", "force"),
    _op(
        "--builds-on",
        "builds_on",
        "--builds-on RUN_ID requires --step-id STEP, --occasion and --why TEXT, "
        "nothing else",
        takes="step_id occasion why",
        needs="step_id occasion why",
    ),
    _op(
        "--explored-in", "explored_in", "--explored-in EXPLORATION_PROTOCOL goes alone"
    ),
    _op(
        "--evidence-file",
        "evidence_file",
        "--evidence-file PATH goes with --replace-evidence-file only",
        takes="replace_evidence_file",
    ),
    _op(
        "--freeze",
        "freeze",
        "--freeze goes alone: it writes frozen and preflight_audit",
    ),
)


def _given(value: object) -> bool:
    """Whether a parsed argument was given: None, an unset store_true
    (False) and an empty append list ([]) are not; `--freeze` without
    RECORD ("") is."""
    return value is not None and value is not False and value != []


def given_operations(args: argparse.Namespace) -> list[Operation]:
    """The operations ARGS name, in OPERATIONS order; `--into` counts as one
    only when no other operation is named (else it is a companion)."""
    named = [op for op in OPERATIONS if _given(getattr(args, op.attr))]
    others = [op for op in named if op.attr != "into"]
    return others or named


def operation_refusal(args: argparse.Namespace) -> str | None:
    """The sentence refusing ARGS' combination of operations and companion
    flags, or None when it is one operation with what it takes and needs.

    Refused: two operations (both named); an operation missing a companion
    it needs, or given one it does not take (its `usage`); a companion with
    no operation (the operations that take it). Pure: reads no file."""
    named = given_operations(args)
    if len(named) > 1:
        return (
            f"{named[0].flag} cannot be combined with {named[1].flag}: "
            "one operation per call"
        )
    companions = [a for a in COMPANION_FLAGS if _given(getattr(args, a))]
    if not named and companions:
        takers = [op.flag for op in OPERATIONS if companions[0] in op.takes]
        return f"{COMPANION_FLAGS[companions[0]]} goes with {' or '.join(takers)}"
    if not named:
        return None
    (op,) = named
    if any(not getattr(args, attr) for attr in op.needs):
        return op.usage
    for attr in companions:
        if attr not in op.takes and attr != op.attr:
            return (
                f"{op.flag} cannot be combined with {COMPANION_FLAGS[attr]}: {op.usage}"
            )
    return None


# What each operation of OPERATIONS runs, by its `attr`; the field fill has
# no entry — main fills the fields itself after the operations.
OPERATION_HANDLERS: dict[str, Callable[[argparse.Namespace, str], int]] = {
    "freeze": lambda a, t: _freeze_file(a.protocol, t, a.freeze),
    "withdraw": _withdraw_file,
    "data_counts": _data_counts_file,
    "handover": _handover_file,
    "list": lambda a, t: _list_file(t),
    "prompts": lambda a, t: _prompts_file(a.protocol, t, a.prompt_file),
    "render": lambda a, t: _render_file(a.protocol, t),
    "discuss": lambda a, t: _discuss_file(a.protocol, t, a.into, a.discuss, a.why),
    "reported_through": lambda a, t: _through_file(
        a.protocol, a.into, a.reported_through
    ),
    "into": lambda a, t: _into_file(a.protocol, t, a.into),
    "from_run": _write_back,
    "builds_on": _step_file,
    "explored_in": lambda a, t: _link_file(a.protocol, t, a.explored_in),
    "evidence_file": _evidence_file,
}


def _run_operation(args: argparse.Namespace, text: str) -> int | None:
    """The exit code of the operation ARGS name (--freeze, --withdraw,
    --data-counts, --handover, --list, --prompts, --render, --discuss,
    --reported-through, --into, --from-run, --builds-on, --explored-in,
    --evidence-file), or
    None when they name none or a field fill (FIELD), which main does. At
    most one operation reaches it — `operation_refusal` refuses two before
    the file is read — and it is looked up by name in OPERATION_HANDLERS,
    so no order decides which runs; `--into` beside --discuss,
    --reported-through, --withdraw or --handover is that operation's report,
    not an operation."""
    named = given_operations(args)
    if not named or named[0].attr == "field":
        return None
    return OPERATION_HANDLERS[named[0].attr](args, text)


def main(argv: list[str]) -> int:
    """Fill fields, adopt a run, render the protocol or write a report block."""

    ap = argparse.ArgumentParser(
        prog="protocol-fill",
        description="Fill protocol fields, adopt a run or render recorded results "
        "in a protocol or report. Fields in a PROTOCOL-*.md are matched "
        "by label (never by quoting the placeholder text): "
        "`FIELD VALUE...` fills one, `LABEL=VALUE [LABEL=VALUE ...]` "
        "fills several in one call (all or nothing). --list shows what "
        "is still open.",
    )
    ap.add_argument("protocol", type=Path)
    ap.add_argument("field", nargs="?", help="field label († optional), or LABEL=VALUE")
    ap.add_argument(
        "value", nargs="*", help="the field's new value, or further LABEL=VALUE"
    )
    ap.add_argument(
        "--list", action="store_true", help="list open placeholder fields and exit"
    )
    ap.add_argument(
        "--prompts",
        action="store_true",
        help="write one Prompt block per PROMPT constant of the area scripts, each under a sentence that is not sent",
    )
    ap.add_argument(
        "--prompt-file",
        action="append",
        default=[],
        metavar="NAME=PATH",
        help="with --prompts: also a block for the template file PATH, under NAME — the name its pipeline "
        "(stagekit) registers it under; repeat per template",
    )
    ap.add_argument(
        "--render",
        action="store_true",
        help="write the result section again from its sources for the adopted run: "
        "the Recorded results line, the Limitation lines (stray ones dropped), the Prompt block",
    )
    ap.add_argument(
        "--into",
        type=Path,
        default=None,
        metavar="REPORT",
        help="the report a block is written into (a report outside the protocol): "
        "alone, the adopted result as a generated block — Recorded results and "
        "Limitation lines as rendered; the protocol's block is replaced (also after a "
        "new run), else one is appended; with --discuss, --reported-through or "
        "--handover, that block",
    )
    ap.add_argument(
        "--discuss",
        default=None,
        metavar="RUN_ID",
        help="with --why and --into: write a discussion block of RUN_ID into REPORT — "
        "a run the report looks at without reporting it; the block's head holds the "
        "protocol, the run and the why, its line is written from them (replaced in "
        "place for the same protocol and run, else appended)",
    )
    ap.add_argument(
        "--reported-through",
        dest="reported_through",
        default=None,
        metavar="RUN_ID",
        help="with --into: write into REPORT the block saying this protocol's runs "
        "are inputs of the analysis run RUN_ID, which another protocol of the area "
        "has adopted — for a measurement protocol that reports no result of its "
        "own; the block shows no number or verdict, decides no finding, and the "
        "report's review stays owed (replaced in place, else appended)",
    )
    ap.add_argument(
        "--why",
        default=None,
        help="one line: with --discuss what refused the adoption and what you "
        "found; with --handover what blocks, naming the protocol, no run ids; "
        "with --withdraw why the run is no longer the result; with --builds-on "
        "why the step is taken",
    )
    ap.add_argument(
        "--freeze",
        nargs="?",
        const="",
        default=None,
        metavar="RECORD",
        help="freeze the protocol: frozen = true and preflight_audit naming RECORD "
        "(default: the area's newest preflight record); refused, the file untouched, "
        "while a MUST field is open, the record covers other code or has a finding "
        "open, or a preflight BLOCKER is undecided",
    )
    ap.add_argument(
        "--handover",
        action="store_true",
        help="with --why, --tried and --into: withdraw the result and its result blocks in REPORT, keep a handover record of the remaining evidence and write its handover block into REPORT (in place, other text kept); other reports are unchanged; no result is released",
    )
    ap.add_argument(
        "--tried", help="with --handover: what was tried — one line, no run ids"
    )
    ap.add_argument(
        "--data-counts",
        nargs="?",
        const="newest",
        default=None,
        metavar="RUN_ID",
        help="write the counts a preparation run recorded (the newest by default) "
        "as the generated end of Data / scope: the files it read and its items — "
        "labelled, unlabelled, per gold value; the words before it stay yours; "
        "finalize holds the part to the run, so it is never typed",
    )
    ap.add_argument(
        "--withdraw",
        action="store_true",
        help="with --why (and --into REPORT): withdraw the result's adoption — "
        "[result] removed, Recorded results and Limitation lines reset, the run's Runs "
        "entry marked withdrawn with the date and why, its result blocks in REPORT "
        "withdrawn; audit records and findings untouched; no result is released, "
        "the next adoption owes a covering audit",
    )
    ap.add_argument(
        "--from-run",
        nargs="?",
        const="newest",
        default=None,
        metavar="RUN_ID",
        help="adopt the run as the result: write it as `[result] run` in the TOML head and write Recorded results and Runs lines from its metrics.json, kept only when report-check passes "
        "(without RUN_ID the protocol's answering run — the one finalize and report-check hold it to: completed, bound to its id, never a repeat); the Summary's Conclusion stays yours — the question's answer in two sentences, within the Limitations",
    )
    ap.add_argument(
        "--builds-on",
        default=None,
        metavar="RUN_ID",
        help="with --step-id, --occasion and --why: write the step the next runs make — "
        "[builds_on] naming RUN_ID as its basis (a completed run of this protocol, "
        "no repeat) and every change of the registration against RUN_ID's own "
        "text, computed, never typed; an earlier step is replaced",
    )
    ap.add_argument(
        "--step-id",
        dest="step_id",
        default=None,
        metavar="STEP",
        help="with --builds-on: the step's name; runs of this protocol with the "
        "same name are one step (repeats and seed variants need no new one)",
    )
    ap.add_argument(
        "--occasion",
        default=None,
        choices=protocol_block.OCCASIONS,
        help="with --builds-on: what gave rise to the step",
    )
    ap.add_argument(
        "--explored-in",
        dest="explored_in",
        type=Path,
        default=None,
        metavar="EXPLORATION_PROTOCOL",
        help="write a confirmatory protocol's link to its exploration — "
        "[explored_in] naming the exploratory protocol file's id and the run it "
        "has adopted now; refused unless that protocol's first measurements "
        "were exploratory and the run is its completed, adopted measurement; "
        "an earlier link is replaced",
    )
    ap.add_argument(
        "--evidence-file",
        dest="evidence_file",
        type=Path,
        default=None,
        metavar="PATH",
        help="declare PATH as a file the audit reads in full: an [[evidence_file]] "
        "table with its path relative to the protocol's directory and its sha256, "
        "computed; refused, the file untouched, when the audit would refuse it "
        "(not a file, not UTF-8, over the per-file or the total limit of all "
        "declared files); a path already declared with this sha256 is left as it "
        "is, with another one refused without --replace-evidence-file",
    )
    ap.add_argument(
        "--replace-evidence-file",
        dest="replace_evidence_file",
        action="store_true",
        help="with --evidence-file: write the file's sha256 now over the one its "
        "path is declared with — when the file as it stands is the one the audit "
        "is to read",
    )
    ap.add_argument(
        "--line",
        type=int,
        default=None,
        help="line number, when the label is ambiguous",
    )
    ap.add_argument(
        "--force",
        action="store_true",
        help="overwrite a field that is already filled (with --from-run: the "
        "generated lines of the run adopted); a [result] that names another "
        "run is withdrawn first (--withdraw), never replaced",
    )
    args = ap.parse_args(argv)
    refusal = operation_refusal(args)
    if refusal is not None:
        ap.error(refusal)
    if not args.protocol.is_file():
        console.refuse("protocol-fill", f"no such file: {args.protocol}")
        return 2
    text = args.protocol.read_text(encoding="utf-8")
    moded = _run_operation(args, text)
    if moded is not None:
        return moded
    assignments = assignments_of(args.field, args.value)
    if not assignments:
        ap.error(
            "need FIELD and VALUE, LABEL=VALUE..., --list, --render, --into or --from-run"
        )
    if args.line is not None and len(assignments) > 1:
        ap.error("--line goes with one FIELD, not with LABEL=VALUE")
    try:
        bound = report_bound(args.protocol, text, assignments)
        if bound is not None:
            console.refuse("protocol-fill", bound)
            return 2
        new = fill_many(text, assignments, line_no=args.line, force=args.force)
    except (ValueError, protocol_block.BlockError) as exc:
        # all or nothing: the file is untouched
        console.refuse("protocol-fill", str(exc))
        return 2
    files.write_atomic(args.protocol, new)
    print("filled: " + ", ".join(as_filled(text, label) for label, _ in assignments))
    return 0


def report_bound(
    protocol: Path, text: str, assignments: list[tuple[str, str]]
) -> str | None:
    """The shared report-binding refusal for the proposed ASSIGNMENTS.

    Only report assignments are previewed, using the normal editor with
    force so a binding refusal precedes the ordinary overwrite refusal.
    No files are written. Returns the gate's exact sentence and way out,
    or None; the actual fill still enforces --force. Raises ValueError
    on an invalid report value and BlockError on an unreadable head.
    """
    wanted = [(label, value) for label, value in assignments if is_report_label(label)]
    if not wanted:
        return None
    proposed = fill_many(text, wanted, force=True)
    measured = state_of(protocol.parent).measured_of(protocol_block.head(proposed).id)
    gap = registered_report.report_binding_gap(protocol, proposed, measured=measured)
    return with_way_out(gap.text, gap.fix) if gap is not None else None


def cli() -> None:
    """Entry point for the installed `protocol-fill` command."""
    console.exit_with(main)


if __name__ == "__main__":
    cli()
