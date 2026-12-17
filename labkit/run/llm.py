"""llm — project LLM-backend scaffold (stdlib-only).

Experiments never hardcode endpoints or model ids: cluster addresses change,
and every run must record exactly which model answered. `models.toml` at the
repo root is the single place where backends live.

    import llm
    text = llm.complete("haiku", "Say OK")
    spec = llm.resolve("gpt-oss")     # dict -> put into runlog config, so
                                      # runs.tsv records model+backend+endpoint
                                      # + controls_temperature (see below)
    typed = llm.spec("gpt-oss")       # the immutable OllamaSpec every call
                                      # is made with (llm_specs)

Sampling control differs per backend: 'ollama' and 'openai' send a
temperature, 'claude-cli' cannot (the CLI exposes no such flag) and REFUSES
the argument rather than ignoring it. resolve() therefore reports 'controls_temperature',
which lands in the run config — so a run is never recorded as deterministic
when the backend never made it so.

'claude-cli' runs with an empty setting-sources list: the operator's
settings and CLAUDE.md files stay out of the call, and provenance() stamps
CLI version + isolation flags (see CLI_ISOLATION).

models.toml (each backend reads only its own keys — `llm_specs.OPTIONS`;
any other key, and a served backend without endpoints, is refused when the
alias is first resolved):
    [endpoints]                       # URLs live ONCE, under a name; a srun
    gamma1 = "http://gammaweb07.medien.uni-weimar.de:11490"   # reallocation
    # gamma2 = "http://gammawebNN.medien.uni-weimar.de:11491" # edits HERE only

    [models.haiku]
    backend = "claude-cli"            # subprocess `claude -p` (CLI auth, headless-safe)
    model = "claude-haiku-4-5-20251001"
    input = "prompt"                  # the prompt as the only message, beside the
                                      # CLI's fixed identity line (needs ANTHROPIC_API_KEY);
                                      # unset, "harness": the CLI adds its agent
                                      # system prompt, reminders and thinking

    [audit]
    model = "haiku"                   # labkit-audit's alias without --model
                                      # (`audit_alias`; unset: opus)

    [models.gpt-oss]
    backend = "ollama"
    model = "gpt-oss:latest"
    endpoints = ["gamma1"]            # names from [endpoints] or literal URLs
    num_ctx = 32768                   # context window ollama allots; without it
                                      # the server's default applies, and a
                                      # longer prompt is CUT, not refused —
                                      # see _check_prompt_fit

    [models.gpt-oss-vllm]
    backend = "openai"                # any OpenAI-compatible server: vLLM, sglang
    model = "openai/gpt-oss-20b"      # the SERVED model id (vllm serve <id>)
    endpoints = ["gamma2"]            # api_key_env = "MY_KEY_VAR" if the server
                                      # requires a key: the NAME of an environment
                                      # variable, never the key — the spec lands in
                                      # every run config. A literal `api_key` is
                                      # honoured but recorded verbatim there.
    reasoning = true                  # model thinks before answering: the server
                                      # must run --reasoning-parser so the trace
                                      # arrives in its own field; an answer whose
                                      # content carries no trace field fails loud
    instrument_digest = "3f2a9c01b7de"  # optional pin: the configuration digest a
                                      # vllm-swap proxy must report for `model`
                                      # (GET /health, instruments.<model>.digest);
                                      # another one, or none, refuses the alias

Behind a vllm-swap proxy (https://github.com/kmax-tech/vllm-swap) an openai
alias records which configuration served it: resolution reads `/health` and
records `served_digest` ("not reported" from a server without that /health:
plain vLLM, sglang); the first answer reads the running vLLM version; the end
of a run reads both again (`served_readings`), and runlog refuses to complete
a run whose instrument changed (`served_instrument`).

Two servers, SAME model: list both names — completions round-robin across
them and fail over when one drops. Model identity and serving endpoint are
different knobs: the model is a measurement parameter, the endpoint is
operations. But two servers are two INSTRUMENT INSTANCES (batch invariance:
the same item can answer differently depending on server state), so record
per row which endpoint answered — `llm.last_endpoint()` after each call —
and report results split by endpoint; the split must sit under the noise
ceiling. A DIFFERENT model on the second server is simply another alias
pointing at the other endpoint name.

What a call cost: `llm.last_usage()` right after `complete` returns — the
token counts the backend reported (`Usage`: prompt, output, cached, USD where
priced), per thread like `last_endpoint()`. A run that records them per row
or per batch can say what it cost; labkit-audit prints them beside the
prompt size.

For specialized calls (logprobs, raw payloads): use resolve(alias) for
endpoint/model and do your own HTTP — never a literal URL in the experiment.

While a run that may make no model call is open (`refusing_calls`, entered
by runlog for every derived run, `runlog.run(..., derived_from=…)`), every call
through `complete`, `complete_response` and `complete_many` raises
`CallRefused` before anything is sent, in every thread of the process. A
model reached by another client — own HTTP included — is not seen.
"""

