"""Model answers in the record of a run: the four files, the cache, the warnings.

The contract is docs/design/path/record.md, section 9. A run that asks a model
opens `Answers` on its `OpenRun`; every call goes through `Answers.complete`.
This module knows no model backend: the caller hands in the function that asks
the model (`labkit.run.model_calls` binds labkit's own backends).

In the run folder, all covered by the record's checksum:

- ``models.json``: per model what was requested and what the server reported,
  before the model's first call and at the end
- ``calls.jsonl``: one line per call, without the prompt
- ``answers.jsonl``: every answer the model gave to this run
- ``prompts.jsonl``: every prompt the model answered in this run, each once

The cache is a folder all runs of a lab share, one file per key
(``<key[:2]>/<key>.json``), written once: the first answer under a key is the
one every later run reads. An entry notes the run that stored it.

For one call that asks the model the order is fixed: the prompt (if the run
does not hold it yet), the answer, the line of the call, the entry in the
cache; only then is the answer handed to the script. A warning never stops a
call. `RecordError` is raised when the run has ended, `CacheEntryError` for a
file in the cache that is no entry.
"""

import json
import threading
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from labkit.core.record import (
    CHANGED,
    CHECKSUMS,
    GONE,
    NOT_ENDED,
    UNCHANGED,
    OpenRun,
    RecordError,
    RunNaming,
    RunRef,
    all_runs,
    record_dir,
    record_state,
)
from labkit.formats import digests, files, jsonl

MODELS = "models.json"
CALLS = "calls.jsonl"
ANSWERS = "answers.jsonl"
PROMPTS = "prompts.jsonl"

#: The form of a key and of a cache entry. A change makes every stored answer
#: a miss, never a wrong hit: the version is part of the key.
CACHE_VERSION = 2

SERVER_CHANGED = "server reported something else at the end"
WEIGHTS_UNKNOWN = "weights of the model not known"
STAND_IN_USED = "answer is a stand-in"
STORING_RUN_NOT_CONFIRMED = "run that stored an answer is not confirmed"


class CacheEntryError(Exception):
    """A file in the cache is no entry under its key. It is never read as a missing answer."""


@dataclass(frozen=True)
class ModelAnswer:
    """What a model answered: the text, the reasoning trace ("" without one), and why it stopped."""

    text: str
    reasoning: str = ""
    stopped: str | None = None


@dataclass(frozen=True)
class Reply:
    """An answer as a server returned it, with what else came with it.

    `beside` holds what is kept beside the answer and is not part of its
    checksum, such as the token counts and the endpoint.
    """

    answer: ModelAnswer
    beside: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class CallToModel:
    """One call: everything that changes the answer, and the name of the model.

    Args:
        model: The name the lab gives the model. Not part of the key.
        answering: What answers under that name: the model and every setting
            of the server that changes the answer. Part of the key.
        prompt: The prompt text as sent.
        system: The system text as sent, None without one.
        temperature: As sent, None if the call sets none.
        max_tokens: The token limit as sent, None if the call sets none.
        stop: The stop strings as sent, None without them.
        raw: Whether the prompt is sent raw.
        sample: The name of one of several independent answers to the same
            call, None for a call that wants one answer.
        redraw: 0 for the first answer, 1 for the one asked in place of an
            answer the script could not read, and so on.
    """

    model: str
    answering: dict[str, Any]
    prompt: str
    system: str | None = None
    temperature: float | None = None
    max_tokens: int | None = None
    stop: tuple[str, ...] | None = None
    raw: bool = False
    sample: str | None = None
    redraw: int = 0


@dataclass(frozen=True)
class Used:
    """The answer a call returned to the script.

    `asked` is True if the model gave it to this run, False if it was read
    from the cache. For an answer that was read, `stored_by` is the run the
    record holds as the one that stored it: another run that was confirmed, or
    this run itself for an answer it got earlier. It is None for a stand-in
    (`stand_in` is then True) and for a storing run that was not confirmed;
    that run stands in the line of the call and in a warning.
    """

    answer: ModelAnswer
    sha256: str
    key: str
    asked: bool
    stored_by: RunRef | None = None
    stand_in: bool = False


