"""protocol_block: the head is read exactly, and every malformed field is loud."""

import tomllib
import unittest

from labkit.formats import protocol_block
from protocol_fixture import PID, head
from labkit.formats import promises


class Head(unittest.TestCase):
    def test_reads_every_field(self):
        h = protocol_block.head(
            "# P\n"
            + head(
                repeat_cost="low",
                frozen=True,
                preflight_audit="2026-10-07 · 0 findings",
            )
        )
        self.assertEqual(
            (
                h.standard,
                h.id,
                h.type,
                h.repeat_cost,
                h.kind,
                h.frozen,
                h.preflight_audit,
            ),
            (
                "0.33",
                PID,
                "exploratory",
                "low",
                "compute",
                True,
                "2026-10-07 · 0 findings",
            ),
        )
        self.assertEqual(h.placeholders, [])

    def test_placeholders_read_as_none(self):
        h = protocol_block.head(
            head(
                id="<protocol-id>",
                type="<exploratory | confirmatory>",
                repeat_cost="<low | high>",
                kind="<compute | fit | apply>",
                preflight_audit="<date · scope sha>",
            )
        )
        self.assertEqual(
            (h.id, h.type, h.repeat_cost, h.kind, h.preflight_audit),
            (None, None, None, None, ""),
        )
        self.assertEqual(h.placeholders, ["id", "type", "repeat_cost", "kind"])

    def assertRejects(self, text: str, fragment: str):
        with self.assertRaises(protocol_block.BlockError) as cm:
            protocol_block.head(text)
        self.assertIn(fragment, str(cm.exception))

    def test_a_typo_in_a_choice_is_loud(self):
        # a typo is loud, never read as undeclared, i.e. as `high`
        self.assertRejects(
            head(repeat_cost="second"),
            "repeat_cost = 'second' — one of low, high",
        )
        self.assertRejects(head(type="measurement"), "type = 'measurement'")

    def test_frozen_must_be_a_boolean(self):
        self.assertRejects(
            head().replace("frozen = false", 'frozen = "yes"'), "true or false"
        )

    def test_malformed_id(self):
        self.assertRejects(head(id="p-XYZ"), "16 lowercase hex")

    def test_missing_and_unknown_fields(self):
        self.assertRejects(
            head().replace('repeat_cost = "high"\n', ""), "missing repeat_cost"
        )
        self.assertRejects(
            head().replace("frozen = false", "frozen = false\nowner = 'x'"),
            "unknown field(s) ['owner']",
        )
        self.assertRejects(
            head().replace("frozen = false", "frozen = false\nowner = 'x'"),
            "optional: report",
        )

    def test_the_report_is_optional_and_reads_back_normalised(self):
        """`report` registers the file that owes the protocol's result, so a
        REPORT.md whose run id is deleted does not pass the commit; absent,
        nothing is owed."""
        self.assertIsNone(protocol_block.head(head()).report)
        self.assertEqual(
            protocol_block.head(head(report="REPORT.md")).report, "REPORT.md"
        )
        self.assertEqual(
            protocol_block.head(head(report="./notes/../out/report.md")).report,
            "out/report.md",
        )
        self.assertEqual(protocol_block.head(head(report="REPORT.md")).placeholders, [])

    def test_a_report_outside_the_repo_a_protocol_or_not_markdown_is_refused(self):
        for value, fragment in (
            ("../REPORT.md", "inside the repository"),
            ("/tmp/REPORT.md", "inside the repository"),
            ("experiments/01-x/PROTOCOL-x.md", "a protocol is no report"),
            ("REPORT.txt", "a Markdown file"),
            ("", "relative to the repository root"),
        ):
            with self.subTest(value=value):
                self.assertRejects(head(report=value), fragment)
        self.assertRejects(
            head().replace("frozen = false", "frozen = false\nreport = 3"),
            "report = 3",
        )

    def test_other_standard_names_the_way_out(self):
        self.assertRejects(
            head().replace('"0.33"', '"0.18"'), "reproduced with the labkit release"
        )
        # a protocol with runs is never offered the conversion
        self.assertRejects(
            head().replace('"0.33"', '"0.18"'),
            "only a protocol not yet run may be updated",
        )

    def test_a_previous_standard_is_told_what_the_new_one_owes(self):
        """A 0.32 protocol is refused with the migration — the version, the
        type, a fit's or an apply's `[kept]` — and what 0.33 changes
        (LAB-004 Identifiers make the intent addressable, LAB-003 No run
        without an intent paragraph); a 0.31 one is told what 0.32 changed
        as well, a 0.30 one what 0.31 did, a 0.29 one to rename the field
        label."""
        first = 'from 0.30, 0.31 or 0.32: set standard = "0.33", state the `type`'
        newest = head().replace('"0.33"', '"0.32"')
        self.assertRejects(newest, first)
        self.assertRejects(newest, "give a fit or an apply the `[kept]` table")
        self.assertRejects(
            newest, "0.33 names the reported number in `[kept]` at every kind"
        )
        new = head().replace('"0.33"', '"0.31"')
        self.assertRejects(new, first)
        self.assertRejects(
            new, "0.32 keeps every run's start in a start file outside its directory"
        )
        self.assertRejects(
            new, "keeps a measurement that started counting when its record is missing"
        )
        self.assertRejects(head().replace('"0.33"', '"0.30"'), first)
        self.assertRejects(
            head().replace('"0.33"', '"0.30"'),
            "0.31 leaves not assessable only the promises a limitation names",
        )
        old = head().replace('"0.33"', '"0.29"')
        self.assertRejects(
            old,
            "from 0.24, 0.25, 0.26, 0.27, 0.28 or 0.29: that, and "
            'rename the field label "Noise ceiling → threshold" to "Noise floor → '
            'threshold"',
        )
        self.assertRejects(old, "0.30 names that field after the noise floor")
        self.assertRejects(
            head().replace('"0.33"', '"0.28"'),
            "0.29 owes the second auditor for a limitation that leaves a promise "
            "not assessable",
        )

    def test_no_block_or_no_table(self):
        self.assertRejects("# P\n- **Standard:** 0.16\n", "no [protocol] table")
        self.assertRejects(
            '```toml\n[[promise]]\nid = "criterion-1"\n```\n', "no [protocol] table"
        )

    def test_two_blocks(self):
        self.assertRejects(head() + head(), "exactly one")

    def test_invalid_toml(self):
        self.assertRejects("```toml\n[protocol\n```\n", "not valid TOML")