from __future__ import annotations

import contextlib
import dataclasses
import http.client
import json
import shlex
import subprocess
import sys
import threading
import time
import tomllib
import urllib.error
import urllib.request
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from labkit.run import endpoint_lease, served_instrument
from labkit.formats import console
from labkit.formats.repo import MODELS_TOML, lab_root
from labkit.formats.runs import JsonObject
from labkit.run.llm_specs import (
    BackendSpec,
    alias_tables,
    ClaudeCliSpec,
    OllamaSpec,
    OpenAISpec,
    parse_spec,
    record,
)
from labkit.run.llm_backends import (
    BackendError,
    UnprovenAnswer,
    NO_USAGE,
    Response,
    Usage,
    CLI_ISOLATION,
    CLI_PROMPT_ONLY,
    CLI_PROMPT_ONLY_ENV,
    CLI_PROMPT_ONLY_SENT,
    CALL_STATE,
    auth_headers,
    cli_version,
    complete_claude_cli,
    complete_ollama_chat,
    complete_ollama_raw,
    complete_openai,
)


def find_models_toml() -> Path:
    """The lab's `models.toml`: `repo.lab_root` from the script's directory,
    else from the working directory (`models_toml_from`). Raises
    FileNotFoundError when neither has one above it."""
    found = models_toml_from(
        [
            Path(sys.argv[0]).resolve().parent if sys.argv[0] else Path.cwd(),
            Path.cwd(),
        ]
    )
    if found is None:
        raise FileNotFoundError(
            "models.toml not found (searched upward from script dir and cwd)"
        )
    return found


def models_toml_from(seeds: list[Path]) -> Path | None:
    """The `models.toml` a run resolves from SEEDS, tried in order: the
    nearest one above the first seed that has one (`repo.lab_root`); None
    when none has. The one resolution of the file — the run's
    (`find_models_toml`) and the audit's (`model_entry`) differ only in
    their seeds."""
    for seed in seeds:
        root = lab_root(seed)
        if root is not None:
            return root / MODELS_TOML
    return None


def models_toml_above(path: Path) -> list[Path]:
    """Every other `models.toml` above PATH's directory, nearest first: a
    script outside that directory resolves one of these instead of PATH
    (`models_toml_from`)."""
    above: list[Path] = []
    root = lab_root(path.parent.parent)
    while root is not None:
        above.append(root / MODELS_TOML)
        root = lab_root(root.parent) if root.parent != root else None
    return above


def _models_data() -> tuple[Path, dict[str, Any]]:
    """The lab's `models.toml` (`find_models_toml`) and its parsed tables —
    what every reader of the file's current state starts from. Reads the
    file; raises FileNotFoundError without it, ValueError when it is not
    TOML."""
    path = find_models_toml()  # home: this is the one reader
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc:
        raise ValueError(f"{path}: not TOML ({exc})") from exc
    return path, data


_FROZEN: dict[str, BackendSpec] = {}  # alias -> spec, fixed at first use per process
_FROZEN_LOCK = threading.Lock()


def spec(alias: str) -> BackendSpec:
    """Alias -> its typed backend spec (`ClaudeCliSpec`, `OllamaSpec`,
    `OpenAISpec`), what every call is made with.

    The spec is FROZEN per process at first use. `models.toml` is shared state:
    a cluster host changes with every allocation, and an experiment running in
    parallel must not have its backend swapped mid-run by whoever edits the
    file — the swap would be silent, and the run's config.json would keep
    naming the model that answered the first half. A new process picks up the
    edit; a running one keeps what it started with. The spec and every value
    in it are immutable (endpoints a tuple), so no caller can edit it. The
    first resolution of an alias holds a lock: two threads starting together
    get the same spec, not two readings of a file edited between them.

    Raises KeyError for an alias or endpoint name models.toml lacks,
    ValueError for a table its backend cannot hold (`parse_spec`).
    """
    with _FROZEN_LOCK:
        if alias not in _FROZEN:
            _FROZEN[alias] = _load_spec(alias)
        return _FROZEN[alias]


