"""labkit-audit: the experiment-preflight audit as a command,
through labkit.run.llm instead of a Claude subagent.

The model call is faked; what is tested is what the auditor gets to read,
what refuses, and the exit-code contract — 1 for a blocker OR a warning,
because a hard fault can come as a WARNING only."""

from __future__ import annotations

import contextlib
import dataclasses
import io
import json
import os
import re
import shlex
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import protocol_fixture as fixture  # noqa: E402
from protocol_fixture import (
    completion_record,
    protocol_text_of,
    protocol_id_of,
    registration_of,
    run_record,
    shown_sha,
)  # noqa: E402
from labkit.formats import digests
from labkit.gates import (
    audit,
    audit_decisions,
    audit_prompt,
    audit_reply,
    decision_review,
    report_check,
    report_context,
    report_decisions,
    ways_out,
)  # noqa: E402
from labkit.checks import audit_binding, result_render  # noqa: E402
from labkit.formats import (
    attempts,
    audit_gaps,
    failed_attempts,
    findings,
    audit_files,
    finding_limits,
    finding_decisions,
    audit_records,
    required_check,
    followup,
    promises,
    reviews,
    rules,
    runs,
    scope_sha,
)  # noqa: E402
from command_fixture import run_main

PROTOCOL = "- **Protocol id:** p-0123456789abcdef\nCriterion [criterion-1].\n"
SCRIPT = "import scoring\nfrom labkit.run import runlog\nprint(scoring.X)\n"


def completed_run(area: Path, pid: str, output: str) -> Path:
    """A completed run bound to PID that registered OUTPUT (a repo-relative
    path) and reports criterion_1_pass — the run MODE analysis reads."""
    d = area / "runs" / "2026-01-01T00-00-00_0001"
    d.mkdir(parents=True)
    cfg = {
        "script": "01_measure.py",
        "pid": 1,
        "protocol": {"id": pid, "path": "PROTOCOL-x0.md"},
    }
    (d / "config.json").write_text(json.dumps(run_record(cfg)), encoding="utf-8")
    (d / "metrics.json").write_text(
        json.dumps({"criterion_1_pass": True}), encoding="utf-8"
    )
    (d / "outputs.json").write_text(
        json.dumps([{"path": output, "sha256": None, "lines": None}]), encoding="utf-8"
    )
    (d / "completion.json").write_text(
        json.dumps(completion_record()), encoding="utf-8"
    )
    return d


def repo_with(protocols: int = 1) -> Path:
    repo = Path(tempfile.mkdtemp())
    (repo / ".git").mkdir()
    area = repo / "experiments" / "01-x"
    (area / "scripts").mkdir(parents=True)
    (area / "scripts" / "01_measure.py").write_text(SCRIPT, encoding="utf-8")
    for i in range(protocols):
        (area / f"PROTOCOL-x{i}.md").write_text(
            fixture.head(id=f"p-{i}123456789abcdef") + PROTOCOL, encoding="utf-8"
        )
    (repo / "lib").mkdir()
    (repo / "lib" / "scoring.py").write_text("X = 0.7\n", encoding="utf-8")
    return area


def run(area: Path, answer: str, *extra: str) -> tuple[int, str, str, list[str]]:
    sent: list[str] = []

    def fake(alias, prompt, **kw):
        sent.append(prompt)
        return answer

    out, err = io.StringIO(), io.StringIO()
    with (
        mock.patch.object(audit.llm, "complete", fake),
        mock.patch.object(audit.llm, "takes_max_tokens", lambda alias: True),
        contextlib.redirect_stdout(out),
        contextlib.redirect_stderr(err),
    ):
        rc = audit.main([str(area), "--mode", "preflight", *extra])
    return rc, out.getvalue(), err.getvalue(), sent


CLEAN = "verdict: 0 blockers, 0 warnings, 2 notes\nscope:\nscripts/01_measure.py"
WARN = "WARNING · a.py:1 · statement · x · y · LAB-015 Preflight audit before freezing · z\nverdict: 0 blockers, 1 warnings, 0 notes"
BLOCK = "BLOCKER · a.py:1 · statement · x · y · LAB-015 Preflight audit before freezing · z\nverdict: 1 blockers, 0 warnings, 0 notes"
NOTE = "NOTE · a.py:1 · statement · x · y · LAB-015 Preflight audit before freezing · z\nverdict: 0 blockers, 0 warnings, 1 notes"


def no_model_call(alias, prompt, **kw):
    raise AssertionError("--findings called the model")


