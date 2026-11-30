"""A run's input read through a symbolic link is bound to the path the run
was given: the record names the link, and a later check reads that path
again and compares the bytes with the recorded sha256 — as an
`[[evidence_file]]` is held to its declared path. A link bent to other
bytes is a change; one bent to a file with the same bytes is none.

    .venv/bin/python -m pytest tests/test_input_link_binding.py
"""

from __future__ import annotations

import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path

from labkit.checks.file_record_check import (
    recorded_bytes_findings,
    source_finding,
    source_now,
)
from labkit.formats.runs import read_data, resolve_recorded
from labkit.formats.scope_sha import areas_touched
from labkit.run import runlog
from protocol_fixture import head
from repo_fixture import git, init_repo


class InputThroughLink(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        (self.root / "CLAUDE.md").write_text("", encoding="utf-8")  # layout root
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.a = self.root / "experiments" / "14-a"
        self.target = self.a / "data" / "raw" / "compat.json"
        self.target.parent.mkdir(parents=True)
        self.target.write_text('{"v": 1}\n', encoding="utf-8")
        self.b = self.root / "experiments" / "16-b"
        self.link = self.b / "data" / "raw" / "exp14_compat.json"
        self.link.parent.mkdir(parents=True)
        os.symlink("../../../14-a/data/raw/compat.json", self.link)
        self.direct = self.b / "data" / "raw" / "own.json"
        self.direct.write_text('{"own": 1}\n', encoding="utf-8")
        self.run_dir = self._adopt(self.b, {"compat": self.link, "own": self.direct})

    def _adopt(self, area: Path, data: dict[str, Path]) -> Path:
        """One run in AREA reading DATA, adopted by the area's protocol."""
        area.mkdir(parents=True, exist_ok=True)
        with runlog.run("m", {}, area, data=data) as r:
            r.metrics(n=1)
        (area / "PROTOCOL-x.md").write_text(head(result=r.run_id), encoding="utf-8")
        return r.dir

    def _bend(self, text: str) -> Path:
        """Bend the link to a new file holding TEXT; the old target stays."""
        other = self.root / "data" / "other.json"
        other.parent.mkdir(exist_ok=True)
        other.write_text(text, encoding="utf-8")
        self.link.unlink()
        os.symlink(other, self.link)
        return other

    def findings(self) -> list[str]:
        return [f.text for f in recorded_bytes_findings(self.b, self.run_dir)]

    def test_the_record_names_the_link_the_run_was_given(self) -> None:
        recorded = {e.key: e.recorded for e in read_data(self.run_dir) or []}
        self.assertEqual(
            recorded,
            {
                "compat": "experiments/16-b/data/raw/exp14_compat.json",
                "own": "experiments/16-b/data/raw/own.json",
            },
        )
        self.assertEqual(resolve_recorded(recorded["compat"], self.run_dir), self.link)

    def test_a_link_bent_to_other_bytes_is_a_change(self) -> None:
        self._bend('{"v": 2}\n')
        (found,) = self.findings()
        self.assertIn("exp14_compat.json is not the bytes the run read", found)

    def test_the_twin_a_link_bent_to_the_same_bytes_is_none(self) -> None:
        self._bend('{"v": 1}\n')
        self.assertEqual(self.findings(), [])

    def test_the_twin_an_unchanged_link_is_none(self) -> None:
        self.assertEqual(self.findings(), [])

    def test_changed_bytes_of_the_target_are_a_change(self) -> None:
        self.target.write_text('{"v": 3}\n', encoding="utf-8")
        (found,) = self.findings()
        self.assertIn("exp14_compat.json is not the bytes the run read", found)

    def test_a_missing_target_is_a_gone_input(self) -> None:
        self.target.unlink()
        (found,) = self.findings()
        self.assertIn("exp14_compat.json is not at its recorded path", found)

    def test_a_direct_path_is_held_as_before(self) -> None:
        self.direct.write_text('{"own": 2}\n', encoding="utf-8")
        (found,) = self.findings()
        self.assertIn("own.json is not the bytes the run read", found)

    def test_a_bent_link_reaches_the_area_that_read_through_it(self) -> None:
        """With the link recorded, the commit and the stop reach the area
        that read through it; the area of the old target stays unreached
        (`tests/test_link_reach.py`)."""
        self._bend('{"v": 2}\n')
        self.assertEqual(areas_touched([self.link], self.root, staged=False), [self.b])
        c = self.root / "experiments" / "17-c"
        self._adopt(c, {"via": self.link})
        os.unlink(self.link)
        os.symlink(self.target, self.link)
        self.assertEqual(
            areas_touched([self.link], self.root, staged=False), [self.b, c]
        )


class LinkInGit(unittest.TestCase):
    """git's half: a clone must hold both the link the record names and the
    file it names."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        init_repo(self.root)
        self.target = self.root / "data" / "compat.json"
        self.target.parent.mkdir()
        self.target.write_text("{}\n", encoding="utf-8")
        self.link = self.root / "exp" / "compat.json"
        self.link.parent.mkdir()
        os.symlink("../data/compat.json", self.link)
        self.sha = runlog_sha(self.target)

    def loose(self) -> tuple[Path, ...]:
        return source_now(self.root, self.link, self.sha).loose

    def test_a_link_and_its_target_both_tracked_pass(self) -> None:
        git(self.root, "add", "data/compat.json", "exp/compat.json")
        now = source_now(self.root, self.link, self.sha)
        self.assertEqual(now.loose, ())
        self.assertEqual(source_finding(now, self.root), (None, None))

    def test_an_untracked_target_behind_a_tracked_link_is_loose(self) -> None:
        git(self.root, "add", "exp/compat.json")
        self.assertEqual(self.loose(), (self.target,))

    def test_an_untracked_link_to_a_tracked_target_is_loose(self) -> None:
        git(self.root, "add", "data/compat.json")
        self.assertEqual(self.loose(), (self.link,))


def runlog_sha(path: Path) -> str:
    from labkit.run.provenance import source_digest
    from labkit.formats.runs import RECORD_SHA_CHARS

    return source_digest(path)[:RECORD_SHA_CHARS]


if __name__ == "__main__":
    unittest.main()
