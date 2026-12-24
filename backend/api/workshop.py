"""Routes for the hands-on side: swap a part and retest, break a board, bring your own, compare two boards."""

from __future__ import annotations

import math
import secrets
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, StringConstraints

from backend.ai import partner as ai
from backend.board import by_hand, formats
from backend.board.parse import Board, BoardError
from backend.engine import corrections, draft, repair, safety, sandbox, sidebyside
from backend.engine.model import OL, BoardModel
from backend.store import library
from backend.store.own import PREFIX, plain

from . import views

workshop = APIRouter()


def _store(request: Request):
    from . import routes  # routes.py includes this module, so it cannot be imported at the top

    return request.app.dependency_overrides.get(routes.store, routes.store)()


Store = Annotated[object, Depends(_store)]
Line = Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)]


# ---- repair and retest


class Swap(BaseModel):
    part: str


class Again(BaseModel):
    test_id: str
    value: float | str | None = None


@workshop.post("/cases/{case_id}/fix")
def fix(case_id: str, swap: Swap, db: Store) -> dict:
    """Swap one part. Whether it helped is for the retest to say."""
    from . import routes

    with db.lock:
        row = routes.fetch(db, case_id)
        body = row["body"]
        pred = routes.predictions(body["board"])
        if swap.part not in pred.model.board.parts:
            raise HTTPException(422, "That part is not on this board.")
        clues = [(c["test_id"], OL if c["value"] is None else c["value"]) for c in body["clues"]]
        guess = next((q for q in routes.render(row)["suspects"] if q["part"] == swap.part), None)
        body["fix"] = {"part": swap.part, "mode": guess["modes"][0]["mode"] if guess else "", "after": {},
                       "wanted": repair.to_retest(pred.model.tests, clues)}  # fmt: skip
        db.save(row)
    return routes.render(row)


@workshop.post("/cases/{case_id}/retest")
def retest(case_id: str, again: Again, db: Store) -> dict:
    """The same reading after the swap. On a demo board the bench takes it; on a real one the person does."""
    from . import routes

    with db.lock:
        row = routes.fetch(db, case_id)
        body = row["body"]
        if not body.get("fix"):
            raise HTTPException(409, "Swap a part first, then measure again.")
        if again.test_id not in body["fix"]["wanted"]:
            raise HTTPException(422, "That reading is not on the retest list.")
        if "truth" in body:
            mended = body["fix"]["part"] == body["truth"]["part"]
            value = ("yes" if mended else "no") if again.test_id == repair.COMPLAINT else (
                routes.bench_of(body, mended).read(again.test_id))  # fmt: skip
        elif again.test_id == repair.COMPLAINT:
            if again.value not in ("yes", "no"):
                raise HTTPException(422, "Choose yes or no.")
            value = again.value
        else:
            value = routes.check_value(routes.pick_test({**body, "safe": True}, again.test_id), again.value)
        body["fix"]["after"][again.test_id] = views.plain(value)
        part = body["fix"]["part"]
        if again.test_id == repair.COMPLAINT and value == "no" and part not in body.get("swapped", []):
            body["swapped"] = [*body.get("swapped", []), part]
        db.save(row)
    return routes.render(row)


# ---- break it yourself


class Break(BaseModel):
    part: str
    mode: str


class Plant(Break):
    board: str
    complaint: Line = ""


@workshop.get("/boards/{board_id}/faults")
def faults(board_id: str) -> list[dict]:
    from . import routes

    return sandbox.choices(routes.board(board_id))


def _known(pred, wanted: Break) -> None:
    if not sandbox.is_listed(pred, wanted.part, wanted.mode):
        raise HTTPException(422, "Choose one of the listed ways to break this board.")


@workshop.post("/boards/{board_id}/break")
def break_board(board_id: str, wanted: Break) -> dict:
    from . import routes

    pred = routes.board(board_id)
    _known(pred, wanted)
    return views.broken_view(pred, wanted.part, wanted.mode, sandbox.compare(pred.model, wanted.part, wanted.mode))


