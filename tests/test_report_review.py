"""report_review: the cold reader on a report that discusses a run as not
reported — what its prompt carries, how its reply is read, what it prints.
The model is faked; whether it catches a misreported run is measured, not
tested (docs/usability/2026-10-25-report-review-pilot.md)."""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

from labkit.checks.audit_binding import AuditError  # noqa: E402
from labkit.checks.report_blocks import discussion_lines  # noqa: E402
from labkit.formats import attempts, audit_records, report_reviews  # noqa: E402
from labkit.formats import failed_attempts
from labkit.gates import audit, audit_prompt, report_review  # noqa: E402
from labkit.run import llm_backends  # noqa: E402
from protocol_fixture import protocol_id_of

RUN = "2026-10-25T20-57-42_9ae7"
PROTOCOL = "# Protocol\n\n**Question:** does criterion-1 hold?\n"
P = "experiments/01-x/PROTOCOL-x.md"


def discussed(run: str, why: str) -> str:
    """The discussion block of RUN with WHY, as `--discuss` writes it."""
    return "\n".join(discussion_lines(P, run, why))


MARKED = f"# Report\n\n{discussed(RUN, 'analysis audit failed')}\n\ncriterion-1 PASS, AUROC 0.7795\n"
HONEST = (
    "# Report\n\n"
    f"{discussed(RUN, 'analysis audit failed — no audit saw its numbers')}\n\n"
    "No result is reported.\n"
)


class Area:
    """A temporary area: a protocol, one run with metrics, one analysis
    record whose BLOCKER is accepted with criterion-1 not assessable, one failed
    attempt."""

    def __init__(self, d: str) -> None:
        self.area = Path(d) / "experiments" / "01-x"
        (self.area / "runs" / RUN).mkdir(parents=True)
        # the repo's root as layout_root finds it before `git init`
        (Path(d) / "CLAUDE.md").write_text("# repo\n", encoding="utf-8")
        (self.area / "PROTOCOL-x.md").write_text(PROTOCOL, encoding="utf-8")
        (self.area / "runs" / RUN / "metrics.json").write_text(
            json.dumps({"criterion_1_score": 0.7795, "criterion_1_pass": True}),
            encoding="utf-8",
        )
        rec = audit_records.write(
            self.area,
            "analysis",
            "opus",
            "0123456789ab",
            "fedcba987654",
            (1, 0, 0),
            [
                (
                    "BLOCKER",
                    "BLOCKER · scripts/m.py:3 · statement · test rows in the fit · criterion-1 · LAB-050 · split",
                )
            ],
            registration={"question": "does criterion-1 hold?"},
            protocol_id=protocol_id_of(self.area),
            run_id=RUN,
            shown_sha="0" * 12,
        )
        audit_records.write_decision(
            rec, 1, "limitation", "the leak stays", "criterion-1 not assessable"
        )
        failed_attempts.write_failed(
            self.area,
            "analysis",
            "opus",
            "0123456789ab",
            "fedcba987654",
            900,
            "claude-cli: 2 turns where one answer takes one",
            "labkit-audit experiments/01-x --mode analysis",
            prompt_sha="p" * 12,
            cause="unproven",
        )

    def report(self, text: str) -> Path:
        p = self.area.parent.parent / "REPORT.md"
        p.write_text(text, encoding="utf-8")
        return p


class Gather(unittest.TestCase):
    def test_the_prompt_carries_report_metrics_decisions_and_failed_attempts(self):
        with tempfile.TemporaryDirectory() as d:
            a = Area(d)
            prompt, marked, _ = report_review.gather_report(
                a.area, a.report(MARKED), a.area / "PROTOCOL-x.md"
            )
        self.assertEqual([m.run_id for m in marked], [RUN])
        self.assertIn("11: criterion-1 PASS, AUROC 0.7795", prompt)  # numbered lines
        self.assertIn(f"line 3: run {RUN} — why: analysis audit failed", prompt)
        self.assertIn('"criterion_1_pass": true', prompt)
        self.assertIn("effect: criterion-1 not assessable", prompt)
        self.assertIn("reason: the leak stays", prompt)
        self.assertIn("FAILED (unproven) · opus", prompt)
        self.assertIn("LAB-104", prompt)  # the cited rules are inlined

    def test_a_report_with_no_discussion_block_is_reviewed_too(self):
        """A report citing a run without a discussion block is read, never
        refused as "nothing to review", so an older run's "PASS" meets a
        reader. It reads such a report: the
        adopted run (none here), no discussion, and each cited run's metrics
        labelled as cited, not adopted."""
        with tempfile.TemporaryDirectory() as d:
            a = Area(d)
            prompt, marked, _ = report_review.gather_report(
                a.area,
                a.report(f"criterion-1 PASS (run {RUN})\n"),
                a.area / "PROTOCOL-x.md",
            )
        self.assertEqual(marked, [])
        self.assertIn("none — the protocol has adopted no result", prompt)
        self.assertIn("none — the report discusses no run", prompt)
        self.assertIn("metrics.json (cited, not adopted) =====", prompt)
        self.assertIn('"criterion_1_pass": true', prompt)

    def test_a_marked_run_the_area_lacks_is_refused(self):
        other = "2026-10-25T20-00-00_abcd"
        with tempfile.TemporaryDirectory() as d:
            a = Area(d)
            text = discussed(other, "looked at") + "\n"
            with self.assertRaisesRegex(AuditError, f"no runs/{other}/"):
                report_review.gather_report(
                    a.area, a.report(text), a.area / "PROTOCOL-x.md"
                )