if __name__ == "__main__":
    unittest.main()


class TomlString(unittest.TestCase):
    """`toml_string` is the one writer of a TOML string labkit writes (a
    promise sentence, a finding's reason and effect). This table holds the
    writer itself, not only through its callers: every value reads back
    through tomllib unchanged and stays on one line, so the fence walker and
    the one-line decision regex never cut it."""

    TRICKY = (
        'a "quoted" word',
        "back\\slash",
        "ends with \\",
        "line\nbreak",
        "tab\there",
        "del\x7fx",
        "nel\x85x",
        "ls\u2028x and ps\u2029y",
        "émoji 🧪",
        "it's",
        "",
        " leading and trailing ",
        "#not a comment",
        "'''",
        '"""',
        "key = value",
    )

    def test_every_tricky_value_reads_back_on_one_line(self):
        for value in self.TRICKY:
            with self.subTest(value=value):
                written = protocol_block.toml_string(value)
                self.assertEqual(len(written.splitlines()), 1, written)
                self.assertEqual(tomllib.loads(f"x = {written}")["x"], value)

    def test_a_lone_surrogate_is_refused_with_the_cause(self):
        with self.assertRaisesRegex(ValueError, "lone surrogate U\\+D800.*UTF-8"):
            protocol_block.toml_string("bad \ud800 byte")


class OneLineString(unittest.TestCase):
    """`one_line_string` is the one pattern of a `key = <string>` line a
    rewrite in place replaces (a promise's sentence, a finding's decision):
    what it takes for one line, and that `head + toml_string(value) + tail`
    reads back as the new value."""

    PATTERN = protocol_block.one_line_string(r"(?P<key>status|reason)")

    def test_every_written_value_is_one_such_line_and_is_replaced_whole(self):
        for value in TomlString.TRICKY:
            with self.subTest(value=value):
                line = f"  reason = {protocol_block.toml_string(value)}  # why"
                m = self.PATTERN.match(line)
                assert m is not None, line
                self.assertEqual((m["key"], m["head"]), ("reason", "  reason = "))
                self.assertEqual(m["tail"], "  # why")
                new = m["head"] + protocol_block.toml_string("new") + m["tail"]
                self.assertEqual(tomllib.loads(new)["reason"], "new")

    def test_a_literal_string_is_one_line_too(self):
        m = self.PATTERN.match("status = 'open'")
        assert m is not None
        self.assertEqual((m["head"], m["tail"]), ("status = ", ""))

    def test_what_is_no_one_line_string_of_the_key_does_not_match(self):
        for line in (
            'reason = """opens a multi-line value',
            "reason = " + "'''opens a multi-line value",
            'reason = "never closed',
            'reason = "closed" and more',
            "reason = 3",
            'other = "value"',
            '# reason = "a comment"',
        ):
            with self.subTest(line=line):
                self.assertIsNone(self.PATTERN.match(line))


RUN = "2026-10-21T13-40-06_ad5f"


def with_result(block: str, body: str) -> str:
    """BLOCK with BODY appended inside its fence, before the closing ```."""
    k = block.rindex("```")
    return block[:k] + body.rstrip("\n") + "\n" + block[k:]