@workshop.post("/plants", status_code=201)
def plant(wanted: Plant, db: Store) -> dict:
    """Hide a fault for somebody else. The code gives nothing away."""
    from . import routes

    pred = routes.board(wanted.board)
    _known(pred, wanted)
    if refusal := safety.refuse(wanted.complaint):
        raise HTTPException(422, refusal)
    truth = sandbox.plant(pred.model, wanted.part, wanted.mode, secrets.randbelow(2**31))
    if truth is None:
        raise HTTPException(422, "Nobody would notice this fault, so there is nothing to look for. Choose another.")
    row = db.create("plant", {
        "board": wanted.board, "clues": [], "safe": False, "hints": {}, "text": "", "planted": True,
        "symptoms": list(truth.symptoms), "truth": {**truth.__dict__, "symptoms": list(truth.symptoms)},
        "complaint": wanted.complaint or pred.model.symptoms[truth.symptoms[0]]["complaint"],
    })  # fmt: skip
    return {"code": row["id"]}


@workshop.post("/plants/{code}/open", status_code=201)
def open_plant(code: str, db: Store) -> dict:
    """Everybody gets a fresh case of their own from the same code."""
    from . import routes

    row = db.get(code)
    if row is None or row["mode"] != "plant":
        raise HTTPException(404, "This link does not work any more, or it was copied wrong.")
    return routes.render(db.create("practice", row["body"]))


# ---- bring your own board


class BoardFile(BaseModel):
    file: Annotated[str, StringConstraints(min_length=20, max_length=6_000_000)]
    name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)] = ""
    ask_ai: bool = False
    filename: Annotated[str, StringConstraints(max_length=200)] = ""


class Pack(BaseModel):
    board: dict
    plan: dict


def _sketch(board: Board, plan: draft.BoardPlan) -> dict:
    """Enough of a board to draw it before anyone has checked the plan."""
    facts = draft.sketch(board, plan)
    return views.board_view(BoardModel(board, facts, {"faults": {}, "checks": [], "outside": []}))


@workshop.post("/boards/read")
def read_board(sent: BoardFile) -> dict:
    """Read a design file and guess how the board is powered. The person checks the guess before it is used."""
    try:
        board = formats.read(sent.file, sent.filename, "own", sent.name or "Your board")
        plan = draft.suggest(board, sent.name or "Your board")
        helped = _ask_ai(board, plan) if sent.ask_ai else None
        plan, source = helped or (plan, "rule-based")
        view = _sketch(board, plan)
    except BoardError as err:
        raise HTTPException(422, str(err)) from err
    return {"board": plain(board), "plan": plain(plan), "view": view, "notes": list(board.warnings), "source": source,
            "kind": formats.sniff(sent.file), "doubts": _doubts(board, plan),
            "chips": [r for r in board.parts if draft.may_regulate(board, r)]}  # fmt: skip


def _doubts(board: Board, plan: draft.BoardPlan) -> list[dict]:
    facts = draft.sketch(board, plan)
    return corrections.doubts(BoardModel(board, facts, {"faults": {}}), plan)


def _ask_ai(board: Board, plan: draft.BoardPlan) -> tuple[draft.BoardPlan, str] | None:
    """The model may add jobs and regulators the rules missed. It may not replace what the rules are sure of."""
    summary = {
        "parts": [{"ref": p.ref, "value": p.value, "footprint": p.footprint,
                   "nets": list(dict.fromkeys(d.net for d in p.pads if d.net))[:12]} for p in board.parts.values()],
        "nets": [{"name": n, "pads": len(pins)} for n, pins in board.nets.items()],
        "guess": {"ground": plan.ground, "supply": {"part": plan.part, "net": plan.net, "volts": plan.volts},
                  "regulators": [{"ref": r.ref, "in": r.into, "out": r.out, "volts": r.volts}
                                 for r in plan.regulators]},
    }  # fmt: skip
    said = ai.map_board(summary)
    if not said:
        return None
    known, outs = {r.ref for r in plan.regulators}, {r.out for r in plan.regulators}
    extra = tuple(
        draft.Regulator(r["ref"], r["in"], r["out"], float(r["volts"]))
        for r in said["regulators"] if r["ref"] not in known and r["out"] not in outs
    )  # fmt: skip
    better = draft.replace(plan, regulators=plan.regulators + extra, jobs=said["jobs"])
    try:
        draft.check_plan(board, better)
    except BoardError:
        better = draft.replace(plan, jobs=said["jobs"])
    return better, said["source"]


