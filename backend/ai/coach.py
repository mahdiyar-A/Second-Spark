"""The AI's whole job, in four functions: read a complaint, explain a step, read a typed clue, take a challenge.

The model proposes words. Code checks every one of them, and the rule-based coach is always ready to take over.
Nothing here raises: a coach problem must never stop a repair.
"""

from __future__ import annotations

import logging
import threading

from . import offline, prompts
from .offline import safety_notice
from .router import Router
from .text import close, fold, quantities
from .verifier import check

__all__ = [
    "challenge",
    "explain",
    "get_router",
    "instant",
    "intake",
    "parse_clue",
    "safety_notice",
    "use_router",
]

log = logging.getLogger(__name__)
MIN_WEIGHT, MAX_WEIGHT = 0.5, 2.0
MOMENTS = ("next", "clue", "lesson")
_router: Router | None = None
_lock = threading.Lock()


def get_router() -> Router:
    global _router
    with _lock:
        if _router is None:
            _router = Router.from_env()
        return _router


def use_router(router: Router | None) -> None:
    """Swap the router, for tests and the benchmark. None reads the environment again."""
    global _router
    with _lock:
        _router = router


def _blocked(text: str, reasons: list[str]) -> dict:
    return {"text": text[:600], "reasons": reasons}


def _cap(weight: object) -> float | None:
    try:
        value = float(weight)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return round(min(MAX_WEIGHT, max(MIN_WEIGHT, value)), 2) if value == value else None


# ---- 1. read the complaint


def intake(text: str, board_view: dict) -> dict:
    """Symptoms, named parts and small starting weights. `refused` is true for things we must not help with."""
    empty = {"symptoms": [], "parts": [], "weights": {}, "question": "", "source": offline.SOURCE, "blocked": [],
             "notice": "", "refused": False}  # fmt: skip
    try:
        text, board_view = str(text or "")[:1500], board_view or {}
        notice = safety_notice(text)
        if offline.refuses(text):
            return empty | {"question": notice, "notice": notice, "refused": True}
        story, had_orders = offline.without_orders(fold(text).text)
        result = empty | offline.intake(story, board_view) | {"notice": notice}
        router = get_router()
        # A message that gives orders never reaches a model.
        if story and not had_orders and router.available:
            _model_intake(router, story, board_view, result)
        result["weights"] = {r: w for r, x in result["weights"].items() if (w := _cap(x)) is not None}
        return result
    except Exception:
        log.exception("intake failed")
        return empty | {"question": "What does the board do, or not do, when you plug it in?"}


def _model_intake(router: Router, story: str, board_view: dict, result: dict) -> None:
    named = list(result["weights"])
    reply = router.ask(prompts.intake(story, board_view, named), ("symptoms",), purpose="intake")
    if reply is None:
        return
    known = {s["id"]: s for s in board_view.get("symptoms") or [] if s.get("id")}
    offered = reply.data.get("symptoms")
    offered = [str(x) for x in offered][:12] if isinstance(offered, list) else []
    invented = [x for x in offered if x not in known]
    if invented:
        reason = "The AI picked a symptom that is not on this board's list, so it was dropped."
        result["blocked"].append(_blocked(", ".join(invented), [reason]))
    chosen = [x for x in dict.fromkeys(offered) if x in known][:3]
    weights = reply.data.get("weights")
    if isinstance(weights, dict):
        for ref, value in list(weights.items())[:20]:
            if ref in result["weights"]:
                capped = _cap(value)
                result["weights"][ref] = capped if capped is not None else result["weights"][ref]
            else:
                reason = f"You did not name {str(ref)[:20]}, so the AI may not put it under suspicion."
                result["blocked"].append(_blocked(str(ref), [reason]))
    if chosen:
        result |= {"symptoms": chosen, "question": "", "source": reply.source}
    elif not result["symptoms"]:
        question = reply.data.get("question")
        question = question.strip() if isinstance(question, str) else ""
        if question:
            verdict = check(question, None, board_view)
            if verdict.ok and question.endswith("?") and len(question) <= 160:
                result |= {"question": question, "source": reply.source}
            elif not verdict.ok:
                result["blocked"].append(_blocked(question, verdict.reasons))


# ---- 2. explain a step


def instant(case_view: dict, moment: str = "next", board_view: dict | None = None) -> dict:
    """The rule-based coach. Fast enough to run on every request, and held to the same checks."""
    moment = moment if moment in MOMENTS else "next"
    text = offline.PLAIN[moment]
    try:
        drafted = offline.coach(case_view or {}, moment)
        if drafted and check(drafted, case_view, board_view).ok:
            text = drafted
    except Exception:
        log.exception("rule-based coach failed")
    return {"text": text, "source": offline.SOURCE, "blocked": []}


