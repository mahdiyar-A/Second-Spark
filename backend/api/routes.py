"""HTTP routes. Each one loads a case, asks the engine, and saves what the person did."""

from __future__ import annotations

import math
import os
import random
import secrets
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StringConstraints

from backend.board.parse import BoardError
from backend.engine import safety
from backend.engine.bench import Bench, Truth, draw_truth
from backend.engine.hypotheses import Predictions
from backend.engine.model import OL, BoardModel, Test, Value, board_ids, load_model
from backend.engine.planner import run_alone, say
from backend.engine.update import Case, Clue
from backend.store import library
from backend.store.db import CaseStore, now
from backend.store.own import PREFIX, OwnBoards
from backend.store.sealed import SealedStore

from . import coaching, views
from .asking import asking
from .bench import workbench
from .partner import partner
from .workshop import workshop

WEB = Path(__file__).resolve().parents[2] / "web" / "dist"
Short = Annotated[str, StringConstraints(strip_whitespace=True, max_length=600)]

app = FastAPI(title="Second Spark", docs_url=None, redoc_url=None)
own_boards = OwnBoards()


async def meet_board(request: Request) -> None:
    """A request about the person's own board can carry that board, in case this server has not met it yet."""
    if request.headers.get("x-own-board"):
        try:
            own_boards.learn((await request.json())["own_board"])
        except BoardError as err:
            raise HTTPException(422, str(err)) from err
        except (ValueError, KeyError, TypeError):
            raise HTTPException(422, "This board pack is damaged. Read the KiCad file again.") from None


api = APIRouter(prefix="/api", dependencies=[Depends(meet_board)])


def predictions(board_id: str) -> Predictions:
    if board_id.startswith(PREFIX):
        if found := own_boards.find(board_id):
            return found
        raise HTTPException(428, "This server has not met your board yet. Send it along.")
    return built_in(board_id)


@lru_cache(maxsize=48)
def model_of(board_id: str) -> BoardModel:
    """Drawing a board needs no predictions, and they take longer."""
    return library.open_board(board_id) if board_id.startswith(library.PREFIX) else load_model(board_id)


@lru_cache(maxsize=32)
def built_in(board_id: str) -> Predictions:
    pred = Predictions(model_of(board_id))
    _ = pred.outcomes  # work it out once, up front
    return pred


@lru_cache
def store() -> CaseStore | SealedStore:
    """SQLite, unless a key is set because the host has no lasting disk. Then each case travels in its own link."""
    key = os.environ.get("SECOND_SPARK_SEAL_KEY")
    return SealedStore(key) if key else CaseStore()


Store = Annotated[CaseStore | SealedStore, Depends(store)]


def geometry(board_id: str) -> dict:
    own = board_id.startswith(PREFIX)
    return views.board_view(predictions(board_id).model if own else model_of(board_id))


def known(board_id: str) -> None:
    if not board_id.startswith(PREFIX) and board_id not in board_ids() and not library.has(board_id):
        raise HTTPException(404, "There is no board with that name.")


def board(board_id: str) -> Predictions:
    known(board_id)
    return predictions(board_id)


class NewClue(BaseModel):
    test_id: str
    value: float | str | None = None


class NewCase(BaseModel):
    board: str
    mode: Literal["practice", "repair"]
    symptoms: list[str] = Field(default=[], max_length=10)
    text: Short = ""
    readings: list[NewClue] = Field(default=[], max_length=80)  # already taken on the workbench


class Confirm(BaseModel):
    confirm: bool


class TestId(BaseModel):
    test_id: str


class Text(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]


class Moment(BaseModel):
    moment: Literal["next", "clue", "lesson"]


class Decision(BaseModel):
    accept: bool
    note: Short = ""


# ---- helpers


def fetch(db: CaseStore, case_id: str, open_only: bool = False) -> dict:
    row = db.get(case_id)
    if row is None or row["mode"] == "plant":
        raise HTTPException(404, "This case does not exist, or it was left open too long and removed.")
    if open_only and row["closed_at"]:
        raise HTTPException(409, "This case is closed. Start a new one to keep testing.")
    return row


def engine_case(body: dict) -> Case:
    clues = tuple(Clue(c["test_id"], OL if c["value"] is None else c["value"]) for c in body["clues"])
    return Case(tuple(body["symptoms"]), clues, body.get("hints", {}), tuple(body.get("swapped", ())))


def render(row: dict, moment: str = "next") -> dict:
    body = row["body"]
    view = views.case_view(predictions(body["board"]), engine_case(body), row)
    return {**view, "coach": coaching.quick(view, "lesson" if view["outcome"] else moment, geometry(body["board"]))}


