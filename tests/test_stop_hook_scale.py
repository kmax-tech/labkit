"""The stop in a lab of many files: what a stop costs grows with the
directories a session touched, not with its files, and it ends with the
same answer as in a small lab (`agent_hooks.stop`).

Measured in a lab of real size (`docs/notes/2026-12-07-hook-runtime.md`;
`TODO.md`, the stop's runtime with many committed paths), a stop over
3 511 committed paths asked for the area of each path on its own, though
the answer depends only on its directory."""

from __future__ import annotations

from pathlib import Path
from unittest import mock

import pytest

from labkit.formats import console, repo
from repo_fixture import git as _git
from test_agent_hooks import StopFixture

pytestmark = pytest.mark.slow

#: directories and files per directory a session commits outside any area
DIRS, FILES = 5, 400


class StopAtScale(StopFixture):
    def _many_files(self) -> int:
        """Commit DIRS x FILES notes outside any area past the pre-commit,
        after the answer, so the session's commits carry them all; the
        number of files committed."""
        self._command()  # the session's first command keeps the base
        self._answer(self.RUN)
        for d in range(DIRS):
            folder: Path = self.root / "notes" / f"topic-{d}"
            folder.mkdir(parents=True)
            for f in range(FILES):
                (folder / f"n{f}.md").write_text(f"note {f}\n", encoding="utf-8")
        _git(self.root, "add", "-A")
        _git(self.root, "commit", "-qm", "many notes", "--no-verify")
        return DIRS * FILES

    def test_the_area_search_grows_with_directories_not_files(self):
        """Every lookup of a directory's protocols counted: fewer than the
        files committed, since a directory's area is found once."""
        files = self._many_files()
        with (
            mock.patch.object(
                repo, "area_protocols", wraps=repo.area_protocols
            ) as lookups,
            console.one_command(),
        ):
            rc, _, err = self._stop()
        self.assertEqual(rc, 0, err)
        self.assertLess(lookups.call_count, files)

    def test_the_twin_the_same_answer_as_without_the_notes(self):
        """The notes change nothing the stop holds: a script edited under the
        reported number is still sent back beside them."""
        self._many_files()
        (self.area / "scripts" / "02_analyze.py").write_text(
            "print('changed')\n", encoding="utf-8"
        )
        with console.one_command():
            rc, _, err = self._stop()
        self.assertEqual(rc, 2)
        self.assertIn("no analysis audit saw the area as it is now", err)
