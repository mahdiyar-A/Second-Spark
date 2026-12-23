"""Questions about one exact board, notes on it, and finding a board from a description."""

from __future__ import annotations

import time
from typing import Annotated

from fastapi import APIRouter
from pydantic import BaseModel, Field, StringConstraints

from backend.ai.lookup import answer as answering
from backend.ai.lookup.find import find
from backend.ai.lookup.notes import notes_for
from backend.engine.model import OL
from backend.store.library import words_of

from . import bench
from .bench import Readings, Taken

asking = APIRouter()


class Before(BaseModel):
    q: Annotated[str, StringConstraints(strip_whitespace=True, max_length=400)]
    a: Annotated[str, StringConstraints(strip_whitespace=True, max_length=4000)] = ""


class Question(BaseModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=400)]
    history: list[Before] = Field(default=[], max_length=40)  # only the last six are read
    readings: list[Taken] = Field(default=[], max_length=80)
    symptoms: list[str] = Field(default=[], max_length=10)
    part: str | None = Field(default=None, max_length=40)
    net: str | None = Field(default=None, max_length=120)
    outside: bool = True


class SoFar(BaseModel):
    readings: list[Taken] = Field(default=[], max_length=80)


class Wish(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]


def _held(readings: list[Taken]) -> dict[str, float]:
    return {r.id: OL if r.value is None else r.value for r in readings}


def _check(board_id: str, held: dict[str, float], symptoms: list[str]) -> dict:
    taken = [Taken(id=i, value=None if v == OL else v) for i, v in held.items()]
    return bench.check(board_id, Readings(readings=taken[-80:], symptoms=symptoms[:10]))


@asking.post("/boards/{board_id}/ask")
def ask_board(board_id: str, said: Question) -> dict:
    from . import routes

    pred = routes.board(board_id)
    symptoms = [s for s in dict.fromkeys(said.symptoms) if s in pred.model.symptoms]
    return answering.answer(
        pred, routes.geometry(board_id), said.question, lambda held, seen: _check(board_id, held, seen),
        history=[(h.q, h.a) for h in said.history if h.q][-6:], readings=_held(said.readings), symptoms=symptoms,
        part=said.part, net=said.net, web=said.outside,
    )  # fmt: skip


@asking.post("/boards/{board_id}/notes")
def board_notes(board_id: str, so_far: SoFar) -> dict:
    from . import routes

    pred, held = routes.board(board_id), _held(so_far.readings)
    checked = _check(board_id, held, []) if held else {}
    return notes_for(pred, routes.geometry(board_id), checked, held)


@asking.post("/library/find")
def find_board(wish: Wish) -> dict:
    from . import routes

    cards = [c if c.get("words") else {**c, "words": words_of(routes.model_of(c["id"]))} for c in bench._shelf()
             if c.get("words") or c.get("checked") == "hand"]  # fmt: skip
    cards += [c for c in bench._shelf() if not c.get("words") and c.get("checked") != "hand"]
    return find(wish.text, cards, case_id=f"find/{int(time.time() // 600)}")