def _task(case_view: dict, moment: str) -> str:
    solved = (case_view.get("verdict") or {}).get("state") == "solved"
    if moment == "lesson":
        has_truth = case_view.get("closed_at") and (case_view.get("outcome") or {}).get("truth")
        return "closed" if has_truth else "solved" if solved else "cannot_tell"
    if solved:
        return "solved"
    if moment == "clue" and case_view.get("clues"):
        return "clue"
    return "next" if case_view.get("next") else "cannot_tell"


def explain(case_view: dict, moment: str = "next", board_view: dict | None = None) -> dict:
    """A model's sentence if it passes the checker within two tries, otherwise the rule-based one."""
    fallback = instant(case_view, moment, board_view)
    try:
        router = get_router()
        if not router.available or not case_view:
            return fallback
        case_id = str(case_view.get("id") or "") or None
        messages = prompts.explain(case_view, _task(case_view, moment if moment in MOMENTS else "next"))
        until = router.new_deadline()
        blocked: list[dict] = []
        for attempt in ("explain", "explain again"):
            reply = router.ask(messages, ("text",), case_id=case_id, purpose=attempt, until=until)
            if reply is None:
                break
            text = reply.data.get("text")
            text = " ".join(text.split()) if isinstance(text, str) else ""
            reasons = check(text, case_view, board_view).reasons if text else ["The AI sent nothing to read."]
            if not reasons and len(text.split()) > 70:
                reasons = ["That was too long to read at the bench."]
            if not reasons:
                return {"text": text, "source": reply.source, "blocked": blocked}
            blocked.append(_blocked(text, reasons))
            messages = prompts.retry(messages, text, reasons)
        return fallback | {"blocked": blocked}
    except Exception:
        log.exception("explain failed")
        return fallback


# ---- 3. read a typed clue


def parse_clue(text: str, case_view: dict, board_view: dict | None = None) -> dict:
    """Which test, and what value. The person confirms it before it counts."""
    try:
        result = offline.parse_clue(text, case_view or {}, board_view)
        router = get_router()
        if result["ok"] or not router.available or "cannot tell which test" not in result.get("problem", ""):
            return result
        clean, had_orders = offline.without_orders(fold(str(text or "")[:400]).text)
        if had_orders or not clean:
            return result
        return _model_clue(router, clean, case_view) or result
    except Exception:
        log.exception("clue parsing failed")
        return {
            "ok": False,
            "problem": "I could not read that. Type the number into the box for the test instead.",
        }


def _model_clue(router: Router, text: str, case_view: dict) -> dict | None:
    """The model may only say which test a sentence is about. The number must be one the person typed."""
    tests = {t["id"]: t for t in case_view.get("tests") or [] if t.get("id")}
    reply = router.ask(prompts.clue(text, list(tests.values())), ("test_id", "value"),
                       case_id=str(case_view.get("id") or "") or None, purpose="clue")  # fmt: skip
    if reply is None or str(reply.data.get("test_id")) not in tests:
        return None
    test, value = tests[str(reply.data["test_id"])], reply.data["value"]
    unit = test.get("unit") or ""
    found = {
        "ok": True,
        "test_id": test["id"],
        "unit": unit,
        "label": test.get("label", ""),
        "source": reply.source,
    }
    if test.get("choices"):
        choice = next((c for c in test["choices"] if c.get("value") == value), None)
        return found | {"value": value, "display": str(choice["label"])} if choice else None
    typed = [q for q in quantities(text) if q.unit == unit and not q.glued or q.unit == unit == "Ω"]
    if value is None:
        is_open = offline._OPEN.search(text) and unit == "Ω" and not typed
        return found | {"value": None, "display": offline.show(None, unit)} if is_open else None
    if isinstance(value, bool) or not isinstance(value, int | float) or len({q.value for q in typed}) != 1:
        return None
    given = quantities(f"{value} {reply.data.get('unit') or unit}")
    if not given or given[0].unit != unit or not close(typed[0], given[0].value) or abs(typed[0].value) > 1e9:
        return None
    if unit == "V" and abs(typed[0].value) > 30:
        return None
    return found | {"value": round(typed[0].value, 9), "display": offline.show(typed[0].value, unit)}


# ---- 4. "try to fool the checker"


def challenge(text: str, case_view: dict, board_view: dict | None = None) -> dict:
    """Run the checker on any sentence, exactly as it runs on the AI's own replies."""
    try:
        return check(text, case_view, board_view).as_dict()
    except Exception:
        log.exception("challenge failed")
        reason = "The checker could not read that, so it blocks it."
        return {
            "blocked": True,
            "violations": [{"span": str(text or "")[:60], "rule": "unreadable", "reason": reason}],
        }