class DeclaredRun(unittest.TestCase):
    """`[result] run` is the one declaration that a protocol reports a
    number: absent while exploring, written by `protocol-fill --from-run`,
    exact or unreadable — a typed id that is no run id runlog writes is
    refused where it stands, not read as a citation the gates then chase."""

    def test_no_table_is_no_declaration(self):
        self.assertIsNone(protocol_block.declared_run(head(repeat_cost="low")))

    def test_the_declared_run_reads_back_and_leaves_head_and_promises_alone(self):
        plain = head(repeat_cost="low")
        text = with_result(plain, f'\n[result]\nrun = "{RUN}"\n')
        self.assertEqual(protocol_block.declared_run(text), RUN)
        self.assertEqual(protocol_block.head(text), protocol_block.head(plain))
        self.assertEqual(promises.block_stamp(text), promises.block_stamp(plain))

    def test_a_typed_id_an_unknown_key_and_a_scalar_are_refused_by_name(self):
        cases = (
            (
                '\n[result]\nrun = "2026-10-21T12-48-00_final"\n',
                "no run id runlog writes",
            ),
            (
                f'\n[result]\nrun = "{RUN}"\nreported = true\n',
                r"unknown field\(s\) \['reported'\]",
            ),
            ("\n[result]\n", "missing `run`"),
        )
        for body, said in cases:
            with self.subTest(body=body):
                with self.assertRaisesRegex(protocol_block.BlockError, said):
                    protocol_block.declared_run(
                        with_result(head(repeat_cost="low"), body)
                    )
        # a scalar `result = …` standing before the tables is no table
        scalar = head(repeat_cost="low").replace(
            "```toml\n", f'```toml\nresult = "{RUN}"\n', 1
        )
        with self.assertRaisesRegex(protocol_block.BlockError, "must be a table"):
            protocol_block.declared_run(scalar)


class ModelTable(unittest.TestCase):
    """`[model]` says a model is in the loop: the alias, the compared arms
    finalize holds to the run; absent is a computation or an estimator.
    Exact or unreadable, like the head."""

    def test_no_table_is_no_model(self):
        self.assertIsNone(protocol_block.model(head(repeat_cost="low")))

    def test_the_alias_and_the_arms_read_back(self):
        text = head(
            repeat_cost="low",
            model="haiku",
            arms={
                "before": ("register/profiles/b.toml", "bcec0c37236d", None),
                "after": (
                    "register/profiles/a.toml",
                    "1d4c79af596a",
                    "gpt-oss-20b-leguin",
                ),
            },
        )
        m = protocol_block.model(text)
        assert m is not None
        self.assertEqual(m.alias, "haiku")
        self.assertEqual(
            m.arms,
            {
                "before": protocol_block.Arm(
                    "register/profiles/b.toml", "bcec0c37236d", None
                ),
                "after": protocol_block.Arm(
                    "register/profiles/a.toml", "1d4c79af596a", "gpt-oss-20b-leguin"
                ),
            },
        )
        self.assertEqual(
            protocol_block.head(text),
            protocol_block.head(head(repeat_cost="low", kind="apply")),
        )
        self.assertEqual(
            promises.block_stamp(text), promises.block_stamp(head(repeat_cost="low"))
        )

    def test_the_stamps_placeholder_alias_is_a_model_without_a_name(self):
        m = protocol_block.model(
            head(repeat_cost="low", model="<alias from models.toml>")
        )
        assert m is not None
        self.assertIsNone(m.alias)
        self.assertEqual(m.arms, {})

    def test_malformed_tables_are_refused_by_name(self):
        cases = (
            ('\n[model]\nalias = ""\n', "non-empty string"),
            (
                '\n[model]\nalias = "haiku"\nmodel = "x"\n',
                r"unknown field\(s\) \['model'\]",
            ),
            ("\n[model]\narms = {}\n", "missing `alias`"),
            (
                '\n[model]\nalias = "haiku"\n[model.arms.before]\nprofile = "x.toml"\n',
                r"\[model.arms.before\]: missing `fingerprint`",
            ),
            (
                '\n[model]\nalias = "haiku"\n[model.arms.before]\nprofile = "x.toml"\nfingerprint = "zz"\n',
                "8 to 64 hex digits",
            ),
            ("\n[gate]\nlabels = []\n", "non-empty list"),
            ('\n[gate]\nlabels = ["a", 1]\n', "non-empty list"),
            ('\n[gate]\naccepts = ["a"]\n', r"unknown field\(s\) \['accepts'\]"),
        )
        for body, said in cases:
            with self.subTest(body=body):
                with self.assertRaisesRegex(protocol_block.BlockError, said):
                    text = with_result(head(repeat_cost="low"), body)
                    protocol_block.model(text)
                    protocol_block.declared_labels(text)

    def test_gate_labels_read_back_and_absent_is_none(self):
        self.assertIsNone(protocol_block.declared_labels(head(repeat_cost="low")))
        text = head(repeat_cost="low", labels=("causal", "not_causal"))
        self.assertEqual(protocol_block.declared_labels(text), ("causal", "not_causal"))