def _checksum(content: Any) -> str:
    """The sha256 of `content` in one fixed JSON form."""
    text = json.dumps(content, sort_keys=True, ensure_ascii=False)
    return digests.digest(text.encode("utf-8"), None)


def answer_checksum(answer: ModelAnswer) -> str:
    """The checksum of an answer: over text, reasoning trace and why the model stopped."""
    return _checksum([answer.text, answer.reasoning, answer.stopped])


def prompt_checksum(system: str | None, prompt: str) -> str:
    """The checksum of a prompt: over the system text and the prompt text as sent."""
    return _checksum([system, prompt])


def key_content(call: CallToModel) -> dict[str, Any]:
    """What the key of `call` is taken over. Sample and redraw are absent, not null or 0, when not given.

    Raises:
        ValueError: `sample` is an empty string, or `redraw` is negative.
    """
    if call.sample == "":
        raise ValueError("sample is an empty string; give a name or None")
    if call.redraw < 0:
        raise ValueError(f"redraw is {call.redraw}; the first answer is 0")
    content: dict[str, Any] = {
        "cache_version": CACHE_VERSION,
        "answering": call.answering,
        "system": call.system,
        "prompt": call.prompt,
        "raw": call.raw,
        "stop": None if call.stop is None else list(call.stop),
        "temperature": call.temperature,
        "max_tokens": call.max_tokens,
    }
    if call.sample is not None:
        content["sample"] = call.sample
    if call.redraw != 0:
        content["redraw"] = call.redraw
    return content


def key_of(call: CallToModel) -> str:
    """The key of `call`: one checksum over everything that changes the answer."""
    return _checksum(key_content(call))


def cache_entry_path(cache: Path, key: str) -> Path:
    """Where the entry under `key` lies in the cache folder."""
    return cache / key[:2] / f"{key}.json"


@dataclass(frozen=True)
class _Entry:
    """An entry of the cache as it reads: the answer, and who stored it."""

    answer: ModelAnswer
    run: RunRef | None
    stand_in: bool


def _entry_text(
    key: str, call: CallToModel, reply: Reply, run: RunRef | None, *, stand_in: bool
) -> str:
    entry = {
        "cache_version": CACHE_VERSION,
        "key": key,
        "call": key_content(call),
        "answer": asdict(reply.answer),
        "beside": reply.beside,
        "run": None if run is None else asdict(run),
        "stand_in": stand_in,
    }
    return json.dumps(entry, sort_keys=True, ensure_ascii=False, indent=2) + "\n"


def _read_entry(path: Path, key: str) -> _Entry | None:
    """The entry at `path`, None if there is no file.

    Raises:
        CacheEntryError: The file is no entry of this version under `key`, or
            a stand-in that names a run.
    """
    if not path.exists():
        return None
    try:
        entry = json.loads(path.read_text(encoding="utf-8"))
        if entry["cache_version"] != CACHE_VERSION or entry["key"] != key:
            raise ValueError("another version or another key")
        if not isinstance(entry["stand_in"], bool):
            raise ValueError("stand_in is not true or false")
        if entry["stand_in"] and entry["run"] is not None:
            raise ValueError("a stand-in names a run")
        run = None if entry["run"] is None else RunRef(**entry["run"])
        return _Entry(ModelAnswer(**entry["answer"]), run, entry["stand_in"])
    except (ValueError, KeyError, TypeError) as exc:
        raise CacheEntryError(
            f"{path} is no cache entry under its key ({exc}); move it aside and run again"
        ) from exc


def _make_cache(cache: Path) -> None:
    """Create the cache folder with a `.gitignore` of `*`: the answers stay out of git."""
    cache.mkdir(parents=True, exist_ok=True)
    ignore = cache / ".gitignore"
    if not ignore.exists():
        files.write_atomic(ignore, "*\n")


