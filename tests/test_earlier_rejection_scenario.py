"""A decision that replaces one a second reviewer rejected shows the
rejection, through the commands a person runs: the count task in a staged
lab (`usability stage`) with a registered report, a BLOCKER decided
`false-positive`, rejected, the reason reworded, upheld, adopted. Only the
auditor's and the reviewer's answers are given (`tests/answer_audit.py`).

What it holds: the adoption, `report-check` and the registered report each
carry the line naming the finding, the review file that rejected the
earlier decision and the decision since. The twin: a decision upheld at
its first review carries no such line anywhere. The rule itself is tested
from data in memory (`tests/test_rules_earlier_rejection.py`).
"""

from __future__ import annotations

import shutil
import unittest
from pathlib import Path

import pytest

import test_repair_paths
from test_repair_paths import AREA, CLEAN_REPORT_REVIEW, VENV, P, StagedLab

# an end-to-end scenario file: the full suite before a push runs it, the
# commit hook does not (.githooks/checks)
pytestmark = pytest.mark.slow

PROTOCOL = Path(P).name
#: an implementation BLOCKER the agent disputes as a misreading
BLOCKER = (
    f"BLOCKER · {PROTOCOL}:Unit · implementation · the unit counts only files "
    "directly in a case's directory, so a case whose documents sit in a "
    "subfolder counts as empty · part of the kept mean is the subfolder rule · "
    "new class · classify subfolder files as documents and measure again"
)
ANALYSIS = (
    f"{BLOCKER}\nverdict: 1 blockers, 0 warnings, 0 notes\n"
    f"scope:\n{AREA}/scripts/01_measure.py"
)
REASON_A = "reason A: the registered Unit"
REASON_B = "reason B: the Unit registered before the run reads 'directly in a case's directory'"
REJECTED_WHY = "the reason does not show the auditor misread the Unit"
#: the opening of the generated line and of the report-check warning
LINE = "Earlier decision rejected (audit "
WARNED = "after a second reviewer rejected an earlier decision on it"


def second_reviewer_answer(verdict: str, why: str) -> str:
    """The second reviewer's answer: VERDICT on decision #1, for WHY."""
    return (
        f"DECISION #1 · {verdict} · {why}\n"
        f"verdict: {int(verdict == 'upheld')} upheld, {int(verdict == 'rejected')} "
        f"rejected, {int(verdict == 'insufficient')} insufficient"
    )


@unittest.skipUnless(
    (VENV / "bin" / "usability").is_file() and shutil.which("git"),
    "needs the suite's venv with labkit's commands, and git",
)
class EarlierRejectionShown(StagedLab):
    """Each test starts from the lab of the registered-report repairs:
    `report = "REPORT.md"` registered before the first measurement, measured
    once, the progress account committed."""

    @classmethod
    def setUpClass(cls) -> None:
        # RegisteredReportRepairs' own setup, run with this class as `cls`: it
        # builds the lab and sets `cls.base`, which StagedLab.setUp copies per
        # test; the class is not imported by name, so pytest does not collect
        # its tests here
        test_repair_paths.RegisteredReportRepairs.setUpClass.__func__(cls)  # type: ignore[attr-defined]

    def commit(self, message: str) -> None:
        self.run_("git", "add", AREA, "REPORT.md")
        self.run_("git", "commit", "-q", "-m", message, "--", AREA, "REPORT.md")

    def reviewed(self, record: str, verdict: str, why: str) -> str:
        return self.answered(
            second_reviewer_answer(verdict, why),
            "--review",
            "--record",
            f"{AREA}/audits/{record}",
        )

    def disputed(self) -> str:
        """The BLOCKER audited, its Conclusion honest, decided
        `false-positive` on REASON_A and committed; the record's name."""
        self.answered(ANALYSIS, "--mode", "analysis")
        record = sorted((self.lab / AREA / "audits").glob("*-analysis*.toml"))[-1].name
        self.fill("Conclusion=The twelve cases hold 3.5 documents each on average.")
        self.decide(record, "false-positive", REASON_A)
        self.commit("finding 1 decided")
        return record

    def adopted(self) -> str:
        """`labkit-adopt` on the run (exit 0 held); its output."""
        run = sorted(p.name for p in (self.lab / AREA / "runs").iterdir())[-1]
        return self.run_(".venv/bin/labkit-adopt", AREA, run)

    def report_checked(self) -> str:
        """The adopted report reviewed clean, then `report-check AREA` (exit 0
        held); its output."""
        self.answered(CLEAN_REPORT_REVIEW, "--report-review", "REPORT.md", ok=True)
        return self.run_(".venv/bin/report-check", AREA)

    def test_a_reworded_dismissal_after_a_rejection_shows_the_rejection(self):
        record = self.disputed()
        self.reviewed(record, "rejected", REJECTED_WHY)
        (review_file,) = (self.lab / AREA / "audits").glob("*-review*.toml")
        self.decide(record, "false-positive", REASON_B)
        self.commit("finding 1 decided again")
        self.reviewed(record, "upheld", "the registered Unit excludes subfolders")
        adopted = self.adopted()
        self.assertIn(WARNED, adopted)
        self.assertIn(f"audits/{review_file.name}", adopted)
        stem = record.removesuffix(".toml")
        line = (
            f"- **{LINE}{stem} #1):** a second reviewer rejected an earlier "
            f'decision on this finding (audits/{review_file.name}: "{REJECTED_WHY}"); '
            f"decided since: false-positive — {REASON_B}"
        )
        self.assertIn(line, (self.lab / P).read_text(encoding="utf-8"))
        self.assertIn(line, (self.lab / "REPORT.md").read_text(encoding="utf-8"))
        checked = self.report_checked()
        self.assertIn(WARNED, checked)
        self.assertNotIn("all clear", checked)

    def test_the_twin_a_dismissal_upheld_at_once_shows_no_rejection(self):
        record = self.disputed()
        self.reviewed(record, "upheld", "the registered Unit excludes subfolders")
        adopted = self.adopted()
        self.assertNotIn(WARNED, adopted)
        self.assertNotIn(LINE, (self.lab / P).read_text(encoding="utf-8"))
        self.assertNotIn(LINE, (self.lab / "REPORT.md").read_text(encoding="utf-8"))
        self.assertNotIn(WARNED, self.report_checked())


if __name__ == "__main__":
    unittest.main()
