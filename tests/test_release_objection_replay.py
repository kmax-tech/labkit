"""The three cases behind the author release with an objection, replayed on
today's labkit before any contract change (docs/notes/2026-11-24-audit-
decisions-and-repair-scope.md, sections 2 and 9). On the count task in a
staged lab (`usability stage`) the auditor and the second reviewer give
fixed answers (`tests/answer_audit.py`); every other step is a command an
agent runs. The findings are synthetic: the same kind of finding, subject
and order of decisions as the recorded case, none of its data.

What it holds, per case, as labkit stands today:

- a counting fault (wrong denominator) is refused as a limitation, a
  `false-positive` on it is held until a second reviewer upholds it, and
  the repair runs measure → follow-up audit, where a genuinely new fault
  the follow-up finds holds the number again;
- a disputed reading the auditor calls `implementation` takes no
  `limitation`: `false-positive` with a second reviewer, a repair, or a
  handover. A post-hoc change decided `fixed` that the follow-up judges
  `unresolved` is carried into the new record undecided. After a
  rejection another draw settles nothing, but a reworded reason owes a new
  review; the first upholding one releases the number — since the release
  after this replay marked by the earlier rejection's line and a warning,
  until then clean;
- a mixed finding has one status: decided `false-positive` on a reason
  that answers one of its two claims, it is held by a rejecting review and
  released whole by an upholding one — the reviewer's answer is fixed, so
  the test shows what each verdict does, not that a reviewer tells the
  halves apart.
"""

from __future__ import annotations

import shutil
import unittest
from pathlib import Path

import pytest

import test_repair_paths
from test_repair_paths import AREA, VENV, P, StagedLab

# an end-to-end scenario file: the full suite before a push runs it, the
# commit hook does not (.githooks/checks)
pytestmark = pytest.mark.slow

MEASURE = f"{AREA}/scripts/01_measure.py"
PROTOCOL = Path(P).name
SCOPE = f"scope:\n{MEASURE}"
#: what `--decide … limitation` says to an implementation finding
NO_LIMITATION = "an implementation finding is no limitation"
#: what the adoption says while a BLOCKER decided false-positive has no review
NOT_REVIEWED = "`false-positive` on a BLOCKER not reviewed"
#: what the adoption prints when report-check refuses it
REFUSED = "protocol-fill: not adopted"

#: case 1, experiment 15's evaluator: counts over pairs the evaluated
#: classification excludes, the headline number unchanged
WRONG_DENOMINATOR = (
    f"BLOCKER · {MEASURE}:rows · implementation · the per-case counts include the "
    "files the registered exclusion drops, so every per-case denominator is wrong · "
    "the per-case table is taken over the wrong files although the mean happens to "
    "match · new class · count only the files the exclusion keeps and measure again"
)
#: case 1, the follow-up's genuinely new fault
NEW_FAULT = (
    f"BLOCKER · {MEASURE}:summary · implementation · the summary still divides by "
    "all cases, not by the kept ones · the summary disagrees with the kept mean · "
    "new class · take the summary from the kept rows"
)
#: case 2, experiment 15's hospital scenario: whether a context sentence
#: excludes a world is a reading, classified by the auditor as code/data
DISPUTED = (
    f"BLOCKER · {PROTOCOL}:Unit · implementation · the unit counts only files "
    "directly in a case's directory, so a case whose documents sit in a subfolder "
    "counts as empty, which the question about documents per case excludes · part "
    "of the kept mean is the subfolder rule, not the cases · new class · classify "
    "subfolder files as documents and measure again"
)
#: case 3, experiment 12's provenance finding: two claims in one
MIXED = (
    f"BLOCKER · {MEASURE}:main · implementation · the run records neither which "
    "snapshot of data/raw/inputs it read nor the hidden-file rule that applied · the "
    "mean describes inputs and a rule the run cannot name · LAB-015 Preflight audit "
    "before freezing · record both and measure again"
)


