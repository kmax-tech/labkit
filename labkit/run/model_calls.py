"""model_calls — a run's model calls through labkit's backends, recorded in its record.

A script opens `ModelCalls` on its started run (`labkit.core.record.start_run`)
and asks every model through `ModelCalls.complete`. The record side is
`labkit.core.answers` (docs/design/path/record.md, section 9): the four files
in the run folder, the cache all runs of the lab share, the warnings. This
module adds what only the backends know:

- what answers under an alias and changes the answer (`answering`): backend
  and model, for ollama with the weights' digest, and the spec fields
  `llm.identity` leaves out — part of the key; the alias and the endpoints
  are not;
- whether labkit can tell which weights answer (`uncacheable`);
- what the server reports, read before an alias's first call and at the end
  of the run (`reported`, `reported_at_end`).

The cache lies in `cache/llm/` under the lab root, the folder that holds
`models.toml`, unless another folder is given.
"""

from __future__ import annotations

import re
import threading
from pathlib import Path
from typing import Any

from labkit.core import answers
from labkit.core.record import OpenRun
from labkit.formats.repo import lab_root
from labkit.run import llm, served_instrument
from labkit.run.llm_backends import auth_headers, cli_version
from labkit.run.llm_specs import BackendSpec, ClaudeCliSpec, OllamaSpec, OpenAISpec

#: an ollama weights digest that names weights (hex), unlike `unavailable`
#: or `MISMATCH:…`
_DIGEST = re.compile(r"[0-9a-f]+")


def uncacheable(alias: str) -> str | None:
    """Why labkit cannot tell which weights answer under ALIAS, or None: an
    ollama model whose weights digest is unknown or differs across endpoints,
    an openai alias whose endpoints report different vllm-swap
    configurations. A key for such a call would name no single model."""
    used = llm.spec(alias)
    # the REPORTED digest: a pinned alias whose endpoints disagree was
    # refused at resolution already
    if isinstance(used, OpenAISpec) and used.served_digest.startswith(
        served_instrument.MISMATCH
    ):
        return (
            f"{alias}: the endpoints serve different configurations "
            f"({used.served_digest}) — a key would name no single instrument"
        )
    if isinstance(used, OllamaSpec) and not _DIGEST.fullmatch(used.model_digest):
        return (
            f"{alias}: ollama reports no single weights digest "
            f"({used.model_digest}) — a key would name no weights"
        )
    return None


def answer_changing(alias: str) -> dict[str, Any]:
    """The spec fields of ALIAS that change the answer and `llm.identity`
    leaves out: claude-cli `input`, openai `reasoning` and, when one is
    known, the vllm-swap configuration that serves it
    (`llm.served_configuration`; a server that reports none adds no field),
    ollama `num_ctx`."""
    used = llm.spec(alias)
    if isinstance(used, ClaudeCliSpec):
        return {"input": used.input}
    if isinstance(used, OpenAISpec):
        fields: dict[str, Any] = {"reasoning": used.reasoning}
        served = llm.served_configuration(alias)
        if served is not None:
            fields["served_configuration"] = served
        return fields
    return {"num_ctx": used.num_ctx}


def answering(alias: str) -> dict[str, Any]:
    """What answers under ALIAS, as the key of a call holds it: the model
    (`llm.identity`) and the answer-changing spec fields (`answer_changing`)."""
    return {"model": llm.identity(alias), "spec": answer_changing(alias)}


def requested(used: BackendSpec) -> dict[str, Any]:
    """Backend, model name and endpoints as the lab's `models.toml` states them."""
    endpoints = [] if isinstance(used, ClaudeCliSpec) else list(used.endpoints)
    return {"backend": used.backend, "model": used.model, "endpoints": endpoints}


def reported(used: BackendSpec) -> dict[str, str | None]:
    """What the server of USED reported when the alias was resolved, in the
    three fields of `models.json`; None for a field the backend has no
    reading of. ollama: the weights' digest (`unavailable` and `MISMATCH:…`
    as reported). openai: the vllm-swap configuration digest; the version is
    read only after the first answer, since a proxy loads a model on its
    first request, so the start says "not reported". claude-cli: the CLI's
    version."""
    if isinstance(used, OllamaSpec):
        return {"weights": used.model_digest, "configuration": None, "version": None}
    if isinstance(used, OpenAISpec):
        return {
            "weights": None,
            "configuration": used.served_digest,
            "version": served_instrument.NOT_REPORTED,
        }
    return {"weights": None, "configuration": None, "version": cli_version()}


def reported_at_end(
    used: BackendSpec, start: dict[str, str | None]
) -> tuple[dict[str, str | None], list[str]]:
    """What the server of USED reports now, and what differs from START,
    the reading recorded before the alias's first call (`reported`), as
    sentences ([] when nothing does). Reads the server; makes no model
    call. ollama: the weights' digest of every endpoint, probed again.
    openai: `/health` of every endpoint; compared as
    `served_instrument.instrument_changes` says, with the version read after
    the alias's first answer; a server that reported no configuration at the
    start has nothing to compare. claude-cli: the CLI's version."""
    if isinstance(used, OllamaSpec):
        now = llm.ollama_digest_now(used.alias)
        differs = now != start["weights"]
        change = f"the weights digest changed from {start['weights']} to {now}"
        return {**start, "weights": now}, [change] if differs else []
    if isinstance(used, OpenAISpec):
        end = served_instrument.read_instrument(
            used.endpoints, used.model, auth_headers(used)
        )
        at_end = {**start, "configuration": end.digest, "version": end.vllm_version}
        if used.served_digest == served_instrument.NOT_REPORTED:
            return at_end, []
        first_version = llm.first_version(used.alias)
        return at_end, served_instrument.instrument_changes(
            used.served_digest, first_version, end
        )
    now = cli_version()
    differs = now != start["version"]
    change = f"the CLI version changed from {start['version']} to {now}"
    return {**start, "version": now}, [change] if differs else []