def resolve(alias: str) -> JsonObject:
    """Alias -> the spec as a run records it (`llm_specs.record`): put
    this into runlog's config. A new dict every call, from the frozen spec
    (`spec`)."""
    return record(spec(alias))


def identity(alias: str) -> JsonObject:
    """Which model answers under ALIAS: backend and model (`name@digest`
    for ollama), from the frozen spec. What a resumed output must share
    with the rows it continues (`lanes.Lanes.instrument`). The alias alone
    does not identify the model because its configuration can change.
    Endpoints are excluded: a cluster host can change while serving the
    same weights.

    """
    used = spec(alias)
    return {"backend": used.backend, "model": _answering_model(used)}


def served_configuration(alias: str) -> str | None:
    """The vllm-swap configuration digest that answers under ALIAS, or None
    when none is known — the one answer for the cache key
    (`llm_cache.key_inputs`) and the resume check of the two-lane judge
    (`lanes.Lanes.instrument`), so an answer of another configuration is
    neither a cache hit nor a resumable row. `llm.identity` leaves it out:
    identity is public API and unchanged.

    The pin `instrument_digest` when models.toml sets one (resolution has
    refused the alias unless the endpoints report exactly it); else the
    `served_digest` the endpoints reported, MISMATCH included; None for a
    server that reported none (plain vLLM, sglang) and for every other
    backend — without a pin, a proxy that stops answering /health is not
    told from a plain server."""
    used = spec(alias)
    if not isinstance(used, OpenAISpec):
        return None
    if used.instrument_digest is not None:
        return used.instrument_digest
    if used.served_digest == served_instrument.NOT_REPORTED:
        return None
    return used.served_digest


def _answering_model(used: BackendSpec) -> str:
    """The model name, with the weights' digest for ollama — one spelling
    for the row stamp (`provenance`) and the resume check (`identity`)."""
    if isinstance(used, OllamaSpec):
        return used.model + "@" + used.model_digest
    return used.model


def model_entry(alias: str | None, start: Path) -> str:
    """`[models.<alias>]` of the `models.toml` a run resolves from START
    (`models_toml_from`), as TOML lines under the file's path, or a
    sentence why not — what the audit is shown of a bound validation's
    alias as today's setting (`audit_prompt.validity_evidence`; what the
    validation ran with is its run record, `runs.recorded_models`). Every
    other `models.toml` above that file is named after it (`models_toml_above`):
    a script outside START may resolve that one, and the run record does not
    say which file a run read. Reads the file using the same alias lookup
    as `_load_spec` (`alias_tables`); changes no files. Missing aliases,
    unreadable files and invalid TOML return an explanatory sentence."""
    if alias is None:
        return "the bound protocol names no [model] alias"
    path = models_toml_from([start])
    if path is None:
        return f"alias = {alias!r}; no models.toml above {start}"
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        return f"alias = {alias!r}; {path} does not read: {exc}"
    try:
        table, _ = alias_tables(str(path), data, alias)
    except (KeyError, ValueError) as exc:
        return f"alias = {alias!r}; {exc.args[0]}"
    lines = [f"# from {path}", f"[models.{alias}]"]
    lines += [f"{k} = {json.dumps(v)}" for k, v in table.items()]
    lines += [
        f"# another models.toml stands above, at {other}: a script outside "
        f"{start} may resolve that one, and the run record does not say which "
        f"file a run read"
        for other in models_toml_above(path)
    ]
    return "\n".join(lines)


def aliases() -> list[str]:
    """The aliases the lab's `models.toml` defines, in file order — what a
    way out names when one alias cannot serve (`audit_decisions.other_alias_way`).
    FileNotFoundError without the file, ValueError when it is not TOML."""
    _, data = _models_data()
    models = data.get("models", {})
    return list(models) if isinstance(models, dict) else []


_SLOTS: list[frozenset[str]] = []  # the declared slots, fixed at first use per process


def exclusive_slots() -> frozenset[str]:
    """The canonical URLs (`endpoint_lease.canonical_endpoint`) the lab
    declares to be one model slot each — `[model_slots] exclusive = [...]`
    in its `models.toml`, names from `[endpoints]` or URLs; empty without
    the table. Only there does a second alias refuse (`endpoint_lease`).
    Fixed per process at first use, as `spec` is. Raises ValueError for a
    `[model_slots]` that is no table with only a list of strings
    `exclusive`, KeyError for a name `[endpoints]` lacks; FileNotFoundError
    without the file."""
    with _FROZEN_LOCK:
        if not _SLOTS:
            _SLOTS.append(_read_slots())
        return _SLOTS[0]


