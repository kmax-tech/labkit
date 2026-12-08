"""labkit-init: a lab repo and its areas, stamped from the templates that ship with labkit."""

import ast
import contextlib
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from collections.abc import Callable
from pathlib import Path
from unittest import mock

from labkit.formats.runs import REPEAT_COSTS
from labkit.checks import readme_check
from labkit.gates import next_step
from labkit.tools import area_numbers
from labkit.tools import protocol_cuts, protocol_edit, scaffold
from labkit.formats import (
    console,
    promises,
    protocol_block,
    protocol_check,
    rules,
    standard_contract,
)
from protocol_fixture import head, run_record, take_criterion_offer  # noqa: E402
from repo_fixture import git


def quiet(fn, *args, **kw):  # noqa: ANN001, ANN002, ANN003, ANN201 — test helper
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*args, **kw)


#: the tests of [criterion-1]'s bar that both stamped area tests carry
#: (test-estimator.py.template, test-area.py.template): the reach of a
#: perfect lane, `margin` and `at_least` each at its boundary, and the
#: refusal of both or neither (docs/notes/2026-11-02-absolute-task-bar.md);
#: all but the last skip, saying so, while the criterion is only offered
STAMPED_BAR_TESTS = (
    "test_perfect_effect_fires_c1",
    "test_a_lane_exactly_at_null_plus_margin_passes",
    "test_a_lane_exactly_at_the_stated_bar_passes_whatever_the_null",
    "test_criterion_1_registers_exactly_one_bar",
)