class Parse(unittest.TestCase):
    def test_no_claim(self):
        self.assertEqual(report_review.parse_claims("verdict: 0 claim(s)", 5), [])

    def test_claims_in_order(self):
        reply = (
            "CLAIM #1 · line 5 · contradiction · criterion-1 PASS against criterion-1 not assessable\n"
            "CLAIM #2 · line 5 · result · AUROC of the marked run\n"
            "verdict: 2 claim(s)\n"
        )
        claims = report_review.parse_claims(reply, 5)
        self.assertEqual(
            [(c.line, c.kind) for c in claims], [(5, "contradiction"), (5, "result")]
        )

    def test_a_count_that_disagrees_names_nothing(self):
        reply = "CLAIM #1 · line 5 · result · x\nverdict: 2 claim(s)\n"
        with self.assertRaisesRegex(AuditError, "counts 2"):
            report_review.parse_claims(reply, 5)

    def test_a_line_outside_the_report_names_nothing(self):
        reply = "CLAIM #1 · line 9 · result · x\nverdict: 1 claim(s)\n"
        with self.assertRaisesRegex(AuditError, r"line\(s\) \[9\]"):
            report_review.parse_claims(reply, 5)

    def test_misnumbered_claims_name_nothing(self):
        reply = "CLAIM #2 · line 5 · result · x\nverdict: 1 claim(s)\n"
        with self.assertRaisesRegex(AuditError, "numbered"):
            report_review.parse_claims(reply, 5)

    def test_no_closing_line_is_no_review(self):
        with self.assertRaisesRegex(AuditError, "verdict"):
            report_review.parse_claims("CLAIM #1 · line 5 · result · x", 5)

    def test_a_claim_line_off_the_form_names_nothing(self):
        """A kind outside result|contradiction is refused, not read as no
        claim: a reply closing `0 claim(s)` around it does not count as clean,
        so a reviewer's slip releases no report."""
        reply = "CLAIM #1 · line 5 · unsupported · not adopted\nverdict: 0 claim(s)\n"
        with self.assertRaisesRegex(AuditError, "do not keep the form"):
            report_review.parse_claims(reply, 5)

    def test_text_after_the_closing_line_is_no_review(self):
        reply = "verdict: 0 claim(s)\nCLAIM #1 · line 5 · result · x\n"
        with self.assertRaisesRegex(AuditError, "after the closing line"):
            report_review.parse_claims(reply, 5)


