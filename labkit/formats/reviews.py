"""reviews — a second auditor's verdicts on decided findings, as data.

A finding decided `limitation` with the effect `stands` says: the verdicts hold, read
within this limit (`finding_limits.EFFECT_STANDS`). Whether the reason given
bears that out is a second auditor's question: `labkit-audit AREA --review` hands every such decision of
one record to a cold reviewer with the finding, the reason, the protocol
(the registered intent and the reported claim), the files the findings
name and what the audit was shown of the run, and writes the verdicts
next to the records:

    audits/2026-10-22T09-40-review.toml

    [review]
    date = "2026-10-22T09:40"
    model = "opus"
    record = "2026-10-22T09-15-analysis.toml"   # whose decisions were reviewed
    scope_sha = "597fafd525d3"   # the code the reviewer read (= the record's)
    shown_sha = "15b62aeeac1f"   # what it was shown of the run (= the record's)
    claim_sha = "0a9c3d7e5b21"   # the claim it judged: the Conclusion (`claim_digest`)
    again = false                # an `--again` draw: its verdicts count, it releases nothing
    upheld = 1
    rejected = 2
    insufficient = 0

    [[decision]]
    finding = 2                      # as `--decide` numbers it
    decision_sha = "3c1f9a0b2d4e"    # the decision as reviewed (`finding_decisions.decision_digest`)
    verdict = "rejected"             # upheld | rejected | insufficient
    why = "…"

A review upholds decision N of a record when it names that record, saw
the code and the run the record saw (`scope_sha`, `shown_sha`), judged the
claim the protocol makes now (`claim_sha`: the Conclusion,
`protocol_check.reported_claim` — the Recorded results and Limitation lines
are generated from the record and the run and bound through them),
carries a `[[decision]]` for N whose `decision_sha` is the digest of the
finding as it stands now, says `upheld`, and is no `--again` draw — at
least one review on that state must be one (`upholding`, by the release
rule `released_by`). A changed
reason, effect or status makes the review stale, and so does a rewritten
claim — the wording of the claim is what separates upheld from rejected.
`rejected` and
`insufficient` never release: the question is whether the reported
claim stands within the limit, and "the context does not show" is not a
yes. Every draw on one state counts: once a review of the decision as
decided and claimed now said anything but `upheld`, no later draw
releases it (`contested`) — the way out is deciding again, with the
evidence in the reason, or limiting the claim; `labkit-audit --review`
refuses another draw on such a state unless asked for one (`--again`):
its verdicts count like any draw's, and it releases nothing — an `upheld`
from `--again` alone never releases a decision, contested or not. Deciding again does not mean closing: once a
review of this record did not uphold a decision on a finding
(`once_not_upheld`), a `false-positive` or `fixed` on it owes an
upholding review of the new decision as well — the reviewer is asked
whether the reason shows the finding inapplicable, the fault gone in the
files as audited, or the task truly somebody else's (a filled-in reason
is not evidence).
What is guaranteed is the release condition; whether the verdict is
right stays the reviewer's judgement, as with every agent audit.
report-check blocks on a BLOCKER limitation's `stands` nobody upheld and
warns on a WARNING limitation's, and grades a closed contested finding the
same way (`report_decisions.review_findings`).
A decision that replaces one a review rejected keeps the rejection in
view (`rejected_earlier`): the protocol and the report carry a line naming
the review file and the decision since (`finding_limits.earlier_rejection_line`),
and report-check warns once the new decision is upheld. `insufficient` is
no rejection.

Reading is loud: a file without its `[review]` table, a verdict outside
VERDICTS, counts that are not the decisions' raise ReviewError naming the
file and the field. `audit_records.area_records` skips these files by their
name (REVIEW_NAME).
"""

from __future__ import annotations

import time
import tomllib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, NamedTuple, Protocol

from labkit.formats import audit_files, finding_decisions, findings
from labkit.formats.audit_files import REVIEW_NAME, create_file, written_order
from labkit.formats.protocol_block import toml_string as _s
from labkit.formats.protocol_check import reported_claim
from labkit.formats.runs import as_stored, date_minute, name_minute
from labkit.formats.digests import digest

VERDICTS = ("upheld", "rejected", "insufficient")
UPHELD, REJECTED, INSUFFICIENT = VERDICTS
NOT_REVIEWED = "not reviewed"


