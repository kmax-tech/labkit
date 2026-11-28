"""The run an analysis audit reads when the command names one
(`labkit-audit --mode analysis --run RUN_ID`): the rule as data
(`answering_run.named_run_refusal`) and the choice that applies it
(`audit_binding.audited_run`).

    .venv/bin/python -m pytest tests/test_audit_named_run.py
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from unittest import mock

from labkit.checks.audit_binding import AuditError, audited_run
from labkit.formats import audit_gaps
from labkit.formats.area_state import INDEX, PROPOSED, TREE, FileState
from labkit.formats.findings import AuditedState
from labkit.gates import report_check
from state_fixture import checked
from labkit.formats.answering_run import RunFacts, bound_runs, named_run_refusal
from labkit.formats.area_state import state_of
from labkit.formats.runs import COMPLETED, ProtocolBinding, RunState
from protocol_fixture import PID, head
from test_answering_run import _run as _run_of


def _run(area: Path, name: str, **fields: object) -> Path:
    """A completed run bound to PID (`test_answering_run._run`); FIELDS vary it."""
    # FIELDS are `_run`'s keywords, typed there
    return _run_of(area, name, **{"pid": PID, **fields})  # type: ignore[arg-type]


OLDER = "2026-10-01T08-30-00_aaaa"
NEWER = "2026-10-01T09-00-00_bbbb"


def _facts(
    name: str,
    *,
    state: RunState = COMPLETED,
    pid: str | None = PID,
    repeat_of: str | None = None,
) -> RunFacts:
    return RunFacts(
        Path("runs") / name,
        state,
        ProtocolBinding(pid, None),
        repeat_of=repeat_of,
    )


def _refusal(named: str, adopted: str | None, *facts: RunFacts) -> str | None:
    """The refusal's sentence and way out as one string, None when the run
    may be audited."""
    taken, rest = bound_runs(facts, PID)
    refusal = named_run_refusal(PID, named, adopted, taken, rest)
    return None if refusal is None else f"{refusal.why} → {refusal.way_out}"


class NamedRunRule(unittest.TestCase):
    """Which run `--run` may name is the adoption's rule: completed, bound
    to this protocol, no repeat — from run facts in memory."""

    def test_an_older_completed_bound_run_may_be_named(self) -> None:
        self.assertIsNone(_refusal(OLDER, None, _facts(OLDER), _facts(NEWER)))

    def test_the_adopted_run_may_be_named(self) -> None:
        self.assertIsNone(_refusal(OLDER, OLDER, _facts(OLDER), _facts(NEWER)))

    def test_another_run_than_the_adopted_is_refused_with_the_withdrawal(self) -> None:
        said = _refusal(OLDER, NEWER, _facts(OLDER), _facts(NEWER)) or ""
        self.assertIn(f"[result] names {NEWER}", said)
        self.assertIn("--withdraw", said)

    def test_a_run_that_cannot_answer_is_refused_with_its_reason(self) -> None:
        for facts, why in (
            (_facts(OLDER, state="unfinalized"), "unfinalized"),
            (_facts(OLDER, pid="p-0002"), "bound to p-0002"),
            (_facts(OLDER, pid=None), "unbound"),
            (_facts(OLDER, repeat_of=NEWER), f"a repeat of {NEWER}"),
        ):
            with self.subTest(why=why):
                said = _refusal(OLDER, None, facts, _facts(NEWER)) or ""
                self.assertIn(f"--run names {OLDER}", said)
                self.assertIn(why, said)
                self.assertNotIn("--withdraw", said)

    def test_a_run_the_area_does_not_hold_is_refused(self) -> None:
        said = _refusal(OLDER, None, _facts(NEWER)) or ""
        self.assertIn(f"no runs/{OLDER}/", said)


class AuditedRunNamed(unittest.TestCase):
    """`audited_run` with a named run, on an area with two completed runs."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.area = Path(self.tmp.name)
        self.protocol = self.area / "PROTOCOL-x.md"
        self.registering = "- **Recorded results:** [criterion-1] holds\n\n"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _audited(self, named: str | None, text: str) -> tuple[Path | None, str]:
        return audited_run(state_of(self.area), self.protocol, text, named=named)

    def test_the_named_older_run_is_the_one_audited(self) -> None:
        older = _run(self.area, OLDER)
        _run(self.area, NEWER)
        self.assertEqual(self._audited(OLDER, head(id=PID)), (older, ""))

    def test_the_twin_without_a_name_audits_the_newest(self) -> None:
        _run(self.area, OLDER)
        newer = _run(self.area, NEWER)
        self.assertEqual(self._audited(None, head(id=PID)), (newer, ""))

    def test_naming_the_adopted_run_is_as_naming_none(self) -> None:
        older = _run(self.area, OLDER)
        _run(self.area, NEWER)
        text = head(id=PID, result=OLDER)
        self.assertEqual(self._audited(OLDER, text), (older, ""))
        self.assertEqual(self._audited(None, text), (older, ""))

    def test_the_adopted_run_named_is_refused_where_it_cannot_answer(self) -> None:
        """The twin without a name gives no run and its reason: that audit
        runs without a run."""
        _run(self.area, OLDER, completion=False)
        _run(self.area, NEWER)
        text = head(id=PID, result=OLDER)
        with self.assertRaises(AuditError) as caught:
            self._audited(OLDER, text)
        self.assertIn(f"[result] names {OLDER}", caught.exception.why)
        run, why = self._audited(None, text)
        self.assertIsNone(run)
        self.assertIn(f"[result] names {OLDER}", why)

    def test_a_named_run_beside_another_adopted_one_is_refused(self) -> None:
        _run(self.area, OLDER)
        _run(self.area, NEWER)
        with self.assertRaises(AuditError) as caught:
            self._audited(OLDER, head(id=PID, result=NEWER))
        self.assertIn("--withdraw", caught.exception.fix or "")

    def test_a_named_run_that_cannot_answer_is_refused_not_skipped(self) -> None:
        """Without a name an audit without an answering run still runs; a
        named run that cannot answer ends the command."""
        _run(self.area, OLDER, completion=False)
        _run(self.area, NEWER)
        with self.assertRaises(AuditError) as caught:
            self._audited(OLDER, head(id=PID))
        self.assertIn("unfinalized", caught.exception.why)

    def test_a_named_probe_is_refused_where_the_protocol_registers_ids(self) -> None:
        _run(self.area, OLDER, metrics={"n_rows": 3})
        _run(self.area, NEWER)
        with self.assertRaises(AuditError) as caught:
            self._audited(OLDER, self.registering + head(id=PID))
        self.assertIn("reports no intent key", caught.exception.why)
        self.assertNotIn("adopted", caught.exception.why)

    def test_the_twin_probe_is_audited_where_no_id_is_registered(self) -> None:
        probe = _run(self.area, OLDER, metrics={"n_rows": 3})
        _run(self.area, NEWER)
        self.assertEqual(self._audited(OLDER, head(id=PID)), (probe, ""))


