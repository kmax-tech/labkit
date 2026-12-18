"""A run's model calls through labkit's backends (`model_calls`), recorded in
its record: the model is recorded before its first call and read again at the
end, a later run reads the stored answer and asks no model, the alias and the
endpoint are not in the key, the token cap in the record is the one sent, and
a model without a weights digest is asked every time.

The model is a stand-in ollama server (`ollama_fixture`): its request count
says whether a call reached a model.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import ollama_fixture
import repo_fixture
from models_fixture import serve

from labkit.core import answers, record
from labkit.run import llm, llm_specs, model_calls

AREA = "experiments/a"


def ollama_toml(url: str, alias: str = "o", model: str = "m") -> str:
    return f'[models.{alias}]\nbackend = "ollama"\nmodel = "{model}"\nendpoints = ["{url}"]\n'


class ModelCallsCase(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name).resolve() / "lab"
        (self.repo / AREA).mkdir(parents=True)
        (self.repo / AREA / "measure.py").write_text("print('measure')\n")
        (self.repo / ".gitignore").write_text("cache/\n")
        repo_fixture.init_repo(self.repo)
        repo_fixture.git(self.repo, "add", ".")
        repo_fixture.git(self.repo, "commit", "-q", "-m", "area")
        self.cache = self.repo / "cache" / "llm"
        self.server, self.url = ollama_fixture.start(self)
        self.toml = serve(self, ollama_toml(self.url))

    def open(self, *, replay: bool = False) -> model_calls.ModelCalls:
        folder = self.repo / AREA
        open_run = record.start_run(folder, folder / "measure.py", {}, {})
        return model_calls.ModelCalls(open_run, replay=replay, cache=self.cache)

    def lines(self, calls: model_calls.ModelCalls, name: str) -> list[dict]:
        path = calls.recorded.open_run.folder / name
        return [json.loads(line) for line in path.read_text().splitlines()]

    def models(self, calls: model_calls.ModelCalls) -> dict:
        path = calls.recorded.open_run.folder / answers.MODELS
        return json.loads(path.read_text())

    def asked_once_and_ended(self) -> model_calls.ModelCalls:
        calls = self.open()
        calls.complete("o", "Is this a fallacy?", temperature=0)
        calls.recorded.open_run.end({"accuracy": 0.5})
        return calls


class Rules(ModelCallsCase):
    def test_the_model_is_recorded_before_its_first_call_and_read_again_at_the_end(
        self,
    ) -> None:
        calls = self.open()
        self.assertFalse((calls.recorded.open_run.folder / answers.MODELS).exists())

        used = calls.complete("o", "Is this a fallacy?", temperature=0)

        self.assertEqual(self.server.chats, 1)
        assert used is not None
        self.assertEqual(
            (used.asked, used.answer.text, used.answer.reasoning, used.answer.stopped),
            (True, "the answer", "because", "stop"),
        )
        start = {"weights": "0123456789ab", "configuration": None, "version": None}
        self.assertEqual(
            self.models(calls)["o"],
            {
                "requested": {
                    "backend": "ollama",
                    "model": "m",
                    "endpoints": [self.url],
                },
                "reported_at_start": start,
                "reported_at_end": None,
            },
        )
        calls.recorded.open_run.end({"accuracy": 0.5})
        self.assertEqual(self.models(calls)["o"]["reported_at_end"], start)
        self.assertEqual(record.read_warnings(calls.recorded.open_run.folder), [])
        [answer] = self.lines(calls, answers.ANSWERS)
        self.assertEqual(answer["beside"]["usage"]["output_tokens"], 3)
        self.assertEqual(answer["beside"]["endpoint"], self.url)

    def test_a_later_run_reads_the_stored_answer_and_asks_no_model(self) -> None:
        first = self.asked_once_and_ended()
        later = self.open()

        used = later.complete("o", "Is this a fallacy?", temperature=0)

        self.assertEqual(self.server.chats, 1)
        assert used is not None
        self.assertEqual((used.asked, used.answer.text), (False, "the answer"))
        self.assertEqual(used.stored_by, first.recorded.open_run.run)
        self.assertEqual(record.read_warnings(later.recorded.open_run.folder), [])

    def test_weights_that_differ_at_the_end_are_a_warning_and_the_run_ends(
        self,
    ) -> None:
        calls = self.open()
        calls.complete("o", "Is this a fallacy?", temperature=0)
        self.server.digest = "sha256:ffffffffffff0000"

        calls.recorded.open_run.end({"accuracy": 0.5})

        [warning] = record.read_warnings(calls.recorded.open_run.folder)
        self.assertEqual((warning.kind, warning.about), (answers.SERVER_CHANGED, "o"))
        self.assertEqual(
            warning.values["changes"],
            ["the weights digest changed from 0123456789ab to ffffffffffff"],
        )
        self.assertEqual(
            self.models(calls)["o"]["reported_at_end"]["weights"], "ffffffffffff"
        )
        state = record.record_state(self.repo, calls.recorded.open_run.run)
        self.assertEqual(state.state, record.UNCHANGED)

    def test_a_model_without_a_weights_digest_is_asked_every_time_with_one_warning(
        self,
    ) -> None:
        self.server.digest = None
        llm._FROZEN.clear()
        calls = self.open()

        for _ in range(2):
            calls.complete("o", "Is this a fallacy?", temperature=0)

        self.assertEqual(self.server.chats, 2)
        self.assertFalse(list(self.cache.rglob("*.json")))
        [warning] = record.read_warnings(calls.recorded.open_run.folder)
        self.assertEqual((warning.kind, warning.about), (answers.WEIGHTS_UNKNOWN, "o"))
        self.assertIn("unavailable", warning.values["why"])
        self.assertIsNone(
            self.open(replay=True).complete("o", "Is this a fallacy?", temperature=0)
        )
        self.assertEqual(self.server.chats, 2)

    def test_the_alias_is_not_in_the_key_and_another_model_misses(self) -> None:
        self.asked_once_and_ended()
        self.toml.write_text(
            ollama_toml(self.url, "renamed") + ollama_toml(self.url, "other", "m2")
        )
        llm._FROZEN.clear()
        later = self.open()

        same = later.complete("renamed", "Is this a fallacy?", temperature=0)
        self.assertEqual(self.server.chats, 1)
        assert same is not None
        self.assertFalse(same.asked)

        self.server.model = "m2"
        other = later.complete("other", "Is this a fallacy?", temperature=0)
        self.assertEqual(self.server.chats, 2)
        assert other is not None
        self.assertTrue(other.asked)

    def test_the_token_cap_in_the_record_is_the_one_sent(self) -> None:
        calls = self.open()

        calls.complete("o", "Is this a fallacy?", temperature=0)
        calls.complete(
            "o", "Is this a fallacy?", temperature=0, max_tokens=llm.DEFAULT_MAX_TOKENS
        )
        calls.complete(
            "o", "Is this a fallacy?", temperature=0, max_tokens=64, stop=["\n"]
        )

        self.assertEqual(
            self.server.chats, 2, "no cap and the default cap are one call"
        )
        lines = self.lines(calls, answers.CALLS)
        self.assertEqual([line["max_tokens"] for line in lines], [512, 512, 64])
        self.assertEqual([line["stop"] for line in lines], [None, None, ["\n"]])

    def test_a_cli_version_that_differs_at_the_end_is_told_against_the_recorded_start(
        self,
    ) -> None:
        used = llm_specs.ClaudeCliSpec("c", "claude-x")
        with mock.patch.object(model_calls, "cli_version", lambda: "2.0"):
            start = model_calls.reported(used)
        with mock.patch.object(model_calls, "cli_version", lambda: "2.1"):
            at_end, changes = model_calls.reported_at_end(used, start)

        self.assertEqual((start["version"], at_end["version"]), ("2.0", "2.1"))
        self.assertEqual(changes, ["the CLI version changed from 2.0 to 2.1"])

    def test_a_run_with_a_sample_name_gets_answers_of_its_own(self) -> None:
        self.asked_once_and_ended()
        folder = self.repo / AREA
        repeated: list[model_calls.ModelCalls] = []
        for _ in range(2):
            open_run = record.start_run(folder, folder / "measure.py", {}, {})
            calls = model_calls.ModelCalls(open_run, cache=self.cache, sample="2")
            calls.complete("o", "Is this a fallacy?", temperature=0)
            calls.complete("o", "Is this a fallacy?", temperature=0, sample="g1")
            open_run.end({"accuracy": 0.5})
            repeated.append(calls)

        self.assertEqual(
            self.server.chats, 3, "the repetition asks anew, its second run reads"
        )
        lines = self.lines(repeated[1], answers.CALLS)
        self.assertEqual([line["sample"] for line in lines], ["2", "2/g1"])
        self.assertEqual([line["asked"] for line in lines], [False, False])
        with self.assertRaisesRegex(ValueError, "empty"):
            model_calls.ModelCalls(
                repeated[0].recorded.open_run, cache=self.cache, sample=""
            )

    def test_a_replay_returns_none_for_an_answer_the_cache_lacks(self) -> None:
        self.asked_once_and_ended()
        replayed = self.open(replay=True)

        self.assertIsNotNone(
            replayed.complete("o", "Is this a fallacy?", temperature=0)
        )
        self.assertIsNone(
            replayed.complete("o", "a prompt nobody asked", temperature=0)
        )
        self.assertEqual(self.server.chats, 1)

    def test_without_a_cache_folder_it_lies_under_the_lab_root(self) -> None:
        (self.repo / "models.toml").write_text(ollama_toml(self.url))
        folder = self.repo / AREA
        open_run = record.start_run(folder, folder / "measure.py", {}, {})

        calls = model_calls.ModelCalls(open_run)

        self.assertEqual(calls.recorded.cache, self.repo / "cache" / "llm")
        self.assertEqual((calls.recorded.cache / ".gitignore").read_text(), "*\n")


if __name__ == "__main__":
    unittest.main()