@workshop.post("/boards/build")
def build_board(sent: Pack) -> dict:
    """Turn a checked plan into a board the engine can test. The browser keeps the pack; the server does not."""
    from . import routes

    pack = {"board": sent.board, "plan": sent.plan}
    try:
        pred = routes.own_boards.learn(pack)
    except BoardError as err:
        raise HTTPException(422, str(err)) from err
    return {"pack": pack, "view": views.board_view(pred.model), "card": views.board_summary(pred.model),
            "suspects": len(pred.parts), "tests": len(pred.model.tests)}  # fmt: skip


@workshop.get("/boards/{board_id}/pack")
def pack_of(board_id: str) -> dict:
    """A library board as a pack, so that somebody can keep a corrected copy of it."""
    from . import routes

    routes.known(board_id)
    if board_id.startswith(PREFIX):
        raise HTTPException(409, "This board is your own already. Your browser has it.")
    if not library.has(board_id):
        raise HTTPException(409, "The healthy values of this board were checked by hand, and a copy would lose that. "
                            "If yours differs, stick a note on the part instead.")  # fmt: skip
    kept = library.kept(board_id)
    about = kept["about"]
    plan = kept["plan"] | {"name": about["name"], "about": {
        "how": "copy", **{k: str(about.get(k) or "")[:400] for k in ("maker", "url", "licence", "blurb", "mask")}}}
    return {"board": kept["board"], "plan": plan}


@workshop.post("/boards/{board_id}/doubts")
def doubts(board_id: str) -> list[dict]:
    """Values on this board that are worth a second look, and why."""
    from . import routes

    pred = routes.board(board_id)
    return corrections.doubts(pred.model, getattr(pred, "plan", None))


# ---- no file: write down what can be seen


Word = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40, pattern=r"^[^\x00-\x1f<>]*$")
]
Volts = Annotated[float, Field(ge=0.6, le=24, allow_inf_nan=False)]


class SeenMaker(BaseModel):
    marking: Word
    into: Volts
    out: Volts


class SeenUser(BaseModel):
    name: Word
    line: int = Field(ge=0, le=4)


class SeenBoard(BaseModel):
    name: Word
    plug: Word
    volts: Annotated[float, Field(ge=1, le=24, allow_inf_nan=False)]
    fuse: bool = False
    regulators: list[SeenMaker] = Field(default=[], max_length=4)
    chips: list[SeenUser] = Field(default=[], max_length=8)
    lights: list[SeenUser] = Field(default=[], max_length=4)


@workshop.post("/boards/sketch")
def sketch_board(seen: SeenBoard) -> dict:
    """A simple board from what somebody can see. Every guess in it is marked as one."""
    if any(u.line > len(seen.regulators) for u in seen.chips + seen.lights):
        raise HTTPException(422, "A chip or a light is on a line that is not in the list.")
    try:
        drawn = by_hand.draw(by_hand.Seen(
            seen.name, seen.plug, seen.volts, seen.fuse,
            tuple(by_hand.Maker(m.marking, m.into, m.out) for m in seen.regulators),
            tuple(by_hand.User(u.name, u.line) for u in seen.chips),
            tuple(by_hand.User(u.name, u.line) for u in seen.lights),
        ))  # fmt: skip
        plan = draft.BoardPlan("GND", "J1", "INPUT", seen.volts, tuple(draft.Regulator(*f) for f in drawn.feeds),
                               drawn.jobs, seen.name, labels=drawn.labels, about={"how": "sketch"})  # fmt: skip
    except BoardError as err:
        raise HTTPException(422, str(err)) from err
    return build_board(Pack(board=plain(drawn.board), plan=plain(plan)))


# ---- compare with a working board


class Spot(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
    kind: Literal["diode", "ohms", "volts"]
    good: float | None  # null is OL
    bad: float | None


class Pair(BaseModel):
    points: list[Spot] = Field(max_length=60)


@workshop.post("/compare")
def compare(pair: Pair) -> dict:
    points = []
    for p in pair.points:
        values = [OL if v is None else v for v in (p.good, p.bad)]
        most = {"diode": 4, "volts": 60, "ohms": 1e9}[p.kind]
        wild = any(math.isnan(v) or v < 0 or (v != OL and v > most) for v in values)
        if wild or (p.kind == "volts" and OL in values):
            raise HTTPException(422, f"Check the readings for {p.name}. One of them cannot be right.")
        points.append(sidebyside.Point(p.name, p.kind, *values))
    return sidebyside.study(points)


