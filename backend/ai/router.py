"""Talks to free-tier and open-weight language models, and gives up politely when none of them answer.

Every provider here speaks the same chat format. A call has one time limit for everything: all providers,
retries and repairs together. When it runs out, the caller gets None and uses the rule-based coach.
"""

from __future__ import annotations

import copy
import hashlib
import ipaddress
import json
import math
import os
import re
import secrets
import threading
import time
from collections import OrderedDict, deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlsplit

import httpx

DEADLINE = 8.0
CALLS_PER_CASE = 60
TRIP_AFTER = 2  # failures in a row
COOL_DOWN = 60.0
MODEL_LIST_AGE = 600.0
MAX_BODY = 400_000
LONGEST_WAIT = 3.0  # seconds to wait for a busy model when nobody else can answer
CACHE_AGE, CACHE_SIZE = 600.0, 400
MAX_TOKENS = {"small": 1200, "large": 4000, "sight": 1500}

# Addresses, key names and model ids checked against each provider's own pages on 23 December 2026.
# The live list decides at run time. "small" is for wording and intent, "models" for reading a whole board.
# "paid" services are asked only when the free ones cannot answer, unless AI_PROVIDERS sets the order.
DEFAULTS: dict[str, dict] = {
    "groq": {
        "url": "https://api.groq.com/openai/v1",
        "keys": ("GROQ_API_KEY",),
        "models": ("openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"),
        "small": ("openai/gpt-oss-20b", "openai/gpt-oss-120b", "qwen/qwen3.8-27b"),  # each has its own free limit
        "sight": ("qwen/qwen3.8-27b",),
        "extra": {"reasoning_effort": "low"},
    },
    "gemini": {
        "url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "keys": ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
        "models": ("gemini-3.8-flash", "gemini-3.5-flash-lite"),
        "small": ("gemini-3.5-flash-lite", "gemini-3.8-flash"),
        "sight": ("gemini-3.8-flash", "gemini-3.5-flash-lite"),
        "extra": {"reasoning_effort": "low"},
    },
    "cerebras": {
        "url": "https://api.cerebras.ai/v1",
        "keys": ("CEREBRAS_API_KEY",),
        "models": ("gpt-oss-120b", "qwen-3.8-27b"),
        "small": ("gpt-oss-120b", "qwen-3.8-27b"),
        "extra": {"reasoning_effort": "low"},
    },
    "sambanova": {
        "url": "https://api.sambanova.ai/v1",
        "keys": ("SAMBANOVA_API_KEY",),
        "models": ("gpt-oss-120b", "GLM-5.3", "gemma-4-31B-it"),
        "small": ("gemma-4-31B-it", "gpt-oss-120b", "MiniMax-M3.1-Flash"),
        "extra": {},
    },
    "nvidia": {
        "url": "https://integrate.api.nvidia.com/v1",
        "keys": ("NVIDIA_API_KEY",),
        "models": ("openai/gpt-oss-120b", "z-ai/glm-5.3-flash", "openai/gpt-oss-20b"),
        "small": ("openai/gpt-oss-120b", "openai/gpt-oss-20b"),
        "extra": {},
    },
    "openrouter": {
        "url": "https://openrouter.ai/api/v1",
        "keys": ("OPENROUTER_API_KEY",),
        "models": ("openai/gpt-oss-120b:free", "google/gemma-4-31b-it:free", "nvidia/nemotron-3.5-super-vl:free", "openrouter/free"),
        "sight": ("google/gemma-4-31b-it:free", "nvidia/nemotron-3.5-super-vl:free"),
        "extra": {"reasoning": {"effort": "low"}},
    },
    "ollama": {
        "url": "",  # only used when OLLAMA_BASE_URL is set
        "keys": ("OLLAMA_API_KEY",),
        "models": ("gpt-oss:20b", "qwen3:8b"),
        "small": ("qwen3:8b", "gpt-oss:20b"),
        "extra": {},
    },
    "mistral": {
        "url": "https://api.mistral.ai/v1",
        "keys": ("MISTRAL_API_KEY",),
        "models": ("mistral-5-flash", "mistral-small-latest"),
        "small": ("mistral-small-latest", "mistral-5-nano"),
        "extra": {},
        "paid": True,
    },
    "huggingface": {
        "url": "https://router.huggingface.co/v1",
        "keys": ("HF_TOKEN", "HUGGINGFACE_API_KEY"),
        "models": ("openai/gpt-oss-120b", "deepseek-ai/DeepSeek-V4.1-Flash"),
        "small": ("openai/gpt-oss-120b", "meta-llama/Llama-3.1-8B-Instruct", "deepseek-ai/DeepSeek-V4.1-Flash"),
        "extra": {},
        "paid": True,
    },
    "together": {
        "url": "https://api.together.ai/v1",
        "keys": ("TOGETHER_API_KEY",),
        "models": ("zai-org/GLM-5.3-Flash", "MiniMaxAI/MiniMax-M3.1-Flash"),
        "small": ("Prism-ML/Ternary-Bonsai-27B", "Qwen/Qwen3.5-9B", "zai-org/GLM-5.3-Flash"),
        "extra": {},
        "paid": True,
    },
    "fireworks": {
        "url": "https://api.fireworks.ai/inference/v1",
        "keys": ("FIREWORKS_API_KEY",),
        "models": ("accounts/fireworks/models/glm-5p3-flash", "accounts/fireworks/models/gpt-oss-120b"),
        "extra": {},
        "paid": True,
    },
    "deepinfra": {
        "url": "https://api.deepinfra.com/v1/openai",
        "keys": ("DEEPINFRA_API_KEY", "DEEPINFRA_TOKEN"),
        "models": ("openai/gpt-oss-120b", "deepseek-ai/DeepSeek-V4-Flash-0731"),
        "small": ("openai/gpt-oss-120b", "openai/gpt-oss-20b"),
        "extra": {},
        "paid": True,
    },
}

