"""The record of a run (labkit/record.py): what is written, what a later change
shows, and what comes back with a number. Each test builds a small git
repository with one or two areas in a temporary folder."""

import json
from pathlib import Path

import pytest
import repo_fixture

from labkit.core import record
from labkit.core.record import Input, NumberRefused, RecordError, Replaced, RunRef

SHARED_IDS = "ids shared between data splits"


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A repository with two areas, one script and one data file each, committed."""
    root = tmp_path / "lab"
    for area in ("experiments/a", "experiments/b"):
        (root / area / "data").mkdir(parents=True)
        (root / area / "output").mkdir()
        (root / area / "measure.py").write_text("print('measure')\n")
        (root / area / "data" / "items.jsonl").write_text('{"id": 1}\n')
    repo_fixture.init_repo(root)
    repo_fixture.git(root, "add", ".")
    repo_fixture.git(root, "commit", "-q", "-m", "areas")
    return root


def _run(
    repo: Path, area: str = "experiments/a", *, inputs: dict[str, Input] | None = None
) -> RunRef:
    """One finished run in `area` that writes `output/answers.jsonl` and reports accuracy 0.75."""
    folder = repo / area
    declared = (
        {"items": Input(folder / "data" / "items.jsonl")} if inputs is None else inputs
    )
    open_run = record.start_run(
        folder, folder / "measure.py", {"model": "m1", "k": 3}, declared
    )
    output = folder / "output" / "answers.jsonl"
    output.write_text('{"id": 1, "answer": "yes"}\n')
    open_run.end([output], {"accuracy": 0.75})
    return open_run.run


def _edit_json(path: Path, change) -> None:
    content = json.loads(path.read_text())
    change(content)
    path.write_text(json.dumps(content))


def test_number_comes_back_with_run_code_configuration_and_inputs(repo: Path) -> None:
    run = _run(repo)

    answer = record.ask_number(repo, run, "accuracy")

    assert answer.value == 0.75
    assert answer.run == RunRef("experiments/a", run.run_id)
    head = repo_fixture.git(repo, "rev-parse", "HEAD")
    assert answer.commit == head
    assert answer.tree_differed_from_commit is False
    assert answer.configuration == {"model": "m1", "k": 3}
    assert [(i.name, i.path, i.state, i.written_by) for i in answer.inputs] == [
        ("items", "experiments/a/data/items.jsonl", "unchanged", None)
    ]
    assert answer.warnings == []


def test_changed_number_is_refused_and_the_file_is_named(repo: Path) -> None:
    run = _run(repo)
    _edit_json(
        record.record_dir(repo, run) / "end.json",
        lambda end: end["numbers"].update(accuracy=0.95),
    )

    with pytest.raises(NumberRefused, match=r"changed after the run ended: end\.json"):
        record.ask_number(repo, run, "accuracy")


def test_changed_code_record_is_refused(repo: Path) -> None:
    run = _run(repo)
    _edit_json(
        record.record_dir(repo, run) / "code.json",
        lambda code: code.update(commit="0" * 40),
    )

    with pytest.raises(NumberRefused, match=r"code\.json"):
        record.ask_number(repo, run, "accuracy")


def test_removed_warning_is_refused(repo: Path) -> None:
    folder = repo / "experiments/a"
    open_run = record.start_run(folder, folder / "measure.py", {}, {})
    open_run.add_warning(SHARED_IDS, "train, test", {"n": 40})
    open_run.end([], {"accuracy": 0.75})
    (open_run.folder / "warnings.jsonl").unlink()

    with pytest.raises(NumberRefused, match=r"warnings\.jsonl"):
        record.ask_number(repo, open_run.run, "accuracy")


def test_checksums_rewritten_for_a_changed_file_but_not_overall_are_refused(
    repo: Path,
) -> None:
    run = _run(repo)
    folder = record.record_dir(repo, run)
    _edit_json(folder / "end.json", lambda end: end["numbers"].update(accuracy=0.95))
    _edit_json(
        folder / "checksums.json",
        lambda sums: sums["files"].update(
            {"end.json": record.sha256_of(folder / "end.json")}
        ),
    )

    with pytest.raises(NumberRefused, match=r"checksums\.json"):
        record.ask_number(repo, run, "accuracy")


def test_changed_output_file_is_refused(repo: Path) -> None:
    run = _run(repo)
    (repo / "experiments/a/output/answers.jsonl").write_text(
        '{"id": 1, "answer": "no"}\n'
    )

    with pytest.raises(
        NumberRefused,
        match=r"output experiments/a/output/answers\.jsonl of run .*: differs",
    ):
        record.ask_number(repo, run, "accuracy")


def test_run_that_has_not_ended_gives_no_number(repo: Path) -> None:
    folder = repo / "experiments/a"
    open_run = record.start_run(folder, folder / "measure.py", {}, {})

    with pytest.raises(NumberRefused, match="has not ended"):
        record.ask_number(repo, open_run.run, "accuracy")


def test_unknown_run_and_unknown_number_are_refused(repo: Path) -> None:
    run = _run(repo)

    with pytest.raises(NumberRefused, match="no record of run"):
        record.ask_number(repo, RunRef("experiments/a", "none"), "accuracy")
    with pytest.raises(NumberRefused, match="reported no number 'f1'"):
        record.ask_number(repo, run, "f1")


def test_missing_input_is_an_error_and_the_run_does_not_start(repo: Path) -> None:
    folder = repo / "experiments/a"

    with pytest.raises(RecordError, match="input 'items' does not exist"):
        record.start_run(
            folder,
            folder / "measure.py",
            {},
            {"items": Input(folder / "data" / "none.jsonl")},
        )


def test_input_changed_after_the_run_shows_as_differing_and_the_number_still_comes(
    repo: Path,
) -> None:
    run = _run(repo)
    (repo / "experiments/a/data/items.jsonl").write_text('{"id": 2}\n')

    answer = record.ask_number(repo, run, "accuracy")

    assert answer.value == 0.75
    assert answer.inputs[0].state == "differs"


def test_uncommitted_change_and_untracked_script_are_recorded(repo: Path) -> None:
    (repo / "experiments/a/measure.py").write_text("print('changed')\n")
    (repo / "experiments/a/helper.py").write_text("X = 1\n")

    run = _run(repo)

    folder = record.record_dir(repo, run)
    assert "+print('changed')" in (folder / "uncommitted.patch").read_text()
    assert (folder / "untracked/experiments/a/helper.py").read_text() == "X = 1\n"
    assert record.ask_number(repo, run, "accuracy").tree_differed_from_commit is True


def test_writing_run_is_read_from_the_path_also_through_a_link(repo: Path) -> None:
    first = _run(repo, "experiments/a")
    in_run_folder = record.record_dir(repo, first) / "end.json"
    link = repo / "experiments/b/data/earlier-end.json"
    link.symlink_to(in_run_folder)

    second = _run(
        repo,
        "experiments/b",
        inputs={"direct": Input(in_run_folder), "linked": Input(link)},
    )

    answer = record.ask_number(repo, second, "accuracy")
    assert [(i.name, i.written_by) for i in answer.inputs] == [
        ("direct", first),
        ("linked", first),
    ]
    assert answer.inputs[1].path == "experiments/b/data/earlier-end.json"
    assert answer.warnings == []


def test_named_writing_run_is_kept_when_its_output_has_the_same_bytes(
    repo: Path,
) -> None:
    first = _run(repo, "experiments/a")
    copy = repo / "experiments/b/data/answers.jsonl"
    copy.write_bytes((repo / "experiments/a/output/answers.jsonl").read_bytes())

    second = _run(
        repo, "experiments/b", inputs={"answers": Input(copy, written_by=first)}
    )

    answer = record.ask_number(repo, second, "accuracy")
    assert answer.inputs[0].written_by == first
    assert answer.warnings == []


def test_named_writing_run_that_does_not_match_is_a_warning_and_no_reference(
    repo: Path,
) -> None:
    first = _run(repo, "experiments/a")
    other = repo / "experiments/b/data/items.jsonl"

    second = _run(
        repo, "experiments/b", inputs={"items": Input(other, written_by=first)}
    )

    answer = record.ask_number(repo, second, "accuracy")
    assert answer.inputs[0].written_by is None
    assert [(w.kind, w.about) for w in answer.warnings] == [
        (record.WRITING_RUN_MISMATCH, "items")
    ]
    assert answer.warnings[0].values["found"] == record.sha256_of(other)
    assert answer.inputs[0].named_not_matching == first
    assert (
        f"named run experiments/a / {first.run_id} does not match"
        in record.render_answer(answer)
    )


def test_copy_without_a_named_run_has_no_writing_run_and_no_warning(repo: Path) -> None:
    _run(repo, "experiments/a")
    copy = repo / "experiments/b/data/answers.jsonl"
    copy.write_bytes((repo / "experiments/a/output/answers.jsonl").read_bytes())

    second = _run(repo, "experiments/b", inputs={"answers": Input(copy)})

    answer = record.ask_number(repo, second, "accuracy")
    assert answer.inputs[0].written_by is None
    assert answer.warnings == []


def test_dataset_that_differs_from_its_entered_checksum_warns_and_the_run_goes_on(
    repo: Path,
) -> None:
    items = repo / "experiments/a/data/items.jsonl"

    run = _run(repo, inputs={"items": Input(items, entered_sha256="0" * 64)})

    answer = record.ask_number(repo, run, "accuracy")
    assert answer.value == 0.75
    assert [(w.kind, w.about, w.values) for w in answer.warnings] == [
        (
            record.ENTERED_CHECKSUM_MISMATCH,
            "items",
            {"entered": "0" * 64, "found": record.sha256_of(items)},
        )
    ]


def test_warning_of_the_replaced_run_is_resolved_when_the_new_run_has_none_of_that_kind_and_subject(
    repo: Path,
) -> None:
    folder = repo / "experiments/a"
    earlier = record.start_run(folder, folder / "measure.py", {}, {})
    earlier.add_warning(SHARED_IDS, "train, test", {"n": 40})
    earlier.add_warning(SHARED_IDS, "dev, test", {"n": 2})
    earlier.end([], {"accuracy": 0.8})
    before = (
        record.differing_files(earlier.folder),
        (earlier.folder / "checksums.json").read_bytes(),
    )

    later = record.start_run(
        folder,
        folder / "measure.py",
        {},
        {},
        replaces=Replaced(earlier.run, "splits cleaned"),
    )
    later.add_warning(SHARED_IDS, "dev, test", {"n": 1})
    later.end([], {"accuracy": 0.7})

    answer = record.ask_number(repo, later.run, "accuracy")
    assert answer.replaced == Replaced(earlier.run, "splits cleaned")
    assert [(w.about, resolved) for w, resolved in answer.replaced_warnings] == [
        ("train, test", True),
        ("dev, test", False),
    ]
    assert (
        record.differing_files(earlier.folder),
        (earlier.folder / "checksums.json").read_bytes(),
    ) == before


def test_render_shows_number_warning_and_the_replaced_run(repo: Path) -> None:
    folder = repo / "experiments/a"
    earlier = record.start_run(folder, folder / "measure.py", {}, {})
    earlier.add_warning(SHARED_IDS, "train, test", {"n": 40})
    earlier.end([], {"accuracy": 0.8})
    later = record.start_run(
        folder,
        folder / "measure.py",
        {"k": 3},
        {},
        replaces=Replaced(earlier.run, "splits cleaned"),
    )
    later.end([], {"accuracy": 0.7})

    text = record.render_answer(record.ask_number(repo, later.run, "accuracy"))

    assert text.splitlines()[0] == "accuracy = 0.7"
    assert f"replaces  experiments/a / {earlier.run.run_id}: splits cleaned" in text
    assert f"resolved: {SHARED_IDS}: train, test" in text


def test_changed_copy_of_an_untracked_script_is_refused(repo: Path) -> None:
    (repo / "experiments/a/helper.py").write_text("X = 1\n")
    run = _run(repo)
    (record.record_dir(repo, run) / "untracked/experiments/a/helper.py").write_text(
        "X = 2\n"
    )

    with pytest.raises(NumberRefused, match=r"untracked/experiments/a/helper\.py"):
        record.ask_number(repo, run, "accuracy")


def test_second_run_does_not_copy_the_copies_of_the_first(repo: Path) -> None:
    (repo / "experiments/a/helper.py").write_text("X = 1\n")
    _run(repo)

    second = _run(repo)

    copies = sorted(
        p.name for p in (record.record_dir(repo, second) / "untracked").rglob("*.py")
    )
    assert copies == ["helper.py"]


def test_failed_start_leaves_no_run_folder(repo: Path) -> None:
    folder = repo / "experiments/a"

    with pytest.raises(RecordError):
        record.start_run(
            folder,
            folder / "measure.py",
            {},
            {"items": Input(folder / "data" / "none.jsonl")},
        )

    assert not any((folder / "runs").iterdir())


def test_ended_run_takes_no_warning_and_no_second_end(repo: Path) -> None:
    folder = repo / "experiments/a"
    open_run = record.start_run(folder, folder / "measure.py", {}, {})
    open_run.end([], {"accuracy": 0.75})

    with pytest.raises(RecordError, match="has ended"):
        open_run.add_warning(SHARED_IDS, "train, test", {"n": 1})
    with pytest.raises(RecordError, match="has ended"):
        open_run.end([], {"accuracy": 0.99})
    assert record.ask_number(repo, open_run.run, "accuracy").value == 0.75


def test_named_link_into_a_run_folder_is_compared_where_the_file_lies(
    repo: Path,
) -> None:
    first = _run(repo, "experiments/a")
    link = repo / "experiments/b/data/earlier-end.json"
    link.symlink_to(record.record_dir(repo, first) / "end.json")

    second = _run(
        repo, "experiments/b", inputs={"linked": Input(link, written_by=first)}
    )

    answer = record.ask_number(repo, second, "accuracy")
    assert answer.inputs[0].written_by == first
    assert answer.warnings == []


def test_unreadable_checksums_file_is_a_refusal(repo: Path) -> None:
    run = _run(repo)
    (record.record_dir(repo, run) / "checksums.json").write_text("{")

    with pytest.raises(NumberRefused, match=r"checksums\.json of run .* does not read"):
        record.ask_number(repo, run, "accuracy")


def test_input_outside_the_repository_is_recorded_with_its_absolute_path(
    repo: Path, tmp_path: Path
) -> None:
    corpus = tmp_path / "corpus.jsonl"
    corpus.write_text('{"id": 9}\n')

    run = _run(repo, inputs={"corpus": Input(corpus)})

    answer = record.ask_number(repo, run, "accuracy")
    assert [(i.path, i.state, i.written_by) for i in answer.inputs] == [
        (str(corpus), "unchanged", None)
    ]
