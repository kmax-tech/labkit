"""A run record that does not read — damaged, or of another schema
version — where a reader of a run's inputs meets it: the two lookups of a
run's origin runs give what they give for a run without sources, and the
record checks name the record. Each case beside the readable record that
yields its sources.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from labkit.checks import report_blocks, report_review_inputs
from labkit.formats import runs
from labkit.gates import report_hold
from protocol_fixture import C1_BLOCK, C1_PROSE, completed_run, head, scope_file

ORIGIN = "2026-01-01T00-00-01_a"
ADOPTED = "2026-01-01T00-00-02_b"


def _area() -> Path:
    """An area with ORIGIN and ADOPTED, ADOPTED's one input an output of ORIGIN."""
    area = Path(tempfile.mkdtemp()) / "experiments" / "01-x"
    area.mkdir(parents=True)
    scope_file(area)
    (area / "PROTOCOL-x.md").write_text(
        head(repeat_cost="low", promises=C1_BLOCK) + C1_PROSE, encoding="utf-8"
    )
    completed_run(area, ORIGIN)
    adopted = completed_run(area, ADOPTED)
    cfg_file = adopted / runs.CONFIG_FILE
    cfg = json.loads(cfg_file.read_text(encoding="utf-8"))
    cfg["data"] = {
        "rows": {
            "path": "output/rows.jsonl",
            "sha256": "0" * 16,
            "rows": 1,
            "origin_run": ORIGIN,
            "origin_chosen": False,
            "origin_unreadable_runs": [],
        }
    }
    cfg_file.write_text(json.dumps(cfg), encoding="utf-8")
    return area


def _damage(run_dir: Path) -> None:
    (run_dir / runs.CONFIG_FILE).write_text('{"schema_version": 5, "exp', "utf-8")


def _other_schema(run_dir: Path) -> None:
    cfg_file = run_dir / runs.CONFIG_FILE
    cfg = json.loads(cfg_file.read_text(encoding="utf-8"))
    cfg["schema_version"] = runs.RUN_SCHEMA - 1
    cfg_file.write_text(json.dumps(cfg), encoding="utf-8")


class SourcesText(unittest.TestCase):
    def test_a_readable_record_names_its_origin_run(self):
        text = report_review_inputs.sources_text(_area(), ADOPTED)
        assert text is not None
        self.assertIn(f"run {ORIGIN} (protocol ", text)

    def test_a_damaged_record_gives_none(self):
        area = _area()
        _damage(runs.run_path(area, ADOPTED))
        self.assertIsNone(report_review_inputs.sources_text(area, ADOPTED))

    def test_a_record_of_another_schema_gives_none(self):
        area = _area()
        _other_schema(runs.run_path(area, ADOPTED))
        self.assertIsNone(report_review_inputs.sources_text(area, ADOPTED))

    def test_an_origin_run_whose_record_does_not_read_is_named_so(self):
        area = _area()
        _damage(runs.run_path(area, ORIGIN))
        text = report_review_inputs.sources_text(area, ADOPTED)
        assert text is not None
        self.assertIn(f"run {ORIGIN} (its record does not read)", text)


class DrawnCitations(unittest.TestCase):
    """A report beside the area's protocol: one block of ADOPTED on lines
    1 to 3, ORIGIN cited on line 2 inside it."""

    def _cited(self, area: Path) -> set[tuple[int, str]]:
        report = area / "REPORT.md"
        text = f"block opens\nsource: run {ORIGIN}\nblock closes\n"
        block = report_blocks.Block("PROTOCOL-x.md", ADOPTED, 1, 3, "")
        return report_hold.drawn_citations(report, text, [block])

    def test_a_readable_record_gives_the_citation_of_its_origin(self):
        self.assertEqual(self._cited(_area()), {(2, ORIGIN)})

    def test_a_damaged_record_draws_on_nothing(self):
        area = _area()
        _damage(runs.run_path(area, ADOPTED))
        self.assertEqual(self._cited(area), set())

    def test_a_record_of_another_schema_draws_on_nothing(self):
        area = _area()
        _other_schema(runs.run_path(area, ADOPTED))
        self.assertEqual(self._cited(area), set())


if __name__ == "__main__":
    unittest.main()