def write_stand_in(cache: Path, call: CallToModel, text: str) -> Path:
    """Store `text` in the cache as a stand-in for what the model would answer to `call`.

    A stand-in is an answer a person stores by hand to try a pipeline without
    a model. A run that reads it carries a warning. A stand-in with the same
    text already under the key is left as it is.

    Side effects:
        Creates the cache folder and writes one entry.
    Raises:
        ValueError: Another answer stands under the key; the cache keeps the first.
        CacheEntryError: The file under the key is no entry.
    """
    _make_cache(cache)
    key = key_of(call)
    path = cache_entry_path(cache, key)
    path.parent.mkdir(parents=True, exist_ok=True)
    reply = Reply(ModelAnswer(text))
    if files.write_once(path, _entry_text(key, call, reply, None, stand_in=True)):
        return path
    stored = _read_entry(path, key)
    if stored is not None and stored.stand_in and stored.answer == reply.answer:
        return path
    raise ValueError(
        f"{path}: another answer stands under this key; move that file aside to store the stand-in"
    )


def _lines(path: Path) -> list[dict[str, Any]]:
    """The lines of a JSON Lines file of a record; [] if there is no file."""
    if not path.exists():
        return []
    return [
        line for _, line in jsonl.objects(path.read_text(encoding="utf-8"), str(path))
    ]  # type: ignore[misc]  # objects() types a line as object