# Open-weight families, best guess first, for when a provider offers none of the ids above.
FAMILIES = ("gpt-oss", "qwen", "llama", "gemma", "mistral", "ministral", "glm", "deepseek", "nemotron", "minimax")
_NOT_CHAT = re.compile(
    r"embed|whisper|guard|moderat|rerank|tts|asr|speech|audio|voxtral|transcri|ocr|image|vision-only|flux|diffusion"
    r"|reward|parse|\bbase\b|safety|translate|video|retriev|clip|math|coder|codestral",
    re.I,
)
TARGET = {"small": 20.0, "large": 120.0}  # billions of weights


@dataclass
class Provider:
    name: str
    url: str
    key: str = field(repr=False)
    models: tuple[str, ...]
    extra: dict = field(default_factory=dict)
    live: set[str] | None = None
    live_at: float = -1e9
    failures: int = 0
    open_until: float = -1e9
    small: tuple[str, ...] = ()
    sight: tuple[str, ...] = ()  # models that can look at a picture
    paid: bool = False
    chosen: bool = False  # the owner named the models, so never swap in another one
    resting: dict[str, float] = field(default_factory=dict)  # model -> when it may be asked again
    strikes: dict[str, int] = field(default_factory=dict)  # busy answers in a row
    plain: set[str] = field(default_factory=set)  # models that refused the optional settings

    def wanted(self, size: str) -> tuple[str, ...]:
        if size == "sight":
            return self.sight
        return self.small if size == "small" and self.small else self.models

    @property
    def free_only(self) -> bool:
        return self.name == "openrouter" or (urlsplit(self.url).hostname or "").endswith("openrouter.ai")


@dataclass(frozen=True)
class Reply:
    data: dict
    model: str
    provider: str
    recorded: str | None = None  # the date, when this is a replay

    @property
    def source(self) -> str:
        return f"{self.model} (recorded {self.recorded})" if self.recorded else self.model


def _is_free(model: str) -> bool:
    return model.endswith(":free") or model == "openrouter/free"


def _names(value: object) -> tuple[str, ...]:
    parts = value.split(",") if isinstance(value, str) else value if isinstance(value, list | tuple) else ()
    return tuple(dict.fromkeys(m.strip()[:200] for m in parts if isinstance(m, str) and m.strip()))


