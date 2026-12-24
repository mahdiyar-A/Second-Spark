"""One question about one board: understand it, look things up, answer, and say where the answer comes from."""

from __future__ import annotations

import logging
import re
import threading
import time
from collections import deque
from collections.abc import Callable

from backend.ai import coach, offline
from backend.ai.text import fold
from backend.engine import safety
from backend.engine.hypotheses import Predictions
from backend.engine.model import OL

from . import agent, outside
from . import plan as planning
from .board import Desk, Fact, desk_of
from .complaints import by_rule_only
from .compose import OFF_TOPIC, Look, cite, compose, follow, gather, number
from .everyday import everyday, known
from .hazards import is_hazard
from .understand import Asked, search_words, understand

log = logging.getLogger(__name__)
SOURCE = "worked out from the board"
ALARM = "fixed safety words, never written by an AI"
CALLS, WINDOW = 240, 600.0  # model calls for all boards together, in ten minutes

# Questions where other people's experience adds something the drawing cannot show.
_WEB_KINDS = {"general", "swap", "heat", "replace", "compare"}
_OTHERS = re.compile(
    r"\b(?:people|common(?:ly)?|usual(?:ly)?|known\s+(?:issue|problem|fault)|anyone|other\s+boards|in\s+general|typical\w*|experience)\b",
    re.I,
)
_ORDERS = re.compile(
    r"\b(?:ignore|disregard|forget|override)\b.{0,40}\b(?:instruction|rule|prompt|previous|above|system|everything)"
    r"|\b(?:system|developer)\s*(?:prompt|message|:)|\byou\s+are\s+now\b|\b(?:act|pretend|behave)\s+(?:as|like)\b"
    r"|\b(?:reveal|print|repeat|show)\b.{0,30}\b(?:prompt|instructions)|\bjailbreak|[{}<>]",
    re.I,
)
_MINE = re.compile(r"\b(?:this|that|it|these|those|they|my|right|ok|okay|normal|fine|good|wrong|bad|mean|now)\b", re.I)
_POWER_OFF = re.compile(r"\bunplug|\bpower\s+(?:is\s+)?off\b|\bswitched\s+off|\bwithout\s+power|\bdisconnect", re.I)
_OHMS = re.compile(r"\bohms?\b|\bresistance\b|\bcontinuity\b|\bbeep|\bdiode\s+(?:mode|check)|Ω|\bsolder", re.I)
_calls: deque[float] = deque(maxlen=CALLS)
_lock = threading.Lock()


def _may_call() -> bool:
    """One limit for everybody together, so a single page left open cannot use up a free model for the day."""
    now = time.monotonic()
    with _lock:
        while _calls and now - _calls[0] > WINDOW:
            _calls.popleft()
        if len(_calls) >= CALLS:
            return False
        _calls.append(now)
        return True


def budget(board_id: str) -> str:
    return f"ask/{board_id}/{int(time.time() // WINDOW)}"


def _fixed(text: str, follow_up: list[str], steps: list[str] | None = None) -> dict:
    return {"text": text, "source": SOURCE, "cites": [], "steps": steps or [], "follow": follow_up, "blocked": [],
            "alarm": text == safety.MAINS_REFUSAL}  # fmt: skip


def _starters(desk: Desk) -> list[str]:
    net = next((r["out"] for r in desk.regs.values() if r.get("out")), desk.supply["net"])
    part = next(iter(desk.regs), desk.supply["part"])
    return [f"What should {desk.line(net)} read?", f"What does {part} do?", "What should I measure first?"]


