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
    except Exception:  # the repair must go on whatever happens in there
        log.exception("coach.%s failed", name)
        return None


def quick(view: dict, moment: str, board: dict | None = None) -> dict:
    """Instant, and never uses the network."""
    return _call("instant", view, moment, board) or {
        "text": view["next"][0]["why"] if view["next"] else view["verdict"]["reason"],
        "source": "rule-based",
        "blocked": [],
    }


def explain(view: dict, moment: str, board: dict) -> dict:
    return _call("explain", view, moment, board) or quick(view, moment, board)


def intake(text: str, board: dict) -> dict:
    return _call("intake", text, board) or {"symptoms": [], "weights": {}, "refused": False, "notice": ""}


def parse_clue(text: str, view: dict, board: dict) -> dict:
    return _call("parse_clue", text, view, board) or {
        "ok": False, "problem": "Typed clues are not available right now. Choose a test and enter the number.",
    }  # fmt: skip


def challenge(text: str, view: dict, board: dict) -> dict | None:
    return _call("challenge", text, view, board)