class Lab(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "probe"
        self.root.mkdir()
        self.log = scaffold.stamp_lab(self.root, "probe", ref=None)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_the_layout(self) -> None:
        for path in (
            "AGENTS.md",
            ".gitignore",
            "requirements.txt",
            "models.toml",
            "pyrightconfig.json",
            ".vscode/settings.json",
            ".vscode/launch.json",
            "tests/test_shared_helpers_come_from_labkit.py",
            "notes/theorie/terms.md",
        ):
            self.assertTrue((self.root / path).is_file(), path)
        glossary = (self.root / "notes" / "theorie" / "terms.md").read_text(
            encoding="utf-8"
        )
        self.assertIn(
            "| Everyday word | Lab term | Code word | Field term (source) |", glossary
        )
        self.assertIn("LAB-084 Double-coinage check", glossary)
        for d in scaffold.LAB_DIRS:
            self.assertTrue((self.root / d).is_dir(), d)
        self.assertEqual(
            (self.root / "CLAUDE.md").resolve(), (self.root / "AGENTS.md").resolve()
        )
        self.assertIn(
            "# AGENTS.md — probe", (self.root / "AGENTS.md").read_text(encoding="utf-8")
        )

    def test_no_copy_of_the_standard_or_of_a_helper(self) -> None:
        self.assertFalse((self.root / "docs" / "arbeitsstandard.md").exists())
        for mod in ("runlog", "llm", "batch"):
            self.assertFalse((self.root / "lib" / f"{mod}.py").exists())

    def test_the_pin_names_the_release_tag_on_github(self) -> None:
        req = (self.root / "requirements.txt").read_text(encoding="utf-8")
        self.assertRegex(
            req,
            r"(?m)^labkit @ git\+https://github\.com/kmax-tech/labkit\.git@v\d+\.\d+\.\d+$",
        )

    def test_a_ref_overrides_the_tag(self) -> None:
        self.assertTrue(scaffold.labkit_pin("abc1234").endswith("labkit.git@abc1234"))

    def test_stale_editable_metadata_refuse_the_pin(self) -> None:
        """The editable install's metadata keeps its last `pip install -e`
        while the templates come from the source: metadata off the source
        refuses the pin. This suite runs from the checkout, so
        source_version() is the pyproject's."""
        source = scaffold.source_version()
        self.assertIsNotNone(source)
        with mock.patch.object(console, "installed_version", return_value="0.0.1"):
            with self.assertRaises(console.Refused) as cm:
                scaffold.labkit_pin()
        self.assertIn("0.0.1", str(cm.exception))
        self.assertIn(str(source), str(cm.exception))
        with mock.patch.object(console, "installed_version", return_value=source):
            self.assertTrue(scaffold.labkit_pin().endswith(f"@v{source}"))

    def test_lab_from_a_checkout_off_the_pin_is_refused(self) -> None:
        """A lab stamped from a checkout whose templates differ from the
        pinned labkit's is refused: its AGENTS.md could name a flag that
        labkit lacks. This suite runs from the checkout, so `check_lab_pin`
        compares."""
        self.assertIsNotNone(scaffold.source_version())
        root = self.root / "lab"
        off = mock.patch.object(
            scaffold, "lab_templates_off_ref", return_value=["AGENTS.md.template"]
        )
        with off, self.assertRaisesRegex(console.Refused, "AGENTS.md.template"):
            quiet(scaffold.main, ["lab", str(root)])
        self.assertFalse(root.exists())
        unknown = mock.patch.object(
            scaffold,
            "lab_templates_off_ref",
            side_effect=RuntimeError("v0.0.1 is no commit"),
        )
        with unknown, self.assertRaisesRegex(console.Refused, "cannot tell"):
            quiet(scaffold.main, ["lab", str(root)])
        self.assertFalse(root.exists())
        same = mock.patch.object(scaffold, "lab_templates_off_ref", return_value=[])
        with same:
            self.assertEqual(quiet(scaffold.main, ["lab", str(root)]), 0)
        self.assertTrue((root / "AGENTS.md").is_file())

    def test_lab_from_an_installed_release_compares_nothing(self) -> None:
        root = self.root / "lab"
        with (
            mock.patch.object(scaffold, "source_version", return_value=None),
            mock.patch.object(
                scaffold, "lab_templates_off_ref", side_effect=AssertionError
            ),
        ):
            self.assertEqual(quiet(scaffold.main, ["lab", str(root)]), 0)
        self.assertTrue((root / "AGENTS.md").is_file())

    def test_the_stamped_repo_tests_pass_against_this_labkit(self) -> None:
        """The lab repo's own guard test compares the helpers' module names
        with their package path; it is run here, not only read, so a stamped
        repo starts green (docs/notes/2026-10-19-layer-packages.md)."""
        tests = self.root / "tests"
        r = subprocess.run(
            [sys.executable, "-m", "unittest", "discover", "-s", str(tests)],
            cwd=self.root,
            capture_output=True,
            text=True,
            timeout=120,
        )
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Ran 3 tests", r.stderr)

    def test_rerunning_overwrites_nothing(self) -> None:
        (self.root / "AGENTS.md").write_text("mine\n", encoding="utf-8")
        log = scaffold.stamp_lab(self.root, "probe")
        self.assertEqual(
            (self.root / "AGENTS.md").read_text(encoding="utf-8"), "mine\n"
        )
        self.assertFalse(any(line.startswith("  created") for line in log), log)

    def test_shipped_texts_name_their_rules_and_carry_no_house_path(self) -> None:
        rows = rules.load_ledger(rules.LEDGER)
        for path in sorted(scaffold.TEMPLATES.iterdir()):
            text = path.read_text(encoding="utf-8")
            self.assertEqual(rules.check_refs(path.name, text, rows), [], path.name)
            self.assertIsNone(
                re.search(
                    r"~/work|~/\.claude|/Users/|webis|arbeitsstandard|lib exp", text
                ),
                path.name,
            )


class LabTemplatesOffRef(unittest.TestCase):
    """`lab_templates_off_ref` against a labkit-like checkout tagged v1.0.0."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name)
        self.templates = self.repo / "labkit" / "templates"
        self.templates.mkdir(parents=True)
        for name in scaffold.LAB_TEMPLATES:
            (self.templates / name).write_text(f"{name}\n", encoding="utf-8")
        self.git("init", "-q")
        self.git("add", ".")
        self.git("commit", "-q", "-m", "release")
        self.git("tag", "v1.0.0")

    def git(self, *args: str) -> str:
        return git(self.repo, *args)

    def test_the_templates_as_tagged_pass(self) -> None:
        self.assertEqual(scaffold.lab_templates_off_ref(self.repo, "v1.0.0"), [])

    def test_a_template_changed_since_the_ref_is_named(self) -> None:
        (self.templates / "AGENTS.md.template").write_text("--kind\n", encoding="utf-8")
        off = ["AGENTS.md.template"]
        self.assertEqual(scaffold.lab_templates_off_ref(self.repo, "v1.0.0"), off)
        self.git("commit", "-q", "-am", "main moves on")
        self.assertEqual(scaffold.lab_templates_off_ref(self.repo, "v1.0.0"), off)
        head = self.git("rev-parse", "HEAD")
        self.assertEqual(scaffold.lab_templates_off_ref(self.repo, head), [])

    def test_a_template_the_ref_lacks_is_named(self) -> None:
        name = scaffold.LAB_TEMPLATES[-1]
        self.git("rm", "-q", "--cached", f"labkit/templates/{name}")
        self.git("commit", "-q", "-m", "untrack one template")
        self.git("tag", "v1.0.1")
        self.assertEqual(scaffold.lab_templates_off_ref(self.repo, "v1.0.1"), [name])

    def test_a_ref_the_checkout_lacks_cannot_be_compared(self) -> None:
        with self.assertRaisesRegex(RuntimeError, "v9.9.9 is no commit"):
            scaffold.lab_templates_off_ref(self.repo, "v9.9.9")

    def test_a_directory_without_git_cannot_be_compared(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(RuntimeError, "no git checkout"):
                scaffold.lab_templates_off_ref(Path(d), "v1.0.0")


class Exp(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "lab"
        self.root.mkdir()
        scaffold.stamp_lab(self.root, "lab")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def area(self) -> Path:
        (area,) = (self.root / "experiments").glob("[0-9]*-foo-bar")
        return area

    def test_a_bar_names_its_stamped_ids_and_a_count_names_none(self) -> None:
        """A fit or an apply stamps `[criterion-1]`, `[quality-check-1]`, `[quality-check-2]` before the fields
        that state them — the ids its block declares, nothing added; the
        fields stay open. A computation is stamped without those fields and without
        promise tables at every tier, so its prose names no id."""
        cases = (
            ("low", "fit", None),
            ("high", "fit", None),
            ("high", "apply", "haiku"),
            ("high", "compute", None),
            ("low", "compute", None),
        )
        for cost, kind, model in cases:
            with self.subTest(repeat_cost=cost, kind=kind):
                tmp = tempfile.TemporaryDirectory()
                self.addCleanup(tmp.cleanup)
                root = Path(tmp.name) / "lab"
                root.mkdir()
                scaffold.stamp_lab(root, "lab")
                quiet(
                    scaffold.stamp_area,
                    root,
                    "x",
                    repeat_cost=cost,
                    kind=kind,
                    model=model,
                )
                (proto,) = (root / "experiments").glob("*-x/PROTOCOL-x.md")
                text = proto.read_text(encoding="utf-8")
                if kind == "compute":
                    # no bar field and no promise table at any tier
                    self.assertEqual(promises.ids_in_prose(text), set())
                    self.assertIsNone(promises.parse_block(text))
                    labels = {f.label for f in protocol_check.fields(text)}
                    self.assertFalse(labels & set(protocol_cuts.PROMISE_FIELDS), cost)
                    continue
                block = promises.parse_block(text)
                assert block is not None
                self.assertEqual(
                    promises.ids_in_prose(text),
                    {p.id for p in block.promises},
                )
                by_label = {f.label: f for f in protocol_check.fields(text)}
                for label, pid in protocol_cuts.PROMISE_FIELDS.items():
                    value = by_label[label].value
                    if pid == protocol_cuts.OFFERED_CRITERION:
                        # offered, not registered: no id in the prose
                        self.assertNotIn(pid, block.by_id())
                        self.assertTrue(
                            value.startswith("<optional in exploration"), value
                        )
                    else:
                        self.assertTrue(value.startswith(f"[{pid}] <"), value)
                    self.assertTrue(by_label[label].placeholder, label)

    def test_an_area_with_protocol_scripts_readme_and_test(self) -> None:
        quiet(scaffold.stamp_area, self.root, "foo-bar", kind="fit")
        area = self.area()
        self.assertEqual(area.name, "01-foo-bar")
        for f in (
            "PROTOCOL-foo-bar.md",
            "README.md",
            "scripts/00_prepare.py",
            "scripts/01_measure.py",
            "scripts/02_analyze.py",
            "data/raw/.gitkeep",
            "output/.gitkeep",
        ):
            self.assertTrue((area / f).is_file(), f)
        proto = (area / "PROTOCOL-foo-bar.md").read_text(encoding="utf-8")
        self.assertRegex(proto, r'(?m)^id = "p-[0-9a-f]{16}"$')
        test = (self.root / "tests" / "test_01_foo_bar.py").read_text(encoding="utf-8")
        ast.parse(test)
        self.assertIn('"experiments/01-foo-bar"', test)

    def test_the_low_cut_has_no_report_fields_the_full_form_carries_them(self) -> None:
        """The † fields: never in the low cut (nothing freezes there), in the
        full form from the stamp — the freeze owes the should ones and the
        adoption the result ones; `--report` appends them to an area stamped
        without them (`promote`)."""
        quiet(scaffold.stamp_area, self.root, "foo-bar", "low", kind="fit")
        proto = self.area() / "PROTOCOL-foo-bar.md"

        def fields() -> list[str]:
            return re.findall(
                r"(?m)^- \*\*[^*]*†:\*\*", proto.read_text(encoding="utf-8")
            )

        self.assertEqual(fields(), [])
        quiet(scaffold.stamp_area, self.root, "other", "high", kind="fit")
        (high,) = (self.root / "experiments").glob("*-other")
        proto = high / "PROTOCOL-other.md"
        self.assertGreater(len(fields()), 3)
        stripped = re.sub(
            r"(?m)^- \*\*[^*\n]*†:\*\*.*\n", "", proto.read_text(encoding="utf-8")
        )
        proto.write_text(stripped, encoding="utf-8")
        self.assertEqual(fields(), [])
        quiet(scaffold.stamp_area, self.root, "other", report=True, kind="fit")
        self.assertGreater(len(fields()), 3)

    def test_numbers_count_up_and_a_typed_number_is_dropped(self) -> None:
        quiet(scaffold.stamp_area, self.root, "foo-bar", kind="fit")
        quiet(scaffold.stamp_area, self.root, "07-other", kind="fit")
        self.assertTrue((self.root / "experiments" / "02-other").is_dir())

    def test_an_existing_area_refuses_without_report(self) -> None:
        quiet(scaffold.stamp_area, self.root, "foo-bar", kind="fit")
        with self.assertRaisesRegex(console.Refused, "already exists"):
            quiet(scaffold.stamp_area, self.root, "foo-bar", kind="fit")

    def test_the_command_next_names_for_an_area_without_a_protocol_completes_it(
        self,
    ) -> None:
        """An area made by hand, without a protocol: the command labkit-next
        names, run as printed (one kind taken), stamps the protocol into
        that area — no second area, the files it held unchanged — and the
        next step is no longer "holds no protocol"."""
        from labkit.tools import next_command

        area = self.root / "experiments" / "01-x"
        (area / "scripts").mkdir(parents=True)
        (area / "scripts" / "measure.py").write_text("mine\n", encoding="utf-8")
        (area / "notes.txt").write_text("keep\n", encoding="utf-8")

        def next_out() -> str:
            out = io.StringIO()
            old = Path.cwd()
            os.chdir(self.root)
            try:
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                    self.assertEqual(next_command.main([str(area)]), 0)
            finally:
                os.chdir(old)
            return out.getvalue()

        said = next_out()
        self.assertIn("holds no protocol", said)
        (cmd,) = re.findall(r"`(labkit-init exp [^`]* --kind [^`]*)`", said)
        argv = shlex.split(cmd.replace("compute|fit|apply", "compute"))[1:]
        old = Path.cwd()
        os.chdir(self.root)
        try:
            self.assertEqual(quiet(scaffold.main, argv), 0)
        finally:
            os.chdir(old)
        self.assertEqual(len(list(area.glob("PROTOCOL-*.md"))), 1)
        self.assertEqual(
            sorted(p.name for p in (self.root / "experiments").iterdir() if p.is_dir()),
            ["01-x"],
        )
        self.assertEqual((area / "scripts" / "measure.py").read_text(), "mine\n")
        self.assertEqual((area / "notes.txt").read_text(), "keep\n")
        self.assertNotIn("holds no protocol", next_out())

    def test_an_area_without_a_protocol_is_completed_only_when_it_is_the_one_named(
        self,
    ) -> None:
        """Not completed: two areas of the slug, or a typed number naming
        another area — refused, nothing written."""
        exp = self.root / "experiments"
        (exp / "01-x").mkdir()
        with self.assertRaisesRegex(
            console.Refused, "'x' names 01-x, not 02-x — give 01-x to stamp into it"
        ):
            quiet(scaffold.stamp_area, self.root, "02-x", kind="compute")
        (exp / "03-x").mkdir()
        with self.assertRaisesRegex(console.Refused, "'x' names 01-x, 03-x under"):
            quiet(scaffold.stamp_area, self.root, "x", kind="compute")
        self.assertEqual(list(exp.glob("*/PROTOCOL-*.md")), [])

    def test_completing_an_area_never_replaces_its_explore_file(self) -> None:
        """The explore file stamped before the area (`--explore`) moves in
        only where the area holds none of that name; else both stay."""
        exp = self.root / "experiments"
        (exp / "explore").mkdir(exist_ok=True)
        (exp / "explore" / "x.py").write_text("early\n", encoding="utf-8")
        (exp / "01-x" / "explore").mkdir(parents=True)
        (exp / "01-x" / "explore" / "x.py").write_text("mine\n", encoding="utf-8")
        quiet(scaffold.stamp_area, self.root, "x", kind="compute")
        self.assertEqual(len(list((exp / "01-x").glob("PROTOCOL-*.md"))), 1)
        self.assertEqual((exp / "01-x" / "explore" / "x.py").read_text(), "mine\n")
        self.assertEqual((exp / "explore" / "x.py").read_text(), "early\n")

    def test_report_refuses_beside_a_label_the_migration_renames(self) -> None:
        """A protocol that kept "Noise ceiling → threshold" would get the
        renamed field beside it: `--report` refuses naming the line to
        rename, nothing changed; the twin, renamed, appends what is missing."""
        quiet(scaffold.stamp_area, self.root, "x", "high", kind="fit")
        (proto,) = (self.root / "experiments" / "01-x").glob("PROTOCOL-*.md")
        now = proto.read_text(encoding="utf-8")
        validation = next(
            line for line in now.splitlines() if line.startswith("- **Validation †:**")
        )
        missing = now.replace(validation + "\n", "")
        earlier = missing.replace(
            "Noise floor → threshold", "Noise ceiling → threshold"
        )
        line = (
            earlier.splitlines().index(
                next(s for s in earlier.splitlines() if "Noise ceiling" in s)
            )
            + 1
        )
        proto.write_text(earlier, encoding="utf-8")
        before = self._snapshot()
        with self.assertRaisesRegex(
            console.Refused, f"rename the label on line {line} from"
        ):
            quiet(scaffold.stamp_area, self.root, "x", report=True)
        self.assertEqual(self._snapshot(), before)
        proto.write_text(missing, encoding="utf-8")
        quiet(scaffold.stamp_area, self.root, "x", report=True)
        self.assertIn(validation, proto.read_text(encoding="utf-8"))

    def _two_areas_of_one_name(self) -> Path:
        """`experiments/` with `01-x` (high fit) and its copy `02-x`, and
        `03-y` (low computation) beside a hand-made `y` — two areas for each
        name, as a copy or a rename by hand leaves them."""
        quiet(scaffold.stamp_area, self.root, "x", "high", kind="fit")
        quiet(scaffold.stamp_area, self.root, "other", kind="fit")
        quiet(scaffold.stamp_area, self.root, "y", "low", kind="compute")
        exp = self.root / "experiments"
        shutil.copytree(exp / "01-x", exp / "02-x")
        shutil.copytree(exp / "03-y", exp / "y")
        return exp

    def _snapshot(self) -> dict[Path, bytes]:
        return {p: p.read_bytes() for p in sorted(self.root.rglob("*")) if p.is_file()}

    def test_a_name_two_areas_carry_is_refused_naming_both(self) -> None:
        """`--report`, `--change-kind` and a new area of a slug two areas
        carry each refuse naming both and the command that picks one,
        nothing changed — never the first area in directory order; an area
        without a number is told to take one."""
        self._two_areas_of_one_name()
        before = self._snapshot()
        for call, said in (
            (
                lambda: scaffold.stamp_area(self.root, "x", report=True),
                "01-x, 02-x — name the one you mean by its number "
                "(`labkit-init exp 01-x …`)",
            ),
            (
                lambda: scaffold.change_kind(self.root, "y", "fit"),
                "03-y, y — name the one you mean by its number (`labkit-init "
                "exp 03-y …`); y has no number to be named by",
            ),
            (
                lambda: scaffold.stamp_area(self.root, "x", kind="fit"),
                "already exists: 01-x, 02-x under",
            ),
        ):
            with self.subTest(said=said):
                with self.assertRaises(console.Refused) as caught:
                    quiet(call)
                self.assertIn(said, caught.exception.why)
                self.assertEqual(self._snapshot(), before)
        with self.assertRaises(console.Refused) as caught:
            quiet(scaffold.stamp_area, self.root, "x", kind="fit")
        # the first area of the name, as the working directory reaches it
        self.assertIn("--report`", caught.exception.why)
        self.assertIn("01-x", caught.exception.why.split("add report fields with")[1])

    def test_a_typed_number_no_area_carries_is_refused(self) -> None:
        """`exp 02-x --change-kind` beside `01-x` alone never restamps
        `01-x`: for `--report` and `--change-kind` the number typed names the
        area or is refused naming the areas of that name; a new area drops
        it (`test_numbers_count_up_and_a_typed_number_is_dropped`)."""
        self._two_areas_of_one_name()
        before = self._snapshot()
        for call, said in (
            (
                lambda: scaffold.stamp_area(self.root, "05-other", report=True),
                "no area 05-other under",
            ),
            (
                lambda: scaffold.change_kind(self.root, "09-y", "fit"),
                "no area 09-y under",
            ),
        ):
            with self.subTest(said=said):
                with self.assertRaises(console.Refused) as caught:
                    quiet(call)
                self.assertIn(said, caught.exception.why)
                self.assertEqual(self._snapshot(), before)
        with self.assertRaises(console.Refused) as caught:
            quiet(scaffold.stamp_area, self.root, "05-other", report=True)
        self.assertIn(
            "'other' names 02-other; name the one you mean by its number "
            "(`labkit-init exp 02-other …`)",
            caught.exception.why,
        )

    def test_the_twin_the_numbered_name_picks_one_of_them(self) -> None:
        exp = self._two_areas_of_one_name()
        first = (exp / "01-x" / "PROTOCOL-x.md").read_bytes()
        report_field = r"(?m)^- \*\*[^*]*†:\*\*"
        for name in ("02-x", "02-X", "02-x/"):
            with self.subTest(name=name):
                area, _ = quiet(scaffold.stamp_area, self.root, name, report=True)
                self.assertEqual(area, exp / "02-x")
                self.assertRegex(
                    (exp / "02-x" / "PROTOCOL-x.md").read_text(encoding="utf-8"),
                    report_field,
                )
                self.assertEqual((exp / "01-x" / "PROTOCOL-x.md").read_bytes(), first)
        area, _ = quiet(scaffold.stamp_area, self.root, "02-other", report=True)
        self.assertEqual(area, exp / "02-other")
        area, _ = quiet(scaffold.change_kind, self.root, "03-y", "fit")
        self.assertEqual(area, exp / "03-y")
        head = protocol_block.head(
            (exp / "03-y" / "PROTOCOL-y.md").read_text(encoding="utf-8")
        )
        self.assertEqual(head.kind, "fit")

    def test_low_stamps_the_cut_and_the_counting_skeleton(self) -> None:
        quiet(
            scaffold.stamp_area, self.root, "foo-bar", repeat_cost="low", kind="compute"
        )
        area = self.area()
        proto = (area / "PROTOCOL-foo-bar.md").read_text(encoding="utf-8")
        self.assertIn('repeat_cost = "low"', proto)
        self.assertIn('kind = "compute"', proto)
        # a computation has no bar to clear: no promise tables, no criterion, no admissibility
        self.assertNotIn("[[promise]]", proto)
        self.assertNotIn("Inference criterion", proto)
        self.assertNotIn("Quality check", proto)
        # the Summary at low repeat cost is the Result line
        self.assertIn("- **Conclusion:**", proto)
        self.assertNotIn("- **Limitations:**", proto)
        self.assertNotIn("- **Next step:**", proto)
        self.assertFalse((area / "scripts" / "00_prepare.py").exists())
        # the one public recheck of every skeleton: the compute skeleton's 02_analyze.py
        # carries the --check for a named protocol and imports the formula
        # from the script the held run ran, not from a script it names itself
        analyze = (area / "scripts" / "02_analyze.py").read_text(encoding="utf-8")
        self.assertIn('"--check"', analyze)
        # the metrics recomputed are the formula's plus the reference verdict
        # (`metrics_of`): the check holds the comparison with a stated value too
        self.assertIn("measure.metrics_of(rows, ids)", analyze)
        self.assertIn('"--protocol"', analyze)
        self.assertIn("measure = recheck.script_module(AREA, run)", analyze)
        self.assertNotIn('"scripts" / "01_measure.py"', analyze)
        script = (area / "scripts" / "01_measure.py").read_text(encoding="utf-8")
        # one home for the check: the compute skeleton's 01_measure.py only measures
        self.assertNotIn('add_argument("--check"', script)
        self.assertNotIn("recheck.holds", script)
        self.assertIn(
            "def evaluate_rows(", script
        )  # the name the README route and finalize expect
        self.assertNotIn("def evaluate(", script)
        readme = (area / "README.md").read_text(encoding="utf-8")
        self.assertIn("evaluate_rows", readme)
        self.assertNotIn("--probe", readme)  # the counting skeleton has no probe
        # a computation's README carries no blank: question and contract live in the
        # protocol
        self.assertEqual(readme_check.readme_placeholders(area), [])
        self.assertIn("PROTOCOL-foo-bar.md", readme)
        # the state box names the test file as stamped (underscores, not the slug)
        self.assertIn("tests/test_01_foo_bar.py", readme)
        self.assertTrue((self.root / "tests" / "test_01_foo_bar.py").is_file())
        self.assertIn('"_prov": {"run": run.run_id}', script)  # rows name their run
        self.assertLess(len(proto.splitlines()), 53)  # a protocol, not guide prose

    def test_low_with_a_model_keeps_criterion_promises_and_the_null_lane(
        self,
    ) -> None:
        quiet(
            scaffold.stamp_area,
            self.root,
            "foo-bar",
            repeat_cost="low",
            model="haiku",
            kind="apply",
        )
        take_criterion_offer(self.area())
        proto = (self.area() / "PROTOCOL-foo-bar.md").read_text(encoding="utf-8")
        for needle in (
            'id = "criterion-1"',
            'id = "quality-check-1"',
            'id = "quality-check-2"',
            "constants = { margin = 0.25 }",
            "constants = { max_empty = 2 }",
            "constants = { null_band_items = 1 }",
            "Inference criterion",
            "Quality check",
            "Raw output",
        ):
            self.assertIn(needle, proto, needle)
        # the stamped skeleton reads those constants: its config builds
        # (a commented hint would make every first run a TypeError)
        import importlib.util
        import sys

        path = self.area() / "scripts" / "01_measure.py"
        spec = importlib.util.spec_from_file_location("stamped_seconds_measure", path)
        assert spec is not None and spec.loader is not None
        measure = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = measure
        self.addCleanup(sys.modules.pop, spec.name, None)
        spec.loader.exec_module(measure)
        self.assertEqual(measure.CONFIG.margin, 0.25)

    def test_a_stamped_prepare_step_reads_its_source_as_labkits_jsonl_reader(
        self,
    ) -> None:
        """Both prepare skeletons read SOURCE through
        `jsonl.numbered_data_rows`: a `_meta` header — the source is a file
        another prepare step wrote — is no row, and a row that lacks a
        field is named with its line in the file."""
        import importlib.util
        import json
        import sys

        for kind, model in (("apply", "haiku"), ("fit", None)):
            with self.subTest(kind=kind):
                name = f"prep-{kind}"
                quiet(scaffold.stamp_area, self.root, name, model=model, kind=kind)
                (area,) = (self.root / "experiments").glob(f"[0-9]*-{name}")
                spec = importlib.util.spec_from_file_location(
                    f"stamped_prepare_{kind}", area / "scripts" / "00_prepare.py"
                )
                assert spec is not None and spec.loader is not None
                prepare = importlib.util.module_from_spec(spec)
                sys.modules[spec.name] = prepare
                self.addCleanup(sys.modules.pop, spec.name, None)
                spec.loader.exec_module(prepare)
                row = {key: f"{key} of r1" for key in prepare.FIELDS}
                source = self.root / f"{kind}.jsonl"
                source.write_text(
                    json.dumps({"_meta": {"about": "a prepared file"}})
                    + "\n\n"
                    + json.dumps({**row, "beside": "not kept"})
                    + "\n",
                    encoding="utf-8",
                )
                with mock.patch.object(prepare, "SOURCE", source):
                    self.assertEqual(prepare.build(), ([row], {"rows read": 1}))
                    with source.open("a", encoding="utf-8") as fh:
                        fh.write(json.dumps({"id": "r2"}) + "\n")
                    with self.assertRaisesRegex(
                        SystemExit, rf"{kind}\.jsonl:4: row lacks"
                    ):
                        prepare.build()
                    # a line that is no JSON object ends in a sentence too
                    source.write_text("[1, 2]\n", encoding="utf-8")
                    with self.assertRaisesRegex(
                        SystemExit, rf"{kind}\.jsonl:1: a data row is a JSON object"
                    ):
                        prepare.build()

    def test_the_stamped_prepare_step_runs_under_the_promise_block(self) -> None:
        """runlog refuses any run under the block whose config lacks a
        registered constant, the prepare step too: the stamped 00_prepare.py
        passes them, or the first step of every area with a model would
        refuse."""
        import subprocess
        import sys

        quiet(scaffold.stamp_area, self.root, "foo-bar", model="haiku", kind="apply")
        raw = self.root / "data" / "raw"
        raw.mkdir(parents=True, exist_ok=True)
        (raw / "claims.jsonl").write_text(
            '{"id": "c01", "text": "Rain causes floods.", "gold": "causal"}\n',
            encoding="utf-8",
        )
        script = self.area() / "scripts" / "00_prepare.py"
        stamped = script.read_text(encoding="utf-8")
        pointed = stamped.replace(
            'REPO / "data" / "TODO"', 'REPO / "data" / "raw" / "claims.jsonl"'
        ).replace('"TODO_v1.jsonl"', '"claims_v1.jsonl"')
        script.write_text(pointed, encoding="utf-8")
        run = lambda: subprocess.run(  # noqa: E731
            [sys.executable, str(script)],
            cwd=self.root,
            capture_output=True,
            text=True,
            timeout=60,
        )
        # the legend still stamped `TODO: …` is refused before the file is written
        r = run()
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("about still reads 'TODO:", r.stderr)
        self.assertFalse(
            (self.area() / "data" / "prepared" / "claims_v1.jsonl").exists()
        )
        # the author fills the two legend lines, as the stamp asks
        legend = pointed.replace(
            'ABOUT = "TODO: one sentence — what one row is and what this dataset is for."',
            'ABOUT = "one claim per row, judged causal or not"',
        ).replace(
            '"gold": "TODO: every gold value spelled out, e.g. causal | not_causal"',
            '"gold": "causal | not_causal"',
        )
        self.assertNotIn('"TODO:', legend)  # the knob comment may keep its TODO
        script.write_text(legend, encoding="utf-8")
        r = run()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("1 items ->", r.stdout)
        # the run binds the raw file it read
        import json

        # the refused attempt left its record too; the written run is the newest
        record = max((self.area() / "runs").glob("*/config.json"))
        data = json.loads(record.read_text(encoding="utf-8"))["data"]
        self.assertIn("source", data)  # beside runlog's own leakage_check
        self.assertEqual(
            data["source"]["path"], "data/raw/claims.jsonl"
        )  # repo-relative
        from labkit.run.provenance import RECORD_SHA_CHARS

        self.assertEqual(len(data["source"]["sha256"]), RECORD_SHA_CHARS)
        self.assertEqual(data["source"]["rows"], 1)

    def test_the_stamped_criterion_holds_a_lane_exactly_at_null_plus_margin(
        self,
    ) -> None:
        """[criterion-1] compares exactly: as floats 5/12 + 0.25 is
        0.6666666666666667 and 8/12 is 0.6666666666666666, so a lane exactly
        at null + margin would fail. The twin: one item below the bar still
        fails."""
        import importlib.util
        import sys

        quiet(scaffold.stamp_area, self.root, "foo-bar", model="haiku", kind="apply")
        take_criterion_offer(self.area())
        path = self.area() / "scripts" / "01_measure.py"
        spec = importlib.util.spec_from_file_location("stamped_measure", path)
        assert spec is not None and spec.loader is not None
        measure = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = measure  # a dataclass resolves its module by name
        self.addCleanup(sys.modules.pop, spec.name, None)
        spec.loader.exec_module(measure)
        measure.ANSWERS.update({"Yes": "pos", "No": "neg"})
        self.assertEqual(measure.CONFIG.margin, 0.25)

        def lane(name: str, correct: int) -> list[dict]:
            return [
                {"lane": name, "gold": "pos", "answer": "Yes" if i < correct else "No"}
                for i in range(12)
            ]

        at_bar = measure.evaluate_rows(lane("registered", 8) + lane("null", 5))
        self.assertTrue(at_bar["quality_check_2_pass"])  # 5/12 is chance ± one item
        self.assertIs(at_bar["criterion_1_pass"], True)
        below = measure.evaluate_rows(lane("registered", 7) + lane("null", 5))
        self.assertIs(below["criterion_1_pass"], False)
        # every item is in the denominator: two empty answers are not correct
        empty = lane("registered", 10)
        for row in empty[10:]:
            row["answer"] = ""
        two_empty = measure.evaluate_rows(empty + lane("null", 6))
        self.assertEqual(
            (two_empty["quality_check_1_empty"], two_empty[measure.KEPT_KEY]),
            (2, 10 / 12),
        )

    def test_a_counting_area_keeps_its_kind(self) -> None:
        """The kind questions decide the kind (`KIND_QUESTIONS`, the `--kind`
        help and the refusal; docs/notes/2026-10-26-kind-choice.md). A counting
        area stamped as a computation keeps that kind in its head."""
        quiet(scaffold.stamp_area, self.root, "count-docs", "low", kind="compute")
        proto = next(self.root.glob("experiments/*-count-docs/PROTOCOL-*.md"))
        self.assertEqual(protocol_block.head(proto.read_text()).kind, "compute")

    def _compute_area_with_work(self) -> tuple[Path, Path, str]:
        """(area, protocol, its id): `foo-bar` stamped as a computation at
        low cost after an explore file, its Question written."""

        quiet(scaffold.main, ["exp", "foo-bar", "--explore", "--repo", str(self.root)])
        quiet(scaffold.stamp_area, self.root, "foo-bar", "low", kind="compute")
        area = self.area()
        proto = area / "PROTOCOL-foo-bar.md"
        text = proto.read_text(encoding="utf-8")
        label = next(
            f.label
            for f in protocol_check.fields(text)
            if f.name.startswith("question")
        )
        proto.write_text(
            protocol_edit.fill(text, label, "how well does a forest predict K?"),
            encoding="utf-8",
        )
        pid = protocol_block.head(text).id
        assert pid is not None
        return area, proto, pid

    def test_a_kind_changed_before_the_run_keeps_the_work(self) -> None:
        """Removing the area and stamping it anew would take the explore
        file moved into the area with it and leave the computation's test
        under tests/ beside a fit script. `--change-kind` keeps the explore file and the written Question,
        keeps the id, and stamps the fit's scripts and test whole."""
        area, proto, pid = self._compute_area_with_work()
        explore = area / "explore" / "foo-bar.py"
        self.assertTrue(explore.is_file())
        kept = explore.read_text(encoding="utf-8")
        rc = quiet(
            scaffold.main,
            [
                "exp",
                "foo-bar",
                "--kind",
                "fit",
                "--change-kind",
                "--repo",
                str(self.root),
            ],
        )
        self.assertEqual(rc, 0)
        self.assertEqual(explore.read_text(encoding="utf-8"), kept)
        text = proto.read_text(encoding="utf-8")
        head = protocol_block.head(text)
        self.assertEqual((head.kind, head.id, head.repeat_cost), ("fit", pid, "low"))
        self.assertIn("how well does a forest predict K?", text)
        nn = area.name.split("-")[0]
        fit = scaffold.script_stamps(
            self.root,
            area,
            nn,
            "foo-bar",
            standard_contract.skeleton("low", "fit", False),
            False,
        )
        for path, stamped in fit.items():
            self.assertEqual(path.read_text(encoding="utf-8"), stamped, path)
        (test,) = (self.root / "tests").glob("test_*foo_bar*.py")
        self.assertNotIn("COUNT_FIELD", test.read_text(encoding="utf-8"))
        compute = scaffold.script_stamps(
            self.root,
            area,
            nn,
            "foo-bar",
            standard_contract.skeleton("low", "compute", False),
            False,
        )
        for gone in set(compute) - set(fit):
            self.assertFalse(gone.exists(), gone)

    def test_a_kind_change_closes_with_labkit_nexts_step_and_no_lane(self) -> None:
        """After the log lines `--change-kind` prints `labkit-next`'s step
        for the restamped area, byte for byte, and no numbered lane of its
        own: the one explainer (docs/notes/2026-11-04-one-explainer-plan.md).
        The area is named as `stamp_area`'s closing line names it, from the
        repo root."""
        area, proto, _ = self._compute_area_with_work()
        _, report = quiet(scaffold.change_kind, self.root, "foo-bar", "fit")
        expected = next_step.next_step(area, proto).render(
            str(area.relative_to(self.root))
        )
        head_line, _, rest = report.partition("\n")
        self.assertEqual(head_line, f"Kind compute -> fit in {area}")
        self.assertEqual(rest.count("labkit-next: "), 1, report)
        self.assertEqual(rest[rest.index("labkit-next: ") :], expected)
        self.assertNotRegex(report, re.compile(r"^\s*\d+\. ", re.M), msg=report)
        self.assertNotIn("Next (", report)

    def test_a_kind_change_refuses_to_lose_work_and_changes_nothing(self) -> None:
        """An edited stamp, or a run, holds the change; the area stays
        byte for byte as it was."""
        area, proto, pid = self._compute_area_with_work()
        script = area / "scripts" / "01_measure.py"
        script.write_text(script.read_text(encoding="utf-8") + "# mine\n")

        def snapshot() -> dict[Path, bytes]:
            return {
                p: p.read_bytes()
                for p in sorted(self.root.rglob("*"))
                if p.is_file() and ".git" not in p.parts
            }

        before = snapshot()
        with self.assertRaises(console.Refused) as caught:
            scaffold.change_kind(self.root, "foo-bar", "fit")
        self.assertIn(
            "01_measure.py: edited since the compute stamp", str(caught.exception)
        )
        self.assertEqual(snapshot(), before)
        run = area / "runs" / "2026-10-26T10-00-00_abcd"
        run.mkdir(parents=True)
        (run / "config.json").write_text(
            json.dumps(run_record(protocol={"id": pid, "path": proto.name})),
            encoding="utf-8",
        )
        before = snapshot()
        with self.assertRaises(console.Refused) as caught:
            scaffold.change_kind(self.root, "foo-bar", "fit")
        self.assertIn("has measured", str(caught.exception))
        self.assertIn("a new registration", str(caught.exception))
        self.assertEqual(snapshot(), before)

    def _git(self, *args: str) -> None:
        git(self.root, *args)

    def _stamped_by_an_earlier_labkit(
        self,
        kind: str,
        tmpl: str,
        old: str,
        new: str,
        meanwhile: Callable[[Path], None] | None = None,
    ) -> Path:
        """`foo-bar` stamped as KIND at low cost by an earlier labkit — the
        template TMPL then read OLD where it reads NEW now — and committed
        under that labkit's pin; then MEANWHILE (given the area: the work
        done under that pin, nothing by default); then the pin raised and
        committed. Returns the area."""
        real = scaffold.template

        def earlier(name: str) -> str:
            text = real(name)
            if name != tmpl:
                return text
            self.assertEqual(text.count(new), 1, new)
            return text.replace(new, old)

        with mock.patch.object(scaffold, "template", earlier):
            quiet(scaffold.stamp_area, self.root, "foo-bar", "low", kind=kind)
        self._git("init", "-q")
        self._git("add", "-A")
        self._git("commit", "-qm", "stamp under the earlier pin")
        if meanwhile is not None:
            meanwhile(self.area())
        req = self.root / "requirements.txt"
        raised = re.sub(r"labkit\.git@\S+", "labkit.git@v99.0.0", req.read_text())
        self.assertNotEqual(raised, req.read_text())
        req.write_text(raised, encoding="utf-8")
        self._git("commit", "-qam", "raise the pin")
        return self.area()

    def test_a_template_upgrade_is_no_edit_of_the_stamp(self) -> None:
        """ "Edited since the stamp" is not judged against the INSTALLED
        labkit's templates alone, or after a pin raise an unedited stamp
        would read as the user's edit. Unchanged since the commit that added
        it, under another pin, it is the earlier labkit's stamp: replaced,
        the commit named. The
        twin: an edit since that commit still holds."""
        measure = dict(
            (dest, tmpl) for tmpl, dest in standard_contract.COMPUTE.scripts
        )["01_measure.py"]
        area = self._stamped_by_an_earlier_labkit(
            "compute",
            measure,
            "#!/usr/bin/env python3\n# an earlier labkit's line\n",
            "#!/usr/bin/env python3\n",
        )
        script = area / "scripts" / "01_measure.py"
        script.write_text(script.read_text(encoding="utf-8") + "# mine\n")
        with self.assertRaises(console.Refused) as caught:
            scaffold.change_kind(self.root, "foo-bar", "fit")
        self.assertIn(
            "01_measure.py: edited since the compute stamp", str(caught.exception)
        )
        self._git("checkout", "--", str(script))
        _, report = scaffold.change_kind(self.root, "foo-bar", "fit")
        self.assertRegex(
            report, r"replaced\s+\S*01_measure\.py \(the stamp of an earlier pin, "
        )
        self.assertEqual(
            protocol_block.head(
                (area / "PROTOCOL-foo-bar.md").read_text(encoding="utf-8")
            ).kind,
            "fit",
        )

    def test_a_template_upgrade_is_no_edit_of_the_promise_block(self) -> None:
        """The promise block, as the stamp files: the earlier labkit's block
        unchanged since its commit is replaced; written since, it holds."""
        area = self._stamped_by_an_earlier_labkit(
            "fit",
            scaffold.PROTOCOL_TEMPLATE.name,
            # a live line of the block: criterion-1's constants are only
            # offered, commented out, and no promise
            'key = "quality_check_1_passed"',
            'key = "quality_check_1_pass"',
        )
        proto = area / "PROTOCOL-foo-bar.md"
        committed = proto.read_text(encoding="utf-8")
        proto.write_text(
            committed.replace("quality_check_1_passed", "quality_check_1_held")
        )
        with self.assertRaises(console.Refused) as caught:
            scaffold.change_kind(self.root, "foo-bar", "compute")
        self.assertIn("the promise block differs", str(caught.exception))
        proto.write_text(committed, encoding="utf-8")
        _, report = scaffold.change_kind(self.root, "foo-bar", "compute")
        self.assertIn("the promise block of an earlier pin", report)

    def _measure_template(self) -> str:
        return dict((dest, tmpl) for tmpl, dest in standard_contract.COMPUTE.scripts)[
            "01_measure.py"
        ]

    def test_an_edit_is_no_earlier_stamp_after_a_rename_a_re_add_or_a_shallow_clone(
        self,
    ) -> None:
        """The stamp is the file's first addition, followed through renames;
        a delete and re-add with one's own text, or a shallow clone's only
        commit, is no evidence, so `--change-kind` never replaces an edit as
        the earlier labkit's stamp. The twin: a rename
        without an edit is still the earlier stamp."""
        old = "#!/usr/bin/env python3\n# an earlier labkit's line\n"
        new = "#!/usr/bin/env python3\n"

        def stamped(meanwhile: Callable[[Path], None]) -> Path:
            return self._stamped_by_an_earlier_labkit(
                "compute", self._measure_template(), old, new, meanwhile
            )

        def held(root: Path) -> None:
            with self.assertRaises(console.Refused) as caught:
                scaffold.change_kind(root, "foo-bar", "fit")
            self.assertIn(
                "01_measure.py: edited since the compute stamp", str(caught.exception)
            )

        def edit(area: Path) -> None:
            script = area / "scripts" / "01_measure.py"
            script.write_text(script.read_text(encoding="utf-8") + "# mine\n")
            self._git("commit", "-qam", "my edit")

        def renumber(area: Path) -> None:
            self._git("mv", str(area), str(area.with_name("02-foo-bar")))
            self._git("commit", "-qm", "renumber")

        def re_add(area: Path) -> None:
            script = area / "scripts" / "01_measure.py"
            mine = script.read_text(encoding="utf-8") + "# mine\n"
            self._git("rm", "-q", str(script))
            self._git("commit", "-qm", "drop")
            script.write_text(mine, encoding="utf-8")
            self._git("add", str(script))
            self._git("commit", "-qm", "mine")

        def edit_then_renumber(area: Path) -> None:
            edit(area)
            renumber(area)

        with self.subTest("renamed after an edit"):
            stamped(edit_then_renumber)
            held(self.root)
        with self.subTest("deleted and added again"):
            self.setUp()
            stamped(re_add)
            held(self.root)
        with self.subTest("a shallow clone"):
            self.setUp()
            clone = self.root.with_name("clone")

            def shallow(area: Path) -> None:
                edit(area)
                self._git(
                    "clone", "-q", "--depth", "1", f"file://{self.root}", str(clone)
                )

            stamped(shallow)
            req = clone / "requirements.txt"  # the pin raised in the clone, too
            req.write_text(
                (self.root / "requirements.txt").read_text(), encoding="utf-8"
            )
            held(clone)
        with self.subTest("renamed without an edit: the earlier stamp"):
            self.setUp()
            stamped(renumber)
            _, report = scaffold.change_kind(self.root, "foo-bar", "fit")
            self.assertRegex(
                report, r"replaced\s+\S*01_measure\.py \(the stamp of an earlier pin, "
            )

    def test_an_uncommitted_stamp_file_is_named_as_such(self) -> None:
        """A stamp file git never saw differs from today's stamp: no evidence
        whose text it is, and the refusal says that instead of "edited". The
        twin: committed, an edit is named an edit (above)."""
        area, _, _ = self._compute_area_with_work()
        self._git("init", "-q")
        script = area / "scripts" / "01_measure.py"
        script.write_text(script.read_text(encoding="utf-8") + "# mine\n")
        with self.assertRaises(console.Refused) as caught:
            scaffold.change_kind(self.root, "foo-bar", "fit")
        self.assertIn(
            "01_measure.py: differs from the compute stamp and was never committed",
            str(caught.exception),
        )

    def test_an_edit_committed_with_the_stamp_still_holds(self) -> None:
        """Without a pin raise this labkit's templates are the ones the area
        was stamped from: a difference committed with the stamp is an edit
        and holds — also when a lock file appears later, which
        names no other labkit than the pin it had."""
        area, _, _ = self._compute_area_with_work()
        script = area / "scripts" / "01_measure.py"
        script.write_text(script.read_text(encoding="utf-8") + "# mine\n")
        self._git("init", "-q")
        self._git("add", "-A")
        self._git("commit", "-qm", "stamp with an edit")
        for step in ("stamped", "commented", "locked"):
            if step == "commented":  # a note beside the pin pins no other labkit
                req = self.root / "requirements.txt"
                req.write_text(
                    re.sub(
                        r"(labkit\.git@\S+)", r"\1  # the lab's pin", req.read_text()
                    ),
                    encoding="utf-8",
                )
                self._git("commit", "-qam", "note the pin")
            if step == "locked":
                (self.root / "requirements.lock").write_text(
                    "labkit @ git+https://github.com/kmax-tech/labkit.git@0123abc\n",
                    encoding="utf-8",
                )
                self._git("add", "requirements.lock")
                self._git("commit", "-qm", "lock")
            with self.subTest(step=step), self.assertRaises(console.Refused) as caught:
                scaffold.change_kind(self.root, "foo-bar", "fit")
            self.assertIn(
                "01_measure.py: edited since the compute stamp", str(caught.exception)
            )

    def test_report_file_is_registered_in_the_head_and_survives_change_kind(
        self,
    ) -> None:
        """`--report-file PATH` writes `report = "PATH"` into the stamped
        head — the file that owes the protocol's result. With a model the line stays in [protocol];
        `--change-kind` keeps it; a path the head refuses is refused at the
        stamp, and a promotion takes none."""
        quiet(
            scaffold.stamp_area,
            self.root,
            "foo-bar",
            "low",
            kind="compute",
            report_file="./REPORT.md",
        )
        proto = self.area() / "PROTOCOL-foo-bar.md"
        text = proto.read_text(encoding="utf-8")
        self.assertEqual(protocol_block.head(text).report, "REPORT.md")
        self.assertIn('preflight_audit = ""\nreport = "REPORT.md"\n', text)
        quiet(scaffold.change_kind, self.root, "foo-bar", "fit")
        self.assertEqual(
            protocol_block.head(proto.read_text(encoding="utf-8")).report, "REPORT.md"
        )
        quiet(
            scaffold.stamp_area,
            self.root,
            "judged",
            "low",
            kind="apply",
            model="haiku",
            report_file="notes/report.md",
        )
        (judged,) = (self.root / "experiments").glob("*-judged")
        text = (judged / "PROTOCOL-judged.md").read_text(encoding="utf-8")
        self.assertEqual(protocol_block.head(text).report, "notes/report.md")
        self.assertIsNotNone(protocol_block.model(text))
        for bad, fragment in (
            ("../REPORT.md", "inside the repository"),
            ("experiments/PROTOCOL-x.md", "a protocol is no report"),
        ):
            with self.subTest(bad=bad), self.assertRaises(console.Refused) as caught:
                scaffold.stamp_area(self.root, "other", kind="compute", report_file=bad)
            self.assertIn(fragment, caught.exception.why)
            self.assertEqual(list((self.root / "experiments").glob("*-other")), [])
        with self.assertRaises(console.Refused) as caught:
            scaffold.stamp_area(self.root, "foo-bar", report=True, report_file="R.md")
        self.assertIn(
            "--report-file names the report at the area's stamp", caught.exception.why
        )
        self.assertEqual(
            protocol_block.head(proto.read_text(encoding="utf-8")).report, "REPORT.md"
        )

    def test_a_reference_is_stamped_into_the_head_and_refused_on_a_bar(self) -> None:
        """`--reference VALUE[±TOL]` stamps a computation's `[reference]`
        table — the stated value the task asks the kept number (`--kept`) to
        match; with a report file the `report` line stays in
        [protocol]; a fit or an apply is refused naming [C] with nothing
        written, `--change-kind` to one is held by the written table, and
        `--relation` without `--reference` is an argument error."""
        ref = scaffold.parse_reference_flag("0.62±0.01", None, "the task")
        self.assertEqual(
            ref,
            protocol_block.Reference(0.62, 0.01, False, "within", "the task"),
        )
        self.assertEqual(
            scaffold.parse_reference_flag("0.2", "at_least", None).relation,
            "at_least",
        )
        self.assertEqual(
            scaffold.parse_reference_flag("3+-0.5", None, None).tolerance, 0.5
        )
        for spec, relation, said in (
            # a key in the value is refused: the key compared is the [kept] one
            ("lines_mean=0.62±0.01", None, "the key compared is the kept number's"),
            ("abc", None, "are numbers"),
            ("0.2", None, "names no tolerance"),
            ("0.2±0.1", "at_least", "takes no tolerance"),
            ("0.2±-0.1", None, "finite number >= 0"),
        ):
            with self.subTest(spec=spec), self.assertRaises(console.Refused) as caught:
                scaffold.parse_reference_flag(spec, relation, None)
            self.assertIn(said, caught.exception.why)
        argv = ["exp", "foo-bar", "--repo", str(self.root), "--repeat-cost", "low"]
        self.assertEqual(
            quiet(
                scaffold.main,
                [
                    *argv,
                    "--kind",
                    "compute",
                    "--kept",
                    "lines_mean",
                    "--unit",
                    "lines",
                    "--reference",
                    "0.62±0.01",
                    "--reference-source",
                    "the task",
                ],
            ),
            0,
        )
        proto = self.area() / "PROTOCOL-foo-bar.md"
        text = proto.read_text(encoding="utf-8")
        self.assertEqual(protocol_block.reference(text), ref)
        self.assertEqual(protocol_block.kept_key(text), "lines_mean")
        self.assertIn(
            'preflight_audit = ""\n\n[kept]\nkey = "lines_mean"\nunit = "lines"\n\n'
            '[reference]\nvalue = 0.62\ntolerance = 0.01\nrelation = "within"\n'
            'source = "the task"\n',
            text,
        )
        self.assertEqual(
            [
                m
                for m in protocol_check.check_fields(text).missing_must
                if "reference" in m
            ],
            [],
        )
        quiet(
            scaffold.stamp_area,
            self.root,
            "other",
            "low",
            kind="compute",
            reference=ref,
            report_file="REPORT.md",
        )
        (other,) = (self.root / "experiments").glob("*-other")
        text = (other / "PROTOCOL-other.md").read_text(encoding="utf-8")
        self.assertEqual(protocol_block.head(text).report, "REPORT.md")
        self.assertEqual(protocol_block.reference(text), ref)
        for kind in ("fit", "apply"):
            with self.subTest(kind=kind), self.assertRaises(console.Refused) as caught:
                scaffold.stamp_area(
                    self.root, "fitted", "low", kind=kind, reference=ref
                )
            self.assertIn("in a criterion", caught.exception.why)
            self.assertEqual(list((self.root / "experiments").glob("*-fitted")), [])
        with self.assertRaises(console.Refused) as caught:
            quiet(scaffold.change_kind, self.root, "foo-bar", "fit")
        self.assertIn("[reference] is written", caught.exception.why)
        self.assertEqual(
            protocol_block.reference(proto.read_text(encoding="utf-8")), ref
        )
        err = io.StringIO()
        with contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as exited:
            quiet(scaffold.main, [*argv, "--kind", "compute", "--relation", "at_least"])
        self.assertEqual(exited.exception.code, 2)
        self.assertIn("go with --reference", err.getvalue())

    def test_the_kept_number_is_stamped_at_every_kind(
        self,
    ) -> None:
        """Every head carries `[kept]`: `--kept KEY --unit UNIT` stamp it
        filled at every kind; without them a computation's stands as
        placeholders the checks name unfilled, a fit's or an apply's as its
        skeleton's score (`score`, with a model `accuracy`, unit "1"); a key
        of two words is refused before anything is written."""
        argv = ["exp", "hrv", "--repo", str(self.root), "--repeat-cost", "low"]
        self.assertEqual(
            quiet(
                scaffold.main,
                [*argv, "--kind", "compute", "--kept", "HRV_MeanNN", "--unit", "ms"],
            ),
            0,
        )
        (area,) = (self.root / "experiments").glob("*-hrv")
        text = (area / "PROTOCOL-hrv.md").read_text(encoding="utf-8")
        self.assertEqual(
            protocol_block.kept(text), protocol_block.Kept("HRV_MeanNN", "ms")
        )
        head = protocol_block.head(text)
        self.assertEqual(protocol_check.kept_gaps(text, head), [])
        # the twin: no flags, both placeholders, named unfilled
        quiet(scaffold.stamp_area, self.root, "open", "low", kind="compute")
        (open_area,) = (self.root / "experiments").glob("*-open")
        open_text = (open_area / "PROTOCOL-open.md").read_text(encoding="utf-8")
        self.assertEqual(
            protocol_block.kept(open_text), protocol_block.Kept(None, None)
        )
        missing = protocol_check.check_fields(open_text).missing_must
        self.assertIn("[kept] key", missing)
        self.assertIn("[kept] unit", missing)
        for name, kind, model, key in (
            ("fit-plain", "fit", False, "score"),
            ("apply-plain", "apply", False, "score"),
            ("apply-model", "apply", "haiku", "accuracy"),
        ):
            with self.subTest(kind=kind, model=model):
                stamped_area, _ = quiet(
                    scaffold.stamp_area, self.root, name, "low", kind=kind, model=model
                )
                stamped = (stamped_area / f"PROTOCOL-{name}.md").read_text(
                    encoding="utf-8"
                )
                self.assertEqual(
                    protocol_block.kept(stamped), protocol_block.Kept(key, "1")
                )
        asked, _ = quiet(
            scaffold.stamp_area,
            self.root,
            "fit-named",
            "low",
            kind="fit",
            kept=protocol_block.Kept("val_auc", "1"),
        )
        self.assertEqual(
            protocol_block.kept(
                (asked / "PROTOCOL-fit-named.md").read_text(encoding="utf-8")
            ),
            protocol_block.Kept("val_auc", "1"),
        )
        with self.assertRaises(console.Refused) as caught:
            scaffold.parse_kept_flags("two words", "ms")
        self.assertIn("one word", caught.exception.why)
        self.assertEqual(
            scaffold.parse_kept_flags("n", None), protocol_block.Kept("n", None)
        )
        self.assertIsNone(scaffold.parse_kept_flags(None, None))

    def test_explore_refuses_the_flags_of_an_area_stamp(self) -> None:
        """`--explore` beside `--kind`, `--repeat-cost`, `--model` or
        `--report` would drop them, and the person believe them stamped:
        each is refused with nothing written; the twin, `--explore` alone,
        stamps (below)."""
        argv = ["exp", "foo-bar", "--repo", str(self.root), "--explore"]
        explore = self.root / "experiments" / "explore" / "foo-bar.py"
        for extra in (
            ["--kind", "fit"],
            ["--repeat-cost", "low"],
            ["--model"],
            ["--report"],
            ["--report-file", "REPORT.md"],
            ["--reference", "1±0.1"],
            ["--kept", "n"],
            ["--unit", "ms"],
        ):
            with self.subTest(extra=extra):
                err = io.StringIO()
                with (
                    contextlib.redirect_stderr(err),
                    self.assertRaises(SystemExit) as caught,
                ):
                    quiet(scaffold.main, [*argv, *extra])
                self.assertEqual(caught.exception.code, 2)
                self.assertIn("--explore stamps only", err.getvalue())
                self.assertFalse(explore.exists())

    def test_change_kind_with_explore_is_refused_before_anything_is_written(
        self,
    ) -> None:
        """`--explore` with `--change-kind` is refused with nothing written,
        never the explore file stamped with exit 0; the twin, `--explore`
        alone, stamps."""
        argv = ["exp", "foo-bar", "--repo", str(self.root)]
        explore = self.root / "experiments" / "explore" / "foo-bar.py"
        err = io.StringIO()
        with contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as caught:
            quiet(scaffold.main, [*argv, "--explore", "--change-kind", "--kind", "fit"])
        self.assertEqual(caught.exception.code, 2)
        self.assertIn("--change-kind takes only --kind", err.getvalue())
        self.assertFalse(explore.exists())
        self.assertEqual(quiet(scaffold.main, [*argv, "--explore"]), 0)
        self.assertTrue(explore.is_file())

    def _dying_midway(self, part: str):  # noqa: ANN202 — a patch context
        """`Path.write_text` that truncates a file whose name holds PART,
        writes half of the text and fails as a full disk does — the write
        of an existing file dying midway."""
        real = Path.write_text

        def write_text(path: Path, data: str, *a, **kw) -> int:  # noqa: ANN002, ANN003
            if part in path.name:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(data[: len(data) // 2])
                raise OSError(28, "No space left on device (simulated)")
            return real(path, data, *a, **kw)

        return mock.patch.object(Path, "write_text", write_text)

    def _rewrites(self) -> dict[str, tuple[Path, Callable[[], object]]]:
        """{flag: (protocol, the call rewriting it)} — `--report` on a high
        area `other`, `--change-kind` on the computation `foo-bar`."""
        _, proto, _ = self._compute_area_with_work()
        quiet(scaffold.stamp_area, self.root, "other", "high", kind="fit")
        (high,) = (self.root / "experiments").glob("*-other")
        # the full form carries the † fields from the stamp; `--report`
        # serves an area stamped without them: drop them
        stripped = high / "PROTOCOL-other.md"
        stripped.write_text(
            re.sub(
                r"(?m)^- \*\*[^*\n]*†:\*\*.*\n",
                "",
                stripped.read_text(encoding="utf-8"),
            ),
            encoding="utf-8",
        )
        return {
            "--report": (
                high / "PROTOCOL-other.md",
                lambda: scaffold.stamp_area(self.root, "other", report=True),
            ),
            "--change-kind": (
                proto,
                lambda: scaffold.change_kind(self.root, "foo-bar", "fit"),
            ),
        }

    def test_a_write_that_dies_midway_leaves_the_protocol_whole(self) -> None:
        """`--report` and `--change-kind` write the protocol through
        `files.write_atomic`, which keeps the old file's mode: a write that
        dies midway leaves it as it was, never truncated."""
        for flag, (protocol, call) in self._rewrites().items():
            with self.subTest(flag=flag):
                before = protocol.read_text(encoding="utf-8")
                with self._dying_midway("PROTOCOL-"), self.assertRaises(OSError):
                    quiet(call)
                self.assertEqual(protocol.read_text(encoding="utf-8"), before)

    def test_the_twin_a_whole_rewrite_leaves_no_staging_file(self) -> None:
        for flag, (protocol, call) in self._rewrites().items():
            with self.subTest(flag=flag):
                before = protocol.read_text(encoding="utf-8")
                quiet(call)
                self.assertNotEqual(protocol.read_text(encoding="utf-8"), before)
                self.assertEqual(
                    [p for p in protocol.parent.rglob(".*") if ".tmp" in p.name], []
                )

    def test_a_kind_change_that_dies_midway_leaves_the_script_whole(self) -> None:
        """The stamp files `--change-kind` replaces go through
        `files.write_atomic` too: the script it was writing stays as it was."""
        area, _, _ = self._compute_area_with_work()
        script = area / "scripts" / "01_measure.py"
        before = script.read_text(encoding="utf-8")
        with self._dying_midway("01_measure"), self.assertRaises(OSError):
            quiet(scaffold.change_kind, self.root, "foo-bar", "fit")
        self.assertEqual(script.read_text(encoding="utf-8"), before)

    def test_a_kind_change_that_fails_at_the_protocol_changes_nothing(self) -> None:
        """Every file is staged first (`files.write_all`): a protocol write
        that dies leaves no scripts of the new kind beside the old protocol,
        the area stays as it was, and the change runs again, not refused as
        "edited since the stamp"."""
        area, _, _ = self._compute_area_with_work()

        def snapshot() -> dict[str, str]:
            return {
                str(p.relative_to(area)): p.read_text(encoding="utf-8")
                for p in sorted(area.rglob("*"))
                if p.is_file()
            }

        before = snapshot()
        with self._dying_midway("PROTOCOL-"), self.assertRaises(OSError):
            quiet(scaffold.change_kind, self.root, "foo-bar", "fit")
        self.assertEqual(snapshot(), before)
        quiet(scaffold.change_kind, self.root, "foo-bar", "fit")
        self.assertNotEqual(snapshot(), before)

    def test_the_kind_refusal_asks_the_questions(self) -> None:
        """Without `--kind` the refusal prints the same questions as the
        help, training first."""
        with self.assertRaises(console.Refused) as caught:
            scaffold.asked_kind(None)
        self.assertIn(scaffold.KIND_QUESTIONS, str(caught.exception))

    def test_init_exp_from_inside_the_area_finds_the_lab(self) -> None:
        """Run from an area directory, labkit-init finds the lab above, as
        git finds its repo, and never calls the area "not a lab repo"."""
        import os

        quiet(scaffold.stamp_area, self.root, "foo-bar", kind="fit")
        area = self.area()
        self.assertEqual(scaffold.lab_root(area / "scripts"), self.root.resolve())
        cwd = os.getcwd()
        try:
            os.chdir(area)
            self.assertEqual(quiet(scaffold.main, ["exp", "foo-bar", "--report"]), 0)
        finally:
            os.chdir(cwd)
        proto = (area / "PROTOCOL-foo-bar.md").read_text(encoding="utf-8")
        self.assertIn("Deviations after freeze", proto)  # the report fields arrived
        outside = Path(self.tmp.name) / "elsewhere"
        outside.mkdir()
        self.assertIsNone(scaffold.lab_root(outside))  # repo.lab_root: none above

    def test_a_freshly_stamped_head_cannot_be_frozen_as_stamped(self) -> None:
        """The stamp's promise sentences are `<…>`; setting frozen = true
        without writing them is a must gap, not a registration."""
        from labkit.formats import protocol_check

        quiet(scaffold.stamp_area, self.root, "foo-bar", model="haiku", kind="apply")
        text = (self.area() / "PROTOCOL-foo-bar.md").read_text(encoding="utf-8")
        frozen = text.replace("frozen = false", "frozen = true", 1)
        gaps = protocol_check.check_fields(frozen).missing_must
        self.assertTrue(
            any(
                "quality-check-1, quality-check-2 still carries the stamp's" in g
                for g in gaps
            ),
            gaps,
        )

    def test_the_stamped_measure_refuses_rows_of_another_prompt(self) -> None:
        """Resume by id alone would keep the old prompt's answers under a
        new one: the stamped measure() hands its
        instrument to the Store: rows of another prompt stop it before any
        call; rows of its own resume."""
        import importlib.util
        import sys
        from unittest import mock

        from labkit.run import batch

        import models_fixture

        models_fixture.serve(
            self, (self.root / "models.toml").read_text(encoding="utf-8")
        )
        quiet(scaffold.stamp_area, self.root, "foo-bar", model="haiku", kind="apply")
        path = self.area() / "scripts" / "01_measure.py"
        spec = importlib.util.spec_from_file_location("stamped_measure_2", path)
        assert spec is not None and spec.loader is not None
        measure = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = measure
        self.addCleanup(sys.modules.pop, spec.name, None)
        spec.loader.exec_module(measure)
        out = Path(self.tmp.name) / "rows.jsonl"
        old = {**measure.instrument(measure.CONFIG), "prompt_sha": "000000000000"}
        with batch.Store(out, instrument=old) as store:
            store.append({"id": "registered:a", "answer": "Yes"})
        jobs = [
            {"id": f"registered:{x}", "lane": "registered", "text": x} for x in "ab"
        ]
        with mock.patch.object(measure.lanes.llm, "complete_many") as calls:
            with self.assertRaises(batch.InstrumentError):
                quiet(measure.measure, measure.CONFIG, jobs, out)
            calls.assert_not_called()
        out.unlink()
        own = measure.instrument(measure.CONFIG)
        with batch.Store(out, instrument=own) as store:
            store.append({"id": "registered:a", "answer": "Yes"})
        with mock.patch.object(
            measure.lanes.llm, "complete_many", return_value=["No"]
        ) as calls:
            quiet(measure.measure, measure.CONFIG, jobs, out)
        self.assertEqual(calls.call_count, 1)  # only registered:b was asked

    def test_the_probe_names_the_area_test_file_and_its_case_list(self) -> None:
        """The stamped probe names the area's test file, never the
        placeholder `tests/test_<NN>_<name>.py`, and the case list the test
        holds."""
        quiet(scaffold.stamp_area, self.root, "foo-bar", model="haiku", kind="apply")
        script = (self.area() / "scripts" / "01_measure.py").read_text(encoding="utf-8")
        # the area names its test; `lanes` prints "paste into <it> PROBE_CASES"
        self.assertIn('probe_cases_in="tests/test_01_foo_bar.py"', script)
        self.assertNotIn("<NN>", script)
        self.assertTrue((self.root / "tests" / "test_01_foo_bar.py").is_file())

    def test_every_stamped_placeholder_is_one_line(self) -> None:
        stamps = (
            ("full", {}),
            ("quick", {"repeat_cost": "low"}),
            ("judge", {"repeat_cost": "low", "model": "haiku"}),
        )
        for name, kw in stamps:
            quiet(scaffold.stamp_area, self.root, name, **kw, kind="fit")
        for proto in (self.root / "experiments").glob("*/PROTOCOL-*.md"):
            text = proto.read_text(encoding="utf-8")
            fence = False
            for line in text.splitlines():
                if line.startswith("```"):
                    fence = not fence
                    continue
                bare = re.sub(
                    r"`[^`]*`", "", line
                )  # `<name>` in a code span is no placeholder
                if fence or "<!--" in line or "<" not in bare:
                    continue
                line = bare
                self.assertTrue(
                    line.rstrip().endswith(">"),
                    f"{proto.name}: a placeholder runs past its line: {line!r}",
                )
            self.assertNotRegex(
                text,
                r"[^\n]\n## ",
                f"{proto.name}: a heading without a blank line before it",
            )

    def test_the_lab_requirements_carry_pytest(self) -> None:
        req = (self.root / "requirements.txt").read_text(encoding="utf-8")
        self.assertRegex(req, r"(?m)^pytest$")

    def test_minutes_without_a_model_stamps_the_estimator_skeleton(self) -> None:
        """Without `--model` at high repeat cost the instrument is
        an estimator: no prompt, no parser, a permuted-label null lane, the
        promise constants in its words, and the model-shaped fields answered."""
        from labkit.formats import promises, protocol_check

        quiet(scaffold.stamp_area, self.root, "foo-bar", repeat_cost="high", kind="fit")
        area = self.area()
        script = (area / "scripts" / "01_measure.py").read_text(encoding="utf-8")
        self.assertIn("def make_estimator", script)
        self.assertNotIn("PROMPT", script)
        test = (self.root / "tests" / "test_01_foo_bar.py").read_text(encoding="utf-8")
        self.assertIn("measure_01_foo_bar", test)
        self.assertIn("chance_of", test)
        proto = (area / "PROTOCOL-foo-bar.md").read_text(encoding="utf-8")
        self.assertIn("**Model / tool:** n/a — no model call", proto)
        model_line = next(ln for ln in proto.splitlines() if "**Model / tool:**" in ln)
        self.assertNotIn("<", model_line)  # an n/a with a `<…>` tail read as filled
        # not owed without a model, so not stamped at all: an "n/a" would
        # answer a field nobody asks for
        self.assertNotIn("**Prompt (verbatim, per variant):**", proto)
        self.assertNotIn("```text", proto)  # no prompt example block
        self.assertNotIn("**Parser cases harvested:**", proto)  # no model text to parse
        self.assertFalse(protocol_check.model_named(proto))
        block = promises.parse_block(proto)
        assert block is not None
        consts = promises.all_constants(block)
        # criterion-1 and its margin are offered, commented out
        self.assertEqual(consts, {"max_empty": 0, "null_band": 0.1})
        self.assertIn("# constants = { margin = 0.25 }", proto)
        self.assertNotIn("null_band_items", proto)
        self.assertIn("the mean of the permuted-label refits", proto)
        # protocol-check reads the stamp as a clean pilot with placeholders only
        self.assertEqual(
            protocol_cuts.estimator_placeholders.__name__, "estimator_placeholders"
        )

    def test_the_stamped_estimator_formula_holds_the_contract(self) -> None:
        """The stamped `evaluate_rows` runs without any estimator library:
        perfect against chance fires [criterion-1] exactly at the bar (fractions), a
        lane without gold is refused, the test lane is counted, never scored."""
        import importlib.util
        import sys
        from dataclasses import replace

        quiet(scaffold.stamp_area, self.root, "foo-bar", repeat_cost="high", kind="fit")
        take_criterion_offer(self.area())
        path = self.area() / "scripts" / "01_measure.py"
        spec = importlib.util.spec_from_file_location("stamped_estimator", path)
        assert spec is not None and spec.loader is not None
        measure = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = measure
        self.addCleanup(sys.modules.pop, spec.name, None)
        spec.loader.exec_module(measure)
        self.assertEqual(
            (measure.CONFIG.margin, measure.CONFIG.max_empty, measure.CONFIG.null_band),
            (0.25, 0, 0.1),
        )

        def lane(name: str, correct: int, gold_none: bool = False) -> list[dict]:
            golds = ["pos"] * 6 + ["neg"] * 6
            return [
                {
                    "id": f"{name}:{i}",
                    "lane": name,
                    "item": str(i),
                    "fold": 0,
                    "pred": g if i < correct else ("neg" if g == "pos" else "pos"),
                    "gold": None if gold_none and i == 0 else g,
                }
                for i, g in enumerate(golds)
            ]

        test_rows = [
            {
                "id": "test:a",
                "lane": "test",
                "item": "a",
                "fold": None,
                "pred": "pos",
                "gold": None,
            }
        ]
        m = measure.evaluate_rows(lane("registered", 12) + lane("null", 6) + test_rows)
        self.assertEqual(
            (
                m["criterion_1_pass"],
                m["quality_check_2_pass"],
                m["n_test"],
                m["quality_check_2_target"],
            ),
            (True, True, 1, 0.5),
        )
        # the scored items per gold; the test lane's item has none and is no class
        self.assertEqual(m["scored_class_counts"], {"neg": 6, "pos": 6})
        regression = replace(measure.CONFIG, score="r2")
        numeric = [
            {**r, "pred": 1.0, "gold": float(i % 3)}
            for i, r in enumerate(lane("registered", 12) + lane("null", 6))
        ]
        self.assertNotIn(
            "scored_class_counts", measure.evaluate_rows(numeric, regression)
        )
        wide = replace(measure.CONFIG, null_band=0.25)
        at_bar = measure.evaluate_rows(lane("registered", 8) + lane("null", 5), wide)
        self.assertIs(at_bar["criterion_1_pass"], True)  # 8/12 >= 5/12 + 1/4 exactly
        with self.assertRaisesRegex(ValueError, "without gold"):
            measure.evaluate_rows(
                lane("registered", 12, gold_none=True) + lane("null", 6)
            )
        with self.assertRaises(NotImplementedError):
            measure.make_estimator(0)

    def _stamped_estimator_lab(
        self, kind: str, label: str = "", *, criterion: bool = True
    ) -> tuple[Path, Path]:
        """A fresh lab with one estimator area of KIND, its directory told
        apart by LABEL, the [criterion-1] offer taken unless CRITERION is
        false: (lab root, area)."""
        root = Path(self.tmp.name) / f"estimator-{kind}{label}"
        root.mkdir()
        quiet(scaffold.stamp_lab, root, "lab")
        quiet(scaffold.stamp_area, root, "foo-bar", repeat_cost="high", kind=kind)
        (area,) = (root / "experiments").glob("[0-9]*-foo-bar")
        if criterion:
            take_criterion_offer(area)
        return root, area

    def _run_stamped_test(self, root: Path) -> subprocess.CompletedProcess[str]:
        """The lab's stamped area test under pytest, every outcome reported
        by name (`-rA`, read by `assert_passed`)."""
        return subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "-q",
                "-rA",
                "-p",
                "no:cacheprovider",
                str(root / "tests" / "test_01_foo_bar.py"),
            ],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=120,
        )

    def assert_passed(self, r: subprocess.CompletedProcess[str], *names: str) -> None:
        """R, a stamped test run with `-rA`, exited 0 and reports each test of
        NAMES as passed — named, not counted, so a test added to the template
        leaves this proof standing and a renamed one fails it."""
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        passed = set(re.findall(r"^PASSED \S+::(\w+)", r.stdout, re.M))
        self.assertEqual([n for n in names if n not in passed], [], r.stdout)

    def test_the_stamped_estimator_test_passes_as_stamped(self) -> None:
        """The area's test (`test-estimator.py.template`) runs green on the
        fresh stamp of a fit and of an apply (the seeded null, a band): the
        resolution check needs no estimator library. As stamped, the
        criterion only offered, its tests skip with the reason and the
        rest pass; with the offer taken, nothing skips."""
        for kind in ("fit", "apply"):
            with self.subTest(kind=kind, criterion=False):
                root, _ = self._stamped_estimator_lab(kind, "-offered", criterion=False)
                r = self._run_stamped_test(root)
                self.assertIn("[criterion-1] is offered, not registered", r.stdout)
                self.assert_passed(
                    r,
                    "test_the_score_has_cases_here",
                    "test_missing_predictions_withhold_the_verdict",
                    "test_criterion_1_registers_exactly_one_bar",
                )
            with self.subTest(kind=kind):
                root, _ = self._stamped_estimator_lab(kind)
                r = self._run_stamped_test(root)
                self.assertNotIn(" skipped", r.stdout)
                self.assert_passed(
                    r,
                    "test_the_score_has_cases_here",
                    "test_null_like_registered_lane_stays_silent",
                    *STAMPED_BAR_TESTS,
                )

    def test_the_stamped_estimator_test_passes_with_a_stated_bar(self) -> None:
        """An area whose [criterion-1] registers a bar the task states
        (`at_least` in place of `margin`) runs its stamped test green, at
        accuracy and at spearman, fit and apply
        (docs/notes/2026-11-02-absolute-task-bar.md)."""
        for kind in ("fit", "apply"):
            for score in ("accuracy", "spearman"):
                with self.subTest(kind=kind, score=score):
                    root, area = self._stamped_estimator_lab(kind, f"-{score}")
                    protocol = next(area.glob("PROTOCOL-*.md"))
                    text = protocol.read_text(encoding="utf-8")
                    self.assertEqual(text.count("constants = { margin = 0.25 }"), 1)
                    protocol.write_text(
                        text.replace(
                            "constants = { margin = 0.25 }",
                            "constants = { at_least = 0.9 }",
                        ),
                        encoding="utf-8",
                    )
                    script = area / "scripts" / "01_measure.py"
                    script.write_text(
                        script.read_text(encoding="utf-8").replace(
                            'SCORE = "accuracy"', f'SCORE = "{score}"'
                        ),
                        encoding="utf-8",
                    )
                    r = self._run_stamped_test(root)
                    self.assertNotIn(" skipped", r.stdout)
                    self.assert_passed(
                        r, "test_the_score_has_cases_here", *STAMPED_BAR_TESTS
                    )

    def test_the_stamped_prompt_test_passes_with_either_bar(self) -> None:
        """The prompt skeleton's area test (`test-area.py.template`) runs green
        on a fresh low stamp whose [criterion-1] registers `margin`, and on one
        that registers a bar the task states (`at_least`), the two bar tests
        among them (docs/notes/2026-11-02-absolute-task-bar.md)."""
        for constants in ("margin = 0.25", "at_least = 0.9"):
            with self.subTest(constants=constants):
                root = Path(self.tmp.name) / f"judge-{constants.split()[0]}"
                root.mkdir()
                quiet(scaffold.stamp_lab, root, "lab")
                quiet(
                    scaffold.stamp_area,
                    root,
                    "foo-bar",
                    repeat_cost="low",
                    kind="apply",
                    model="haiku",
                )
                (area,) = (root / "experiments").glob("[0-9]*-foo-bar")
                take_criterion_offer(area)
                protocol = next(area.glob("PROTOCOL-*.md"))
                text = protocol.read_text(encoding="utf-8")
                self.assertEqual(text.count("constants = { margin = 0.25 }"), 1)
                protocol.write_text(
                    text.replace(
                        "constants = { margin = 0.25 }",
                        f"constants = {{ {constants} }}",
                    ),
                    encoding="utf-8",
                )
                r = self._run_stamped_test(root)
                self.assert_passed(r, *STAMPED_BAR_TESTS)

    def test_the_stamped_estimator_test_has_spearman_cases(self) -> None:
        """An area that registers Spearman (`SCORE = "spearman"`) gets cases
        in its stamped test, at fit and at apply: the score guard passes and
        every test runs green; the twin, r2, still fails the guard."""
        for kind in ("fit", "apply"):
            with self.subTest(kind=kind):
                root, area = self._stamped_estimator_lab(kind)
                script = area / "scripts" / "01_measure.py"
                stamped = script.read_text(encoding="utf-8")
                self.assertEqual(stamped.count('SCORE = "accuracy"'), 1)
                script.write_text(
                    stamped.replace('SCORE = "accuracy"', 'SCORE = "spearman"'),
                    encoding="utf-8",
                )
                r = self._run_stamped_test(root)
                self.assertNotIn(" skipped", r.stdout)
                self.assert_passed(
                    r, "test_the_score_has_cases_here", *STAMPED_BAR_TESTS
                )
                script.write_text(
                    stamped.replace('SCORE = "accuracy"', 'SCORE = "r2"'),
                    encoding="utf-8",
                )
                r = self._run_stamped_test(root)
                self.assertEqual(r.returncode, 1, r.stdout)
                self.assertIn("FAILED", r.stdout)
                self.assertIn("test_the_score_has_cases_here", r.stdout)

    def test_the_stamped_estimator_test_serves_a_registered_null_order(
        self,
    ) -> None:
        """An apply that registers a null order (`NULL_ORDER`) and no
        permitted deviation: the stamped test's null rows name their donors
        as the run's do, so every test runs, the deviation tests only where a
        reasoned null_band is registered; the calibration rule, which only the
        seeded permuted null uses, goes
        (docs/notes/2026-11-01-registered-null-order.md). The twins: with a
        reasoned null_band beside the order it passes too; without the order
        and without the rule, the seeded null's missing rule is refused."""
        root, area = self._stamped_estimator_lab("apply")
        proto = area / "PROTOCOL-foo-bar.md"
        script = area / "scripts" / "01_measure.py"
        band = (
            "constants = { null_band_quantile = 0.99, null_permutations = 200, "
            "null_band_seed = 1 }\n"
        )
        reasoned = "constants = { null_band = 0.1 }\n"
        no_order = "NULL_ORDER: Path | None = None"
        stamped_proto = proto.read_text(encoding="utf-8")
        stamped_script = script.read_text(encoding="utf-8")
        self.assertEqual(stamped_proto.count(band), 1)
        self.assertEqual(stamped_script.count(no_order), 1)
        (area / "data" / "null_order.json").write_text("[2, 0, 1]", encoding="utf-8")
        script.write_text(
            stamped_script.replace(
                no_order, 'NULL_ORDER: Path | None = AREA / "data" / "null_order.json"'
            ),
            encoding="utf-8",
        )
        for with_band in (False, True):
            with self.subTest(band=with_band):
                proto.write_text(
                    stamped_proto.replace(band, reasoned if with_band else ""),
                    encoding="utf-8",
                )
                r = self._run_stamped_test(root)
                self.assert_passed(
                    r,
                    "test_only_a_registered_null_order_goes_without_a_deviation",
                    "test_null_beyond_its_deviation_withholds_the_verdict",
                    *STAMPED_BAR_TESTS,
                )
        script.write_text(stamped_script, encoding="utf-8")
        proto.write_text(stamped_proto.replace(band, ""), encoding="utf-8")
        r = self._run_stamped_test(root)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("computed per run", r.stdout)

    def test_the_stamped_area_test_holds_the_registered_null_band(self) -> None:
        """AGENTS.md calls the stamped promise numbers examples to set, so
        the area test asserts no example band: every registered band passes the null-band tests
        while the formula is right; the twins, a band one item narrow and a
        one-sided band, fail at the example and at another width."""
        quiet(
            scaffold.stamp_area,
            self.root,
            "foo-bar",
            repeat_cost="high",
            model="haiku",
            kind="apply",
        )
        take_criterion_offer(self.area())
        proto = self.area() / "PROTOCOL-foo-bar.md"
        script = self.area() / "scripts" / "01_measure.py"
        stamped_proto = proto.read_text(encoding="utf-8")
        stamped_script = script.read_text(encoding="utf-8")
        example = "constants = { null_band_items = 1 }"
        formula = "abs(correct - _expected_correct(rows)) <= items"
        self.assertEqual(stamped_proto.count(example), 1)
        self.assertEqual(stamped_script.count(formula), 1)

        def deviation_tests(band: int) -> subprocess.CompletedProcess[str]:
            proto.write_text(
                stamped_proto.replace(
                    example, f"constants = {{ null_band_items = {band} }}"
                ),
                encoding="utf-8",
            )
            return subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "pytest",
                    "-q",
                    "-rA",
                    "-p",
                    "no:cacheprovider",
                    "-k",
                    "deviation or perfect_effect",
                    str(self.root / "tests" / "test_01_foo_bar.py"),
                ],
                cwd=self.root,
                capture_output=True,
                text=True,
                timeout=120,
            )

        for band in (1, 5, 7):
            r = deviation_tests(band)
            self.assert_passed(
                r,
                "test_null_deviation_is_symmetric_around_chance",
                "test_null_beyond_its_deviation_withholds_the_verdict",
                "test_perfect_effect_fires_c1",
            )
        for wrong in (
            "abs(correct - _expected_correct(rows)) < items",  # one item too narrow
            "correct - _expected_correct(rows) <= items",  # open below chance
        ):
            script.write_text(stamped_script.replace(formula, wrong), encoding="utf-8")
            for band in (1, 5):
                r = deviation_tests(band)
                self.assertEqual(r.returncode, 1, f"{wrong}, band {band}: {r.stdout}")
                self.assertIn("test_null_deviation_is_symmetric", r.stdout)

    def test_the_model_stamp_holds_three_answer_words_and_unbalanced_gold(
        self,
    ) -> None:
        """Half the items is chance only for two balanced labels —
        PubMedQA answers yes, no or maybe on 22/21/7 gold. With
        three answer words the stamped test runs, chance is what the lane's
        own answers reach against the gold permuted, and the parser reads an
        answer word in any case; the twin, a lane that tracks the gold, is
        still out of band."""
        import importlib.util

        quiet(
            scaffold.stamp_area,
            self.root,
            "three-words",
            repeat_cost="low",
            model="haiku",
            kind="apply",
        )
        (area,) = (self.root / "experiments").glob("[0-9]*-three-words")
        take_criterion_offer(area)
        script = area / "scripts" / "01_measure.py"
        stamped = script.read_text(encoding="utf-8")
        two = 'ANSWERS = {"Yes": "TODO-positive-gold", "No": "TODO-negative-gold"}'
        self.assertEqual(stamped.count(two), 1)
        script.write_text(
            stamped.replace(
                two, 'ANSWERS = {"yes": "yes", "no": "no", "maybe": "maybe"}'
            ),
            encoding="utf-8",
        )
        r = subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "-q",
                "-p",
                "no:cacheprovider",
                "-k",
                "deviation or perfect_effect or placebo or parser",
                str(self.root / "tests" / "test_01_three_words.py"),
            ],
            cwd=self.root,
            capture_output=True,
            text=True,
            timeout=120,
        )
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("skipped", r.stdout)
        spec = importlib.util.spec_from_file_location("measure_three_words", script)
        assert spec is not None and spec.loader is not None
        measure = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = measure
        try:
            spec.loader.exec_module(measure)
        finally:
            del sys.modules[spec.name]
        golds = ["yes"] * 22 + ["no"] * 21 + ["maybe"] * 7

        def lane(name: str, answers: list[str]) -> list[dict]:
            return [
                {"id": f"{name}:{i}", "lane": name, "answer": a, "gold": g}
                for i, (a, g) in enumerate(zip(answers, golds, strict=True))
            ]

        for reply, label in (
            ("YES.", "yes"),
            ("**yes**", "yes"),
            ("*no*", "no"),
            ("`maybe`", "maybe"),
            ('"No."', "no"),
            ("**No.**\nThe study shows otherwise.", "no"),
            ("yes or no", "yes"),  # the first word decides, as the docstring says
            ("Answer: yes", None),  # no search through the reply
            ("yes/no", None),
            ("", None),
        ):
            with self.subTest(reply=reply):
                self.assertEqual(measure.parse_answer(reply), label)
        placebo = lane("null", ["Yes"] * 50)  # any case reads as yes
        tracking = lane("null", golds)  # a null lane that knows the gold
        registered = lane("registered", golds)
        sits = measure.evaluate_rows(registered + placebo)
        self.assertEqual(sits["quality_check_2_accuracy"], 22 / 50)
        self.assertEqual(sits["quality_check_2_expected"], 22 / 50)
        self.assertIs(sits["quality_check_2_pass"], True)
        self.assertIs(sits["criterion_1_pass"], True)
        out = measure.evaluate_rows(registered + tracking)
        self.assertIs(out["quality_check_2_pass"], False)
        self.assertIsNone(out["criterion_1_pass"])

    def test_the_stamp_declares_the_model_in_the_head(self) -> None:
        """`--model <alias>` writes `[model] alias`, a bare `--model` its
        placeholder, no flag no table; the prose field asks for
        the instrument's sentence, not the alias."""
        quiet(
            scaffold.stamp_area,
            self.root,
            "with-alias",
            repeat_cost="low",
            kind="apply",
            model="haiku",
        )
        text = next(self.root.glob("experiments/*with-alias/PROTOCOL-*.md")).read_text()
        m = protocol_block.model(text)
        assert m is not None
        self.assertEqual((m.alias, m.arms), ("haiku", {}))
        self.assertNotIn("Arm `before`", text)
        quiet(
            scaffold.stamp_area,
            self.root,
            "bare-flag",
            repeat_cost="low",
            model=True,
            kind="apply",
        )
        text = next(self.root.glob("experiments/*bare-flag/PROTOCOL-*.md")).read_text()
        m = protocol_block.model(text)
        assert m is not None
        self.assertIsNone(m.alias)
        quiet(
            scaffold.stamp_area,
            self.root,
            "no-model",
            repeat_cost="low",
            kind="compute",
        )
        text = next(self.root.glob("experiments/*no-model/PROTOCOL-*.md")).read_text()
        self.assertIsNone(protocol_block.model(text))

    def test_a_bare_model_flag_keeps_the_prompt_skeleton(self) -> None:
        """`--model` without an alias still means a model in the loop."""
        quiet(scaffold.stamp_area, self.root, "foo-bar", model=True, kind="apply")
        script = (self.area() / "scripts" / "01_measure.py").read_text(encoding="utf-8")
        self.assertIn("PROMPT", script)
        self.assertIn('MODEL = "TODO-alias"', script)

    def test_a_model_alias_fills_the_skeleton(self) -> None:
        quiet(scaffold.stamp_area, self.root, "foo-bar", model="haiku", kind="apply")
        self.assertIn(
            "haiku",
            (self.area() / "scripts" / "01_measure.py").read_text(encoding="utf-8"),
        )

    def test_explore_lands_outside_areas_and_moves_in_with_the_area(self) -> None:
        scaffold.stamp_explore(self.root / "experiments", "foo-bar")
        f = self.root / "experiments" / "explore" / "foo-bar.py"
        ast.parse(f.read_text(encoding="utf-8"))
        quiet(scaffold.stamp_area, self.root, "foo-bar", kind="fit")
        self.assertTrue((self.area() / "explore" / "foo-bar.py").is_file())
        self.assertFalse(f.exists())

    def test_the_step_after_explore_is_a_command_that_runs(self) -> None:
        """After `--explore` the printed next step is one complete command
        per kind with the questions that choose, never `labkit-init exp
        foo-bar`, which is refused without `--kind`; each runs from the lab
        and takes the explore file along."""
        import os
        import shlex

        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            scaffold.main(["exp", "foo-bar", "--explore", "--repo", str(self.root)])
        printed = re.findall(r"^\s*(labkit-init exp .*)$", out.getvalue(), re.M)
        self.assertEqual(
            printed,
            [
                f"labkit-init exp foo-bar --kind {k} --repeat-cost low"
                for k in protocol_block.PROTOCOL_KINDS
            ],
        )
        self.assertIn(scaffold.KIND_QUESTIONS, out.getvalue())
        explore = self.root / "experiments" / "explore" / "foo-bar.py"
        # the explore file's own text names the step with its kind too
        self.assertEqual(
            re.findall(r"labkit-init exp foo-bar(?! --kind)", explore.read_text()), []
        )
        for cmd in printed:
            with self.subTest(cmd=cmd):
                with tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp) / "lab"
                    scaffold.stamp_lab(root, "lab")
                    (root / "experiments" / "explore").mkdir()
                    (root / "experiments" / "explore" / "foo-bar.py").write_text(
                        explore.read_text(encoding="utf-8"), encoding="utf-8"
                    )
                    cwd = os.getcwd()
                    try:
                        os.chdir(root)
                        rc = quiet(scaffold.main, shlex.split(cmd)[1:])
                    finally:
                        os.chdir(cwd)
                    self.assertEqual(rc, 0)
                    (area,) = (root / "experiments").glob("[0-9]*-foo-bar")
                    self.assertTrue((area / "explore" / "foo-bar.py").is_file())

    def test_a_repo_without_the_lab_layout_is_refused(self) -> None:
        bare = Path(self.tmp.name) / "bare"
        bare.mkdir()
        with self.assertRaisesRegex(console.Refused, "labkit-init lab"):
            scaffold.stamp_area(bare, "foo-bar")