class Audit(unittest.TestCase):
    def test_the_metrics_piece_is_found_by_the_label_it_is_written_under(self):
        label = audit_binding.metrics_label("experiments/01/runs/r1")
        self.assertTrue(audit_binding.is_metrics_label(label))
        self.assertFalse(
            audit_binding.is_metrics_label("FILE: experiments/01/runs/r1/outputs.json")
        )

    def test_a_mode_without_instructions_is_refused(self):
        """A misspelled mode was once given the preflight agent's
        instructions without a word."""
        with self.assertRaises(ValueError) as cm:
            audit_prompt.instructions("reveiw")
        self.assertIn("'reveiw'", str(cm.exception))

    def test_the_twin_every_listed_mode_has_instructions(self):
        for mode in audit_prompt.AGENT_OF_MODE:
            with self.subTest(mode=mode):
                self.assertTrue(audit_prompt.instructions(mode).strip())

    def test_the_auditor_reads_protocol_code_lib_and_the_cited_rules(self):
        rc, _, err, sent = run(repo_with(), CLEAN)
        self.assertEqual(rc, 0)
        self.assertIn("labkit-audit: tokens · prompt ", err)  # what the call cost
        prompt = sent[0]
        self.assertIn("MODE: preflight · AREA: experiments/01-x", prompt)
        for path in (
            "experiments/01-x/PROTOCOL-x0.md",
            "experiments/01-x/scripts/01_measure.py",
            "lib/scoring.py",
        ):
            self.assertIn(f"===== FILE: {path} =====", prompt)
        self.assertIn("Experiment preflight audit", prompt)  # the shipped instructions
        # the standard: the cited rules' text, not the whole document
        self.assertIn(
            "===== FILE: labkit/docs/standard.md (LAB-103, LAB-015, LAB-017, LAB-004, LAB-050, "
            "LAB-003, LAB-009 — the rules this audit cites) =====",
            prompt,
        )
        for head in (
            "LAB-015 · Preflight audit before freezing",
            "LAB-050 · Analysis audit before reporting",
        ):
            self.assertIn(head, prompt)
        self.assertIn(
            "| Criterion ≠ code", prompt
        )  # the scar table came with LAB-015 Preflight audit before freezing
        self.assertNotIn("### 2B · The Data Path", prompt)  # a chapter nobody cited
        self.assertNotIn("## 1. Evidence", prompt)
        self.assertEqual(
            audit_prompt.cited_rules("preflight"),
            [
                "LAB-103",
                "LAB-015",
                "LAB-017",
                "LAB-004",
                "LAB-050",
                "LAB-003",
                "LAB-009",
            ],
        )
        # what binds after the first measurement comes with its rule
        self.assertIn("Incomplete at the first measurement", prompt)
        # the ways out come as a piece in MODE analysis only
        self.assertNotIn("before deciding a BLOCKER, name which of these it is", prompt)

    def test_declared_scope_and_direct_imports_in_full_deeper_modules_as_index(self):
        # LAB-103 The audit reads by declared scope, not by import graph: scripts/01_measure imports lib/scoring (direct → full);
        # lib/scoring imports lib/deep (deeper → index); the promise block
        # declares scripts/helpers.py, which nothing imports (declared → full)
        area = repo_with()
        repo = area.parents[1]
        (repo / "lib" / "scoring.py").write_text(
            "import deep\nX = deep.anchor()\n", encoding="utf-8"
        )
        (repo / "lib" / "deep.py").write_text(
            '"""The anchor module.\n\nMore."""\n\n'
            "def anchor(k: int = 3) -> float:\n"
            '    """The anchor value, by k."""\n    return 0.7 * k\n\n'
            "class Table:\n    pass\n",
            encoding="utf-8",
        )
        (area / "scripts" / "helpers.py").write_text("def foo():\n    return 1\n")
        block = (
            '[[promise]]\nid = "criterion-1"\nkey = "criterion_1_pass"\nsentence = "holds"\n'
            'scope = ["scripts/helpers.py:foo"]\n'
        )
        (area / "PROTOCOL-x0.md").write_text(
            fixture.head(id="p-0123456789abcdef", promises=block) + PROTOCOL,
            encoding="utf-8",
        )
        rc, _, err, sent = run(area, CLEAN)
        self.assertEqual(rc, 0)
        prompt = sent[0]
        for path in (
            "experiments/01-x/scripts/01_measure.py",
            "experiments/01-x/scripts/helpers.py",
            "lib/scoring.py",
        ):
            self.assertIn(f"===== FILE: {path} =====", prompt)
        self.assertNotIn("===== FILE: lib/deep.py =====", prompt)
        self.assertNotIn("return 0.7 * k", prompt)  # not read, only indexed
        self.assertIn("===== INDEX: repo-local modules further down", prompt)
        self.assertIn(
            "lib/deep.py (10 lines)\n  def anchor(k: int=3)  — The anchor value, by k.\n  class Table",
            prompt,
        )
        self.assertIn("3 code file(s) in full, 1 indexed", err)
        # the indexed module is the caller's to add: no scope WARNING for it
        self.assertNotIn("scope WARNING: the stamp covers lib/deep.py", err)

    def test_a_declared_scope_file_that_is_missing_refuses(self):
        area = repo_with()
        block = (
            '[[promise]]\nid = "criterion-1"\nkey = "criterion_1_pass"\nsentence = "holds"\n'
            'scope = ["scripts/gone.py"]\n'
        )
        (area / "PROTOCOL-x0.md").write_text(
            fixture.head(id="p-0123456789abcdef", promises=block) + PROTOCOL,
            encoding="utf-8",
        )
        rc, _, err, sent = run(area, CLEAN)
        self.assertEqual((rc, sent), (2, []))
        self.assertIn("declares scope `scripts/gone.py`", err)

    def test_mode_analysis_inlines_the_answering_runs_rows_and_metrics(self):
        area = repo_with()
        (area / "PROTOCOL-x0.md").write_text(
            fixture.head(id="p-0123456789abcdef") + PROTOCOL, encoding="utf-8"
        )
        rows = area / "output" / "x.jsonl"
        rows.parent.mkdir()
        rows.write_text(
            "\n".join(
                f'{{"i": {i}, "label": "{"Yes" if i % 7 else "yes"}"}}'
                for i in range(1, 81)
            )
            + "\n"
            + '{"i": 81, "long": "'
            + "x" * 3000
            + '"}\n',
            encoding="utf-8",
        )
        completed_run(area, "p-0123456789abcdef", "experiments/01-x/output/x.jsonl")
        rc, _, _, sent = run(area, CLEAN, "--mode", "analysis")
        self.assertEqual(rc, 0)
        prompt = sent[0]
        self.assertIn("MODE: analysis", prompt)
        # after a measurement the auditor names the ways the gates print, not
        # a new registration value
        self.assertIn("After the first measurement the registration binds", prompt)
        routes = prompt.split("===== WAYS OUT OF A BLOCKER =====\n")[1]
        for name, _ in ways_out.WAYS_OUT:
            self.assertIn(f"    {name}: ", routes)
        # the record names the run whose rows the auditor read
        record = next((area / "audits").glob("*-analysis.toml")).read_text()
        self.assertIn('run_id = "2026-01-01T00-00-00_0001"', record)
        self.assertIn(
            "===== ROWS experiments/01-x/output/x.jsonl (81 line(s); "
            "the first 50 and last 20 are shown) =====",
            prompt,
        )
        self.assertIn('\n1: {"i": 1,', prompt)
        self.assertIn('\n50: {"i": 50,', prompt)
        self.assertIn("\n… 11 line(s) not shown …\n62: ", prompt)
        self.assertRegex(
            prompt, r"\n81: .{2000} … \[\d+ more chars\]"
        )  # cut, not dropped
        self.assertNotIn('\n51: {"i": 51,', prompt)
        self.assertIn("runs/2026-01-01T00-00-00_0001/metrics.json =====", prompt)
        self.assertIn('"criterion_1_pass": true', prompt)
        # what the prompt showed is one snapshot: every shown piece stands in
        # the prompt, and the record's shown_sha is its digest, the one
        # report-check recomputes for the answering run
        shown = audit_binding.run_shown(
            area,
            area / "runs" / "2026-01-01T00-00-00_0001",
            "",
            protocol_text_of(area),
        )
        for label, text in shown.pieces:
            self.assertIn(f"===== {label} =====\n{text}\n", prompt)
        self.assertIn(f'shown_sha = "{shown.sha}"', record)

    def test_mode_analysis_without_a_run_says_so(self):
        area = repo_with()
        (area / "PROTOCOL-x0.md").write_text(
            fixture.head(id="p-0123456789abcdef") + PROTOCOL, encoding="utf-8"
        )
        rc, _, _, sent = run(area, CLEAN, "--mode", "analysis")
        self.assertEqual(rc, 0)
        self.assertIn("===== ROWS =====\nno rows: ", sent[0])
        # a prose head cannot name the run: refused as no audit, not a traceback
        prose = repo_with()
        (prose / "PROTOCOL-x0.md").write_text(PROTOCOL, encoding="utf-8")
        rc, _, err, sent = run(prose, CLEAN, "--mode", "analysis")
        self.assertEqual((rc, sent), (2, []))
        self.assertIn("head unreadable", err)

    def test_a_protocol_without_a_stamped_id_is_not_audited(self):
        """A record names the protocol it audited: without a stamped id there
        is none to name, refused before the call. The twin: stamped, it runs."""
        area = repo_with()
        (area / "PROTOCOL-x0.md").write_text(PROTOCOL, encoding="utf-8")
        rc, _, err, sent = run(area, CLEAN)
        self.assertEqual((rc, sent), (2, []))
        self.assertIn("carries no stamped id", err)
        rc, _, err, sent = run(repo_with(), CLEAN)
        self.assertEqual((rc, len(sent)), (0, 1), err)

    def test_a_preflight_audit_at_cost_seconds_without_a_run_says_it_is_early(self):
        area = repo_with()
        (area / "PROTOCOL-x0.md").write_text(
            fixture.head(id="p-0123456789abcdef", repeat_cost="low") + PROTOCOL,
            encoding="utf-8",
        )
        rc, _, err, _ = run(area, CLEAN)
        self.assertEqual(rc, 0, err)
        self.assertIn("LAB-017 The number of audits follows the cost tier", err)
        self.assertIn('repeat_cost = "low" and no completed run', err)
        # the twins: a completed run, or a dearer tier, and the line is gone
        completed_run(area, "p-0123456789abcdef", "data/out.jsonl")
        _, _, err, _ = run(area, CLEAN)
        self.assertNotIn("LAB-017", err)
        area2 = repo_with()
        (area2 / "PROTOCOL-x0.md").write_text(
            fixture.head(id="p-0123456789abcdef", repeat_cost="high") + PROTOCOL,
            encoding="utf-8",
        )
        _, _, err, _ = run(area2, CLEAN)
        self.assertNotIn("LAB-017", err)

    def test_the_findings_are_written_as_data_into_the_area(self):
        area = repo_with()
        rc, out, err, _ = run(area, WARN)
        self.assertEqual(rc, 1)
        files = sorted((area / "audits").glob("*-preflight.toml"))
        self.assertEqual(len(files), 1, err)
        # the record as the working directory reaches it (`repo.shown`:
        # resolved), on stdout after the report — what the person acts on
        self.assertIn(f"findings: {files[0].resolve()}", out)
        self.assertIn("  1 · WARNING · ", out)
        text = files[0].read_text(encoding="utf-8")
        self.assertIn('grade = "WARNING"', text)
        self.assertIn('status = "open"', text)
        self.assertIn("LAB-015 Preflight audit before freezing", text)
        self.assertIn("warnings = 1", text)

    def test_a_backend_that_does_not_answer_leaves_the_failed_attempt(self):
        """The evidence an acknowledged full run's LABKIT_UNFROZEN=1 rests on —
        written by labkit-audit with the backend's words, the code, the
        promises and the time the call had; a usage error writes none."""
        area = repo_with()

        def dead(alias, prompt, **kw):
            raise audit.llm_backends.BackendError("claude-cli exit 1: quota")

        err = io.StringIO()
        with (
            mock.patch.object(audit.llm, "complete", dead),
            mock.patch.object(audit.llm, "takes_max_tokens", lambda alias: True),
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.redirect_stderr(err),
        ):
            rc = audit.main([str(area), "--mode", "preflight", "--timeout", "1200"])
        self.assertEqual(rc, 2)
        files = list((area / "audits").glob(f"*{audit_files.FAILED_SUFFIX}"))
        self.assertEqual(len(files), 1, err.getvalue())
        self.assertIn(f"recorded as {files[0]}", err.getvalue())
        self.assertIn("LABKIT_UNFROZEN=1", err.getvalue())
        tried = failed_attempts.read_failed(files[0])
        self.assertEqual(tried.error, "claude-cli exit 1: quota")
        self.assertEqual(tried.timeout_s, 1200)
        self.assertEqual(tried.scope_sha, scope_sha.area_stamp(area)[0])
        self.assertIn("--mode preflight --timeout 1200", tried.command)
        self.assertEqual(audit_records.area_records(area), [])  # no findings were made
        (attempt,) = attempts.read_journal(area)
        self.assertEqual((attempt.outcome, attempt.file), ("failed", files[0].name))
        # no answer came, so none is kept
        self.assertEqual(attempt.answer, "")
        self.assertFalse((area / "audits" / audit_files.ANSWERS).exists())
        # `rm audits/*.toml` before a new attempt: the next audit names the
        # attempt whose evidence is gone and refuses before any call
        files[0].unlink()
        err = io.StringIO()
        with (
            mock.patch.object(audit.llm, "complete", dead),
            mock.patch.object(audit.llm, "takes_max_tokens", lambda alias: True),
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.redirect_stderr(err),
        ):
            rc = audit.main([str(area), "--mode", "preflight", "--timeout", "1200"])
        self.assertEqual(rc, 2)
        self.assertIn(
            f"attempt {attempt.id} (preflight, opus) ended as failed", err.getvalue()
        )
        self.assertIn("the file is gone", err.getvalue())
        self.assertEqual(len(attempts.read_journal(area)), 1)  # no new attempt

    def test_an_unproven_answer_ends_the_sending_of_this_prompt_to_that_model(self):
        """A try a safety classifier stops costs minutes and a dollar and
        is stopped again on the same state. The first unproven
        answer is recorded with cause `unproven`; the next try with the
        same model and the same prompt is refused before any call; another
        model, or a backend that merely did not answer, may try again."""
        area = repo_with()
        calls: list[str] = []

        def stopped(alias, prompt, **kw):
            calls.append(alias)
            raise audit.llm_backends.UnprovenAnswer(
                "claude-cli: requested claude-opus-5-5, the reply was written by "
                "claude-opus-4-8, claude-opus-5-5"
            )

        def audit_once(*extra: str) -> tuple[int, str]:
            err = io.StringIO()
            with (
                mock.patch.object(audit.llm, "complete", stopped),
                mock.patch.object(audit.llm, "takes_max_tokens", lambda alias: True),
                mock.patch.object(audit.llm, "aliases", lambda: ["opus", "haiku"]),
                contextlib.redirect_stdout(io.StringIO()),
                contextlib.redirect_stderr(err),
            ):
                rc = audit.main([str(area), "--mode", "preflight", *extra])
            return rc, err.getvalue()

        rc, err = audit_once()
        self.assertEqual(rc, 2)
        self.assertIn("Do not send this prompt to opus again", err)
        # the way on names the other alias as a command, one models.toml holds
        self.assertIn("audit with another alias: `labkit-audit", err)
        self.assertIn("--model haiku`", err)
        out = io.StringIO()
        with (
            mock.patch.object(audit.llm, "aliases", lambda: ["opus", "haiku"]),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            audit.main([str(area), "--findings"])
        # --findings offers the other alias beside the handover
        self.assertIn("audit did not complete", out.getvalue())
        self.assertIn("audit with another alias: `labkit-audit", out.getvalue())
        (tried,) = failed_attempts.failed_attempts(area)
        self.assertEqual(tried.cause, "unproven")
        self.assertEqual(calls, ["opus"])

        rc, err = audit_once()
        self.assertEqual(rc, 2)
        self.assertIn("no further try with the same prompt and model", err)
        # the second try names the other alias too
        self.assertIn("--model haiku`", err)
        self.assertEqual(calls, ["opus"])  # refused before any call
        self.assertEqual(len(failed_attempts.failed_attempts(area)), 1)

        rc, _ = audit_once("--model", "haiku")
        self.assertEqual(calls, ["opus", "haiku"])  # another model may try

    def test_the_stop_binds_the_prompt_so_a_new_run_of_the_same_code_is_audited(self):
        """The twin: an unproven analysis attempt stops that prompt with that
        model; a newer run on the same code and promises makes another
        prompt, which the same model is sent."""
        area = repo_with()
        (area / "x.out").write_text("1\n", encoding="utf-8")
        first = completed_run(area, "p-0123456789abcdef", "experiments/01-x/x.out")
        sent: list[str] = []

        def stopped(alias, prompt, **kw):
            sent.append(prompt)
            raise audit.llm_backends.UnprovenAnswer("claude-cli: written by another")

        def audit_once() -> int:
            with (
                mock.patch.object(audit.llm, "complete", stopped),
                mock.patch.object(audit.llm, "takes_max_tokens", lambda alias: True),
                contextlib.redirect_stdout(io.StringIO()),
                contextlib.redirect_stderr(io.StringIO()),
            ):
                return audit.main([str(area), "--mode", "analysis"])

        self.assertEqual(audit_once(), 2)
        (tried,) = failed_attempts.failed_attempts(area)
        self.assertEqual(tried.prompt_sha, digests.digest(sent[0].encode()))
        self.assertEqual(audit_once(), 2)
        self.assertEqual(len(sent), 1)  # the same prompt: refused before any call
        shutil.copytree(first, first.with_name("2026-01-02T00-00-00_0001"))
        self.assertEqual(audit_once(), 2)
        self.assertEqual(len(sent), 2)  # the newer run: another prompt, sent
        self.assertNotEqual(sent[0], sent[1])

    def test_an_unavailable_backend_does_not_stop_the_next_try(self):
        area = repo_with()
        calls: list[str] = []

        def dead(alias, prompt, **kw):
            calls.append(alias)
            raise audit.llm_backends.BackendError("claude-cli exit 1: quota")

        for _ in range(2):
            with (
                mock.patch.object(audit.llm, "complete", dead),
                mock.patch.object(audit.llm, "takes_max_tokens", lambda alias: True),
                contextlib.redirect_stdout(io.StringIO()),
                contextlib.redirect_stderr(io.StringIO()),
            ):
                audit.main([str(area), "--mode", "preflight"])
        self.assertEqual(calls, ["opus", "opus"])
        self.assertEqual(
            [f.cause for f in failed_attempts.failed_attempts(area)],
            ["unavailable", "unavailable"],
        )

    def test_an_unknown_alias_is_a_usage_error_and_leaves_no_attempt(self):
        area = repo_with()

        def unknown(alias, *a, **kw):
            raise KeyError("no such alias")

        # the alias is looked up before the call, where models.toml says
        # whether the backend takes a cap
        with (
            mock.patch.object(audit.llm, "complete", unknown),
            mock.patch.object(audit.llm, "takes_max_tokens", unknown),
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            rc = audit.main([str(area), "--mode", "preflight", "--model", "nope"])
        self.assertEqual(rc, 2)
        self.assertFalse(
            list((area / "audits").glob("*")) if (area / "audits").is_dir() else []
        )

    def test_a_warning_is_a_finding_to_decide(self):
        self.assertEqual(run(repo_with(), WARN)[0], 1)
        self.assertEqual(run(repo_with(), BLOCK)[0], 1)

    def test_the_last_verdict_line_counts_and_must_match_the_lines(self):
        """A second verdict line below the first is read, and held to the
        finding lines like any: a withdrawn BLOCKER is no audit (exit 2)."""
        corrected = (
            BLOCK
            + "\nCorrection: no finding.\nverdict: 0 blockers, 0 warnings, 0 notes"
        )
        self.assertEqual(run(repo_with(), corrected)[0], 2)
        recounted = (
            "verdict: 2 blockers, 0 warnings, 0 notes\n"
            "verdict: 0 blockers, 0 warnings, 0 notes\nscope:\nscripts/01_measure.py"
        )
        self.assertEqual(run(repo_with(), recounted)[0], 0)

    def test_an_unreadable_report_is_no_audit(self):
        rc, _, err, _ = run(repo_with(), "Looks fine to me.")
        self.assertEqual(rc, 2)
        self.assertIn("verdict", err)

    def test_missing_standard_and_ambiguous_protocol_refuse(self):
        with mock.patch.object(rules, "STANDARD", Path("/nonexistent/standard.md")):
            rc, _, err, sent = run(repo_with(), CLEAN)
        self.assertEqual((rc, sent), (2, []))
        self.assertIn("installed without its standard", err)
        rc, _, err, sent = run(repo_with(protocols=2), CLEAN)
        self.assertEqual((rc, sent), (2, []))
        self.assertIn("--protocol", err)

    def test_the_stamp_is_taken_before_the_call(self):
        """A lib module edited while the model answers: the record names the
        code the auditor read, not the code afterwards, and the change is
        said."""
        area = repo_with()
        before = scope_sha.area_stamp(area)[0]
        lib = area.parent.parent / "lib" / "scoring.py"

        def fake(alias, prompt, **kw):
            lib.write_text("X = 0.9\n", encoding="utf-8")  # during the call
            return WARN

        err = io.StringIO()
        with (
            mock.patch.object(audit.llm, "complete", fake),
            mock.patch.object(audit.llm, "takes_max_tokens", lambda alias: True),
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.redirect_stderr(err),
        ):
            rc = audit.main([str(area), "--mode", "preflight"])
        self.assertEqual(rc, 1)
        after = scope_sha.area_stamp(area)[0]
        self.assertNotEqual(before, after)
        record = next((area / "audits").glob("*-preflight.toml")).read_text()
        self.assertIn(f'scope_sha = "{before}"', record)
        self.assertIn("stamp: ", err.getvalue())
        self.assertIn(f"scope sha {before}", err.getvalue())
        self.assertIn("stamp NOTE: the code changed", err.getvalue())
        block = promises.NO_BLOCK  # the fixture's protocol declares no tables
        self.assertIn(f'block_sha = "{block}"', record)
        self.assertNotIn("run_id", record)  # a preflight audit reads no run
        self.assertIn(
            "still `open`",
            audit_gaps.audit_coverage(
                area,
                "preflight",
                findings.AuditedState(
                    before, block, registration_of(area, preflight=True)
                ),
            )
            or "",
        )
        self.assertIn(
            "no preflight audit saw",
            audit_gaps.audit_coverage(
                area,
                "preflight",
                findings.AuditedState(
                    after, block, registration_of(area, preflight=True)
                ),
            )
            or "",
        )

    def test_a_running_audit_is_named_where_the_records_are_read(self):
        """A running audit is named where the records are read (--findings
        and adopt's gap), never taken for "no audit record yet" or "none
        has run yet"."""
        area = repo_with()
        stamp = scope_sha.area_stamp(area)[0]
        block = promises.NO_BLOCK
        running = attempts.begin(
            area, "preflight", "opus", stamp, block_sha=block, protocol="PROTOCOL-x0.md"
        )
        try:
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc = audit.main([str(area), "--findings"])
            self.assertEqual(rc, 3, err.getvalue())
            self.assertIn("a preflight audit is running — attempt", out.getvalue())
            self.assertNotIn("no audit record yet", err.getvalue())
            gap = audit_gaps.audit_coverage(
                area,
                "preflight",
                findings.AuditedState(stamp, block, registration_of(area)),
            )
            self.assertIn("a preflight audit is running", gap or "")
            self.assertNotIn("none has run yet", gap or "")
        finally:
            running.end("none", error="test")
        gap = audit_gaps.audit_coverage(
            area,
            "preflight",
            findings.AuditedState(stamp, block, registration_of(area)),
        )
        self.assertIn("none has run yet", gap or "")  # the twin: none running

    def test_a_finding_written_with_a_dash_or_colon_is_read(self):
        """`BLOCKER — …` and `BLOCKER: …` are findings: the record holds what
        the verdict counts and never reads as covered without them."""
        report = (
            "BLOCKER — a.py:1 — implementation — wrong denominator — new class\n"
            "**BLOCKER:** b.py:2 · statement · LAB-015 Preflight audit before freezing · x\n"
            "verdict: 2 blockers, 0 warnings"
        )
        self.assertEqual(len(audit_reply.parse(report)["findings"]), 2)
        area = repo_with()
        rc, _, err, _ = run(area, report)
        self.assertEqual(rc, 1)
        record = next((area / "audits").glob("*-preflight.toml")).read_text()
        self.assertEqual(record.count("[[finding]]"), 2)

    def test_a_verdict_without_readable_findings_records_nothing(self):
        area = repo_with()
        rc, _, err, _ = run(area, "BLOCKER a.py:1 x\nverdict: 1 blockers, 0 warnings")
        self.assertEqual(rc, 2)
        self.assertIn("counts 1 blocker(s)", err)
        self.assertEqual(list(area.glob("audits/*.toml")), [])
        # the attempt is in the journal, ended without a record and why
        (attempt,) = attempts.read_journal(area)
        self.assertEqual(attempt.outcome, "none")
        self.assertIn("counts 1 blocker(s)", attempt.error)

    def test_the_attempt_states_the_time_before_the_area_was_read(self):
        """The journal's start is taken before the prompt is built: a run
        started after it counts as not shown to this audit."""
        area = repo_with()
        order: list[str] = []

        def stamp() -> str:
            order.append("time")
            return "2026-11-19T10:00:00"

        gather = audit.gather

        def reading(*a, **k):
            order.append("read")
            return gather(*a, **k)

        with (
            mock.patch.object(audit, "now_stamp", stamp),
            mock.patch.object(audit, "gather", reading),
        ):
            run(area, WARN)
        (attempt,) = attempts.read_journal(area)
        self.assertEqual(attempt.started, "2026-11-19T10:00:00")
        self.assertEqual(order[:2], ["time", "read"])

    def test_the_stamp_facts_are_printed(self):
        _, _, err, _ = run(repo_with(), WARN)
        self.assertRegex(
            err, r"stamp: \d{4}-\d\d-\d\d · scope sha [0-9a-f]{12} · 1 findings"
        )

    def test_the_summary_asks_to_decide_what_the_record_lists(self):
        """At repeat cost low notes are counted, not listed or recorded, and
        the summary asks to decide only what the record lists. The twin:
        listed notes are recorded and decided."""
        counted = WARN.replace("0 notes", "3 notes")
        _, out, err, _ = run(repo_with(), counted)
        self.assertIn(
            "1 findings to decide (0 blockers, 1 warnings, 0 notes — decide each", err
        )
        self.assertIn(
            "3 more note(s) tallied by the auditor, not listed or recorded — "
            "nothing to decide",
            err,
        )
        self.assertIn("— 1 to decide", out)  # the decision list agrees
        listed = (
            "WARNING · a.py:1 · statement · x · y · LAB-015 Preflight audit before freezing · z\n"
            "NOTE · a.py:2 · statement · x · y · LAB-015 Preflight audit before freezing · z\n"
            "verdict: 0 blockers, 1 warnings, 1 notes"
        )
        _, out, err, _ = run(repo_with(), listed)
        self.assertIn(
            "2 findings to decide (0 blockers, 1 warnings, 1 notes — decide each", err
        )
        self.assertNotIn("tallied by the auditor", err)
        self.assertIn("— 2 to decide", out)


class OneSnapshot(unittest.TestCase):
    """The audit snapshot: a file changed between
    reading and the model call cannot give a record whose digest describes
    other contents than the prompt. Inside the reading — listing, snapshot,
    rendering — a change refuses the audit; during the model call the
    record keeps the bytes the prompt showed."""

    def area(self) -> Path:
        area = repo_with()
        (area / "PROTOCOL-x0.md").write_text(
            fixture.head(id="p-0123456789abcdef") + PROTOCOL, encoding="utf-8"
        )
        rows = area / "output" / "x.jsonl"
        rows.parent.mkdir()
        rows.write_text('{"i": 1}\n', encoding="utf-8")
        completed_run(area, "p-0123456789abcdef", "experiments/01-x/output/x.jsonl")
        return area

    def audit(self, area: Path, answer=None, **hooks) -> tuple[int, str, list[str]]:
        """labkit-audit in mode analysis; HOOKS wrap a function of the
        reading (`audit_prompt.audited_run`, `audit_prompt.area_snapshot`) to
        edit the area first;
        ANSWER fakes the model (it may edit the area too)."""
        patches = []
        for name, edit in hooks.items():
            real = getattr(audit_prompt, name)

            def edited_then(*args, _real=real, _edit=edit, **kw):
                _edit()
                return _real(*args, **kw)

            patches.append(mock.patch.object(audit_prompt, name, edited_then))
        sent: list[str] = []

        def fake(alias, prompt, **kw):
            sent.append(prompt)
            if answer is not None:
                answer()
            return CLEAN

        out, err = io.StringIO(), io.StringIO()
        with contextlib.ExitStack() as stack:
            for p in patches:
                stack.enter_context(p)
            stack.enter_context(mock.patch.object(audit.llm, "complete", fake))
            stack.enter_context(
                mock.patch.object(audit.llm, "takes_max_tokens", lambda alias: True)
            )
            stack.enter_context(contextlib.redirect_stdout(out))
            stack.enter_context(contextlib.redirect_stderr(err))
            rc = audit.main([str(area), "--mode", "analysis"])
        return rc, err.getvalue(), sent

    @staticmethod
    def stamped(area: Path) -> list[str]:
        root = area.parents[1].resolve()
        return sorted(
            f.resolve().relative_to(root).as_posix()
            for f in scope_sha.area_stamp(area)[1]
        )

    @staticmethod
    def digest_of_the_prompt(prompt: str, stamped: list[str]) -> str:
        """The stamp recomputed from the bytes the prompt shows for each
        stamped file — what the record must name."""
        parts = re.split(r"^===== (.+?) =====\n", prompt, flags=re.M)
        shown = {
            label.removeprefix("FILE: "): body[:-1]  # the join's newline
            for label, body in zip(parts[1::2], parts[2::2], strict=True)
        }
        return digests.tree_digest(
            sorted((key, shown[key].encode("utf-8")) for key in stamped)
        )

    def test_an_edit_inside_the_reading_refuses_the_audit(self):
        area = self.area()
        lib = area.parents[1] / "lib" / "scoring.py"
        proto = area / "PROTOCOL-x0.md"
        for name, edit in (
            ("audited_run", lambda: lib.write_text("X = 999\n", encoding="utf-8")),
            ("audited_run", lambda: proto.write_text("# edited\n", encoding="utf-8")),
        ):
            with self.subTest(name=name):
                rc, err, sent = self.audit(area, **{name: edit})
                self.assertEqual((rc, sent), (2, []), err)
                self.assertIn("changed while it was read", err)
                self.assertEqual(audit_records.area_records(area), [])

    def test_a_script_added_between_listing_and_snapshot_refuses(self):
        """A script added between the listing and the snapshot would stand
        in the stamp and not in the prompt: the audit refuses."""
        area = self.area()
        new = area / "scripts" / "02_new.py"
        rc, err, sent = self.audit(
            area, area_snapshot=lambda: new.write_text("Y = 1\n", encoding="utf-8")
        )
        self.assertEqual((rc, sent), (2, []), err)
        self.assertIn("changed while it was read", err)

    def test_an_edit_during_the_call_leaves_the_record_on_the_prompts_bytes(self):
        area = self.area()
        lib = area.parents[1] / "lib" / "scoring.py"
        stamped, before = self.stamped(area), scope_sha.area_stamp(area)[0]
        rc, err, sent = self.audit(
            area, answer=lambda: lib.write_text("X = 999\n", encoding="utf-8")
        )
        self.assertEqual(rc, 0, err)
        (record,) = audit_records.area_records(area)
        self.assertIn("X = 0.7", sent[0])
        self.assertEqual(record.scope_sha, before)
        self.assertEqual(record.scope_sha, self.digest_of_the_prompt(sent[0], stamped))
        self.assertIn("the code changed while the auditor read it", err)

    def test_without_an_edit_the_record_covers_the_code_now(self):
        """The twin: nothing changes, the record names the stamp as it is."""
        area = self.area()
        stamped = self.stamped(area)
        rc, err, sent = self.audit(area)
        self.assertEqual(rc, 0, err)
        (record,) = audit_records.area_records(area)
        self.assertEqual(record.scope_sha, scope_sha.area_stamp(area)[0])
        self.assertEqual(record.scope_sha, self.digest_of_the_prompt(sent[0], stamped))

    def test_every_stamped_file_stands_in_the_prompt(self):
        """A file the stamp covers and the reading does not take in full —
        here one another protocol declares — is indexed, never left out."""
        area = self.area()
        other = area.parents[1] / "lib" / "other.py"
        other.write_text("def helper():\n    return 1\n", encoding="utf-8")
        block = (
            '[[promise]]\nid = "criterion-1"\nkey = "criterion_1_pass"\nsentence = "s"\n'
            'scope = ["../../lib/other.py"]\n'
        )
        (area / "PROTOCOL-x1.md").write_text(
            fixture.head(id="p-1123456789abcdef", promises=block), encoding="utf-8"
        )
        sent: list[str] = []

        def fake(alias, prompt, **kw):
            sent.append(prompt)
            return CLEAN

        with (
            mock.patch.object(audit.llm, "complete", fake),
            mock.patch.object(audit.llm, "takes_max_tokens", lambda alias: True),
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            rc = audit.main(
                [
                    str(area),
                    "--mode",
                    "preflight",
                    "--protocol",
                    str(area / "PROTOCOL-x0.md"),
                ]
            )
        self.assertEqual(rc, 0)
        self.assertIn("lib/other.py (2 lines)", sent[0])
        for key in self.stamped(area):
            self.assertIn(key, sent[0])


class DecisionListReachesThePerson(unittest.TestCase):
    """The numbered list is what the person acts on: in one pipe it comes
    after the report, so `2>&1 | tail -30` keeps it."""

    def test_in_one_pipe_the_list_comes_after_the_report(self):
        import subprocess

        area = repo_with()
        child = (
            "import sys; sys.path.insert(0, sys.argv[1])\n"
            "from unittest import mock\n"
            "from labkit.gates import audit\n"
            "import test_audit as t\n"
            "with mock.patch.object(audit.llm, 'complete', lambda a, p, **kw: t.WARN), "
            "mock.patch.object(audit.llm, 'takes_max_tokens', lambda a: True):\n"
            "    sys.exit(audit.main([sys.argv[2], '--mode', 'preflight']))\n"
        )
        p = subprocess.run(
            [
                sys.executable,
                "-c",
                child,
                str(Path(__file__).resolve().parent),
                str(area),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=120,
        )
        self.assertEqual(p.returncode, 1, p.stdout)
        out = p.stdout
        self.assertLess(out.index("verdict:"), out.index("  1 · WARNING · "), out)
        tail = "\n".join(out.splitlines()[-6:])
        self.assertIn("--decide 1", tail, out)

    def test_findings_shows_the_newest_record_without_a_call(self):
        area = repo_with()
        run(area, WARN)

        def no_call(alias, prompt, **kw):
            raise AssertionError("--findings called the model")

        out, err = io.StringIO(), io.StringIO()
        with (
            mock.patch.object(audit.llm, "complete", no_call),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
        ):
            rc = audit.main([str(area), "--findings"])
        self.assertEqual(rc, 0, err.getvalue())
        self.assertIn("1 to decide", out.getvalue())
        self.assertIn("  1 · WARNING · a.py:1", out.getvalue())
        self.assertIn("--decide 1 STATUS", out.getvalue())
        self.assertEqual(
            len(list((area / "audits").glob("*.toml"))), 1
        )  # no new record

    def _main(self, *argv: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = audit.main(list(argv))
        return rc, out.getvalue(), err.getvalue()

    def test_findings_counts_a_decided_finding_apart_and_marks_it(self):
        """A decided finding is counted apart and marked: a record whose
        findings are decided never reads as open."""
        area = repo_with()
        run(area, WARN)
        rc, _, err = self._main(str(area), "--decide", "1", "limitation", "--why", "r")
        self.assertEqual(rc, 0, err)
        rc, out, err = self._main(str(area), "--findings")
        self.assertEqual(rc, 0, err)
        self.assertIn("0 to decide, 1 decided", out)
        self.assertIn("  1 · [decided limitation] WARNING · a.py:1", out)

    def test_a_decision_on_a_record_that_does_not_exist_is_refused(self):
        """A guessed --record name is refused, not a traceback, naming the
        records the area holds."""
        area = repo_with()
        run(area, WARN)
        (held,) = (area / "audits").glob("*.toml")
        rc, _, err = self._main(
            str(area), "--decide", "1", "limitation", "--why", "r",
            "--record", "2026-11-01T00-31-analysis.toml",
        )  # fmt: skip
        self.assertEqual(rc, 2, err)
        self.assertNotIn("Traceback", err)
        self.assertIn("2026-11-01T00-31-analysis.toml", err)
        self.assertIn(held.name, err)

    def test_findings_shows_an_earlier_record_with_an_open_note(self):
        """A frozen preflight blocks on every open finding, whatever its
        grade (`findings.open_findings`), so the listing shows every record
        with an open finding, a NOTE too. The twin:
        an earlier record with nothing open stays hidden, counted."""
        area = repo_with()
        run(area, NOTE)
        run(area, CLEAN)
        run(area, CLEAN)
        noted, clean, newest = sorted(
            (area / "audits").glob("*.toml"), key=lambda p: p.stat().st_mtime_ns
        )
        out = io.StringIO()
        with (
            mock.patch.object(audit.llm, "complete", no_model_call),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            rc = audit.main([str(area), "--findings"])
        self.assertEqual(rc, 0)
        shown = out.getvalue()
        self.assertIn(f"{noted.name} — 1 to decide", shown)
        self.assertIn("  1 · NOTE · a.py:1", shown)
        self.assertIn(f"{newest.name} — no findings to decide", shown)
        self.assertNotIn(clean.name, shown)
        self.assertIn("1 earlier record(s) without an open finding not shown", shown)

    def test_not_assessable_is_offered_only_where_a_promise_is_registered(self):
        """A computation registers no promise, and `--decide` refuses every id
        an effect names: its decision list names no `--effect "<ID> not
        assessable"`. The twin: a
        protocol with a [[promise]] table keeps the route."""
        bare = repo_with()  # PROTOCOL: no [[promise]] table
        rc, out, err, _ = run(bare, BLOCK)
        self.assertEqual(rc, 1, err)
        self.assertNotIn("<ID> not assessable", out)
        self.assertIn(
            "no promise is registered to leave not assessable; a fault the claim "
            "cannot be read within: hand the protocol over",
            out,
        )
        # the decision list prints no route, only where the ways out stand
        self.assertIn(
            "the ways out, one per cause, stand in `labkit-next --guide`", out
        )
        self.assertNotIn(ways_out.NO_PROMISE_ROUTE, out)
        # and the refusal it spares: --decide holds the effect to the tables
        decided = io.StringIO()
        with contextlib.redirect_stderr(decided):
            effect = ["--not-assessable", "criterion-1"]
            rc = audit.main(
                [str(bare), "--decide", "1", "limitation", "--why", "r", *effect]
            )
        self.assertEqual(rc, 2)
        self.assertIn(
            f"effect names criterion-1 — PROTOCOL-x0.md: {ways_out.NO_PROMISE_ROUTE}",
            decided.getvalue(),
        )
        # a refusal of the effect's form, whose example is an id, names the
        # routes that work for a protocol without promises
        for effect in (["--not-assessable", "1"],):
            with self.subTest(effect=effect):
                decided = io.StringIO()
                with contextlib.redirect_stderr(decided):
                    rc = audit.main(
                        [
                            str(bare),
                            "--decide",
                            "1",
                            "limitation",
                            "--why",
                            "r",
                            *effect,
                        ]
                    )
                self.assertEqual(rc, 2)
                self.assertIn(ways_out.NO_PROMISE_ROUTE, decided.getvalue())

        promised = repo_with()
        (promised / "PROTOCOL-x0.md").write_text(
            fixture.head(promises=fixture.C1_BLOCK) + PROTOCOL, encoding="utf-8"
        )
        rc, out, err, _ = run(promised, BLOCK)
        self.assertEqual(rc, 1, err)
        self.assertIn("or limitation --not-assessable <ID>[,<ID>]", out)
        self.assertNotIn("this protocol registers no promise", out)
        decided = io.StringIO()
        with contextlib.redirect_stderr(decided):
            rc = audit.main(
                [str(promised), "--decide", "1", "limitation", "--why", "r"]
            )
        self.assertEqual(rc, 0, decided.getvalue())  # a limit's verdicts stand
        self.assertEqual(
            audit_records.area_records(promised)[-1].findings[0].effect, "stands"
        )
        self.assertNotIn(ways_out.NO_PROMISE_ROUTE, decided.getvalue())

    def test_the_ids_an_effect_may_name_come_with_their_fields(self):
        """`quality-check-2` alone does not say it is the null condition: where the
        agent has to name an id — the effect's route in the decision list,
        the refusal of an id the protocol does not register — each id
        comes with the field it stands in. The twin: a registered id
        decides."""
        area = repo_with()
        (area / "PROTOCOL-x0.md").write_text(
            fixture.head(promises=fixture.C1_BLOCK) + fixture.C1_PROSE + PROTOCOL,
            encoding="utf-8",
        )
        rc, out, err, _ = run(area, BLOCK)
        self.assertEqual(rc, 1, err)
        self.assertIn(
            "limitation --not-assessable <ID>[,<ID>] (<ID>: criterion-1 (inference "
            "criterion)) — a second auditor confirms, for each promise named, that "
            "the fault prevents judging it; name each criterion the fault prevents "
            "judging, beside the quality check — one not named keeps its recorded "
            "verdict, unless a quality check is recorded as not met",
            out,
        )
        refused = io.StringIO()
        with contextlib.redirect_stderr(refused):
            effect = ["--not-assessable", "quality-check-9"]
            rc = audit.main(
                [str(area), "--decide", "1", "limitation", "--why", "r", *effect]
            )
        self.assertEqual(rc, 2)
        self.assertIn(
            "effect names quality-check-9 — PROTOCOL-x0.md registers criterion-1 (inference "
            "criterion)",
            refused.getvalue(),
        )
        with contextlib.redirect_stderr(io.StringIO()):
            effect = ["--not-assessable", "criterion-1"]
            rc = audit.main(
                [str(area), "--decide", "1", "limitation", "--why", "r", *effect]
            )
        self.assertEqual(rc, 0)

    def test_a_decide_without_its_reason_is_refused_naming_the_reason(self):
        """`--decide 1 accepted --effect stands` without its reason: argparse
        takes `--effect` for the reason and refuses "unrecognized arguments:
        stands". The three shapes name the form, the missing reason and
        where the effect goes; the twin: the correct form decides."""
        area = repo_with()
        run(area, BLOCK)
        form = '--decide takes <n> <status> --why "<reason>"'
        for given, said in (
            (
                ["1", "limitation", "the limit"],
                f"{form} — the reason goes after --why: --why 'the limit'",
            ),
            (
                ["1", "limitation", "stands"],
                f"{form} — the reason goes after --why: --why stands",
            ),
            (["1"], f"{form} — 1 of 2 given"),
        ):
            with self.subTest(given=given):
                err = io.StringIO()
                with (
                    contextlib.redirect_stdout(io.StringIO()),
                    contextlib.redirect_stderr(err),
                ):
                    with self.assertRaises(SystemExit) as stop:
                        audit.main([str(area), "--decide", *given])
                self.assertEqual(stop.exception.code, 2)
                self.assertIn(f"labkit-audit: error: {said}\n", err.getvalue())
                self.assertNotIn("unrecognized arguments", err.getvalue())
        self.assertEqual(
            audit_records.area_records(area)[-1].findings[0].status, "open"
        )
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            rc = audit.main(
                [
                    str(area),
                    "--decide",
                    "1",
                    "limitation",
                    "--why",
                    "the limit",
                ]
            )
        self.assertEqual(rc, 0, out.getvalue())
        self.assertIn("finding 1: limitation (stands) — the limit", out.getvalue())
        decided = audit_records.area_records(area)[-1].findings[0]
        self.assertEqual((decided.status, decided.effect), ("limitation", "stands"))

    def test_an_accepted_warning_is_told_its_review_warns_and_does_not_hold(self):
        """The line under a WARNING's `stands` says what holds per grade, at
        every repeat cost: its review warns and does not hold. The twin
        (the BLOCKER's line) is in the test below."""
        f = findings.Finding(
            grade="WARNING",
            text="WARNING · a.py:1 · statement · LAB-015 Preflight audit before freezing · x",
            status="limitation",
            reason="the limit",
            effect=finding_limits.EFFECT_STANDS,
        )
        said = finding_decisions.decision_entails(
            f, Path("experiments/01-x"), Path("experiments/01-x/audits/r.toml")
        )
        self.assertIn("a second auditor's review is owed", said)
        self.assertIn("does not hold the number", said)
        self.assertIn("at every repeat cost", said)
        self.assertNotIn("does not leave", said)

    def test_a_warning_taken_back_names_no_number_and_no_handover(self):
        """An open WARNING holds no number and has no handover (that covers
        BLOCKERs); what it holds of every grade is a frozen preflight. The
        BLOCKER's twin is in the test below."""
        f = findings.Finding(
            grade="WARNING",
            text="WARNING · a.py:1 · statement · LAB-015 Preflight audit before freezing · x",
            status="open",
            reason="",
        )
        said = finding_decisions.decision_entails(
            f, Path("experiments/01-x"), Path("experiments/01-x/audits/r.toml")
        )
        self.assertIn("a frozen protocol's preflight blocks on it", said)
        self.assertNotIn("number", said)
        self.assertNotIn("handover", said)

    def test_a_take_back_owes_its_reason_and_the_list_shows_what_was_replaced(self):
        """`--decide N open` after a decision is refused without `--why`, the
        record untouched; with it the replaced decision is kept, and
        `--findings` shows each replaced decision on one line. The twin: an
        undecided finding set to `open` owes no reason and keeps nothing."""
        area = repo_with()
        run(area, BLOCK)
        record = audit_records.area_records(area)[-1].path

        def main(*words: str) -> tuple[int, str, str]:
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc = audit.main([str(area), *words])
            return rc, out.getvalue(), err.getvalue()

        written = record.read_text(encoding="utf-8")
        self.assertEqual(main("--decide", "1", "open")[0], 0)
        self.assertEqual(record.read_text(encoding="utf-8"), written)
        long_reason = "dropped the feature " + "and its rows " * 20
        self.assertEqual(main("--decide", "1", "fixed", "--why", long_reason)[0], 0)
        decided = record.read_text(encoding="utf-8")
        rc, _, err = main("--decide", "1", "open")
        self.assertEqual(rc, 2)
        self.assertIn(
            "finding 1: taking the decision `fixed` back owes a reason — why it "
            "no longer holds",
            err,
        )
        self.assertEqual(record.read_text(encoding="utf-8"), decided)
        rc, _, err = main("--decide", "1", "open", "--why", "the rows are still read")
        self.assertEqual(rc, 0, err)
        rc, _, err = main("--decide", "1", "false-positive", "--why", "a.py:1 reads b")
        self.assertEqual(rc, 0, err)
        f = audit_records.read(record).findings[0]
        self.assertEqual(
            [(d.status, d.reason) for d in f.replaced_decisions],
            [("fixed", long_reason.strip()), ("open", "the rows are still read")],
        )
        _, said, _ = main("--findings")
        shown = [x for x in said.splitlines() if x.startswith("      replaced ")]
        self.assertEqual(len(shown), 2, said)
        first, second = f.replaced_decisions
        self.assertTrue(
            shown[0].startswith(
                f"      replaced {first.until}: was fixed — dropped the feature and its rows"
            )
        )
        self.assertEqual(len(shown[0]), audit_decisions.DECISION_TEXT_WIDTH)
        self.assertTrue(shown[0].endswith("…"))
        self.assertEqual(
            shown[1],
            f"      replaced {second.until}: was open — the rows are still read",
        )
        lines = said.splitlines()
        self.assertIn("[decided false-positive]", lines[lines.index(shown[0]) - 1])

    def test_the_confirmation_says_what_the_status_entails(self):
        """The status words alone are misread, so under the decision one
        line says what the status entails
        (`finding_decisions.decision_entails`); under `fixed`, a hint when nothing
        the record binds has changed. The twin: the recorded decision is
        what was given, and a changed area draws no hint."""
        area = repo_with()
        checked = BLOCK.replace(" · z\n", " · z · check: leak_rate (must be 0)\n")
        run(area, checked)
        record = audit_records.area_records(area)[-1].path
        old = Path.cwd()
        os.chdir(area.parents[1])
        try:

            def decide(*words: str) -> str:
                out = io.StringIO()
                with (
                    contextlib.redirect_stdout(out),
                    contextlib.redirect_stderr(io.StringIO()),
                ):
                    rc = audit.main(
                        [
                            "experiments/01-x",
                            "--decide",
                            "1",
                            *fixture.decide_words(*words),
                        ]
                    )
                self.assertEqual(rc, 0, out.getvalue())
                return out.getvalue()

            review = f"`labkit-audit experiments/01-x --review --record {record.name}`"
            said = decide("fixed", "dropped the feature")
            self.assertIn(
                "fixed: a repair is claimed, confirmation pending — the next "
                "analysis audit judges it, and a BLOCKER's number does not leave "
                "before; the check owed: extend the measuring script so that its "
                "kept rows carry what `leak_rate` (must be 0) needs",
                said,
            )
            # what `fixed` means is said once, in the line below, which points to
            # labkit-next for the step
            self.assertIn(
                "what `fixed` means for this repair, and where its next step is "
                "named, is the line below",
                said,
            )
            self.assertNotIn("after a new measurement", said)
            self.assertIn(
                "any other repair: a change of code, inputs or configuration is "
                "confirmed only by an analysis audit of a run the repaired code "
                f"measured, and {record.name} judged the state before it",
                said,
            )
            self.assertIn(
                "Next: `labkit-next experiments/01-x` names the step this repair "
                "owes now.",
                said,
            )
            f = audit_records.read(record).findings[0]
            self.assertEqual(
                (f.status, f.reason, f.effect), ("fixed", "dropped the feature", "")
            )
            (area / "scripts" / "01_measure.py").write_text(SCRIPT + "# repaired\n")
            repaired = decide("fixed", "dropped the feature")
            self.assertNotIn("hint:", repaired)
            # the decision says the review no longer applies and labkit-next
            # names the step: the decision prints no action of its own
            self.assertIn(
                f"{record.name} judged the state before it, so a decision review "
                "of it no longer applies once the change is in the area",
                repaired,
            )
            self.assertIn("`labkit-next experiments/01-x`", repaired)
            self.assertNotIn("measure again", repaired)

            said = decide("limitation", "the limit")
            self.assertIn(
                "limitation: the finding holds and the number carries it as a Limitation line "
                "— give its effect on the claim in the reason; the number does not "
                "leave until a second auditor upholds it, at every repeat cost: "
                f"{review}",
                said,
            )
            f = audit_records.read(record).findings[0]
            self.assertEqual(
                (f.status, f.reason, f.effect), ("limitation", "the limit", "stands")
            )

            # a decision taken back: written, then said, exit 0 — the line
            # crashed with "status 'open' is not decided" after the write
            said = decide("open", "taken back: the repair did not hold")
            self.assertIn(
                "open: the decision is taken back and the finding is undecided "
                "again; the number does not leave while it is open, unless a "
                "handover records it open; a frozen protocol's preflight blocks "
                "on it — `labkit-audit experiments/01-x --findings` prints the "
                "command that decides it",
                said,
            )
            f = audit_records.read(record).findings[0]
            self.assertEqual(
                (f.status, f.reason, f.effect),
                ("open", "taken back: the repair did not hold", ""),
            )
            self.assertIn(
                "false-positive: the auditor misread this state — the reason must "
                "name the counter-evidence (file, line, value); a second auditor "
                f"must uphold it before the number leaves: {review}",
                decide("false-positive", "a.py:1 reads b"),
            )
            f = audit_records.read(record).findings[0]
            self.assertEqual((f.status, f.reason), ("false-positive", "a.py:1 reads b"))
            self.assertEqual(
                len(audit_records.area_records(area)), 1
            )  # nothing written beside
        finally:
            os.chdir(old)
        # a WARNING decided limitation — not assessable or standing — and a false positive
        promised = repo_with()
        (promised / "PROTOCOL-x0.md").write_text(
            fixture.head(promises=fixture.C1_BLOCK) + PROTOCOL, encoding="utf-8"
        )
        run(promised, WARN)
        for words, line in (
            (
                ["limitation", "--why", "r", "--not-assessable", "criterion-1"],
                "limitation: the finding holds and this run does not judge what it names "
                "— `criterion-1 not assessable` stands in the report's Limitation line; "
                "a second auditor's review is owed, which confirms that the fault "
                "prevents judging it",
            ),
            (
                ["limitation", "--why", "r"],
                "limitation: the finding holds and the number carries it as a Limitation line",
            ),
            (["false-positive", "--why", "r"], "(file, line, value)\n"),
        ):
            with self.subTest(words=words):
                out = io.StringIO()
                with (
                    contextlib.redirect_stdout(out),
                    contextlib.redirect_stderr(io.StringIO()),
                ):
                    rc = audit.main([str(promised), "--decide", "1", *words])
                self.assertEqual(rc, 0, out.getvalue())
                self.assertIn(line, out.getvalue())
                # a WARNING's limit with an effect — its verdicts standing, or
                # a promise left not assessable — owes a review whose absence
                # warns; a false positive on a WARNING names none
                owes_review = words[0] == "limitation"
                self.assertEqual("--review" in out.getvalue(), owes_review)

    def test_a_missing_area_is_refused_with_one_sentence_on_every_step(self):
        """A path that is no directory (`labkit-audit experiments/01-x
        --findings` from a subdirectory) is refused before any step, with
        the path as given, the working directory and the way back — never
        "no audit record yet" or a traceback. The twin: the area reached
        from the repository root is read."""
        area = repo_with()
        run(area, WARN)
        old = Path.cwd()
        os.chdir(area / "scripts")
        here = Path.cwd()  # as the sentence names it (macOS: /private/var)
        try:
            for step in (
                ["--findings"],
                ["--review"],
                ["--decide", "1", "fixed", "--why", ""],
            ):
                with self.subTest(step=step):
                    out, err = io.StringIO(), io.StringIO()
                    with (
                        mock.patch.object(audit.llm, "complete", no_model_call),
                        contextlib.redirect_stdout(out),
                        contextlib.redirect_stderr(err),
                    ):
                        rc = audit.main(["experiments/01-x", *step])
                    self.assertEqual(rc, 2)
                    self.assertEqual(
                        err.getvalue(),
                        f"labkit-audit: no such area: experiments/01-x (relative to "
                        f"{here}) — run from the repository root or give "
                        "the path from there, or the area's name as `labkit-init "
                        "exp` printed it (01-<name>)\n",
                    )
                    self.assertEqual(out.getvalue(), "")
            os.chdir(area.parents[1])
            out = io.StringIO()
            with (
                mock.patch.object(audit.llm, "complete", no_model_call),
                contextlib.redirect_stdout(out),
                contextlib.redirect_stderr(io.StringIO()),
            ):
                rc = audit.main(["experiments/01-x", "--findings"])
            self.assertEqual(rc, 0)
            self.assertIn("1 to decide", out.getvalue())
        finally:
            os.chdir(old)

    def test_findings_without_a_record_and_with_mode_are_refused(self):
        area = repo_with()
        for argv in (
            [str(area), "--findings"],
            [str(area), "--findings", "--mode", "analysis"],
        ):
            with self.subTest(argv=argv[1:]):
                err = io.StringIO()
                with (
                    contextlib.redirect_stdout(io.StringIO()),
                    contextlib.redirect_stderr(err),
                ):
                    try:
                        rc = audit.main(argv)
                    except SystemExit as exc:
                        rc = exc.code
                self.assertEqual(rc, 2, err.getvalue())


if __name__ == "__main__":
    unittest.main()


class FixVerdicts(unittest.TestCase):
    """The analysis audit judges every earlier `fixed` BLOCKER: a fix can
    miss the check the finding asked for. One verdict per shown finding,
    bound to the decision shown; what does not read refuses the record,
    what is left out stays unchecked — never resolved."""

    LEAK = "BLOCKER · scripts/01_measure.py:9 · statement · G_VRH and poisson_ratio give K · c1 · new class · drop both"

    def area(self, line: str | None = None) -> tuple[Path, Path]:
        """An area with an answering run and an earlier analysis record
        whose BLOCKER #1 (LINE, LEAK by default) is decided `fixed`."""
        area = OneSnapshot.area(OneSnapshot())
        earlier = audit_records.write(
            area,
            "analysis",
            "opus",
            "0" * 12,
            "1" * 12,
            (1, 0, 0),
            [("BLOCKER", line or self.LEAK)],
            registration={"kind": "compute"},
            protocol_id=protocol_id_of(area),
            run_id="2026-01-01T00-00-00_0001",
            shown_sha="2" * 12,
            now=0,
        )
        audit_records.write_decision(earlier, 1, "fixed", "dropped poisson_ratio")
        return area, earlier

    def audit(
        self, area: Path, answer: str, during=None, protocol: Path | None = None
    ) -> tuple[int, str, str, list[str]]:
        sent: list[str] = []

        def fake(alias, prompt, **kw):
            sent.append(prompt)
            if during is not None:
                during()
            return answer

        out, err = io.StringIO(), io.StringIO()
        with (
            mock.patch.object(audit.llm, "complete", fake),
            mock.patch.object(audit.llm, "takes_max_tokens", lambda alias: True),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
        ):
            extra = ["--protocol", str(protocol)] if protocol else []
            rc = audit.main([str(area), "--mode", "analysis", *extra])
        return rc, out.getvalue(), err.getvalue(), sent

    def new_records(self, area: Path, earlier: Path) -> list[findings.Record]:
        return [r for r in audit_records.area_records(area) if r.path != earlier]

    def test_the_prompt_shows_each_fixed_blocker_and_the_verdict_is_bound(self):
        area, earlier = self.area()
        ref = f"{earlier.name}#1"
        answer = f"FIX · {ref} · unresolved · scripts/01_measure.py:9 still reads G_VRH\n{CLEAN}"
        rc, out, err, sent = self.audit(area, answer)
        self.assertEqual(rc, 1, err)  # the unresolved finding is carried: a BLOCKER
        self.assertIn(
            f"===== EARLIER DECIDED BLOCKERS AND CORRECTIONS =====\n{ref}\n  finding: {self.LEAK}\n"
            f"  subject: statement\n  decided: fixed — dropped poisson_ratio\n",
            sent[0],
        )
        (record,) = self.new_records(area, earlier)
        (v,) = record.fix_verdicts
        decided = audit_records.read(earlier).findings[0]
        self.assertEqual(
            (v.record, v.n, v.verdict, v.decision_sha),
            (earlier.name, 1, "unresolved", finding_decisions.decision_digest(decided)),
        )
        self.assertIn(f"fix {ref}: unresolved — scripts/01_measure.py:9", out)
        # carried: the original's text under one prefix, open, counted
        (carried,) = [f for f in record.findings if f.carries]
        self.assertEqual(
            (carried.grade, carried.status, carried.carries, carried.text),
            ("BLOCKER", "open", ref, f"carried from {ref} (unresolved): {self.LEAK}"),
        )
        self.assertEqual(record.verdict[0], 1)
        self.assertIn("carried_blockers = 1", record.path.read_text(encoding="utf-8"))

    def test_a_diagnostic_changed_after_the_audit_stales_the_verdict(self):
        """The verdict rests on what the prompt showed of the run: a
        metrics.json diagnostic changed afterwards leaves the record (and its
        verdict) no longer covering the area (`shown_sha`); the twin, the
        run untouched, still covers."""
        area, earlier = self.area()
        run = area / "runs" / "2026-01-01T00-00-00_0001"
        (run / "metrics.json").write_text(
            json.dumps({"criterion_1_pass": True, "identity_r2_kept": 0.31}),
            encoding="utf-8",
        )
        answer = f"FIX · {earlier.name}#1 · resolved · metrics.json identity_r2_kept 0.31\n{CLEAN}"
        rc, _, err, sent = self.audit(area, answer)
        self.assertEqual(rc, 0, err)
        self.assertIn('"identity_r2_kept": 0.31', sent[0])
        (record,) = self.new_records(area, earlier)
        self.assertEqual(record.fix_verdicts[0].verdict, "resolved")
        text = (area / "PROTOCOL-x0.md").read_text(encoding="utf-8")

        def covering() -> list[Path]:
            return [r.path for r in audit_binding.covering_analysis(area, text, run)]

        self.assertIn(record.path, covering())
        (run / "metrics.json").write_text(
            json.dumps({"criterion_1_pass": True, "identity_r2_kept": 0.99}),
            encoding="utf-8",
        )
        self.assertNotIn(record.path, covering())

    def test_a_shown_finding_without_a_line_stays_unchecked(self):
        area, earlier = self.area()
        rc, out, err, _ = self.audit(area, CLEAN)
        self.assertEqual(rc, 0, err)
        (record,) = self.new_records(area, earlier)
        self.assertEqual(record.fix_verdicts, ())
        self.assertIn(
            f"fix {earlier.name}#1: no verdict — its follow-up stays unchecked", out
        )

    #: the FIX entry of pilot draw B-2 as the auditor wrote it,
    #: its record name replaced by the fixture's
    B2 = (
        "FIX · {ref} · unresolved · The leaked feature is still produced:\n"
        "- 00_prepare.py:66 and :83 still append `float(row['poisson_ratio'])` to train and test features.\n"
        "- 00_prepare.py:118 refuses to overwrite compounds_v1.jsonl.\n"
        "- The new run's `criterion_1_score` 0.9792 equals the 0.979 of the flagged run.\n"
        "- The closed-form probe R² the finding assigned is in no shown file.\n"
        "\n"
        "READ · PROTOCOL-bulk-modulus.md:16 · Recorded results still holds the stamp · fill it\n"
    )

    def test_a_why_over_several_lines_is_kept_whole(self):
        """The evidence below the FIX line is the verdict's ground and is
        kept whole. The blank line ends the entry,
        the READ line after it is not part of the why."""
        area, earlier = self.area()
        rc, _, err, _ = self.audit(
            area, self.B2.format(ref=f"{earlier.name}#1") + CLEAN
        )
        self.assertEqual(rc, 1, err)
        (record,) = self.new_records(area, earlier)
        why = record.fix_verdicts[0].why.splitlines()
        self.assertEqual(len(why), 5, why)
        self.assertEqual(why[0], "The leaked feature is still produced:")
        self.assertIn("no shown file", why[-1])
        self.assertNotIn("READ", record.fix_verdicts[0].why)

    def test_a_one_line_why_stays_one_line(self):
        """The twin: a FIX line followed by a blank line and a finding."""
        area, earlier = self.area()
        answer = (
            f"FIX · {earlier.name}#1 · unresolved · scripts/01_measure.py:9 still reads G_VRH\n"
            f"\n{WARN}\n"
        )
        rc, _, err, _ = self.audit(area, answer)
        self.assertEqual(rc, 1, err)
        (record,) = self.new_records(area, earlier)
        self.assertEqual(
            record.fix_verdicts[0].why, "scripts/01_measure.py:9 still reads G_VRH"
        )

    def test_an_entry_ends_at_the_next_entry_without_a_blank_line(self):
        area, earlier = self.area()
        answer = (
            f"FIX · {earlier.name}#1 · resolved · gone:\n"
            f"- 00_prepare.py:44 reads no elastic column\n{WARN}\n"
        )
        rc, _, err, _ = self.audit(area, answer)
        self.assertEqual(rc, 1, err)
        (record,) = self.new_records(area, earlier)
        self.assertEqual(
            record.fix_verdicts[0].why,
            "gone:\n- 00_prepare.py:44 reads no elastic column",
        )

    def test_an_entry_that_names_another_shown_finding_is_refused(self):
        """Two fixed BLOCKERs shown; a continuation line naming the second
        leaves open which finding the verdict judges: no record."""
        area = OneSnapshot.area(OneSnapshot())
        two = audit_records.write(
            area,
            "analysis",
            "opus",
            "0" * 12,
            "1" * 12,
            (2, 0, 0),
            [("BLOCKER", self.LEAK), ("BLOCKER", self.LEAK + " (test split)")],
            registration={"kind": "compute"},
            protocol_id=protocol_id_of(area),
            run_id="2026-01-01T00-00-00_0001",
            shown_sha="2" * 12,
            now=0,
        )
        for n in (1, 2):
            audit_records.write_decision(two, n, "fixed", "dropped poisson_ratio")
        answer = (
            f"FIX · {two.name}#1 · resolved · gone\n"
            f"- and {two.name}#2 is gone too\n\n{CLEAN}"
        )
        rc, _, err, _ = self.audit(area, answer)
        self.assertEqual(rc, 2)
        self.assertIn(f"also names {two.name}#2", err)
        self.assertEqual(self.new_records(area, two), [])

    def test_what_does_not_read_records_nothing(self):
        """A twin each for the parser: an unknown finding, a second verdict,
        a word outside the three, a FIX line in another form — no record."""
        cases = {
            "unknown": "FIX · 1970-01-01T01-00-analysis.toml#2 · resolved · gone\n",
            "second": "FIX · {ref} · resolved · gone\nFIX · {ref} · unresolved · not gone\n",
            "word": "FIX · {ref} · fixed · gone\n",
            "form": "FIX · {ref} resolved\n",
        }
        for name, lines in cases.items():
            with self.subTest(name):
                area, earlier = self.area()
                answer = lines.format(ref=f"{earlier.name}#1") + CLEAN
                rc, _, err, sent = self.audit(area, answer)
                self.assertEqual((rc, len(sent)), (2, 1), err)
                self.assertEqual(self.new_records(area, earlier), [])

    def test_a_decision_changed_while_the_auditor_read_refuses_the_record(self):
        area, earlier = self.area()
        answer = f"FIX · {earlier.name}#1 · resolved · gone\n{CLEAN}"

        def redecide():
            audit_records.write_decision(earlier, 1, "fixed", "dropped both features")

        rc, _, err, _ = self.audit(area, answer, during=redecide)
        self.assertEqual(rc, 2)
        self.assertIn("changed while the auditor read it", err)
        self.assertEqual(self.new_records(area, earlier), [])

    def test_every_decided_blocker_is_shown_and_nothing_else(self):
        """limitation and false-positive are shown like fixed, with the
        decision; an open BLOCKER and a decided WARNING are not."""
        area, earlier = self.area()
        audit_records.write_decision(earlier, 1, "limitation", "kept", "stands")
        _, _, _, sent = self.audit(area, CLEAN)
        self.assertIn(
            f"{earlier.name}#1\n  finding: {self.LEAK}\n  subject: statement\n  decided: limitation "
            f"(effect: stands) — kept\n",
            sent[0],
        )
        for grade, status in (("BLOCKER", "open"), ("WARNING", "fixed")):
            with self.subTest(grade=grade, status=status):
                area = OneSnapshot.area(OneSnapshot())
                rec = audit_records.write(
                    area,
                    "analysis",
                    "opus",
                    "0" * 12,
                    "1" * 12,
                    (1, 0, 0) if grade == "BLOCKER" else (0, 1, 0),
                    [(grade, self.LEAK.replace("BLOCKER", grade))],
                    registration={"kind": "compute"},
                    protocol_id=protocol_id_of(area),
                    run_id="2026-01-01T00-00-00_0001",
                    shown_sha="2" * 12,
                    now=0,
                )
                if status != "open":
                    audit_records.write_decision(rec, 1, status, "gone")
                rc, _, err, sent = self.audit(area, CLEAN)
                if status == "open":
                    # refused before the call: a follow-up judges decided
                    # BLOCKERs only
                    self.assertEqual((rc, sent), (2, []), err)
                    self.assertIn("stand undecided", err)
                    self.assertIn(f"{rec.name}#1", err)
                    self.assertIn("--decide 1 STATUS", err)
                    continue
                self.assertIn(
                    "===== EARLIER DECIDED BLOCKERS AND CORRECTIONS =====\nnone:",
                    sent[0],
                )

    def test_the_record_holds_its_fix_verdicts_to_their_form(self):
        area, _ = self.area()
        v = findings.FixVerdict("a.toml", 1, "3" * 12, "resolved", "gone")

        def write(mode: str, verdicts: list[findings.FixVerdict]) -> Path:
            analysis = mode == "analysis"
            return audit_records.write(
                area,
                mode,
                "opus",
                "0" * 12,
                "1" * 12,
                (0, 0, 0),
                [],
                registration={"kind": "compute"},
                protocol_id=protocol_id_of(area),
                run_id="r" if analysis else None,
                shown_sha="s" * 12 if analysis else None,
                fix_verdicts=verdicts,
            )

        with self.assertRaisesRegex(ValueError, "only an analysis audit"):
            write("preflight", [v])
        with self.assertRaisesRegex(ValueError, "second verdict"):
            write("analysis", [v, v])
        path = write("analysis", [v])
        self.assertEqual(audit_records.read(path).fix_verdicts, (v,))
        text = path.read_text(encoding="utf-8")
        for edit, problem in (
            ('verdict = "resolved"', 'verdict = "fixed"'),
            ('why = "gone"', 'why = "gone"\nextra = 1'),
            ("n = 1", 'n = "1"'),
        ):
            with self.subTest(problem):
                path.write_text(text.replace(edit, problem), encoding="utf-8")
                with self.assertRaises(findings.FindingsError):
                    audit_records.read(path)


class RequiredCheck(unittest.TestCase):
    """A finding may require the diagnostic its repair must show: the
    auditor's closing `· check: <metrics key>`, fixed when the finding is
    written and bound in its decision digest. The follow-up audit is shown
    that key's whole value from the metrics.json the prompt renders, and
    each verdict records whether the key stood there — computed by labkit,
    never by the model. No check required and a required key missing are
    two states."""

    CHECKED = FixVerdicts.LEAK + " · check: feature_sources"

    def setUp(self) -> None:
        self.fv = FixVerdicts()

    def with_metrics(self, area: Path, metrics: dict) -> None:
        run = area / "runs" / "2026-01-01T00-00-00_0001"
        (run / "metrics.json").write_text(json.dumps(metrics), encoding="utf-8")

    def verdict(self, area: Path, earlier: Path, word: str = "resolved"):
        answer = f"FIX · {earlier.name}#1 · {word} · 00_prepare.py:44\n\n{CLEAN}"
        rc, out, err, sent = self.fv.audit(area, answer)
        self.assertEqual(rc, 0, err)
        (record,) = self.fv.new_records(area, earlier)
        return record.fix_verdicts[0], sent[0], out

    def test_the_check_is_written_from_the_finding_line_and_kept_by_decisions(self):
        area, earlier = self.fv.area(self.CHECKED)
        self.assertIn('check = "feature_sources"', earlier.read_text(encoding="utf-8"))
        (f,) = audit_records.read(earlier).findings
        self.assertEqual((f.status, f.check), ("fixed", "feature_sources"))

    def test_the_decision_list_gives_the_check_as_a_work_order(self):
        """Where the person decides: a finding that names a check says what
        the measuring script owes and what follows, so the check gets
        written and a follow-up can judge the repair. The twin: a finding
        without a check names none."""
        area, earlier = self.fv.area(self.CHECKED)
        record = audit_records.read(earlier)
        lines = "\n".join(audit_decisions.decision_lines(record, area, ""))
        self.assertIn(
            "check owed before `fixed` holds: extend the measuring script so that its "
            "kept rows carry what `feature_sources` needs and `evaluate_rows()` "
            "computes it from them",
            lines,
        )
        self.assertIn("--mode analysis", lines)
        self.assertIn("the follow-up judges `fixed` by that value", lines)
        plain, plain_record = self.fv.area(FixVerdicts.LEAK)
        self.assertNotIn(
            "check owed",
            "\n".join(
                audit_decisions.decision_lines(
                    audit_records.read(plain_record), plain, ""
                )
            ),
        )
        # a WARNING with a check promises no follow-up: none judges it, so an
        # undecided one would lapse
        warned = dataclasses.replace(
            record,
            findings=[dataclasses.replace(record.findings[0], grade="WARNING")],
        )
        lines = "\n".join(audit_decisions.decision_lines(warned, area, ""))
        self.assertNotIn("the follow-up judges", lines)
        self.assertIn("no follow-up audit judges a WARNING; decide it now", lines)

    def test_the_decision_list_offers_only_the_decisions_a_subject_allows(self):
        """`--decide` refuses `limitation` for an implementation or
        undetermined finding, so the list offers such a finding its allowed
        decisions and the refusal's ways out instead. The twin: a statement
        finding keeps the limitation route."""
        undetermined = (
            FixVerdicts.LEAK.replace("· statement ·", "· undetermined ·")
            + " · check: feature_sources — confirms if poisson_ratio is listed"
        )
        for line, subject in (
            (
                FixVerdicts.LEAK.replace("· statement ·", "· implementation ·"),
                "implementation",
            ),
            (undetermined, "undetermined"),
        ):
            with self.subTest(subject=subject):
                area, earlier = self.fv.area(line)
                lines = "\n".join(
                    audit_decisions.decision_lines(
                        audit_records.read(earlier), area, ""
                    )
                )
                self.assertNotIn("      limitation: the verdicts hold", lines)
                self.assertIn(
                    f"      {subject}: decide fixed / false-positive — an {subject} "
                    "finding is no limitation",
                    lines,
                )
                self.assertIn("--handover", lines)
        area, earlier = self.fv.area(FixVerdicts.LEAK)
        lines = "\n".join(
            audit_decisions.decision_lines(audit_records.read(earlier), area, "")
        )
        self.assertIn("      limitation: the verdicts hold", lines)
        self.assertNotIn("decide fixed / false-positive", lines)

    def test_the_value_shown_is_the_snapshots_and_the_key_is_recorded_present(self):
        area, earlier = self.fv.area(self.CHECKED)
        sources = {"space_group": "column space_group", "n_sites": "structure text"}
        self.with_metrics(area, {"criterion_1_pass": True, "feature_sources": sources})
        v, prompt, _ = self.verdict(area, earlier)
        self.assertIn(
            f"  required check `feature_sources` = {json.dumps(sources)}", prompt
        )
        self.assertEqual((v.check, v.check_present), ("feature_sources", True))

    def test_a_missing_key_is_shown_missing_and_a_resolved_is_kept_as_written(self):
        area, earlier = self.fv.area(self.CHECKED)
        v, prompt, _ = self.verdict(area, earlier)
        self.assertIn(
            "required check `feature_sources`: missing in the answering run's metrics.json",
            prompt,
        )
        self.assertEqual(
            (v.verdict, v.check, v.check_present),
            ("resolved", "feature_sources", False),
        )

    def test_no_check_required_is_not_a_missing_check(self):
        area, earlier = self.fv.area()
        v, prompt, _ = self.verdict(area, earlier)
        piece = prompt.split("===== EARLIER DECIDED BLOCKERS AND CORRECTIONS =====\n")[
            1
        ].split("=====")[0]
        self.assertNotIn("required check", piece)
        self.assertEqual((v.check, v.check_present), ("", None))
        (record,) = self.fv.new_records(area, earlier)
        self.assertNotIn("check_present", record.path.read_text(encoding="utf-8"))

    def test_an_undetermined_finding_is_settled_by_its_checks_value(self):
        """The follow-up on an undetermined finding: with the check shown,
        `unresolved` names what the fault turned out to be and the carried
        finding takes that subject, `resolved` clears it; with the check
        missing, `not_assessable` carries it undetermined. Every other
        combination records nothing."""
        line = (
            FixVerdicts.LEAK.replace("· statement ·", "· undetermined ·")
            + " · check: feature_sources — confirms if poisson_ratio is listed"
        )
        shown = {
            "criterion_1_pass": True,
            "feature_sources": {"poisson_ratio": "column"},
        }
        for metrics, answer, carried in (
            (
                shown,
                "unresolved · implementation · poisson_ratio still read",
                "implementation",
            ),
            (shown, "resolved · only G_VRH listed", None),
            (
                {"criterion_1_pass": True},
                "not_assessable · the check is missing",
                "undetermined",
            ),
        ):
            with self.subTest(answer=answer):
                area, earlier = self.fv.area(line)
                self.with_metrics(area, metrics)
                text = f"FIX · {earlier.name}#1 · {answer}\n\n{CLEAN}"
                rc, _, err, _ = self.fv.audit(area, text)
                self.assertEqual(rc, 0 if carried is None else 1, err)
                (record,) = self.fv.new_records(area, earlier)
                self.assertEqual(
                    [f.subject for f in record.findings],
                    [] if carried is None else [carried],
                )
        for metrics, answer, says in (
            (shown, "not_assessable · cannot tell", "is shown"),
            (shown, "unresolved · poisson_ratio still read", "names what the fault"),
            ({"criterion_1_pass": True}, "resolved · fine now", "needs its check"),
        ):
            with self.subTest(answer=answer):
                area, earlier = self.fv.area(line)
                self.with_metrics(area, metrics)
                text = f"FIX · {earlier.name}#1 · {answer}\n\n{CLEAN}"
                rc, _, err, _ = self.fv.audit(area, text)
                self.assertEqual(rc, 2, err)
                self.assertIn(says, err)
                self.assertEqual(self.fv.new_records(area, earlier), [])

    def test_the_check_is_part_of_the_decision_digest(self):
        """A changed or removed check is another decision; a finding without
        one keeps its check-less digest."""
        base = findings.Finding("BLOCKER", "x", "fixed", "r")
        legacy = digests.digest(
            runs.as_stored(["BLOCKER", "x", "fixed", "r", ""]).encode("utf-8")
        )
        self.assertEqual(finding_decisions.decision_digest(base), legacy)
        with_check = findings.Finding("BLOCKER", "x", "fixed", "r", "", "a_key")
        other = findings.Finding("BLOCKER", "x", "fixed", "r", "", "b_key")
        seen = {finding_decisions.decision_digest(f) for f in (base, with_check, other)}
        self.assertEqual(len(seen), 3)

    def test_a_check_changed_or_removed_later_stales_the_verdict(self):
        """The verdict binds the decision as shown, check included: the same
        record with the check removed or renamed no longer has the verdict's
        digest; untouched, it still has it."""
        area, earlier = self.fv.area(self.CHECKED)
        v, _, _ = self.verdict(area, earlier)
        text = earlier.read_text(encoding="utf-8")

        def digest_now() -> str:
            return finding_decisions.decision_digest(
                audit_records.read(earlier).findings[0]
            )

        self.assertEqual(digest_now(), v.decision_sha)
        for edited in (
            text.replace('check = "feature_sources"\n', ""),
            text.replace('check = "feature_sources"', 'check = "identity_r2"'),
        ):
            earlier.write_text(edited, encoding="utf-8")
            self.assertNotEqual(digest_now(), v.decision_sha)
        earlier.write_text(text, encoding="utf-8")
        self.assertEqual(digest_now(), v.decision_sha)

    def test_a_check_edited_while_the_auditor_read_refuses_the_record(self):
        area, earlier = self.fv.area(self.CHECKED)
        answer = f"FIX · {earlier.name}#1 · resolved · gone\n\n{CLEAN}"
        text = earlier.read_text(encoding="utf-8")

        def drop_check():
            earlier.write_text(
                text.replace('check = "feature_sources"\n', ""), encoding="utf-8"
            )

        rc, _, err, _ = self.fv.audit(area, answer, during=drop_check)
        self.assertEqual(rc, 2)
        self.assertIn("changed while the auditor read it", err)

    def test_a_check_field_that_does_not_read_records_nothing(self):
        area = OneSnapshot.area(OneSnapshot())
        answer = f"{FixVerdicts.LEAK} · check: Feature Sources\nverdict: 1 blockers, 0 warnings, 0 notes"
        rc, _, err, _ = self.fv.audit(area, answer)
        self.assertEqual(rc, 2, err)
        self.assertIn("check field that does not read", err)
        self.assertEqual(list((area / "audits").glob("*-analysis.toml")), [])

    def test_the_record_holds_check_and_presence_together(self):
        area, earlier = self.fv.area(self.CHECKED)
        v, _, _ = self.verdict(area, earlier)
        (record,) = self.fv.new_records(area, earlier)
        text = record.path.read_text(encoding="utf-8")
        self.assertIn('check = "feature_sources"\ncheck_present = false', text)
        record.path.write_text(
            text.replace("check_present = false\n", ""), encoding="utf-8"
        )
        with self.assertRaises(findings.FindingsError):
            audit_records.read(record.path)


#: the answers of the second fixed-followup pilot, kept in the repo
PILOT2 = (
    Path(__file__).resolve().parents[1]
    / "docs"
    / "usability"
    / "2026-10-26-fixed-followup-pilot-2"
)


#: the rule an archived analysis answer is given where it names none: the
#: pilots answered before the rule field (`finding_line.active_rule_of`)
ARCHIVED_RULE = "LAB-050 Analysis audit before reporting"


def with_subject(text: str, subject: str = "statement") -> str:
    """TEXT, a finding answered without the subject field, with SUBJECT as
    the third field of its grade line, and ARCHIVED_RULE after it where the
    finding names no rule: the archived pilot answers stay as they were
    answered."""
    first, newline, rest = text.partition("\n")
    grade, place, *more = first.split(" · ")
    # a rule field opens a field; an id inside a sentence names none
    named = re.search(
        r"(?:^|\s[·—–]\s)[`*\"'\s]*(LAB-\d{3}|new class)", text, re.I | re.M
    )
    fields = [grade, place, subject, *([] if named else [ARCHIVED_RULE]), *more]
    return " · ".join(fields) + newline + rest


class CheckNote(unittest.TestCase):
    """The check field may carry what its value must show, after the key,
    in one of two forms to the end of the line; only the key is
    machine-read, the note is kept whole and bound. Six answers of the
    second pilot write it so."""

    def test_pilot_answers_preserve_check_keys_and_notes(self):
        for name in ("C-1", "C-2", "C-3", "D-1", "D-2", "D-3"):
            with self.subTest(name):
                answer = (PILOT2 / f"{name}.report.txt").read_text(encoding="utf-8")
                result = audit_reply.parse(answer)
                area = repo_with()
                path = audit_records.write(
                    area,
                    "analysis",
                    "opus",
                    "0" * 12,
                    "1" * 12,
                    result["verdict"],
                    [(g, with_subject(t)) for g, t in result["findings"]],
                    registration={"kind": "fit"},
                    protocol_id=protocol_id_of(area),
                    run_id="r",
                    shown_sha="s" * 12,
                )
                checked = [f for f in audit_records.read(path).findings if f.check]
                self.assertEqual(len(checked), 1)
                (f,) = checked
                self.assertTrue(f.check.startswith("a2_"), f.check)
                self.assertTrue(f.check_note, f.text[-200:])
                # the note is the line's text after the key, whole
                self.assertTrue(f.text.rstrip(" )").endswith(f.check_note.rstrip(")")))

    def test_the_forms_that_read(self):
        cases = {
            "x · check: quality_check_2_spread": ("quality_check_2_spread", ""),
            "x · check: `quality_check_2_spread`": ("quality_check_2_spread", ""),
            "x · check: quality_check_2_spread (per seed; the band (0.15) must hold)": (
                "quality_check_2_spread",
                "per seed; the band (0.15) must hold",
            ),
            "x · check: quality_check_2_spread — the score per seed": (
                "quality_check_2_spread",
                "the score per seed",
            ),
            # a sentence's closing period: kept in a dash note, and after the
            # parenthesis it voids nothing
            "x · check: quality_check_2_spread — the score per seed.": (
                "quality_check_2_spread",
                "the score per seed.",
            ),
            "x · check: quality_check_2_spread (per seed; the band (0.15) must hold).": (
                "quality_check_2_spread",
                "per seed; the band (0.15) must hold",
            ),
            "x · no check here": ("", ""),
        }
        for line, want in cases.items():
            with self.subTest(line):
                self.assertEqual(required_check.check_of(line), want)

    def test_the_forms_that_do_not_read(self):
        for line in (
            "x · check: a2 spread",
            "x · check: quality_check_2_spread (per seed) and more",
            "x · check: quality_check_2_spread (per seed). And more",
            "x · check: quality_check_2_spread (per seed)..",
            "x · check: quality_check_2_spread ()",
            "x · check: quality_check_2_spread ().",
            "x · check: quality_check_2_spread: per seed",
            "x · check: quality_check_2_spread · check: quality_check_2_mean",
            "x · check: A2_Spread",
        ):
            with self.subTest(line):
                with self.assertRaises(ValueError):
                    required_check.check_of(line)

    def test_a_period_after_the_note_records_the_whole_answer(self):
        """A line in the shape labkit's auditor writes: a note in parentheses
        with a semicolon, closed by a period; its twin, the same line
        without the period, reads alike."""
        line = (
            "BLOCKER · a.py:1 · statement · a count misses some values · one passes · LAB-015 "
            "Preflight audit before freezing · count them in every group · check: "
            "interpretation_1_count (the values counted per group; it must be zero when interpretation_1_pass "
            "is true)"
        )
        for ending in (".", ""):
            with self.subTest(ending=ending):
                area = repo_with()
                answer = f"{line}{ending}\nverdict: 1 blockers, 0 warnings, 0 notes"
                rc, _, err, _ = run(area, answer)
                self.assertEqual(rc, 1, err)
                (record,) = audit_records.area_records(area)
                (f,) = record.findings
                self.assertEqual(f.check, "interpretation_1_count")
                self.assertTrue(
                    f.check_note.endswith(
                        "it must be zero when interpretation_1_pass is true"
                    )
                )

    def test_the_note_is_bound_with_the_check(self):
        def f(note: str) -> findings.Finding:
            return findings.Finding(
                "BLOCKER", "x", "fixed", "r", "", "quality_check_2_spread", note
            )

        self.assertNotEqual(
            finding_decisions.decision_digest(f("per seed")),
            finding_decisions.decision_digest(f("mean")),
        )
        self.assertNotEqual(
            finding_decisions.decision_digest(f("per seed")),
            finding_decisions.decision_digest(f("")),
        )

    def test_a_decision_keeps_the_note(self):
        fv = FixVerdicts()
        area, earlier = fv.area(
            FixVerdicts.LEAK + " · check: feature_sources (every column named)"
        )
        (f,) = audit_records.read(earlier).findings
        self.assertEqual(
            (f.status, f.check, f.check_note),
            ("fixed", "feature_sources", "every column named"),
        )
        self.assertIn(
            'check_note = "every column named"', earlier.read_text(encoding="utf-8")
        )


class FileCheck(unittest.TestCase):
    """A repair that a file confirms — a model's weights, not a computed
    value — is required as `· check: file:<path>`, so the follow-up is
    shown the file it confirms the repair from. The check stands
    where the run declares the file as a dependency shown whole; a file
    named only by its digest does not answer it. Each with its twin."""

    MODEL = "experiments/01-x/data/model.json"
    CHECKED = (
        FixVerdicts.LEAK + f" · check: file:{MODEL} — std holds standard deviations"
    )

    def declare(self, area: Path, content: bytes) -> None:
        """The answering run reads data/model.json (CONTENT) as a predictor."""
        model = area / "data" / "model.json"
        model.parent.mkdir(exist_ok=True)
        model.write_bytes(content)
        path = area / "runs" / "2026-01-01T00-00-00_0001" / "config.json"
        cfg = json.loads(path.read_text(encoding="utf-8"))
        digest = digests.file_digest(model)[: runs.RECORD_SHA_CHARS]
        cfg["data"] = {
            "predictor_primary": {
                "path": self.MODEL,
                "sha256": digest,
                "rows": None,
                **fixture.PLAIN_ORIGIN,
            }
        }
        path.write_text(json.dumps(cfg), encoding="utf-8")

    def test_the_file_form_reads_and_a_loose_one_refuses(self):
        self.assertEqual(
            required_check.check_of(self.CHECKED),
            (f"file:{self.MODEL}", "std holds standard deviations"),
        )
        with self.assertRaises(ValueError):
            required_check.check_of(
                FixVerdicts.LEAK + " · check: file: data/model.json"
            )

    def test_the_work_order_asks_to_declare_the_file(self):
        order = required_check.check_order(f"file:{self.MODEL}", "std holds sds")
        self.assertIn(f"declare `{self.MODEL}` (std holds sds)", order)
        self.assertIn("PREDICTOR_FILES", order)
        self.assertNotIn("metrics.json", order)

    def test_a_declared_text_file_answers_the_check_and_a_binary_does_not(self):
        rc = RequiredCheck()
        rc.setUp()
        area, earlier = rc.fv.area(self.CHECKED)
        self.declare(area, b'{"std": [12.0, 16.0]}')
        v, prompt, _ = rc.verdict(area, earlier)
        self.assertIn(
            f"required check `file:{self.MODEL}` (std holds standard deviations): "
            f"shown above under `DEPENDENCY {self.MODEL} (predictor_primary",
            prompt,
        )
        self.assertIn('{"std": [12.0, 16.0]}', prompt)
        self.assertEqual((v.check, v.check_present), (f"file:{self.MODEL}", True))
        area, earlier = rc.fv.area(self.CHECKED)
        self.declare(area, b"\x80\x04\xff\xfe")
        v, prompt, _ = rc.verdict(area, earlier)
        self.assertIn(
            f"required check `file:{self.MODEL}`: not among the answering run's "
            f"dependencies shown whole",
            prompt,
        )
        self.assertEqual(v.check_present, False)

    def test_report_check_finds_the_file_where_the_follow_up_did(self):
        g = FollowupGate()
        g.setUp()
        area, r1 = g.fv.area(self.CHECKED)
        g.follow_up(area, f"FIX · {r1.name}#1 · resolved · std holds sds")
        (line,) = g.gate(area)
        self.assertIn(f"declare `{self.MODEL}`", line)
        self.declare(area, b'{"std": [12.0, 16.0]}')
        g.follow_up(area, f"FIX · {r1.name}#1 · resolved · std holds sds")
        self.assertEqual(g.gate(area), [])


class KeptAnswer(unittest.TestCase):
    """The model's answer is kept before anything reads it, and the
    attempt's end names it — a record or not, so an answer that does not
    read survives. A kept answer releases nothing; a lost one is a gap."""

    def kept(self, area: Path) -> tuple[attempts.Attempt, Path]:
        (attempt,) = attempts.read_journal(area)
        return attempt, area / "audits" / attempt.answer

    def test_an_answer_that_does_not_read_is_kept_with_the_refusal(self):
        area = repo_with()
        answer = f"{BLOCK.splitlines()[0]} · check: a2 spread\nverdict: 1 blockers, 0 warnings, 0 notes"
        rc, _, err, _ = run(area, answer)
        self.assertEqual(rc, 2, err)
        self.assertEqual(audit_records.area_records(area), [])
        attempt, path = self.kept(area)
        self.assertEqual(attempt.outcome, "none")
        self.assertIn("check field that does not read", attempt.error)
        self.assertEqual(attempt.answer, f"{audit_files.ANSWERS}/{attempt.id}.txt")
        self.assertEqual(path.read_text(encoding="utf-8"), answer)

    def test_an_answer_that_does_not_read_names_its_way_out(self):
        """A refusal of an answer that ends its attempt without a record
        names the way on: draw again (or the refusal's own fix), the kept
        answer, and `--findings` with its handover."""
        unreadable = (
            f"{BLOCK.splitlines()[0]} · check: a2 spread\n"
            "verdict: 1 blockers, 0 warnings, 0 notes"
        )
        cases = {
            "a field": (unreadable, ways_out.ANSWER_AGAIN),
            "no verdict": ("I read it; it looks fine.", ways_out.ANSWER_AGAIN),
            "the auditor refused": (
                "refused: protocol not filled",
                "answer what it names, then run the audit again",
            ),
            # a heading is the refusal still, not an answer out of form
            "the auditor refused as a heading": (
                "## refused: protocol not filled — the audit reads the FILLED protocol",
                "answer what it names, then run the audit again",
            ),
        }
        for name, (answer, fix) in cases.items():
            with self.subTest(name):
                area = repo_with()
                rc, out, err, _ = run(area, answer)
                self.assertEqual(rc, 2, err)
                # no report on stdout beside a refusal: it would read as an audit
                self.assertNotIn(answer.splitlines()[0], out)
                attempt, path = self.kept(area)
                self.assertEqual(attempt.outcome, "none")
                findings_command = audit.audit_command(area, "--findings")
                self.assertIn(
                    f". Next: {fix}; the answer is kept in "
                    f"{path.resolve().as_posix()}; `{findings_command}` names this "
                    "call and offers the handover",
                    err,
                )

    def test_a_record_that_does_not_read_names_its_restore_not_a_draw(self):
        """The refusal's first way follows its cause: a readable answer
        refused because another record of the area does not read is not
        drawn again — the record is restored (`audit_records.record_way`)."""
        area = repo_with()
        (area / "audits").mkdir()
        (area / "audits" / "2026-01-01T00-00-preflight.toml").write_text(
            "not toml [", encoding="utf-8"
        )
        rc, _, err, _ = run(area, WARN)
        self.assertEqual(rc, 2, err)
        attempt, path = self.kept(area)
        self.assertEqual(attempt.outcome, "none")
        self.assertIn(
            f". Next: {audit_records.record_way(area)}; the answer is kept in "
            f"{path.resolve().as_posix()}",
            err,
        )
        self.assertNotIn(ways_out.ANSWER_AGAIN, err)

    def test_a_recorded_answer_is_kept_too(self):
        area = repo_with()
        rc, _, err, _ = run(area, WARN)
        self.assertEqual(rc, 1, err)
        attempt, path = self.kept(area)
        self.assertEqual(attempt.outcome, "record")
        self.assertEqual(path.read_text(encoding="utf-8"), WARN)

    def test_a_kept_answer_that_is_gone_is_a_gap(self):
        area = repo_with()
        run(area, WARN)
        attempt, path = self.kept(area)
        self.assertEqual(attempts.area_gaps(area).blockers, [])
        path.unlink()
        (gap,) = attempts.area_gaps(area).blockers
        self.assertIn(
            f"ended as record with its answer kept in audits/{attempt.answer}", gap
        )


def findings_listing(area: Path) -> tuple[int, str]:
    """`labkit-audit AREA --findings` without a model call: (exit, stdout
    and stderr together)."""

    def no_call(alias, prompt, **kw):
        raise AssertionError("--findings called the model")

    with mock.patch.object(audit.llm, "complete", no_call):
        return run_main(audit.main, [str(area), "--findings"])


class UnrecordedCall(unittest.TestCase):
    """An audit attempt the journal ended without a record (`none`: an
    answer that did not read, its answer kept) is a failed call for
    `--findings`, as the stamped AGENTS.md says: named with its kept
    answer, the handover offered, exit 2 — until a completed audit of its
    mode, on the same code and promise block, comes after it in the
    journal; a `-failed.toml` by the same rule. An earlier completed audit
    does not hide a later failed call."""

    UNREADABLE = (
        f"{BLOCK.splitlines()[0]} · check: a2 spread\n"
        "verdict: 1 blockers, 0 warnings, 0 notes"
    )

    def unrecorded(self) -> tuple[Path, attempts.Attempt]:
        area = repo_with()
        rc, _, err, _ = run(area, self.UNREADABLE)
        self.assertEqual(rc, 2, err)
        (attempt,) = attempts.read_journal(area)
        self.assertEqual(attempt.outcome, "none")
        return area, attempt

    def test_findings_names_the_call_its_answer_and_the_handover(self):
        area, attempt = self.unrecorded()
        rc, out = findings_listing(area)
        self.assertEqual(rc, 2, out)
        self.assertIn(
            f"audit did not complete: attempt {attempt.id} (preflight, opus) ended "
            "without a record: a check field that does not read",
            out,
        )
        answer = (area / "audits" / attempt.answer).resolve()
        self.assertTrue(answer.is_file())
        self.assertIn(f"its answer is kept in {answer.as_posix()}", out)
        self.assertIn("--handover", out)
        self.assertNotIn("--decide", out)
        self.assertNotIn("no audit record yet", out)

    def test_an_earlier_audit_covers_no_later_failed_call(self):
        """The reproduced case: a completed audit, then a failed call on the
        same code and promises — the call stands, exit 2."""
        area = repo_with()
        rc, _, err, _ = run(area, WARN)
        self.assertEqual(rc, 1, err)
        rc, _, err, _ = run(area, self.UNREADABLE)
        self.assertEqual(rc, 2, err)
        late = attempts.read_journal(area)[-1]
        rc, out = findings_listing(area)
        self.assertEqual(rc, 2, out)
        self.assertIn(f"audit did not complete: attempt {late.id}", out)
        self.assertIn("--handover", out)
        # and a backend that did not answer, by the same rule
        err = io.StringIO()
        with (
            mock.patch.object(
                audit.llm,
                "complete",
                side_effect=audit.llm_backends.BackendError("down"),
            ),
            mock.patch.object(audit.llm, "takes_max_tokens", lambda alias: True),
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.redirect_stderr(err),
        ):
            rc = audit.main([str(area), "--mode", "preflight"])
        self.assertEqual(rc, 2, err.getvalue())
        (tried,) = failed_attempts.failed_attempts(area)
        rc, out = findings_listing(area)
        self.assertEqual(rc, 2, out)
        self.assertIn(f"audit did not complete: {tried.path.name}", out)

    def test_a_later_audit_of_its_mode_protocol_and_block_supersedes_it(self):
        """The twins of the supersession: a later audit under another
        promise block, or a later record of another mode, does not supersede
        the call; the audit run again on the registered promises does — the
        call is shown as superseded, never as open, exit 0."""
        area, attempt = self.unrecorded()
        protocol = area / "PROTOCOL-x0.md"
        registered = protocol.read_text(encoding="utf-8")
        protocol.write_text(
            fixture.head(id="p-0123456789abcdef", promises=fixture.C1_BLOCK) + PROTOCOL,
            encoding="utf-8",
        )
        rc, _, err, _ = run(area, WARN)
        self.assertEqual(rc, 1, err)
        (other,) = audit_records.area_records(area)
        self.assertNotEqual(other.block_sha, attempt.block_sha)
        rc, out = findings_listing(area)
        self.assertEqual(rc, 2, out)
        self.assertIn(f"audit did not complete: attempt {attempt.id}", out)
        later = attempts.begin(
            area,
            "analysis",
            "opus",
            attempt.scope_sha,
            block_sha=attempt.block_sha,
            protocol=attempt.protocol,
        )
        analysis = audit_records.write(
            area,
            "analysis",
            "opus",
            attempt.scope_sha,
            attempt.block_sha,
            (0, 0, 0),
            [],
            registration={"kind": "fit"},
            protocol_id=protocol_id_of(area),
            run_id=findings.NO_RUN,
            shown_sha="s" * 12,
        )
        later.end("record", file=analysis.name)
        rc, out = findings_listing(area)
        self.assertEqual(rc, 2, out)
        self.assertIn(f"audit did not complete: attempt {attempt.id}", out)
        protocol.write_text(registered, encoding="utf-8")
        rc, _, err, _ = run(area, WARN)
        self.assertEqual(rc, 1, err)
        rc, out = findings_listing(area)
        self.assertEqual(rc, 0, out)
        self.assertIn(f"audit call superseded: attempt {attempt.id} (preflight)", out)
        self.assertNotIn(f"audit did not complete: attempt {attempt.id}", out)
        self.assertNotIn("--handover", out)

    def test_a_corrected_code_and_a_new_audit_leave_no_hold(self):
        """Counter-test 1, through labkit-audit: a failed audit, the code
        corrected, a new audit of the same mode, protocol and promise block
        on the new code — `--findings` holds nothing on the call's account
        and names it superseded with what that means; the old journal lines
        and the kept answer stay byte for byte."""
        area, attempt = self.unrecorded()
        journal = attempts.journal_path(area)
        old = journal.read_text(encoding="utf-8")
        answer = area / "audits" / attempt.answer
        kept = answer.read_bytes()
        script = area / "scripts" / "01_measure.py"
        script.write_text(SCRIPT + "# corrected\n", encoding="utf-8")
        rc, _, err, _ = run(area, CLEAN)
        self.assertEqual(rc, 0, err)
        (record,) = audit_records.area_records(area)
        self.assertNotEqual(record.scope_sha, attempt.scope_sha)  # the code moved
        rc, out = findings_listing(area)
        self.assertEqual(rc, 0, out)
        self.assertIn(
            f"audit call superseded: attempt {attempt.id} (preflight) by the later "
            f"audit {record.path.name} of its mode, protocol and promise block (its "
            f"code may differ) — {audit_decisions.SUPERSEDED_MEANS}",
            out,
        )
        self.assertNotIn("audit did not complete", out)
        self.assertNotIn("--handover", out)
        self.assertTrue(journal.read_text(encoding="utf-8").startswith(old))
        self.assertEqual(answer.read_bytes(), kept)

    def test_another_protocol_does_not_supersede(self):
        """An area of two protocols: a later audit of the other protocol
        leaves the call open; one of its own protocol supersedes it."""
        area = repo_with(2)
        rc, _, err, _ = run(area, self.UNREADABLE, "--protocol", "PROTOCOL-x0.md")
        self.assertEqual(rc, 2, err)
        (attempt,) = attempts.read_journal(area)
        self.assertEqual(attempt.protocol, "PROTOCOL-x0.md")
        rc, _, err, _ = run(area, CLEAN, "--protocol", "PROTOCOL-x1.md")
        self.assertEqual(rc, 0, err)
        rc, out = findings_listing(area)
        self.assertEqual(rc, 2, out)
        self.assertIn(f"audit did not complete: attempt {attempt.id}", out)
        rc, _, err, _ = run(area, CLEAN, "--protocol", "PROTOCOL-x0.md")
        self.assertEqual(rc, 0, err)
        rc, out = findings_listing(area)
        self.assertEqual(rc, 0, out)
        self.assertIn(f"audit call superseded: attempt {attempt.id}", out)

    def as_historical(self, area: Path, attempt: attempts.Attempt) -> str:
        """Rewrite ATTEMPT's start in AREA's journal (and its copy) in the
        older form without `block_sha` and `protocol`; return the journal's
        text."""
        journal = attempts.journal_path(area)
        rows = [json.loads(x) for x in journal.read_text(encoding="utf-8").splitlines()]
        (start,) = [
            r for r in rows if r["event"] == "started" and r["id"] == attempt.id
        ]
        self.assertEqual(start.pop("block_sha"), attempt.block_sha)
        self.assertEqual(start.pop("protocol"), attempt.protocol)
        old = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
        journal.write_text(old, encoding="utf-8")
        copy = attempts.journal_copy(area)
        if copy is not None:  # the copy keeps the lines as written
            copy.write_text(old, encoding="utf-8")
        return old

    def test_an_old_audit_start_is_refused_without_rewriting_evidence(self):
        area, attempt = self.unrecorded()
        old = self.as_historical(area, attempt)
        answer = area / "audits" / attempt.answer
        kept = answer.read_bytes()
        with self.assertRaisesRegex(attempts.AttemptError, "0.107.0"):
            attempts.read_journal(area)
        rc, out = findings_listing(area)
        self.assertEqual(rc, 2, out)
        self.assertIn(
            "audit start requires non-empty text for block_sha, protocol", out
        )
        self.assertNotIn("audit call superseded:", out)
        self.assertNotIn("Run the audit again in the current format", out)
        self.assertEqual(attempts.journal_path(area).read_text(encoding="utf-8"), old)
        self.assertEqual(answer.read_bytes(), kept)
        with mock.patch.object(audit.llm, "complete") as complete:
            rc, _, err, _ = run(area, WARN)
        self.assertEqual(rc, 2, err)
        complete.assert_not_called()
        self.assertEqual(attempts.journal_path(area).read_text(encoding="utf-8"), old)

    def test_a_failed_file_no_attempt_names_is_historical(self):
        """A `-failed.toml` from before the journal: its order is not known,
        and an audit of its mode run again now settles it."""
        area = repo_with()
        failed = failed_attempts.write_failed(
            area, "preflight", "opus", "s" * 12, "b" * 12, 60, "down", "c",
            prompt_sha="p" * 12, cause="unavailable",
        )  # fmt: skip
        rc, out = findings_listing(area)
        self.assertEqual(rc, 2, out)
        self.assertIn(f"audit did not complete, historical: {failed.name}", out)
        self.assertIn("no attempt of the journal names it", out)
        self.assertIn(f"`{audit.audit_command(area, '--mode', 'preflight')}`", out)
        rc, _, err, _ = run(area, WARN)
        self.assertEqual(rc, 1, err)
        rc, out = findings_listing(area)
        self.assertEqual(rc, 0, out)
        self.assertIn(f"audit call superseded: {failed.name} (preflight)", out)
        self.assertNotIn("audit did not complete", out)

    def test_without_a_readable_journal_no_failed_file_is_called_historical(self):
        area = repo_with()
        failed = failed_attempts.write_failed(
            area, "preflight", "opus", "s" * 12, "b" * 12, 60, "down", "c",
            prompt_sha="p" * 12, cause="unavailable",
        )  # fmt: skip
        attempts.journal_path(area).write_text("not json\n", encoding="utf-8")
        rc, out = findings_listing(area)
        self.assertEqual(rc, 2, out)
        self.assertIn("audit evidence incomplete:", out)
        self.assertIn(f"audit did not complete: {failed.name}", out)
        self.assertNotIn("historical", out)

    def test_a_review_that_ended_without_a_record_is_no_audit_call(self):
        area, attempt = self.unrecorded()
        run(area, WARN)
        journal = attempts.journal_path(area)
        lines = journal.read_text(encoding="utf-8")
        review = attempt.id.replace("preflight", "review")
        journal.write_text(
            lines
            + json.dumps(
                {
                    "event": "started",
                    "id": review,
                    "mode": "review",
                    "model": "opus",
                    "scope_sha": "x",
                    "started": "2026-01-01T00:00:00",
                    "host": "h",
                }
            )
            + "\n"
            + json.dumps({"event": "ended", "id": review, "outcome": "none"})
            + "\n",
            encoding="utf-8",
        )
        rc, out = findings_listing(area)
        self.assertEqual(rc, 0, out)
        self.assertNotIn(review, out)


#: how many reports of the fixed-followup pilots docs/usability keeps
PILOT_REPORTS = 27


def read_as_before(answer: str) -> list[tuple[str, str]]:
    """The findings of ANSWER read one line each: each finding line alone,
    stripped — the single-line reading frozen here on purpose, so the twin
    compares against it and not against the code under test."""
    body = answer[: list(audit_reply.VERDICT.finditer(answer))[-1].start()]
    return [
        (f.group(1), line.strip())
        for line in body.splitlines()
        if (f := audit_reply.FINDING.match(line))
    ]


LAB015 = "LAB-015 Preflight audit before freezing"
#: synthetic answers, no task content, in the three shapes the pilots'
#: auditors wrote a finding below its line:
#: (answer, number of the finding, its lines as the record must keep them,
#: its check and check note)
#: — bullets right below the line, effect, rule and repair after a blank
BULLETS = (
    f"WARNING · a.py:10 · statement · LAB-015 Preflight audit before freezing · one finding on one line · a value drifts · {LAB015} · fix it\n"
    "\n"
    "WARNING · a.py:20 · statement · LAB-015 Preflight audit before freezing · the head of a finding that lists its parts below:\n"
    "- part one\n"
    "- part two\n"
    "- part three\n"
    "\n"
    f"· the effect, after a blank line · {LAB015} · the smallest change\n"
    "\n"
    "NOTE · a.py:30 · statement · a note · no number changes · new class · none\n"
    "\n"
    "verdict: 0 blockers, 2 warnings, 1 notes\n"
    "scope:\n"
    "scripts/01_measure.py"
)
BULLETS_LINES = [
    "WARNING · a.py:20 · statement · LAB-015 Preflight audit before freezing · the head of a finding that lists its parts below:",
    "- part one",
    "- part two",
    "- part three",
    f"· the effect, after a blank line · {LAB015} · the smallest change",
]
#: — several findings, one whose check closes it nine lines below its grade
#: line, and check notes closed by a period
CHECK_BELOW = (
    f"BLOCKER · p.md:13 · statement · LAB-015 Preflight audit before freezing · a first blocker · a value is wrong · {LAB015} · align them\n"
    "\n"
    f"BLOCKER · a.py:5 · statement · LAB-015 Preflight audit before freezing · a second blocker · a value is wrong · {LAB015} · count them · "
    "check: interpretation_2_count (per group; it must be zero).\n"
    "\n"
    "BLOCKER · a.py:40 · statement · LAB-015 Preflight audit before freezing · the head of a finding with two causes:\n"
    "- cause one\n"
    "- cause two\n"
    "\n"
    "A paragraph of evidence. · the effect, with an assignment:\n"
    "- step one\n"
    "- step two\n"
    "- step three\n"
    "\n"
    f"· {LAB015} · the smallest change · check: quality_check_2_value (what the value must show; "
    "it holds for every group).\n"
    "\n"
    f"WARNING · a.py:50 · statement · LAB-015 Preflight audit before freezing · a warning · a value moves · {LAB015} · fix it\n"
    "\n"
    "NOTE · a.py:60 · statement · a note · nothing moves · new class · none\n"
    "\n"
    "verdict: 3 blockers, 1 warnings, 1 notes"
)
CHECK_BELOW_LINES = [
    "BLOCKER · a.py:40 · statement · LAB-015 Preflight audit before freezing · the head of a finding with two causes:",
    "- cause one",
    "- cause two",
    "A paragraph of evidence. · the effect, with an assignment:",
    "- step one",
    "- step two",
    "- step three",
    f"· {LAB015} · the smallest change · check: quality_check_2_value (what the value must show; "
    "it holds for every group).",
]
#: — indented bullets, a line of spaces, an indented paragraph, then more
#: findings, the notes tally and READ lines
INDENTED = (
    f"BLOCKER · a.py:1 · statement · LAB-015 Preflight audit before freezing · a blocker · a value is wrong · {LAB015} · fix it\n"
    "\n"
    "WARNING · a.py:2 · statement · LAB-015 Preflight audit before freezing · the head of a finding with indented evidence:\n"
    "  - evidence one\n"
    "  - evidence two\n"
    "  - evidence three\n"
    "  \n"
    "  An indented paragraph. Assignment: the number to compute.\n"
    "\n"
    f"WARNING · a.py:3 · statement · LAB-015 Preflight audit before freezing · a warning · a value moves · {LAB015} · fix it\n"
    "\n"
    "notes: 2 (not listed — repeat cost low)\n"
    "\n"
    "READ · p.md:5 · a placeholder still stands · write it back\n"
    "\n"
    "verdict: 1 blockers, 2 warnings, 2 notes"
)
INDENTED_LINES = [
    "WARNING · a.py:2 · statement · LAB-015 Preflight audit before freezing · the head of a finding with indented evidence:",
    "- evidence one",
    "- evidence two",
    "- evidence three",
    "An indented paragraph. Assignment: the number to compute.",
]


class WholeFinding(unittest.TestCase):
    """A finding may go on below its grade line and is recorded whole: it
    ends at the next finding line or a section (a FIX, READ, notes tally,
    verdict or scope line, a code fence), a blank line does not end it. The one
    shape that does not read — text below a blank line after the last
    finding — is refused with its way out. The twin: the kept pilot
    reports read exactly as before. The answers here are synthetic, in
    the shapes the pilots' auditors wrote; the pilots' own answers stay
    outside this repository."""

    SHAPES = {
        "bullets": (BULLETS, 2, BULLETS_LINES, "", ""),
        "check below": (
            CHECK_BELOW,
            3,
            CHECK_BELOW_LINES,
            "quality_check_2_value",
            "what the value must show; it holds for every group",
        ),
        "indented": (INDENTED, 2, INDENTED_LINES, "", ""),
    }
    LAB015 = LAB015

    def test_each_shape_is_recorded_whole(self):
        for name, (answer, n, lines, check, note) in self.SHAPES.items():
            with self.subTest(name):
                area = repo_with()
                rc, out, err, _ = run(area, answer)
                self.assertEqual(rc, 1, err)
                (record,) = audit_records.area_records(area)
                got = record.findings[n - 1]
                # every line the auditor wrote for the finding, in order:
                # its effect, rule, repair and check note included
                self.assertEqual(got.text.splitlines(), lines)
                self.assertEqual((got.check, got.check_note), (check, note))
                # the other findings as their one line, as before
                before = read_as_before(answer)
                self.assertEqual(len(record.findings), len(before))
                for i, (f, (_, line)) in enumerate(zip(record.findings, before), 1):
                    if i != n:
                        self.assertEqual(f.text, line)
                # the decision list gives it one line
                self.assertIn(f"  {n} · {got.one_line[:159]}", out)
                self.assertNotIn(f"  {n} · {lines[0]}\n", out)

    def test_a_check_note_closed_by_a_period_on_its_own_line(self):
        area = repo_with()
        run(area, CHECK_BELOW)
        second = audit_records.area_records(area)[0].findings[1]
        self.assertEqual(
            (second.check, second.check_note),
            ("interpretation_2_count", "per group; it must be zero"),
        )

    def test_the_kept_pilot_reports_read_as_before(self):
        reports = sorted(
            PILOT2.parent.glob("2026-10-26-fixed-followup-pilot*/*.report.txt")
        )
        self.assertEqual(len(reports), PILOT_REPORTS)
        for path in reports:
            with self.subTest(path.name):
                answer = path.read_text(encoding="utf-8")
                self.assertEqual(
                    audit_reply.parse(answer)["findings"], read_as_before(answer)
                )

    def test_text_after_the_last_finding_below_a_blank_line_is_refused(self):
        line = f"BLOCKER · a.py:1 · statement · LAB-015 Preflight audit before freezing · x · y · {self.LAB015} · z"
        verdict = "verdict: 1 blockers, 0 warnings, 0 notes"
        area = repo_with()
        answer = f"{line}\n\nOverall, fix the blocker first.\n{verdict}"
        rc, _, err, _ = run(area, answer)
        self.assertEqual(rc, 2, err)
        self.assertIn("after the last finding, below a blank line", err)
        self.assertIn(f". Next: {ways_out.ANSWER_AGAIN}; the answer is kept", err)
        self.assertEqual(audit_records.area_records(area), [])
        # the twins: directly below the last finding, or below a blank line
        # before another finding, the text is the finding's
        for answer, text in (
            (f"{line}\n- the rows show it\n{verdict}", f"{line}\n- the rows show it"),
            (
                f"{line}\n\n- the rows show it\n\nNOTE · b.py:2 · statement · new class · n\n"
                "verdict: 1 blockers, 0 warnings, 1 notes",
                f"{line}\n- the rows show it",
            ),
        ):
            with self.subTest(answer=answer):
                area = repo_with()
                rc, _, err, _ = run(area, answer)
                self.assertEqual(rc, 1, err)
                self.assertEqual(
                    audit_records.area_records(area)[0].findings[0].text, text
                )

    def test_an_empty_fix_section_said_in_words_ends_the_last_finding(self):
        # "FIX lines: none — …" below a blank line opens the (empty) FIX
        # section: the finding is whole, no fix entry is read, the verdict
        # counts.
        for closing in (
            "FIX lines: none — the area has no earlier decided BLOCKER.",
            "FIX: none",
            "**FIX lines:** none (no earlier decided BLOCKER)",
        ):
            answer = (
                f"WARNING · a.py:1 · statement · LAB-015 Preflight audit before freezing · x · y · {self.LAB015} · z\n  - evidence\n\n"
                f"{closing}\n\nverdict: 0 blockers, 1 warnings, 0 notes"
            )
            with self.subTest(closing=closing):
                parsed = audit_reply.parse(answer)
                self.assertEqual(parsed["verdict"], (0, 1, 0))
                self.assertEqual(
                    parsed["findings"],
                    [
                        (
                            "WARNING",
                            f"WARNING · a.py:1 · statement · LAB-015 Preflight audit before freezing · x · y · {self.LAB015} · z\n- evidence",
                        )
                    ],
                )

    def test_an_indented_paragraph_below_a_blank_line_is_the_last_findings(self):
        # a blank line after the last finding's evidence list, then indented
        # lines ("  Effect: …", "  · LAB-003 …"): indented, the line is the
        # finding's; an unindented one is still refused (the test above)
        verdict = "verdict: 1 blockers, 0 warnings, 0 notes"
        for tail in (
            "  Effect: the reader takes it for measured.",
            f"  · {self.LAB015} · fix it",
        ):
            answer = (
                "BLOCKER · a.py:1 · statement · LAB-015 Preflight audit before freezing · x · y:\n  - evidence one\n  - evidence two\n"
                f"  \n{tail}\n\n{verdict}"
            )
            with self.subTest(tail=tail):
                area = repo_with()
                rc, _, err, _ = run(area, answer)
                self.assertEqual(rc, 1, err)
                (f,) = audit_records.area_records(area)[0].findings
                self.assertEqual(
                    f.text,
                    "BLOCKER · a.py:1 · statement · LAB-015 Preflight audit before freezing · x · y:\n- evidence one\n- evidence two\n"
                    + tail.strip(),
                )

    def test_a_verdict_quoted_in_a_bullet_does_not_end_the_finding(self):
        line = f"BLOCKER · a.py:1 · statement · LAB-015 Preflight audit before freezing · x · y · {self.LAB015} · z"
        bullet = "- the report says verdict: 1 blockers, 0 warnings — wrong"
        area = repo_with()
        answer = f"{line}\n{bullet}\n· more\nverdict: 1 blockers, 0 warnings, 0 notes"
        rc, _, err, _ = run(area, answer)
        self.assertEqual(rc, 1, err)
        (f,) = audit_records.area_records(area)[0].findings
        self.assertEqual(f.text, f"{line}\n{bullet}\n· more")

    def test_the_check_closes_the_line_that_holds_it(self):
        """One check per finding, closing its line: the last, or the first
        with the finding's bullets below."""
        line = f"BLOCKER · a.py:1 · statement · LAB-015 Preflight audit before freezing · x · y · {self.LAB015} · z"
        area = repo_with()
        answer = (
            f"{line} · check: quality_check_2_spread (each seed)\n- per seed\n"
            "verdict: 1 blockers, 0 warnings, 0 notes"
        )
        rc, _, err, _ = run(area, answer)
        self.assertEqual(rc, 1, err)
        (f,) = audit_records.area_records(area)[0].findings
        self.assertEqual(
            (f.check, f.check_note), ("quality_check_2_spread", "each seed")
        )
        area = repo_with()
        answer = (
            f"{line} · check: quality_check_2_spread and more\n- per seed\n"
            "verdict: 1 blockers, 0 warnings, 0 notes"
        )
        rc, _, err, _ = run(area, answer)
        self.assertEqual(rc, 2, err)  # a field that does not read stays refused
        self.assertIn("check field that does not read", err)
        area = repo_with()
        answer = (
            f"{line}\n- per seed · check: quality_check_2_spread (each seed).\n"
            "verdict: 1 blockers, 0 warnings, 0 notes"
        )
        rc, _, err, _ = run(area, answer)
        self.assertEqual(rc, 1, err)
        (f,) = audit_records.area_records(area)[0].findings
        self.assertEqual(
            (f.check, f.check_note), ("quality_check_2_spread", "each seed")
        )

    def test_a_gate_names_a_whole_finding_on_one_line(self):
        """The record keeps the lines; a gate's line and the decision list
        give the finding one line (`Finding.one_line`)."""
        area = repo_with()
        answer = (
            "BLOCKER · a.py:1 · statement · LAB-015 Preflight audit before freezing · two causes:\n- one\n- two\n· y · z\n"
            "verdict: 1 blockers, 0 warnings, 0 notes"
        )
        rc, _, err, _ = run(area, answer)
        self.assertEqual(rc, 1, err)
        (record,) = audit_records.area_records(area)
        (u,) = findings.open_blockers([record])
        self.assertEqual(
            u.finding.text,
            "BLOCKER · a.py:1 · statement · LAB-015 Preflight audit before freezing · two causes:\n- one\n- two\n· y · z",
        )
        self.assertEqual(
            u.line,
            f"{record.path.name}: BLOCKER · a.py:1 · statement · LAB-015 Preflight audit before freezing · two causes: - one - two · y · z",
        )


class AuditorRefusal(unittest.TestCase):
    """The preflight auditor answers an unfilled protocol with one line,
    `refused: protocol not filled …` (`experiment-preflight.agent.md`);
    the person is shown the auditor's reason, not "no readable `verdict:`
    line"."""

    LINE = (
        "refused: protocol not filled — the audit reads the FILLED protocol "
        "(LAB-015 Preflight audit before freezing)"
    )

    def test_the_auditors_refusal_is_shown(self):
        area = repo_with()
        for answer in (self.LINE, f"```\n{self.LINE}\n```\n"):
            with self.subTest(answer=answer):
                rc, out, err, sent = run(area, answer)
                self.assertEqual(rc, 2, err)
                self.assertIn(self.LINE.removeprefix("refused: "), err)
                self.assertNotIn("no readable `verdict:` line", err)
                self.assertEqual(len(sent), 1)  # no second call for the message
                self.assertEqual(audit_records.area_records(area), [])
        attempt = attempts.read_journal(area)[-1]
        self.assertEqual(attempt.outcome, "none")
        self.assertIn("protocol not filled", attempt.error)

    def test_a_malformed_answer_that_is_no_refusal_reads_as_before(self):
        area = repo_with()
        rc, _, err, _ = run(area, "I read the protocol; it looks fine to me.")
        self.assertEqual(rc, 2, err)
        self.assertIn("no readable `verdict:` line — not an audit", err)
        self.assertNotIn("refused", err)
        self.assertEqual(audit_records.area_records(area), [])


class Carried(unittest.TestCase):
    """An earlier decided BLOCKER a follow-up does not find resolved is
    carried into the new record — open, with the origin's text, check and
    note, `carries` naming the finding it continues — and only the head of
    each origin is shown again, so a finding is carried once per record and
    its text does not grow over a chain."""

    def setUp(self) -> None:
        self.fv = FixVerdicts()

    def new_state(self, area: Path, value: int) -> None:
        """Another answering run's metrics: the next audit sees a new state."""
        run = area / "runs" / "2026-01-01T00-00-00_0001"
        (run / "metrics.json").write_text(
            json.dumps({"criterion_1_pass": True, "v": value})
        )

    def audit_with(self, area: Path, lines: str) -> findings.Record:
        rc, _, err, _ = self.fv.audit(area, f"{lines}\n\n{CLEAN}")
        self.assertIn(rc, (0, 1), err)
        return audit_records.area_records(area)[-1]

    def test_a_chain_over_three_audits_carries_once_and_keeps_the_origin_text(self):
        area, r1 = self.fv.area(
            FixVerdicts.LEAK + " · check: feature_sources (every column)"
        )
        self.new_state(area, 1)
        r2 = self.audit_with(area, f"FIX · {r1.name}#1 · unresolved · still read")
        (c2,) = [(n, f) for n, f in enumerate(r2.findings, 1) if f.carries]
        n2, f2 = c2
        self.assertEqual(
            (f2.carries, f2.check, f2.check_note),
            (f"{r1.name}#1", "feature_sources", "every column"),
        )
        audit_records.write_decision(
            r2.path, n2, "limitation", "kept as a limit", "criterion-1 not assessable"
        )
        self.new_state(area, 2)
        rc, _, err, sent = self.fv.audit(
            area, f"FIX · {r2.path.name}#{n2} · not_assessable · no check\n\n{CLEAN}"
        )
        self.assertEqual(rc, 1, err)
        piece = (
            sent[0]
            .split("===== EARLIER DECIDED BLOCKERS AND CORRECTIONS =====\n")[1]
            .split("\n=====")[0]
        )
        self.assertIn(f"{r2.path.name}#{n2}\n", piece)
        self.assertNotIn(f"{r1.name}#1\n", piece)  # only the head is shown
        r3 = audit_records.area_records(area)[-1]
        (f3,) = [f for f in r3.findings if f.carries]
        self.assertEqual(f3.carries, f"{r2.path.name}#{n2}")
        self.assertEqual(
            f3.text,
            f"carried from {r2.path.name}#{n2} (not_assessable): {FixVerdicts.LEAK} · check: feature_sources (every column)",
        )
        c = followup.chain(audit_records.area_records(area))
        self.assertEqual(c.origin[f"{r3.path.name}#{len(r3.findings)}"], f"{r1.name}#1")

    def test_a_settled_suspicion_is_judged_by_its_recorded_subject_next_time(self):
        """An undetermined finding settled `unresolved · implementation` is
        carried as that; its text keeps the origin's word. The next follow-up
        is shown the recorded subject and the prefix naming the settlement,
        takes a plain `unresolved`, and refuses a subject on it, naming the
        recorded one: the text alone keeps the origin's word."""
        area, r1 = self.fv.area(
            FixVerdicts.LEAK.replace("· statement ·", "· undetermined ·")
            + " · check: feature_sources — confirms if poisson_ratio is listed"
        )
        self.new_state(area, 1)
        r2 = self.audit_with(
            area, f"FIX · {r1.name}#1 · unresolved · implementation · still read"
        )
        ((n2, f2),) = [(n, f) for n, f in enumerate(r2.findings, 1) if f.carries]
        self.assertEqual(f2.subject, "implementation")
        self.assertTrue(
            f2.text.startswith(
                f"carried from {r1.name}#1 (unresolved as implementation): "
            )
        )
        audit_records.write_decision(r2.path, n2, "fixed", "poisson_ratio dropped")
        self.new_state(area, 2)
        ref = f"{r2.path.name}#{n2}"
        rc, _, err, _ = self.fv.audit(
            area, f"FIX · {ref} · unresolved · implementation · still read\n\n{CLEAN}"
        )
        self.assertEqual(rc, 2, err)
        self.assertIn(f"{ref} is recorded as `implementation`", err)
        rc, _, err, sent = self.fv.audit(
            area, f"FIX · {ref} · unresolved · still read\n\n{CLEAN}"
        )
        self.assertEqual(rc, 1, err)
        piece = (
            sent[0]
            .split("===== EARLIER DECIDED BLOCKERS AND CORRECTIONS =====\n")[1]
            .split("\n=====")[0]
        )
        self.assertIn(
            f"{ref}\n  finding: carried from {r1.name}#1 (unresolved as implementation): ",
            piece,
        )
        self.assertIn("\n  subject: implementation\n  decided: fixed", piece)
        (f3,) = [f for f in audit_records.area_records(area)[-1].findings if f.carries]
        self.assertEqual(f3.subject, "implementation")

    def test_resolved_carries_nothing(self):
        area, r1 = self.fv.area()
        self.new_state(area, 1)
        r2 = self.audit_with(
            area, f"FIX · {r1.name}#1 · resolved · the column is gone (repaired)"
        )
        self.assertEqual([f for f in r2.findings if f.carries], [])
        self.assertNotIn("carried_blockers", r2.path.read_text(encoding="utf-8"))

    def test_the_state_now_audited_is_not_followed_up(self):
        """A decided BLOCKER of a record of the very state the prompt shows
        is a finding of the current state — its own gates hold it."""
        area, r1 = self.fv.area()
        text = (area / "PROTOCOL-x0.md").read_text(encoding="utf-8")
        run = area / "runs" / "2026-01-01T00-00-00_0001"
        same = audit_records.write(
            area,
            "analysis",
            "opus",
            scope_sha.area_stamp(area)[0],
            promises.block_stamp(text),
            (1, 0, 0),
            [("BLOCKER", FixVerdicts.LEAK)],
            registration=registration_of(area),
            protocol_id=protocol_id_of(area),
            run_id=run.name,
            shown_sha=shown_sha(area, run),
            now=60,
        )
        audit_records.write_decision(same, 1, "false-positive", "does not apply")
        _, _, _, sent = self.fv.audit(area, CLEAN)
        piece = (
            sent[0]
            .split("===== EARLIER DECIDED BLOCKERS AND CORRECTIONS =====\n")[1]
            .split("\n=====")[0]
        )
        self.assertIn(f"{r1.name}#1", piece)
        self.assertNotIn(f"{same.name}#1", piece)

    def test_chains_that_do_not_hold_are_refused(self):
        area, r1 = self.fv.area()
        self.new_state(area, 1)
        r2 = self.audit_with(area, f"FIX · {r1.name}#1 · unresolved · still read")
        text = r2.path.read_text(encoding="utf-8")
        for bad, why in (
            (f'carries = "{r1.name}#7"', "which no record holds"),
            (f'carries = "{r2.path.name}#1"', "same or a later record"),
        ):
            with self.subTest(why):
                r2.path.write_text(
                    text.replace(f'carries = "{r1.name}#1"', bad), encoding="utf-8"
                )
                with self.assertRaisesRegex(findings.FindingsError, why):
                    followup.chain(audit_records.area_records(area))
        r2.path.write_text(text, encoding="utf-8")
        followup.chain(
            audit_records.area_records(area)
        )  # the twin: as written, it holds

    def test_two_carried_of_one_origin_in_one_record_are_refused(self):
        area, r1 = self.fv.area()
        self.new_state(area, 1)
        r2 = self.audit_with(area, f"FIX · {r1.name}#1 · unresolved · still read")
        text = r2.path.read_text(encoding="utf-8")
        table = text[text.index("[[finding]]") : text.index("[[fix_verdict]]")]
        doubled = (
            text.replace(table, table + table)
            .replace("blockers = 1", "blockers = 2")
            .replace("carried_blockers = 1", "carried_blockers = 2")
        )
        r2.path.write_text(doubled, encoding="utf-8")
        with self.assertRaisesRegex(findings.FindingsError, "carried once per record"):
            followup.chain(audit_records.area_records(area))

    def test_the_counts_hold_the_carried_findings(self):
        area, r1 = self.fv.area()
        self.new_state(area, 1)
        r2 = self.audit_with(area, f"FIX · {r1.name}#1 · unresolved · still read")
        text = r2.path.read_text(encoding="utf-8")
        self.assertIn("blockers = 1", text)
        for edit in (("carried_blockers = 1\n", ""), ("blockers = 1", "blockers = 0")):
            with self.subTest(edit):
                r2.path.write_text(text.replace(*edit, 1), encoding="utf-8")
                with self.assertRaises(findings.FindingsError):
                    audit_records.read(r2.path)
        r2.path.write_text(text, encoding="utf-8")
        self.assertEqual(audit_records.read(r2.path).verdict[0], 1)

    def test_carries_is_part_of_the_digest(self):
        base = findings.Finding("BLOCKER", "x", "limitation", "r", "stands")
        carried = findings.Finding(
            "BLOCKER", "x", "limitation", "r", "stands", "", "", "a.toml#1"
        )
        self.assertNotEqual(
            finding_decisions.decision_digest(base),
            finding_decisions.decision_digest(carried),
        )

    def test_several_protocols_each_follow_up_its_own_records(self):
        """A record names the protocol it audited: beside a second protocol
        the follow-up of the first shows its earlier BLOCKER, and the
        second's follow-up shows none of it."""
        area, r1 = self.fv.area()
        x1 = area / "PROTOCOL-x1.md"
        x1.write_text(
            fixture.head(id="p-1123456789abcdef") + PROTOCOL, encoding="utf-8"
        )
        self.assertEqual(audit_records.read(r1).protocol_id, "p-0123456789abcdef")
        rc, _, err, sent = self.fv.audit(area, CLEAN, protocol=area / "PROTOCOL-x0.md")
        self.assertEqual((rc, len(sent)), (0, 1), err)
        self.assertIn(r1.name, sent[0])
        theirs = audit_prompt.earlier_of(
            area, x1, "p-1123456789abcdef", lambda r: False, None
        )
        self.assertEqual(theirs.entries, [])
        ours = audit_prompt.earlier_of(
            area, area / "PROTOCOL-x0.md", "p-0123456789abcdef", lambda r: False, None
        )
        self.assertEqual([e.ref for e in ours.entries], [f"{r1.name}#1"])

    def test_two_protocols_follow_up_their_own_blockers_and_a_rename_keeps_them(self):
        """Each protocol of an area has its own earlier decided BLOCKER:
        each follow-up shows its own and not the other's; the protocol file
        renamed, the id keeps the binding."""
        area, r1 = self.fv.area()
        x1 = area / "PROTOCOL-x1.md"
        x1.write_text(
            fixture.head(id="p-1123456789abcdef") + PROTOCOL, encoding="utf-8"
        )
        r1x = audit_records.write(
            area,
            "analysis",
            "opus",
            "0" * 12,
            "1" * 12,
            (1, 0, 0),
            [("BLOCKER", FixVerdicts.LEAK)],
            registration={"kind": "compute"},
            protocol_id="p-1123456789abcdef",
            run_id="2026-01-01T00-00-00_0001",
            shown_sha="2" * 12,
            now=60,
        )
        audit_records.write_decision(r1x, 1, "fixed", "dropped poisson_ratio")

        def shown(protocol: Path, pid: str) -> list[str]:
            return [
                e.ref
                for e in audit_prompt.earlier_of(
                    area, protocol, pid, lambda r: False, None
                ).entries
            ]

        x0 = area / "PROTOCOL-x0.md"
        self.assertEqual(shown(x0, "p-0123456789abcdef"), [f"{r1.name}#1"])
        self.assertEqual(shown(x1, "p-1123456789abcdef"), [f"{r1x.name}#1"])
        renamed = x0.rename(area / "PROTOCOL-renamed.md")
        self.assertEqual(shown(renamed, "p-0123456789abcdef"), [f"{r1.name}#1"])

    def test_a_carry_across_protocols_is_refused(self):
        """A record on one protocol that carries a finding of a record on
        another is refused where the records are read. The twin: on its own
        protocol, the same chain holds."""
        area, r1 = self.fv.area()
        self.new_state(area, 1)
        r2 = self.audit_with(area, f"FIX · {r1.name}#1 · unresolved · still read")
        self.assertEqual(
            [r.path for r in followup.protocol_records(area, r2.protocol_id)],
            [r1, r2.path],
        )
        text = r2.path.read_text(encoding="utf-8")
        r2.path.write_text(
            text.replace(
                'protocol = "p-0123456789abcdef"', 'protocol = "p-1123456789abcdef"'
            ),
            encoding="utf-8",
        )
        with self.assertRaisesRegex(findings.FindingsError, "into a record on"):
            followup.protocol_records(area, "p-1123456789abcdef")

    def test_a_record_without_its_protocol_id_is_not_read(self):
        area, r1 = self.fv.area()
        text = r1.read_text(encoding="utf-8")
        r1.write_text(
            text.replace('protocol = "p-0123456789abcdef"\n', ""), encoding="utf-8"
        )
        with self.assertRaisesRegex(findings.FindingsError, "0.112.0 or earlier"):
            audit_records.read(r1)

    def test_a_printed_decide_line_runs_as_printed_where_several(self):
        """In an area of several protocols the `--decide` line is printed
        with `--protocol`, so it runs as printed with an effect's ids filled
        in; the twin, the same line without it, is refused."""
        area, r1 = self.fv.area()
        x0 = area / "PROTOCOL-x0.md"
        pid = re.search(r'^id = "(p-[0-9a-f]+)"', x0.read_text(encoding="utf-8"), re.M)
        assert pid is not None
        x0.write_text(
            fixture.head(
                id=pid.group(1),
                promises='[[promise]]\nid = "criterion-1"\nkey = "criterion_1_pass"\nsentence = "holds"\n'
                'scope = ["scripts/01_measure.py"]\n',
            )
            + PROTOCOL,
            encoding="utf-8",
        )
        text = x0.read_text(encoding="utf-8")
        (area / "PROTOCOL-x1.md").write_text(
            re.sub(
                r'^id = "p-[0-9a-f]+"',
                'id = "p-ffffffffffffffff"',
                text,
                count=1,
                flags=re.M,
            ),
            encoding="utf-8",
        )
        here = Path.cwd()
        try:
            os.chdir(area.parents[1])
            (line,) = [
                ln.strip()
                for ln in audit_decisions.decision_lines(
                    audit_records.read(r1), area, "", x0
                )
                if "--decide 1 " in ln
            ]
            self.assertIn("--protocol", line)
            words = shlex.split(line)
            filled = [w if w != "STATUS" else "limitation" for w in words[1:]]
            filled = [w if w != "REASON" else "known limit" for w in filled]
            effect = ["--not-assessable", "criterion-1"]
            without = [
                w
                for i, w in enumerate(filled)
                if w != "--protocol" and filled[i - 1] != "--protocol"
            ]
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                refused = audit.main(without + effect)
                rc = audit.main(filled + effect)
        finally:
            os.chdir(here)
        self.assertEqual(refused, 2)
        self.assertIn("name one with --protocol", err.getvalue())
        self.assertEqual(rc, 0, err.getvalue())
        self.assertEqual(
            audit_records.read(r1).findings[0].effect, "criterion-1 not assessable"
        )

    def test_past_the_operating_limit_the_audit_refuses(self):
        area, _ = self.fv.area()
        with mock.patch.object(audit_prompt, "EARLIER_MAX_ENTRIES", 0):
            rc, _, err, sent = self.fv.audit(area, CLEAN)
        self.assertEqual((rc, sent), (2, []))
        self.assertIn("operating limit", err)

    def test_the_record_keeps_the_size_it_measured(self):
        area, _ = self.fv.area()
        self.fv.audit(area, CLEAN)
        text = audit_records.area_records(area)[-1].path.read_text(encoding="utf-8")
        self.assertRegex(text, r"followup = \{ entries = 1, bytes = \d+ \}")


class FollowupGate(unittest.TestCase):
    """report-check holds an earlier decided BLOCKER until a follow-up of
    the state reported now finds it resolved — on its decision as it stands,
    with a required check shown — or carries it into that state, where it is
    decided like any finding. Each rule with its correct twin."""

    def setUp(self) -> None:
        self.fv = FixVerdicts()
        self.cr = Carried()
        self.cr.fv = self.fv

    def gate(self, area: Path) -> list[str]:
        ctx = report_context.checked(area, area / "PROTOCOL-x0.md")
        return [g.line for g in report_decisions.followup_findings(ctx)]

    def follow_up(self, area: Path, lines: str) -> findings.Record:
        return self.cr.audit_with(area, lines)

    def chain(self, area: Path) -> list[str]:
        """The blocker lines of report-check's whole chain."""
        ctx = report_context.checked(area, area / "PROTOCOL-x0.md")
        return [g.line for g in report_check.chain_gaps(ctx).blockers]

    def test_without_a_cover_the_missing_audit_is_the_one_blocker(self):
        """One cause, one blocker: no analysis record covers the state, so
        the analysis gap names the follow-up audit once — not again per
        earlier BLOCKER whose only missing step is that audit. The twin: a
        covering audit that judged nothing, and the hold names the BLOCKER."""
        area, r1 = self.fv.area()
        self.assertEqual(self.gate(area), [])
        lines = self.chain(area)
        self.assertEqual(
            sum("no analysis audit saw the area as it is now" in ln for ln in lines),
            1,
            lines,
        )
        self.assertFalse([ln for ln in lines if f"{r1.name}#1" in ln], lines)
        self.fv.audit(area, CLEAN)  # an audit that judged nothing
        (line,) = self.gate(area)
        self.assertIn(f"{r1.name}#1: decided `fixed`, never followed up", line)

    def test_without_a_cover_a_missing_required_check_still_holds(self):
        """A hold that owes more than the follow-up audit — a required check
        the run lacks — is its own cause and stays without a cover."""
        area, r1 = self.fv.area(
            FixVerdicts.LEAK + " · check: feature_sources (every column)"
        )
        (line,) = self.gate(area)
        self.assertIn("lacks the required check `feature_sources`", line)

    def test_no_earlier_decided_blocker_holds_nothing(self):
        area = OneSnapshot.area(OneSnapshot())
        self.fv.audit(area, CLEAN)
        self.assertEqual(self.gate(area), [])

    def test_never_followed_up_holds_and_a_resolved_follow_up_releases(self):
        area, r1 = self.fv.area()
        self.fv.audit(area, CLEAN)  # an audit that judged nothing
        (line,) = self.gate(area)
        self.assertIn(f"{r1.name}#1: decided `fixed`, never followed up", line)
        self.assertIn("--mode analysis` follows it up", line)
        self.follow_up(
            area, f"FIX · {r1.name}#1 · resolved · the column is gone (repaired)"
        )
        self.assertEqual(self.gate(area), [])

    def test_a_follow_up_of_an_earlier_state_is_named_as_stale_not_as_missing(self):
        """A follow-up found the BLOCKER resolved; then the state moved (a
        new run's metrics), so its record covers no more. The hold names
        that record as no longer covering, with the follow-up audit as the
        step — not "never followed up", which it was. The twin: a follow-up
        of the state reported releases."""
        area, r1 = self.fv.area()
        r2 = self.follow_up(area, f"FIX · {r1.name}#1 · resolved · gone")
        self.assertEqual(self.gate(area), [])
        self.cr.new_state(area, 1)
        self.assertEqual(self.gate(area), [])  # uncovered: the analysis gap's
        self.fv.audit(area, CLEAN)  # an audit of the new state that judged nothing
        (line,) = self.gate(area)
        self.assertIn(
            f"{r1.name}#1: followed up in {r2.path.name}, which no longer covers "
            f"this state",
            line,
        )
        self.assertNotIn("never followed up", line)
        self.assertIn("--mode analysis` follows it up", line)
        self.follow_up(area, f"FIX · {r1.name}#1 · resolved · still gone")
        self.assertEqual(self.gate(area), [])

    def test_in_an_area_of_several_protocols_each_holds_its_own_findings(self):
        """The records name their protocol: beside a second protocol the
        first's hold still names the follow-up audit, and the second's gate
        holds nothing of the first's findings."""
        area, _ = self.fv.area()
        self.fv.audit(area, CLEAN)
        text = (area / "PROTOCOL-x0.md").read_text(encoding="utf-8")
        x1 = area / "PROTOCOL-x1.md"
        x1.write_text(
            re.sub(
                r'^id = "p-[0-9a-f]+"',
                'id = "p-ffffffffffffffff"',
                text,
                count=1,
                flags=re.M,
            ),
            encoding="utf-8",
        )
        (line,) = self.gate(area)
        self.assertIn("--mode analysis` follows it up", line)
        ctx = report_context.checked(area, x1)
        self.assertEqual(report_decisions.followup_findings(ctx), [])

    def test_a_missing_check_asks_for_a_run_and_a_shown_one_releases(self):
        area, r1 = self.fv.area(RequiredCheck.CHECKED)
        self.follow_up(area, f"FIX · {r1.name}#1 · resolved · gone")
        (line,) = self.gate(area)
        self.assertIn(
            "the required check `feature_sources` was not in the run shown", line
        )
        self.assertIn("`evaluate_rows()` computes it from them", line)
        RequiredCheck().with_metrics(
            area, {"criterion_1_pass": True, "feature_sources": {"a": ["b"]}}
        )
        self.follow_up(area, f"FIX · {r1.name}#1 · resolved · gone")
        self.assertEqual(self.gate(area), [])

    def test_a_decision_changed_after_the_follow_up_holds(self):
        area, r1 = self.fv.area()
        self.follow_up(area, f"FIX · {r1.name}#1 · resolved · gone")
        audit_records.write_decision(r1, 1, "fixed", "dropped both columns")
        (line,) = self.gate(area)
        self.assertIn("judged another decision", line)

    def test_a_negative_verdict_is_not_outvoted_on_the_same_state(self):
        """Two follow-ups of one state: not_assessable, then resolved. The
        first carried the finding; the head is now in the state reported,
        open — its own gate. A hand-made covering record that judged the
        old head negative without carrying is held here."""
        area, r1 = self.fv.area()
        records = audit_records.area_records(area)
        v = findings.FixVerdict(
            r1.name,
            1,
            finding_decisions.decision_digest(records[0].findings[0]),
            "not_assessable",
            "no check",
        )
        w = findings.FixVerdict(
            r1.name,
            1,
            finding_decisions.decision_digest(records[0].findings[0]),
            "resolved",
            "gone",
        )

        def record(verdict: findings.FixVerdict, minute: int) -> findings.Record:
            path = audit_records.write(
                area,
                "analysis",
                "opus",
                "a" * 12,
                "b" * 12,
                (0, 0, 0),
                [],
                registration={"kind": "compute"},
                protocol_id=protocol_id_of(area),
                run_id="r",
                shown_sha="s" * 12,
                fix_verdicts=[verdict],
                now=minute * 60,
            )
            return audit_records.read(path)

        cover = [record(v, 5), record(w, 6)]
        (h,) = followup.release_holds(audit_records.area_records(area), cover, None)
        self.assertIn("said not_assessable", h.why)
        (h2,) = followup.release_holds(
            audit_records.area_records(area), cover[:1], None
        )
        self.assertEqual(
            followup.release_holds(audit_records.area_records(area), cover[1:], None),
            [],
        )

    def test_fixed_in_the_state_reported_holds(self):
        area = OneSnapshot.area(OneSnapshot())
        self.fv.audit(area, BLOCK)
        rec = audit_records.area_records(area)[-1]
        audit_records.write_decision(rec.path, 1, "fixed", "repaired")
        (line,) = self.gate(area)
        self.assertIn("decided `fixed` in the state audited", line)
        audit_records.write_decision(rec.path, 1, "limitation", "kept", "stands")
        self.assertEqual(self.gate(area), [])  # the twin: the review gate's now

    def test_an_old_accepted_limit_is_carried_and_renders_in_the_current_result(self):
        area, r1 = self.fv.area()
        audit_records.write_decision(
            r1, 1, "limitation", "kept", "criterion-1 not assessable"
        )
        self.assertEqual(self.gate(area), [])  # uncovered: the analysis gap's
        self.fv.audit(area, CLEAN)
        self.assertEqual(len(self.gate(area)), 1)  # never followed up
        self.cr.new_state(area, 1)
        r2 = self.follow_up(area, f"FIX · {r1.name}#1 · unresolved · still read")
        ((n, _),) = [(n, f) for n, f in enumerate(r2.findings, 1) if f.carries]
        audit_records.write_decision(
            r2.path, n, "limitation", "kept as a limit", "criterion-1 not assessable"
        )
        self.assertEqual(self.gate(area), [])
        text = (area / "PROTOCOL-x0.md").read_text(encoding="utf-8")
        run = area / "runs" / "2026-01-01T00-00-00_0001"
        labels = [
            label for label, _, _ in result_render.limits_of(area, text, run, found=())
        ]
        self.assertEqual(
            labels, [finding_limits.limit_label(audit_records.read(r2.path), n)]
        )
        # stands instead: the decision review is owed for it
        audit_records.write_decision(
            r2.path, n, "limitation", "kept as a limit", "stands"
        )
        reviewed = decision_review.reviewable(audit_records.read(r2.path), [])
        self.assertIn(n, [k for k, _ in reviewed])

    def test_a_carried_finding_closed_holds_until_a_review_upholds_it(self):
        area, r1 = self.fv.area()
        self.cr.new_state(area, 1)
        r2 = self.follow_up(area, f"FIX · {r1.name}#1 · unresolved · still read")
        ((n, _),) = [(n, f) for n, f in enumerate(r2.findings, 1) if f.carries]
        audit_records.write_decision(
            r2.path, n, "false-positive", "the column is no leak: never read"
        )
        (line,) = self.gate(area)
        self.assertIn("a carried finding", line)
        self.assertIn(f"--review --record {r2.path.name}", line)
        self.assertIn(
            n,
            [k for k, _ in decision_review.reviewable(audit_records.read(r2.path), [])],
        )
        with mock.patch.object(reviews, "upholding", lambda *a: True):
            self.assertEqual(self.gate(area), [])

    def test_a_wrong_finding_is_closed_by_a_resolved_follow_up(self):
        """The finding never applied: the follow-up says so with `resolved`
        and releases; a bare status change does not."""
        area, r1 = self.fv.area()
        audit_records.write_decision(r1, 1, "false-positive", "the column is not read")
        self.fv.audit(area, CLEAN)
        self.assertEqual(len(self.gate(area)), 1)
        self.follow_up(
            area,
            f"FIX · {r1.name}#1 · resolved · never applied: the column is not read",
        )
        self.assertEqual(self.gate(area), [])

    def test_three_audits_keep_one_limit(self):
        """Carried, accepted, then a new run and audit: the limit is carried
        again and renders once; the twin, a confirmed repair, renders none."""
        area, r1 = self.fv.area()
        self.cr.new_state(area, 1)
        r2 = self.follow_up(area, f"FIX · {r1.name}#1 · unresolved · still read")
        ((n2, _),) = [(n, f) for n, f in enumerate(r2.findings, 1) if f.carries]
        audit_records.write_decision(
            r2.path, n2, "limitation", "kept", "criterion-1 not assessable"
        )
        for verdict, limits in (("unresolved", 1), ("resolved", 0)):
            with self.subTest(verdict):
                for p in (area / "audits").glob("*-analysis*.toml"):
                    if p not in (r1, r2.path):
                        p.unlink()  # back to the state after r2
                (area / "audits" / "attempts.jsonl").unlink(missing_ok=True)
                self.cr.new_state(area, 2)
                r3 = self.follow_up(area, f"FIX · {r2.path.name}#{n2} · {verdict} · x")
                carried = [(n, f) for n, f in enumerate(r3.findings, 1) if f.carries]
                for n, _ in carried:
                    audit_records.write_decision(
                        r3.path, n, "limitation", "kept", "criterion-1 not assessable"
                    )
                text = (area / "PROTOCOL-x0.md").read_text(encoding="utf-8")
                run = area / "runs" / "2026-01-01T00-00-00_0001"
                self.assertEqual(
                    len(result_render.limits_of(area, text, run, found=())), limits
                )
                self.assertEqual(len(carried), limits)
                self.assertEqual(self.gate(area), [])


#: the follow-up records of the pilots and the earlier records they judged
GATE = PILOT2 / "gate"


def as_today(record: bytes) -> bytes:
    """A pilot's record with its older decision statuses (`accepted`,
    `dismissed`) in today's words (`limitation`, `false-positive`), and
    each finding given the subject and the rule a record names
    (`statement`, LAB-050 Analysis audit before reporting, as
    `with_subject` gives the archived answers), and its head the protocol
    id a record names: the archive stays as kept."""
    today = record.replace(b'status = "accepted"', b'status = "limitation"').replace(
        b'status = "dismissed"', b'status = "false-positive"'
    )
    with_subjects = re.sub(
        rb'(?m)^(\[\[finding\]\]\ngrade = "[A-Z]+"\n)(?!subject = )',
        rb'\1subject = "statement"\n',
        today,
    )
    # and the rule the archive predates (ARCHIVED_RULE's id)
    with_rules = re.sub(
        rb'(?m)^(subject = "[a-z]+"\n)(?!rule = )',
        rb'\1rule = "LAB-050"\n',
        with_subjects,
    )
    return re.sub(
        rb'(?m)^(mode = "[a-z]+"\n)(?!protocol = )',
        rb'\1protocol = "p-0123456789abcdef"\n',
        with_rules,
        count=1,
    )


class PilotRecords(unittest.TestCase):
    """The release rule on the records the second pilot kept: the partial
    fix (A-1, unresolved) and the unshown check (D2-1) hold, the full fix
    with its check shown (C-1) releases. The pilot's records carry
    nothing, so A-1's negative verdict holds the earlier head itself."""

    def holds(self, case: str, record: Path) -> list[followup.Hold]:
        area = Path(tempfile.mkdtemp()) / "experiments" / "01-x"
        (area / "audits").mkdir(parents=True)
        # the pilot's records keep their older status words (`accepted`);
        # the copies speak today's
        earlier = area / "audits" / "2026-10-26T08-17-analysis.toml"
        earlier.write_bytes(as_today((GATE / f"earlier-{case}.toml").read_bytes()))
        later = area / "audits" / "2026-10-26T18-00-analysis.toml"
        later.write_bytes(as_today(record.read_bytes()))
        records = audit_records.area_records(area)
        return followup.release_holds(records, [audit_records.read(later)], None)

    def test_the_pilot_cases(self):
        (a,) = self.holds("A", PILOT2 / "A-1.record.toml")
        self.assertIn("said unresolved", a.why)
        (d,) = self.holds("D2", PILOT2 / "D2-1.record.toml")
        self.assertIn("said not_assessable", d.why)
        self.assertEqual(self.holds("C", GATE / "C-1.replay.toml"), [])


class ReadHintsOnRegisteredFields(unittest.TestCase):
    """A reading hint that rewrites a registered field is no hint: it is
    left out and counted, since finalize refuses the rewrite."""

    PROTOCOL = (
        "# Experiment protocol: x\n\n"
        "## Summary (after the run, for a person)\n\n"
        "- **Conclusion:** three documents hold 3.0 lines on average\n\n"
        "## Intent (before the run)\n\n"
        "- **Question / hypothesis:** how many lines?\n\n"
        "## Setup\n\n"
        "- **Data / scope:** data/raw/docs, 3 documents\n"
    )

    def test_a_hint_in_a_registered_field_is_left_out_and_counted(self):
        with tempfile.TemporaryDirectory() as d:
            area = Path(d)
            (area / "PROTOCOL-x.md").write_text(self.PROTOCOL, encoding="utf-8")
            lines = self.PROTOCOL.splitlines()
            at = {
                key: n + 1
                for n, ln in enumerate(lines)
                for key in ("Conclusion", "Question", "Data / scope")
                if f"**{key}" in ln
            }
            report = (
                f"READ · PROTOCOL-x.md:{at['Conclusion']} · reads as a list · one sentence\n"
                f"READ · PROTOCOL-x.md:{at['Question']} · vague · name the documents\n"
                f"READ · `PROTOCOL-x.md:{at['Data / scope']}` · count unclear · say 3 files\n"
                "READ · scripts/01_measure.py:4 · a name · rename\n"
            )
            report += (
                "READ · `PROTOCOL-x.md:Terms` · NVC unglossed · add it\n"
                "READ · PROTOCOL-x.md:Conclusion · a list · one sentence\n"
            )
            hints = audit_decisions.read_hints(report, area)
            # a field named instead of a line is held too; a result field
            # named stays shown; a label
            # the protocol holds no field of is not shown, with its reason
            self.assertEqual(hints.held, 2)
            self.assertEqual(
                hints.unclear, ["PROTOCOL-x.md:Terms: 'Terms' names no field"]
            )
            self.assertEqual(
                [h.split(" · ")[1] for h in hints.shown],
                [
                    f"PROTOCOL-x.md:{at['Conclusion']}",
                    "scripts/01_measure.py:4",
                    "PROTOCOL-x.md:Conclusion",
                ],
            )

    def test_a_start_of_a_label_holds_by_the_one_field_it_names(self):
        """Exact first, then a unique start (`protocol_check.field_at`): a
        start of the question is held; one that begins two fields is left
        out with the fields it begins — it might lie in a registered one."""
        with tempfile.TemporaryDirectory() as d:
            area = Path(d)
            (area / "PROTOCOL-x.md").write_text(
                self.PROTOCOL + "- **Data preparation:** none\n", encoding="utf-8"
            )
            report = (
                "READ · PROTOCOL-x.md:Question · vague · name the documents\n"
                "READ · PROTOCOL-x.md:Data · unclear · say which\n"
                "READ · PROTOCOL-x.md:Concl · a list · one sentence\n"
            )
            hints = audit_decisions.read_hints(report, area)
            self.assertEqual(hints.held, 1)
            self.assertEqual(len(hints.unclear), 1)
            self.assertIn("begins 2 fields", hints.unclear[0])
            self.assertEqual(
                [h.split(" · ")[1] for h in hints.shown], ["PROTOCOL-x.md:Concl"]
            )

    def test_the_scope_list_reads_a_prefix_on_every_line_and_skips_the_protocol(self):
        """An auditor may write `scope:` before every entry, the protocol
        among them: each entry is read without its prefix, and the protocol
        is never reported read and unlisted. The twin: a file the stamp
        lacks still warns."""
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / ".git").mkdir()
            area = root / "experiments" / "01-x"
            (area / "scripts").mkdir(parents=True)
            measure = area / "scripts" / "01_measure.py"
            measure.write_text("x = 1\n", encoding="utf-8")
            (area / "PROTOCOL-x.md").write_text(self.PROTOCOL, encoding="utf-8")
            listed = audit_reply.scope_list(
                "scope: experiments/01-x/scripts/01_measure.py\n"
                "scope: experiments/01-x/PROTOCOL-x.md\n"
                "scope: experiments/01-x/scripts/extra.py\n"
            )
            self.assertEqual(
                listed,
                [
                    "experiments/01-x/scripts/01_measure.py",
                    "experiments/01-x/PROTOCOL-x.md",
                    "experiments/01-x/scripts/extra.py",
                ],
            )
            gaps = audit_reply.scope_mismatch(area, listed, [measure])
            self.assertEqual(
                gaps,
                [
                    "the auditor read experiments/01-x/scripts/extra.py as part of "
                    "the number, the stamp does not cover it"
                ],
            )


class LabAuditAlias(unittest.TestCase):
    """A round fixes its audit model in the lab's models.toml (`[audit] model`),
    so every record names the alias that answered — an `opus` repointed at
    another model would still record "opus"."""

    TOML = (
        '[models.haiku]\nbackend = "claude-cli"\nmodel = "claude-haiku-4-5-20251001"\n'
        '[models.opus]\nbackend = "claude-cli"\nmodel = "claude-opus-5-5"\n'
    )

    def audit_with(self, toml: str) -> tuple[int, list[str], str, Path]:
        area = repo_with()
        path = area / "models.toml"
        path.write_text(toml, encoding="utf-8")
        called: list[str] = []

        def answer(alias, prompt, **kw):
            called.append(alias)
            return WARN

        err = io.StringIO()
        with (
            mock.patch.object(audit.llm, "find_models_toml", lambda: path),
            mock.patch.object(audit.llm, "complete", answer),
            mock.patch.object(audit.llm, "takes_max_tokens", lambda alias: True),
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.redirect_stderr(err),
        ):
            try:
                rc = audit.main([str(area), "--mode", "preflight"])
            except SystemExit as exc:  # argparse's usage error
                rc = int(exc.code or 0)
        return rc, called, err.getvalue(), area

    def test_the_labs_audit_alias_is_the_default_and_the_record_names_it(self):
        rc, called, err, area = self.audit_with(
            self.TOML + '[audit]\nmodel = "haiku"\n'
        )
        self.assertEqual(called, ["haiku"], err)
        (record,) = audit_records.area_records(area)
        self.assertEqual(record.model, "haiku")

    def test_without_an_audit_table_opus_stays_the_default(self):
        _, called, err, _ = self.audit_with(self.TOML)
        self.assertEqual(called, ["opus"], err)

    def test_an_audit_alias_models_toml_lacks_is_refused_before_any_call(self):
        rc, called, err, _ = self.audit_with(self.TOML + '[audit]\nmodel = "sonnet"\n')
        self.assertEqual((rc, called), (2, []))
        self.assertIn("[audit] model = 'sonnet': no such alias under [models]", err)