def _safe_url(url: object) -> str:
    """https anywhere, plain http only on the owner's own machine or network, because the key travels with it."""
    if not isinstance(url, str):
        return ""
    url = url.strip().rstrip("/").removesuffix("/chat/completions")
    try:
        parts = urlsplit(url)
        host = parts.hostname or ""
    except ValueError:
        return ""
    if not host or parts.username or parts.query:
        return ""
    if parts.scheme == "https":
        return url
    try:
        near = ipaddress.ip_address(host).is_private
    except ValueError:
        near = "." not in host or host.endswith((".local", ".internal"))
    return url if parts.scheme == "http" and near else ""


def _own_endpoints(env: Mapping[str, str]) -> list[Provider]:
    """AI_ENDPOINTS: [{"name", "url", "key_env", "models"}]. The key stays in the variable that `key_env` names."""
    try:
        listed = json.loads(env.get("AI_ENDPOINTS", "") or "[]")
    except (ValueError, RecursionError):
        return []
    out = []
    for spec in listed[:20] if isinstance(listed, list) else []:
        if not isinstance(spec, dict):
            continue
        name = re.sub(r"[^a-z0-9_-]", "", str(spec.get("name") or "").lower())[:30]
        url, key_env = _safe_url(spec.get("url")), spec.get("key_env")
        key = env.get(str(key_env), "").strip() if key_env else "none"
        if not name or not url or not key:
            continue
        models, small, sight = spec.get("models"), (), _names(spec.get("sight"))
        if isinstance(models, dict):
            models, small = models.get("large") or models.get("small"), _names(models.get("small"))
        models = _names(models)
        out.append(Provider(name, url, key, models, small=small, sight=sight, chosen=bool(models)))
    return out


def providers_from_env(env: Mapping[str, str]) -> list[Provider]:
    found: dict[str, Provider] = {}
    for name, spec in DEFAULTS.items():
        key = next((env[k].strip() for k in spec["keys"] if env.get(k, "").strip()), "")
        url = spec["url"]
        if name == "ollama":
            url = env.get("OLLAMA_BASE_URL", "").strip().rstrip("/")
            if not url:
                continue
            url, key = url if url.endswith("/v1") else url + "/v1", key or "ollama"
        if not key:
            continue
        prefix = name.upper()
        chosen = _names(env.get(f"{prefix}_MODELS", ""))
        small = _names(env.get(f"{prefix}_SMALL_MODELS", "")) or chosen or spec.get("small", ())
        found[name] = Provider(name, url, key, chosen or spec["models"], dict(spec["extra"]), small=small,
                               sight=_names(env.get(f"{prefix}_SIGHT_MODELS", "")) or spec.get("sight", ()),
                               paid=spec.get("paid", False), chosen=bool(chosen))  # fmt: skip
    for own in _own_endpoints(env):
        found[own.name] = own
    for p in found.values():
        if p.free_only:  # free models only, whatever the settings say
            p.models = tuple(m for m in p.models if _is_free(m))
            p.small = tuple(m for m in p.small if _is_free(m))
            p.sight = tuple(m for m in p.sight if _is_free(m))
    if env.get("AI_PROVIDERS", "").strip():
        order = [n.strip().lower() for n in env["AI_PROVIDERS"].split(",")]
        return [found[n] for n in dict.fromkeys(order) if n in found]
    return sorted(found.values(), key=lambda p: p.paid)


def pick_open(live: set[str], size: str, free_only: bool = False) -> tuple[str, ...]:
    """Up to three models of a known open-weight family from a provider's own list, near the right size."""
    ranked = []
    for model in live:
        name = model.lower().rsplit("/", 1)[-1]
        family = next((i for i, f in enumerate(FAMILIES) if name.startswith(f) or f"-{f}" in name), None)
        if family is None or _NOT_CHAT.search(model) or (free_only and not _is_free(model)):
            continue
        weights = re.findall(r"(?<![a-z\d.])(\d+(?:\.\d+)?)b(?![a-z])", name)
        off = abs(math.log(max(float(weights[0]), 0.1) / TARGET[size])) if weights else 1.5
        ranked.append((round(off), family, off, model))
    return tuple(m for *_, m in sorted(ranked)[:3])


