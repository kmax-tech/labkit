"""A run's record writes and reads its paths against one root, whether the
writer or reader names the area or the run's directory: in a tree no git,
`CLAUDE.md` or `tests/` marks (`repo.layout_root` falls back to the path
it is given), a run's directory counts as its area.

    .venv/bin/python -m pytest tests/test_record_root.py
"""

from __future__ import annotations

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from labkit.checks.file_record_check import recorded_bytes_findings
from labkit.formats.runs import read_data, read_outputs, resolve_recorded
from labkit.run import runlog


class RecordRootWithoutMarker(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.area = Path(tmp.name).resolve() / "area"
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.input = self.area / "data" / "cases.jsonl"
        self.input.parent.mkdir(parents=True)
        self.input.write_text('{"id": 1}\n', encoding="utf-8")
        with runlog.run("m", {}, self.area, data={"cases": self.input}) as r:
            out = r.dir / "rows.jsonl"
            out.write_text('{"id": 1}\n', encoding="utf-8")
            r.output(out)
            r.metrics(n=1)
        self.run_dir = r.dir

    def test_an_input_reads_back_from_the_run_and_from_the_area(self) -> None:
        (entry,) = read_data(self.run_dir) or []
        self.assertEqual(resolve_recorded(entry.recorded, self.run_dir), self.input)
        self.assertEqual(resolve_recorded(entry.recorded, self.area), self.input)

    def test_the_byte_check_finds_the_input_where_the_run_read_it(self) -> None:
        self.assertEqual(recorded_bytes_findings(self.area, self.run_dir), [])

    def test_an_output_reads_back_from_its_run(self) -> None:
        (entry,) = read_outputs(self.run_dir) or []
        self.assertEqual(entry.path, self.run_dir / "rows.jsonl")


class RecordRootWithMarker(unittest.TestCase):
    """The twin: where `CLAUDE.md` marks the root, the record names its
    paths relative to that root, as it did before."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        (self.root / "CLAUDE.md").write_text("", encoding="utf-8")
        self.area = self.root / "experiments" / "01-a"
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.input = self.root / "data" / "cases.jsonl"
        self.input.parent.mkdir(parents=True)
        self.input.write_text('{"id": 1}\n', encoding="utf-8")
        self.area.mkdir(parents=True)
        with runlog.run("m", {}, self.area, data={"cases": self.input}) as r:
            r.metrics(n=1)
        self.run_dir = r.dir

    def test_an_input_is_named_relative_to_the_marked_root(self) -> None:
        (entry,) = read_data(self.run_dir) or []
        self.assertEqual(entry.recorded, "data/cases.jsonl")
        self.assertEqual(resolve_recorded(entry.recorded, self.run_dir), self.input)
        self.assertEqual(resolve_recorded(entry.recorded, self.area), self.input)
        self.assertEqual(recorded_bytes_findings(self.area, self.run_dir), [])


if __name__ == "__main__":
    unittest.main()
