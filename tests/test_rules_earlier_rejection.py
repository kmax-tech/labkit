"""Rule tests of the earlier rejection: a decision that replaces one a second
reviewer rejected keeps the rejection in view — the rule
(`reviews.rejected_earlier`), the line the protocol and the report carry
(`finding_limits.earlier_rejection_line`), the check of that line
(`result_render.earlier_rejection_gaps`) and report-check's warning
(`report_decisions.check_earlier_rejections_shown`), each from records and
reviews in memory, its violation and its valid twin (docs/architecture.md,
"Checks and their tests"). The commands that carry it end to end:
`tests/test_earlier_rejection_scenario.py`.
"""

from __future__ import annotations

import unittest

import pytest

from check_guards import pure_call
from labkit.checks import result_render
from labkit.formats import finding_limits, reviews
from labkit.formats.gate import BLOCKER, GUARANTEED, TECHNICAL_RULE, WARNING
from labkit.gates.report_decisions import check_earlier_rejections_shown
from state_fixture import AREA
from test_rules_report_decisions import LAB_015, TEXT, finding, record, review

pytestmark = pytest.mark.rule

#: the decision the reviewer rejected, before the finding was decided again
BEFORE = finding(BLOCKER, "limitation", effect=finding_limits.EFFECT_STANDS)
#: the review file as `test_rules_report_decisions.review` places it
REVIEW_FILE = "audits/reviews/r.toml"


class TheRejectionOfAnEarlierDecision(unittest.TestCase):
    """`reviews.rejected_earlier`: a `rejected` verdict on a decision other
    than the one the finding stands at now."""

    def test_a_rejection_of_an_earlier_decision_is_named(self):
        rec = record(finding(BLOCKER, "false-positive"))
        rejecting = review(rec, reviews.REJECTED, of=BEFORE)
        (got,) = pure_call(
            reviews.rejected_earlier, rec, 1, [rejecting, review(rec, reviews.UPHELD)]
        )
        self.assertEqual(got, (rejecting, rejecting.decisions[0]))

    def test_the_twin_a_rejection_of_the_decision_now_is_not_earlier(self):
        rec = record(finding(BLOCKER, "false-positive"))
        self.assertEqual(
            pure_call(
                reviews.rejected_earlier, rec, 1, [review(rec, reviews.REJECTED)]
            ),
            [],
        )

    def test_the_twin_insufficient_and_upheld_on_an_earlier_decision_are_none(self):
        rec = record(finding(BLOCKER, "false-positive"))
        for verdict in (reviews.INSUFFICIENT, reviews.UPHELD):
            with self.subTest(verdict=verdict):
                self.assertEqual(
                    pure_call(
                        reviews.rejected_earlier,
                        rec,
                        1,
                        [review(rec, verdict, of=BEFORE)],
                    ),
                    [],
                )


class TheLine(unittest.TestCase):
    """The line names the finding, each rejecting review file with its
    reviewer's why, and the decision since."""

    def test_the_label_and_the_value(self):
        rec = record(finding(BLOCKER, "fixed"))
        self.assertEqual(
            finding_limits.earlier_rejection_label(rec, 1),
            f"Earlier decision rejected (audit {rec.path.stem} #1)",
        )
        self.assertEqual(
            finding_limits.earlier_rejection_line(
                rec.findings[0],
                [("audits/a.toml", "not\n shown"), ("audits/b.toml", "still not")],
            ),
            "a second reviewer rejected an earlier decision on this finding "
            '(audits/a.toml: "not shown"; audits/b.toml: "still not"); decided '
            "since: fixed — the column is a constant",
        )


class ReportCheckWarns(unittest.TestCase):
    """`check_earlier_rejections_shown`: an upheld decision that replaced a
    rejected one leaves with a WARNING — `false-positive`, `fixed` and
    `limitation`, every decided status (`findings.DECIDED`)."""

    def _warned(self, rec, *found: reviews.Review) -> list:
        return pure_call(
            check_earlier_rejections_shown, rec, list(found), text=TEXT, area=AREA
        )

    def test_an_upheld_decision_after_a_rejection_warns(self):
        for status in ("false-positive", "fixed", "limitation"):
            with self.subTest(status=status):
                now = finding(BLOCKER, status, effect=finding_limits.EFFECT_STANDS)
                rec = record(now)
                (f,) = self._warned(
                    rec,
                    review(
                        rec,
                        reviews.REJECTED,
                        of=BEFORE
                        if status != "limitation"
                        else finding(BLOCKER, "false-positive"),
                    ),
                    review(rec, reviews.UPHELD),
                )
                self.assertEqual(
                    (f.grade, f.evidence_kind, f.rule), (WARNING, GUARANTEED, LAB_015)
                )
                self.assertEqual(
                    f.text,
                    f"audit {rec.path.stem} #1: decided {status} after a second "
                    f"reviewer rejected an earlier decision on it ({REVIEW_FILE}) — "
                    f"released by the review of the decision as it stands; the "
                    f"protocol and the report show the rejection",
                )

    def test_the_twin_no_rejection_or_no_upholding_review_warns_nothing(self):
        rec = record(finding(BLOCKER, "false-positive"))
        self.assertEqual(self._warned(rec, review(rec, reviews.UPHELD)), [])
        # not upheld now: the decision is held by the review checks, not warned
        self.assertEqual(
            self._warned(rec, review(rec, reviews.REJECTED, of=BEFORE)), []
        )


class TheLineIsChecked(unittest.TestCase):
    """`result_render.earlier_rejection_gaps` through `render_gaps`: the line
    is held by equality, missing, differing or stray. Called directly, as in
    `tests/test_result_render.py`: the field parser reads the package's
    protocol template."""

    LABEL = "Earlier decision rejected (audit a #1)"
    VALUE = (
        "a second reviewer rejected an earlier decision on this finding (audits/r.toml: "
        '"no"); decided since: false-positive — misread'
    )
    EXPECTED = result_render.Rendering(
        "criterion_1_pass = True (run r1)",
        (),
        None,  # the section's check reads no question and no answer
        None,
        ((LABEL, VALUE),),
    )
    RESULTS = "- **Recorded results:** criterion_1_pass = True (run r1)\n"

    def test_a_missing_or_differing_line_is_a_gap(self):
        (gap,) = result_render.render_gaps(self.RESULTS, self.EXPECTED)
        self.assertEqual((gap.grade, gap.rule), (BLOCKER, TECHNICAL_RULE))
        self.assertTrue(gap.text.startswith(f'no "{self.LABEL}" line'), gap.text)
        (gap,) = result_render.render_gaps(
            self.RESULTS + f"- **{self.LABEL}:** something else\n",
            self.EXPECTED,
        )
        self.assertTrue(gap.text.startswith(f'"{self.LABEL}" differs'), gap.text)

    def test_a_stray_line_is_a_gap(self):
        bare = result_render.Rendering(self.EXPECTED.recorded_results, (), None, None)
        (gap,) = result_render.render_gaps(
            self.RESULTS + f"- **{self.LABEL}:** {self.VALUE}\n",
            bare,
        )
        self.assertIn("names an earlier rejection no covering record", gap.text)

    def test_the_twin_the_line_as_rendered_passes(self):
        self.assertEqual(
            result_render.render_gaps(
                self.RESULTS + f"- **{self.LABEL}:** {self.VALUE}\n",
                self.EXPECTED,
            ),
            [],
        )
