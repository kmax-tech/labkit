"""Model answers in the record of a run (labkit/core/answers.py): the four files,
the cache, the warnings and what comes back with a number. No model is asked:
each test hands in the function that answers."""

import io
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
import repo_fixture

from labkit.core import answers, command, record
from labkit.core.answers import ModelAnswer, Answers, CallToModel, Reply
from labkit.core.record import NumberRefused, RecordError, RunRef

AREA = "experiments/a"
REQUESTED = {"backend": "ollama", "model": "m:latest", "endpoints": ["http://h:1"]}
REPORTED = {"weights": "abc123", "configuration": None, "version": "0.9"}


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A repository with one area and one script, committed; the cache is ignored."""
    root = tmp_path / "lab"
    (root / AREA).mkdir(parents=True)
    (root / AREA / "measure.py").write_text("print('measure')\n")
    (root / ".gitignore").write_text("cache/\n")
    repo_fixture.init_repo(root)
    repo_fixture.git(root, "add", ".")
    repo_fixture.git(root, "commit", "-q", "-m", "area")
    return root


def _open(repo: Path, *, replay: bool = False) -> Answers:
    """A started run with the model `m` recorded."""
    folder = repo / AREA
    open_run = record.start_run(folder, folder / "measure.py", {}, {})
    opened = Answers(open_run, repo / "cache" / "llm", replay=replay)
    opened.add_model("m", REQUESTED, REPORTED)
    return opened


def _call(prompt: str = "Is this a fallacy?", **changed) -> CallToModel:
    return CallToModel(
        model="m", answering={"model": "m@abc123"}, prompt=prompt, **changed
    )


def _says(text: str, counter: list[int] | None = None):
    """A function that answers `text` as a model would, counting its calls in `counter`."""

    def ask() -> Reply:
        if counter is not None:
            counter.append(1)
        return Reply(
            ModelAnswer(text, "because", "stop"), {"usage": {"output_tokens": 3}}
        )

    return ask


def _never() -> Reply:
    raise AssertionError("the model was asked")


def _lines(run_folder: Path, name: str) -> list[dict]:
    path = run_folder / name
    return (
        [json.loads(line) for line in path.read_text().splitlines()]
        if path.exists()
        else []
    )


def _finished_run_that_asked(repo: Path, prompt: str = "Is this a fallacy?") -> RunRef:
    opened = _open(repo)
    opened.complete(_call(prompt), _says("yes"))
    opened.open_run.end({"accuracy": 0.5})
    return opened.open_run.run


def test_an_answer_of_the_model_lies_in_the_run_folder_with_its_prompt(
    repo: Path,
) -> None:
    opened = _open(repo)

    used = opened.complete(_call(system="Be brief.", temperature=0.0), _says("yes"))

    folder = opened.open_run.folder
    assert used is not None and used.asked and used.answer.text == "yes"
    [prompt] = _lines(folder, answers.PROMPTS)
    assert (prompt["system"], prompt["prompt"]) == ("Be brief.", "Is this a fallacy?")
    [answer] = _lines(folder, answers.ANSWERS)
    assert (answer["text"], answer["reasoning"], answer["stopped"]) == (
        "yes",
        "because",
        "stop",
    )
    assert (
        answer["prompt"]
        == prompt["sha256"]
        == answers.prompt_checksum("Be brief.", "Is this a fallacy?")
    )
    assert answer["beside"] == {"usage": {"output_tokens": 3}}
    [line] = _lines(folder, answers.CALLS)
    assert line["key"] == answer["key"] == used.key
    assert line["answer"] == answer["sha256"] == answers.answer_checksum(used.answer)
    assert (line["asked"], line["temperature"], line["stored_by"]) == (True, 0.0, None)
    assert "prompt" not in line and "Is this" not in json.dumps(line)


def test_a_prompt_is_written_once_for_several_answers(repo: Path) -> None:
    opened = _open(repo)

    for sample in ("g1", "g2"):
        opened.complete(_call(sample=sample), _says(f"answer {sample}"))
    opened.complete(_call(redraw=1), _says("again"))

    folder = opened.open_run.folder
    assert len(_lines(folder, answers.PROMPTS)) == 1
    assert len(_lines(folder, answers.ANSWERS)) == 3
    assert len({line["key"] for line in _lines(folder, answers.CALLS)}) == 3


def test_the_key_changes_with_what_changes_the_answer_and_not_with_the_models_name() -> (
    None
):
    base = _call()

    assert answers.key_of(base) == answers.key_of(
        CallToModel("other name", base.answering, base.prompt)
    )
    different = [
        _call("another prompt"),
        _call(system="s"),
        _call(temperature=0.7),
        _call(max_tokens=10),
        _call(stop=("\n",)),
        _call(raw=True),
        _call(sample="g1"),
        _call(redraw=1),
        CallToModel("m", {"model": "m@other"}, base.prompt),
    ]
    assert (
        len({answers.key_of(call) for call in [base, *different]}) == len(different) + 1
    )
    with pytest.raises(ValueError, match="sample"):
        answers.key_of(_call(sample=""))
    with pytest.raises(ValueError, match="redraw"):
        answers.key_of(_call(redraw=-1))


def test_the_checksum_of_an_answer_is_over_text_reasoning_and_why_it_stopped() -> None:
    checksums = {
        answers.answer_checksum(answer)
        for answer in (
            ModelAnswer("yes"),
            ModelAnswer("yes", "because"),
            ModelAnswer("yes", "", "length"),
            ModelAnswer("no"),
        )
    }

    assert len(checksums) == 4
    assert answers.answer_checksum(
        ModelAnswer("yes", "", None)
    ) == answers.answer_checksum(ModelAnswer("yes"))


def test_a_later_run_reads_the_answer_and_holds_the_run_that_stored_it(
    repo: Path,
) -> None:
    first = _finished_run_that_asked(repo)
    later = _open(repo)

    used = later.complete(_call(), _never)

    folder = later.open_run.folder
    assert used is not None and not used.asked and used.answer.text == "yes"
    assert used.stored_by == first
    assert (
        _lines(folder, answers.ANSWERS) == [] and _lines(folder, answers.PROMPTS) == []
    )
    [line] = _lines(folder, answers.CALLS)
    assert (line["asked"], line["stored_by"], line["not_confirmed"]) == (
        False,
        {"area": AREA, "run_id": first.run_id},
        None,
    )
    assert line["answer"] == used.sha256
    assert record.read_warnings(folder) == []


def test_an_answer_of_a_run_that_has_not_ended_gives_a_warning_and_no_reference(
    repo: Path,
) -> None:
    crashed = _open(repo)
    crashed.complete(_call(), _says("yes"))
    crashed.complete(_call("second"), _says("no"))
    later = _open(repo)

    used = [later.complete(_call(), _never), later.complete(_call("second"), _never)]

    assert [u.stored_by for u in used if u] == [None, None]
    lines = _lines(later.open_run.folder, answers.CALLS)
    named = {"area": AREA, "run_id": crashed.open_run.run.run_id}
    assert [(line["stored_by"], line["not_confirmed"]) for line in lines] == [
        (None, named)
    ] * 2
    [warning] = record.read_warnings(
        later.open_run.folder
    )  # one per run, not per answer
    assert warning.kind == answers.STORING_RUN_NOT_CONFIRMED
    assert warning.about == f"{AREA} / {crashed.open_run.run.run_id}"
    assert warning.values == {"why": "it has not ended"}


def test_an_answer_of_a_deleted_run_gives_a_warning_and_no_reference(
    repo: Path,
) -> None:
    first = _finished_run_that_asked(repo)
    record.delete_run(repo, first)
    later = _open(repo)

    used = later.complete(_call(), _never)

    assert used is not None and used.answer.text == "yes" and used.stored_by is None
    [warning] = record.read_warnings(later.open_run.folder)
    assert warning.values == {"why": "its record is gone"}


def test_an_ended_run_without_the_line_or_the_answer_does_not_confirm(
    repo: Path,
) -> None:
    first = _finished_run_that_asked(repo)
    other = _finished_run_that_asked(repo, "another prompt")
    key = answers.key_of(_call())
    entry = answers.cache_entry_path(repo / "cache" / "llm", key)
    stored = json.loads(entry.read_text())
    assert stored["run"]["run_id"] == first.run_id
    stored["run"]["run_id"] = (
        other.run_id
    )  # the cache now names a run that never got this answer
    entry.write_text(json.dumps(stored))
    later = _open(repo)

    used = later.complete(_call(), _never)

    assert used is not None and used.stored_by is None
    [warning] = record.read_warnings(later.open_run.folder)
    assert warning.about == f"{AREA} / {other.run_id}"
    assert "no call that got this answer" in warning.values["why"]


def test_an_ended_run_whose_folder_lost_the_answer_does_not_confirm(repo: Path) -> None:
    first = _finished_run_that_asked(repo)
    (record.record_dir(repo, first) / answers.ANSWERS).write_text("")
    later = _open(repo)

    used = later.complete(_call(), _never)

    assert used is not None and used.stored_by is None
    [warning] = record.read_warnings(later.open_run.folder)
    assert warning.values == {"why": "its record does not hold this answer"}


def test_a_run_that_reads_its_own_answer_carries_no_warning(repo: Path) -> None:
    opened = _open(repo)
    asked: list[int] = []

    opened.complete(_call(), _says("yes", asked))
    again = opened.complete(_call(), _says("yes", asked))

    assert len(asked) == 1 and again is not None and not again.asked
    assert again.stored_by == opened.open_run.run
    assert record.read_warnings(opened.open_run.folder) == []
    assert len(_lines(opened.open_run.folder, answers.ANSWERS)) == 1


def test_in_replay_a_missing_answer_returns_none_and_no_model_is_asked(
    repo: Path,
) -> None:
    _finished_run_that_asked(repo)
    replayed = _open(repo, replay=True)

    assert replayed.complete(_call(), _never) is not None
    assert replayed.complete(_call("never asked before"), _never) is None

    lines = _lines(replayed.open_run.folder, answers.CALLS)
    assert [(line["asked"], line["answer"] is None) for line in lines] == [
        (False, False),
        (False, True),
    ]
    replayed.open_run.end({"accuracy": 0.5})
    shown = answers.model_answers(repo, replayed.open_run.run)
    assert shown is not None and (shown.given, shown.read, shown.missing) == (0, 1, 1)


def test_unknown_weights_do_not_read_an_answer_another_run_stored(repo: Path) -> None:
    _finished_run_that_asked(repo)  # the cache holds an answer under the key
    folder = repo / AREA
    asked: list[int] = []
    for replay, expected in ((False, "from the model"), (True, None)):
        open_run = record.start_run(folder, folder / "measure.py", {}, {})
        opened = Answers(open_run, repo / "cache" / "llm", replay=replay)
        opened.add_model("m", REQUESTED, {"weights": None}, weights_unknown="no digest")

        used = opened.complete(_call(), _says("from the model", asked))

        assert (used.answer.text if used else None) == expected
    assert len(asked) == 1


def test_unknown_weights_warn_once_and_keep_the_cache_out(repo: Path) -> None:
    folder = repo / AREA
    cache = repo / "cache" / "llm"
    open_run = record.start_run(folder, folder / "measure.py", {}, {})
    opened = Answers(open_run, cache)
    opened.add_model(
        "m", REQUESTED, {"weights": None}, weights_unknown="no digest reported"
    )
    asked: list[int] = []

    opened.complete(_call(), _says("yes", asked))
    opened.complete(_call(), _says("yes", asked))

    assert len(asked) == 2  # asked on every call, nothing read
    assert not answers.cache_entry_path(cache, answers.key_of(_call())).exists()
    assert (
        len(_lines(open_run.folder, answers.ANSWERS)) == 2
    )  # in the run folder as always
    [warning] = record.read_warnings(open_run.folder)
    assert (warning.kind, warning.about) == (answers.WEIGHTS_UNKNOWN, "m")

    replay_run = record.start_run(folder, folder / "measure.py", {}, {})
    replayed = Answers(replay_run, cache, replay=True)
    replayed.add_model(
        "m", REQUESTED, {"weights": None}, weights_unknown="no digest reported"
    )
    assert replayed.complete(_call(), _never) is None


def test_a_stand_in_is_read_with_a_warning_and_counted(repo: Path) -> None:
    cache = repo / "cache" / "llm"
    answers.write_stand_in(cache, _call(), "made up")
    answers.write_stand_in(
        cache, _call(), "made up"
    )  # the same text again is left as it is
    with pytest.raises(ValueError, match="another answer"):
        answers.write_stand_in(cache, _call(), "something else")
    opened = _open(repo, replay=True)

    used = opened.complete(_call(), _never)
    opened.complete(_call(), _never)

    assert used is not None and used.stand_in and used.answer.text == "made up"
    [warning] = record.read_warnings(opened.open_run.folder)
    assert (warning.kind, warning.about) == (answers.STAND_IN_USED, "m")
    opened.open_run.end({"accuracy": 1.0})
    shown = answers.model_answers(repo, opened.open_run.run)
    assert shown is not None and (shown.given, shown.read, shown.stand_ins) == (0, 2, 2)
    assert shown.stored_by == []


def test_what_the_server_reports_at_the_end_is_recorded_and_a_change_warns(
    repo: Path,
) -> None:
    opened = _open(repo)
    folder = opened.open_run.folder
    at_end = {**REPORTED, "weights": "fff999"}

    opened.model_at_end("m", at_end, ["the weights changed from abc123 to fff999"])

    models = json.loads((folder / answers.MODELS).read_text())
    assert models["m"] == {
        "requested": REQUESTED,
        "reported_at_start": REPORTED,
        "reported_at_end": at_end,
    }
    [warning] = record.read_warnings(folder)
    assert (warning.kind, warning.about) == (answers.SERVER_CHANGED, "m")
    assert warning.values["start"] == REPORTED and warning.values["end"] == at_end

    same = _open(repo)
    same.model_at_end("m", REPORTED, [])
    assert record.read_warnings(same.open_run.folder) == []


def test_a_model_is_recorded_before_its_first_call(repo: Path) -> None:
    opened = _open(repo)

    with pytest.raises(RecordError, match="not recorded"):
        opened.complete(CallToModel("unknown", {}, "p"), _never)
    with pytest.raises(RecordError, match="recorded already"):
        opened.add_model("m", REQUESTED, REPORTED)


def test_a_run_cannot_end_while_a_call_is_open_and_takes_none_after_its_end(
    repo: Path,
) -> None:
    opened = _open(repo)
    asking, may_answer = threading.Event(), threading.Event()

    def slow() -> Reply:
        asking.set()
        may_answer.wait(10)
        return Reply(ModelAnswer("late"))

    with ThreadPoolExecutor(1) as pool:
        pending = pool.submit(opened.complete, _call(), slow)
        asking.wait(10)
        with pytest.raises(RecordError, match="still open"):
            opened.open_run.end({"accuracy": 0.5})
        assert not (opened.open_run.folder / record.CHECKSUMS).exists()
        may_answer.set()
        late = pending.result(10)
        assert late is not None and late.answer.text == "late"

    opened.open_run.end({"accuracy": 0.5})
    with pytest.raises(RecordError, match="has ended"):
        opened.complete(_call("after the end"), _never)


def test_the_checksum_of_the_record_covers_the_four_files(repo: Path) -> None:
    run = _finished_run_that_asked(repo)
    folder = record.record_dir(repo, run)
    covered = json.loads((folder / record.CHECKSUMS).read_text())["files"]
    assert {answers.MODELS, answers.CALLS, answers.ANSWERS, answers.PROMPTS} <= set(
        covered
    )

    with (folder / answers.ANSWERS).open("a") as lines:
        lines.write("{}\n")

    with pytest.raises(NumberRefused, match=answers.ANSWERS):
        record.ask_number(repo, run, "accuracy")


def test_several_calls_at_once_write_whole_lines(repo: Path) -> None:
    opened = _open(repo)

    with ThreadPoolExecutor(8) as pool:
        used = list(
            pool.map(
                lambda n: opened.complete(
                    _call(f"prompt {n}"), _says(f"answer {n}" * 200)
                ),
                range(40),
            )
        )

    folder = opened.open_run.folder
    assert [u.answer.text for u in used if u] == [
        f"answer {n}" * 200 for n in range(40)
    ]
    assert (
        len(_lines(folder, answers.CALLS)) == len(_lines(folder, answers.ANSWERS)) == 40
    )
    assert len(_lines(folder, answers.PROMPTS)) == 40
    opened.open_run.end({"accuracy": 0.5})
    assert record.record_state(repo, opened.open_run.run).state == record.UNCHANGED


def test_a_file_in_the_cache_that_is_no_entry_is_refused_not_read_as_missing(
    repo: Path,
) -> None:
    _finished_run_that_asked(repo)
    answers.cache_entry_path(
        repo / "cache" / "llm", answers.key_of(_call())
    ).write_text("{}")
    later = _open(repo)

    with pytest.raises(answers.CacheEntryError, match="no cache entry"):
        later.complete(_call(), _never)


def test_the_answer_to_a_number_names_models_counts_and_storing_runs_as_they_are_today(
    repo: Path,
) -> None:
    first = _finished_run_that_asked(repo)
    later = _open(repo)
    later.complete(_call(), _never)
    later.complete(_call("new"), _says("no"))
    later.open_run.end({"accuracy": 0.5})
    run = later.open_run.run

    shown = answers.model_answers(repo, run)

    assert shown is not None and shown.models["m"]["requested"] == REQUESTED
    assert (shown.given, shown.read, shown.stand_ins, shown.missing) == (1, 1, 0, 0)
    assert shown.stored_by == [
        answers.StoringRunAnswer(first, 1, True, record.UNCHANGED)
    ]
    assert answers.runs_reading(repo, first) == [
        record.RunNaming(run, "read 1 answer(s) it stored")
    ]
    assert answers.runs_reading(repo, run) == []

    record.delete_run(repo, first)
    after = answers.model_answers(repo, run)
    assert after is not None and after.stored_by[0].state == record.GONE
    out = io.StringIO()
    assert (
        command.main(["number", str(repo / AREA), run.run_id, "accuracy"], out=out) == 0
    )
    printed = out.getvalue()
    assert (
        "model     m:" in printed
        and "1 given by the model in this run, 1 read from the cache" in printed
    )
    assert (
        f"stored by {AREA} / {first.run_id}: 1 answer(s); today its record is gone"
        in printed
    )


def test_a_run_without_model_calls_has_no_model_answers(repo: Path) -> None:
    folder = repo / AREA
    open_run = record.start_run(folder, folder / "measure.py", {}, {})
    open_run.end({"accuracy": 0.5})

    assert answers.model_answers(repo, open_run.run) is None


def test_the_start_holds_the_environment_and_the_answer_shows_it(repo: Path) -> None:
    run = _finished_run_that_asked(repo)

    start = json.loads((record.record_dir(repo, run) / "start.json").read_text())
    answer = record.ask_number(repo, run, "accuracy")

    environment = start["environment"]
    assert set(environment) == {"python", "labkit", "machine", "packages"}
    assert environment == record.environment() == answer.environment
    assert (
        "pytest" in environment["packages"]
        and environment["packages"]["labkit"] == environment["labkit"]
    )
    assert (
        f"Python {environment['python']}, labkit {environment['labkit']}"
        in record.render_answer(answer)
    )


def test_a_call_whose_model_raises_leaves_no_line_and_the_run_can_end(
    repo: Path,
) -> None:
    opened = _open(repo)

    def fails() -> Reply:
        raise ConnectionError("server down")

    with pytest.raises(ConnectionError):
        opened.complete(_call(), fails)

    assert _lines(opened.open_run.folder, answers.CALLS) == []
    assert _lines(opened.open_run.folder, answers.ANSWERS) == []
    opened.open_run.end({"accuracy": 0.5})
    assert record.record_state(repo, opened.open_run.run).state == record.UNCHANGED


def test_a_run_whose_answers_were_read_unconfirmed_is_named_too(repo: Path) -> None:
    crashed = _open(repo)
    crashed.complete(_call(), _says("yes"))
    later = _open(repo)
    later.complete(_call(), _never)
    later.open_run.end({"accuracy": 0.5})
    storing, reading = crashed.open_run.run, later.open_run.run

    assert answers.runs_reading(repo, storing) == [
        record.RunNaming(reading, "read 1 answer(s) it stored (not confirmed)")
    ]
    out = io.StringIO()
    assert command.main(["names", str(repo / AREA), storing.run_id], out=out) == 0
    assert (
        f"{AREA} / {reading.run_id}   read 1 answer(s) it stored (not confirmed)"
        in out.getvalue()
    )
    shown = answers.model_answers(repo, reading)
    assert shown is not None
    assert shown.stored_by == [
        answers.StoringRunAnswer(storing, 1, False, record.NOT_ENDED)
    ]
    assert (
        "not confirmed at the run; today it has not ended"
        in answers.render_model_answers(shown)
    )


def test_the_end_reading_of_a_model_that_was_never_recorded_is_refused(
    repo: Path,
) -> None:
    opened = _open(repo)

    with pytest.raises(RecordError, match="not recorded"):
        opened.model_at_end("unknown", REPORTED, [])


def test_a_changed_answer_in_the_storing_runs_folder_does_not_confirm(
    repo: Path,
) -> None:
    first = _finished_run_that_asked(repo)
    stored = record.record_dir(repo, first) / answers.ANSWERS
    stored.write_text(stored.read_text().replace('"text": "yes"', '"text": "no"'))
    later = _open(repo)

    used = later.complete(_call(), _never)

    assert used is not None and used.answer.text == "yes" and used.stored_by is None
    [warning] = record.read_warnings(later.open_run.folder)
    assert warning.values == {"why": "its record does not hold this answer"}
