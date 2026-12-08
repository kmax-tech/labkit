"""Tests for batch.Store — the resume logic decides WHICH items get scored,
so a silent break here changes a reported number without changing any metric.
"""

import json
import os
import socket
import fcntl
import signal
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # the package under test
from labkit.formats import runs  # noqa: E402
from labkit.run import batch  # noqa: E402

RECORDS = [{"id": f"item-{i}", "text": f"t{i}"} for i in range(5)]


#: a writer that appends one row, says LOCKED and holds its Store open
WRITER = (
    "import sys, time\n"
    f"sys.path.insert(0, {str(Path(__file__).resolve().parents[1])!r})\n"
    "from labkit.run import batch\n"
    "with batch.Store(sys.argv[1]) as store:\n"
    "    store.append({'id': 'item-0'})\n"
    "    print('LOCKED', flush=True)\n"
    "    time.sleep(60)\n"
)


class TestTheLockHolderIsToldByItsFlock(unittest.TestCase):
    """Is the lock's writer still writing? The Store holds its lock file's
    flock; the kernel tells, not the pid, which another process may reuse and
    so keep a dead run's lock "alive"
    (docs/notes/2026-11-04-liveness-and-wait.md). Real processes; only `ps`
    being unavailable is mocked."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.out = self.tmp / "out.jsonl"
        self.lock = self.out.with_suffix(".jsonl.lock")

    def _writer(self, *argv: str) -> subprocess.Popen:
        p = subprocess.Popen(
            [sys.executable, *argv, str(self.out)], cwd=self.tmp,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )  # fmt: skip
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        line = p.stdout.readline() if p.stdout else ""
        if line.strip() != "LOCKED":  # stderr read only then: it ends with the writer
            p.kill()
            self.fail(f"the writer did not lock: {p.communicate()[1]}")
        return p

    def _refusal(self) -> str:
        with self.assertRaises(SystemExit) as ctx:
            batch.Store(self.out).__enter__()
        return str(ctx.exception)

    def _killed_writer(self) -> int:
        script = self.tmp / "01_measure.py"
        script.write_text(WRITER, encoding="utf-8")
        p = self._writer(str(script))
        p.send_signal(signal.SIGKILL)
        p.wait()
        self.assertTrue(self.lock.exists())  # a killed writer leaves its lock
        return p.pid

    def test_a_live_writer_holds_its_lock_with_or_without_ps(self):
        script = self.tmp / "01_measure.py"
        script.write_text(WRITER, encoding="utf-8")
        p = self._writer(str(script))
        why = self._refusal()
        self.assertIn(f"its writer (pid {p.pid} when it took the lock)", why)
        self.assertIn("still holds it", why)
        self.assertIn("never delete its lock", why)
        with unittest.mock.patch.object(runs, "_command_of", lambda pid: None):
            self.assertIn("still holds it", self._refusal())

    def test_a_live_writer_started_with_dash_m_holds_its_lock(self):
        """`python -m pkg.mod` records `mod.py`, which its command line does
        not name: a check of pid and script would call it dead."""
        pkg = self.tmp / "probe_pkg"
        pkg.mkdir()
        (pkg / "__init__.py").write_text("", encoding="utf-8")
        (pkg / "measure.py").write_text(WRITER, encoding="utf-8")
        self._writer("-m", "probe_pkg.measure")
        self.assertIn("still holds it", self._refusal())

    def test_a_killed_writers_lock_is_stale_and_the_output_resumes(self):
        pid = self._killed_writer()
        why = self._refusal()
        self.assertIn(f"its writer (pid {pid} when it took the lock) ended", why)
        self.assertIn("the lock is stale", why)
        with unittest.mock.patch.object(runs, "_command_of", lambda pid: None):
            self.assertIn("the lock is stale", self._refusal())
        # the way out it names: delete it, start again — the output resumes
        self.lock.unlink()
        with batch.Store(self.out) as s:
            self.assertEqual(
                [r["id"] for r in s.pending(RECORDS)], [r["id"] for r in RECORDS[1:]]
            )

    def test_a_free_lock_from_another_host_advises_no_deletion(self):
        """A shared file system may not carry a flock across hosts: free
        here says nothing of a writer on the host the line names
        (`attempts.alive_of` answers None for another host too)."""
        self._killed_writer()
        line = self.lock.read_text(encoding="utf-8")
        here = f"host {socket.gethostname()}"
        self.assertIn(here, line)
        self.lock.write_text(line.replace(here, "host elsewhere"), encoding="utf-8")
        why = self._refusal()
        self.assertIn("took it on host elsewhere", why)
        self.assertNotIn("stale", why)
        self.assertTrue(self.lock.exists())

    def test_an_empty_lock_a_process_holds_is_waited_for(self):
        """A writer cut between creating the lock and writing its line, or a
        reader in that instant: the kernel still tells while it is held."""
        self.lock.parent.mkdir(parents=True, exist_ok=True)
        with self.lock.open("wb") as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            self.assertIn("still holds it", self._refusal())
        why = self._refusal()  # released, still empty: no deletion advised
        self.assertIn("cannot be told from it", why)
        self.assertNotIn("stale", why)

    def test_a_dead_writers_pid_reused_by_another_process_is_stale(self):
        self._killed_writer()
        other = subprocess.Popen(["sleep", "60"])
        self.addCleanup(other.wait)
        self.addCleanup(other.kill)
        line = self.lock.read_text(encoding="utf-8")
        self.lock.write_text(
            f"pid {other.pid} " + line.split(" ", 2)[2], encoding="utf-8"
        )
        os.kill(other.pid, 0)  # the pid the lock names exists
        why = self._refusal()
        self.assertIn("the lock is stale", why)
        self.assertNotIn("still holds it", why)
        with unittest.mock.patch.object(runs, "_command_of", lambda pid: None):
            self.assertIn("the lock is stale", self._refusal())


class TestStore(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.out = self.tmp / "out.jsonl"

    def test_pending_is_everything_when_empty(self):
        with batch.Store(self.out) as s:
            self.assertEqual(
                [r["id"] for r in s.pending(RECORDS)], [r["id"] for r in RECORDS]
            )

    def test_pending_skips_written_ids_and_keeps_input_order(self):
        with batch.Store(self.out) as s:
            s.append({"id": "item-1", "ps": 0.5})
            s.append({"id": "item-3", "ps": 0.1})
        with batch.Store(self.out) as s:
            self.assertEqual(
                [r["id"] for r in s.pending(RECORDS)], ["item-0", "item-2", "item-4"]
            )

    def test_append_flushes_each_record(self):
        with batch.Store(self.out) as s:
            s.append({"id": "item-0"})
            # readable from another handle before the block closes
            self.assertEqual(len(self.out.read_text().splitlines()), 1)

    def test_truncated_last_line_is_skipped_and_redone(self):
        self.out.write_text('{"id": "item-0"}\n{"id": "item-1"\n', encoding="utf-8")
        with batch.Store(self.out) as s:
            self.assertEqual(s.done_ids(), ["item-0"])
            self.assertIn("item-1", [r["id"] for r in s.pending(RECORDS)])

    def test_second_writer_is_refused_while_locked(self):
        with batch.Store(self.out):
            with self.assertRaises(SystemExit) as ctx:
                batch.Store(self.out).__enter__()
        # the holder (this process) is alive: the refusal says so itself
        self.assertIn("still holds it", str(ctx.exception))
        self.assertIn("never delete its lock", str(ctx.exception))

    def test_a_lock_that_names_no_held_flock_advises_no_deletion(self):
        """A lock line without the flock marker (an earlier labkit's, or
        written by hand) holds nothing to test: its pid decides nothing, and
        no deletion is advised."""
        lock = self.out.with_suffix(".jsonl.lock")
        lock.write_text("pid 99999999 · 2026-11-01T01:00:00 · x.py\n", encoding="utf-8")
        with self.assertRaises(SystemExit) as ctx:
            batch.Store(self.out).__enter__()
        self.assertIn("cannot be told from it", str(ctx.exception))
        self.assertIn("delete it only when", str(ctx.exception))
        self.assertNotIn("stale", str(ctx.exception))
        self.assertTrue(lock.exists())  # never removed by the refusal

    def test_the_lock_line_names_its_flock(self):
        with batch.Store(self.out):
            line = self.out.with_suffix(".jsonl.lock").read_text(encoding="utf-8")
        fields = line.split(" · ")
        self.assertRegex(fields[0], r"^pid \d+$")
        self.assertEqual(fields[2], batch.LOCK_HELD_BY)
        self.assertEqual(fields[3], f"host {socket.gethostname()}")

    def test_lock_is_released_after_the_block(self):
        with batch.Store(self.out):
            pass
        with batch.Store(self.out):  # would raise if the lock survived
            pass

    def test_lock_is_released_when_the_block_raises(self):
        with self.assertRaises(ValueError):
            with batch.Store(self.out):
                raise ValueError("boom")
        self.assertFalse(self.out.with_suffix(".jsonl.lock").exists())

    def test_append_outside_the_block_raises(self):
        s = batch.Store(self.out)
        with self.assertRaises(RuntimeError):
            s.append({"id": "item-0"})

    def test_status_counts_done_missing_and_stray(self):
        with batch.Store(self.out) as s:
            s.append({"id": "item-0"})
            s.append({"id": "not-in-input"})
            st = s.status(RECORDS)
        self.assertEqual(st["total"], 5)
        self.assertEqual(st["done"], 2)
        self.assertEqual(st["missing"], 4)
        self.assertEqual(st["stray"], ["not-in-input"])
        self.assertNotIn("duplicate", st)

    def test_status_names_a_duplicate_that_a_missing_item_would_hide(self):
        # 4 rows for 4 ids would look whole; item-3 is missing, item-0 doubled
        with batch.Store(self.out) as s:
            for i in (0, 0, 1, 2):
                s.append({"id": f"item-{i}"})
            st = s.status(RECORDS[:4])
        self.assertEqual(st["missing_ids"], ["item-3"])
        self.assertEqual(st["duplicate"], ["item-0"])

    def test_custom_id_key(self):
        recs = [{"uid": "a"}, {"uid": "b"}]
        with batch.Store(self.out, id_key="uid") as s:
            s.append({"uid": "a"})
            self.assertEqual([r["uid"] for r in s.pending(recs)], ["b"])

    def test_records_roundtrip_keeps_unicode(self):
        with batch.Store(self.out) as s:
            s.append({"id": "item-0", "text": "Prämisse — „obwohl“"})
        self.assertEqual(
            json.loads(self.out.read_text())["text"], "Prämisse — „obwohl“"
        )


if __name__ == "__main__":
    unittest.main()


class TestProvenanceStamp(unittest.TestCase):
    """Per-row provenance: a copied/filtered output file loses its
    runs.tsv join and goes silent about what produced it — the _prov stamp
    keeps every row self-contained (run pointer, model@digest, endpoint)."""

    def setUp(self):
        import tempfile

        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name) / "out.jsonl"

    def tearDown(self):
        self.tmp.cleanup()

    def test_static_prov_is_stamped_on_every_row(self):
        with batch.Store(self.out, prov={"run": "r1", "model": "m@abc"}) as s:
            s.append({"id": "a", "p": 1})
        row = json.loads(self.out.read_text().splitlines()[0])
        self.assertEqual(row["_prov"], {"run": "r1", "model": "m@abc"})

    def test_callable_values_are_evaluated_per_append(self):
        state = {"url": "server-A"}
        with batch.Store(self.out, prov={"endpoint": lambda: state["url"]}) as s:
            s.append({"id": "a"})
            state["url"] = "server-B"
            s.append({"id": "b"})
        rows = [json.loads(ln) for ln in self.out.read_text().splitlines()]
        self.assertEqual(rows[0]["_prov"]["endpoint"], "server-A")
        self.assertEqual(rows[1]["_prov"]["endpoint"], "server-B")

    def test_without_prov_nothing_changes(self):
        with batch.Store(self.out) as s:
            s.append({"id": "a"})
        self.assertNotIn("_prov", json.loads(self.out.read_text().splitlines()[0]))

    def test_explicit_prov_in_record_wins(self):
        with batch.Store(self.out, prov={"run": "r1"}) as s:
            s.append({"id": "a", "_prov": {"run": "older"}})
        row = json.loads(self.out.read_text().splitlines()[0])
        self.assertEqual(row["_prov"], {"run": "older"})


class DamagedFile(unittest.TestCase):
    """Only a torn LAST line is an interrupted write; a broken line mid-file
    is refused with its line, never skipped with the rows after it kept."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.out = Path(self.tmp.name) / "out.jsonl"

    def test_a_broken_line_mid_file_raises_with_its_line(self):
        self.out.write_text('{"id": "a"}\n{broken}\n{"id": "b"}\n', encoding="utf-8")
        with self.assertRaises(ValueError) as cm:
            batch.Store(self.out).records()
        self.assertIn("out.jsonl:2", str(cm.exception))

    def test_resume_cuts_a_torn_tail_before_appending(self):
        self.out.write_text(
            '{"id": "a"}\n{"id": "b"', encoding="utf-8"
        )  # killed mid-write
        with batch.Store(self.out) as s:
            s.append({"id": "b"})
        self.assertEqual([r["id"] for r in batch.Store(self.out).records()], ["a", "b"])

    def test_a_cut_that_is_interrupted_leaves_the_file_as_it_was(self):
        # the kept rows are written whole or not at all (`files.write_atomic`):
        # a rewrite in place that dies half-way would leave fewer rows than
        # the file held
        from unittest import mock

        before = '{"id": "a"}\n{"id": "b"'
        self.out.write_text(before, encoding="utf-8")
        write_text = Path.write_text

        def killed(target, text, **kwargs):
            # the write dies after its first bytes
            write_text(target, text[:3], **kwargs)
            raise KeyboardInterrupt

        with (
            mock.patch.object(Path, "write_text", killed),
            self.assertRaises(KeyboardInterrupt),
        ):
            with batch.Store(self.out):
                pass
        self.assertEqual(self.out.read_bytes().decode("utf-8"), before)
        self.assertEqual(
            [p.name for p in self.out.parent.iterdir() if ".tmp" in p.name], []
        )

    def test_resume_after_a_whole_last_line_without_newline(self):
        self.out.write_text('{"id": "a"}', encoding="utf-8")
        with batch.Store(self.out) as s:
            s.append({"id": "b"})
        self.assertEqual([r["id"] for r in batch.Store(self.out).records()], ["a", "b"])

    def test_a_failed_open_leaves_no_lock_behind(self):
        self.out.write_text('{"id": "a"}\n{broken}\n{"id": "b"}\n', encoding="utf-8")
        with self.assertRaises(ValueError):
            with batch.Store(self.out):
                pass
        self.assertFalse(self.out.with_suffix(".jsonl.lock").exists())
        self.out.write_text('{"id": "a"}\n', encoding="utf-8")  # repaired
        with batch.Store(self.out) as s:  # would be refused by our own lock
            s.append({"id": "b"})


