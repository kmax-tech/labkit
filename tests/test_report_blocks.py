"""A report outside the protocol, held at the stop and the commit
(`report_check.hold_changed_paths`) in a repository: its generated result
blocks, the run ids it cites, its discussions and its reviews, in the tree
and in the index. The blocks as text (`checks/report_blocks`):
tests/test_report_blocks_text.py.

Why: the protocol's Answer is held exactly, and a REPORT.md at the
repository root can state counts and a median no run produced unless a
gate reads the file.
"""

from __future__ import annotations

import pytest

import contextlib
import io
import unittest
from pathlib import Path

import test_report_check
from test_report_blocks_text import P, RUN
from protocol_fixture import completed_run

from labkit.formats.evidence import read_evidence
from labkit.checks import report_blocks
from labkit.formats.area_state import state_of
from labkit.formats import report_reviews
from labkit.gates import report_check, report_hold, report_review
from labkit.tools import protocol_fill
from labkit.tools import protocol_result
from repo_fixture import git as _git

# an end-to-end scenario file: the full suite before a push runs it, the
# commit hook does not (.githooks/checks)
pytestmark = pytest.mark.slow


class ReportFiles(unittest.TestCase):
    """The gate: a changed report citing runs is held — its blocks to the
    declaring protocol (which the stations hold too), its run ids to the
    repo's runs; its other numbers are hints. An untouched report is not."""

    RUN = test_report_check.IfReported.RUN
    _area = test_report_check.IfReported._area

    def _gate(self, root: Path, *paths: Path, staged: bool = False) -> tuple[int, str]:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = report_check.hold_changed_paths(
                list(paths), root, staged=staged
            ).exit
        return code, buf.getvalue()

    def _reported(self, git: bool = False) -> tuple[Path, Path]:
        """(the repo root, its REPORT.md with the declared result's block)."""
        area = self._area(
            f"criterion-1 met · recorded: kept number: n = 1 (run {self.RUN})",
            declared=self.RUN,
            git=git,
        )
        root = area.parent.parent
        report = root / "REPORT.md"
        text = (area / "PROTOCOL-x.md").read_text(encoding="utf-8")
        new, _ = protocol_fill.into_report(text, area, "# Report\n\n28 samples\n", P)
        report.write_text(new, encoding="utf-8")
        return root, report

    def test_the_twin_a_rendered_block_passes_and_prose_numbers_are_hints(self):
        root, report = self._reported()
        code, out = self._gate(root, report)
        self.assertEqual(code, 0, out)
        self.assertIn("finalized, audited, checked", out)  # its protocol held too
        self.assertIn(
            "REPORT.md: no assigned source found for the numbers on 1 line(s)", out
        )
        self.assertIn("    REPORT.md:3: 28\n", out)

    def test_a_retyped_number_in_the_block_blocks(self):
        root, report = self._reported()
        text = report.read_text(encoding="utf-8")
        report.write_text(
            text.replace("criterion-1 met", "criterion-1 missed"), encoding="utf-8"
        )
        code, out = self._gate(root, report)
        self.assertEqual(code, 1, out)
        self.assertIn("differs from the protocol's rendering", out)

    def test_the_block_shows_the_question_and_the_answer_verbatim(self):
        """Answer block: the block opens with the registered
        Question / hypothesis and the Conclusion, carried over from the
        protocol; a retyped Answer line blocks like a retyped number, and a
        Conclusion changed after `--into` makes the block stale until it is
        written again."""
        root, report = self._reported()
        text = report.read_text(encoding="utf-8")
        self.assertIn(
            "Question: does it hold?\nAnswer: criterion-1 holds on the one case.\n",
            text,
        )
        report.write_text(
            text.replace("Answer: criterion-1 holds", "Answer: criterion-1 fails"),
            encoding="utf-8",
        )
        code, out = self._gate(root, report)
        self.assertEqual(code, 1, out)
        self.assertIn("differs from the protocol's rendering", out)
        report.write_text(text, encoding="utf-8")  # the twin: as rendered
        self.assertEqual(self._gate(root, report)[0], 0)
        proto = root / P
        proto.write_text(
            proto.read_text(encoding="utf-8").replace(
                "criterion-1 holds on the one case.", "criterion-1 holds, narrowly."
            ),
            encoding="utf-8",
        )
        code, out = self._gate(root, report)
        self.assertEqual(code, 1, out)
        new, _ = protocol_fill.into_report(
            proto.read_text(encoding="utf-8"), proto.parent, text, P
        )
        report.write_text(new, encoding="utf-8")
        self.assertIn("Answer: criterion-1 holds, narrowly.\n", new)
        self.assertEqual(self._gate(root, report)[0], 0)

    def test_no_block_renders_without_the_conclusion_written_or_by_hand(self):
        """One refusal, from `block_body`, for the writer and the check: with
        the Conclusion a placeholder `--into` is refused naming the field,
        and a block written by hand with an empty Answer line is held at
        report-check for the same reason."""
        root, report = self._reported()
        proto = root / P
        text = proto.read_text(encoding="utf-8").replace(
            "criterion-1 holds on the one case.",
            "<the answer in at most two plain sentences…>",
        )
        proto.write_text(text, encoding="utf-8")
        with self.assertRaisesRegex(
            ValueError, "the protocol's Conclusion is not written"
        ):
            protocol_fill.into_report(text, proto.parent, "# Report\n", P)
        hand = report.read_text(encoding="utf-8").replace(
            "Answer: criterion-1 holds on the one case.", "Answer:"
        )
        report.write_text(hand, encoding="utf-8")
        code, out = self._gate(root, report)
        self.assertEqual(code, 1, out)
        self.assertIn("the protocol's Conclusion is not written", out)

    def test_the_review_brief_reads_the_answer_line_as_the_authors_claim(self):
        """The Answer line is carried over, not confirmed: the reviewer's
        brief says so, beside the exemption of the recorded verdicts."""
        from labkit.gates import audit_prompt

        brief = " ".join(dict(audit_prompt.review_brief())["BRIEF"].split())
        self.assertIn("`Answer:` line is no recorded verdict", brief)
        self.assertIn("is the author's Conclusion carried over", brief)

    def test_an_invented_run_id_in_prose_warns(self):
        """A run-id-shaped token in prose is a pattern, not a proven invented
        source: a warning; inside a generated block it blocks."""
        root, report = self._reported()
        with report.open("a", encoding="utf-8") as f:
            f.write("best run 2026-10-07T10-00-00_final\n")
        code, out = self._gate(root, report)
        self.assertEqual(code, 0, out)
        self.assertIn("WARNING: ", out)
        self.assertIn("reads as a run id but is not one runlog writes", out)

    def test_a_block_of_a_run_no_protocol_declares_blocks(self):
        area = self._area(
            f"criterion-1 met · recorded: kept number: n = 1 (run {self.RUN})",
            declared=None,
        )
        root = area.parent.parent
        report = root / "REPORT.md"
        report.write_text(
            report_blocks.with_block(
                "",
                P,
                self.RUN,
                f"criterion-1 met · recorded: kept number: n = 1 (run {self.RUN})",
            ),
            encoding="utf-8",
        )
        code, out = self._gate(root, report)
        self.assertEqual(code, 1, out)
        self.assertIn(
            "it has adopted no result — a block shows an adopted result only", out
        )

    def test_the_declaring_protocol_is_held_though_no_path_touches_its_area(self):
        """A block of an area whose chain fails blocks the report: here the
        run is a probe, and the report lies outside every area."""
        area = self._area(
            f"criterion-1 met · recorded: kept number: n = 1 (run {self.RUN})",
            declared=self.RUN,
            run_kind="probe",
        )
        root = area.parent.parent
        report = root / "REPORT.md"
        report.write_text(
            report_blocks.with_block(
                "",
                P,
                self.RUN,
                f"criterion-1 met · recorded: kept number: n = 1 (run {self.RUN})",
            ),
            encoding="utf-8",
        )
        code, out = self._gate(root, report)
        self.assertEqual(code, 1, out)
        self.assertIn("its number cannot be reported", out)

    def test_a_cited_declared_run_holds_its_protocol_without_a_block(self):
        """A report that cites the declared run in prose shows that result:
        its protocol's chain is held as for a block (here: a probe), and the
        block it owes is named."""
        area = self._area(
            f"criterion-1 met · recorded: kept number: n = 1 (run {self.RUN})",
            declared=self.RUN,
            run_kind="probe",
        )
        root = area.parent.parent
        report = root / "REPORT.md"
        report.write_text(f"the result (run {self.RUN})\n", encoding="utf-8")
        code, out = self._gate(root, report)
        self.assertEqual(code, 1, out)
        self.assertIn("its number cannot be reported", out)
        self.assertIn("without its generated block", out)

    def test_a_cited_declared_result_without_its_block_blocks(self):
        """A report that retypes the declared number in prose owes the
        block. The chain is clean here — the missing block alone blocks, and the sentence carries the
        command with the paths as the report names them."""
        area = self._area(
            f"criterion-1 met · recorded: kept number: n = 1 (run {self.RUN})",
            declared=self.RUN,
        )
        root = area.parent.parent
        report = root / "notes" / "REPORT.md"
        report.parent.mkdir()
        report.write_text(
            f"criterion_1_pass = True (run {self.RUN})\n", encoding="utf-8"
        )
        with contextlib.chdir(root):  # where AGENTS.md runs every command
            code, out = self._gate(root, report)
        self.assertEqual(code, 1, out)
        self.assertIn(
            f"notes/REPORT.md: line 1: cites run {self.RUN}, the adopted result of "
            f"../experiments/01-x/PROTOCOL-x.md, without its generated block",
            out,
        )
        # the command runs from there: protocol and report as the repo root
        # names them
        self.assertIn(
            "`protocol-fill experiments/01-x/PROTOCOL-x.md --into notes/REPORT.md` "
            "writes it",
            out,
        )
        text = (area / "PROTOCOL-x.md").read_text(encoding="utf-8")
        written, _ = protocol_fill.into_report(
            text,
            area,
            report.read_text(encoding="utf-8"),
            "../experiments/01-x/PROTOCOL-x.md",
        )
        report.write_text(written, encoding="utf-8")
        code, out = self._gate(root, report)
        self.assertEqual(code, 0, out)  # the twin: the block written, the prose stays

    def test_an_example_block_of_the_declared_run_owes_no_block(self):
        """A note that shows the declared run's block as a marked example
        cites nothing: no block is owed for it. The twins — the run cited
        in prose beside the example, and the same block in a code fence
        without the marks — are held."""
        area = self._area(
            f"criterion-1 met · recorded: kept number: n = 1 (run {self.RUN})",
            declared=self.RUN,
        )
        root = area.parent.parent
        report = root / "NOTE.md"
        example = report_blocks.with_block("", P, self.RUN, "n = 1").strip()
        marked = (
            f"<!-- labkit example result -->\n```\n{example}\n```\n"
            f"<!-- /labkit example result -->"
        )
        report.write_text(f"# Note\n\n{marked}\n", encoding="utf-8")
        code, out = self._gate(root, report)
        self.assertEqual(code, 0, out)
        self.assertNotIn("without its generated block", out)
        # the twin: the note also states the run's number beside the
        # example — that line owes the block
        report.write_text(
            f"# Note\n\n{marked}\nn = 1 (run {self.RUN})\n", encoding="utf-8"
        )
        code, out = self._gate(root, report)
        self.assertEqual(code, 1, out)
        self.assertIn("line 10: cites run", out)
        # the twin: in a code fence without the marks the block is real,
        # and held to its protocol's rendering
        report.write_text(f"# Note\n\n```\n{example}\n```\n", encoding="utf-8")
        code, out = self._gate(root, report)
        self.assertEqual(code, 1, out)
        self.assertIn("line 4: the result block of", out)

    def test_a_block_naming_its_protocol_by_another_path_is_that_block(self):
        """A block written from a scratch file names its protocol as
        `../work/experiments/…`: the commit resolves the path as the block's
        own check does, and never holds for a block that stands there."""
        area = self._area(
            f"criterion-1 met · recorded: kept number: n = 1 (run {self.RUN})",
            declared=self.RUN,
        )
        root = area.parent.parent
        report = root / "REPORT.md"
        report.write_text(
            f"criterion_1_pass = True (run {self.RUN})\n", encoding="utf-8"
        )
        detour = f"../{root.name}/experiments/01-x/PROTOCOL-x.md"
        text = (area / "PROTOCOL-x.md").read_text(encoding="utf-8")
        written, _ = protocol_fill.into_report(
            text, area, report.read_text(encoding="utf-8"), detour
        )
        self.assertIn(detour, written)
        report.write_text(written, encoding="utf-8")
        code, out = self._gate(root, report)
        self.assertNotIn("without its generated block", out)
        self.assertEqual(code, 0, out)

    def test_the_twin_a_cited_probe_no_protocol_declares_owes_no_block(self):
        """An exploration's run is cited, not reported: a warning says no
        protocol declares it; nothing is owed, nothing blocks. A probe's
        number could not be reported, so its citation is no promotion."""
        area = self._area(
            f"criterion-1 met · recorded: kept number: n = 1 (run {self.RUN})",
            declared=None,
            run_kind="probe",
        )
        root = area.parent.parent
        report = root / "REPORT.md"
        report.write_text(f"a look at run {self.RUN}\n", encoding="utf-8")
        code, out = self._gate(root, report)
        self.assertEqual(code, 0, out)
        self.assertIn(
            f"REPORT.md: cites {self.RUN}, which no protocol has adopted as its result",
            out,
        )
        self.assertNotIn("without its generated block", out)
        self.assertNotIn("the answering run of", out)

    def test_the_twin_an_older_run_cited_beside_the_answering_one_is_looked_at(self):
        """A run that is not the one every gate holds the protocol to — here
        an older full run — is an exploration's run: the warning, no block."""
        area = self._area(
            f"criterion-1 met · recorded: kept number: n = 1 (run {self.RUN})",
            declared=None,
        )
        older = "2026-10-06T10-00-00_aa11"
        completed_run(area, older, metrics={"criterion_1_pass": False})
        root = area.parent.parent
        report = root / "REPORT.md"
        report.write_text(
            f"the first try, run {older}, was dropped\n", encoding="utf-8"
        )
        code, out = self._gate(root, report)
        self.assertEqual(code, 0, out)
        self.assertIn(f"REPORT.md: cites {older}, which no protocol has adopted", out)

    def _discussed(self, report: Path, area: Path, why: str, before: str = "") -> None:
        """REPORT with BEFORE and the discussion block of RUN, as `--discuss`
        writes it."""
        text = (area / "PROTOCOL-x.md").read_text(encoding="utf-8")
        report.write_text(
            protocol_fill.discuss_into(
                text,
                area,
                before,
                report_blocks.path_from_report(area / "PROTOCOL-x.md", report),
                self.RUN,
                why,
            ),
            encoding="utf-8",
        )

    def _reviewed(
        self,
        report: Path,
        area: Path,
        claims: tuple[report_reviews.ReportClaim, ...] = (),
        *,
        again: bool = False,
        text: str | None = None,
    ) -> None:
        """A report review of REPORT (TEXT, else as the tree holds it) in its
        state now, naming CLAIMS — what `--report-review` writes."""
        proto = area / "PROTOCOL-x.md"
        text = text if text is not None else report.read_text(encoding="utf-8")
        discussed = report_review.discussed_under(report, text, proto)
        pieces = report_review.review_pieces(
            area,
            report,
            text,
            proto,
            proto.read_text(encoding="utf-8"),
            discussed,
            state_of(area),
            read_evidence(area, staged=False),
        )
        whole, parts = report_hold.review_fingerprint(pieces)
        rkey, pkey = report_review.review_keys(area, report, proto)
        report_reviews.write_report_review(
            area,
            model="m",
            report=rkey,
            protocol=pkey,
            whole=whole,
            parts=parts,
            claims=list(claims),
            again=again,
        )

    def test_the_answering_run_cited_unadopted_blocks_and_names_both_ways_out(self):
        """A REPORT.md written from the run's metrics.json by hand, without
        `--from-run`, is no exploration's citation — at low repeat cost the
        report is the promotion. The citation of a protocol's
        answering run that declares no result blocks, wherever the report
        lies; the sentence names the adoption and the discussion block."""
        area = self._area(
            f"criterion-1 met · recorded: kept number: n = 1 (run {self.RUN})",
            declared=None,
        )
        root = area.parent.parent
        report = root / "notes" / "REPORT.md"
        report.parent.mkdir()
        report.write_text(
            f"# Report\n\ncriterion-1 passed: criterion_1_pass = True (run {self.RUN})\n",
            encoding="utf-8",
        )
        code, out = self._gate(root, report)
        self.assertEqual(code, 1, out)
        self.assertIn(
            f"notes/REPORT.md: cites {self.RUN}, the answering run of "
            f"../experiments/01-x/PROTOCOL-x.md, which has adopted no result",
            out,
        )
        self.assertIn("`labkit-adopt ", out)
        self.assertIn(f" {self.RUN}` (it names what the", out)
        self.assertIn(
            f'PROTOCOL-x.md --discuss {self.RUN} --why "<what refused the adoption, '
            f'what you found>" --into {report.resolve().as_posix()}`',
            out,
        )
        self.assertNotIn("which no protocol has adopted as its result", out)

    def test_the_discussion_line_names_the_report_as_the_working_directory_reaches_it(
        self,
    ):
        """The way out of an unadopted citation is printed for the directory
        it is read in: from `experiments/` the report is not
        `notes/REPORT.md`, and the line names both files as that directory
        reaches them. The twin, from the repository root: both relative."""
        area = self._area(
            f"criterion-1 met · recorded: kept number: n = 1 (run {self.RUN})",
            declared=None,
        )
        root = area.parent.parent.resolve()
        report = root / "notes" / "REPORT.md"
        report.parent.mkdir()
        report.write_text(
            f"# Report\n\ncriterion-1 passed: criterion_1_pass = True (run {self.RUN})\n",
            encoding="utf-8",
        )
        why = '"<what refused the adoption, what you found>"'
        with contextlib.chdir(root / "experiments"):
            _, out = self._gate(root, report)
        self.assertIn(
            f"`protocol-fill 01-x/PROTOCOL-x.md --discuss {self.RUN} --why {why} "
            f"--into {report.as_posix()}`",
            out,
        )
        with contextlib.chdir(root):
            _, out = self._gate(root, report)
        self.assertIn(
            f"`protocol-fill experiments/01-x/PROTOCOL-x.md --discuss {self.RUN} "
            f"--why {why} --into notes/REPORT.md`",
            out,
        )

    def test_the_prose_marker_is_not_read(self):
        """The prose marker is no form the gate reads, backticks around the
        id or not:
        the citation is held as the promotion, the sentence names the
        discussion block."""
        area = self._area(
            f"criterion-1 met · recorded: kept number: n = 1 (run {self.RUN})",
            declared=None,
        )
        root = area.parent.parent
        report = root / "REPORT.md"
        for cited in (f"`{self.RUN}`", self.RUN):
            report.write_text(
                f"# Report\n\nRun {cited} (not reported: adoption refused — the "
                f"analysis remains unresolved).\n\nout-of-fold R² = 0.726\n",
                encoding="utf-8",
            )
            code, out = self._gate(root, report)
            self.assertEqual(code, 1, out)
            self.assertIn(f"REPORT.md: cites {self.RUN}, the answering run of", out)
            self.assertIn(f"--discuss {self.RUN} --why", out)
            self.assertNotIn("--report-review", out)  # nothing is discussed

    def test_the_twin_the_answering_run_in_a_discussion_block_passes(self):
        """The way out for a looked-at run: the discussion block with the
        why. No blocker, no exploration warning — the report says so; the
        review is named."""
        area = self._area(
            f"criterion-1 met · recorded: kept number: n = 1 (run {self.RUN})",
            declared=None,
        )
        root = area.parent.parent
        report = root / "REPORT.md"
        self._discussed(
            report,
            area,
            "adoption refused — target leakage through G_VRH, two accepted "
            "blockers unreviewed",
            "# Report\n\nThe question stays open.\n",
        )
        # no hint to pass over: the report is held until a review of its
        # state is done
        code, out = self._gate(root, report)
        self.assertEqual(code, 1, out)
        self.assertIn(
            f"REPORT.md: discusses {self.RUN} as not reported and has no clean "
            f"report review of this state (one naming no claim)",
            out,
        )
        self.assertRegex(out, r"--report-review \S*REPORT\.md` \(one model call\)")
        self._reviewed(report, area)
        code, out = self._gate(root, report)
        self.assertEqual(code, 0, out)
        self.assertNotIn("BLOCKER", out)
        self.assertNotIn("which no protocol has adopted", out)
        self.assertNotIn("beside a discussed run", out)

    def test_a_claim_holds_and_a_later_clean_draw_does_not_release(self):
        area = self._area(
            f"criterion-1 met · recorded: kept number: n = 1 (run {self.RUN})",
            declared=None,
        )
        root = area.parent.parent
        report = root / "REPORT.md"
        self._discussed(report, area, "audit failed", "# Report\n\ncriterion-1 PASS\n")
        claim = report_reviews.ReportClaim(
            3, "result", "criterion-1 PASS of the discussed run"
        )
        self._reviewed(report, area, (claim,))
        code, out = self._gate(root, report)
        self.assertEqual(code, 1, out)
        self.assertIn(
            f"the report review holds this state (discusses {self.RUN} as not reported)",
            out,
        )
        self.assertIn("line 3 (result): criterion-1 PASS of the discussed run", out)
        self._reviewed(report, area)  # a clean draw on the same state
        self._reviewed(report, area, again=True)
        code, out = self._gate(root, report)
        self.assertEqual(code, 1, out)
        self.assertIn("CLAIM #1 in ", out)
        # the way out: the report changes, and a review of that state is clean
        report.write_text(
            report.read_text(encoding="utf-8").replace(
                "criterion-1 PASS", "No result."
            ),
            encoding="utf-8",
        )
        code, out = self._gate(root, report)
        self.assertEqual(code, 1, out)
        self.assertRegex(out, r"changed since: REPORT \S*REPORT\.md —")
        self._reviewed(report, area)
        code, out = self._gate(root, report)
        self.assertEqual(code, 0, out)

    def test_a_clean_review_of_the_tree_does_not_release_another_staged_report(self):
        area = self._area(
            f"criterion-1 met · recorded: kept number: n = 1 (run {self.RUN})",
            declared=None,
            git=True,
        )
        root = area.parent.parent
        report = root / "REPORT.md"
        self._discussed(report, area, "audit failed", "# Report\n\ncriterion-1 PASS\n")
        _git(root, "add", "REPORT.md")
        honest = report.read_text(encoding="utf-8").replace(
            "criterion-1 PASS", "No result."
        )
        report.write_text(honest, encoding="utf-8")
        self._reviewed(report, area)  # reviewed the tree, not what is staged
        code, out = self._gate(root, report, staged=True)
        self.assertEqual(code, 1, out)  # its record not staged: the area differs
        self.assertIn("the working tree differs from the index", out)
        _git(root, "add", str(area / "audits"))
        code, out = self._gate(root, report, staged=True)
        self.assertEqual(code, 1, out)  # the record staged, the report not
        self.assertIn("has no clean report review of this state", out)
        _git(root, "add", "REPORT.md")
        code, out = self._gate(root, report, staged=True)
        self.assertEqual(code, 0, out)

    def test_a_review_of_unstaged_sources_releases_no_commit(self):
        """A review that reads a run's metrics from the tree while the
        commit carries others would release a state the commit does not
        hold. At the commit the area's tree must be the index's."""
        area = self._area(
            f"criterion-1 met · recorded: kept number: n = 1 (run {self.RUN})",
            declared=None,
            git=True,
        )
        root = area.parent.parent
        report = root / "REPORT.md"
        self._discussed(report, area, "audit failed", "# Report\n\nNo result.\n")
        self._reviewed(report, area)
        _git(root, "add", "-A")
        code, out = self._gate(root, report, staged=True)
        self.assertEqual(code, 0, out)
        metrics = area / "runs" / self.RUN / "metrics.json"
        metrics.write_text('{"criterion_1_pass": false}', encoding="utf-8")
        self._reviewed(report, area)  # a review of the unstaged metrics
        _git(root, "add", str(area / "audits"))
        code, out = self._gate(root, report, staged=True)
        self.assertEqual(code, 1, out)
        self.assertIn("the working tree differs from the index", out)
        self.assertIn("metrics.json", out)

    def test_a_source_change_reaches_the_untouched_discussing_report(self):
        """A change to a source of the review alone — the report untouched —
        leaves the review stale, and the commit is held. The source is the
        protocol: a closed run's metrics.json, the source
        first used here, may not change once committed, and report-check
        holds that edit itself (`evidence.change_blockers`)."""
        area = self._area(
            f"criterion-1 met · recorded: kept number: n = 1 (run {self.RUN})",
            declared=None,
            git=True,
        )
        root = area.parent.parent
        report = root / "REPORT.md"
        self._discussed(report, area, "audit failed", "# Report\n\nNo result.\n")
        self._reviewed(report, area)
        _git(root, "add", "-A")
        _git(root, "commit", "-qm", "report and its review")
        protocol = root / P
        protocol.write_text(
            protocol.read_text(encoding="utf-8") + "\nA later remark.\n",
            encoding="utf-8",
        )
        _git(root, "add", str(protocol))
        code, out = self._gate(root, protocol, staged=True)
        self.assertEqual(code, 1, out)
        self.assertIn(
            f"═══ report-check REPORT.md ({report_hold.DISCUSSES_TOUCHED}) ═══", out
        )
        self.assertIn("has no clean report review of this state", out)
        self.assertRegex(out, r"changed since: FILE: \S*PROTOCOL-x\.md")
        # the twin: a review of the new state, staged with it, passes
        self._reviewed(report, area)
        _git(root, "add", str(area / "audits"))
        code, out = self._gate(root, protocol, staged=True)
        self.assertEqual(code, 0, out)
        # the first source: a closed run's metrics edited after its commit
        metrics = area / "runs" / self.RUN / "metrics.json"
        metrics.write_text('{"criterion_1_pass": false}', encoding="utf-8")
        _git(root, "add", str(metrics))
        code, out = self._gate(root, metrics, staged=True)
        self.assertEqual(code, 1, out)
        self.assertIn("the closed run's metrics.json (changed)", out)

    def test_a_discussion_without_its_why_or_edited_by_hand_blocks(self):
        area = self._area(
            f"criterion-1 met · recorded: kept number: n = 1 (run {self.RUN})",
            declared=None,
        )
        root = area.parent.parent
        report = root / "REPORT.md"
        self._discussed(report, area, "a look")
        text = report.read_text(encoding="utf-8")
        report.write_text(text.replace('why = "a look"', 'why = ""'), encoding="utf-8")
        code, out = self._gate(root, report)
        self.assertEqual(code, 1, out)
        self.assertIn(f"REPORT.md: line 2: the discussion of run {self.RUN}", out)
        self.assertIn("has no why", out)
        report.write_text(
            text.replace("not reported: a look", "not reported: a better look"),
            encoding="utf-8",
        )
        code, out = self._gate(root, report)
        self.assertEqual(code, 1, out)
        self.assertIn("its line differs from its head", out)

    def test_a_discussion_of_a_run_its_protocols_area_lacks_blocks(self):
        area = self._area(
            f"criterion-1 met · recorded: kept number: n = 1 (run {self.RUN})",
            declared=None,
        )
        root = area.parent.parent
        report = root / "REPORT.md"
        other = "2026-10-06T10-00-00_aa11"
        (root / "experiments" / "02-y" / "runs" / other).mkdir(parents=True)
        report.write_text(
            "\n".join(
                report_blocks.discussion_lines(
                    "experiments/01-x/PROTOCOL-x.md", other, "a look"
                )
            )
            + "\n",
            encoding="utf-8",
        )
        code, out = self._gate(root, report)
        self.assertEqual(code, 1, out)
        self.assertIn(
            f"experiments/01-x/PROTOCOL-x.md's area has no runs/{other}/", out
        )

    def test_numbers_beside_a_discussion_are_a_hint(self):
        """Static evidence: the paragraphs around a discussion are
        named when they state numbers; a number in another paragraph is only
        among the unsourced ones. Nothing blocks."""
        area = self._area(
            f"criterion-1 met · recorded: kept number: n = 1 (run {self.RUN})",
            declared=None,
        )
        root = area.parent.parent
        report = root / "REPORT.md"
        self._discussed(report, area, "adoption refused — leakage", "# Report\n")
        with report.open("a", encoding="utf-8") as f:
            f.write("Its AUC was 0.80 all the same.\n\nElsewhere 0.99 is stated.\n")
        self._reviewed(report, area)
        code, out = self._gate(root, report)
        self.assertEqual(code, 0, out)
        self.assertIn("REPORT.md: numbers on 1 line(s) beside a discussed run", out)
        self.assertIn("    REPORT.md:10: 0.80\n", out)
        self.assertIn("no assigned source found for the numbers on 2 line(s)", out)

    def test_a_discussion_of_a_declared_run_blocks(self):
        """ "not reported" beside a run a protocol declares as its result is
        a false claim the gate can read: the result block shows the number."""
        root, report = self._reported()
        with report.open("a", encoding="utf-8") as f:
            f.write(
                "\n".join(report_blocks.discussion_lines(P, self.RUN, "just a look"))
                + "\n"
            )
        code, out = self._gate(root, report)
        self.assertEqual(code, 1, out)
        self.assertIn(
            f"run {self.RUN} is discussed as not reported, but "
            f"experiments/01-x/PROTOCOL-x.md has adopted it as its result "
            f"(LAB-104 A number leaves the area only through its adoption)",
            out,
        )

    def test_discuss_refuses_a_declared_run_and_a_run_the_area_lacks(self):
        area = self._area(
            f"criterion-1 met · recorded: kept number: n = 1 (run {self.RUN})",
            declared=self.RUN,
        )
        text = (area / "PROTOCOL-x.md").read_text(encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "is the protocol's adopted result"):
            protocol_fill.discuss_into(text, area, "", P, self.RUN, "a look")
        other = "2026-10-06T10-00-00_aa11"
        with self.assertRaisesRegex(ValueError, f"no runs/{other}/"):
            protocol_fill.discuss_into(text, area, "", P, other, "a look")

    def test_discuss_needs_why_and_into(self):
        area = self._area(
            f"criterion-1 met · recorded: kept number: n = 1 (run {self.RUN})",
            declared=None,
        )
        proto = str(area / "PROTOCOL-x.md")
        for argv in (
            [proto, "--discuss", self.RUN, "--into", "R.md"],
            [proto, "--discuss", self.RUN, "--why", "x"],
            [proto, "--why", "x", "--into", "R.md"],
        ):
            with (
                contextlib.redirect_stderr(io.StringIO()),
                self.assertRaises(SystemExit),
            ):
                protocol_fill.main(argv)

    def test_discuss_writes_then_replaces_its_block_and_keeps_others(self):
        area = self._area(
            f"criterion-1 met · recorded: kept number: n = 1 (run {self.RUN})",
            declared=None,
        )
        root = area.parent.parent
        report = root / "REPORT.md"
        proto = str(area / "PROTOCOL-x.md")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(
                protocol_fill.main(
                    [
                        proto,
                        "--discuss",
                        self.RUN,
                        "--why",
                        "one",
                        "--into",
                        str(report),
                    ]
                ),
                0,
            )
            self.assertEqual(
                protocol_fill.main(
                    [
                        proto,
                        "--discuss",
                        self.RUN,
                        "--why",
                        "two",
                        "--into",
                        str(report),
                    ]
                ),
                0,
            )
        found = report_blocks.discussions(report.read_text(encoding="utf-8"))
        self.assertEqual([(d.run_id, d.why) for d in found], [(self.RUN, "two")])

    def test_discuss_with_a_control_character_writes_a_block_that_reads_back(self):
        """A DEL in `--why` is written as a head tomllib reads, so the next
        `--discuss` and the gate read the report. A lone surrogate is
        refused, nothing written, never a traceback."""
        area = self._area(
            f"criterion-1 met · recorded: kept number: n = 1 (run {self.RUN})",
            declared=None,
        )
        root = area.parent.parent
        report = root / "REPORT.md"
        proto = str(area / "PROTOCOL-x.md")

        def discuss(why: str) -> tuple[int, str]:
            err = io.StringIO()
            with (
                contextlib.redirect_stdout(io.StringIO()),
                contextlib.redirect_stderr(err),
            ):
                rc = protocol_fill.main(
                    [proto, "--discuss", self.RUN, "--why", why, "--into", str(report)]
                )
            return rc, err.getvalue()

        rc, err = discuss("bad \udcff byte")
        self.assertEqual(rc, 2, err)
        self.assertIn("--why: a lone surrogate U+DCFF", err)
        self.assertFalse(report.exists())
        for why in ("del\x7f one", "del\x7f two"):
            self.assertEqual(discuss(why), (0, ""))
        found = report_blocks.discussions(report.read_text(encoding="utf-8"))
        self.assertEqual(
            [(d.run_id, d.why) for d in found], [(self.RUN, "del\x7f two")]
        )

    def test_blocks_owed_names_each_declaring_protocol_once(self):
        other = "2026-10-08T10-00-00_cd34"
        cited = [(3, RUN), (5, RUN), (7, other), (9, "2026-10-09T10-00-00_ef56")]
        declaring = {RUN: [P], other: [P, "x/PROTOCOL-y.md"]}
        self.assertEqual(
            report_blocks.blocks_owed(cited, declaring, set()),
            [(3, RUN, P), (7, other, "x/PROTOCOL-y.md")],
        )
        self.assertEqual(
            report_blocks.blocks_owed(cited, declaring, {P}),
            [(7, other, "x/PROTOCOL-y.md")],
        )

    def test_a_run_change_names_the_new_run_and_into_replaces_the_block(self):
        """After a new run is adopted, the message names the new run and
        `--into` replaces the block: no second block beside the old one, no
        offer to adopt the old run again."""
        root, report = self._reported()
        area = root / "experiments" / "01-x"
        new = "2026-10-08T10-00-00_cd34"
        completed_run(area, new, metrics={"criterion_1_pass": False})
        proto = area / "PROTOCOL-x.md"
        text = proto.read_text(encoding="utf-8").replace(
            f'run = "{self.RUN}"', f'run = "{new}"'
        )
        proto.write_text(text, encoding="utf-8")
        _, out = self._gate(root, report)
        self.assertIn(f"the protocol has adopted run {new} now", out)
        self.assertNotIn(f" {self.RUN}` (it names what the", out)
        written, _ = protocol_fill.into_report(
            text, area, report.read_text(encoding="utf-8"), P
        )
        report.write_text(written, encoding="utf-8")
        self.assertEqual(
            [(b.run_id, b.body) for b in report_blocks.blocks(written)],
            [
                (
                    new,
                    "Question: does it hold?\n"
                    "Answer: criterion-1 holds on the one case.\n"
                    f"criterion-1 missed · recorded: kept number: n = 1 (run {new})",
                )
            ],
        )
        _, out = self._gate(root, report)
        self.assertNotIn("the result block of", out)

    def test_path_from_report_names_the_protocol_from_the_reports_directory(self):
        root = Path("/r")
        self.assertEqual(
            report_blocks.path_from_report(
                root / "experiments/01-x/PROTOCOL-x.md", root / "notes/R.md"
            ),
            "../experiments/01-x/PROTOCOL-x.md",
        )
        with self.assertRaisesRegex(ValueError, "whitespace"):
            report_blocks.path_from_report(root / "a b/PROTOCOL-x.md", root / "R.md")

    def test_an_untouched_report_reopens_nothing(self):
        root, report = self._reported()
        report.write_text("cites 2026-10-07T10-00-00_final\n", encoding="utf-8")
        self.assertEqual(self._gate(root), (0, ""))

    def test_into_refuses_without_a_declared_run(self):
        area = self._area(
            f"criterion-1 met · recorded: kept number: n = 1 (run {self.RUN})",
            declared=None,
        )
        text = (area / "PROTOCOL-x.md").read_text(encoding="utf-8")
        with self.assertRaisesRegex(
            ValueError, "no run adopted \\(\\[result\\] run\\)"
        ):
            protocol_fill.into_report(text, area, "", P)

    def test_the_two_step_commit_reaches_the_committed_report(self):
        """A REPORT.md citing the run can be committed while the protocol
        with the declaration stays unstaged, the protocol following in the
        next commit with the report untouched. A protocol whose declaration
        differs from HEAD's reaches the committed reports citing that run."""
        area = self._area(
            f"criterion-1 met · recorded: kept number: n = 1 (run {self.RUN})",
            declared=None,
            git=True,
        )
        root = area.parent.parent
        report = root / "REPORT.md"
        report.write_text(
            f"criterion_1_pass = True (run {self.RUN})\n", encoding="utf-8"
        )
        _git(root, "add", "REPORT.md")
        code, out = self._gate(root, report, staged=True)
        # step one: the answering run's number without the adoption — held
        # at this commit already
        self.assertEqual(code, 1, out)
        self.assertIn("the answering run of experiments/01-x/PROTOCOL-x.md", out)
        # step one as an exploration would write it passes
        self._discussed(report, area, "adoption pending")
        self._reviewed(report, area)
        # the review's record is evidence the commit carries with the report
        _git(root, "add", "REPORT.md", str(area / "audits"))
        code, out = self._gate(root, report, staged=True)
        self.assertEqual(code, 0, out)
        _git(root, "commit", "-qm", "report")
        # step two: the protocol declares the run; the report is untouched
        proto = area / "PROTOCOL-x.md"
        declaring = protocol_result.fill_result_run(
            proto.read_text(encoding="utf-8"), self.RUN
        )
        proto.write_text(declaring, encoding="utf-8")
        code, out = self._gate(root, proto)  # the stop hears it first…
        self.assertEqual(code, 1, out)
        _git(root, "add", str(proto))
        code, out = self._gate(root, proto, staged=True)  # …the commit holds
        self.assertEqual(code, 1, out)
        self.assertIn(
            "═══ report-check REPORT.md (a committed report citing a run "
            "PROTOCOL-x.md newly adopts as its result) ═══",
            out,
        )
        self.assertIn(
            f"REPORT.md: line 4: cites run {self.RUN}, the adopted result of "
            f"experiments/01-x/PROTOCOL-x.md, without its generated block",
            out,
        )
        self.assertIn(
            "is discussed as not reported, but experiments/01-x/PROTOCOL-x.md "
            "has adopted it as its result",
            out,
        )
        # the twin: the result block written into the report, the discussion
        # dropped,
        # staged with the protocol — one consistent commit — passes, the
        # report held once
        written, _ = protocol_fill.into_report(
            declaring, area, f"criterion_1_pass = True (run {self.RUN})\n", P
        )
        report.write_text(written, encoding="utf-8")
        _git(root, "add", "REPORT.md")
        code, out = self._gate(root, proto, report, staged=True)
        self.assertEqual(code, 0, out)
        self.assertEqual(out.count("═══ report-check REPORT.md"), 1)
        self.assertIn("(a report citing runs)", out)

    def test_the_twin_a_committed_report_with_its_block_passes_the_declaring_commit(
        self,
    ):
        """The consistent state reached the other way round: the committed
        report already carries the generated block of the run the staged
        protocol now declares — held, and clean. A protocol staged again
        with the declaration HEAD already holds reaches nothing."""
        area = self._area(
            f"criterion-1 met · recorded: kept number: n = 1 (run {self.RUN})",
            declared=None,
            git=True,
        )
        root = area.parent.parent
        proto = area / "PROTOCOL-x.md"
        declaring = protocol_result.fill_result_run(
            proto.read_text(encoding="utf-8"), self.RUN
        )
        written, _ = protocol_fill.into_report(declaring, area, "# Report\n\n", P)
        (root / "REPORT.md").write_text(written, encoding="utf-8")
        _git(root, "add", "REPORT.md")
        _git(root, "commit", "-qm", "report with its block")
        proto.write_text(declaring, encoding="utf-8")
        _git(root, "add", str(proto))
        code, out = self._gate(root, proto, staged=True)
        self.assertEqual(code, 0, out)
        self.assertIn("a committed report citing a run PROTOCOL-x.md newly", out)
        self.assertNotIn("without its generated block", out)
        _git(root, "commit", "-qm", "declared")
        proto.write_text(declaring + "\nmore prose\n", encoding="utf-8")
        _git(root, "add", str(proto))
        code, out = self._gate(root, proto, staged=True)
        self.assertEqual(code, 0, out)
        self.assertNotIn("REPORT.md", out)  # the declaration is HEAD's: nothing reached

    def _linked(self, git: bool = False) -> tuple[Path, Path]:
        """(the repo root, REPORT.md) where REPORT.md is a symbolic link to
        data/REPORT.md, the rendered report with its number retyped."""
        root, report = self._reported(git=git)
        (root / "data").mkdir()
        target = root / "data" / "REPORT.md"
        text = report.read_text(encoding="utf-8")
        target.write_text(
            text.replace("criterion-1 met", "criterion-1 missed"), encoding="utf-8"
        )
        report.unlink()
        report.symlink_to(Path("data") / "REPORT.md")
        return root, report

    def test_a_report_linked_into_data_is_refused_naming_the_copy(self):
        """The data/ test reads the link, not only what it resolves to, so
        the forged block behind it passes neither the stop nor the commit."""
        root, report = self._linked()
        code, out = self._gate(root, report, root / "data" / "REPORT.md")
        self.assertEqual(code, 1, out)
        self.assertIn("REPORT.md: a symbolic link to data/REPORT.md", out)
        self.assertIn("`rm REPORT.md && cp data/REPORT.md REPORT.md`", out)
        # the copy in its place is held as any report: the retyped number
        report.unlink()
        report.write_text(
            (root / "data" / "REPORT.md").read_text(encoding="utf-8"),
            encoding="utf-8",
        )
        code, out = self._gate(root, report)
        self.assertEqual(code, 1, out)
        self.assertNotIn("symbolic link", out)
        self.assertIn("differs from the protocol's rendering", out)

    def test_a_staged_link_is_refused_until_the_index_holds_the_copy(self):
        root, report = self._linked(git=True)
        _git(root, "add", "REPORT.md", "data/REPORT.md")
        code, out = self._gate(root, report, staged=True)
        self.assertEqual(code, 1, out)
        self.assertIn(
            "`rm REPORT.md && cp data/REPORT.md REPORT.md && git add REPORT.md`", out
        )
        # copied in the tree, not staged: the commit still carries the link
        report.unlink()
        report.write_text(
            (root / "data" / "REPORT.md").read_text(encoding="utf-8"),
            encoding="utf-8",
        )
        code, out = self._gate(root, report, staged=True)
        self.assertEqual(code, 1, out)
        self.assertIn("a symbolic link to data/REPORT.md", out)
        _git(root, "add", "REPORT.md")
        code, out = self._gate(root, report, staged=True)
        self.assertEqual(code, 1, out)
        self.assertNotIn("symbolic link", out)
        self.assertIn("differs from the protocol's rendering", out)

    def test_a_staged_chain_of_links_is_followed_and_refused(self):
        """REPORT.md -> B.md -> data/REPORT.md: the index holds two links;
        the report the chain ends at is read, and the first link refused.
        A chain in a circle reads as nothing, and stops."""
        root, report = self._linked(git=True)
        report.unlink()
        report.symlink_to("B.md")
        (root / "B.md").symlink_to(Path("data") / "REPORT.md")
        _git(root, "add", "REPORT.md", "B.md", "data/REPORT.md")
        code, out = self._gate(root, report, staged=True)
        self.assertEqual(code, 1, out)
        self.assertIn("REPORT.md: a symbolic link to B.md", out)
        own = root.resolve() / "REPORT.md"
        circle = {own: "B.md", root.resolve() / "B.md": "REPORT.md"}
        self.assertEqual(
            report_hold.report_entry(root, own, staged=True, index_links=circle),
            ("B.md", None),
        )

    def test_staged_reads_the_reports_own_entry_not_a_link_in_the_tree(self):
        """The index holds the retyped report as a file, the tree a link to
        a file that cites nothing: the commit carries the retyped number."""
        root, report = self._reported(git=True)
        text = report.read_text(encoding="utf-8")
        report.write_text(
            text.replace("criterion-1 met", "criterion-1 missed"), encoding="utf-8"
        )
        _git(root, "add", "REPORT.md")
        (root / "NOTE.md").write_text("nothing cited\n", encoding="utf-8")
        report.unlink()
        report.symlink_to("NOTE.md")
        code, out = self._gate(root, report, staged=True)
        self.assertEqual(code, 1, out)
        self.assertIn("differs from the protocol's rendering", out)

    def test_the_twin_a_link_that_cites_no_run_is_no_report(self):
        """CLAUDE.md -> AGENTS.md, as labkit-init stamps it, is no report:
        neither the stop nor the commit names it."""
        root, _ = self._reported(git=True)
        (root / "AGENTS.md").write_text("# Agents\n\nRead TODO.md.\n", encoding="utf-8")
        (root / "CLAUDE.md").symlink_to("AGENTS.md")
        _git(root, "add", "AGENTS.md", "CLAUDE.md")
        for staged in (False, True):
            code, out = self._gate(root, root / "CLAUDE.md", staged=staged)
            self.assertEqual((code, out), (0, ""))

    def test_a_link_to_a_held_report_is_read_where_the_report_lies(self):
        """CLAUDE.md -> AGENTS.md stays a link when AGENTS.md cites a run:
        a way out that replaces the link with a copy breaks the convention
        the twin above protects. A link ending at
        a place a report is held is no report itself: the file it points to
        is held where it lies. The twin: a link into data/ is refused
        (above)."""
        root, report = self._reported(git=True)
        (root / "AGENTS.md").write_text(
            report.read_text(encoding="utf-8"), encoding="utf-8"
        )
        (root / "CLAUDE.md").symlink_to("AGENTS.md")
        _git(root, "add", "AGENTS.md", "CLAUDE.md")
        for staged in (False, True):
            code, out = self._gate(root, root / "CLAUDE.md", staged=staged)
            self.assertEqual((code, out), (0, ""))
            code, out = self._gate(root, root / "AGENTS.md", staged=staged)
            self.assertNotIn("symbolic link", out)
            self.assertIn("AGENTS.md", out)

    def test_staged_reads_the_report_as_the_index_holds_it(self):
        root, report = self._reported(git=True)
        _git(root, "add", "REPORT.md")
        code, out = self._gate(root, report, staged=True)
        self.assertEqual(code, 0, out)
        # only the tree retypes the number: the commit carries the rendered block
        text = report.read_text(encoding="utf-8")
        report.write_text(
            text.replace("criterion-1 met", "criterion-1 missed"), encoding="utf-8"
        )
        self.assertEqual(self._gate(root, report, staged=True)[0], 0)
        _git(root, "add", "REPORT.md")
        code, out = self._gate(root, report, staged=True)
        self.assertEqual(code, 1, out)
        self.assertIn("differs from the protocol's rendering", out)


if __name__ == "__main__":
    unittest.main()