def _read_slots() -> frozenset[str]:
    """`exclusive_slots` as `models.toml` states it now."""
    path, data = _models_data()
    table = data.get("model_slots")
    if table is None:
        return frozenset()
    named = table.get("exclusive") if isinstance(table, dict) else None
    if (
        not isinstance(table, dict)
        or set(table) != {"exclusive"}
        or not isinstance(named, list)
        or not all(isinstance(n, str) for n in named)
    ):
        raise ValueError(
            f'{path} [model_slots]: expected only exclusive = ["<endpoint name or URL>", ...]'
        )
    names = data.get("endpoints", {})
    out = set()
    for n in named:
        url = n if "://" in n else names.get(n) if isinstance(names, dict) else None
        if not isinstance(url, str):
            raise KeyError(
                f"{path} [model_slots]: endpoint name {n!r} not in [endpoints]"
            )
        out.add(endpoint_lease.canonical_endpoint(url))
    return frozenset(out)


def cache_declared() -> bool:
    """Does the lab allow a cache of model answers across runs —
    `[llm_cache] enabled = true` in its `models.toml` (LAB-069 No LLM cache
    unless the lab declares one)? False without the table. Raises
    ValueError for an `[llm_cache]` that is no table, holds another key, or
    whose `enabled` is no boolean; FileNotFoundError without the file."""
    path, data = _models_data()
    table = data.get("llm_cache")
    if table is None:
        return False
    if (
        not isinstance(table, dict)
        or set(table) != {"enabled"}
        or not isinstance(table["enabled"], bool)
    ):
        raise ValueError(
            f"{path} [llm_cache]: expected a table with only enabled = true or false"
        )
    return table["enabled"]


def audit_alias(fallback: str) -> str:
    """The alias a lab names for its audits: `[audit] model` of `models.toml`,
    else FALLBACK. A round fixes its audit model in the lab's own file, so
    every audit record names the alias that answered; repointing the
    `opus` alias at another model would record "opus" for it. Raises
    ValueError for an `[audit]` that is no table, a model that is no string, or an alias `[models]` lacks;
    FileNotFoundError without the file."""
    path, data = _models_data()
    audit = data.get("audit")
    if audit is None:
        return fallback
    if not isinstance(audit, dict) or not isinstance(audit.get("model"), str):
        raise ValueError(f'{path} [audit]: expected a table with model = "<alias>"')
    alias = audit["model"]
    models = data.get("models", {})
    if not isinstance(models, dict) or alias not in models:
        raise ValueError(
            f"{path} [audit] model = {alias!r}: no such alias under [models]"
        )
    return alias


def _load_spec(alias: str) -> BackendSpec:
    """The spec of ALIAS as `models.toml` states it now — what `spec`
    freezes. For ollama the weights' digest is probed on every endpoint;
    for openai the served configuration digest (`served_digest`) is read
    from every endpoint's vllm-swap `/health`.

    Raises ValueError when an openai alias pins `instrument_digest` and
    the endpoints report another digest, none (`not reported`), or
    disagree (`MISMATCH:…`): the pin names the instrument a protocol was
    registered with, and an answer from another one, or from one nobody
    can name, would be measured under its name."""
    path, data = _models_data()
    table, names = alias_tables(str(path), data, alias)
    parsed = parse_spec(alias, table, names, str(path))
    # The model NAME is not the model.
    # "qwen2.5:7b" can mean different weights in three months; the digest
    # pins what actually answered. Best-effort — a run must not die because
    # the tags endpoint hiccups; "unavailable" is honest and visible.
    # With several endpoints, all are probed: serving DIFFERENT weights under
    # the same alias would silently mix two models into one run — that is a
    # defect, and the config says so loudly instead of picking one digest.
    if isinstance(parsed, OllamaSpec):
        auth = auth_headers(parsed)
        digest = _aggregate_digests(
            {ep: _ollama_digest(ep, parsed.model, auth) for ep in parsed.endpoints}
        )
        parsed = dataclasses.replace(parsed, model_digest=digest)
    if isinstance(parsed, OpenAISpec):
        served = served_instrument.read_instrument(
            parsed.endpoints, parsed.model, auth_headers(parsed)
        ).digest
        pinned = parsed.instrument_digest
        if pinned is not None and served != pinned:
            raise ValueError(
                f"{path} [models.{alias}]: instrument_digest = {pinned!r}, but "
                f"the endpoints' /health for {parsed.model!r} says {served!r} "
                f"(a digest, 'not reported', or MISMATCH of several) — serve "
                f"the configuration the pin names, or declare the change and "
                f"pin the new digest"
            )
        parsed = dataclasses.replace(parsed, served_digest=served)
    return parsed