class Answers:
    """The model answers of one open run: the four files in its folder and its use of the cache.

    Args:
        open_run: The run. Its end does not wait for a call: `OpenRun.end` refuses
            while a call is open.
        cache: The cache folder all runs of the lab share.
        replay: Only stored answers are read and no model is asked. Fixed
            for the run.

    Side effects:
        Creates the cache folder. Registers a step at the end of the run that
        refuses the end while a call is open.
    """

    def __init__(self, open_run: OpenRun, cache: Path, *, replay: bool = False) -> None:
        self.open_run = open_run
        self.cache = cache.resolve()
        self.replay = replay
        self._lock = threading.Lock()
        self._open_calls = 0
        self._closed = False
        self._models: dict[str, dict[str, Any]] = {}
        self._weights_unknown: dict[str, str] = {}
        self._prompts: set[str] = set()
        self._warned: set[tuple[str, str]] = set()
        self._confirmed: dict[RunRef, _StoringRun] = {}
        _make_cache(self.cache)
        open_run.before_end(self._close)

    def add_model(
        self,
        name: str,
        requested: dict[str, Any],
        reported: dict[str, Any],
        weights_unknown: str | None = None,
    ) -> None:
        """Record a model before its first call.

        Args:
            name: The name the lab gives the model.
            requested: Backend, model name and endpoints as the lab states them.
            reported: What the server reported now: the checksum of the
                weights, the checksum of the serving configuration, its version.
            weights_unknown: The sentence why labkit cannot tell which weights
                answer, None if it can. With it the model's answers are
                neither read from the cache nor stored there.

        Side effects:
            Writes `models.json`; adds a warning if the weights are not known.
        Raises:
            RecordError: The run has ended, or the model is recorded already.
        """
        with self._lock:
            self._require_open()
            if name in self._models:
                raise RecordError(f"model {name!r} is recorded already")
            self._models[name] = {
                "requested": requested,
                "reported_at_start": reported,
                "reported_at_end": None,
            }
            self._write_models()
            if weights_unknown is not None:
                self._weights_unknown[name] = weights_unknown
                self._warn(WEIGHTS_UNKNOWN, name, {"why": weights_unknown})

    def model_at_end(
        self, name: str, reported: dict[str, Any], changes: list[str]
    ) -> None:
        """Record what the server of a model reported at the end of the run.

        Args:
            reported: The reading at the end, in the fields of `add_model`.
            changes: What differs from the start, one sentence each; empty if nothing does.

        Side effects:
            Writes `models.json`; adds a warning if `changes` is not empty.
        Raises:
            RecordError: The run has ended, or the model was never recorded.
        """
        with self._lock:
            self.open_run.require_open()
            if name not in self._models:
                raise RecordError(f"model {name!r} was not recorded at its first call")
            self._models[name]["reported_at_end"] = reported
            self._write_models()
            if changes:
                start = self._models[name]["reported_at_start"]
                self._warn(
                    SERVER_CHANGED,
                    name,
                    {"start": start, "end": reported, "changes": changes},
                )

    def complete(self, call: CallToModel, ask: Callable[[], Reply]) -> Used | None:
        """One call: the stored answer if there is one, else the model's.

        0. The key is taken.
        1. A stored answer is read, the run that stored it confirmed, and the
           line of the call written.
        2. In replay a missing answer writes a line that names no answer and
           returns None.
        3. The model is asked.
        4. Prompt, answer, line and cache entry are written in this order.
        5. The answer is returned.

        For a model whose weights are not known the cache is neither read nor
        written. `ask` runs outside the lock, so several calls may wait for
        their models at once; the lines of each call are written whole.

        A call whose `ask` raises leaves no line: no answer came, and the
        exception goes on to the script. If another run stored an answer
        under the key while this one asked, the cache keeps that one; this
        run's answer lies in its folder only.

        Returns:
            The answer, or None in replay when the cache holds none; the line
            of the call then names no answer.
        Side effects:
            Appends to `calls.jsonl`; when the model is asked also to
            `answers.jsonl` and `prompts.jsonl`, and writes the cache entry.
        Raises:
            RecordError: The run has ended, or the model was not recorded (`add_model`).
            CacheEntryError: The file under the key is no entry.
            ValueError: `sample` or `redraw` of the call are not valid.
        """
        key = key_of(call)  # 0
        with self._lock:
            self._require_open()
            if call.model not in self._models:
                raise RecordError(f"model {call.model!r} was not recorded (add_model)")
            self._open_calls += 1
        try:
            uses_cache = call.model not in self._weights_unknown
            path = cache_entry_path(self.cache, key)
            stored = _read_entry(path, key) if uses_cache else None
            if stored is not None:  # 1
                return self._read(call, key, stored)
            if self.replay:  # 2
                with self._lock:
                    self._line(call, key, None, asked=False)
                return None
            reply = ask()  # 3
            used = Used(reply.answer, answer_checksum(reply.answer), key, asked=True)
            with self._lock:  # 4
                self._write_answer(call, key, used.sha256, reply)
                self._line(call, key, used.sha256, asked=True)
                if uses_cache:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    text = _entry_text(
                        key, call, reply, self.open_run.run, stand_in=False
                    )
                    files.write_once(path, text)
            return used  # 5
        finally:
            with self._lock:
                self._open_calls -= 1

    def _read(self, call: CallToModel, key: str, stored: _Entry) -> Used:
        """Use a stored answer and write the line of the call.

        Three cases: a stand-in warns; an answer this run stored itself is
        held without a look at any record, since it lies in this run's folder;
        the answer of another run is held only if that run confirms it
        (`_StoringRun.why_not`), else the run is named in a warning.
        """
        sha256 = answer_checksum(stored.answer)
        with self._lock:
            stored_by = None
            not_confirmed = None
            if stored.stand_in:
                self._warn(STAND_IN_USED, call.model, {})
            elif stored.run == self.open_run.run:
                stored_by = (
                    stored.run
                )  # an answer this run got earlier: it lies in its own folder
            elif stored.run is not None:
                why = self._storing_run(stored.run).why_not(key, sha256)
                if why is None:
                    stored_by = stored.run
                else:
                    not_confirmed = stored.run
                    about = f"{stored.run.area} / {stored.run.run_id}"
                    self._warn(STORING_RUN_NOT_CONFIRMED, about, {"why": why})
            self._line(
                call,
                key,
                sha256,
                asked=False,
                stored_by=stored_by,
                not_confirmed=not_confirmed,
                stand_in=stored.stand_in,
            )
        return Used(stored.answer, sha256, key, False, stored_by, stored.stand_in)

    def _storing_run(self, run: RunRef) -> "_StoringRun":
        """What the record of `run` holds, read once per run that stored an answer."""
        if run not in self._confirmed:
            self._confirmed[run] = _StoringRun.read(self.open_run.repo, run)
        return self._confirmed[run]

    def _require_open(self) -> None:
        self.open_run.require_open()
        if self._closed:
            raise RecordError(
                f"run {self.open_run.run.run_id} is ending; it takes no further call"
            )

    def _warn(self, kind: str, about: str, values: dict[str, Any]) -> None:
        """One warning per kind and subject, however many answers it holds for."""
        if (kind, about) not in self._warned:
            self._warned.add((kind, about))
            self.open_run.add_warning(kind, about, values)

    def _write_models(self) -> None:
        text = json.dumps(self._models, indent=2, sort_keys=True) + "\n"
        files.write_atomic(self.open_run.folder / MODELS, text)

    def _append(self, name: str, line: dict[str, Any]) -> None:
        with (self.open_run.folder / name).open("a", encoding="utf-8") as lines:
            lines.write(json.dumps(line, sort_keys=True, ensure_ascii=False) + "\n")

    def _write_answer(
        self, call: CallToModel, key: str, sha256: str, reply: Reply
    ) -> None:
        """The prompt, if the run does not hold it yet, then the answer."""
        prompt = prompt_checksum(call.system, call.prompt)
        if prompt not in self._prompts:
            self._prompts.add(prompt)
            self._append(
                PROMPTS,
                {"sha256": prompt, "system": call.system, "prompt": call.prompt},
            )
        line = {"key": key, "prompt": prompt, "sha256": sha256}
        self._append(ANSWERS, {**line, **asdict(reply.answer), "beside": reply.beside})

    def _line(
        self,
        call: CallToModel,
        key: str,
        answer: str | None,
        *,
        asked: bool,
        stored_by: RunRef | None = None,
        not_confirmed: RunRef | None = None,
        stand_in: bool = False,
    ) -> None:
        """The line of one call in `calls.jsonl`. It holds no prompt."""
        self._append(
            CALLS,
            {
                "key": key,
                "model": call.model,
                "sample": call.sample,
                "redraw": call.redraw,
                "temperature": call.temperature,
                "max_tokens": call.max_tokens,
                "stop": None if call.stop is None else list(call.stop),
                "raw": call.raw,
                "answer": answer,
                "asked": asked,
                "stored_by": None if stored_by is None else asdict(stored_by),
                "not_confirmed": None
                if not_confirmed is None
                else asdict(not_confirmed),
                "stand_in": stand_in,
            },
        )

    def _close(self) -> None:
        """The step at the end of the run: no call may be open, and none is taken after it."""
        with self._lock:
            if self._open_calls:
                raise RecordError(
                    f"run {self.open_run.run.run_id} cannot end: "
                    f"{self._open_calls} model call(s) are still open"
                )
            self._closed = True


