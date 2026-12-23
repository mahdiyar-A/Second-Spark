"""Routes for the owner, theories, orders, the debrief and questions. routes.py adds this router under /api."""

from __future__ import annotations

import random
import secrets
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, StringConstraints

from backend.ai import partner as ai
from backend.engine.bench import Truth, draw_truth
from backend.engine.planner import run_alone

partner = APIRouter()
DRAWS = 1500  # enough to meet even the rarest family
TRIES = 6  # how many faults to compare when an easy or hard one was asked for


class Said(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]


def _store(request: Request):
    from . import routes  # routes.py includes this module, so it cannot be imported at the top

    return request.app.dependency_overrides.get(routes.store, routes.store)()


Store = Annotated[object, Depends(_store)]


def _budget(row: dict) -> str:
    """One allowance of AI calls per case. A sealed case changes its id, but not its number and opening time."""
    first = row["body"].get("as")  # a copy shares the allowance of the copies made from the same case
    return f"copies of {first}" if first else f"{row['number']}/{row['opened_at']}"


def _open_scene(db, case_id: str, open_only: bool = True):
    from . import routes

    row = routes.fetch(db, case_id, open_only=open_only)
    body = row["body"]
    return row, routes.predictions(body["board"]), routes.engine_case(body), routes.geometry(body["board"])


@partner.post("/cases/{case_id}/interview")
def interview(case_id: str, said: Said, db: Store) -> dict:
    """Ask the owner. What they saw is a clue, and it needs no power on the bench."""
    from . import routes

    row, _, _, board = _open_scene(db, case_id)
    if "truth" not in row["body"]:
        raise HTTPException(409, "This is a real board. Ask its real owner, then log what you see yourself.")
    bench = routes.bench_of(row["body"])
    seen = {}
    for symptom in bench.model.symptoms:
        test_id = f"S:{symptom}"
        looked = bench.read(test_id) == "yes" if test_id in bench.model.tests else symptom in bench.seen
        seen[symptom] = looked or symptom in row["body"]["symptoms"]
    answer = ai.interview(said.text, routes.render(row), board, seen, _budget(row))
    symptom, clue = answer["symptom"], False
    with db.lock:
        row = routes.fetch(db, case_id, open_only=True)
        body, test_id = row["body"], f"S:{symptom}"
        known = {c["test_id"] for c in body["clues"]} | {f"S:{s}" for s in body["symptoms"]}
        if symptom and test_id in bench.model.tests and test_id not in known:
            value = "yes" if seen[symptom] else "no"
            body["clues"].append({"test_id": test_id, "value": value, "at": routes.now()})
            db.save(row)
            clue = True
    return {"case": routes.render(row, "clue" if clue else "next"), "text": answer["text"], "source": answer["source"],
            "symptom": symptom, "clue": clue, "blocked": answer["blocked"]}  # fmt: skip


@partner.post("/cases/{case_id}/theory")
def theory(case_id: str, said: Said, db: Store) -> dict:
    from . import routes

    row, pred, case, board = _open_scene(db, case_id)
    return ai.theory(said.text, pred, case, routes.render(row), board, _budget(row))


@partner.get("/cases/{case_id}/debrief")
def debrief(case_id: str, db: Store) -> dict:
    from . import routes

    row, pred, case, board = _open_scene(db, case_id, open_only=False)
    if not row["closed_at"]:
        raise HTTPException(409, "Close the case first. Then we can look back on it.")
    return ai.debrief(pred, case, routes.render(row), board, _budget(row))


@partner.post("/cases/{case_id}/ask")
def ask(case_id: str, said: Said, db: Store) -> dict:
    from . import routes

    row, _, _, board = _open_scene(db, case_id, open_only=False)
    return ai.ask(said.text, routes.render(row), board, _budget(row))


def _draw(pred, family: str | None, difficulty: str | None) -> Truth:
    """A random fault of the right family. Nobody sees it: not the player, and not the model."""
    from backend.engine.bench import Bench

    if family is None and difficulty is None:
        return draw_truth(pred.model, secrets.randbelow(2**31), listed=random.random() > 0.08)
    found: list[Truth] = []
    truth = None
    for _ in range(DRAWS):
        truth = draw_truth(pred.model, secrets.randbelow(2**31))
        if ai.in_family(truth.mode, family):
            found.append(truth)
        if len(found) >= (TRIES if difficulty in ("easy", "hard") else 1):
            break
    if len(found) < 2:
        return found[0] if found else truth

    def effort(t: Truth) -> float:
        played, _ = run_alone(pred, t.symptoms, Bench(pred.model, t).read)
        return sum(pred.model.tests[c.test_id].cost for c in played.clues)

    return (max if difficulty == "hard" else min)(found, key=effort)


@partner.post("/cases/order", status_code=201)
def order(said: Said, db: Store) -> dict:
    from . import routes

    boards = routes.list_boards()
    modes = {b["id"]: [h.mode for h in routes.predictions(b["id"]).hypotheses] for b in boards}
    plan = ai.order(said.text, boards, modes)
    if plan["refused"]:
        raise HTTPException(422, plan["refused"])
    board = plan["board"] or boards[0]["id"]
    pred = routes.predictions(board)
    truth = _draw(pred, plan["family"], plan["difficulty"])
    symptoms = [s for s in truth.symptoms if s in pred.model.symptoms]
    words = ai.complaint(symptoms, routes.geometry(board), secrets.randbelow(1000))
    body = {
        "board": board, "clues": [], "safe": False, "hints": {}, "text": "", "symptoms": symptoms,
        "complaint": words["text"] or pred.model.symptoms[symptoms[0]]["complaint"],
        "truth": {**truth.__dict__, "symptoms": list(truth.symptoms)},
    }  # fmt: skip
    source = words["source"] if words["text"] else plan["source"]
    return {"case": routes.render(db.create("practice", body)), "brief": plan["brief"], "source": source}
