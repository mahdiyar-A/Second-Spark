"""Read a KiCad board file into parts, pads, nets and drawable geometry."""

from __future__ import annotations

import math
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field, replace
from pathlib import Path

from backend.board.sexpr import SexprError, child, children, parse, value

MAX_BYTES = 10_000_000
FARTHEST = 1e5  # millimetres; no board is a hundred metres long


class BoardError(ValueError):
    """The file cannot be used, with a message a person can act on."""


@dataclass(frozen=True)
class Pad:
    number: str
    net: str | None
    x: float
    y: float
    w: float
    h: float
    angle: float
    shape: str
    side: str  # "front", "back" or "both"


@dataclass(frozen=True)
class Part:
    ref: str
    value: str
    footprint: str
    x: float
    y: float
    side: str
    pads: tuple[Pad, ...]
    bbox: tuple[float, float, float, float]

    def pad(self, number: str) -> Pad:
        for pad in self.pads:
            if pad.number == number:
                return pad
        raise KeyError(f"{self.ref} has no pad {number}")


@dataclass(frozen=True)
class Track:
    x1: float
    y1: float
    x2: float
    y2: float
    width: float
    side: str
    net: str | None


@dataclass(frozen=True)
class Hit:
    kind: str  # "part" or "net"
    id: str
    label: str
    score: int


@dataclass(frozen=True)
class Board:
    id: str
    name: str
    parts: dict[str, Part]
    nets: dict[str, tuple[tuple[str, str], ...]]
    outline: tuple[tuple[tuple[float, float], ...], ...]
    tracks: tuple[Track, ...]
    vias: tuple[tuple[float, float, float], ...]
    width: float
    height: float
    warnings: tuple[str, ...] = field(default=())


def _numbers(node: list | None, count: int) -> list[float]:
    """The first `count` numeric atoms of a node, padded with zeros."""
    found: list[float] = []
    for item in (node or [])[1:]:
        if isinstance(item, str):
            try:
                number = float(item)
            except ValueError:
                continue
            if not math.isfinite(number):
                raise BoardError("The board file contains a coordinate that is not a number.")
            found.append(number)
    return (found + [0.0] * count)[:count]


def _net(node: list, names: dict[str, str]) -> str | None:
    """Net name from (net "GND"), (net 3 "GND"), or (net 3) with a table at the top of the file."""
    found = child(node, "net")
    if found is None or len(found) < 2:
        return None
    name = found[-1] if len(found) > 2 else names.get(found[1], found[1])
    if not name or name.startswith("unconnected-"):
        return None
    return name


def _side(layer: str) -> str:
    return "back" if layer.startswith("B.") else "inner" if layer.startswith("In") else "front"


def _pad_side(node: list) -> str:
    layers = [x for x in (child(node, "layers") or [])[1:] if isinstance(x, str)]
    front = any(x in ("F.Cu", "*.Cu", "F&B.Cu") for x in layers)
    back = any(x in ("B.Cu", "*.Cu", "F&B.Cu") for x in layers)
    return "both" if front and back else "back" if back else "front"


def _arc_points(start: list[float], mid: list[float], end: list[float]) -> list[tuple[float, float]]:
    (ax, ay), (bx, by), (cx, cy) = start, mid, end
    d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    if abs(d) < 1e-9:
        return [(ax, ay), (cx, cy)]
    a2, b2, c2 = ax * ax + ay * ay, bx * bx + by * by, cx * cx + cy * cy
    ox = (a2 * (by - cy) + b2 * (cy - ay) + c2 * (ay - by)) / d
    oy = (a2 * (cx - bx) + b2 * (ax - cx) + c2 * (bx - ax)) / d
    radius = math.hypot(ax - ox, ay - oy)
    first, middle, last = (math.atan2(y - oy, x - ox) for x, y in (start, mid, end))
    turn = 2 * math.pi
    sweep = (last - first) % turn
    if (middle - first) % turn > sweep:
        sweep -= turn
    steps = max(4, int(abs(sweep) / (math.pi / 24)))
    return [
        (ox + radius * math.cos(first + sweep * i / steps), oy + radius * math.sin(first + sweep * i / steps))
        for i in range(steps + 1)
    ]


def _outline(root: list) -> Iterator[list[tuple[float, float]]]:
    yield from _edges(root, "gr_")
    for tag in ("footprint", "module"):  # some boards take their edge from a ready-made footprint
        for node in children(root, tag):
            x, y, angle = _numbers(child(node, "at"), 3)
            for line in _edges(node, "fp_"):
                yield [_place(x, y, angle, px, py) for px, py in line]


