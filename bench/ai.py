"""What a language model adds, and how it does on its own. Needs a model key, except for the rule-based coach."""

from __future__ import annotations

import json
import random
import time

from backend.ai import coach
from backend.ai.router import Router
from backend.api.views import board_view
from backend.engine.hypotheses import Predictions
from backend.engine.planner import run_alone, say
from backend.engine.update import Case, by_part, posterior

from .inject import cases

RULES = Router([])  # no providers, so every answer comes from the fixed rules
SYSTEM = (
    "You repair circuit boards. From the board, the complaint and the meter readings, name the one part that is at "
    'fault, or null if the readings cannot tell. Reply with JSON only: {"part": "<reference>" or null, '
    '"others": ["<second most likely>", "<third>"]}'
)


def from_words(pred: Predictions, split: str, count: int, result, router: Router | None = None) -> list:
    """The engine starts from the owner's sentence, read by the coach, instead of being told the exact symptoms."""
    view, found = board_view(pred.model), []
    coach.use_router(router or RULES)
    try:
        for truth, bench in cases(pred.model, split, count):
            said = pred.model.symptoms[truth.symptoms[0]]["complaint"]
            began = time.perf_counter()
            read = coach.intake(said, view)
            case, verdict = run_alone(pred, tuple(read["symptoms"]), bench.read)
            case = Case(case.symptoms, case.clues, {p: w for p, w in read["weights"].items() if p in pred.parts})
            took = (time.perf_counter() - began) * 1000
            parts = by_part(pred, posterior(pred, case))
            ranked = sorted((p for p in parts if p), key=lambda p: -parts[p])
            found.append(result(pred, truth, verdict.state, verdict.part, ranked, len(case.clues), took))
    finally:
        coach.use_router(None)
    return found


def chat_alone(pred: Predictions, split: str, count: int, result, router: Router) -> tuple[list, int]:
    """The model gets the same readings the engine chose, and has to name the part itself."""
    model, found, silent = pred.model, [], 0
    parts = [f"{p['ref']} ({p['value']}): {p['job']}" for p in board_view(model)["parts"]]
    random.Random(0).shuffle(parts)
    for truth, bench in cases(model, split, count):
        case, _ = run_alone(pred, truth.symptoms, bench.read)
        readings = [f"{model.tests[c.test_id].label}: {say(model.tests[c.test_id], c.value)}" for c in case.clues]
        facts = {
            "board": model.facts["name"], "parts": parts, "readings": readings,
            "complaint": [model.symptoms[s]["label"] for s in truth.symptoms if s in model.symptoms],
        }  # fmt: skip
        messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": json.dumps(facts)}]
        began = time.perf_counter()
        reply = router.ask(messages, ("part",), purpose="bench")
        if reply is None:
            silent += 1
            continue
        named = reply.data["part"] if isinstance(reply.data["part"], str) else None
        others = reply.data.get("others")
        ranked = [named, *(others if isinstance(others, list) else [])] if named else []
        took = (time.perf_counter() - began) * 1000
        state = "solved" if named else "not_solved"
        found.append(result(pred, truth, state, named, ranked, len(case.clues), took))
    return found, silent