class ReviewError(ValueError):
    """A review file that cannot be read as such; the message names file and field."""


def claim_digest(text: str) -> str:
    """The digest of the claim the protocol TEXT makes
    (`protocol_check.reported_claim`): what a review binds to as
    `claim_sha`."""
    return digest(as_stored(reported_claim(text)).encode("utf-8"))


@dataclass(frozen=True)
class Decision:
    """One reviewed decision: the finding's number in its record, the
    decision as reviewed (`finding_decisions.decision_digest`), the verdict, the
    reviewer's sentence."""

    finding: int
    decision_sha: str
    verdict: str
    why: str


@dataclass(frozen=True)
class Review:
    """One review file: which record's decisions, what the reviewer saw, the
    verdicts."""

    path: Path
    date: str
    model: str
    record: str  # the findings record's file name
    scope_sha: str
    shown_sha: str
    claim_sha: str  # the claim judged (`claim_digest`: the Conclusion then)
    again: bool  # an `--again` draw: its verdicts count, it releases nothing
    counts: tuple[int, int, int]  # upheld, rejected, insufficient
    decisions: tuple[Decision, ...]

    def of(self, n: int) -> Decision | None:
        """The decision on finding N, or None."""
        return next((d for d in self.decisions if d.finding == n), None)


class Judged(Protocol):
    """What carries a verdict (VERDICTS): a `Decision` here, a
    `report_reviews.ClaimVerdict` on a report claim."""

    @property
    def verdict(self) -> str:
        """One of VERDICTS."""
        ...


def counts_of(judged: Sequence[Judged]) -> tuple[int, int, int]:
    """(upheld, rejected, insufficient) over JUDGED. Pure."""
    u, r, i = (sum(1 for j in judged if j.verdict == v) for v in VERDICTS)
    return u, r, i


def released_by(draws: Sequence[tuple[bool, str]]) -> bool:
    """Do DRAWS, every draw on one state as (was it an `--again` draw, its
    verdict), release that state? Yes only when at least one of them is no
    `--again` draw and every one said `upheld`: `rejected` and
    `insufficient` do not release, a later `upheld` does not outvote them,
    and an `--again` draw's `upheld` alone releases nothing. The one
    release rule of a second reviewer's verdicts — on a finding's decision
    (`upholding`) and on a report claim's (`report_reviews.upheld`). Pure."""
    return any(not again for again, _ in draws) and all(
        verdict == UPHELD for _, verdict in draws
    )


def first_not_upheld(verdicts: Sequence[str]) -> int | None:
    """The index in VERDICTS, one per draw on one state, of the first that
    is not `upheld`, or None. With one, the state is contested: another
    draw settles nothing, an `--again` draw's verdict like any other's
    (`contested`, `report_reviews.not_upheld`). Pure."""
    return next((i for i, v in enumerate(verdicts) if v != UPHELD), None)


def write_review(
    area: Path,
    model: str,
    record: str,
    scope_sha: str,
    shown_sha: str,
    claim_sha: str,
    decisions: list[Decision],
    *,
    again: bool,
    now: float | None = None,
) -> Path:
    """Write the review of RECORD's decisions into AREA/audits/ — AGAIN when
    the draw was asked for with `--again` — and return its path (`<minute>-review[-n].toml`, never overwriting). Refuses
    (ValueError) a verdict outside VERDICTS, an empty review and a finding
    number reviewed twice."""
    if not decisions:
        raise ValueError("a review without decisions is not written")
    seen: set[int] = set()
    for d in decisions:
        if d.verdict not in VERDICTS:
            raise ValueError(f"verdict {d.verdict!r} — one of {', '.join(VERDICTS)}")
        if d.finding in seen:
            raise ValueError(f"finding {d.finding} reviewed twice")
        seen.add(d.finding)
    when = time.localtime(now)
    stamp = name_minute(when)
    u, r, i = counts_of(decisions)
    lines = [
        "# written by labkit-audit --review — a second auditor's verdicts on the "
        "decided findings of the record named below; not edited by hand",
        "[review]",
        f"date = {_s(date_minute(when))}",
        f"model = {_s(model)}",
        f"record = {_s(record)}",
        f"scope_sha = {_s(scope_sha)}",
        f"shown_sha = {_s(shown_sha)}",
        f"claim_sha = {_s(claim_sha)}",
        f"again = {'true' if again else 'false'}",
        f"upheld = {u}",
        f"rejected = {r}",
        f"insufficient = {i}",
    ]
    for d in decisions:
        lines += [
            "",
            "[[decision]]",
            f"finding = {d.finding}",
            f"decision_sha = {_s(d.decision_sha)}",
            f"verdict = {_s(d.verdict)}",
            f"why = {_s(d.why)}",
        ]
    return create_file(
        area / audit_files.DIR,
        f"{stamp}-{audit_files.REVIEW_WORD}",
        ".toml",
        "\n".join(lines) + "\n",
    )