class Recorder:
    """Saves real replies to one JSON file, and plays them back with the model and date they came from."""

    def __init__(self, path: str | Path, saving: bool = False):
        self.path, self.saving = Path(path), saving
        self._lock = threading.Lock()
        try:
            loaded = json.loads(self.path.read_text(encoding="utf-8"))
            self.entries: dict[str, dict] = loaded if isinstance(loaded, dict) else {}
        except (OSError, ValueError):
            self.entries = {}

    @staticmethod
    def key(messages: list[dict]) -> str:
        return hashlib.sha256(json.dumps(messages, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:24]

    def find(self, messages: list[dict]) -> Reply | None:
        e = self.entries.get(self.key(messages))
        if not (isinstance(e, dict) and isinstance(e.get("data"), dict) and e.get("model") and e.get("recorded_at")):
            return None
        return Reply(e["data"], e["model"], e.get("provider", ""), str(e["recorded_at"])[:10])

    def save(self, messages: list[dict], reply: Reply) -> None:
        if not self.saving:
            return
        with self._lock:
            self.entries[self.key(messages)] = {
                "model": reply.model,
                "provider": reply.provider,
                "recorded_at": datetime.now(UTC).isoformat(timespec="seconds"),
                "data": reply.data,
            }
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                part = self.path.with_suffix(".part")
                part.write_text(json.dumps(self.entries, indent=1, ensure_ascii=False), encoding="utf-8")
                part.replace(self.path)
            except OSError:
                pass


class _Failed(Exception):
    def __init__(self, outcome: str, model_only: bool = False, wait: float | None = None):
        super().__init__(outcome)
        self.outcome, self.model_only, self.wait = outcome, model_only, wait


class Router:
    def __init__(
        self,
        providers: list[Provider] | None = None,
        transport: httpx.BaseTransport | None = None,
        calls_per_case: int = CALLS_PER_CASE,
        deadline: float = DEADLINE,
        recorder: Recorder | None = None,
        replay_only: bool = False,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
        rotate: bool = False,
        cache_size: int = 0,
    ):
        self.providers = providers or []
        self.calls_per_case, self.deadline = calls_per_case, deadline
        self.recorder, self.replay_only = recorder, replay_only
        self.log: deque[dict] = deque(maxlen=2000)
        self._transport, self._clock, self._sleep = transport, clock, sleep
        self._client: httpx.Client | None = None
        self._spent: OrderedDict[str, int] = OrderedDict()
        self._lock = threading.Lock()
        self.rotate, self.cache_size, self._turn = rotate, cache_size, secrets.randbelow(1000)
        self._cache: OrderedDict[str, tuple[float, Reply]] = OrderedDict()

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None, **kwargs) -> Router:
        """AI_MODE is live (default), record, replay or off."""
        env = os.environ if env is None else env
        mode = env.get("AI_MODE", "live").strip().lower()
        path = env.get("AI_RECORDINGS", "").strip()

        def positive(name: str, default: float) -> float:
            try:
                value = float(env.get(name, ""))
            except ValueError:
                return default
            return value if 0 < value < 1e6 else default

        return cls(
            providers=providers_from_env(env) if mode in ("live", "record") else [],
            recorder=Recorder(path, saving=mode == "record") if path and mode in ("record", "replay") else None,
            replay_only=mode == "replay",
            calls_per_case=int(positive("AI_CALLS_PER_CASE", CALLS_PER_CASE)),
            deadline=positive("AI_DEADLINE", DEADLINE),
            **{"rotate": not env.get("AI_PROVIDERS", "").strip(), "cache_size": CACHE_SIZE} | kwargs,
        )

    @property
    def available(self) -> bool:
        return bool(self.providers) or bool(self.replay_only and self.recorder and self.recorder.entries)

    def status(self) -> list[dict]:
        """For the benchmark and a limits page. Holds no keys and no addresses."""
        now = self._clock()
        return [
            {
                "provider": p.name, "models": list(self._usable(p, "large")), "small": list(self._usable(p, "small")),
                "resting": p.open_until > now, "resting_models": sorted(m for m, t in p.resting.items() if t > now),
            }
            for p in self.providers
        ]  # fmt: skip

    # ---- one question

    def ask(
        self,
        messages: list[dict],
        fields: tuple[str, ...],
        case_id: str | None = None,
        purpose: str = "",
        until: float | None = None,
        size: str = "small",
    ) -> Reply | None:
        """A JSON object that has `fields`, or None. Never raises. `size` is "small" (words), "large" (a board) or "sight" (a picture)."""
        try:
            if self.recorder and self.replay_only:
                return self.recorder.find(messages)
            until = self.new_deadline() if until is None else until
            size = size if size in MAX_TOKENS else "small"
            remembered = self._cache_key(messages, fields, size)
            if reply := self._recall(remembered):
                return reply
            reply = self._ask_all(messages, fields, case_id, purpose, until, size)
            if reply:
                self._remember(remembered, reply)
                if self.recorder:
                    self.recorder.save(messages, reply)
            return reply
        except Exception as error:  # noqa: BLE001 - a coach problem must never stop a repair
            self.log.append({"at": _now(), "provider": "", "model": "", "purpose": purpose, "ms": 0,
                             "outcome": f"error: {type(error).__name__}"})  # fmt: skip
            return None

    def _ask_all(self, messages, fields, case_id, purpose, until, size) -> Reply | None:
        order, given_up = self._order(), set()  # given_up: providers and models that already failed this question
        for turn in range(3):
            for i, provider in enumerate(order):
                left = until - self._clock()
                if left <= 0:
                    return None
                # A provider that hangs may not use up the time of the ones after it.
                limit = until if i == len(order) - 1 else until - left + max(0.6 * left, min(left, 3.0))
                if provider.open_until > self._clock() or provider.name in given_up:
                    continue
                try:
                    self._refresh(provider, limit)
                    reply = self._ask_provider(
                        provider, messages, fields, case_id, purpose, limit, size, given_up
                    )
                except _Failed as failed:
                    if failed.outcome == "budget":
                        return None
                    if failed.outcome != "busy":
                        given_up.add(provider.name)
                        self._note_failure(provider, failed)
                    continue
                except Exception as error:  # noqa: BLE001
                    self._record(provider, "", purpose, 0.0, f"error: {type(error).__name__}")
                    given_up.add(provider.name)
                    self._note_failure(provider, _Failed("error"))
                    continue
                provider.failures = 0
                return reply
            wait = self._soonest(order, size, given_up)
            if turn == 2 or wait is None or wait > LONGEST_WAIT or self._clock() + wait >= until - 0.5:
                return None
            self._sleep(wait)
        return None

    def new_deadline(self, seconds: float | None = None) -> float:
        return self._clock() + (self.deadline if seconds is None else seconds)

    def _order(self) -> list[Provider]:
        """Start from a different provider each time so daily limits are shared. Paid ones stay last."""
        if not self.rotate or len(self.providers) < 2:
            return list(self.providers)
        with self._lock:
            self._turn += 1
            turn = self._turn
        out = []
        for paid in (False, True):
            group = [p for p in self.providers if p.paid is paid]
            at = turn % len(group) if group else 0
            out += group[at:] + group[:at]
        return out

    def _soonest(self, order: list[Provider], size: str, given_up: set) -> float | None:
        """Seconds until the first busy model may be asked again."""
        now, waits = self._clock(), []
        for p in order:
            if p.name not in given_up and p.open_until <= now:
                waits += [
                    p.resting[m] - now
                    for m in self._usable(p, size)[:4]
                    if p.resting.get(m, 0) > now and (p.name, m) not in given_up
                ]
        return round(min(waits), 3) if waits else None

    def _cache_key(self, messages, fields, size) -> str:
        return f"{Recorder.key(messages)}/{size}/{','.join(fields)}" if self.cache_size else ""

    def _recall(self, key: str) -> Reply | None:
        with self._lock:
            at, reply = self._cache.get(key, (-1e9, None))
            if reply is None or self._clock() - at > CACHE_AGE:
                return None
            self._cache.move_to_end(key)
        return replace(reply, data=copy.deepcopy(reply.data))

    def _remember(self, key: str, reply: Reply) -> None:
        if not key:
            return
        with self._lock:
            self._cache[key] = (self._clock(), replace(reply, data=copy.deepcopy(reply.data)))
            while len(self._cache) > self.cache_size:
                self._cache.popitem(last=False)

    def _note_failure(self, provider: Provider, failed: _Failed) -> None:
        if failed.outcome in ("bad json", "no model", "model refused"):
            return
        with self._lock:
            provider.failures += 1
            if provider.failures >= TRIP_AFTER or failed.outcome in ("unreachable", "refused key"):
                provider.open_until = self._clock() + COOL_DOWN

    def _rest(self, provider: Provider, model: str, wait: float | None) -> None:
        """A busy model rests for as long as it asked. Its neighbours on the same provider stay available."""
        with self._lock:
            strikes = provider.strikes.get(model, 0)
            provider.strikes[model] = strikes + 1
            if wait is None:
                wait = min(0.4 * 2**strikes, COOL_DOWN)
            provider.resting[model] = self._clock() + min(max(wait, 0.4), 3600.0)

    def _usable(self, provider: Provider, size: str = "large") -> tuple[str, ...]:
        wanted = provider.wanted(size)
        if provider.live is None:
            return wanted
        found = tuple(m for m in wanted if m in provider.live or self._routed(provider, m))
        if found or provider.chosen or size == "sight":
            return found
        others = provider.models if size == "small" else provider.small
        return tuple(m for m in others if m in provider.live) or pick_open(provider.live, size, provider.free_only)

    @staticmethod
    def _routed(provider: Provider, model: str) -> bool:
        """Hugging Face lets the owner add a route to a model id, as in "org/model:cheapest"."""
        return provider.name == "huggingface" and model.rsplit(":", 1)[0] in (provider.live or ())

    def _refresh(self, provider: Provider, until: float) -> None:
        if self._clock() - provider.live_at < MODEL_LIST_AGE:
            return
        try:
            status, _, body = self._http("GET", provider, "/models", None, min(until, self._clock() + 3.0))
        except httpx.HTTPError as error:
            if isinstance(error, httpx.ReadTimeout) and provider.chosen:
                return  # a small server of one's own is busy answering, and its models were named anyway
            self._record(provider, "", "models", 0.0, "unreachable")
            raise _Failed("unreachable") from error
        if status in (401, 403):
            raise _Failed("refused key")
        listed = body.get("data") if isinstance(body, dict) else body  # Together sends a bare list
        if status == 200 and isinstance(listed, list):
            ids = {str(m.get("id", "")) for m in listed if isinstance(m, dict)}
            for m in listed:
                aliases = m.get("aliases") if isinstance(m, dict) else None
                ids |= {str(a) for a in aliases} if isinstance(aliases, list) else set()
            provider.live = {i.removeprefix("models/") for i in ids if i}  # Google writes "models/gemini-..."
            for m in dict.fromkeys(provider.models + provider.small + provider.sight):
                if m not in provider.live and not self._routed(provider, m):
                    self._record(provider, m, "models", 0.0, "not offered")
        provider.live_at = self._clock()

    def _ask_provider(self, provider, messages, fields, case_id, purpose, until, size, given_up) -> Reply:
        now = self._clock()
        offered = [m for m in self._usable(provider, size) if (provider.name, m) not in given_up]
        ready = [m for m in offered if provider.resting.get(m, -1e9) <= now + 0.001]
        if not ready:
            raise _Failed("busy" if offered else "no model")
        last = _Failed("no model")
        busy = len(ready) < len(offered)
        for model in ready[:3]:
            try:
                return self._ask_model(provider, model, messages, fields, case_id, purpose, until, size)
            except _Failed as failed:
                if failed.outcome == "busy":
                    self._rest(provider, model, failed.wait)
                    busy = True
                    continue
                if not failed.model_only:
                    raise
                given_up.add((provider.name, model))
                last = failed
        raise _Failed("busy") if busy else last

    def _ask_model(self, provider, model, messages, fields, case_id, purpose, until, size) -> Reply:
        text, used = self._send(provider, model, messages, case_id, purpose, until, size)
        data = read_json(text, fields)
        if data is None:
            again = "That was not the JSON asked for. Send only one JSON object with these fields: "
            repair = [
                *messages,
                {"role": "assistant", "content": text[:2000]},
                {"role": "user", "content": f"{again}{', '.join(fields)}. No other words."},
            ]
            text, used = self._send(provider, model, repair, case_id, purpose + " repair", until, size)
            data = read_json(text, fields)
            if data is None:
                raise _Failed("bad json", model_only=True)
        return Reply(data, used, provider.name)

    def _send(self, provider, model, messages, case_id, purpose, until, size) -> tuple[str, str]:
        options = {"response_format": {"type": "json_object"}, **provider.extra}
        body = {"model": model, "messages": messages, "temperature": 0.3, "max_tokens": MAX_TOKENS[size]}
        if model not in provider.plain:
            body |= options
        while True:
            self._spend(case_id)
            started = self._clock()
            try:
                status, headers, reply = self._http("POST", provider, "/chat/completions", body, until)
            except httpx.TimeoutException as error:
                self._record(provider, model, purpose, self._clock() - started, "timeout")
                raise _Failed("timeout") from error
            except httpx.HTTPError as error:
                self._record(provider, model, purpose, self._clock() - started, "unreachable")
                raise _Failed("unreachable") from error
            took = self._clock() - started
            if status == 200:
                text, used = _content(reply), model
                if model == "openrouter/free" and isinstance(reply, dict):
                    used = str(reply.get("model") or model)[:120]
                provider.strikes.pop(model, None)
                self._record(provider, used, purpose, took, "ok" if text else "empty")
                return text, used
            self._record(provider, model, purpose, took, str(status))
            if status in (429, 503):
                raise _Failed("busy", wait=retry_after(headers.get("retry-after")))
            if status in (401, 402):  # 402: the credit is used up
                raise _Failed("refused key")
            if status in (400, 422) and any(k in body for k in options):
                body = {k: v for k, v in body.items() if k not in options}
                provider.plain.add(model)  # some models do not know these options
                continue
            if status in (400, 403, 404, 413, 422):
                raise _Failed("model refused", model_only=True)
            raise _Failed(str(status))

    def _spend(self, case_id: str | None) -> None:
        if case_id is None:
            return
        with self._lock:
            spent = self._spent.get(case_id, 0)
            if spent >= self.calls_per_case:
                self.log.append(
                    {"at": _now(), "provider": "", "model": "", "purpose": "", "ms": 0, "outcome": "budget"}
                )
                raise _Failed("budget")
            self._spent[case_id] = spent + 1
            self._spent.move_to_end(case_id)
            while len(self._spent) > 5000:
                self._spent.popitem(last=False)

    def _http(self, method, provider, path, body, until) -> tuple[int, httpx.Headers, dict | list | None]:
        left = until - self._clock()
        if left <= 0.05:
            raise httpx.ReadTimeout("out of time")
        if self._client is None:
            with self._lock:
                if self._client is None:
                    self._client = httpx.Client(transport=self._transport, follow_redirects=False)
        headers = {"Authorization": f"Bearer {provider.key}"}
        timeout = httpx.Timeout(left, connect=min(left, 3.0))
        with self._client.stream(method, provider.url + path, json=body, headers=headers, timeout=timeout) as r:
            data = b""
            limit = MAX_BODY if method == "POST" else 20 * MAX_BODY  # model lists can be long
            for chunk in r.iter_bytes():
                data += chunk
                if self._clock() > until:
                    raise httpx.ReadTimeout("out of time")
                if len(data) > limit:
                    raise httpx.ReadError("reply too long")
            try:
                return r.status_code, r.headers, json.loads(data)
            except ValueError:
                return r.status_code, r.headers, None

    def _record(self, provider: Provider, model: str, purpose: str, seconds: float, outcome: str) -> None:
        self.log.append({"at": _now(), "provider": provider.name, "model": model, "purpose": purpose,
                         "ms": round(seconds * 1000), "outcome": outcome})  # fmt: skip


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _content(reply: dict | list | None) -> str:
    try:
        text = reply["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        return ""
    if isinstance(text, list):  # Mistral sends its thinking and its answer as separate pieces
        text = "".join(str(t.get("text") or "") for t in text if isinstance(t, dict) and t.get("type") == "text")
    return text if isinstance(text, str) else ""


def retry_after(value: str | None) -> float | None:
    """Seconds to wait. The header may hold seconds or a date."""
    if not value:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        pass
    try:
        return max(0.0, parsedate_to_datetime(value).timestamp() - time.time())
    except (ValueError, TypeError):
        return None


def read_json(text: str, fields: tuple[str, ...]) -> dict | None:
    """The first JSON object in a reply that has every field we need."""
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    decoder = json.JSONDecoder()
    for m in list(re.finditer(r"\{", text))[:20]:
        try:
            data, _ = decoder.raw_decode(text, m.start())
        except (ValueError, RecursionError):
            continue
        if isinstance(data, dict) and all(f in data for f in fields):
            return data
    return None