def _aggregate_digests(per_endpoint: dict[str, str]) -> str:
    """One digest value for the run config, from per-endpoint probes.

    All reachable endpoints agree -> that digest. None reachable ->
    "unavailable". Disagreement -> "MISMATCH:..." — visible in every
    config.json, because a mixed-weights run must not look clean.
    """
    return served_instrument.agreed_value(list(per_endpoint.values()), "unavailable")


def _digest_from_tags(tags: dict, model: str) -> str:
    """Pure lookup: /api/tags payload -> short digest for `model`.

    Bare names match their :latest entry ("gpt-oss" -> "gpt-oss:latest").
    Unknown model -> "unavailable" rather than a guess.
    """
    want = {model, model if ":" in model else f"{model}:latest"}
    for m in tags.get("models", []):
        if m.get("name") in want or m.get("model") in want:
            # A proxy (KubeAI's ollama route) prefixes the digest with its
            # algorithm — "sha256:f8ceb…" — where ollama itself sends bare hex.
            # Cutting twelve characters off the prefixed form would leave
            # FIVE hex digits of pin.
            digest = str(m.get("digest", "")).removeprefix("sha256:")
            return digest[:12] or "unavailable"
    return "unavailable"


def _ollama_digest(
    endpoint: str, model: str, headers: dict[str, str] | None = None
) -> str:
    try:
        req = urllib.request.Request(
            f"{endpoint.rstrip('/')}/api/tags", headers=headers or {}
        )
        with urllib.request.urlopen(req, timeout=10) as r:
            return _digest_from_tags(json.loads(r.read().decode("utf-8")), model)
    except Exception:
        return "unavailable"


def ollama_digest_now(alias: str) -> str:
    """The weights digest ALIAS's endpoints report now, probed again and
    agreed across them (`_aggregate_digests`) — what the end of a run
    compares with the digest in the frozen spec (`model_calls`). Reads every
    endpoint's `/api/tags`; "unavailable" when none answers. Raises
    TypeError for an alias that is not ollama's."""
    used = spec(alias)
    if not isinstance(used, OllamaSpec):
        raise TypeError(f"{alias}: backend {used.backend} reports no weights digest")
    auth = auth_headers(used)
    return _aggregate_digests(
        {ep: _ollama_digest(ep, used.model, auth) for ep in used.endpoints}
    )


_TRANSIENT = (
    TimeoutError,
    ConnectionError,
    urllib.error.URLError,
    http.client.HTTPException,
    subprocess.TimeoutExpired,
    BackendError,
)
_RETRIES = {"n": 0}
_RETRIES_LOCK = threading.Lock()
# network hiccup, model reload, queue, outage — a ladder of ~3 min dies
# in a run of DNS/SSL failures, so the last steps wait 300 s.
_BACKOFF = (10, 45, 120, 300, 300)


def retries() -> int:
    """How many transport retries this process has made (for run metrics)."""
    return _RETRIES["n"]


def last_endpoint() -> str:
    """URL that served (or was tried by) this thread's most recent attempt;
    "" when that attempt went to claude-cli, and before the first."""
    return getattr(CALL_STATE, "endpoint", "")


def last_usage() -> Usage:
    """The token counts of this thread's most recent completion — read right
    after `complete` returns, like `last_endpoint`. NO_USAGE before the first
    call and when the backend reported none. labkit-audit prints it beside
    the prompt size, so every stamp can carry what the audit cost."""
    return getattr(CALL_STATE, "usage", NO_USAGE)


def last_thinking() -> str:
    """The reasoning trace of this thread's most recent completion — what a
    reasoning model wrote before its answer (ollama `thinking`, OpenAI-style
    `reasoning_content`/`reasoning`); "" when the backend returns none. Read
    it right after `complete` returns, like `last_endpoint`: the answer alone
    says what the model decided, the trace says why."""
    return getattr(CALL_STATE, "thinking", "")