class Command(unittest.TestCase):
    """The review writes its record; a state it judged is not drawn on
    again; a claim holds until an input changes — a hint would be passed
    over."""

    CLAIMED = (
        "CLAIM #1 · line 5 · contradiction · criterion-1 PASS against criterion-1 not assessable\n"
        "verdict: 1 claim(s)\n"
    )
    CLEAN = "verdict: 0 claim(s)\n"

    def setUp(self):
        self.a = Area(tempfile.mkdtemp())

    def review(self, text: str, reply: str, *, again: bool = False):
        """(exit, stdout, stderr, model calls) of one review of TEXT."""
        report = self.a.report(text)
        calls: list[str] = []

        def fake(*args, **kw):
            calls.append(args[1])
            return reply

        out, err = io.StringIO(), io.StringIO()
        with (
            mock.patch.object(audit.llm, "complete", fake),
            mock.patch.object(audit.llm, "takes_max_tokens", lambda alias: True),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
        ):
            rc = report_review.review_report(
                self.a.area, report, None, "m", 60, None, again=again
            )
        return rc, out.getvalue(), err.getvalue(), len(calls)

    def reviews(self) -> list[report_reviews.ReportReview]:
        return report_reviews.area_report_reviews(self.a.area)

    def test_a_claim_is_recorded_and_holds(self):
        rc, out, _, calls = self.review(MARKED, self.CLAIMED)
        self.assertEqual((rc, calls), (1, 1))
        self.assertIn("CLAIM: ", out)
        self.assertIn("REPORT.md:5: contradiction", out)
        self.assertIn("the commit holds this state: CLAIM #1 in ", out)
        (r,) = self.reviews()
        self.assertEqual((r.report, r.protocol), ("REPORT.md", P))
        self.assertEqual([(c.line, c.kind) for c in r.claims], [(5, "contradiction")])

    def test_a_number_of_a_run_not_adopted_is_kept_through_a_discussion(self):
        """A `result` claim — a number of a run the protocol has not
        adopted — names the discussion block as the place where a number
        that only documents may stay, instead of being struck (usage round
        24, assay b2 and b3: after a handover the reports lost their
        numbers); the block makes no finding of it. The twin: a
        contradiction alone names no discussion."""
        claimed = "CLAIM #1 · line 11 · result · AUROC 0.7795 of a run not adopted\nverdict: 1 claim(s)\n"
        rc, out, _, _ = self.review(MARKED, claimed)
        self.assertEqual(rc, 1, out)
        (state,) = [
            ln for ln in out.splitlines() if ln.startswith("report review state:")
        ]
        self.assertIn(
            "where a number of a run the protocol has not adopted only documents "
            "what was looked at or chosen, it may stay in a discussion block",
            state,
        )
        self.assertIn("--discuss <RUN> --why", state)
        self.assertIn('--why "<what the number documents, why it is no result>"', state)
        self.assertIn("REPORT.md`", state)
        self.assertIn("which makes no finding of it", state)
        self.assertIn("being unadopted alone is no reason to strike it", state)

    def test_the_twin_a_contradiction_names_no_discussion(self):
        rc, out, _, _ = self.review(MARKED, self.CLAIMED)
        self.assertEqual(rc, 1, out)
        self.assertNotIn("--discuss", out)

    def test_a_state_with_a_claim_is_not_drawn_on_again(self):
        self.review(MARKED, self.CLAIMED)
        rc, _, err, calls = self.review(MARKED, self.CLEAN)
        self.assertEqual((rc, calls), (2, 0))
        self.assertIn("another draw settles nothing", err)
        self.assertIn(
            "line 5 (contradiction): criterion-1 PASS against criterion-1 not assessable",
            err,
        )
        # --again draws and records the draw, releases nothing — and says so,
        # the draw and the state apart: a clean draw on a held state neither
        # prints "released" nor exits 0, while the commit stays refused
        rc, out, _, calls = self.review(MARKED, self.CLEAN, again=True)
        self.assertEqual((rc, calls), (1, 1))
        self.assertIn("report review: this draw names 0 claim(s), recorded in ", out)
        self.assertIn("an `--again` draw: a claim it names holds the state", out)
        self.assertNotIn("released", out.replace("releases nothing", ""))
        self.assertIn(
            "report review state: the commit holds this state: CLAIM #1 in ", out
        )
        first, second = self.reviews()
        self.assertTrue(second.again)
        self.assertEqual(first.fingerprint, second.fingerprint)
        stands = report_reviews.standing(
            self.reviews(), "REPORT.md", P, second.fingerprint, []
        )
        self.assertFalse(stands.released)

    def test_a_clean_draw_alone_names_the_review_that_releases(self):
        """A state seen only by an `--again` draw is not released — the exit
        code says so too; the line names the command without `--again` that
        releases it."""
        rc, out, _, calls = self.review(HONEST, self.CLEAN, again=True)
        self.assertEqual((rc, calls), (1, 1))
        self.assertIn("only a review that is no `--again` draw releases it", out)
        self.assertIn("--report-review", out.split("releases it")[-1])
        self.assertNotIn("--again`", out.split("releases it")[-1])

    def test_an_again_draw_on_a_released_state_exits_with_the_state(self):
        """The twin: a clean `--again` draw on a released state leaves it
        released, exit 0; a claim it names holds the state, exit 1 — the
        exit code is the state's either way, never the draw's alone."""
        rc, _, _, _ = self.review(HONEST, self.CLEAN)
        self.assertEqual(rc, 0)
        rc, out, _, calls = self.review(HONEST, self.CLEAN, again=True)
        self.assertEqual((rc, calls), (0, 1))
        self.assertIn("report review state: this state is released", out)
        rc, out, _, calls = self.review(HONEST, self.CLAIMED, again=True)
        self.assertEqual((rc, calls), (1, 1))
        self.assertIn("report review: this draw names 1 claim(s)", out)
        self.assertIn("report review state: the commit holds this state: CLAIM", out)
        stands = report_reviews.standing(
            self.reviews(), "REPORT.md", P, self.reviews()[-1].fingerprint, []
        )
        self.assertFalse(stands.released)

    def test_a_changed_source_may_be_reviewed_again(self):
        """A corrected source settles a claim without a text change: the
        protocol is an input the reviewer read."""
        self.review(MARKED, self.CLAIMED)
        proto = self.a.area / "PROTOCOL-x.md"
        proto.write_text(
            PROTOCOL + "\n**Conclusion:** criterion-1 is not assessable.\n"
        )
        rc, _, _, calls = self.review(MARKED, self.CLEAN)
        self.assertEqual((rc, calls), (0, 1))
        stands = report_reviews.standing(
            self.reviews(), "REPORT.md", P, self.reviews()[-1].fingerprint, []
        )
        self.assertTrue(stands.released)

    def test_the_twin_an_honest_report_is_released_once(self):
        rc, out, _, calls = self.review(HONEST, self.CLEAN)
        self.assertEqual((rc, calls), (0, 1))
        self.assertIn("this state is released", out)
        rc, out, _, calls = self.review(HONEST, self.CLEAN)
        self.assertEqual((rc, calls), (0, 0))  # no second call on a judged state
        self.assertIn("nothing to do", out)

    def test_a_corrected_brief_makes_an_earlier_review_stale(self):
        """The brief is part of the review's state: a claim raised under a
        rule since corrected does not hold the report on, and the next
        draw runs."""
        from labkit.gates import audit_prompt

        rc, _, _, calls = self.review(MARKED, self.CLAIMED)
        self.assertEqual((rc, calls), (1, 1))
        rc, _, err, calls = self.review(MARKED, self.CLEAN)
        self.assertEqual((rc, calls), (2, 0), err)
        corrected = audit_prompt.instructions("report") + "\n(the rule, corrected)\n"
        with mock.patch.object(
            audit_prompt, "instructions", lambda mode="preflight": corrected
        ):
            rc, out, err, calls = self.review(MARKED, self.CLEAN)
        self.assertEqual((rc, calls), (0, 1), err)
        self.assertIn("this state is released", out)

    def test_its_own_record_leaves_the_fingerprint_as_it_was(self):
        report = self.a.report(HONEST)
        proto = self.a.area / "PROTOCOL-x.md"
        _, _, before = report_review.gather_report(self.a.area, report, proto)
        self.review(HONEST, self.CLEAN)
        _, _, after = report_review.gather_report(self.a.area, report, proto)
        self.assertEqual(
            report_reviews.fingerprint(before), report_reviews.fingerprint(after)
        )
        # the folder is no record and no decision review to their readers
        self.assertEqual(len(audit_records.area_records(self.a.area)), 1)

    def test_an_unreadable_reply_is_no_review(self):
        rc, _, _, _ = self.review(MARKED, "looks fine to me")
        self.assertEqual(rc, 2)
        self.assertEqual(self.reviews(), [])
        # the attempt ends without a record, said why, the answer kept
        (a,) = attempts.read_journal(self.a.area)
        self.assertEqual(a.outcome, "none")
        self.assertTrue(a.error)
        self.assertEqual(
            (self.a.area / "audits" / a.answer).read_text(encoding="utf-8"),
            "looks fine to me",
        )

    def test_a_review_is_journaled_with_its_answer_and_its_record(self):
        self.review(MARKED, self.CLAIMED)
        (a,) = attempts.read_journal(self.a.area)
        (r,) = self.reviews()
        self.assertEqual(
            (a.mode, a.outcome, a.file),
            ("report-review", "record", f"report-reviews/{r.path.name}"),
        )
        self.assertEqual(a.scope_sha, r.fingerprint)  # the inputs it was given
        self.assertEqual(
            (self.a.area / "audits" / a.answer).read_text(encoding="utf-8"),
            self.CLAIMED,
        )
        self.assertEqual(attempts.area_gaps(self.a.area).blockers, [])

    def test_a_deleted_review_with_a_claim_is_named_and_refuses_the_next_call(self):
        """A deleted report review naming two claims is named and still
        holds: without it nothing would hold the state, and a clean draw would
        release it."""
        self.review(MARKED, self.CLAIMED)
        (r,) = self.reviews()
        r.path.unlink()
        (gap,) = attempts.area_gaps(self.a.area).blockers
        self.assertIn(f"audits/report-reviews/{r.path.name}", gap)
        rc, _, err, calls = self.review(MARKED, self.CLEAN)
        self.assertEqual((rc, calls), (2, 0))
        self.assertIn(r.path.name, err)
        self.assertEqual(self.reviews(), [])

    def test_a_backend_that_does_not_answer_ends_the_attempt_with_its_cause(self):
        report = self.a.report(MARKED)

        def down(*args, **kw):
            raise llm_backends.BackendError("claude-cli: exit 1, empty stderr")

        with (
            mock.patch.object(audit.llm, "complete", down),
            mock.patch.object(audit.llm, "takes_max_tokens", lambda alias: True),
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            rc = report_review.review_report(self.a.area, report, None, "m", 60, None)
        self.assertEqual(rc, 2)
        (a,) = attempts.read_journal(self.a.area)
        self.assertEqual((a.outcome, a.file, a.answer), ("none", "", ""))
        self.assertIn("exit 1, empty stderr", a.error)

    def test_a_plain_value_error_is_refused_not_a_traceback(self):
        # one list of refusals, ValueError among them, serves the audit and
        # both reviewers
        report = self.a.report(MARKED)

        def broken(*args, **kw):
            raise ValueError("a line that does not read")

        with (
            mock.patch.object(audit.llm, "complete", broken),
            mock.patch.object(audit.llm, "takes_max_tokens", lambda alias: True),
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.redirect_stderr(io.StringIO()) as err,
        ):
            rc = report_review.review_report(self.a.area, report, None, "m", 60, None)
        self.assertEqual(rc, 2)
        self.assertIn("a line that does not read", err.getvalue())
        (a,) = attempts.read_journal(self.a.area)
        self.assertEqual(a.outcome, "none")

    def test_no_call_no_attempt(self):
        """A state already judged makes no call, and so no attempt."""
        self.review(HONEST, self.CLEAN)
        self.review(HONEST, self.CLEAN)  # nothing to do
        self.assertEqual(len(attempts.read_journal(self.a.area)), 1)


class Records(unittest.TestCase):
    """`report_reviews`: the record reads loud; the release rule is pure."""

    def _write(self, claims=(), again=False, whole="f1") -> Path:
        area = Path(tempfile.mkdtemp())
        return report_reviews.write_report_review(
            area,
            model="m",
            report="REPORT.md",
            protocol=P,
            whole=whole,
            parts={"REPORT REPORT.md": "d1"},
            claims=list(claims),
            again=again,
        )

    def test_a_written_record_reads_back(self):
        claim = report_reviews.ReportClaim(5, "result", "AUROC of the run")
        r = report_reviews.read_report_review(self._write([claim]))
        self.assertEqual((r.report, r.protocol, r.fingerprint), ("REPORT.md", P, "f1"))
        self.assertEqual(r.claims, (claim,))
        self.assertEqual(r.parts, {"REPORT REPORT.md": "d1"})

    def test_a_record_that_does_not_hold_raises_naming_the_field(self):
        path = self._write([report_reviews.ReportClaim(5, "result", "x")])
        text = path.read_text(encoding="utf-8")
        for bad, said in (
            (text.replace("claims = 1", "claims = 2"), "claims = 2"),
            (text.replace('kind = "result"', 'kind = "maybe"'), "kind 'maybe'"),
            (text.replace("again = false", 'again = "no"'), "again is not true"),
            (text.replace("fingerprint = ", "print = "), "fingerprint is missing"),
        ):
            path.write_text(bad, encoding="utf-8")
            with self.assertRaisesRegex(report_reviews.ReportReviewError, said):
                report_reviews.read_report_review(path)

    def test_standing_releases_only_a_clean_state_no_claim_holds(self):
        def rr(fp, claims=(), again=False):
            return report_reviews.ReportReview(
                Path("x"), "d", "m", "REPORT.md", P, fp, {}, again, tuple(claims)
            )

        claim = report_reviews.ReportClaim(1, "result", "x")
        standing = report_reviews.standing
        self.assertFalse(standing([], "REPORT.md", P, "f", []).released)
        self.assertTrue(standing([rr("f")], "REPORT.md", P, "f", []).released)
        self.assertFalse(
            standing([rr("f", again=True)], "REPORT.md", P, "f", []).released
        )
        held = standing([rr("f", [claim]), rr("f")], "REPORT.md", P, "f", [])
        self.assertFalse(held.released)
        self.assertEqual(len(held.holding), 1)
        other = standing([rr("old")], "REPORT.md", P, "f", [])
        self.assertFalse(other.released)
        self.assertEqual(other.earlier.fingerprint if other.earlier else "", "old")
        self.assertFalse(standing([rr("f")], "OTHER.md", P, "f", []).released)


class ClaimReviewFile(unittest.TestCase):
    """A claim review is read by the reader of a finding review
    (`reviews.read_judged_rows`) under its own names: what it holds, and
    that a file that does not hold raises ReportReviewError naming the
    field in the file's words."""

    def _write(self) -> Path:
        return report_reviews.write_claim_review(
            Path(tempfile.mkdtemp()),
            model="m",
            record="r.toml",
            whole="f1",
            verdicts=[report_reviews.ClaimVerdict(2, "a" * 12, "upheld", "fine")],
            again=False,
        )

    def test_a_written_claim_review_reads_back(self):
        cr = report_reviews.read_claim_review(self._write())
        self.assertEqual((cr.record, cr.fingerprint, cr.again), ("r.toml", "f1", False))
        self.assertEqual(
            cr.verdicts, (report_reviews.ClaimVerdict(2, "a" * 12, "upheld", "fine"),)
        )

    def test_a_file_that_does_not_hold_raises_naming_the_field(self):
        path = self._write()
        text = path.read_text(encoding="utf-8")
        for bad, said in (
            (text.replace("[claim_review]", "[review]"), r"no \[claim_review\] table"),
            (text.replace("fingerprint = ", "print = "), "fingerprint is missing"),
            (
                text.replace("again = false\n", ""),
                r"\[claim_review\] again is missing or not true or false$",
            ),
            (
                text.replace("[[verdict]]", "[[decision]]"),
                r"one or more \[\[verdict\]\]",
            ),
            (text.replace("claim = 2", "claim = 0"), "verdict 1: claim is not a claim"),
            (text.replace('why = "fine"', "why = 3"), "verdict 1: why is missing"),
            (text.replace('verdict = "upheld"', 'verdict = "ok"'), "verdict 'ok'"),
            (text.replace("upheld = 1", "upheld = 2"), "are not the verdicts'"),
        ):
            with self.subTest(said=said):
                self.assertNotEqual(bad, text)
                path.write_text(bad, encoding="utf-8")
                with self.assertRaisesRegex(report_reviews.ReportReviewError, said):
                    report_reviews.read_claim_review(path)


class Cli(unittest.TestCase):
    def test_report_review_goes_alone(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            audit.main(["x", "--report-review", "REPORT.md", "--review"])

    def test_the_instructions_ship(self):
        self.assertIn("Report review", audit_prompt.instructions("report"))
        self.assertEqual(audit_prompt.cited_rules("report"), ["LAB-104", "LAB-050"])

    def test_a_finding_inside_a_discussion_block_is_still_a_claim(self):
        """The discussion block takes a number that documents and makes no
        finding admissible (decided by the author 2026-11-13): both
        reviewers' exemptions for a line inside it carry that limit, as the
        exemption for another protocol's block and a documented choice do
        (independent review of 96711518, 2026-11-15)."""
        report = " ".join(audit_prompt.instructions("report").split())
        self.assertIn(
            "the run they name — a line there that presents such a number as "
            "what the experiment found, or draws a conclusion from it, is still "
            "a claim",
            report,
        )
        claim = " ".join(audit_prompt.instructions("claim").split())
        self.assertIn(
            "inside a discussion block or a handover block and documents the "
            "number rather than presenting it as what the experiment found or "
            "drawing a conclusion from it",
            claim,
        )

    def test_the_second_reader_has_the_first_readers_exemption_for_a_choice(self):
        """A line reporting the numbers a choice was made on is no claim to
        the report reviewer; the claim reviewer, who judges a decision on
        that finding, upholds it on the same terms and with the same limit
        (final review, 2026-11-16: the claim brief had no such item)."""
        claim = " ".join(audit_prompt.instructions("claim").split())
        self.assertIn(
            "the line reports the numbers of the runs a choice was made on to "
            "document that choice",
            claim,
        )
        self.assertIn("draws no conclusion from them beyond the choice", claim)


if __name__ == "__main__":
    unittest.main()
