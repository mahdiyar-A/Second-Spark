"""Questions about one exact board, notes on it, and finding a board from a description."""

from __future__ import annotations

import time
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, StringConstraints

from backend.ai import coach, photo
from backend.ai import mend as mending
from backend.ai.health import health
from backend.ai.listen import listen
from backend.ai.lookup import answer as answering
from backend.ai.lookup.board import desk_of
from backend.ai.lookup.find import find
from backend.ai.lookup.notes import notes_for
from backend.engine.model import OL
from backend.engine.update import Case
from backend.store.library import words_of

from . import bench
from .bench import Readings, Taken

asking = APIRouter()
_PICTURE = r"^data:image/(jpeg|png|webp);base64,[A-Za-z0-9+/]+={0,2}$"
_NO_EYES = "No AI service could look at the photo just now. Try again in a minute, or write down what you see."
_NO_BOARD = "That does not look like a circuit board. Take the photo from straight above, in bright light."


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


class Broken(BaseModel):
    """One part to mend. `tools` left out means nobody has said; `again` are the readings after the repair."""

    part: str = Field(max_length=40)
    mode: str = Field(default="", max_length=20)
    readings: list[Taken] = Field(default=[], max_length=80)
    symptoms: list[str] = Field(default=[], max_length=10)
    tools: list[Literal["iron", "hot_air", "tweezers", "braid", "multimeter", "bench_supply", "none"]] | None = None
    done: list[Annotated[str, StringConstraints(max_length=20)]] = Field(default=[], max_length=20)
    again: list[Taken] = Field(default=[], max_length=20)
    stuck: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] = ""
    case: str | None = Field(default=None, max_length=20_000)  # without a database the id holds the case
    words: bool = True  # False gives the worked out plan at once, without waiting for a model


class SoFar(BaseModel):
    readings: list[Taken] = Field(default=[], max_length=80)


class Wish(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]


class Told(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=600)]


class Photo(BaseModel):
    """A small picture made in the browser, which also takes off the place and time a phone writes into a photo."""

    image: Annotated[str, StringConstraints(max_length=2_600_000, pattern=_PICTURE)]


def _held(readings: list[Taken]) -> dict[str, float]:
    return {r.id: OL if r.value is None else r.value for r in readings}


def _check(board_id: str, held: dict[str, float], symptoms: list[str]) -> dict:
    taken = [Taken(id=i, value=None if v == OL else v) for i, v in held.items()]
    return bench.check(board_id, Readings(readings=taken[-80:], symptoms=symptoms[:10]))


@asking.get("/ai")
def ai_health() -> dict:
    return health(coach.get_router())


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


@asking.post("/boards/{board_id}/mend")
def mend_part(board_id: str, said: Broken) -> dict:
    """The whole repair of one part, from what to order to the readings that prove it."""
    from . import routes

    pred = routes.board(board_id)
    if said.part not in pred.model.board.parts:
        raise HTTPException(422, "There is no such part on this board.")
    readings, symptoms, mode, case = _held(said.readings), list(said.symptoms), said.mode, None
    if said.case:
        row = routes.fetch(routes.store(), said.case)
        if row["body"].get("board") != board_id:
            raise HTTPException(422, "That case is about another board.")
        body = row["body"]
        old = {c["test_id"]: OL if c["value"] is None else c["value"] for c in body["clues"]}
        readings = {**{i: v for i, v in old.items() if isinstance(v, int | float)}, **readings}
        symptoms = [*symptoms, *body["symptoms"]]
        whole = routes.engine_case(body)  # looks, heat and lifted parts count as well, not only the numbers
        case = Case(whole.symptoms, whole.clues, whole.hints)
    known = desk_of(pred).spots
    symptoms = [s for s in dict.fromkeys(symptoms) if s in pred.model.symptoms]
    return mending.mend(
        pred, routes.geometry(board_id), said.part, mode, {i: v for i, v in readings.items() if i in known}, symptoms,
        said.tools, said.done, said.stuck, {i: v for i, v in _held(said.again).items() if i in known},
        lambda held, seen: _check(board_id, held, seen), said.words, case,
    )  # fmt: skip


@asking.post("/boards/{board_id}/notes")
def board_notes(board_id: str, so_far: SoFar) -> dict:
    from . import routes

    pred, held = routes.board(board_id), _held(so_far.readings)
    checked = _check(board_id, held, []) if held else {}
    return notes_for(pred, routes.geometry(board_id), checked, held)


def _cards() -> list[dict]:
    """Every board of the library with the words that describe it, the hand-checked ones first."""
    from . import routes

    cards = [c if c.get("words") else {**c, "words": words_of(routes.model_of(c["id"]))} for c in bench._shelf()
             if c.get("words") or c.get("checked") == "hand"]  # fmt: skip
    cards += [c for c in bench._shelf() if not c.get("words") and c.get("checked") != "hand"]
    return cards


@asking.post("/library/find")
def find_board(wish: Wish) -> dict:
    return find(wish.text, _cards(), case_id=f"find/{int(time.time() // 600)}")


@asking.post("/library/photo")
def read_photo(sent: Photo) -> dict:
    """What an AI can read on a photo of a board, and which boards of the library fit. The photo is not kept."""
    if not answering._may_call():
        raise HTTPException(429, "Many people are asking at once. Wait a few minutes, or write down what you see.")
    from . import routes

    got = photo.read(
        sent.image,
        _cards(),
        f"photo/{int(time.time() // 600)}",
        lambda board_id: set(routes.model_of(board_id).board.parts),
    )
    if got is None:
        raise HTTPException(503, _NO_EYES)
    if not got["board"]:
        raise HTTPException(422, _NO_BOARD)
    return got


@asking.post("/boards/{board_id}/listen")
def hear(board_id: str, told: Told) -> dict:
    """The signs and readings in somebody's own words, for them to confirm."""
    from . import routes

    return listen(routes.board(board_id), told.text)