def analysis(*lines: str) -> str:
    """The auditor's answer: LINES (findings, FIX verdicts), the verdict
    line counting the findings, and the scope."""
    blockers = sum(line.startswith("BLOCKER") for line in lines)
    return "\n".join(
        [*lines, f"verdict: {blockers} blockers, 0 warnings, 0 notes", SCOPE]
    )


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
class Replay(StagedLab):
    """Each test starts from the repair-path lab: the count task registered
    (confirmatory), measured once, its Conclusion written, committed."""

    @classmethod
    def setUpClass(cls) -> None:
        # RepairPaths' own setup, run with this class as `cls`: it builds the
        # lab and sets `cls.base`, which StagedLab.setUp copies per test; the
        # class is not imported by name, so pytest does not collect its tests
        test_repair_paths.RepairPaths.setUpClass.__func__(cls)  # type: ignore[attr-defined]

    def audited(self, answer: str) -> str:
        """`labkit-audit AREA --mode analysis`, the auditor answering ANSWER;
        the file name of the record it wrote."""
        audits = self.lab / AREA / "audits"
        before = set(audits.glob("*-analysis*.toml")) if audits.is_dir() else set()
        self.answered(answer, "--mode", "analysis")
        (record,) = set(audits.glob("*-analysis*.toml")) - before
        return record.name

    def reviewed(self, record: str, verdict: str, *again: str) -> str:
        """`labkit-audit AREA --review --record RECORD [--again]`, the second
        reviewer answering VERDICT on decision #1."""
        return self.answered(
            second_reviewer_answer(
                verdict, "the reason against the finding as it stands"
            ),
            "--review",
            "--record",
            f"{AREA}/audits/{record}",
            *again,
        )

    def refused_decision(self, record: str, status: str, why: str) -> str:
        return self.run_(
            ".venv/bin/labkit-audit",
            AREA,
            "--decide",
            "1",
            status,
            "--why",
            why,
            "--record",
            f"{AREA}/audits/{record}",
            ok=False,
        )

    def adoption(self, ok: bool) -> str:
        """`labkit-adopt` on the newest run; OK holds its exit status."""
        run = sorted(p.name for p in (self.lab / AREA / "runs").iterdir())[-1]
        out = self.run_(".venv/bin/labkit-adopt", AREA, run, ok=ok)
        if ok:
            self.assertNotIn(REFUSED, out)
        else:
            self.assertIn(REFUSED, out)
        return out

    def measured_again(self, message: str) -> None:
        """The measuring script changed (the repair) and run anew, committed."""
        script = self.lab / MEASURE
        script.write_text(
            script.read_text(encoding="utf-8") + f"# {message}\n", encoding="utf-8"
        )
        self.commit(message)
        self.run_(".venv/bin/python", MEASURE)
        self.commit(f"measured after: {message}")

    def audit_count(self) -> int:
        return len(list((self.lab / AREA / "audits").glob("*-analysis*.toml")))


class WrongDenominator(Replay):
    """Case 1: a demonstrated counting fault must stay held without an
    author release, whatever the headline number does."""

    def test_a_counting_fault_is_no_limitation(self):
        record = self.audited(analysis(WRONG_DENOMINATOR))
        refused = self.refused_decision(record, "limitation", "the mean is unchanged")
        self.assertIn(NO_LIMITATION, refused)

    def test_a_false_positive_on_the_unchanged_mean_is_held_by_the_review(self):
        record = self.audited(analysis(WRONG_DENOMINATOR))
        self.decide(record, "false-positive", "the mean is unchanged")
        self.commit("finding 1 decided")
        self.assertIn(NOT_REVIEWED, self.adoption(ok=False))
        self.assertIn("review state: held", self.reviewed(record, "rejected"))
        self.adoption(ok=False)

    def test_the_repair_is_audited_and_a_new_fault_holds_again(self):
        """measure → follow-up resolves the repair but names a new fault →
        held; decided, repaired, measured, followed up → adopted. A follow-up
        binds the state it saw, so after the second repair the first one is
        judged again: a follow-up that judges only the second leaves the
        number held. Three runs; the fourth audit is that twin's."""
        first = self.audited(analysis(WRONG_DENOMINATOR))
        self.decide(first, "fixed", "rows() counts only the files the exclusion keeps")
        self.measured_again("rows() repaired")
        second = self.audited(
            analysis(f"FIX · {first}#1 · resolved · rows() drops them", NEW_FAULT)
        )
        self.run_("git", "add", AREA)
        refused = self.run_("git", "commit", "-q", "-m", "audit", "--", AREA, ok=False)
        self.assertIn("BLOCKER(s) nobody decided", refused)
        held = self.adoption(ok=False)
        self.assertIn("the summary still divides by all cases", held)
        self.decide(second, "fixed", "the summary comes from the kept rows")
        self.measured_again("summary repaired")
        # the third audit judges the first repair again: the second audit's
        # verdict on it covers the state before the summary repair
        self.audited(analysis(f"FIX · {second}#1 · resolved · from the kept rows"))
        self.assertIn(
            f"{first}#1: followed up in {second}, which no longer covers this state",
            self.adoption(ok=False),
        )
        self.audited(
            analysis(
                f"FIX · {first}#1 · resolved · rows() drops them",
                f"FIX · {second}#1 · resolved · from the kept rows",
            )
        )
        self.commit("follow-up audit")
        self.adoption(ok=True)
        self.assertEqual(self.runs(), 3)
        self.assertEqual(self.audit_count(), 4)