class StoreInstrument(unittest.TestCase):
    """Resume by id alone would let a new prompt keep the old prompt's
    answers. With `instrument`, every
    row carries it and a resume refuses rows of another."""

    A = {"prompt_sha": "aaaaaaaaaaaa", "model": "haiku"}

    def _with_rows(self, instrument: dict | None) -> Path:
        out = Path(tempfile.mkdtemp()) / "rows.jsonl"
        with batch.Store(out, instrument=instrument) as store:
            store.append({"id": "x:1", "answer": "Yes"})
        return out

    def test_the_same_instrument_resumes_and_rows_carry_it(self):
        out = self._with_rows(self.A)
        with batch.Store(out, instrument=self.A) as store:
            todo = list(store.pending([{"id": "x:1"}, {"id": "x:2"}]))
        self.assertEqual([r["id"] for r in todo], ["x:2"])
        self.assertEqual(batch.Store(out).records()[0]["_instrument"], self.A)

    def test_another_instrument_or_none_is_refused(self):
        for written in ({**self.A, "prompt_sha": "bbbbbbbbbbbb"}, None):
            with self.subTest(written=written):
                out = self._with_rows(written)
                with batch.Store(out, instrument=self.A) as store:
                    with self.assertRaises(batch.InstrumentError) as cm:
                        list(store.pending([{"id": "x:2"}]))
                self.assertIn("new output file", str(cm.exception))

    def test_the_instrument_compares_as_stored_not_by_python_equality(self):
        """`True == 1` in Python, but a row stored with `1` was measured with
        another instrument; a tuple comes back from the file as a list and is
        still the same one."""
        written = {**self.A, "deterministic": 1}
        out = self._with_rows(written)
        with batch.Store(out, instrument={**self.A, "deterministic": True}) as store:
            with self.assertRaises(batch.InstrumentError):
                list(store.pending([{"id": "x:2"}]))
        stops = {**self.A, "stops": ("a", "b")}
        out = self._with_rows(stops)
        with batch.Store(out, instrument=stops) as store:
            todo = list(store.pending([{"id": "x:1"}, {"id": "x:2"}]))
        self.assertEqual([r["id"] for r in todo], ["x:2"])

    def test_every_row_carries_the_instrument_as_it_was_given(self):
        """The instrument is copied whole at construction: a shallow copy
        would share its inner dicts with the caller, and changed after
        construction, later rows would carry another stamp than earlier ones,
        while the resume compares against the first."""
        given = {"model": {"alias": "haiku"}, "prompt_sha": "a"}
        out = Path(tempfile.mkdtemp()) / "rows.jsonl"
        with batch.Store(out, instrument=given) as store:
            store.append({"id": "x:1"})
            given["model"]["alias"] = "opus"
            store.append({"id": "x:2"})
        stamps = [r["_instrument"] for r in batch.Store(out).records()]
        self.assertEqual(stamps, [{"model": {"alias": "haiku"}, "prompt_sha": "a"}] * 2)

    def test_an_instrument_json_cannot_hold_is_refused_at_construction(self):
        out = Path(tempfile.mkdtemp()) / "rows.jsonl"
        with self.assertRaises(TypeError) as cm:
            batch.Store(out, instrument={"model": object()})
        self.assertIn("instrument", str(cm.exception))

    def test_without_an_instrument_nothing_changes(self):
        out = self._with_rows(None)
        with batch.Store(out) as store:
            self.assertEqual(len(list(store.pending([{"id": "x:2"}]))), 1)