@dataclass(frozen=True)
class _StoringRun:
    """What the record of a run that stored answers holds, for confirming them.

    `not_ended` is the sentence why the run confirms nothing (gone, or not
    ended), None for a run that has ended. `asked` holds key and checksum of
    every call of that run that asked the model, `answers` the checksums of
    the answers in its `answers.jsonl`, each taken anew.
    """

    not_ended: str | None
    asked: frozenset[tuple[str, str]] = frozenset()
    answers: frozenset[str] = frozenset()

    @staticmethod
    def read(repo: Path, run: RunRef) -> "_StoringRun":
        folder = record_dir(repo, run)
        if not folder.is_dir():
            return _StoringRun("its record is gone")
        if not (folder / CHECKSUMS).exists():
            return _StoringRun("it has not ended")
        asked = frozenset(
            (line["key"], line["answer"])
            for line in _lines(folder / CALLS)
            if line["asked"]
        )
        # the checksum is taken anew over the answer as it stands in the
        # folder: a stored checksum beside a changed text confirms nothing
        answers = frozenset(
            answer_checksum(
                ModelAnswer(line["text"], line["reasoning"], line["stopped"])
            )
            for line in _lines(folder / ANSWERS)
        )
        return _StoringRun(None, asked, answers)

    def why_not(self, key: str, sha256: str) -> str | None:
        """Why this run does not confirm the answer under `key`; None if it does."""
        if self.not_ended is not None:
            return self.not_ended
        if (key, sha256) not in self.asked:
            return "its record has no call that got this answer from the model"
        if sha256 not in self.answers:
            return "its record does not hold this answer"
        return None


@dataclass(frozen=True)
class StoringRunAnswer:
    """A run that stored answers another run read, as `model_answers` reports it.

    `confirmed` says whether the reading run's record holds the reference;
    `state` is what the record of the storing run shows today
    (`record.record_state`).
    """

    run: RunRef
    answers: int
    confirmed: bool
    state: str