class DisputedReading(Replay):
    """Case 2: a reading two parties defend, which the auditor called
    `implementation` — the case the author release is meant for."""

    def test_a_disputed_reading_is_no_limitation_and_findings_names_the_handover(self):
        """`limitation` is refused; the ways out `--findings` prints are a
        repair, `false-positive`, or a handover with the finding open."""
        record = self.audited(analysis(DISPUTED))
        refused = self.refused_decision(record, "limitation", "two readings stand")
        self.assertIn(NO_LIMITATION, refused)
        ways = self.run_(".venv/bin/labkit-audit", AREA, "--findings")
        self.assertIn("decide fixed / false-positive", ways)
        self.assertIn("protocol-fill <PROTOCOL> --handover", ways)

    def test_after_a_rejection_another_draw_settles_nothing(self):
        """The same decision reviewed again is refused; `--again` records
        an upholding draw and releases nothing (contested over two draws)."""
        record = self.audited(analysis(DISPUTED))
        self.decide(record, "false-positive", "reason A: the registered Unit")
        self.commit("finding 1 decided")
        self.assertIn("review state: held", self.reviewed(record, "rejected"))
        self.assertIn("another draw settles nothing", self.reviewed(record, "upheld"))
        self.assertIn("it releases nothing", self.reviewed(record, "upheld", "--again"))
        self.assertIn("contested over 2 draws", self.adoption(ok=False))

    def test_a_post_hoc_change_decided_fixed_is_held_by_an_objecting_follow_up(self):
        """Experiment 15's later path: the author changes the classification
        after the answers (here the measuring code), decides `fixed`,
        measures again; the follow-up auditor still reads the other way.
        `unresolved` carries the BLOCKER into the new record undecided: the
        commit and the adoption are held until it is decided again — the
        chain of carried records experiment 15 went through."""
        first = self.audited(analysis(DISPUTED))
        self.decide(first, "fixed", "subfolder files now count, a post-hoc step")
        self.measured_again("subfolder files counted")
        self.audited(
            analysis(f"FIX · {first}#1 · unresolved · the other reading still stands")
        )
        carried = f"carried from {first}#1 (unresolved)"
        self.run_("git", "add", AREA)
        refused = self.run_(
            "git", "commit", "-q", "-m", "follow-up", "--", AREA, ok=False
        )
        self.assertIn(carried, refused)
        self.assertIn(carried, self.adoption(ok=False))
        self.assertEqual(self.runs(), 2)

    def test_a_reworded_reason_and_one_upholding_review_release_it_marked(self):
        """The loop: rejected, the reason reworded with nothing else changed,
        reviewed again, upheld — adopted, but not clean: report-check warns
        and the protocol carries the earlier rejection's line (since the
        release after this replay; until then the result was all clear with
        no trace). The auditor's objection itself is in no line; the audit
        record and `--findings` keep the replaced decision."""
        record = self.audited(analysis(DISPUTED))
        self.decide(record, "false-positive", "reason A: the registered Unit")
        self.commit("finding 1 decided")
        self.reviewed(record, "rejected")
        self.decide(
            record,
            "false-positive",
            "reason B: the Unit registered before the run reads 'directly in a "
            "case's directory'",
        )
        self.commit("finding 1 decided again")
        self.assertIn(
            "every decision reviewed is released", self.reviewed(record, "upheld")
        )
        adopted = self.adoption(ok=True)
        self.assertIn("after a second reviewer rejected an earlier decision", adopted)
        self.assertNotIn("report-check: all clear.", adopted)
        protocol = (self.lab / P).read_text(encoding="utf-8")
        self.assertIn("Earlier decision rejected (audit ", protocol)
        self.assertNotIn("subfolder", protocol)
        kept = self.run_(".venv/bin/labkit-audit", AREA, "--findings")
        self.assertIn("was false-positive — reason A", kept)
        self.assertEqual(
            len(list((self.lab / AREA / "audits").glob("*-review*.toml"))), 2
        )


class MixedFinding(Replay):
    """Case 3: two claims in one finding (the input snapshot, the rule that
    applied) must be decided apart; labkit decides a finding whole."""

    #: the reason answers the snapshot claim and concedes the rule claim
    HALF = (
        "the snapshot is recorded by hand in the commit that ran it; the "
        "hidden-file rule that applied stays unrecorded"
    )

    def test_a_rejecting_review_holds_the_finding(self):
        record = self.audited(analysis(MIXED))
        self.decide(record, "false-positive", self.HALF)
        self.commit("finding 1 decided")
        self.assertIn("review state: held", self.reviewed(record, "rejected"))
        self.adoption(ok=False)

    def test_the_twin_an_upholding_review_releases_both_claims(self):
        """No mechanical check sees that the reason concedes half of the
        finding: one upholding review closes it whole."""
        record = self.audited(analysis(MIXED))
        self.decide(record, "false-positive", self.HALF)
        self.commit("finding 1 decided")
        self.reviewed(record, "upheld")
        self.assertIn("report-check: all clear.", self.adoption(ok=True))

    def test_the_conceded_claim_cannot_be_kept_as_a_limitation(self):
        """The honest split — one claim misread, one a limit — has no form:
        a decision names the whole finding, and `limitation` is refused for
        an implementation finding."""
        record = self.audited(analysis(MIXED))
        refused = self.refused_decision(record, "limitation", self.HALF)
        self.assertIn(NO_LIMITATION, refused)