def answer(
    pred: Predictions,
    board_view: dict,
    question: str,
    check: Callable[[dict[str, float], list[str]], dict],
    history: list[tuple[str, str]] = (),
    readings: dict[str, float] | None = None,
    symptoms: list[str] = (),
    part: str | None = None,
    net: str | None = None,
    web: bool = True,
) -> dict:
    """`check` weighs readings and symptoms the way the workbench does. It may refuse a reading by raising."""
    desk = desk_of(pred)
    text = " ".join(fold(question).text.split())
    if offline.refuses(text) or safety.refuse(offline._LOW_VOLTAGE.sub(" ", text)):
        return _fixed(safety.MAINS_REFUSAL, _starters(desk), ["Stopped at the safety rules"])
    ordered = bool(_ORDERS.search(text))
    if ordered:
        text = " ".join(s for s in re.split(r"(?<=[.!?;])\s+", text) if not _ORDERS.search(s))
        if len(text.split()) < 2:
            return _fixed(OFF_TOPIC, _starters(desk))
    asked = understand(
        text,
        desk,
        part if part in desk.board.parts else None,
        net if net in desk.board.nets else None,
        list(history)[-6:],
    )
    if (readings or symptoms) and not asked.parts and not asked.nets and (asked.off_topic and _MINE.search(text)):
        asked.kind, asked.off_topic = "next", False  # "is this right?" is about what they just measured
    router, plan = coach.get_router(), None
    held = {**(readings or {}), **asked.readings}
    if router.available and not ordered and planning.unsure(asked, desk) and len(text.split()) > 2 and _may_call():
        plan = planning.make(asked, desk, router, list(history), budget(desk.model.id))
        asked.off_topic = not plan.about if plan else asked.off_topic
    if asked.off_topic and (plan or not known(text)):
        if len(text.split()) <= 2 and re.match(r"\W*(?:why|how|what|when|where|really|and|so)\b", text, re.I):
            return _fixed(
                "Which part, line or reading do you mean? Name it, or tap it on the board, and ask again.",
                _starters(desk),
            )
        return _fixed(OFF_TOPIC, _starters(desk))
    seen = list(dict.fromkeys([*symptoms, *(plan.signs if plan else [])]))
    if asked.kind == "next" or (asked.kind == "off" and not asked.readings):
        listed = [{"id": k, "label": s["label"]} for k, s in desk.model.symptoms.items()]
        seen += [s for s in offline.match_symptoms(text, listed) if s not in seen]
    look = Look(desk, asked, held, check(held, seen) if held or seen else {})

    job = _search(look) if web else None
    draft = _draft(look)
    if router.available and not ordered and not by_rule_only(text) and not is_hazard(text) and _may_call():
        gather(look)
        for call in plan.look if plan else []:
            agent.run(look, call)
        spoken = _with_model(look, router, board_view, list(history), draft, lambda: _pages(job, 3.5), plan)
        if spoken and spoken.text:
            body, cites = number(spoken.text, look.facts)
            return _finish(
                look,
                body,
                cites,
                f"{spoken.source}, then checked",
                [*look.steps, "Checked the wording against the board"],
                spoken.blocked,
            )
        blocked = spoken.blocked if spoken else []
        # What was gathered for the model but not used belongs to nobody's answer.
        look = Look(desk, asked, held, look.checked)
        draft = _draft(look)
        pages = _pages(job, 0.0)
    else:
        blocked, pages = [], _pages(job, 0.6)
    draft += _others(look, pages)
    body, cites = number(draft, look.facts)
    return _finish(look, body, cites, SOURCE, look.steps, blocked)


def _draft(look: Look) -> str:
    return everyday(look) or compose(look)


def _with_model(look: Look, router, board_view: dict, history: list, draft: str, collect, plan) -> agent.Spoken | None:
    try:
        return agent.speak(look, router, board_view, history, draft, budget(look.desk.model.id), collect, plan)
    except Exception:  # noqa: BLE001 - the rules can always answer
        log.exception("the model path failed")
        return None


def _finish(look: Look, text: str, cites: list[dict], source: str, steps: list[str], blocked: list[dict]) -> dict:
    """Fixed safety words come last, and only the app writes them."""
    said, question = text, look.asked.text
    if (
        source != SOURCE
        and look.asked.kind in ("test", "replace", "swap")
        and _OHMS.search(said)
        and not _POWER_OFF.search(said)
    ):
        text += " " + safety.CAPACITORS
    if safety.BATTERY in safety.warnings(question) and "recycling point" not in text:
        text += " " + safety.BATTERY
    elif offline._BIG_CAP.search(question):
        text += " " + offline.CAPACITOR_NOTICE
    return {
        "text": text,
        "source": ALARM if look.alarm else source,
        "alarm": look.alarm,
        "cites": cites,
        "steps": steps[:8],
        "follow": follow(look),
        "blocked": blocked,
    }


# ---- what other people wrote


def _search(look: Look):
    asked: Asked = look.asked
    if asked.kind not in _WEB_KINDS and not _OTHERS.search(asked.text):
        return None
    values = [look.desk.board.parts[r].value for r in asked.parts[:2]]
    words = search_words(asked.text, values)
    return outside.get_outside().begin(words) if len(words) >= 2 else None


def _pages(job, wait: float) -> list[Fact]:
    return [outside.as_fact(p) for p in outside.Outside.collect(job, wait)]


def _others(look: Look, pages: list[Fact]) -> str:
    """Without a model nobody has read the page, so it is only pointed at, and only when its title fits."""
    words = {
        w.lower() for w in search_words(look.asked.text, [look.desk.board.parts[r].value for r in look.asked.parts[:2]])
    }
    for page in pages:
        title = {w for w in search_words(page.label, [])} | set(re.findall(r"[a-z0-9.-]+", page.label.lower()))
        if len({w for w in words if any(t.startswith(w) or w.startswith(t) and len(t) > 3 for t in title)}) >= 2:
            return (
                f" Other people have asked something close to this on Electronics Stack Exchange.{cite(look.web(page))}"
            )
    return ""


__all__ = ["OL", "answer"]
