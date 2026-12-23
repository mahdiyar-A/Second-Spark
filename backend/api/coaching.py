"""The seam to the language side. If it is missing or fails, fixed sentences take over and the case goes on."""

from __future__ import annotations

import importlib
import logging

log = logging.getLogger(__name__)


def _call(name: str, *args) -> dict | None:
    try:
        found = getattr(importlib.import_module("backend.ai.coach"), name)
    except (ImportError, AttributeError):
        return None
    try:
        return found(*args)
    except Exception:  # the game must go on whatever happens in there
        log.exception("coach.%s failed", name)
        return None


def template(view: dict, moment: str) -> str:
    verdict = view["verdict"]
    if moment == "lesson" and view["outcome"]:
        return view["outcome"]["lesson"]
    if verdict["state"] == "solved":
        return f"{verdict['label']}. Check the readings behind it, then confirm if you agree."
    if verdict["state"] == "not_solved":
        left = ", ".join(verdict["remaining"][:3])
        return verdict["reason"] + (f" Still possible: {left}." if left else "")
    if moment == "clue" and view["clues"]:
        clue = view["clues"][-1]
        state = "That is what a healthy board shows" if clue["ok"] else f"A healthy board shows {clue['healthy']}"
        moves = [m for m in clue["moves"] if m["part"]]
        if not moves:
            return f"{state}. It does not change the suspects much."
        up = max(moves, key=lambda m: m["after"] - m["before"])
        down = min(moves, key=lambda m: m["after"] - m["before"])
        said = []
        if up["after"] > up["before"]:
            said.append(f"{up['part']} looks more suspicious")
        if down["after"] < down["before"]:
            said.append(f"{down['part']} looks less so")
        return f"{state}. {', and '.join(said)}."
    return view["next"][0]["why"] if view["next"] else "Pick any test you like."


def quick(view: dict, moment: str) -> dict:
    """Instant, and never uses the network."""
    return {"text": template(view, moment), "source": "rule-based", "blocked": []}


def explain(view: dict, moment: str) -> dict:
    return _call("explain", view, moment) or quick(view, moment)


def intake(text: str, board: dict) -> dict:
    return _call("intake", text, board) or {"symptoms": [], "parts": []}


def parse_clue(text: str, view: dict) -> dict:
    return _call("parse_clue", text, view) or {
        "ok": False, "problem": "Typed clues are not available right now. Choose a test and enter the number.",
    }  # fmt: skip


def challenge(text: str, view: dict) -> dict | None:
    return _call("challenge", text, view)