def bench_of(body: dict, mended: bool = False) -> Bench:
    truth = {**body["truth"], "symptoms": tuple(body["truth"]["symptoms"])}
    if mended:  # the same board, with the same tolerances, but nothing wrong with it
        truth |= {"listed": False, "symptoms": ()}
    return Bench(predictions(body["board"]).model, Truth(**truth))


def pick_test(body: dict, test_id: str) -> Test:
    test = predictions(body["board"]).model.tests.get(test_id)
    if test is None:
        raise HTTPException(422, "That test does not exist on this board.")
    if test.powered and not body["safe"]:
        raise HTTPException(409, "This test needs power. Read the safety note and confirm it first.")
    return test


def check_value(test: Test, value: float | str | None) -> Value:
    if test.choices:
        if value not in dict(test.choices):
            raise HTTPException(422, "Choose one of the listed answers.")
        return value
    if value is None:
        if test.type == "voltage":
            raise HTTPException(422, "A voltage reading needs a number.")
        return OL
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise HTTPException(422, "The reading must be a number, or OL.") from None
    if not math.isfinite(number) or not 0 <= number <= (60 if test.unit == "V" else 1e9):
        raise HTTPException(422, "That reading is outside what this meter can show on this board. Check the unit.")
    return number


# ---- routes


@api.get("/boards")
def list_boards() -> list[dict]:
    found = [views.board_summary(model_of(b)) for b in board_ids()]
    return sorted(found, key=lambda b: b["difficulty"])


@api.get("/boards/{board_id}")
def get_board(board_id: str) -> dict:
    known(board_id)
    return geometry(board_id)


@api.post("/cases", status_code=201)
def open_case(new: NewCase, db: Store) -> dict:
    pred = board(new.board)
    model = pred.model
    body = {"board": new.board, "clues": [], "safe": False, "hints": {}, "text": ""}
    if new.mode == "practice":
        truth = draw_truth(model, secrets.randbelow(2**31), listed=random.random() > 0.08)
        body["symptoms"] = [s for s in truth.symptoms if s in model.symptoms]
        body["complaint"] = model.symptoms[truth.symptoms[0]]["complaint"]
        body["truth"] = {**truth.__dict__, "symptoms": list(truth.symptoms)}
        return render(db.create("practice", body))

    if refusal := safety.refuse(new.text):
        raise HTTPException(422, refusal)
    symptoms = [s for s in dict.fromkeys(new.symptoms) if s in model.symptoms]
    if new.text:
        read = coaching.intake(new.text, geometry(new.board))
        if read.get("refused"):
            raise HTTPException(422, read.get("notice") or safety.MAINS_REFUSAL)
        symptoms += [s for s in read.get("symptoms", []) if s in model.symptoms and s not in symptoms]
        # A part the person named is a hint, never proof: evidence can always overturn it.
        body["hints"] = {p: w for p, w in read.get("weights", {}).items() if p in pred.parts}
    body["clues"] = [
        {"test_id": test.id, "value": views.plain(check_value(test, r.value)), "at": now()}
        for r in {r.test_id: r for r in new.readings}.values() if (test := model.tests.get(r.test_id))
    ]
    if not symptoms and not body["clues"]:
        raise HTTPException(422, "Choose at least one thing that is wrong, so there is somewhere to start.")
    labels = ". ".join(model.symptoms[s]["label"] for s in symptoms) or "Some readings look wrong"
    body |= {"symptoms": symptoms, "text": new.text, "complaint": new.text or f"{labels}."}
    return render(db.create("repair", body))


@api.get("/cases")
def shelf(db: Store) -> list[dict]:
    found = []
    for row in db.shelf():
        body, outcome = row["body"], row["body"]["outcome"]
        found.append({
            "id": row["id"], "board": body["board"], "board_name": predictions(body["board"]).model.facts["name"],
            "mode": row["mode"], "simulated": True, "label": outcome["truth"]["label"],
            "part": outcome["truth"]["part"], "tests": outcome["tests_used"], "closed_at": row["closed_at"],
        })  # fmt: skip
    return found


@api.get("/cases/{case_id}")
def get_case(case_id: str, db: Store) -> dict:
    return render(fetch(db, case_id))


@api.post("/cases/{case_id}/safety")
def confirm_safety(case_id: str, answer: Confirm, db: Store) -> dict:
    with db.lock:
        row = fetch(db, case_id, open_only=True)
        row["body"]["safe"] = answer.confirm
        db.save(row)
    return render(row)


