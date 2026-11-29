"""Tests for runlog's freeze gate.

A full run (`run_kind='measurement'`) on a protocol whose head is not `frozen = true`,
or whose `preflight_audit` is still empty, is refused before any run
directory exists. Probes (`run_kind='probe'`) pass; a full run acknowledges
with LABKIT_UNFROZEN=1 over an audit the backend refused (the failed
attempt `labkit-audit` wrote) and the acknowledgement lands in
config.json with that attempt; `run_kind` is recorded for every run. At
`repeat_cost = "low"` the gate is the written registration (question,
criterion, quality check), not the freeze (LAB-017 The number of audits follows the cost tier); the tier
lands in config.json as `repeat_cost`.
"""

from __future__ import annotations

from labkit.formats.runs import RunKind

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from labkit.formats import audit_records, promises, protocol_check, scope_sha  # noqa: E402
from labkit.formats import failed_attempts
from labkit.run import runlog, start_check  # noqa: E402
from protocol_fixture import protocol_id_of, DEFAULT_BLOCK, head, scope_file  # noqa: E402
from repo_fixture import git
from repo_fixture import init_repo

AUDIT = "2026-10-05T10-00-preflight.toml"  # a record name; no such record is written
FROZEN = head(repeat_cost="high", frozen=True, preflight_audit=AUDIT, model="haiku")
UNFROZEN = head(
    repeat_cost="high",
    frozen=False,
    preflight_audit=AUDIT,
    promises=DEFAULT_BLOCK,
    model="haiku",
)
PLACEHOLDER = head(
    repeat_cost="high",
    frozen=True,
    preflight_audit="<date · scope sha · N findings>",
    model="haiku",
)
NO_FIELD = FROZEN.replace(f'preflight_audit = "{AUDIT}"\n', "")
REGISTRATION = """
- **Model / tool:** haiku
- **Question / hypothesis:** does the register beat the trivial decider?
- **Inference criterion:** [criterion-1] accuracy above the trivial decider
- **Quality check:** [quality-check-1] every case parsed
- **Null condition / anchors:** [quality-check-2] the shuffled-label lane stays at chance
- **Data profile:** 6 and 6 cases, mean words alike; no marker only in one class
"""
# a computation: no model, no id, the question only — the gate owes nothing more
SECONDS_COMPUTE = (
    head(repeat_cost="low", promises=None)
    + "\n- **Question / hypothesis:** how many documents per case?\n"
)
LOW = head(repeat_cost="low", model="haiku") + REGISTRATION
#: confirmatory: there the criterion is owed (an exploration may go without)
LOW_NO_CRITERION = LOW.replace(
    "[criterion-1] accuracy above the trivial decider", "<the criterion>"
).replace('type = "exploratory"', 'type = "confirmatory"')
HOURS_UNFROZEN = head(repeat_cost="high", promises=DEFAULT_BLOCK) + REGISTRATION
PROSE_HEAD = """\
- **Protocol id:** p-0123456789abcdef
- **Type:** measurement
- **Question:** how many documents per case?
"""


