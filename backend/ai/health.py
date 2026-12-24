"""Which AI services answer right now. One tiny question to each, at most every ten minutes."""

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor

from .lookup.outside import get_outside
from .router import Provider, Router

KEEP_FOR = 600.0
SECONDS = 12.0
_ASK = [
    {"role": "system", "content": "Answer with one JSON object and nothing else."},
    {"role": "user", "content": 'What unit is resistance measured in? Reply as {"unit": "..."}.'},
]
_lock = threading.Lock()
_kept: tuple[float, dict] | None = None


def _try(provider: Provider) -> dict:
    alone = Router([provider], deadline=SECONDS)
    started = time.monotonic()
    reply = alone.ask(_ASK, ("unit",), purpose="health")
    return {
        "provider": provider.name, "answers": reply is not None, "model": reply.model if reply else "",
        "seconds": round(time.monotonic() - started, 1),
        "tried": [{"model": e["model"], "outcome": e["outcome"]} for e in alone.log][-6:],
    }  # fmt: skip


def _web() -> bool:
    outside = get_outside()
    return bool(outside.search(["capacitor", "short"]))


def health(router: Router) -> dict:
    """Holds no keys and no addresses, so anybody may see it."""
    global _kept
    with _lock:
        if _kept and time.monotonic() < _kept[0]:
            return _kept[1]
        with ThreadPoolExecutor(max_workers=8) as pool:
            web = pool.submit(_web)
            rows = list(pool.map(_try, router.providers))
            found = {"services": rows, "web": web.result(), "ready": any(r["answers"] for r in rows)}
        _kept = (time.monotonic() + KEEP_FOR, found)
        return found