@dataclass(frozen=True)
class ReviewLayout:
    """The names one kind of second reviewer's file uses: a review of a
    record's decided findings (`REVIEW_LAYOUT`) or of a report review's
    decided claims (`report_reviews.CLAIM_REVIEW_LAYOUT`). Both hold one
    table about the draw and one row per verdict, and are read by one
    reader (`read_judged_rows`)."""

    #: the table about the draw: `review`, `claim_review`
    table: str
    #: the keys of that table owed as strings
    strings: tuple[str, ...]
    #: the array of tables, one per verdict: `decision`, `verdict`
    array: str
    #: what a row judges, and its key for the number: `finding`, `claim`
    subject: str
    #: what a file that does not hold raises
    error: type[ValueError]
    #: key of the table → what the refusal adds when it is missing
    hints: Mapping[str, str]


class JudgedRow(NamedTuple):
    """One row of a second reviewer's file: the NUMBER of the finding or
    claim in its record, the decision as reviewed, the VERDICT (VERDICTS),
    the reviewer's sentence."""

    number: int
    decision_sha: str
    verdict: str
    why: str


def read_judged_rows(
    path: Path, layout: ReviewLayout
) -> tuple[dict[str, Any], tuple[JudgedRow, ...]]:
    """The file at PATH read as LAYOUT names it: its table about the draw
    and its rows, in the file's order. Held: the table stands, each of
    `layout.strings` is a string and `again` a boolean; one row or more,
    each a table with a number from 1, the three strings and a verdict of
    VERDICTS; the table's counts are the rows' (`counts_of`). Raises
    `layout.error` naming PATH and the field on anything else."""
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
        raise layout.error(f"{path}: not TOML ({exc})") from exc
    table = data.get(layout.table)
    if not isinstance(table, dict):
        raise layout.error(f"{path}: no [{layout.table}] table")
    for key in layout.strings:
        if not isinstance(table.get(key), str):
            raise layout.error(
                f"{path}: [{layout.table}] {key} is missing or not a string"
                + layout.hints.get(key, "")
            )
    if not isinstance(table.get("again"), bool):
        raise layout.error(
            f"{path}: [{layout.table}] again is missing or not true or false"
            + layout.hints.get("again", "")
        )
    rows = data.get(layout.array, [])
    if not isinstance(rows, list) or not rows:
        raise layout.error(
            f"{path}: `{layout.array}` must be one or more [[{layout.array}]] tables"
        )
    judged = tuple(
        _judged_row(path, layout, i, row) for i, row in enumerate(rows, start=1)
    )
    counts = tuple(table.get(v) for v in VERDICTS)
    if counts != counts_of(judged):
        raise layout.error(
            f"{path}: [{layout.table}] counts {counts} are not the {layout.array}s' "
            f"{counts_of(judged)} (upheld, rejected, insufficient)"
        )
    return table, judged


def _judged_row(path: Path, layout: ReviewLayout, i: int, row: object) -> JudgedRow:
    """Row I of the file at PATH from ROW (`read_judged_rows`)."""
    where = f"{path}: {layout.array} {i}"
    if not isinstance(row, dict):
        raise layout.error(f"{where} is not a table")
    n = row.get(layout.subject)
    if not isinstance(n, int) or isinstance(n, bool) or n < 1:
        raise layout.error(
            f"{where}: {layout.subject} is not a {layout.subject} number"
        )
    for key in ("decision_sha", "verdict", "why"):
        if not isinstance(row.get(key), str):
            raise layout.error(f"{where}: {key} is missing or not a string")
    if row["verdict"] not in VERDICTS:
        raise layout.error(
            f"{where}: verdict {row['verdict']!r} — one of {', '.join(VERDICTS)}"
        )
    return JudgedRow(n, row["decision_sha"], row["verdict"], row["why"].strip())