class FreezeGate(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        os.environ.pop("LABKIT_UNFROZEN", None)
        os.environ.pop("CLAUDECODE", None)
        os.environ.pop(start_check.FOREGROUND_TIMEOUT_ENV, None)

    def _area(self, text: str) -> Path:
        (self.tmp / "PROTOCOL-x.md").write_text(text, encoding="utf-8")
        scope_file(self.tmp)  # the frozen fixture's block names it
        return self.tmp

    def _start(self, text: str, run_kind: RunKind):
        area = self._area(text)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            r = runlog.Run("t", {}, area, run_kind=run_kind)
        return r, buf.getvalue()

    def _audited(self, record: bool = True, **fields) -> str:
        """A frozen protocol whose audit line carries the area's real stamp,
        and (RECORD) the decided preflight audit record of that stamp; FIELDS
        go to the fixture's `head` as well."""
        (self.tmp / "scripts").mkdir(exist_ok=True)
        (self.tmp / "scripts" / "m.py").write_text("x = 1\n")
        scope_file(self.tmp)  # part of the stamped code, written before the stamp
        sha = scope_sha.area_stamp(self.tmp)[0]
        text = head(repeat_cost="high", frozen=True, preflight_audit=AUDIT, **fields)
        if record:
            written = audit_records.write(
                self.tmp,
                "preflight",
                "opus",
                sha,
                promises.block_stamp(text),
                (0, 0, 0),
                [],
                registration=protocol_check.registration_stamp(text, audited=True),
                protocol_id=protocol_id_of(self.tmp),
            )
            text = head(
                repeat_cost="high", frozen=True, preflight_audit=written.name, **fields
            )
        return text

    def test_full_run_on_frozen_protocol_starts(self):
        r, _ = self._start(self._audited(), run_kind="measurement")
        self.assertTrue((r.dir / "config.json").is_file())
        self.assertFalse(
            json.loads((r.dir / "config.json").read_text())["unfrozen_ack"]
        )

    def test_a_frozen_computation_without_promise_tables_starts(self):
        # its stamp removes the tables (`protocol_cuts.promise_tables_for`), so the freeze
        # does not ask for them again; a fit is still held
        r, out = self._start(
            self._audited(kind="compute", promises=None), run_kind="measurement"
        )
        self.assertTrue((r.dir / "config.json").is_file(), out)
        with self.assertRaises(SystemExit):
            self._start(
                self._audited(kind="fit", promises=None), run_kind="measurement"
            )

    def test_a_first_low_measurement_needs_the_registration_committed(self):
        # a start on a written, uncommitted registration is refused: finalize
        # would be clean and adoption refused for good. The twin: committed,
        # it starts; a second measurement is not held here.
        init_repo(self.tmp)
        area = self._area(SECONDS_COMPUTE)
        err = io.StringIO()
        with (
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.redirect_stderr(err),
            self.assertRaises(SystemExit) as cm,
        ):
            runlog.Run("t", {}, area, run_kind="measurement")
        self.assertIn("is not committed", str(cm.exception) + err.getvalue())
        self.assertFalse((area / "runs").exists())
        git(self.tmp, "add", "-A")
        git(self.tmp, "commit", "-qm", "registration")
        r, out = self._start(SECONDS_COMPUTE, run_kind="measurement")
        self.assertTrue((r.dir / "config.json").is_file(), out)
        (area / "PROTOCOL-x.md").write_text(SECONDS_COMPUTE + "\nmore prose\n")
        r2, out = self._start(
            (area / "PROTOCOL-x.md").read_text(), run_kind="measurement"
        )
        self.assertTrue((r2.dir / "config.json").is_file(), out)

    def test_an_audit_line_of_other_code_is_refused(self):
        """Twin of the start above: the code changed after the audit, so the
        line's stamp no longer covers it."""
        text = self._audited()
        (self.tmp / "scripts" / "m.py").write_text("x = 2\n")
        area = self._area(text)
        with self.assertRaises(SystemExit) as cm:
            with contextlib.redirect_stdout(io.StringIO()):
                runlog.Run("t", {}, area, run_kind="measurement")
        self.assertIn("changed after the audit", str(cm.exception))
        self.assertFalse((area / "runs").exists())

    def test_a_stamp_no_audit_record_saw_is_refused(self):
        """The line's sha is the code's now, but no preflight audit saw that
        code: the new sha stamped after fixing the findings, without a
        second audit."""
        text = self._audited(record=False)
        old = audit_records.write(
            self.tmp,
            "preflight",
            "opus",
            "0123456789ab",
            "b",
            (0, 0, 0),
            [],
            registration=protocol_check.registration_stamp(text, audited=True),
            protocol_id=protocol_id_of(self.tmp),
        )
        area = self._area(
            head(repeat_cost="high", frozen=True, preflight_audit=old.name)
        )
        with self.assertRaises(SystemExit) as cm:
            with contextlib.redirect_stdout(io.StringIO()):
                runlog.Run("t", {}, area, run_kind="measurement")
        self.assertIn(
            f"the record {old.name} saw scope sha 0123456789ab, the code now stamps",
            str(cm.exception),
        )  # the old audit, named
        del text

    def test_a_promise_rewritten_after_the_audit_is_refused(self):
        """The code is the audited code, the record is decided — and a
        promise sentence changed after the audit: the record names the
        promises too, so the run is refused."""
        text = self._audited()
        area = self._area(
            text.replace("the criterion holds", "the criterion holds twice")
        )
        with self.assertRaises(SystemExit) as cm:
            with contextlib.redirect_stdout(io.StringIO()):
                runlog.Run("t", {}, area, run_kind="measurement")
        self.assertIn("saw the promise block", str(cm.exception))
        self.assertFalse((area / "runs").exists())

    def test_an_open_finding_of_the_covering_audit_is_refused(self):
        text = self._audited(record=False)
        sha = scope_sha.area_stamp(self.tmp)[0]
        open_ = audit_records.write(
            self.tmp,
            "preflight",
            "opus",
            sha,
            promises.block_stamp(text),
            (0, 1, 0),
            [
                (
                    "WARNING",
                    "WARNING · x.py:1 · statement · LAB-015 Preflight audit before freezing · x",
                )
            ],
            registration=protocol_check.registration_stamp(text, audited=True),
            protocol_id=protocol_id_of(self.tmp),
        )
        area = self._area(
            head(repeat_cost="high", frozen=True, preflight_audit=open_.name)
        )
        with self.assertRaises(SystemExit) as cm:
            with contextlib.redirect_stdout(io.StringIO()):
                runlog.Run("t", {}, area, run_kind="measurement")
        self.assertIn("still `open`", str(cm.exception))

    def test_a_named_record_that_does_not_exist_is_refused(self):
        area = self._area(FROZEN)  # AUDIT names a record nobody wrote
        with self.assertRaises(SystemExit) as cm:
            with contextlib.redirect_stdout(io.StringIO()):
                runlog.Run("t", {}, area, run_kind="measurement")
        self.assertIn("there is no such record", str(cm.exception))

    def test_a_line_of_the_old_form_names_no_record(self):
        """A line of the form `<date> · scope sha <12 hex> · N findings` is
        read as naming no record, with the honest ways."""
        sha = (
            scope_sha.area_stamp(self.tmp)[0]
            if (self.tmp / "scripts").is_dir()
            else "0" * 12
        )
        text = head(
            repeat_cost="high",
            frozen=True,
            preflight_audit=f"2026-10-07 · scope sha {sha} · 0 findings",
        )
        with self.assertRaises(SystemExit) as cm:
            self._start(text, run_kind="measurement")
        self.assertIn("names no record", str(cm.exception))

    def test_a_waived_audit_is_refused_at_hours_and_names_the_honest_ways(self):
        """`n/a — <reason>` waives no audit an agent owes: the refusal names
        labkit-audit and the failed attempt, and offers no word to write."""
        text = head(
            repeat_cost="high",
            frozen=True,
            preflight_audit="n/a — decided with the supervisor",
        )
        with self.assertRaises(SystemExit) as cm:
            self._start(text, run_kind="measurement")
        msg = str(cm.exception)
        self.assertIn("nobody waives their own", msg)
        # the way out names this area's command, filled (`gate.fill_slots`)
        self.assertIn(f"labkit-audit {self.tmp.resolve()} --mode preflight", msg)
        self.assertNotIn("<area>", msg)
        self.assertIn("the repeat cost is wrong, not the field", msg)
        self.assertFalse((self.tmp / "runs").exists())

    def test_a_waived_audit_at_seconds_is_no_finding(self):
        """Twin: at low repeat cost no audit is owed before the run; the line is not read."""
        text = head(repeat_cost="low", preflight_audit="n/a — low") + REGISTRATION
        r, _ = self._start(text, run_kind="measurement")
        self.assertTrue((r.dir / "config.json").is_file())

    def test_full_run_on_an_unstamped_id_is_refused_before_mkdir(self):
        """Twin of the frozen start above: same protocol, id not stamped — the
        number would be bound to nothing, at every tier."""
        for text in (
            head(
                id="<protocol-id>",
                repeat_cost="high",
                frozen=True,
                preflight_audit=AUDIT,
            ),
            head(id="<protocol-id>", repeat_cost="low") + REGISTRATION,
        ):
            area = self._area(text)
            with self.assertRaises(SystemExit) as cm:
                with contextlib.redirect_stdout(io.StringIO()):
                    runlog.Run("t", {}, area, run_kind="measurement")
            self.assertIn("id is not stamped", str(cm.exception))
            self.assertFalse((area / "runs").exists())

    def test_full_run_on_an_undecided_type_is_refused_before_mkdir(self):
        """Frozen, its type still the stamp's placeholder: the workflow that
        binds later runs is read from the first measurement's type, so
        undecided is refused, never read as exploratory. At low repeat cost
        the registration names it the same way."""
        for text in (
            FROZEN.replace(
                'type = "exploratory"', 'type = "<exploratory | confirmatory>"'
            ),
            head(repeat_cost="low", type="<exploratory | confirmatory>") + REGISTRATION,
        ):
            self.assertNotEqual(text, FROZEN)
            area = self._area(text)
            with self.assertRaises(SystemExit) as cm:
                with contextlib.redirect_stdout(io.StringIO()):
                    runlog.Run("t", {}, area, run_kind="measurement")
            self.assertIn("type", str(cm.exception))
            self.assertIn("exploratory or confirmatory", str(cm.exception))
            self.assertFalse((area / "runs").exists())

    def test_full_run_on_unfrozen_protocol_is_refused_before_mkdir(self):
        area = self._area(UNFROZEN)
        with self.assertRaises(SystemExit) as cm:
            runlog.Run("t", {}, area, run_kind="measurement")
        self.assertIn("not `frozen = true`", str(cm.exception))
        self.assertFalse((area / "runs").exists())

    def test_full_run_with_placeholder_audit_is_refused(self):
        area = self._area(PLACEHOLDER)
        with self.assertRaises(SystemExit) as cm:
            runlog.Run("t", {}, area, run_kind="measurement")
        self.assertIn("`preflight_audit` is empty", str(cm.exception))
        self.assertFalse((area / "runs").exists())

    def test_protocol_without_audit_field_is_refused_before_mkdir(self):
        """`preflight_audit` is a head field: leaving it out is a malformed
        head naming the field, not a protocol that skips the audit."""
        area = self._area(NO_FIELD)
        with self.assertRaises(SystemExit) as cm:
            runlog.Run("t", {}, area, run_kind="measurement")
        self.assertIn("preflight_audit", str(cm.exception))
        self.assertFalse((area / "runs").exists())

    def test_pilot_passes_unfrozen(self):
        r, _ = self._start(UNFROZEN, run_kind="probe")
        self.assertTrue((r.dir / "config.json").is_file())

    def test_unbound_full_run_is_refused(self):
        with self.assertRaises(SystemExit) as cm:
            with contextlib.redirect_stdout(io.StringIO()):
                runlog.Run("t", {}, self.tmp, run_kind="measurement")
        self.assertIn("unbound", str(cm.exception))

    def test_low_with_criterion_starts_unfrozen(self):
        r, _ = self._start(LOW, run_kind="measurement")
        cfg = json.loads((r.dir / "config.json").read_text())
        self.assertEqual(cfg["repeat_cost"], "low")
        self.assertFalse(cfg["unfrozen_ack"])

    def test_low_without_criterion_is_refused(self):
        area = self._area(LOW_NO_CRITERION)
        with self.assertRaises(SystemExit) as cm:
            runlog.Run("t", {}, area, run_kind="measurement")
        self.assertIn("Inference criterion", str(cm.exception))
        self.assertIn('repeat_cost = "low"', str(cm.exception))
        self.assertFalse((area / "runs").exists())
        # A low-lane probe is refused before checking its registration.
        with self.assertRaises(SystemExit) as cm:
            runlog.Run("t", {}, area, run_kind="probe")
        self.assertIn("no separate probe stage", str(cm.exception))
        self.assertFalse((area / "runs").exists())

    def test_a_count_at_seconds_starts_without_criterion_or_tables(self):
        r, _ = self._start(SECONDS_COMPUTE, run_kind="measurement")
        cfg = json.loads((r.dir / "config.json").read_text())
        self.assertEqual(cfg["repeat_cost"], "low")
        self.assertIsNone(cfg.get("promises"))  # nothing registered, nothing recorded

    def test_hours_keeps_the_freeze(self):
        area = self._area(HOURS_UNFROZEN)
        with self.assertRaises(SystemExit) as cm:
            runlog.Run("t", {}, area, run_kind="measurement")
        self.assertIn("not `frozen = true`", str(cm.exception))

    def test_prose_head_is_refused_before_mkdir(self):
        """A protocol in the measurement short form (`Type: measurement`,
        prose head) is a loud refusal, even for a pilot."""
        area = self._area(PROSE_HEAD)
        with self.assertRaises(SystemExit) as cm:
            runlog.Run("t", {}, area, run_kind="probe")
        self.assertIn("no [protocol] table", str(cm.exception))
        self.assertFalse((area / "runs").exists())

    def test_low_runs_in_a_claude_foreground_shell(self):
        os.environ["CLAUDECODE"] = "1"
        try:
            r, _ = self._start(LOW, run_kind="measurement")
            self.assertTrue((r.dir / "config.json").is_file())
            with self.assertRaises(SystemExit) as cm:
                self._start(FROZEN, run_kind="measurement")
            self.assertIn("foreground", str(cm.exception))
        finally:
            os.environ.pop("CLAUDECODE", None)

    def test_any_agent_names_its_foreground_limit(self):
        """The foreground limit is one variable for any agent, not CLAUDECODE
        alone, so a long run under Codex or another agent does not die with
        that harness's timeout; 0 says there is none, even under Claude
        Code."""
        env = start_check.FOREGROUND_TIMEOUT_ENV
        frozen = self._audited()  # passes every gate but this one
        try:
            os.environ[env] = "300"
            with self.assertRaises(SystemExit) as cm:
                self._start(frozen, run_kind="measurement")
            self.assertIn(f"after 300 s ({env})", str(cm.exception))
            os.environ["CLAUDECODE"] = "1"
            os.environ[env] = "0"
            r, _ = self._start(frozen, run_kind="measurement")
            self.assertTrue((r.dir / "config.json").is_file())
            os.environ[env] = "ten minutes"
            with self.assertRaises(SystemExit) as cm:
                start_check.foreground_timeout()
            self.assertIn("not a number of seconds", str(cm.exception))
        finally:
            os.environ.pop(env, None)
            os.environ.pop("CLAUDECODE", None)

    def test_the_detached_start_it_names_runs_under_a_path_with_a_space(self):
        """The refusal of a foreground measurement names the detached
        start as a line that runs: the area quoted where its path needs
        it. The twin: a plain path is printed bare."""
        with tempfile.TemporaryDirectory() as d, contextlib.chdir(d):
            for area, word in (("my lab/01 x", "'my lab/01 x'"), ("area", "area")):
                with self.subTest(area=area):
                    with self.assertRaises(SystemExit) as cm:
                        start_check.require_detached(Path(area), (120.0, "X"))
                    self.assertIn(
                        f"`runlog start {word} -- <the same command>`",
                        str(cm.exception),
                    )

    def test_tier_is_recorded_for_pilots_too(self):
        r, _ = self._start(FROZEN, run_kind="probe")
        self.assertEqual(
            json.loads((r.dir / "config.json").read_text())["repeat_cost"], "high"
        )

    def test_unfilled_tier_is_recorded_as_none_and_keeps_the_freeze(self):
        text = head(repeat_cost="<low | high>", promises=DEFAULT_BLOCK)
        r, _ = self._start(text, run_kind="probe")
        self.assertIsNone(
            json.loads((r.dir / "config.json").read_text())["repeat_cost"]
        )
        with self.assertRaises(SystemExit) as cm:
            self._start(text, run_kind="measurement")
        self.assertIn("not `frozen = true`", str(cm.exception))

    def _audit_failed(self, text: str) -> Path:
        """The failed preflight attempt at this code and these promises that a
        acknowledgement rests on."""
        scope_file(self.tmp)
        return failed_attempts.write_failed(
            self.tmp,
            "preflight",
            "opus",
            scope_sha.area_stamp(self.tmp)[0],
            promises.block_stamp(text),
            failed_attempts.ATTEMPT_TIMEOUT_S,
            "claude-cli exit 1: ",
            "labkit-audit x --mode preflight",
            prompt_sha="p" * 12,
            cause="unavailable",
        )

    def test_the_acknowledged_full_run_is_recorded(self):
        tried = self._audit_failed(UNFROZEN)
        os.environ["LABKIT_UNFROZEN"] = "1"
        try:
            r, out = self._start(UNFROZEN, run_kind="measurement")
        finally:
            os.environ.pop("LABKIT_UNFROZEN", None)
        self.assertIn("LABKIT_UNFROZEN=1", out)
        self.assertIn(f"rests on the audit that could not run: {tried.name}", out)
        cfg = json.loads((r.dir / "config.json").read_text())
        self.assertTrue(cfg["unfrozen_ack"])
        self.assertEqual(cfg["run_kind"], "measurement")
        self.assertEqual(cfg["audit_failed"], tried.name)

    def test_the_acknowledgement_without_a_failed_audit_is_refused(self):
        """The hatch asks for the failed attempt: it acknowledges an audit
        that could not run, not one nobody started."""
        os.environ["LABKIT_UNFROZEN"] = "1"
        try:
            with self.assertRaises(SystemExit) as cm:
                self._start(UNFROZEN, run_kind="measurement")
        finally:
            os.environ.pop("LABKIT_UNFROZEN", None)
        self.assertIn("not one nobody ran", str(cm.exception))
        self.assertIn("attempts: none", str(cm.exception))
        self.assertFalse((self.tmp / "runs").exists())

    def test_measurement_and_probe_record_their_kind(self):
        r, _ = self._start(self._audited(), run_kind="measurement")
        self.assertEqual(
            json.loads((r.dir / "config.json").read_text())["run_kind"], "measurement"
        )
        self.tmp = Path(tempfile.mkdtemp())
        r, _ = self._start(UNFROZEN, run_kind="probe")
        cfg = json.loads((r.dir / "config.json").read_text())
        self.assertEqual(cfg["run_kind"], "probe")
        self.assertFalse(cfg["unfrozen_ack"])
        self.assertIsNone(cfg["audit_failed"])


class AuditCommandFilled(unittest.TestCase):
    """The commands runlog's freeze refusal and preflight's cold-reader note
    name are the area's own, as the reader copies them: the area path
    shell-quoted, `--protocol` where the area holds several, no `<area>` or
    `<PROTOCOL>` slot left (`gate.fill_slots`, `commands.audit_command`,
    `commands.preflight_command`, `commands.freeze_command`)."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self._cwd = Path.cwd()
        os.chdir(self.root)
        self.addCleanup(os.chdir, self._cwd)
        os.environ.pop("LABKIT_UNFROZEN", None)
        os.environ.pop("CLAUDECODE", None)
        os.environ.pop(start_check.FOREGROUND_TIMEOUT_ENV, None)

    def _area(self, name: str, text: str, *more: str) -> tuple[Path, Path]:
        area = self.root / "experiments" / name
        area.mkdir(parents=True)
        protocol = area / "PROTOCOL-x.md"
        protocol.write_text(text, encoding="utf-8")
        for other in more:
            (area / other).write_text(UNFROZEN, encoding="utf-8")
        scope_file(area)
        return area, protocol

    def _refusal(self, area: Path, protocol: Path) -> str:
        with self.assertRaises(SystemExit) as cm:
            with contextlib.redirect_stdout(io.StringIO()):
                runlog.Run("t", {}, area, run_kind="measurement", protocol=protocol)
        return str(cm.exception)

    def _preflight(self, area: Path, protocol: Path) -> str:
        from labkit.gates import preflight

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            preflight.preflight_area(area, protocol)
        return buf.getvalue()

    def test_plain_area(self):
        area, protocol = self._area("01-count", PLACEHOLDER)
        refusal = self._refusal(area, protocol)
        self.assertIn("`labkit-audit experiments/01-count --mode preflight`", refusal)
        self.assertIn("Freeze first: `preflight experiments/01-count` clean", refusal)
        self.assertIn(
            "`protocol-fill experiments/01-count/PROTOCOL-x.md --freeze`", refusal
        )
        self.assertNotIn("<area>", refusal.lower())
        self.assertNotIn("<PROTOCOL>", refusal)
        area, protocol = self._area("02-count", UNFROZEN)
        note = self._preflight(area, protocol)
        self.assertIn("`labkit-audit experiments/02-count --mode clarity`", note)
        self.assertNotIn("<AREA>", note)

    def test_area_with_a_space(self):
        area, protocol = self._area("01 count", PLACEHOLDER)
        refusal = self._refusal(area, protocol)
        self.assertIn("`labkit-audit 'experiments/01 count' --mode preflight`", refusal)
        self.assertIn("`preflight 'experiments/01 count'` clean", refusal)
        self.assertIn(
            "`protocol-fill 'experiments/01 count/PROTOCOL-x.md' --freeze`", refusal
        )
        self.assertNotIn("<area>", refusal.lower())
        self.assertNotIn("<PROTOCOL>", refusal)
        note = self._preflight(area, protocol)
        self.assertIn("`labkit-audit 'experiments/01 count' --mode clarity`", note)

    def test_area_with_two_protocols(self):
        area, protocol = self._area("01-count", PLACEHOLDER, "PROTOCOL-y.md")
        refusal = self._refusal(area, protocol)
        self.assertIn(
            "`labkit-audit experiments/01-count "
            "--protocol experiments/01-count/PROTOCOL-x.md --mode preflight`",
            refusal,
        )
        self.assertIn(
            "`preflight experiments/01-count "
            "--protocol experiments/01-count/PROTOCOL-x.md` clean",
            refusal,
        )
        self.assertNotIn("<area>", refusal.lower())
        self.assertNotIn("<PROTOCOL>", refusal)
        note = self._preflight(area, protocol)
        self.assertIn(
            "`labkit-audit experiments/01-count --mode clarity "
            "--protocol experiments/01-count/PROTOCOL-x.md`",
            note,
        )


if __name__ == "__main__":
    unittest.main()