def provenance(alias: str) -> dict:
    """Per-row provenance stamp for `batch.Store(prov=...)`.

    The facts that die when an output file loses its runs.tsv join: which
    model (name@digest) and which serving instance. `endpoint` is passed as a
    CALLABLE — Store evaluates it per append, because with a multi-endpoint
    alias the answering server differs from row to row. Add the run pointer
    yourself: `{**llm.provenance(alias), "run": run.run_id}`.

    For claude-cli the stamp also carries the CLI version, the flags and
    what the call sent besides the prompt (`cli_input`, `llm_specs.CliInput`):
    with `harness` the system prompt is the CLI's own, and these decide what
    else went into it.
    """
    used = spec(alias)
    prov: dict[str, Any] = {"model": _answering_model(used), "endpoint": last_endpoint}
    if isinstance(used, ClaudeCliSpec):
        prov["cli_version"] = cli_version()
        prompt_only = used.input == "prompt"
        prov["cli_flags"] = shlex.join(
            CLI_ISOLATION + (CLI_PROMPT_ONLY if prompt_only else [])
        ) + "".join(f" {k}={v}" for k, v in CLI_PROMPT_ONLY_ENV.items() if prompt_only)
        prov["cli_input"] = used.input
        if prompt_only:
            prov["cli_sent"] = CLI_PROMPT_ONLY_SENT
    return prov


# alias -> the vLLM version read right after its first answer in this
# process; an alias whose start digest was not reported is never read
_FIRST_VERSION: dict[str, str] = {}
_FIRST_VERSION_LOCK = threading.Lock()


def _read_first_version(used: OpenAISpec) -> None:
    """After USED's first answer in this process, read the running vLLM
    version from its proxy once: at resolution the alias is often not
    loaded yet (the proxy starts a model on its first request), right after
    an answer it is. Nothing for a server that reported no digest. A
    reading of NOT_REPORTED (a proxy before the version field) is kept as
    well and not read again: the end then has no version to compare with."""
    if used.served_digest == served_instrument.NOT_REPORTED:
        return
    with _FIRST_VERSION_LOCK:
        if used.alias in _FIRST_VERSION:
            return
        _FIRST_VERSION[used.alias] = served_instrument.read_instrument(
            used.endpoints, used.model, auth_headers(used)
        ).vllm_version


def first_version(alias: str) -> str:
    """The vLLM version read right after ALIAS's first answer in this
    process (`_read_first_version`); NOT_REPORTED when none was read."""
    with _FIRST_VERSION_LOCK:
        return _FIRST_VERSION.get(alias, served_instrument.NOT_REPORTED)


@dataclasses.dataclass(frozen=True)
class ServedAtEnd:
    """One openai alias at the end of a run: the digest read at resolution
    (`start_digest`), the vLLM version read after the first answer
    (`first_version`, NOT_REPORTED when none came), and the reading now
    (`end`)."""

    start_digest: str
    first_version: str
    end: served_instrument.ServedReading


def served_readings() -> dict[str, ServedAtEnd]:
    """Every openai alias this process resolved whose start digest was
    reported — process-wide, so also one resolved for an earlier run or
    only recorded, never called —, read once more now — what runlog compares and records at the
    end of a run (`served_instrument.instrument_changes`). Reads each
    alias's endpoints' `/health`; makes no model call. {} when no such
    alias was resolved."""
    with _FROZEN_LOCK:
        frozen = list(_FROZEN.values())
    with _FIRST_VERSION_LOCK:
        first = dict(_FIRST_VERSION)
    return {
        used.alias: ServedAtEnd(
            used.served_digest,
            first.get(used.alias, served_instrument.NOT_REPORTED),
            served_instrument.read_instrument(
                used.endpoints, used.model, auth_headers(used)
            ),
        )
        for used in frozen
        if isinstance(used, OpenAISpec)
        and used.served_digest != served_instrument.NOT_REPORTED
    }


#: the token cap ollama and openai send when the caller names none — a
#: request without one lets gpt-oss generate past a nominal limit
#: (tests/test_llm_chat_options.py)
DEFAULT_MAX_TOKENS = 512


def max_tokens_sent(alias: str, max_tokens: int | None) -> int | None:
    """The token cap a call of ALIAS sends when the caller gives MAX_TOKENS:
    the value itself, and for none given DEFAULT_MAX_TOKENS on ollama and
    openai, none on claude-cli. The one answer for the call
    (`_complete_once`), the cache key (`llm_cache.key_inputs`) and the
    record of a call (`model_calls`)."""
    if max_tokens is None and not isinstance(spec(alias), ClaudeCliSpec):
        return DEFAULT_MAX_TOKENS
    return max_tokens


