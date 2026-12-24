"""The workbench: the library shelf, what every spot should read, and what a handful of readings says."""

from __future__ import annotations

import math
from functools import lru_cache

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.engine.model import OL, BoardModel, board_ids, show
from backend.engine.planner import say
from backend.engine.spots import Spot, finite, judge, note, spots
from backend.engine.update import Case, Clue
from backend.store import library

from . import views

workbench = APIRouter()


class Taken(BaseModel):
    id: str = Field(max_length=120)
    value: float | None = None  # null is OL


class Readings(BaseModel):
    readings: list[Taken] = Field(max_length=80)
    symptoms: list[str] = Field(default=[], max_length=10)


@lru_cache(maxsize=32)
def _spots(model: BoardModel) -> dict[str, Spot]:
    return spots(model)


def art_of(model: BoardModel) -> dict:
    """Just enough to draw a board the size of a stamp."""
    b = model.board
    return {
        "outline": [[[round(x, 1), round(y, 1)] for x, y in line] for line in b.outline],
        "parts": [[*(round(v, 1) for v in p.bbox), model.kinds[p.ref]] for p in b.parts.values() if p.side == "front"],
    }


def card(model: BoardModel, **more) -> dict:
    f = model.facts
    return {
        "id": model.id, "name": f["name"], "maker": f["source"]["author"], "kind": "Development board", "chip": "",
        "blurb": f["blurb"], "mask": f["mask"], "parts": len(model.board.parts), "nets": len(model.board.nets),
        "width": round(model.board.width, 1), "height": round(model.board.height, 1), "volts": f["supply"]["volts"],
        "rails": sorted({r["volts"] for r in f["regulators"].values()}), "licence": f["source"]["licence"],
        "url": f["source"]["url"], "checked": "auto", "suspects": len(model.fault_list["faults"]),
        "art": art_of(model), **more,
    }  # fmt: skip


@lru_cache
def _shelf() -> list[dict]:
    from .routes import model_of

    chips = {"usbc-power": "", "stm32-mini": "STM32F103", "stm32-breakout": "STM32F103", "arduino-uno": "ATmega328P",
             "arduino-nano": "ATmega328P", "esp32-dev": "ESP32", "rp2040-pico": "RP2040"}  # fmt: skip
    mine = [card(model_of(b), checked="hand", chip=chips.get(b, ""),
                 kind="Power board" if b == "usbc-power" else "Development board") for b in board_ids()]  # fmt: skip
    return mine + list(library.index())


@workbench.get("/library")
def shelf() -> list[dict]:
    return _shelf()


def spot_view(model: BoardModel, spot: Spot) -> dict:
    test = spot.test
    return {
        "id": test.id, "type": test.type, "label": test.label, "how": test.how, "powered": test.powered,
        "unit": test.unit, "net": spot.net, "part": spot.part, "value": finite(spot.value),
        "display": show(spot.value, test.unit), "low": test.low, "high": test.high,
        "healthy": views.healthy_text(test), "why": test.why, "sure": spot.sure, "weighs": spot.listed,
        "points": list(spot.points),
    }  # fmt: skip


@workbench.get("/boards/{board_id}/spots")
def healthy_spots(board_id: str) -> list[dict]:
    """What a good one reads, everywhere a probe fits."""
    from . import routes

    model = routes.board(board_id).model
    return [spot_view(model, s) for s in _spots(model).values()]


@workbench.post("/boards/{board_id}/check")
def check(board_id: str, taken: Readings) -> dict:
    """Hold somebody's own readings against the healthy board. Nothing is stored."""
    from . import routes

    pred = routes.board(board_id)
    model, known, rows, clues = pred.model, _spots(pred.model), [], []
    for reading in {r.id: r for r in taken.readings}.values():
        spot = known.get(reading.id)
        if spot is None:
            raise HTTPException(422, "One of these spots does not exist on this board.")
        value = OL if reading.value is None else reading.value
        wild = math.isnan(value) or value < 0 or (value != OL and value > (60 if spot.test.unit == "V" else 1e9))
        if wild or (value == OL and spot.test.type == "voltage"):
            raise HTTPException(422, f"Check the reading for {spot.test.label}. It cannot be right.")
        state = judge(spot, value)
        rows.append({"id": spot.test.id, "label": spot.test.label, "state": state, "display": say(spot.test, value),
                     "healthy": views.healthy_text(spot.test), "note": note(model, spot, value, state),
                     "weighed": spot.listed})  # fmt: skip
        if spot.listed:
            clues.append(Clue(spot.test.id, value))
    case = Case(tuple(s for s in taken.symptoms if s in model.symptoms), tuple(clues))
    raw = [{"id": f"r{i}", "label": c.test_id, "display": "", "test_id": c.test_id} for i, c in enumerate(clues)]
    ranked = views.suspects(pred, case, raw) if clues or case.symptoms else []
    step = views.next_step(pred, case)
    off = sum(r["state"] != "ok" for r in rows)
    return {
        "rows": rows, "off": off, "headline": _headline(len(rows), off),
        "suspects": [{k: s[k] for k in ("part", "kind", "value", "p", "word")} | {
            "label": s["modes"][0]["label"] if s["modes"] else "Something these readings cannot see"}
            for s in ranked[:4] if s["p"] >= 0.02],
        "next": {"id": step.test.id, "label": step.test.label} if step else None,
    }  # fmt: skip


def _headline(count: int, off: int) -> str:
    if not count:
        return "No readings yet. Tap a spot on the board and type what your meter shows."
    if not off:
        return f"{count} {'reading matches' if count == 1 else 'readings match'} a healthy board so far."
    if count == 1:
        return "This reading is not what a healthy board shows."
    return f"{off} of {count} readings {'is' if off == 1 else 'are'} not what a healthy board shows."