#: a review of a record's decided findings, as `write_review` writes it
REVIEW_LAYOUT = ReviewLayout(
    table="review",
    strings=("date", "model", "record", "scope_sha", "shown_sha", "claim_sha"),
    array="decision",
    subject="finding",
    error=ReviewError,
    hints={
        "claim_sha": " — a review written before labkit bound the claim is no "
        "longer read: review again",
        "again": " — a review written by labkit 0.103.0 or earlier is not read "
        "(whether it was an `--again` draw is not recorded): review again",
    },
)


def read_review(path: Path) -> Review:
    """The review at PATH; raises ReviewError on anything it cannot hold to
    (`read_judged_rows`)."""
    table, judged = read_judged_rows(path, REVIEW_LAYOUT)
    decisions = tuple(Decision(*row) for row in judged)
    return Review(
        path,
        table["date"],
        table["model"],
        table["record"],
        table["scope_sha"],
        table["shown_sha"],
        table["claim_sha"],
        table["again"],
        counts_of(decisions),
        decisions,
    )


def area_reviews(area: Path) -> list[Review]:
    """Every review of AREA, oldest first (`audit_files.written_order`); a file
    that cannot be read raises."""
    folder = area / audit_files.DIR
    if not folder.is_dir():
        return []
    paths = sorted(
        (p for p in folder.glob("*.toml") if REVIEW_NAME.search(p.name)),
        key=written_order,
    )
    return [read_review(p) for p in paths]


def drawn_on(record: findings.Record, reviews: list[Review]) -> list[Review]:
    """The REVIEWS of RECORD that saw what its auditor saw — its name, its
    code and its run as shown — under whatever claim, oldest first."""
    return [
        r
        for r in reviews
        if r.record == record.path.name
        and r.scope_sha == record.scope_sha
        and r.shown_sha == record.shown_sha
    ]


def reviews_of(
    record: findings.Record, reviews: list[Review], text: str
) -> list[Review]:
    """The REVIEWS of RECORD that saw what its auditor saw (`drawn_on`)
    and judged the claim the protocol TEXT makes now, oldest first."""
    claim = claim_digest(text)
    return [r for r in drawn_on(record, reviews) if r.claim_sha == claim]


def once_not_upheld(
    record: findings.Record, n: int, reviews: list[Review]
) -> Decision | None:
    """The oldest verdict on finding N of RECORD that was not `upheld` —
    from any review that saw the record's code and run (`drawn_on`), at
    whatever decision and under whatever claim it was drawn — or None.
    Such a finding is contested: a decision made on it since owes an
    upholding review of its own (`upholding`), whatever its status —
    `false-positive` or `fixed` close nothing by themselves
    (`report_decisions.review_findings` holds it)."""
    for r in drawn_on(record, reviews):
        d = r.of(n)
        if d is not None and d.verdict != UPHELD:
            return d
    return None


def verdicts_on_state(
    record: findings.Record, n: int, reviews: list[Review], text: str
) -> list[Decision]:
    """Every review's decision on finding N of RECORD as it is decided now,
    under the claim the protocol TEXT makes now — the decisions whose
    `decision_sha` is the digest of the finding as it stands
    (`finding_decisions.decision_digest`) — oldest first; [] when never reviewed,
    reviewed as a different decision (a changed reason, effect or status,
    or the same words given again after a take-back)
    or under another claim. Every draw on one state counts, not the
    newest: a contested decision is settled by deciding again (the reason
    names the evidence, the effect changes, the claim is limited), never
    by another draw, so an unchanged `rejected` cannot be re-reviewed until
    an `upheld` comes."""
    return [d for _, d in _on_state(record, n, reviews, text)]


def _on_state(
    record: findings.Record, n: int, reviews: list[Review], text: str
) -> list[tuple[Review, Decision]]:
    """`verdicts_on_state` with the review each verdict came from."""
    now = finding_decisions.decision_digest(record.findings[n - 1])
    out: list[tuple[Review, Decision]] = []
    for r in reviews_of(record, reviews, text):
        d = r.of(n)
        if d is not None and d.decision_sha == now:
            out.append((r, d))
    return out