class TheChainNamesTheRunToAudit(unittest.TestCase):
    """report-check's audit blocker (`report_check.analysis_audit_gap`)
    names `--run` on a proposed adoption, whose run the protocol the audit
    command reads has not adopted; a check of the working tree or the
    index names none."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.area = Path(self.tmp.name) / "area"
        self.area.mkdir()
        self.older = _run(self.area, OLDER)
        _run(self.area, NEWER)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _blocker(self, file_state: FileState) -> str:
        """The audit blocker's line for the older run, adopted in the
        protocol the check reads as FILE_STATE; no record covers it."""
        ctx = checked(
            head(id=PID, repeat_cost="low", result=OLDER),
            run=self.older,
            area=self.area,
            file_state=file_state,
            state=state_of(self.area),
        )
        state = AuditedState("c0de", "none", {}, OLDER, "5h0wn")
        with (
            mock.patch.object(report_check, "analysis_now", return_value=state),
            mock.patch.object(report_check, "covering_analysis", return_value=[]),
            mock.patch.object(audit_gaps, "area_records", return_value=[]),
            mock.patch.object(audit_gaps, "unproven_attempts", return_value=[]),
            mock.patch.object(audit_gaps, "running", return_value=[]),
            mock.patch.object(audit_gaps, "validation_note", return_value=""),
        ):
            gap = report_check.analysis_audit_gap(ctx)
        assert gap is not None
        return gap.line

    def test_a_proposed_adoption_names_its_run_in_cause_and_way_out(self) -> None:
        line = self._blocker(PROPOSED)
        self.assertEqual(line.count(f"--mode analysis --run {OLDER}`"), 2, line)
        self.assertNotIn("--mode analysis`", line)

    def test_the_twin_on_the_tree_or_the_index_names_no_run(self) -> None:
        for file_state in (TREE, INDEX):
            with self.subTest(file_state=file_state):
                line = self._blocker(file_state)
                self.assertEqual(line.count("--mode analysis`"), 2, line)
                self.assertNotIn("--run", line)


if __name__ == "__main__":
    unittest.main()