def takes_max_tokens(alias: str) -> bool:
    """Whether ALIAS's backend takes a token cap: ollama and openai do,
    claude-cli has no flag for it. A caller that wants room for a long
    answer asks here before passing one (`complete` refuses an unhonoured
    cap)."""
    return not isinstance(spec(alias), ClaudeCliSpec)


class CallRefused(RuntimeError):
    """A model call made while a run that may make none is open
    (`refusing_calls`): raised before anything is sent, so no retry
    follows."""


# the open runs that refuse model calls, each with the sentence its refusal
# names; one table for the whole process, not per thread, so a worker
# thread a run starts is held like the thread that opened the run
_REFUSING: dict[str, str] = {}
_REFUSING_LOCK = threading.Lock()


@contextlib.contextmanager
def refusing_calls(run_id: str, why: str) -> Iterator[None]:
    """While the block runs, every `complete`, `complete_response` and
    `complete_many` (through `complete`) call in this process raises
    CallRefused naming RUN_ID and WHY before anything is sent: in any
    thread, and for every run of the process alike — the refusal is
    process-wide, and its sentence names the first refusing run. After the
    block, calls go through again. runlog enters it at `run.__enter__`, so
    a run object built and never entered refuses nothing. Raises ValueError
    when RUN_ID refuses already."""
    with _REFUSING_LOCK:
        if run_id in _REFUSING:
            raise ValueError(f"run {run_id} refuses model calls already")
        _REFUSING[run_id] = why
    try:
        yield
    finally:
        with _REFUSING_LOCK:
            del _REFUSING[run_id]


def _refuse_while_held(alias: str) -> None:
    """CallRefused for a call of ALIAS while a run refuses model calls
    (`refusing_calls`), naming the first such run; nothing otherwise."""
    with _REFUSING_LOCK:
        held = next(iter(_REFUSING.items()), None)
    if held is not None:
        run_id, why = held
        raise CallRefused(
            f"{alias}: no model call while run {run_id} is open — {why}; "
            f"nothing was sent"
        )


def complete(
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
) -> str:
    """One text completion, retrying transport failures (see _TRANSIENT).

    `max_tokens`: the answer's token cap. None leaves it to the backend —
    ollama and openai then send DEFAULT_MAX_TOKENS, the CLI its own; a value
    given to a backend that has no cap (claude-cli) is refused, as an
    unhonoured temperature is (`takes_max_tokens` asks first).

    `attempts` counts total tries, not extra ones; backoff follows _BACKOFF
    (10 s … 300 s, ~13 min in all, so a short outage is survived). Errors
    that no retry can fix — an unknown alias, a temperature the backend cannot
    honour, a claude-cli reply another model wrote (`UnprovenAnswer`), a
    call while a run refuses model calls (`CallRefused`) — are raised
    immediately. Pass attempts=1 to disable.
    """
    return complete_response(
        alias,
        prompt,
        system=system,
        temperature=temperature,
        timeout=timeout,
        attempts=attempts,
        raw=raw,
        stop=stop,
        max_tokens=max_tokens,
    ).text