def _edges(owner: list, prefix: str) -> Iterator[list[tuple[float, float]]]:
    for shape in owner:
        if not isinstance(shape, list) or not shape or value(shape, "layer") != "Edge.Cuts":
            continue
        start, end = _numbers(child(shape, "start"), 2), _numbers(child(shape, "end"), 2)
        if not isinstance(shape[0], str) or not shape[0].startswith(prefix):
            continue
        match shape[0].removeprefix(prefix):
            case "line":
                yield [tuple(start), tuple(end)]
            case "rect":
                (x1, y1), (x2, y2) = start, end
                yield [(x1, y1), (x2, y1), (x2, y2), (x1, y2), (x1, y1)]
            case "arc":
                yield _arc_points(start, _numbers(child(shape, "mid"), 2), end)
            case "circle":
                cx, cy = _numbers(child(shape, "center"), 2)
                r = math.hypot(end[0] - cx, end[1] - cy)
                steps = [2 * math.pi * i / 64 for i in range(65)]
                yield [(cx + r * math.cos(t), cy + r * math.sin(t)) for t in steps]
            case "poly":
                points = [tuple(_numbers(p, 2)) for p in children(child(shape, "pts") or [], "xy")]
                if points:
                    yield points + points[:1]


def _text(footprint: list, name: str) -> str:
    for prop in children(footprint, "property"):
        if len(prop) > 2 and prop[1] == name:
            return prop[2]
    for text in children(footprint, "fp_text"):  # KiCad 7 and older
        if len(text) > 2 and text[1] == name.lower():
            return text[2]
    return ""


def _place(fx: float, fy: float, angle: float, x: float, y: float) -> tuple[float, float]:
    """Footprint coordinates to board coordinates. KiCad turns counter-clockwise with y pointing down."""
    t = math.radians(angle)
    return fx + x * math.cos(t) + y * math.sin(t), fy - x * math.sin(t) + y * math.cos(t)


def _part(node: list, names: dict[str, str]) -> Part | None:
    if "dnp" in (child(node, "attr") or []):
        return None  # "do not populate": the pads are there but the part is not
    ref = _text(node, "Reference")
    fx, fy, angle = _numbers(child(node, "at"), 3)
    pads = []
    for raw in children(node, "pad"):
        if len(raw) < 4 or raw[2] == "np_thru_hole":
            continue
        x, y, pad_angle = _numbers(child(raw, "at"), 3)
        w, h = _numbers(child(raw, "size"), 2)
        px, py = _place(fx, fy, angle, x, y)
        pads.append(Pad(raw[1], _net(raw, names), px, py, w, h, pad_angle, raw[3], _pad_side(raw)))
    if not ref or not pads:
        return None  # mounting holes and logos: nothing to measure
    footprint = node[1].split(":")[-1] if len(node) > 1 and isinstance(node[1], str) else ""
    return Part(
        ref, _text(node, "Value"), footprint, fx, fy, _side(value(node, "layer")),
        tuple(pads), bounds(pads),
    )  # fmt: skip


def parse_board(text: str, board_id: str, name: str = "") -> Board:
    if len(text) > MAX_BYTES:
        raise BoardError("This file is larger than 10 MB. Export a smaller board and try again.")
    try:
        root = parse(text)
    except SexprError as err:
        raise BoardError(f"This file is damaged or is not a KiCad board ({err}).") from err
    if not root or root[0] != "kicad_pcb":
        raise BoardError("This is not a KiCad board. Choose the file that ends in .kicad_pcb.")

    names = {n[1]: n[2] for n in children(root, "net") if len(n) > 2}
    warnings: list[str] = []
    parts: dict[str, Part] = {}
    for tag in ("footprint", "module"):  # "module" was used before KiCad 6
        for node in children(root, tag):
            part = _part(node, names)
            if part is None:
                continue
            if part.ref in parts:
                warnings.append(f"Two parts are both called {part.ref}; only the first is used.")
                continue
            parts[part.ref] = part
    tracks = []
    for seg in children(root, "segment"):
        (x1, y1), (x2, y2) = _numbers(child(seg, "start"), 2), _numbers(child(seg, "end"), 2)
        width_mm = _numbers(child(seg, "width"), 1)[0]
        tracks.append(Track(x1, y1, x2, y2, width_mm, _side(value(seg, "layer")), _net(seg, names)))
    vias = []
    for via in children(root, "via"):
        x, y = _numbers(child(via, "at"), 2)
        vias.append((x, y, _numbers(child(via, "size"), 1)[0]))
    return assemble(board_id, name, parts, [list(line) for line in _outline(root)], tracks, vias, warnings)


