"""Talks to free-tier and open-weight language models, and gives up politely when none of them answer.

Every provider here speaks the same chat format. A call has one time limit for everything: all providers,
retries and repairs together. When it runs out, the caller gets None and uses the rule-based coach.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time
from collections import OrderedDict, deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path

import httpx

DEADLINE = 8.0
CALLS_PER_CASE = 24
TRIP_AFTER = 2  # failures in a row
COOL_DOWN = 60.0
MODEL_LIST_AGE = 600.0
MAX_BODY = 400_000

# Model ids checked against each provider's own pages on 23 December 2026. The live list decides at run time.
DEFAULTS: dict[str, dict] = {
    "groq": {
        "url": "https://api.groq.com/openai/v1",
        "keys": ("GROQ_API_KEY",),
        "models": ("openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"),
        "extra": {"reasoning_effort": "low"},
    },
    "gemini": {
        "url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "keys": ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
        "models": ("gemini-3.8-flash", "gemini-3.5-flash-lite"),
        "extra": {"reasoning_effort": "low"},
    },
    "openrouter": {
        "url": "https://openrouter.ai/api/v1",
        "keys": ("OPENROUTER_API_KEY",),
        "models": ("google/gemma-4-31b-it:free", "nvidia/nemotron-3.5-super-vl:free", "openrouter/free"),
        "extra": {"reasoning": {"effort": "low"}},
    },
    "ollama": {
        "url": "",  # only used when OLLAMA_BASE_URL is set
        "keys": ("OLLAMA_API_KEY",),
        "models": ("gpt-oss:20b", "qwen3:8b"),
        "extra": {},
    },
}


@dataclass
class Provider:
    name: str
    url: str
    key: str
    models: tuple[str, ...]
    extra: dict = field(default_factory=dict)
    live: set[str] | None = None
    live_at: float = -1e9
    failures: int = 0
    open_until: float = -1e9


@dataclass(frozen=True)
class Reply:
    data: dict
    model: str
    provider: str
    recorded: str | None = None  # the date, when this is a replay

    @property
    def source(self) -> str:
        return f"{self.model} (recorded {self.recorded})" if self.recorded else self.model


def providers_from_env(env: Mapping[str, str]) -> list[Provider]:
    order = [n.strip().lower() for n in env.get("AI_PROVIDERS", "groq,gemini,openrouter,ollama").split(",")]
    out = []
    for name in dict.fromkeys(order):
        spec = DEFAULTS.get(name)
        if not spec:
            continue
        key = next((env[k].strip() for k in spec["keys"] if env.get(k, "").strip()), "")
        url = spec["url"]
        if name == "ollama":
            url = env.get("OLLAMA_BASE_URL", "").strip().rstrip("/")
            if not url:
                continue
            url, key = url if url.endswith("/v1") else url + "/v1", key or "ollama"
        if not key:
            continue
        chosen = tuple(m.strip() for m in env.get(f"{name.upper()}_MODELS", "").split(",") if m.strip())
        models = chosen or spec["models"]
        if name == "openrouter":  # free models only, whatever the settings say
            models = tuple(m for m in models if m.endswith(":free") or m == "openrouter/free")
        out.append(Provider(name, url, key, models, dict(spec["extra"])))
    return out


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
    ):
        self.providers = providers or []
        self.calls_per_case, self.deadline = calls_per_case, deadline
        self.recorder, self.replay_only = recorder, replay_only
        self.log: deque[dict] = deque(maxlen=2000)
        self._transport, self._clock, self._sleep = transport, clock, sleep
        self._client: httpx.Client | None = None
        self._spent: OrderedDict[str, int] = OrderedDict()
        self._lock = threading.Lock()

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
            **kwargs,
        )

    @property
    def available(self) -> bool:
        return bool(self.providers) or bool(self.replay_only and self.recorder and self.recorder.entries)

    def status(self) -> list[dict]:
        """For the benchmark and a limits page. Holds no keys."""
        now = self._clock()
        return [
            {"provider": p.name, "models": list(self._usable(p)), "resting": p.open_until > now} for p in self.providers
        ]

    # ---- one question

    def ask(
        self,
        messages: list[dict],
        fields: tuple[str, ...],
        case_id: str | None = None,
        purpose: str = "",
        until: float | None = None,
    ) -> Reply | None:
        """A JSON object that has `fields`, or None. Never raises."""
        if self.recorder and self.replay_only:
            return self.recorder.find(messages)
        until = self._clock() + self.deadline if until is None else until
        for provider in self.providers:
            if self._clock() >= until:
                break
            if provider.open_until > self._clock():
                continue
            try:
                self._refresh(provider, until)
                reply = self._ask_provider(provider, messages, fields, case_id, purpose, until)
            except _Failed as failed:
                if failed.outcome == "budget":
                    return None
                self._note_failure(provider, failed)
                continue
            except Exception as error:  # noqa: BLE001 - a coach problem must never stop a repair
                self._record(provider, "", purpose, 0.0, f"error: {type(error).__name__}")
                self._note_failure(provider, _Failed("error"))
                continue
            if reply:
                provider.failures = 0
                if self.recorder:
                    self.recorder.save(messages, reply)
                return reply
        return None

    def new_deadline(self) -> float:
        return self._clock() + self.deadline

    def _note_failure(self, provider: Provider, failed: _Failed) -> None:
        if failed.outcome in ("bad json", "no model"):
            return
        with self._lock:
            provider.failures += 1
            now = self._clock()
            if failed.wait is not None:
                provider.open_until = now + min(max(failed.wait, 1.0), 3600.0)
            elif provider.failures >= TRIP_AFTER or failed.outcome in ("unreachable", "refused key"):
                provider.open_until = now + COOL_DOWN

    def _usable(self, provider: Provider) -> tuple[str, ...]:
        if provider.live is None:
            return provider.models
        return tuple(m for m in provider.models if m in provider.live)

    def _refresh(self, provider: Provider, until: float) -> None:
        if self._clock() - provider.live_at < MODEL_LIST_AGE:
            return
        try:
            status, _, body = self._http("GET", provider, "/models", None, min(until, self._clock() + 3.0))
        except httpx.HTTPError as error:
            self._record(provider, "", "models", 0.0, "unreachable")
            raise _Failed("unreachable") from error
        if status in (401, 403):
            raise _Failed("refused key")
        listed = body.get("data") if isinstance(body, dict) else None
        if status == 200 and isinstance(listed, list):
            ids = {str(m.get("id", "")) for m in listed if isinstance(m, dict)}
            provider.live = {i.removeprefix("models/") for i in ids}  # Google writes "models/gemini-..."
            for m in provider.models:
                if m not in provider.live:
                    self._record(provider, m, "models", 0.0, "not offered")
        provider.live_at = self._clock()

    def _ask_provider(self, provider, messages, fields, case_id, purpose, until) -> Reply | None:
        models = self._usable(provider)
        if not models:
            raise _Failed("no model")
        last: _Failed | None = None
        for model in models[:3]:
            try:
                return self._ask_model(provider, model, messages, fields, case_id, purpose, until)
            except _Failed as failed:
                if not failed.model_only:
                    raise
                last = failed
        raise last or _Failed("no model")

    def _ask_model(self, provider, model, messages, fields, case_id, purpose, until) -> Reply:
        text, used = self._send(provider, model, messages, case_id, purpose, until)
        data = read_json(text, fields)
        if data is None:
            repair = [
                *messages,
                {"role": "assistant", "content": text[:2000]},
                {"role": "user", "content": "That was not the JSON asked for. Send only one JSON object "
                    "with these "
                                            f"fields: {', '.join(fields)}. No other words."},
            ]  # fmt: skip
            text, used = self._send(provider, model, repair, case_id, purpose + " repair", until)
            data = read_json(text, fields)
            if data is None:
                raise _Failed("bad json", model_only=True)
        return Reply(data, used, provider.name)

    def _send(self, provider, model, messages, case_id, purpose, until) -> tuple[str, str]:
        body = {
            "model": model,
            "messages": messages,
            "temperature": 0.3,
            "max_tokens": 1200,
            "response_format": {"type": "json_object"},
            **provider.extra,
        }
        waits = 0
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
                text = _content(reply)
                used = (
                    str(reply.get("model") or model)
                    if model == "openrouter/free" and isinstance(reply, dict)
                    else model
                )
                self._record(provider, used, purpose, took, "ok" if text else "empty")
                return text, used
            self._record(provider, model, purpose, took, str(status))
            if status in (429, 503):
                asked = retry_after(headers.get("retry-after"))
                wait = asked if asked is not None else 0.4 * 2**waits
                if waits < 2 and self._clock() + wait < until - 0.5 and wait <= 3.0:
                    waits += 1
                    self._sleep(wait)
                    continue
                raise _Failed("busy", wait=asked)
            if status in (401, 403):
                raise _Failed("refused key")
            if status == 400 and ("response_format" in body or any(k in body for k in provider.extra)):
                body = {k: v for k, v in body.items() if k != "response_format" and k not in provider.extra}
                continue  # some models do not know these options
            if status in (400, 404, 413, 422):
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
