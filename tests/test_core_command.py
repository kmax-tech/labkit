"""The console command `labkit` (labkit/core/command.py): what each sub-word
prints and when it refuses. Each test builds a small git repository with one
area in a temporary folder and calls `main` with its own output streams."""

import io
import re
from pathlib import Path

import pytest
import repo_fixture

from labkit.core import command, record
from labkit.core.record import Input, Replaced, RunRef

AREA = "experiments/a"


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A repository with one area that holds a script, committed."""
    root = tmp_path / "lab"
    (root / AREA).mkdir(parents=True)
    (root / AREA / "run.py").write_text("print('run')\n")
    repo_fixture.init_repo(root)
    repo_fixture.git(root, "add", ".")
    repo_fixture.git(root, "commit", "-q", "-m", "area")
    return root


def _finished(
    repo: Path,
    inputs: dict[str, Input] | None = None,
    replaces: Replaced | None = None,
) -> RunRef:
    """One finished run of `run.py` that writes one output and reports accuracy 0.75."""
    area = repo / AREA
    run = record.start_run(area, area / "run.py", {}, inputs or {}, replaces)
    (run.outputs / "answers.jsonl").write_text("{}\n")
    run.end({"accuracy": 0.75})
    return run.run


def _call(repo: Path, *argv: str, reply: str = "") -> tuple[int, str, str]:
    """Exit status, standard output and standard error of `labkit ARGV`, with AREA given as a path."""
    out, err = io.StringIO(), io.StringIO()
    status = command.main(
        [argv[0], str(repo / AREA), *argv[1:]], out, err, ask=lambda _: reply
    )
    return status, out.getvalue(), err.getvalue()


def test_runs_lists_each_run_with_what_its_record_shows(repo: Path) -> None:
    unchanged = _finished(repo)
    changed = _finished(repo)
    (record.record_dir(repo, changed) / "outputs/answers.jsonl").write_text("x\n")
    area = repo / AREA
    still_open = record.start_run(area, area / "run.py", {}, {})
    still_open.add_warning("ids shared between data splits", "train, test", {})
    other_area = repo / "experiments/b"
    other_area.mkdir()
    record.start_run(other_area, other_area / "run.py", {}, {}).end({"f1": 0.5})

    status, out, _ = _call(repo, "runs")

    assert status == 0
    lines = out.splitlines()
    assert lines[0].split() == [
        "run",
        "script",
        "started",
        "record",
        "warnings",
        "numbers",
    ]
    rows = {line.split()[0]: line for line in lines[1:]}
    assert set(rows) == {unchanged.run_id, changed.run_id, still_open.run.run_id}
    assert rows[unchanged.run_id].split()[1] == "run.py"
    assert re.fullmatch(
        r"\d{4}-\d\d-\d\d \d\d:\d\d", " ".join(rows[unchanged.run_id].split()[2:4])
    )
    assert rows[unchanged.run_id].endswith("unchanged  0         accuracy")
    assert rows[changed.run_id].endswith("changed    0         -")
    assert rows[still_open.run.run_id].endswith("not ended  1         -")


def test_number_prints_the_answer_and_a_refusal_exits_1_with_the_reason(
    repo: Path,
) -> None:
    run = _finished(repo)

    status, out, err = _call(repo, "number", run.run_id, "accuracy")
    assert (status, err) == (0, "")
    assert out.splitlines()[0] == "accuracy = 0.75"
    assert f"run       {AREA} / {run.run_id}" in out

    (record.record_dir(repo, run) / "outputs/answers.jsonl").write_text("x\n")
    status, out, err = _call(repo, "number", run.run_id, "accuracy")
    assert (status, out) == (1, "")
    assert "changed after the run ended: outputs/answers.jsonl" in err


def test_number_with_a_warning_exits_0(repo: Path) -> None:
    area = repo / AREA
    run = record.start_run(area, area / "run.py", {}, {})
    run.add_warning("ids shared between data splits", "train, test", {"n": 40})
    run.end({"accuracy": 0.75})

    status, out, _ = _call(repo, "number", run.run.run_id, "accuracy")

    assert status == 0
    assert "warning   ids shared between data splits: train, test" in out


def test_newest_prints_run_and_folder_and_exits_1_without_a_finished_run(
    repo: Path,
) -> None:
    status, out, err = _call(repo, "newest", "run.py")
    assert (status, out) == (1, "")
    assert err.strip() == f"no finished run of {AREA}/run.py in {AREA}"

    _finished(repo)
    second = _finished(repo)
    status, out, _ = _call(repo, "newest", "run.py")
    assert status == 0
    assert out.splitlines() == [second.run_id, f"{AREA}/runs/{second.run_id}"]


def test_names_lists_the_runs_that_name_a_run(repo: Path) -> None:
    first = _finished(repo)
    replacing = _finished(repo, replaces=Replaced(first, "repaired"))
    answers = record.record_dir(repo, first) / "outputs/answers.jsonl"
    reading = _finished(repo, inputs={"answers": Input(answers)})

    status, out, _ = _call(repo, "names", first.run_id)
    assert status == 0
    assert sorted(out.splitlines()) == sorted(
        [
            f"{AREA} / {replacing.run_id}   replaces",
            f"{AREA} / {reading.run_id}   input answers",
        ]
    )
    assert _call(repo, "names", reading.run_id)[1] == "named by no run\n"
    status, _, err = _call(repo, "names", "none")
    assert (status, err.strip()) == (1, f"no record of run none in {AREA}")


def test_delete_shows_who_names_the_run_and_deletes_only_after_y(repo: Path) -> None:
    first = _finished(repo)
    replacing = _finished(repo, replaces=Replaced(first, "repaired"))

    status, out, _ = _call(repo, "delete", first.run_id, reply="n")
    assert status == 0
    assert f"{AREA} / {first.run_id} is named by:" in out
    assert f"  {AREA} / {replacing.run_id}   replaces" in out
    assert out.splitlines()[-1] == "nothing deleted"
    assert record.record_dir(repo, first).is_dir()

    status, out, _ = _call(repo, "delete", first.run_id, reply="y")
    assert status == 0
    assert out.splitlines()[-1] == "deleted 1 run folder"
    assert not record.record_dir(repo, first).exists()
    assert record.record_state(repo, replacing).state == record.UNCHANGED


def test_delete_with_yes_does_not_ask_and_takes_several_runs(repo: Path) -> None:
    first, second, kept = _finished(repo), _finished(repo), _finished(repo)
    out, err = io.StringIO(), io.StringIO()

    def no_question(_: str) -> str:
        raise AssertionError("asked although --yes was given")

    status = command.main(
        ["delete", str(repo / AREA), first.run_id, second.run_id, "--yes"],
        out,
        err,
        ask=no_question,
    )

    assert status == 0
    assert out.getvalue().splitlines()[-1] == "deleted 2 run folders"
    assert record.all_runs(repo) == [kept]


def test_delete_of_a_run_without_record_deletes_none_of_the_listed_runs(
    repo: Path,
) -> None:
    first = _finished(repo)

    status, out, err = _call(repo, "delete", first.run_id, "none", "--yes")

    assert (status, out) == (1, "")
    assert err.strip() == f"no record of run none in {AREA}; nothing deleted"
    assert _call(repo, "names", "none")[2].strip() == f"no record of run none in {AREA}"
    assert record.record_dir(repo, first).is_dir()


def test_area_that_is_no_folder_or_in_no_repository_exits_1(
    repo: Path, tmp_path: Path
) -> None:
    out, err = io.StringIO(), io.StringIO()
    assert command.main(["runs", str(repo / "none")], out, err) == 1
    assert "is no folder" in err.getvalue()

    outside = tmp_path / "outside"
    outside.mkdir()
    err = io.StringIO()
    assert command.main(["runs", str(outside)], out, err) == 1
    assert str(outside) in err.getvalue()


def test_area_is_read_relative_to_the_current_folder(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = _finished(repo)
    out = io.StringIO()

    monkeypatch.chdir(repo / AREA)
    assert command.main(["runs", "."], out, io.StringIO()) == 0
    assert run.run_id in out.getvalue()

    monkeypatch.chdir(repo / "experiments")
    err = io.StringIO()
    assert command.main(["runs", AREA], io.StringIO(), err) == 1
    assert f"{AREA} is no folder" in err.getvalue()


@pytest.mark.parametrize("run_id", ["..", ".", "../a", "x/y"])
def test_a_run_id_that_is_a_path_deletes_nothing_and_names_nothing(
    repo: Path, run_id: str
) -> None:
    kept = _finished(repo)

    for argv in (("delete", run_id, "--yes"), ("names", run_id)):
        status, out, err = _call(repo, *argv)
        assert (status, out) == (1, "")
        assert f"{run_id!r} is no run id" in err
    assert (repo / AREA / "run.py").is_file()
    assert record.record_state(repo, kept).state == record.UNCHANGED


def test_delete_without_a_reply_deletes_nothing(repo: Path) -> None:
    run = _finished(repo)

    def closed_input(_: str) -> str:
        raise EOFError

    out = io.StringIO()
    status = command.main(
        ["delete", str(repo / AREA), run.run_id], out, io.StringIO(), ask=closed_input
    )

    assert status == 0
    assert out.getvalue().splitlines()[-1] == "nothing deleted"
    assert record.record_dir(repo, run).is_dir()


def test_a_run_listed_twice_is_deleted_once(repo: Path) -> None:
    run = _finished(repo)

    status, out, err = _call(repo, "delete", run.run_id, run.run_id, "--yes")

    assert (status, err) == (0, "")
    assert out.splitlines()[-1] == "deleted 1 run folder"


def test_a_start_file_that_does_not_read_is_listed_and_stops_names_and_delete(
    repo: Path,
) -> None:
    damaged = _finished(repo)
    other = _finished(repo)
    (record.record_dir(repo, damaged) / "start.json").write_text("{")

    status, out, _ = _call(repo, "runs")
    assert status == 0
    row = next(line for line in out.splitlines() if line.startswith(damaged.run_id))
    assert row.split()[1:3] == ["-", "-"]
    assert "changed" in row

    for argv in (("names", other.run_id), ("delete", other.run_id, "--yes")):
        status, out, err = _call(repo, *argv)
        assert (status, out) == (1, "")
        assert f"start or inputs of run {damaged.run_id} in {AREA} do not read" in err
    assert record.record_dir(repo, other).is_dir()


def test_wrong_command_line_exits_2(repo: Path) -> None:
    with pytest.raises(SystemExit) as stopped:
        command.main(["number", str(repo / AREA)], io.StringIO(), io.StringIO())
    assert stopped.value.code == 2