def complete_response(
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
) -> Response:
    """`complete` with everything the call returned (`Response`): the
    text, the reasoning trace, the finish reason, the usage, the endpoint
    and the decoded reply — what a cache of raw answers keeps
    (`llm_cache`). Arguments, retries and errors as `complete`'s; while a
    run refuses model calls, CallRefused before the first attempt
    (`refusing_calls`)."""
    _refuse_while_held(alias)
    for attempt in range(1, attempts + 1):
        CALL_STATE.thinking = ""  # never a previous call's trace
        CALL_STATE.usage = NO_USAGE  # nor its token counts
        CALL_STATE.finish_reason = None  # nor its finish reason
        CALL_STATE.body = None  # nor its reply
        CALL_STATE.endpoint = ""  # nor its server: claude-cli has none
        try:
            text = _complete_once(
                alias,
                prompt,
                system=system,
                temperature=temperature,
                timeout=timeout,
                raw=raw,
                stop=stop,
                max_tokens=max_tokens,
            )
            return Response(
                text=text,
                thinking=CALL_STATE.thinking,
                finish_reason=CALL_STATE.finish_reason,
                usage=CALL_STATE.usage,
                endpoint=last_endpoint(),
                body=CALL_STATE.body,
            )
        except UnprovenAnswer:
            raise  # the request carries it: a retry repeats the cost, not the cure
        except _TRANSIENT as exc:
            if isinstance(exc, urllib.error.HTTPError) and exc.code < 500:
                # the server answered, and the answer is about the request:
                # a wrong model id (404), a missing key (401), a prompt the
                # server refuses (400) — no retry changes it, and HTTPError
                # is a URLError (a retry would spend six attempts, 13 min)
                raise BackendError(
                    f"{alias}: HTTP {exc.code} {exc.reason} — the server refused "
                    f"the request, not the connection; check the alias in "
                    f"models.toml (model id, api_key_env) and the prompt"
                ) from exc
            if attempt == attempts:
                # Exhausted retries ALWAYS raise BackendError, no matter what
                # the backend threw. Otherwise WHICH exception escapes depends
                # on the backend: claude-cli throws BackendError (a
                # RuntimeError), ollama throws URLError/TimeoutError — no
                # RuntimeErrors. A caller with "except RuntimeError" is then
                # correct on one backend and loses its whole batch on the
                # other. One documented type =
                # one thing to catch; the original exception stays attached
                # via "from exc".
                if isinstance(exc, BackendError):
                    raise
                raise BackendError(
                    f"{alias}: {type(exc).__name__} after {attempts} attempts: "
                    f"{str(exc)[:200]}"
                ) from exc
            with _RETRIES_LOCK:
                _RETRIES["n"] += 1
            # The backoff must outlive a MODEL LOAD, not just a network
            # hiccup: a 13 GB model takes ~90 s into VRAM, and 5/15 s pauses
            # all fizzle before that.
            wait = _BACKOFF[min(attempt - 1, len(_BACKOFF) - 1)]
            console.progress(
                "llm",
                f"{type(exc).__name__} on attempt {attempt}/{attempts} "
                f"({str(exc)[:300]}) — retrying in {wait}s",
            )
            time.sleep(wait)
    raise AssertionError("unreachable")


def complete_many(
    alias: str, prompts: list[str], *, workers: int = 4, **kw: Any
) -> list[str]:
    """complete() over many independent prompts, results in input order.

    A thread pool of `workers`; each worker calls complete() with the same
    keyword arguments, so retries and the retry counter behave as in the
    serial case. claude-cli spawns one process per call (~300 MB), which
    bounds `workers` by RAM, not by the API. Independent prompts only — a
    tournament's pairs, never a conversation.
    """
    if workers <= 1 or len(prompts) <= 1:
        return [complete(alias, p, **kw) for p in prompts]
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(lambda p: complete(alias, p, **kw), prompts))


def _complete_once(
    alias: str,
    prompt: str,
    *,
    system: str | None = None,
    temperature: float | None = None,
    timeout: int = 300,
    raw: bool = False,
    stop: list[str] | None = None,
    max_tokens: int | None = None,
) -> str:
    """One text completion via the alias' backend. Returns the answer text.

    temperature: the 'ollama' and 'openai' backends send it; 'claude-cli'
    has no such flag. Passing a value to a backend that cannot honour it
    raises instead of silently ignoring it —
    a run must not be documented as "temperature 0" when nothing set it.

    Dispatches to one adapter per backend; each adapter owns its protocol
    (CLI flags, ollama /api/generate or /api/chat, OpenAI /v1).
    """
    used = spec(alias)
    # A serving endpoint is ONE model slot: a second alias against it makes
    # both stages swap the model back and forth, and the timeouts come back as
    # empty answers that a quality check counts as a parser finding. The lease sits
    # HERE and not in the calling script on purpose — a rule a script has to
    # remember is an intention (endpoint_lease's docstring carries the chain).
    if not isinstance(used, ClaudeCliSpec):
        endpoint_lease.acquire(alias, list(used.endpoints), exclusive_slots())
    if isinstance(used, ClaudeCliSpec):
        return complete_claude_cli(
            used,
            prompt,
            system=system,
            temperature=temperature,
            timeout=timeout,
            raw=raw,
            stop=stop,
            max_tokens=max_tokens,
        )
    max_tokens = max_tokens_sent(alias, max_tokens)
    assert max_tokens is not None, "a served backend always sends a cap"
    if isinstance(used, OllamaSpec):
        call = complete_ollama_raw if raw else complete_ollama_chat
        return call(
            used,
            prompt,
            system=system,
            temperature=temperature,
            timeout=timeout,
            stop=stop,
            max_tokens=max_tokens,
        )
    text = complete_openai(
        used,
        prompt,
        system=system,
        temperature=temperature,
        timeout=timeout,
        raw=raw,
        stop=stop,
        max_tokens=max_tokens,
    )
    _read_first_version(used)
    return text
