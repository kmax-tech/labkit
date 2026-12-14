"""evidence — committed evidence stays as written: a record changes in its
decision lines alone, other audit files never, a closed run never; the
tree and the index are held to HEAD, the session's commits to their
parents, and HEAD's reflog keeps the closed runs a reset left behind.

Why: the lab notebook's rule — a record is never erased or written over,
a correction is added beside it (docs/notes/2026-10-27-standard-way-out.md):
an audit record is not rewritten field by field, a committed run's files
are held. Each blocker has its twin: a decision
through `--decide`, a run still open, a journal appended to, an amend of
code alone, an ignored file labkit did not write.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from labkit.gates import hook_post_change
from labkit.gates import hook_session
from datetime import datetime, timezone  # noqa: E402

from labkit.formats import audit_records, evidence, gate, run_starts, runs  # noqa: E402
from labkit.formats.area_state import INDEX, state_of  # noqa: E402
from labkit.gates import audit, agent_hooks  # noqa: E402
from labkit.gates import undecided
from protocol_fixture import (  # noqa: E402
    head,
    protocol_id_of,
    registration_of,
    run_record,
)
from repo_fixture import git as _git  # noqa: E402
from test_agent_hooks import _dated, _run, _transcript  # noqa: E402
from repo_fixture import init_repo

WARNING = (
    "WARNING",
    "WARNING · scripts/01_measure.py:9 · statement · LAB-015 Preflight audit before freezing · the seed is not recorded",
)
CLOSED = "2026-10-28T10-00-00_ab12"
NOON = datetime(2026, 10, 28, 12, 0, 0, tzinfo=timezone.utc)
OPEN = "2026-10-28T11-00-00_cd34"


def _record(area: Path) -> Path:
    return audit_records.write(
        area,
        "preflight",
        "opus",
        "0123456789ab",
        "b10c0000000a",
        (0, 1, 0),
        [WARNING],
        registration=registration_of(area),
        protocol_id=protocol_id_of(area),
    )


def _run_dir(area: Path, run_id: str, *, closed: bool) -> Path:
    d = area / "runs" / run_id
    d.mkdir(parents=True)
    (d / "config.json").write_text('{"run_id": "x"}\n', encoding="utf-8")
    (d / "metrics.json").write_text('{"acc": 0.8}\n', encoding="utf-8")
    if closed:
        (d / "completion.json").write_text('{"finished": "t"}\n', encoding="utf-8")
    return d


class Rules(unittest.TestCase):
    def setUp(self):
        self.area = Path(tempfile.mkdtemp()).resolve() / "experiments" / "01-x"
        (self.area / "scripts").mkdir(parents=True)
        (self.area / "PROTOCOL-x.md").write_text(head(), encoding="utf-8")

    def test_a_decision_leaves_the_record_as_written_besides_its_lines(self):
        path = _record(self.area)
        before = path.read_text(encoding="utf-8")
        audit_records.write_decision(path, 1, "limitation", "noted", "stands")
        after = path.read_text(encoding="utf-8")
        self.assertNotEqual(before, after)
        self.assertFalse(evidence.record_changed(before, after))
        self.assertEqual(
            audit_records.without_decisions(before),
            audit_records.without_decisions(after),
        )

    def test_a_finding_rewritten_by_hand_is_a_change(self):
        path = _record(self.area)
        before = path.read_text(encoding="utf-8")
        after = before.replace("the seed is not recorded", "all is well")
        self.assertTrue(evidence.record_changed(before, after))

    def test_a_committed_decision_replaced_and_kept_is_no_change(self):
        path = _record(self.area)
        audit_records.write_decision(path, 1, "limitation", "noted", "stands")
        committed = path.read_text(encoding="utf-8")
        audit_records.write_decision(path, 1, "open", "the limit does not hold")
        taken_back = path.read_text(encoding="utf-8")
        self.assertIn('{ status = "limitation", reason = "noted"', taken_back)
        self.assertFalse(evidence.record_changed(committed, taken_back))
        audit_records.write_decision(path, 1, "false-positive", "a.py:9 sets the seed")
        decided_again = path.read_text(encoding="utf-8")
        # against the commit, and against a later commit that holds the take-back
        self.assertFalse(evidence.record_changed(committed, decided_again))
        self.assertFalse(evidence.record_changed(taken_back, decided_again))

    def test_a_committed_decision_lost_is_a_change(self):
        """The twin: the same record with a committed decision that is not
        kept — replaced by hand without its entry, or its entry edited or
        removed afterwards."""
        path = _record(self.area)
        audit_records.write_decision(path, 1, "limitation", "noted", "stands")
        committed = path.read_text(encoding="utf-8")
        by_hand = committed.replace('reason = "noted"', 'reason = "noted twice"')
        self.assertNotEqual(by_hand, committed)
        self.assertTrue(evidence.record_changed(committed, by_hand))
        audit_records.write_decision(path, 1, "open", "the limit does not hold")
        taken_back = path.read_text(encoding="utf-8")
        entry = taken_back.index("replaced_decisions = [")
        without_entry = (
            taken_back[:entry] + taken_back[taken_back.index("status =", entry + 60) :]
        )
        read = audit_records.findings_in(without_entry)
        assert read is not None
        self.assertEqual(read[0].replaced_decisions, ())
        self.assertTrue(evidence.record_changed(committed, without_entry))
        edited = taken_back.replace('reason = "noted"', 'reason = "never noted"')
        self.assertNotEqual(edited, taken_back)
        self.assertTrue(evidence.record_changed(committed, edited))
        self.assertTrue(evidence.record_changed(taken_back, edited))
        self.assertTrue(evidence.record_changed(taken_back, without_entry))

    def test_a_lost_decision_is_told_even_where_the_first_commit_is_restored(self):
        """The first commit of a record holds no decision, so "back as first
        committed" cannot excuse a decision lost since; a rewritten line it
        does excuse."""
        path = _record(self.area)
        rel = f"audits/{path.name}"
        first = path.read_text(encoding="utf-8")
        audit_records.write_decision(path, 1, "limitation", "noted", "stands")
        decided = path.read_text(encoding="utf-8")
        for texts, restored, told in (
            ((decided, first), True, [(rel, evidence.DECISION_LOST)]),
            ((decided, first), False, [(rel, evidence.DECISION_LOST)]),
            ((decided.replace("seed", "SEED"), decided), True, []),
            ((decided.replace("seed", "SEED"), decided), False, [(rel, "record")]),
            ((first, decided), False, []),
        ):
            with self.subTest(restored=restored, told=told):
                audits, _ = evidence.broken(
                    [("M", rel)],
                    set(),
                    lambda _rel, texts=texts: texts,
                    lambda _rel, restored=restored: restored,
                    deletions=True,
                )
                self.assertEqual(audits, told)

    def test_a_version_that_does_not_read_is_left_to_the_records_reader(self):
        path = _record(self.area)
        audit_records.write_decision(path, 1, "limitation", "noted", "stands")
        committed = path.read_text(encoding="utf-8")
        unread = committed.replace('status = "limitation"', 'status = "done"')
        self.assertIsNone(audit_records.findings_in(unread))
        self.assertFalse(evidence.record_changed(committed, unread))

    def test_a_record_without_decision_lines_is_compared_whole(self):
        self.assertIsNone(audit_records.without_decisions("[[finding]]\ntext = 'x'\n"))
        self.assertTrue(evidence.record_changed("[[finding]]\n", "[[finding]]\n#\n"))

    def test_a_run_is_closed_by_its_completion_or_its_failure(self):
        files = [
            f"runs/{CLOSED}/completion.json",
            f"runs/{OPEN}/metrics.json",
            "runs/2026-10-28T12-00-00_ef56/failure.json",
            "audits/x.toml",
        ]
        self.assertEqual(
            evidence.closed_runs(files), {CLOSED, "2026-10-28T12-00-00_ef56"}
        )
        self.assertIsNone(runs.run_of("runs/not-a-run/metrics.json"))

    def test_the_journal_an_open_run_and_a_new_file_break_nothing(self):
        entries = [
            ("M", "audits/attempts.jsonl"),
            ("M", f"runs/{OPEN}/metrics.json"),
            ("A", "audits/answers/a.txt"),
        ]
        audits, runs = evidence.broken(
            entries, set(), lambda rel: (None, None), lambda rel: False, deletions=True
        )
        self.assertEqual((audits, runs), ([], {}))


class Committed(unittest.TestCase):
    """The tree and the index against HEAD: `changes`, `ignored`."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp()).resolve()
        self.area = self.root / "experiments" / "01-x"
        (self.area / "scripts").mkdir(parents=True)
        (self.area / "PROTOCOL-x.md").write_text(head(), encoding="utf-8")
        self.record = _record(self.area)
        (self.area / "audits" / "answers").mkdir()
        self.answer = self.area / "audits" / "answers" / "a1.txt"
        self.answer.write_text("FINDING ...\n", encoding="utf-8")
        self.closed = _run_dir(self.area, CLOSED, closed=True)
        self.open = _run_dir(self.area, OPEN, closed=False)
        init_repo(self.root)
        _git(self.root, "add", "-A")
        _git(self.root, "commit", "-qm", "evidence")

    def test_a_decision_through_decide_is_no_change_in_tree_or_index(self):
        audit_records.write_decision(self.record, 1, "limitation", "noted", "stands")
        self.assertEqual(
            evidence.change_sentences(evidence.change_findings(self.area)), []
        )
        _git(self.root, "add", "-A")
        self.assertEqual(
            evidence.change_sentences(evidence.change_findings(self.area, staged=True)),
            [],
        )

    def test_a_committed_decision_taken_back_is_kept_and_its_entry_held(self):
        audit_records.write_decision(self.record, 1, "limitation", "noted", "stands")
        _git(self.root, "add", "-A")
        _git(self.root, "commit", "-qm", "decided")
        audit_records.write_decision(self.record, 1, "open", "the limit does not hold")
        self.assertEqual(
            evidence.change_sentences(evidence.change_findings(self.area)), []
        )
        _git(self.root, "add", "-A")
        _git(self.root, "commit", "-qm", "taken back")
        text = self.record.read_text(encoding="utf-8")
        self.assertIn('reason = "noted"', text)
        self.record.write_text(
            text.replace('reason = "noted"', 'reason = "never noted"'), encoding="utf-8"
        )
        (line,) = evidence.change_sentences(evidence.change_findings(self.area))
        rel = f"experiments/01-x/audits/{self.record.name}"
        self.assertIn(f"{rel.split('/', 2)[2]}: a decision on a finding was lost", line)
        self.assertIn(f"`git checkout HEAD -- {rel}`", line)

    def test_a_record_edited_beyond_its_decisions_names_its_restore(self):
        text = self.record.read_text(encoding="utf-8")
        self.record.write_text(text.replace("seed", "SEED"), encoding="utf-8")
        (line,) = evidence.change_sentences(evidence.change_findings(self.area))
        rel = f"experiments/01-x/audits/{self.record.name}"
        self.assertIn("changed beyond its findings' decision lines", line)
        self.assertIn(f"`git checkout HEAD -- {rel}`", line)
        self.assertIn(". Next: ", line)
        _git(self.root, "checkout", "HEAD", "--", rel)
        self.assertEqual(
            evidence.change_sentences(evidence.change_findings(self.area)), []
        )

    def test_a_kept_answer_changed_is_named(self):
        self.answer.write_text("FINDING rewritten\n", encoding="utf-8")
        (line,) = evidence.change_sentences(evidence.change_findings(self.area))
        self.assertIn("audits/answers/a1.txt: changed in the tree since HEAD", line)

    def test_a_closed_runs_files_changed_or_gone_are_one_line(self):
        (self.closed / "metrics.json").write_text('{"acc": 0.9}\n', encoding="utf-8")
        (self.closed / "config.json").unlink()
        (line,) = evidence.change_sentences(evidence.change_findings(self.area))
        self.assertIn(f"runs/{CLOSED}: the closed run's", line)
        self.assertIn("metrics.json (changed)", line)
        self.assertIn("config.json (deleted)", line)
        self.assertIn(f"`git checkout HEAD -- experiments/01-x/runs/{CLOSED}`", line)

    def test_an_open_run_is_still_runlogs_to_write(self):
        (self.open / "metrics.json").write_text('{"acc": 0.9}\n', encoding="utf-8")
        (self.open / "completion.json").write_text("{}\n", encoding="utf-8")
        self.assertEqual(
            evidence.change_sentences(evidence.change_findings(self.area)), []
        )

    def test_the_index_is_what_the_commit_carries(self):
        _git(
            self.root,
            "rm",
            "-q",
            "--cached",
            f"experiments/01-x/runs/{CLOSED}/metrics.json",
        )
        self.assertEqual(
            evidence.change_sentences(evidence.change_findings(self.area)), []
        )  # the tree still holds it
        (line,) = evidence.change_sentences(
            evidence.change_findings(self.area, staged=True)
        )
        self.assertIn("metrics.json (deleted) in the index since HEAD", line)

    def test_evidence_git_ignores_is_named_and_litter_is_not(self):
        (self.root / ".gitignore").write_text("answers/\n.DS_Store\n", encoding="utf-8")
        (self.area / "audits" / "answers" / "a2.txt").write_text(
            "x\n", encoding="utf-8"
        )
        (self.area / "audits" / ".DS_Store").write_text("x", encoding="utf-8")
        (line,) = evidence.ignored(self.area)
        self.assertIn("audits/answers/a2.txt: git ignores it", line)
        self.assertIn(
            "`git check-ignore -v experiments/01-x/audits/answers/a2.txt`", line
        )

    def test_the_commit_gate_holds_a_changed_record_and_a_handover_does_not_pass_it(
        self,
    ):
        text = self.record.read_text(encoding="utf-8")
        self.record.write_text(text.replace("seed", "SEED"), encoding="utf-8")
        _git(self.root, "add", "-A")
        with mock.patch.object(
            undecided.handovers,
            "acknowledgement",
            return_value=undecided.handovers.Acknowledgement(True, {}),
        ):
            state = undecided.undecided_state(self.root, [self.record], staged=True)
        (line,) = state.blockers
        self.assertTrue(line.startswith("experiments/01-x: audits/"))
        self.assertIn("in the index since HEAD", line)

    def test_the_recovery_entry_shows_the_change_and_its_restore(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(audit.main([str(self.area), "--findings"]), 0)
        self.assertNotIn("evidence changed", out.getvalue())
        self.answer.write_text("FINDING rewritten\n", encoding="utf-8")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(audit.main([str(self.area), "--findings"]), 2)
        self.assertIn(
            "evidence changed: audits/answers/a1.txt: changed", out.getvalue()
        )
        self.assertIn("git checkout HEAD --", out.getvalue())


class CommittedStartFile(unittest.TestCase):
    """A run's start file, once a commit holds it, never changes or goes:
    the tree and the index against HEAD name it with its restore, as a
    blocker; the twins — a start file untouched, one nobody committed yet,
    one restored — are no finding."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp()).resolve()
        self.area = self.root / "experiments" / "01-x"
        (self.area / "scripts").mkdir(parents=True)
        (self.area / "PROTOCOL-x.md").write_text(head(), encoding="utf-8")
        self.start = run_starts.write_start(self.area, self._start(CLOSED))
        init_repo(self.root)
        _git(self.root, "add", "-A")
        _git(self.root, "commit", "-qm", "a start")
        self.rel = f"experiments/01-x/run-starts/{CLOSED}.json"

    @staticmethod
    def _start(run_id: str) -> run_starts.RunStart:
        return run_starts.RunStart(run_id, "p-0123456789abcdef", NOON, "measurement")

    def found(self, *, staged: bool = False) -> list[str]:
        return evidence.change_sentences(
            evidence.change_findings(self.area, staged=staged)
        )

    def test_the_twins_untouched_and_not_yet_committed_are_no_finding(self):
        self.assertEqual(self.found(), [])
        new = run_starts.write_start(self.area, self._start(OPEN))
        self.assertEqual(self.found(), [])
        new.write_text("edited before any commit held it\n", encoding="utf-8")
        self.assertEqual(self.found(), [])

    def test_a_start_file_changed_is_named_with_its_restore_and_blocks(self):
        self.start.write_text(
            self.start.read_text(encoding="utf-8").replace("0123", "9999"),
            encoding="utf-8",
        )
        (line,) = self.found()
        self.assertIn(
            f"run-starts/{CLOSED}.json: the start file changed in the tree since HEAD",
            line,
        )
        self.assertIn(f"`git checkout HEAD -- {self.rel}`", line)
        (hold,) = evidence.change_blockers(evidence.change_findings(self.area))
        self.assertEqual(hold.grade, "BLOCKER")
        # LAB-043: "once a commit holds it, it is neither changed nor deleted"
        self.assertEqual(hold.rule, gate.LAB_043)
        _git(self.root, "checkout", "HEAD", "--", self.rel)
        self.assertEqual(self.found(), [])

    def test_a_start_file_deleted_is_named_in_the_tree_and_in_the_index(self):
        self.start.unlink()
        (line,) = self.found()
        self.assertIn("the start file deleted in the tree since HEAD", line)
        self.assertIn(f"`git checkout HEAD -- {self.rel}`", line)
        _git(self.root, "add", "-A")
        (line,) = self.found(staged=True)
        self.assertIn("the start file deleted in the index since HEAD", line)


class TheCommitCarriesTheStartFile(unittest.TestCase):
    """The commit's check reads the index: a start file in the working tree
    that is not staged is no part of the commit. A run whose mark says a
    start file was written for it (`run_starts.START_MARK`) needs that
    file staged or committed — also when the run's record was committed
    earlier, and also when the committed mark was deleted since; for a
    run without a mark no start-file duty is evidenced, and none is
    asked."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp()).resolve()
        self.area = self.root / "experiments" / "01-x"
        (self.area / "scripts").mkdir(parents=True)
        (self.area / "PROTOCOL-x.md").write_text(head(), encoding="utf-8")
        init_repo(self.root)
        _git(self.root, "add", "-A")
        _git(self.root, "commit", "-qm", "the area")
        self.run_dir = _run_dir(self.area, CLOSED, closed=True)
        run_starts.write_start_mark(self.run_dir)
        self.start = run_starts.write_start(
            self.area,
            run_starts.RunStart(CLOSED, "p-0123456789abcdef", NOON, "measurement"),
        )

    def staged(self) -> list[tuple[str, str]]:
        """(sentence, way out) of every change the index holds."""
        return [
            (c.why, c.fix) for c in evidence.change_findings(self.area, staged=True)
        ]

    def test_a_run_staged_without_its_start_file_holds_the_commit(self):
        _git(self.root, "add", str(self.run_dir))
        ((why, fix),) = self.staged()
        self.assertIn(
            f"run-starts/{CLOSED}.json: the start file of run {CLOSED} stands in "
            f"the working tree and is neither staged nor committed",
            why,
        )
        self.assertIn(
            f"`git add -- experiments/01-x/run-starts/{CLOSED}.json`",
            fix.replace(str(self.root) + "/", ""),
        )
        (hold,) = evidence.change_blockers(
            evidence.change_findings(self.area, staged=True)
        )
        self.assertEqual(hold.grade, "BLOCKER")
        # LAB-043: "A commit that takes a run in holds that run's start file"
        self.assertEqual(hold.rule, gate.LAB_043)
        # the area state of the commit does not count the file either
        self.assertEqual(state_of(self.area, file_state=INDEX).starts, {})
        # the tree's own check is not asked this
        self.assertEqual(evidence.change_findings(self.area), [])

    def test_the_twin_the_start_file_staged_passes(self):
        _git(self.root, "add", str(self.run_dir), str(self.start))
        self.assertEqual(self.staged(), [])
        self.assertEqual(list(state_of(self.area, file_state=INDEX).starts), [CLOSED])

    def test_a_run_committed_earlier_without_its_start_file_holds(self):
        """The bypass: the record was committed before, the start file never
        was. Nothing of the run is staged now, and the commit's state still
        lacks the file — held, whatever the commit carries."""
        _git(self.root, "add", str(self.run_dir))
        _git(self.root, "commit", "-qm", "the run, without its start file")
        ((why, fix),) = self.staged()
        self.assertIn("is neither staged nor committed", why)
        self.assertIn("git add -- ", fix)
        self.assertIn(f"run-starts/{CLOSED}.json", fix)
        # the twin: the start file committed, and it passes
        _git(self.root, "add", str(self.start))
        _git(self.root, "commit", "-qm", "its start file")
        self.assertEqual(self.staged(), [])

    def test_deleting_a_committed_mark_does_not_lift_the_duty(self):
        """The mark a commit holds counts where the tree and the index lack
        it: the start file is still asked for."""
        _git(self.root, "add", str(self.run_dir))
        _git(self.root, "commit", "-qm", "the run, marked, without its start file")
        (self.run_dir / run_starts.START_MARK).unlink()
        _git(self.root, "add", "-A", str(self.run_dir))
        whys = [why for why, _ in self.staged()]
        self.assertTrue(
            any("is neither staged nor committed" in why for why in whys), whys
        )

    def test_the_twin_a_run_with_no_duty_evidenced_is_not_asked(self):
        """Its directory contains no mark, as every run from before start files:
        an existing lab's runs pass, staged now or committed long ago, with
        no start file anywhere."""
        old = _run_dir(self.area, OPEN, closed=True)
        _git(self.root, "add", str(old))
        self.assertEqual(self.staged(), [])
        _git(self.root, "commit", "-qm", "an old run")
        self.assertEqual(self.staged(), [])

    def test_the_twin_nothing_of_the_run_in_the_index_is_not_asked(self):
        self.assertEqual(self.staged(), [])  # the commit's state holds no run


class Session(unittest.TestCase):
    """The stop: the session's commits against their parents, HEAD's reflog."""

    def setUp(self):
        os.environ.pop("CLAUDE_PROJECT_DIR", None)
        self.root = Path(tempfile.mkdtemp()).resolve()
        self.area = self.root / "experiments" / "01-x"
        (self.area / "scripts").mkdir(parents=True)
        (self.area / "PROTOCOL-x.md").write_text(head(), encoding="utf-8")
        (self.area / "scripts" / "01_measure.py").write_text("x = 1\n")
        self.record = _record(self.area)
        init_repo(self.root)
        _git(self.root, "add", "-A")
        with _dated(3600):  # the repo predates the session
            _git(self.root, "commit", "-qm", "init")
        self.transcript = _transcript()
        self.event = {
            "session_id": "s1",
            "cwd": str(self.root),
            "stop_hook_active": False,
            "transcript_path": str(self.transcript),
        }
        hook_session.keep_stop_base(self.root, self.event)  # the first Bash command

    def _stop(self) -> tuple[int, str]:
        # the fixture's run record is a stub that never read (`_run_dir`);
        # what an unreadable run means for the report a protocol owes is
        # another question, held in tests/test_registration_committed.py
        with mock.patch.object(
            agent_hooks.report_check, "report_binding_gap", return_value=None
        ):
            rc, _, err = _run(agent_hooks.stop, self.event)
        return rc, err

    def _commit(self, message: str, *args: str) -> None:
        _git(self.root, "add", "-A")
        _git(self.root, "commit", "-qm", message, *args)

    def test_a_commit_past_the_pre_commit_that_rewrote_a_record_holds(self):
        parent = _head(self.root)
        text = self.record.read_text(encoding="utf-8")
        self.record.write_text(text.replace("seed", "SEED"), encoding="utf-8")
        self._commit("rewrite")  # no hook in this repo: as --no-verify
        rc, err = self._stop()
        self.assertEqual(rc, 2)
        self.assertIn("changed beyond its findings' decision lines by commit", err)
        rel = f"experiments/01-x/audits/{self.record.name}"
        self.assertIn(f"`git checkout {parent[:12]} -- {rel}`", err)
        # the restore is the repair, committed or not — and the commit that
        # carries it passes the pre-commit's rule though it changes HEAD's record
        _git(self.root, "checkout", parent[:12], "--", rel)
        rc, err = self._stop()
        self.assertEqual(rc, 0, err)
        self.assertEqual(
            evidence.change_sentences(evidence.change_findings(self.area, staged=True)),
            [],
        )
        self._commit("restore")
        rc, err = self._stop()
        self.assertEqual(rc, 0, err)

    def test_a_decision_committed_in_the_session_passes(self):
        audit_records.write_decision(self.record, 1, "limitation", "noted", "stands")
        self._commit("decide")
        rc, err = self._stop()
        self.assertEqual(rc, 0, err)

    def test_a_reset_that_left_a_closed_run_behind_holds(self):
        _run_dir(self.area, CLOSED, closed=True)
        self._commit("run")
        held = _head(self.root)
        _git(self.root, "reset", "-q", "--hard", "HEAD~1")
        rc, err = self._stop()
        self.assertEqual(rc, 2)
        folder = f"experiments/01-x/runs/{CLOSED}"
        self.assertIn(f"{folder}: the closed run's 3 file(s) gone", err)
        self.assertIn("a reset, an amend or a rebase", err)
        self.assertIn(f"`git checkout {held[:12]} -- {folder}`", err)
        _git(self.root, "checkout", held[:12], "--", folder)
        rc, err = self._stop()
        self.assertEqual(rc, 0, err)

    def test_an_amend_of_code_alone_keeps_the_run_and_passes(self):
        _run_dir(self.area, CLOSED, closed=True)
        self._commit("run")
        (self.area / "scripts" / "01_measure.py").write_text("x = 2\n")
        self._commit("run", "--amend")
        rc, err = self._stop()
        self.assertEqual(rc, 0, err)


class Told(unittest.TestCase):
    """The post-change hook says right after the tool what the stop and the
    commit will hold of an area's evidence; it holds nothing itself."""

    def setUp(self):
        os.environ.pop("CLAUDE_PROJECT_DIR", None)
        self.root = Path(tempfile.mkdtemp()).resolve()
        self.area = self.root / "experiments" / "01-x"
        (self.area / "scripts").mkdir(parents=True)
        (self.area / "PROTOCOL-x.md").write_text(head(), encoding="utf-8")
        self.record = _record(self.area)
        self.closed = _run_dir(self.area, CLOSED, closed=True)
        init_repo(self.root)
        _git(self.root, "add", "-A")
        _git(self.root, "commit", "-qm", "evidence")
        self.event = {
            "session_id": "s-" + os.urandom(4).hex(),
            "cwd": str(self.root),
            "tool_name": "Bash",
            "tool_input": {"command": "rm …"},
        }

    def _told(self) -> str:
        rc, out, _ = _run(hook_post_change.post_change, self.event)
        self.assertEqual(rc, 0)  # it tells, never holds
        if not out:
            return ""
        return json.loads(out)["hookSpecificOutput"]["additionalContext"]

    def test_a_deleted_record_is_told_once_with_its_restore(self):
        self.record.unlink()
        ctx = self._told()
        self.assertIn("evidence of experiments/01-x is gone or changed", ctx)
        self.assertIn(f"audits/{self.record.name} is committed and gone", ctx)
        self.assertIn("git checkout HEAD --", ctx)
        self.assertEqual(self._told(), "")  # the same state, told already

    def test_a_closed_runs_file_changed_is_told(self):
        (self.closed / "metrics.json").write_text('{"acc": 0.99}\n', encoding="utf-8")
        ctx = self._told()
        self.assertIn(f"runs/{CLOSED}: the closed run's metrics.json (changed)", ctx)

    def test_an_untracked_run_runs_tsv_lists_deleted_is_told(self):
        """An untracked run deleted leaves nothing for git status, so an
        agent could delete runs/ without a word. The index keeps it, so the
        hook tells. The twin: a run the
        index lists and that stands is silent."""
        gone = "2026-11-01T15-21-44_e8a0"
        (self.area / "runs.tsv").write_text(
            "run_id\tgit\tscript\tdata\tconfig\tmetrics\tnote\tprotocol_id\n"
            f"{CLOSED}\tx\t01_measure.py\t{{}}\t{{}}\t{{}}\t\tp-1\n"
            f"{gone}\tx\t01_measure.py\t{{}}\t{{}}\t{{}}\t\tp-1\n",
            encoding="utf-8",
        )
        ctx = self._told()
        self.assertIn(f"run {gone}: its directory is gone — runs.tsv lists it", ctx)
        self.assertNotIn(f"run {CLOSED}: its directory is gone", ctx)
        # what is lost is told as lost: neither the stop nor the commit holds it
        self.assertIn("the stop and the commit do not hold it", ctx)
        self.assertNotIn("the stop and the commit hold what each line names", ctx)

    def test_a_gone_run_is_told_under_the_heading_of_the_gone_ones(self):
        gone = "2026-11-01T15-21-44_e8a0"
        run_starts.write_start(
            self.area, run_starts.RunStart(gone, "p-1", NOON, "measurement")
        )
        ctx = self._told()
        heading, line = ctx.splitlines()
        self.assertTrue(
            heading.startswith(
                "a run of experiments/01-x, or a run's start file, is gone — the "
                "stop and the commit do not hold it"
            ),
            heading,
        )
        self.assertIn(f"run {gone}: its directory is gone", line)

    def _broken_off(self) -> None:
        """The run OPEN without a completion, its record readable (pid 1
        is no run of the script: not alive)."""
        d = _run_dir(self.area, OPEN, closed=False)
        (d / "config.json").write_text(json.dumps(run_record()), encoding="utf-8")

    def test_a_run_whose_record_does_not_read_is_told_as_unread(self):
        """A start file names it, its directory stands with metrics and
        completion, its record does not read: told under the heading of
        what does not read, never as a run that never completed."""
        d = _run_dir(self.area, OPEN, closed=True)
        (d / "config.json").write_text("{", encoding="utf-8")
        run_starts.write_start(
            self.area, run_starts.RunStart(OPEN, "p-1", NOON, "measurement")
        )
        ctx = self._told()
        heading, line = ctx.splitlines()
        self.assertTrue(heading.startswith("the run index, a start file or"), heading)
        self.assertIn(f"experiments/01-x: run {OPEN}: its record does not read", line)
        self.assertNotIn("never completed", ctx)
        self.assertNotIn("is gone —", ctx)

    def test_a_standing_unfinished_run_has_a_heading_of_its_own_never_gone(self):
        """The run started (its start file stands), its directory stands
        without a completion: nothing of it is gone, and no line of the hook
        says so."""
        self._broken_off()
        run_starts.write_start(
            self.area, run_starts.RunStart(OPEN, "p-1", NOON, "measurement")
        )
        ctx = self._told()
        heading, line = ctx.splitlines()
        self.assertTrue(
            heading.startswith(
                "a run of experiments/01-x started and never completed — its "
                "directory stands and nothing of it is gone"
            ),
            heading,
        )
        self.assertIn(f"experiments/01-x: run {OPEN}: started as a measurement", line)
        self.assertNotIn("is gone —", ctx)
        self.assertNotIn("do not hold it", ctx)
        self.assertNotIn("does not read", ctx)

    def test_a_gone_and_an_unfinished_run_are_told_under_two_headings(self):
        gone = "2026-11-01T15-21-44_e8a0"
        for run in (gone, OPEN):
            run_starts.write_start(
                self.area, run_starts.RunStart(run, "p-1", NOON, "measurement")
            )
        self._broken_off()
        under_gone, under_unfinished = self._told().split("\na run of ")
        self.assertIn(", is gone — ", under_gone.splitlines()[0])
        self.assertIn(f"run {gone}: its directory is gone", under_gone)
        self.assertNotIn(OPEN, under_gone)
        self.assertIn("started and never completed", under_unfinished.splitlines()[0])
        self.assertIn(f"run {OPEN}: started as a measurement", under_unfinished)
        self.assertNotIn(gone, under_unfinished)

    def test_an_index_that_does_not_read_is_told_as_unread_never_as_gone(self):
        (self.area / "runs.tsv").write_text(
            "run_id\tgit\tscript\tdata\tconfig\tmetrics\tnote\tprotocol_id\n"
            f"{CLOSED}\tcut short\n",
            encoding="utf-8",
        )
        ctx = self._told()
        heading, line = ctx.splitlines()
        self.assertTrue(
            heading.startswith(
                "the run index, a start file or git's history of experiments/01-x "
                "does not read — what it says of a run is unknown"
            ),
            heading,
        )
        self.assertIn("runs.tsv:2: 2 of 8 tab-separated columns", line)
        self.assertNotIn("is gone —", ctx)
        self.assertNotIn("never completed", ctx)

    def _cut_index(self) -> None:
        (self.area / "runs.tsv").write_text(
            "run_id\tgit\tscript\tdata\tconfig\tmetrics\tnote\tprotocol_id\n"
            f"{CLOSED}\tcut short\n",
            encoding="utf-8",
        )

    def _change_protocol(self) -> None:
        protocol = self.area / "PROTOCOL-x.md"
        protocol.write_text(
            protocol.read_text(encoding="utf-8") + "\n- **Unit:** one text\n",
            encoding="utf-8",
        )

    def test_a_changed_protocol_beside_an_index_that_does_not_read_is_told(self):
        """protocol-check needs the index for what the area measured: the
        hook says the protocol was not checked and tells the index under
        its heading — it raised the index's refusal before. Once per
        content, and the check runs when the index reads again."""
        self._cut_index()
        self._change_protocol()
        ctx = self._told()
        not_checked, heading, line = ctx.splitlines()
        self.assertTrue(
            not_checked.startswith(
                "experiments/01-x/PROTOCOL-x.md: not checked — protocol-check reads "
                "which runs the area measured, and the area's run index (runs.tsv) "
                "does not read"
            ),
            not_checked,
        )
        self.assertTrue(heading.startswith("the run index, a start file or"), heading)
        self.assertIn("runs.tsv:2: 2 of 8 tab-separated columns", line)
        self.assertEqual(self._told(), "")  # the same state: told once
        (self.area / "runs.tsv").unlink()
        self.assertIn("PROTOCOL-x.md: MISSING (must): Question", self._told())

    def test_the_twin_a_changed_protocol_beside_an_index_that_reads_is_checked(self):
        self._change_protocol()
        ctx = self._told()
        self.assertIn("experiments/01-x/PROTOCOL-x.md: MISSING (must): Question", ctx)
        self.assertNotIn("not checked", ctx)
        self.assertNotIn("does not read", ctx)
        self.assertEqual(self._told(), "")

    def test_a_start_file_that_does_not_read_is_told_as_unread_never_as_gone(self):
        """Nothing else names the run: whether it ever had a directory is
        unknown, so it is not told as gone."""
        unknown = "2026-11-01T15-21-44_e8a0"
        path = run_starts.start_path(self.area, unknown)
        path.parent.mkdir()
        path.write_text("{", encoding="utf-8")
        ctx = self._told()
        heading, line = ctx.splitlines()
        self.assertTrue(heading.startswith("the run index, a start file or"), heading)
        self.assertIn(f"run {unknown}: its start file does not read", line)
        self.assertNotIn("is gone —", ctx)
        self.assertNotIn("never completed", ctx)

    def test_a_decision_and_a_new_run_are_silent(self):
        audit_records.write_decision(self.record, 1, "limitation", "noted", "stands")
        _run_dir(self.area, OPEN, closed=False)
        self.assertEqual(self._told(), "")

    def test_a_restore_forgets_the_state_so_the_next_loss_is_told_again(self):
        self.record.unlink()
        self.assertNotEqual(self._told(), "")
        _git(
            self.root,
            "checkout",
            "HEAD",
            "--",
            f"experiments/01-x/audits/{self.record.name}",
        )
        self.assertEqual(self._told(), "")
        self.record.unlink()
        self.assertNotEqual(self._told(), "")


def _head(root: Path) -> str:
    return agent_hooks.head_sha(root)


if __name__ == "__main__":
    unittest.main()