def bounds(pads: Iterable[Pad]) -> tuple[float, float, float, float]:
    """The box around a part's pads."""
    xs, ys = [], []
    for pad in pads:
        t = math.radians(pad.angle)
        dx = (abs(pad.w * math.cos(t)) + abs(pad.h * math.sin(t))) / 2
        dy = (abs(pad.w * math.sin(t)) + abs(pad.h * math.cos(t))) / 2
        xs += [pad.x - dx, pad.x + dx]
        ys += [pad.y - dy, pad.y + dy]
    return min(xs), min(ys), max(xs), max(ys)


def assemble(
    board_id: str, name: str, parts: dict[str, Part], lines: list[list[tuple[float, float]]],
    tracks: list[Track], vias: list[tuple[float, float, float]], warnings: list[str],
) -> Board:  # fmt: skip
    """The last steps for every file format: move the corner to 0, 0 and list what each net joins. Y points down."""
    if not parts:
        raise BoardError("This board has no parts with pads, so there is nothing to test.")
    xs = [x for line in lines for x, _ in line] or [x for p in parts.values() for x in p.bbox[::2]]
    ys = [y for line in lines for _, y in line] or [y for p in parts.values() for y in p.bbox[1::2]]
    if not lines:
        warnings.append("This board has no outline; its edges are estimated from the parts.")
    ox, oy, width, height = min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)

    def moved(part: Part) -> Part:
        pads = tuple(replace(p, x=p.x - ox, y=p.y - oy) for p in part.pads)
        x1, y1, x2, y2 = part.bbox
        return replace(part, x=part.x - ox, y=part.y - oy, pads=pads, bbox=(x1 - ox, y1 - oy, x2 - ox, y2 - oy))

    numbers = [*xs, *ys, *(v for via in vias for v in via)]
    numbers += [v for t in tracks for v in (t.x1, t.y1, t.x2, t.y2, t.width)]
    for part in parts.values():
        numbers += [part.x, part.y, *part.bbox, *(v for p in part.pads for v in (p.x, p.y, p.w, p.h, p.angle))]
    if not all(abs(v) < FARTHEST for v in numbers):  # also false for a number that is not one
        raise BoardError("A position or a size in this file is not a real number, so the board cannot be drawn.")

    parts = {ref: moved(parts[ref]) for ref in sorted(parts)}
    nets: dict[str, dict[tuple[str, str], None]] = {}  # the pins in order, each once
    for part in parts.values():
        for pad in part.pads:
            if pad.net:
                nets.setdefault(pad.net, {})[(part.ref, pad.number)] = None
    return Board(
        board_id, name or board_id, parts, {k: tuple(v) for k, v in nets.items()},
        tuple(tuple((x - ox, y - oy) for x, y in line) for line in lines),
        tuple(replace(t, x1=t.x1 - ox, y1=t.y1 - oy, x2=t.x2 - ox, y2=t.y2 - oy) for t in tracks),
        tuple((x - ox, y - oy, size) for x, y, size in vias), width, height, tuple(warnings),
    )  # fmt: skip


def load_board(path: str | Path, board_id: str = "", name: str = "") -> Board:
    path = Path(path)
    if path.stat().st_size > MAX_BYTES:
        raise BoardError("This file is larger than 10 MB. Export a smaller board and try again.")
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as err:
        raise BoardError("This file is not text, so it is not a KiCad board.") from err
    return parse_board(text, board_id or path.parent.name, name)


def search(board: Board, query: str, limit: int = 8) -> list[Hit]:
    """Parts by reference or value, and nets by name. Exact matches come first."""
    q = query.strip().lower()
    if not q:
        return []

    def score(text: str, base: int) -> int:
        t = text.lower()
        rank = 3 if t.strip("/") == q.strip("/") else 2 if t.startswith(q) else 1 if q in t else 0
        return rank * 10 + base if rank else 0

    hits = []
    for part in board.parts.values():
        best = max(score(part.ref, 3), score(part.value, 1))
        if best:
            hits.append(Hit("part", part.ref, f"{part.ref} · {part.value}", best))
    for net, pins in board.nets.items():
        if best := score(net, 2):
            hits.append(Hit("net", net, f"{net} · {len(pins)} pads", best))
    return sorted(hits, key=lambda h: (-h.score, h.id))[:limit]