def default_cache(start: Path) -> Path:
    """`cache/llm/` under the lab root of START (the folder holding
    `models.toml`). Raises FileNotFoundError when no lab root is above."""
    root = lab_root(start)
    if root is None:
        raise FileNotFoundError(
            f"no models.toml above {start} — the cache lies in the lab's folder; "
            f"pass ModelCalls(..., cache=DIR)"
        )
    return root / "cache" / "llm"


class ModelCalls:
    """The model calls of one started run (module docstring).

    Opening it creates the cache folder (CACHE, else `default_cache` of the
    run's folder) and has the run read every called alias's server once more
    before it ends. With REPLAY only stored answers are read and no model is
    asked; the mode is fixed for the run. SAMPLE names the answers of this
    run as a whole: a run that repeats an experiment with answers of its own
    gives a name no stored answer carries, such as the number of the
    repetition, and every call of the run asks under it (`sample_of`).
    Raises FileNotFoundError when no CACHE is given and no `models.toml`
    stands above the run, ValueError for an empty SAMPLE."""

    def __init__(
        self,
        open_run: OpenRun,
        *,
        replay: bool = False,
        cache: Path | None = None,
        sample: str | None = None,
    ) -> None:
        if sample == "":
            raise ValueError("sample is an empty string; give a name or None")
        self.sample = sample
        self.recorded = answers.Answers(
            open_run, cache or default_cache(open_run.folder), replay=replay
        )
        self._recorded: dict[str, tuple[BackendSpec, dict[str, str | None]]] = {}
        self._lock = threading.Lock()
        # after the step `Answers` gave the run: first no call is open and
        # none is taken, then the servers are read
        open_run.before_end(self._read_servers_at_end)

    def complete(
        self,
        alias: str,
        prompt: str,
        *,
        system: str | None = None,
        temperature: float | None = None,
        timeout: int = 300,
        attempts: int = 6,
        raw: bool = False,
        stop: list[str] | None = None,
        max_tokens: int | None = None,
        redraw: int = 0,
        sample: str | None = None,
    ) -> answers.Used | None:
        """One completion, recorded: the stored answer if the cache holds
        one, else the model's (`answers.Answers.complete`); arguments,
        retries and errors of the model call as `llm.complete`'s. SAMPLE
        names one of several independent answers to the same call, REDRAW
        asks for another answer in place of one the script could not read
        (`answers.CallToModel`). None in a replay when the cache holds no
        answer. Before the alias's first call its model is recorded in
        `models.json` with what its server reported (`reported`); the
        token cap in the key and in the call's line is the one sent
        (`llm.DEFAULT_MAX_TOKENS` for a served backend when none is given)."""
        self._record_model(alias)
        sent_max_tokens = llm.max_tokens_sent(alias, max_tokens)
        call = answers.CallToModel(
            model=alias,
            answering=answering(alias),
            prompt=prompt,
            system=system,
            temperature=temperature,
            max_tokens=sent_max_tokens,
            stop=None if stop is None else tuple(stop),
            raw=raw,
            sample=self.sample_of(sample),
            redraw=redraw,
        )

        def ask() -> answers.Reply:
            response = llm.complete_response(
                alias,
                prompt,
                system=system,
                temperature=temperature,
                timeout=timeout,
                attempts=attempts,
                raw=raw,
                stop=stop,
                max_tokens=max_tokens,
            )
            answer = answers.ModelAnswer(
                response.text, response.thinking, response.finish_reason
            )
            beside = {"usage": response.usage._asdict(), "endpoint": response.endpoint}
            return answers.Reply(answer, beside)

        return self.recorded.complete(call, ask)

    def sample_of(self, sample: str | None) -> str | None:
        """The sample name a call of this run asks under: the call's own
        SAMPLE in a run without one, the run's for a call without one, and
        `<run's>/<call's>` when both are given."""
        if self.sample is None or sample is None:
            return self.sample or sample
        return f"{self.sample}/{sample}"

    def _record_model(self, alias: str) -> None:
        """On ALIAS's first call in this run, record its model and keep the
        reading of its server for the comparison at the end."""
        with self._lock:
            if alias not in self._recorded:
                used = llm.spec(alias)
                start = reported(used)
                self.recorded.add_model(
                    alias, requested(used), start, uncacheable(alias)
                )
                self._recorded[alias] = (used, start)

    def _read_servers_at_end(self) -> None:
        """The run's step before its end: read every called alias's server
        once more and record the reading (`answers.Answers.model_at_end`).
        A server that cannot be read does not refuse the end: the reading at
        the end is then the start's without values, and the change says why."""
        with self._lock:
            recorded = dict(self._recorded)
        for alias, (used, start) in recorded.items():
            try:
                at_end, changes = reported_at_end(used, start)
            except OSError as exc:
                at_end = dict.fromkeys(start)
                changes = [f"the server could not be read at the end ({exc})"]
            self.recorded.model_at_end(alias, at_end, changes)
