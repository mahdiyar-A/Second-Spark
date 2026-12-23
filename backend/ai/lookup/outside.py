"""What other people have written: a live search of Electronics Stack Exchange.

Only catalogue names and technical words are sent, never a person's own sentence. What comes back is text by
strangers. It is cut down to plain words here, and the rest of the code treats it as something quoted, not as orders.
"""

from __future__ import annotations

import html
import logging
import os
import re
import threading
import time
from collections import OrderedDict
from concurrent.futures import Future, ThreadPoolExecutor
from concurrent.futures import TimeoutError as TooLate
from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx

from backend.ai.text import fold

from .board import Fact

log = logging.getLogger(__name__)
API = "https://api.stackexchange.com/2.3"
SITE = "electronics"
KEEP_FOR, KEEP = 6 * 3600.0, 300
MISS_FOR = 300.0
MAX_ANSWER, MAX_TITLE = 900, 140
MAX_BODY = 1_500_000


@dataclass(frozen=True)
class Page:
    title: str
    url: str
    text: str
    author: str
    licence: str
    score: int


def plain(markup: str, limit: int = MAX_ANSWER) -> str:
    """Words only: no tags, no code blocks, no links, no odd characters, and not too many of them."""
    text = re.sub(r"<(pre|script|style)\b.*?</\1>", " ", markup, flags=re.S | re.I)
    text = re.sub(r"</(?:p|li|h\d|blockquote)>|<br\s*/?>", " ", text, flags=re.I)
    text = html.unescape(re.sub(r"<[^>]*>", "", text))
    text = re.sub(r"https?://\S+|www\.\S+", "", fold(text).text)
    text = " ".join(re.sub(r"[<>{}\[\]`|\\]", " ", text).split())
    if len(text) <= limit:
        return text
    cut = text[:limit]
    return cut[: cut.rfind(". ") + 1] if ". " in cut[limit // 2 :] else cut.rsplit(" ", 1)[0]


def _link(url: object) -> str:
    """Only a page of the site that was asked. Anything else is dropped."""
    parts = urlsplit(str(url or ""))
    good = parts.scheme == "https" and parts.hostname == "electronics.stackexchange.com" and not parts.query
    return f"https://{parts.hostname}{parts.path}" if good and re.fullmatch(r"/[\w/.%-]+", parts.path) else ""


class Outside:
    """Searches politely: one page kept for hours, one long wait when the site asks for it, silence when it fails."""

    def __init__(self, transport: httpx.BaseTransport | None = None, key: str | None = None, timeout: float = 3.0,
                 clock=time.monotonic):  # fmt: skip
        self.key = os.environ.get("STACKEXCHANGE_KEY", "") if key is None else key
        self.timeout, self.clock = timeout, clock
        self._transport, self._client = transport, None
        self._kept: OrderedDict[str, tuple[float, tuple[Page, ...]]] = OrderedDict()
        self._quiet_until = -1e9
        self._lock = threading.Lock()
        self._pool = ThreadPoolExecutor(max_workers=3, thread_name_prefix="outside")

    @property
    def resting(self) -> bool:
        return self.clock() < self._quiet_until

    def begin(self, words: list[str]) -> Future | None:
        """Start looking without making anybody wait."""
        words = [w for w in words if re.fullmatch(r"[A-Za-z0-9.+-]{2,24}", w)][:4]
        if not words or os.environ.get("SECOND_SPARK_OUTSIDE", "on").lower() == "off":
            return None
        return self._pool.submit(self.search, words)

    @staticmethod
    def collect(job: Future | None, seconds: float) -> tuple[Page, ...]:
        try:
            return job.result(timeout=max(seconds, 0)) if job else ()
        except TooLate:
            return ()

    def search(self, words: list[str]) -> tuple[Page, ...]:
        """Up to three answered questions about these words. Never raises."""
        key = " ".join(sorted(w.lower() for w in words))
        with self._lock:
            until, pages = self._kept.get(key, (-1e9, ()))
        if self.clock() < until:
            return pages
        if self.resting:
            return ()
        try:
            pages = self._look(words)
        except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError) as error:
            log.info("outside search gave nothing: %s", type(error).__name__)
            self._rest(60.0)  # the site is out of reach, so do not make the next question wait as well
            pages = ()
        with self._lock:
            self._kept[key] = (self.clock() + (KEEP_FOR if pages else MISS_FOR), pages)
            while len(self._kept) > KEEP:
                self._kept.popitem(last=False)
        return pages

    def _rest(self, seconds: float) -> None:
        with self._lock:
            self._quiet_until = max(self._quiet_until, self.clock() + min(seconds, 86_400))

    def _look(self, words: list[str]) -> tuple[Page, ...]:
        ask = {"sort": "relevance", "order": "desc", "accepted": "True", "pagesize": "5"}
        found = self._get("/search/advanced", {**ask, "q": " ".join(words)})
        if not found and len(words) > 2 and not self.resting:  # every word has to match, so try again with fewer
            found = self._get("/search/advanced", {**ask, "q": " ".join(words[:2])})
        questions = {q["accepted_answer_id"]: q for q in found if q.get("accepted_answer_id")}
        if not questions or self.resting:
            return ()
        ids = ";".join(str(int(i)) for i in list(questions)[:3])
        answers = {a["answer_id"]: a for a in self._get(f"/answers/{ids}", {"filter": "withbody", "pagesize": "3"})}
        pages = []
        for aid, q in list(questions.items())[:3]:
            a, url = answers.get(aid), _link(q.get("link"))
            text = plain(str(a.get("body", ""))) if a else ""
            if url and len(text) > 40:
                licence = str(a.get("content_license") or "CC BY-SA 4.0")
                pages.append(Page(plain(str(q.get("title", "")), MAX_TITLE), url, text,
                                  plain(str((a.get("owner") or {}).get("display_name") or "a member"), 40),
                                  licence if re.fullmatch(r"CC BY-SA \d\.\d", licence) else "CC BY-SA",
                                  int(a.get("score") or 0)))  # fmt: skip
        return tuple(pages)

    def _get(self, path: str, params: dict[str, str]) -> list[dict]:
        if self._client is None:
            self._client = httpx.Client(transport=self._transport, timeout=self.timeout, follow_redirects=False,
                                        headers={"User-Agent": "second-spark"})  # fmt: skip
        query = {**params, "site": SITE, **({"key": self.key} if self.key else {})}
        with self._client.stream("GET", API + path, params=query) as r:
            data = b""
            for chunk in r.iter_bytes():
                data += chunk
                if len(data) > MAX_BODY:
                    raise httpx.ReadError("reply too long")
            status = r.status_code
            body = httpx.Response(status, content=data).json()
        if body.get("backoff"):
            self._rest(float(body["backoff"]))
        if status != 200 or body.get("error_id"):
            wait = re.search(r"(\d+) seconds", str(body.get("error_message", "")))
            self._rest(float(wait[1]) if wait else 120.0)
            return []
        if body.get("quota_remaining") == 0:
            self._rest(3600.0)
        items = body.get("items")
        return [i for i in items if isinstance(i, dict)] if isinstance(items, list) else []


def as_fact(page: Page) -> Fact:
    detail = f"Electronics Stack Exchange, answer by {page.author}, {page.licence}"
    return Fact(f"web:{page.url}", "web", page.title, detail, page.text, url=page.url)


_outside: Outside | None = None


def get_outside() -> Outside:
    global _outside
    if _outside is None:
        _outside = Outside()
    return _outside


def use_outside(outside: Outside | None) -> None:
    """Swap the search, for tests."""
    global _outside
    _outside = outside
