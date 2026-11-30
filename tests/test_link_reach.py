"""`scope_sha.areas_touched` over symbolic links: a changed link is a change
in the area it lies in and of every area that declares the link itself in a
promise's scope; the file it names is unchanged, so the area holding that
file is not reached. A change of the file itself still reaches every area that
reads it, directly or through a link.

    .venv/bin/python -m pytest tests/test_link_reach.py
"""

from __future__ import annotations

import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path

from labkit.formats.scope_sha import areas_touched
from labkit.run import runlog
from protocol_fixture import head


def _scope_block(entry: str) -> str:
    return (
        '[[promise]]\nid = "criterion-1"\nkey = "criterion_1_pass"\n'
        f'sentence = "the criterion holds"\nscope = ["{entry}"]\n'
    )


class LinkReach(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        (self.root / "CLAUDE.md").write_text("", encoding="utf-8")  # layout root
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        # area a holds a data file its adopted run read
        self.a = self.root / "experiments" / "14-a"
        self.target = self.a / "data" / "raw" / "compat.json"
        self.target.parent.mkdir(parents=True)
        self.target.write_text("{}\n", encoding="utf-8")
        self._adopt(self.a, {"compat": self.target})
        # area b links to it and its adopted run read it through the link
        self.b = self.root / "experiments" / "16-b"
        self.link = self.b / "data" / "raw" / "exp14_compat.json"
        self.link.parent.mkdir(parents=True)
        os.symlink("../../../14-a/data/raw/compat.json", self.link)
        self._adopt(self.b, {"compat": self.link})

    def _adopt(self, area: Path, data: dict[str, Path], promises: str = "") -> None:
        """One run in AREA reading DATA, adopted by the area's protocol."""
        area.mkdir(parents=True, exist_ok=True)
        with runlog.run("m", {}, area, data=data) as r:
            r.metrics(n=1)
        (area / "PROTOCOL-x.md").write_text(
            head(result=r.run_id, promises=promises), encoding="utf-8"
        )

    def touched(self, path: Path) -> list[Path]:
        return areas_touched([path], self.root, staged=False)

    def test_a_changed_link_touches_its_own_area_not_the_one_of_its_target(
        self,
    ) -> None:
        self.assertEqual(self.touched(self.link), [self.b])

    def test_the_twin_a_changed_target_reaches_every_area_reading_it(self) -> None:
        """The reach 0.118 introduced stays: the file itself changed reaches
        its own area and the area that read it through the link."""
        self.assertEqual(sorted(self.touched(self.target)), [self.a, self.b])

    def test_a_retargeted_link_touches_its_own_area_alone(self) -> None:
        """Bent to another file, the link changes what b reads; a's file is
        as it was. (A run records the file a link names, not the link
        (`runs.recorded_path`): an area that read through the link is
        reached when that file changes, not when the link is bent.)"""
        other = self.root / "data" / "other.json"
        other.parent.mkdir()
        other.write_text("[]\n", encoding="utf-8")
        self.link.unlink()
        os.symlink(other, self.link)
        self.assertEqual(self.touched(self.link), [self.b])

    def test_a_deleted_link_touches_its_own_area_alone(self) -> None:
        self.link.unlink()
        self.assertEqual(self.touched(self.link), [self.b])

    def test_a_link_declared_in_scope_reaches_the_declaring_area(self) -> None:
        d = self.root / "experiments" / "18-d"
        (d / "scripts").mkdir(parents=True)
        (d / "PROTOCOL-x.md").write_text(
            head(promises=_scope_block("../16-b/data/raw/exp14_compat.json")),
            encoding="utf-8",
        )
        self.assertEqual(self.touched(self.link), [self.b, d])
        # the file itself changed reaches d too, through the link it declared
        self.assertIn(d, self.touched(self.target))


if __name__ == "__main__":
    unittest.main()