class AreaNumbers(unittest.TestCase):
    """A new area's number is one above every number the repository holds —
    this tree, `_archiv/`, every branch, every other worktree — and
    `labkit-init numbers` holds one number per area."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "lab"
        self.root.mkdir()
        scaffold.stamp_lab(self.root, "lab")
        self.exp = self.root / "experiments"
        self._git("init", "-q", "-b", "main")
        self._git("add", "-A")
        self._git("commit", "-qm", "lab")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _git(self, *args: str, cwd: Path | None = None) -> None:
        git(cwd or self.root, *args)

    def _areas(self, *names: str) -> None:
        for name in names:
            (self.exp / name).mkdir(parents=True)
            (self.exp / name / "README.md").write_text("x\n", encoding="utf-8")

    def test_paths_name_living_and_archived_areas(self) -> None:
        paths = [
            "01-a/README.md",
            "_archiv/02-b/data/raw/.gitkeep",
            "explore/x.py",
            ".gitkeep",
            "_archiv/.gitkeep",
            "03-c",  # a file, no area
        ]
        self.assertEqual(area_numbers.area_dirs_in(paths), {"01-a", "_archiv/02-b"})

    def test_the_next_number_is_one_above_every_place(self) -> None:
        nxt = area_numbers.next_experiment_number
        self.assertEqual(nxt(set(), {}), "01")
        self.assertEqual(nxt({"01-a", "_archiv/05-e"}, {}), "06")
        self.assertEqual(nxt({"11-a"}, {"branch side": {"12-b", "13-c"}}), "14")
        self.assertEqual(nxt({"11-a"}, {"branch old": {"03-c"}}), "12")
        self.assertEqual(nxt(set(), {"branch side": {"99-z"}}), "100")

    def test_a_number_another_branch_took_is_not_handed_out(self) -> None:
        self._git("checkout", "-qb", "side")
        quiet(scaffold.stamp_area, self.root, "on-side", kind="fit")
        self._git("add", "-A")
        self._git("commit", "-qm", "side")
        self._git("checkout", "-q", "main")
        self.assertFalse((self.exp / "01-on-side").exists())
        area, report = quiet(scaffold.stamp_area, self.root, "on-main", kind="fit")
        self.assertEqual(area.name, "02-on-main")
        self.assertIn("number taken   01-on-side on branch side", report)

    def test_an_area_in_another_worktree_counts_before_its_commit(self) -> None:
        other = Path(self.tmp.name) / "other"
        self._git("worktree", "add", "-q", "-b", "other", str(other))
        quiet(scaffold.stamp_area, other, "there", kind="fit")  # not committed
        area, report = quiet(scaffold.stamp_area, self.root, "here", kind="fit")
        self.assertEqual(area.name, "02-here")
        self.assertIn("01-there on worktree ", report)

    def test_without_other_places_the_numbers_leave_no_gap(self) -> None:
        """The twin: one branch, one worktree — the numbers count up as before."""
        quiet(scaffold.stamp_area, self.root, "first", kind="fit")
        area, report = quiet(scaffold.stamp_area, self.root, "second", kind="fit")
        self.assertEqual(area.name, "02-second")
        self.assertNotIn("number taken", report)

    def test_two_areas_of_one_number_are_named_in_the_tree_and_the_index(self) -> None:
        self._areas("12-a", "12-b")
        code, report = area_numbers.number_check(self.root, staged=False)
        self.assertEqual(code, 1)
        self.assertIn(
            "number 12 is carried by 2 areas in the working tree: "
            "experiments/12-a, experiments/12-b",
            report,
        )
        self.assertIn("move the other area to the next free number, 13", report)
        # nothing staged yet: the index holds neither area
        self.assertEqual(area_numbers.number_check(self.root, staged=True)[0], 0)
        self._git("add", "experiments")
        code, report = area_numbers.number_check(self.root, staged=True)
        self.assertEqual(code, 1)
        self.assertIn("in the index: experiments/12-a, experiments/12-b", report)

    def test_an_archived_area_keeps_its_number(self) -> None:
        self._areas("12-a", "_archiv/12-b")
        code, report = area_numbers.number_check(self.root, staged=False)
        self.assertEqual(code, 1)
        self.assertIn("experiments/12-a, experiments/_archiv/12-b", report)

    def test_one_number_per_area_passes(self) -> None:
        self._areas("12-a", "_archiv/13-b")
        self._git("checkout", "-qb", "side")
        self._areas("15-c")
        self._git("add", "experiments/15-c")
        self._git("commit", "-qm", "side")
        self._git("checkout", "-q", "main")
        self.assertEqual(
            area_numbers.number_check(self.root, staged=False),
            (
                0,
                "labkit-init numbers: 2 area(s) in the working tree, each with a "
                "number of its own; next free number 16",
            ),
        )

    def test_staged_outside_a_repository_refuses(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            scaffold.stamp_lab(Path(tmp), "lab")
            with self.assertRaisesRegex(console.Refused, "no index to read"):
                area_numbers.number_check(Path(tmp), staged=True)
            self.assertEqual(area_numbers.number_check(Path(tmp), staged=False)[0], 0)


class Report(unittest.TestCase):
    """--report on a model-free protocol: no parser field, the randomness fields owed."""

    def stamped(self, model: bool | str) -> str:
        """An area stamped with MODEL (the head's `[model]`), then promoted."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            scaffold.stamp_lab(root, "lab")
            quiet(scaffold.stamp_area, root, "foo-bar", model=model, kind="apply")
            (proto,) = root.glob("experiments/*/PROTOCOL-foo-bar.md")
            quiet(scaffold.stamp_area, root, "foo-bar", report=True, kind="fit")
            return proto.read_text(encoding="utf-8")

    def test_no_model_has_no_parser_field_and_leaves_randomness_owed(self) -> None:
        """A seeded estimator owes its randomness fields; --report writes no
        "no seed, spread 0" into them."""
        text = self.stamped(False)
        self.assertNotIn("**Parser cases harvested:**", text)  # no model text to parse
        self.assertNotIn("n/a — deterministic", text)
        self.assertRegex(text, r"\*\*Randomness controls †:\*\* <")
        self.assertRegex(text, r"\*\*Noise floor → threshold †:\*\* <")

    def test_a_refused_protocol_leaves_every_protocol_unwritten(self) -> None:
        # the first protocol would gain report fields; the second has no kind
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            scaffold.stamp_lab(root, "lab")
            area, _ = quiet(scaffold.stamp_area, root, "foo-bar", kind="fit")
            first = area / "PROTOCOL-foo-bar.md"
            pilot = protocol_cuts.pilot_and_report(first.read_text(encoding="utf-8"))[0]
            first.write_text(pilot, encoding="utf-8")
            (area / "PROTOCOL-zz.md").write_text(
                head(id="p-1111111111111111", kind="<compute | fit | apply>"),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(
                console.Refused, "PROTOCOL-zz.md declares no kind"
            ):
                scaffold.stamp_area(root, "foo-bar", report=True)
            self.assertEqual(first.read_text(encoding="utf-8"), pilot)

    def test_a_model_keeps_the_parser_field(self) -> None:
        self.assertRegex(self.stamped("haiku"), r"\*\*Parser cases harvested:\*\* <")


class OwedCut(unittest.TestCase):
    """The full form stamps only the fields its kind and model owe — the
    rule the checker applies (`protocol_check.not_owed`); a high
    computation without a model gets no data profile, prompt or instrument
    checks."""

    def test_a_high_computation_is_stamped_without_model_and_criterion_fields(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "lab"
            scaffold.stamp_lab(root, "lab")
            compute = scaffold.protocol_stamp(root, "c", "high", "compute", False, True)
            apply_model = scaffold.protocol_stamp(
                root, "a", "high", "apply", "haiku", True
            )
        for label in ("Data profile", "Prompt (verbatim", "Model I/O", "Instrument check",
                      "Resolution check", "Noise floor", "Render check", "Parser cases",
                      "Raw output"):  # fmt: skip
            with self.subTest(label=label):
                self.assertNotIn(f"**{label}", compute)
                self.assertIn(f"**{label}", apply_model)
        self.assertIn("**Question / hypothesis:**", compute)

    def test_the_full_form_at_low_cost_owes_what_it_owes_at_high(self):
        # `--report` at low repeat cost stamps the full form too; it must not
        # carry a data profile, prompt or raw output a model-free area cannot have
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "lab"
            scaffold.stamp_lab(root, "lab")
            for kind in protocol_block.PROTOCOL_KINDS:
                for model in (False, "haiku"):
                    with self.subTest(kind=kind, model=model):
                        low, high = (
                            scaffold.protocol_stamp(root, "a", cost, kind, model, True)
                            for cost in ("low", "high")
                        )
                        self.assertEqual(
                            [f.name for f in protocol_check.fields(low)],
                            [f.name for f in protocol_check.fields(high)],
                        )
                        for label in ("Data profile", "Prompt (verbatim",
                                      "Raw output", "Parser cases"):  # fmt: skip
                            if model:
                                self.assertIn(f"**{label}", low)
                            else:
                                self.assertNotIn(f"**{label}", low)

    def test_raw_output_asks_for_the_runs_rows_not_the_probes(self):
        # a field written after the run asks for the run's rows, not rows
        # "as --probe prints them"
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "lab"
            scaffold.stamp_lab(root, "lab")
            fit_model = scaffold.protocol_stamp(root, "f", "high", "fit", "haiku", True)
            fit = scaffold.protocol_stamp(root, "g", "high", "fit", False, True)
        (line,) = [ln for ln in fit_model.splitlines() if "**Raw output" in ln]
        self.assertIn("read from the run's kept output", line)
        self.assertNotIn("--probe", line)
        self.assertNotIn("**Raw output", fit)

    def test_a_fit_with_a_model_is_not_stamped_no_model_call(self):
        # "n/a — no model call" stands only where no `[model] alias` does
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "lab"
            scaffold.stamp_lab(root, "lab")
            for cost in REPEAT_COSTS:
                with self.subTest(cost=cost):
                    stamped = scaffold.protocol_stamp(
                        root, "f", cost, "fit", "haiku", False
                    )
                    self.assertIn('alias = "haiku"', stamped)
                    self.assertNotIn("no model call", stamped)
                    plain = scaffold.protocol_stamp(
                        root, "g", cost, "fit", False, False
                    )
                    self.assertIn("no model call", plain)


class Cli(unittest.TestCase):
    def test_lab_then_exp(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "x"
            # deadbee is no commit: the comparison with the pin has its own tests
            with mock.patch.object(scaffold, "lab_templates_off_ref", return_value=[]):
                self.assertEqual(
                    quiet(scaffold.main, ["lab", str(root), "--labkit-ref", "deadbee"]),
                    0,
                )
            self.assertIn(
                "@deadbee", (root / "requirements.txt").read_text(encoding="utf-8")
            )
            self.assertEqual(
                quiet(
                    scaffold.main,
                    [
                        "exp",
                        "foo",
                        "--repo",
                        str(root),
                        "--repeat-cost",
                        "low",
                        "--kind",
                        "compute",
                    ],
                ),
                0,
            )
            self.assertTrue(
                (root / "experiments" / "01-foo" / "PROTOCOL-foo.md").is_file()
            )


if __name__ == "__main__":
    unittest.main()


class ModelNamed(unittest.TestCase):
    """`--report` selects its fields by the head's `[model]` table
    (`scaffold.report_blocks`): prose that says "—", "none" or names an
    alias decides nothing."""

    PROTO = Path("PROTOCOL-x.md")

    @staticmethod
    def labels(blocks: protocol_cuts.ProtocolBlocks) -> set[str]:
        return {protocol_check.field_name(protocol_cuts._label_of(i))
                for _, _, items in blocks for i in items if i[0].startswith("- ")}  # fmt: skip

    # a computation owes its answer form only with a model as instrument
    ANSWER_FORM = "answer form + resolution"

    def test_without_a_model_table_a_computation_gets_no_answer_form(self):
        for value in ("—", "none", "gpt-oss"):
            text = head(kind="compute") + f"- **Model / tool:** {value}\n"
            blocks = scaffold.report_blocks(Path("/nonexistent"), self.PROTO, text)
            self.assertNotIn(self.ANSWER_FORM, self.labels(blocks), value)

    def test_a_model_table_adds_it(self):
        text = head(kind="compute", model="gpt-oss") + "- **Model / tool:** none\n"
        blocks = scaffold.report_blocks(Path("/nonexistent"), self.PROTO, text)
        self.assertIn(self.ANSWER_FORM, self.labels(blocks))

    def test_a_head_without_a_kind_is_refused(self):
        text = head(kind="<compute | fit | apply>")
        with self.assertRaisesRegex(console.Refused, "declares no kind"):
            scaffold.report_blocks(Path("/nonexistent"), self.PROTO, text)