class TestWriteDatasetLegend(unittest.TestCase):
    """The `_meta` header is what a reader opens first; the prepare template
    stamps `about` and the gold legend as `TODO: …`, and a dataset written
    with them is refused."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.out = self.tmp / "x_v1.jsonl"
        self.rows = [{"id": "a", "text": "t", "gold": "causal"}]
        self.fields = {
            "id": "unique per row",
            "text": "the item",
            "gold": "causal | not_causal",
        }

    def test_a_filled_legend_is_written_with_its_header(self):
        batch.write_dataset(
            self.out,
            self.rows,
            about="one claim per row",
            fields=self.fields,
            producer="t",
        )
        first = json.loads(self.out.read_text(encoding="utf-8").splitlines()[0])
        self.assertEqual(first["_meta"]["about"], "one claim per row")

    def test_the_stamped_todo_is_refused_and_nothing_is_written(self):
        with self.assertRaisesRegex(
            ValueError, "about still reads 'TODO: one sentence"
        ):
            batch.write_dataset(
                self.out,
                self.rows,
                about="TODO: one sentence — what one row is",
                fields=self.fields,
                producer="t",
            )
        legend = dict(self.fields, gold="TODO: every gold value spelled out")
        with self.assertRaisesRegex(ValueError, r"fields\['gold'\] still reads"):
            batch.write_dataset(
                self.out,
                self.rows,
                about="one claim per row",
                fields=legend,
                producer="t",
            )
        self.assertFalse(self.out.exists())
