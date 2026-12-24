"""Boards people bring themselves. The browser keeps them; the server only remembers the ones in use.

A board is named by its own contents, so any server that is handed the same pack ends up with the same board.
"""

from __future__ import annotations

import hashlib
import json
import math
import threading
from collections import OrderedDict
from dataclasses import asdict

from pydantic import TypeAdapter, ValidationError

from backend.board.parse import Board, BoardError
from backend.engine.corrections import check_spots, corrected
from backend.engine.draft import BoardPlan, check_plan, describe
from backend.engine.hypotheses import Predictions
from backend.engine.model import BoardModel
from backend.engine.spots import spots

PREFIX = "own-"
KEEP = 24
MOST_TRACKS = 20_000
_board, _plan = TypeAdapter(Board), TypeAdapter(BoardPlan)


class OwnBoards:
    def __init__(self):
        self._kept: OrderedDict[str, Predictions] = OrderedDict()
        self._lock = threading.Lock()

    def find(self, board_id: str) -> Predictions | None:
        with self._lock:
            if board_id in self._kept:
                self._kept.move_to_end(board_id)
            return self._kept.get(board_id)

    def learn(self, pack: dict) -> Predictions:
        """Check a pack, work out its facts and remember it. The facts are never taken from the browser."""
        board, plan = read_pack(pack)
        board_id = PREFIX + fingerprint(board, plan)
        if found := self.find(board_id):
            return found
        facts, faults = describe(board, plan)
        board = corrected(board, plan)
        board = _board.validate_python({**asdict(board), "id": board_id, "name": facts["name"]})
        model = BoardModel(board, facts, faults)
        if plan.healthy:
            check_spots(plan, spots(model))
        pred = Predictions(model)
        pred.plan = plan
        _ = pred.outcomes
        with self._lock:
            self._kept[board_id] = pred
            while len(self._kept) > KEEP:
                self._kept.popitem(last=False)
        return pred


def fingerprint(board: Board, plan: BoardPlan) -> str:
    """From the checked values, not the sent text: a browser writes 5.0 as 5, and both are the same board."""
    # Boards kept before corrections existed must keep their names, so an empty correction leaves no trace.
    said = {k: v for k, v in asdict(plan).items() if v or k not in ("values", "labels", "healthy", "about")}
    text = json.dumps([asdict(board), said], sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()[:20]


def read_pack(pack: dict) -> tuple[Board, BoardPlan]:
    try:
        board, plan = _board.validate_python(pack["board"]), _plan.validate_python(pack["plan"])
    except (ValidationError, KeyError, TypeError) as err:
        raise BoardError("This board pack is damaged. Read the design file again.") from err
    sizes = [
        board.width,
        board.height,
        *(v for p in board.parts.values() for d in p.pads for v in (d.x, d.y, d.w, d.h)),
    ]
    if len(board.tracks) > MOST_TRACKS or not all(math.isfinite(v) and abs(v) < 5000 for v in sizes):
        raise BoardError("This board is too large for the bench.")
    check_plan(board, plan)
    return board, plan


def plain(board: Board) -> dict:
    """A board as short JSON. Millionths of a millimetre are of no use to anyone."""

    def tidy(value):
        if isinstance(value, float):
            return round(value, 3)
        if isinstance(value, dict):
            return {k: tidy(v) for k, v in value.items()}
        return [tidy(v) for v in value] if isinstance(value, list | tuple) else value

    return tidy(asdict(board))