@dataclass(frozen=True)
class AnswersOfRun:
    """What a record says about its model answers, for the answer to a number.

    `models` is the content of `models.json`. `given` counts the answers the
    model gave in this run, `read` those read from the cache, `stand_ins`
    those among the read that are stand-ins, `missing` the calls of a replay
    that found no answer.
    """

    models: dict[str, dict[str, Any]]
    given: int
    read: int
    stand_ins: int
    missing: int
    stored_by: list[StoringRunAnswer]


def model_answers(repo: Path, run: RunRef) -> AnswersOfRun | None:
    """What the record of `run` says about its model answers; None for a run that called no model.

    Read from `models.json` and `calls.jsonl`; the caller has checked that
    the record is unchanged. The state of each storing run is today's.
    """
    folder = record_dir(repo, run)
    if not (folder / MODELS).exists():
        return None
    calls = _lines(folder / CALLS)
    read = [line for line in calls if line["answer"] is not None and not line["asked"]]
    counted: dict[tuple[str, str, bool], int] = {}
    for line in read:
        named = line["stored_by"] or line["not_confirmed"]
        if named is not None and RunRef(**named) != run:
            at = (named["area"], named["run_id"], line["stored_by"] is not None)
            counted[at] = counted.get(at, 0) + 1
    stored_by = [
        StoringRunAnswer(
            RunRef(area, run_id),
            count,
            confirmed,
            record_state(repo, RunRef(area, run_id)).state,
        )
        for (area, run_id, confirmed), count in sorted(counted.items())
    ]
    return AnswersOfRun(
        models=json.loads((folder / MODELS).read_text(encoding="utf-8")),
        given=sum(1 for line in calls if line["asked"]),
        read=len(read),
        stand_ins=sum(1 for line in read if line["stand_in"]),
        missing=sum(1 for line in calls if line["answer"] is None),
        stored_by=stored_by,
    )


def runs_reading(repo: Path, run: RunRef) -> list[RunNaming]:
    """The runs whose records name `run` as the run that stored answers they read.

    Read before a run folder is deleted, beside `record.runs_naming`. After
    the deletion the answer to a number of such a run says that the record of
    `run` is gone; the answers stay in the cache.
    """
    target = asdict(run)
    naming = []
    for other in all_runs(repo):
        if other == run:
            continue
        calls = record_dir(repo, other) / CALLS
        if not calls.exists() or run.run_id not in calls.read_text(encoding="utf-8"):
            continue
        lines = _lines(calls)
        held = sum(1 for line in lines if line["stored_by"] == target)
        named = sum(1 for line in lines if line["not_confirmed"] == target)
        if held:
            naming.append(RunNaming(other, f"read {held} answer(s) it stored"))
        if named:
            naming.append(
                RunNaming(other, f"read {named} answer(s) it stored (not confirmed)")
            )
    return naming


def render_model_answers(shown: AnswersOfRun) -> str:
    """The lines a person reads about the model answers behind a number."""
    lines = []
    for name, model in shown.models.items():
        requested = model["requested"]
        reported = model["reported_at_start"]
        lines.append(
            f"  model     {name}: {json.dumps(requested, sort_keys=True)}  "
            f"reported {json.dumps(reported, sort_keys=True)}"
        )
    counts = (
        f"  answers   {shown.given} given by the model in this run, "
        f"{shown.read} read from the cache, of those {shown.stand_ins} stand-in(s)"
    )
    lines.append(
        counts
        + (f"; {shown.missing} call(s) without an answer" if shown.missing else "")
    )
    for storing in shown.stored_by:
        today = {
            GONE: "its record is gone",
            NOT_ENDED: "it has not ended",
            CHANGED: "its record was changed after its end",
            UNCHANGED: "its record is unchanged",
        }[storing.state]
        held = "" if storing.confirmed else "not confirmed at the run; "
        lines.append(
            f"  stored by {storing.run.area} / {storing.run.run_id}: "
            f"{storing.answers} answer(s); {held}today {today}"
        )
    return "\n".join(lines)
