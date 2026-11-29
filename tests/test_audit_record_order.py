"""The audit records and failed attempts of an area in the order they were
written: minute, then the number `_create` gave within the minute — not by
name, which sorts `-2` and `-3` before the minute's first file and reads the
newest failed attempt as the oldest.

    .venv/bin/python -m pytest tests/test_audit_record_order.py
"""

from __future__ import annotations

import tempfile
import time
import unittest
from pathlib import Path

from labkit.formats import audit_records, findings
from labkit.formats import failed_attempts
from protocol_fixture import protocol_id_of, registration_of  # noqa: E402

NOW = time.mktime((2026, 10, 20, 14, 3, 0, 0, 0, -1))


class WrittenOrder(unittest.TestCase):
    def setUp(self) -> None:
        self.area = Path(tempfile.mkdtemp())

    def test_three_failed_attempts_of_one_minute_read_in_the_order_written(
        self,
    ) -> None:
        for n in (1, 2, 3):
            failed_attempts.write_failed(
                self.area,
                "preflight",
                "opus",
                "s" * 12,
                "b" * 12,
                failed_attempts.ATTEMPT_TIMEOUT_S,
                f"attempt {n}",
                "labkit-audit x",
                prompt_sha="p" * 12,
                cause="unavailable",
                now=NOW,
            )
        self.assertEqual(
            [f.error for f in failed_attempts.failed_attempts(self.area)],
            ["attempt 1", "attempt 2", "attempt 3"],
        )
        newest = failed_attempts.audit_unavailable(
            self.area, "s" * 12, "preflight", "b" * 12
        )
        assert newest is not None
        self.assertEqual(newest.error, "attempt 3")

    def test_records_of_one_minute_read_in_the_order_written(self) -> None:
        for n in (1, 2, 3, 10):
            audit_records.write(
                self.area,
                "preflight",
                "opus",
                f"{n:012d}",
                "b" * 12,
                (0, 0, 0),
                [],
                now=NOW,
                registration=registration_of(self.area),
                protocol_id=protocol_id_of(self.area),
            )
        self.assertEqual(
            [r.scope_sha for r in audit_records.area_records(self.area)],
            [f"{n:012d}" for n in (1, 2, 3, 10)],
        )

    def test_a_file_of_another_name_is_said_not_placed(self) -> None:
        (self.area / "audits").mkdir()
        (self.area / "audits" / "my-notes.toml").write_text("x = 1\n")
        with self.assertRaisesRegex(findings.FindingsError, "my-notes.toml"):
            audit_records.area_records(self.area)


class Counts(unittest.TestCase):
    """A count is a non-negative integer, held alike on write and read:
    `blockers = -1` is refused, never passed to the coverage check."""

    def setUp(self) -> None:
        self.area = Path(tempfile.mkdtemp())

    def test_a_negative_count_is_refused_on_write(self) -> None:
        for verdict in ((-1, 0, 0), (0, -2, 0), (0, 0, -3)):
            with self.subTest(verdict=verdict):
                with self.assertRaisesRegex(ValueError, "non-negative"):
                    audit_records.write(
                        self.area,
                        "preflight",
                        "opus",
                        "s" * 12,
                        "b" * 12,
                        verdict,
                        [],
                        now=NOW,
                        registration=registration_of(self.area),
                        protocol_id=protocol_id_of(self.area),
                    )

    def test_a_negative_count_is_refused_on_read(self) -> None:
        path = audit_records.write(
            self.area,
            "preflight",
            "opus",
            "s" * 12,
            "b" * 12,
            (0, 0, 0),
            [],
            now=NOW,
            registration=registration_of(self.area),
            protocol_id=protocol_id_of(self.area),
        )
        path.write_text(path.read_text().replace("blockers = 0", "blockers = -1"))
        with self.assertRaisesRegex(findings.FindingsError, "non-negative"):
            audit_records.area_records(self.area)

    def test_twin_zero_counts_write_and_read(self) -> None:
        audit_records.write(
            self.area,
            "preflight",
            "opus",
            "s" * 12,
            "b" * 12,
            (0, 0, 2),
            [],
            now=NOW,
            registration=registration_of(self.area),
            protocol_id=protocol_id_of(self.area),
        )
        self.assertEqual(len(audit_records.area_records(self.area)), 1)


if __name__ == "__main__":
    unittest.main()