def upholding(
    record: findings.Record, n: int, reviews: list[Review], text: str
) -> bool:
    """Does the review uphold finding N of RECORD as decided now, under the
    claim TEXT makes now? Yes only when at least one review that is no
    `--again` draw judged this state and every review of it said `upheld`:
    `rejected` and `insufficient` do not release, a later draw does not
    outvote them, an `--again` draw's `upheld` releases nothing, and a
    review of a decision or a claim since changed says nothing."""
    pairs = _on_state(record, n, reviews, text)
    return released_by([(r.again, d.verdict) for r, d in pairs])


def contested(
    record: findings.Record, n: int, reviews: list[Review], text: str
) -> bool:
    """Has a review of finding N as decided and claimed now said anything
    but `upheld`? Then another draw on this state settles nothing
    (`decision_review` refuses one unless asked for a measurement)."""
    verdicts = verdicts_on_state(record, n, reviews, text)
    return first_not_upheld([d.verdict for d in verdicts]) is not None


def rejected(record: findings.Record, n: int, reviews: list[Review], text: str) -> bool:
    """Has a review of finding N as decided and claimed now said `rejected`?
    Then the way out decides again (`ways_out.rejected_way`); a state only
    called `insufficient` owes its evidence instead."""
    return any(
        d.verdict == REJECTED for d in verdicts_on_state(record, n, reviews, text)
    )


def rejected_earlier(
    record: findings.Record, n: int, reviews: Sequence[Review]
) -> list[tuple[Review, Decision]]:
    """(review, its verdict on N) for each of REVIEWS of RECORD that saw what
    its auditor saw (`drawn_on`) and said `rejected` on an earlier decision
    of finding N — a decision other than the one N stands at now
    (`finding_decisions.decision_digest`) —, oldest first; [] when none did. A rejection of the decision as it
    stands now is not earlier: that decision is held (`upholding`), and
    `insufficient` is no rejection. The one rule behind the line that
    shows such a rejection (`finding_limits.earlier_rejection_line`) and
    report-check's warning (`report_decisions.check_earlier_rejections_shown`).
    Pure."""
    now = finding_decisions.decision_digest(record.findings[n - 1])
    out: list[tuple[Review, Decision]] = []
    for r in drawn_on(record, list(reviews)):
        d = r.of(n)
        if d is not None and d.verdict == REJECTED and d.decision_sha != now:
            out.append((r, d))
    return out


def review_file(area: Path, review: Review) -> str:
    """REVIEW's file as a person opens it from AREA (`audits/<name>.toml`),
    either path given relative to the working directory or absolute.
    Raises ValueError when the file lies outside AREA."""
    return review.path.resolve().relative_to(area.resolve()).as_posix()


def state(record: findings.Record, n: int, reviews: list[Review], text: str) -> str:
    """The review state of finding N of RECORD in words, for a gate's
    sentence: `upheld`, `rejected: <why>`, `insufficient: <why>`,
    `contested (<counts>): <the first sentence that did not uphold>` when
    draws on this state disagree, or NOT_REVIEWED (never, or not as
    decided and claimed now) — followed, when a review of the record once
    did not uphold the finding at another decision or claim
    (`once_not_upheld`), by that verdict: a changed Conclusion or decision
    asks for a new review, and the reader still sees what the last one
    said. The grade a gate gives it
    does not change."""
    verdicts = verdicts_on_state(record, n, reviews, text)
    if not verdicts:
        was = once_not_upheld(record, n, reviews)
        if was is None:
            return NOT_REVIEWED
        return (
            f"{NOT_REVIEWED} as decided and claimed now; earlier "
            f"{was.verdict}: {was.why}"
        )
    kinds = {d.verdict for d in verdicts}
    if kinds == {UPHELD}:
        if not upholding(record, n, reviews, text):
            return f"{NOT_REVIEWED} — only `--again` draws said upheld, and they release nothing"
        return UPHELD
    first = next(d for d in verdicts if d.verdict != UPHELD)
    if len(kinds) == 1 and len(verdicts) == 1:
        return f"{first.verdict}: {first.why}"
    u, r, i = counts_of(verdicts)
    return (
        f"contested over {len(verdicts)} draws ({u} upheld, {r} rejected, "
        f"{i} insufficient) — another draw settles nothing, deciding again does; "
        f"{first.verdict}: {first.why}"
    )