@api.post("/cases/{case_id}/measure")
def measure(case_id: str, ask: TestId, db: Store) -> dict:
    """What the simulated bench reads. Nothing is logged until the person says so."""
    body = fetch(db, case_id, open_only=True)["body"]
    if "truth" not in body:
        raise HTTPException(409, "This is a real board, so take the reading with your own meter and enter it.")
    test = pick_test(body, ask.test_id)
    value = bench_of(body).read(test.id)
    return {"test_id": test.id, "value": views.plain(value), "unit": test.unit, "display": say(test, value)}


@api.post("/cases/{case_id}/clues", status_code=201)
def add_clue(case_id: str, new: NewClue, db: Store) -> dict:
    with db.lock:
        row = fetch(db, case_id, open_only=True)
        body = row["body"]
        test = pick_test(body, new.test_id)
        if any(c["test_id"] == test.id for c in body["clues"]):
            raise HTTPException(409, "You already have that reading. Undo it first if you want to take it again.")
        value = bench_of(body).read(test.id) if "truth" in body else check_value(test, new.value)
        body["clues"].append({"test_id": test.id, "value": views.plain(value), "at": now()})
        db.save(row)
    return render(row, "clue")


@api.post("/cases/{case_id}/clues/parse")
def parse_clue(case_id: str, said: Text, db: Store) -> dict:
    row = fetch(db, case_id, open_only=True)
    return coaching.parse_clue(said.text, render(row), geometry(row["body"]["board"]))


@api.delete("/cases/{case_id}/clues/last")
def undo(case_id: str, db: Store) -> dict:
    with db.lock:
        row = fetch(db, case_id, open_only=True)
        if not row["body"]["clues"]:
            raise HTTPException(409, "There is no reading to undo.")
        row["body"]["clues"].pop()
        db.save(row)
    return render(row)


@api.post("/cases/{case_id}/coach")
def coach(case_id: str, ask: Moment, db: Store) -> dict:
    row = fetch(db, case_id)
    return coaching.explain(render(row, ask.moment), ask.moment, geometry(row["body"]["board"]))


@api.post("/cases/{case_id}/challenge")
def challenge(case_id: str, said: Text, db: Store) -> dict:
    row = fetch(db, case_id)
    result = coaching.challenge(said.text, render(row), geometry(row["body"]["board"]))
    if result is None:
        raise HTTPException(503, "The checker is not available right now. Try again in a moment.")
    return result


@api.post("/cases/{case_id}/verdict")
def close(case_id: str, decision: Decision, db: Store) -> dict:
    with db.lock:
        row = fetch(db, case_id, open_only=True)
        body = row["body"]
        view = render(row)
        found = view["verdict"]
        mended = view["fix"] if view["fix"] and view["fix"]["result"] in ("works", "mixed") else None
        if decision.accept and mended:  # a swap that worked is better proof than any reading
            modes = next((q["modes"] for q in view["suspects"] if q["part"] == mended["part"]), [])
            found = {"state": "solved", "part": mended["part"], "mode": modes[0]["mode"] if modes else None}
        if decision.accept and found["state"] != "solved":
            raise HTTPException(409, "There is no result to confirm yet. Take another reading first.")
        pred = predictions(body["board"])
        truth, correct, alone = None, None, None
        part, mode = found["part"], found["mode"]
        if "truth" in body:
            hidden = body["truth"]
            truth = {"part": hidden["part"], "mode": hidden["mode"], "label": hidden["label"]}
            part, mode = hidden["part"], hidden["mode"]
            correct = found["part"] == part if decision.accept else None
            played, _ = run_alone(pred, tuple(body["symptoms"]), bench_of(body).read)
            alone = len(played.clues)
        body["outcome"] = {
            "accepted": decision.accept, "correct": correct, "truth": truth,
            "lesson": views.lesson(pred.model, part, mode) if part else
            "Some faults leave every reading normal. Knowing when to stop, and saying so, is part of the skill.",
            "tests_used": len(body["clues"]), "planner_tests": alone, "note": decision.note,
        }  # fmt: skip
        row["closed_at"] = now()
        db.save(row)
    return render(row)


@api.post("/cases/{case_id}/copy", status_code=201)
def copy_case(case_id: str, db: Store) -> dict:
    """A second copy of a case as it is now, so another idea can be tried without losing this one."""
    return render(db.copy(fetch(db, case_id)))


api.include_router(asking)
api.include_router(partner)
api.include_router(workbench)
api.include_router(workshop)


@api.get("/{path:path}", include_in_schema=False)
def missing(path: str) -> None:
    raise HTTPException(404, "There is nothing here.")


app.include_router(api)
if WEB.is_dir():
    app.mount("/", StaticFiles(directory=WEB, html=True), name="web")
