"""An older run audited by name and adopted, through the commands a person
runs: two measurements of the count task in a staged lab (`usability
stage`), `labkit-adopt` on the older one, `labkit-audit --mode analysis
--run`, `labkit-adopt` again. Only the model's answer is given
(`tests/answer_audit.py`).

What it holds: the chain that refuses the adoption names the audit with
`--run`, that audit's record binds the older run, and the adoption then
passes with the standing warning about the newer run. The twin: without
`--run` the audit reads the newest run and the older one stays refused.
The rule itself is tested from data in memory
(`tests/test_audit_named_run.py`).
"""

from __future__ import annotations

import shutil
import tempfile
import time
import tomllib
import unittest
from pathlib import Path

import pytest

from test_repair_paths import (
    AREA,
    CLEAN_ANALYSIS,
    EXAMPLES,
    TERMS,
    UNIT,
    VENV,
    P,
    StagedLab,
    sh,
)

# an end-to-end scenario file: the full suite before a push runs it, the
# commit hook does not (.githooks/checks)
pytestmark = pytest.mark.slow

MEASURE = f"{AREA}/scripts/01_measure.py"
OUTPUT = '"docs-per-case.jsonl"'
#: the second measurement's output file: two runs that write one file hold
#: each other (finalize, "a file of two measurements"), which is not this
#: scenario's subject
OUTPUT_OF_ITS_OWN = '"docs-per-case_v2.jsonl"'


def _written_to(lab: Path, old: str, new: str) -> None:
    """The measure script of LAB with its output name OLD replaced by NEW."""
    script = lab / MEASURE
    text = script.read_text(encoding="utf-8")
    assert text.count(old) == 1, f"{MEASURE} names {old} {text.count(old)} times"
    script.write_text(text.replace(old, new), encoding="utf-8")


@unittest.skipUnless(
    (VENV / "bin" / "usability").is_file() and shutil.which("git"),
    "needs the suite's venv with labkit's commands, and git",
)
class AnOlderRunAuditedByName(StagedLab):
    """Each test starts from one lab: registered (exploratory), measured
    twice — the second run into an output file of its own, the script then
    put back, so the code is the first run's again — and committed."""

    older: str
    newer: str

    @classmethod
    def setUpClass(cls) -> None:
        cls.base = Path(tempfile.mkdtemp()) / "lab"
        rc, out = sh(
            cls.base.parent,
            str(VENV / "bin" / "usability"),
            "stage",
            str(cls.base),
            "--task",
            "count",
            "--venv",
            str(VENV),
        )
        assert rc == 0, out
        lab = cls.base

        def steps(*commands: list[str]) -> None:
            for step in commands:
                rc, out = sh(lab, *step)
                assert rc == 0, (step, out)

        def commit(message: str) -> list[list[str]]:
            return [
                ["git", "add", AREA],
                ["git", "commit", "-q", "-m", message, "--", AREA],
            ]

        steps(
            [".venv/bin/python", str(EXAMPLES / "count-fill.py")],
            [
                ".venv/bin/protocol-fill",
                P,
                "type=exploratory",
                "kept.key=mean_docs_per_case",
                "kept.unit=documents",
                f"Terms of this protocol={TERMS}",
                "Question / hypothesis=What is the mean number of input documents per case?",
                "Data / scope=data/raw/cases.jsonl (12 cases) and data/raw/inputs/<case_id>/",
                "Exclusions / filters=hidden files and nested directories are not counted",
                f"Unit={UNIT}",
            ],
            *commit("register"),
            [".venv/bin/python", MEASURE],
            *commit("run 1"),
        )
        _written_to(lab, OUTPUT, OUTPUT_OF_ITS_OWN)
        steps(*commit("the second run writes a file of its own"))
        # a run id carries its start second: two runs of one second have no
        # order, and the choice refuses to pick the newest
        time.sleep(1.1)
        steps([".venv/bin/python", MEASURE], *commit("run 2"))
        _written_to(lab, OUTPUT_OF_ITS_OWN, OUTPUT)
        steps(
            *commit("the script as the first run had it"),
            [
                ".venv/bin/protocol-fill",
                P,
                "Conclusion=The twelve cases hold 3.5 documents each on average.",
            ],
        )
        cls.older, cls.newer = sorted(p.name for p in (lab / AREA / "runs").iterdir())

    def audited_runs(self) -> list[str]:
        """The run each analysis record of the lab binds, in file order."""
        records = sorted((self.lab / AREA / "audits").glob("*-analysis*.toml"))
        return [
            tomllib.loads(r.read_text(encoding="utf-8"))["audit"]["run_id"]
            for r in records
        ]

    def adopt_older(self, ok: bool) -> str:
        return self.run_(".venv/bin/labkit-adopt", AREA, self.older, ok=ok)

    def adopted(self) -> str | None:
        """The run the protocol's `[result]` names, None without one."""
        head = (self.lab / P).read_text(encoding="utf-8")
        named = [ln for ln in head.splitlines() if ln.startswith("run = ")]
        return named[0].split('"')[1] if named else None

    def test_the_older_run_is_audited_by_name_and_adopted(self) -> None:
        refused = self.adopt_older(ok=False)
        self.assertIn("no analysis audit saw the area as it is now", refused)
        # the cause and the way out both name the run; no line offers the
        # audit without it, which would read the newer run
        self.assertIn(f"--mode analysis --run {self.older}`", refused)
        self.assertNotIn("--mode analysis`", refused)
        self.assertIsNone(self.adopted())

        self.answered(
            CLEAN_ANALYSIS, "--mode", "analysis", "--run", self.older, ok=True
        )
        self.assertEqual(self.audited_runs(), [self.older])

        said = self.adopt_older(ok=True)
        self.assertEqual(self.adopted(), self.older)
        # the standing warning: the newer run is named, never dropped
        self.assertIn(
            f"{self.newer}: bound to this protocol and newer by name than the "
            f"adopted run {self.older}",
            said,
        )

    def test_the_twin_without_a_name_audits_the_newest_run(self) -> None:
        self.answered(CLEAN_ANALYSIS, "--mode", "analysis", ok=True)
        self.assertEqual(self.audited_runs(), [self.newer])
        refused = self.adopt_older(ok=False)
        self.assertIn(f"--mode analysis --run {self.older}`", refused)
        self.assertIsNone(self.adopted())

    def test_a_named_run_that_cannot_answer_ends_before_the_call(self) -> None:
        said = self.answered(
            CLEAN_ANALYSIS, "--mode", "analysis", "--run", "2026-01-01T00-00-00_none"
        )
        self.assertIn("--run names 2026-01-01T00-00-00_none, which cannot answer", said)
        self.assertIn("there is no runs/2026-01-01T00-00-00_none/", said)
        # no record and no attempt: nothing was sent
        self.assertFalse((self.lab / AREA / "audits").exists())

    def test_a_named_run_beside_an_adoption_is_refused(self) -> None:
        self.answered(
            CLEAN_ANALYSIS, "--mode", "analysis", "--run", self.older, ok=True
        )
        self.adopt_older(ok=True)
        said = self.answered(
            CLEAN_ANALYSIS, "--mode", "analysis", "--run", self.newer, ok=False
        )
        self.assertIn(f"[result] names {self.older}", said)
        self.assertIn("--withdraw", said)
        self.assertEqual(self.audited_runs(), [self.older])


if __name__ == "__main__":
    unittest.main()
