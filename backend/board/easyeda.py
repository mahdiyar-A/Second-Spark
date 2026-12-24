"""EasyEDA Standard boards: a JSON file whose shapes are strings of fields split by ~. One unit is 10 mil."""

from __future__ import annotations

import json
import math
import re

from .formats import by_shape, edge_around, number
from .parse import Board, BoardError, Pad, Part, Track, assemble, bounds

UNIT = 0.254
SIDES = {"1": "front", "2": "back", "11": "both"}
SHAPES = {"ELLIPSE": "circle", "RECT": "rect", "OVAL": "oval", "POLYGON": "rect"}
EDGE = "10"


def parse_easyeda(text: str, board_id: str, name: str = "") -> Board:
    try:
        sent = json.loads(text)
    except (ValueError, RecursionError) as err:
        raise BoardError("This EasyEDA file is damaged. Export it again.") from err
    if isinstance(sent.get("dataStr"), dict):
        sent = sent["dataStr"]
    head, shapes = sent.get("head"), sent.get("shape")
    kind = str(head.get("docType", "")) if isinstance(head, dict) else str(head or "").split("~")[0]
    if not isinstance(shapes, list):
        raise BoardError(
            "This is not an EasyEDA Standard board. In EasyEDA Pro, export the board as IPC-D-356 instead."
        )
    if kind != "3":
        raise BoardError("This EasyEDA file is not a board. Open the PCB, not the schematic, then choose File, Export, "
                         "EasyEDA.")  # fmt: skip
    parts, lines, tracks, vias, warnings = {}, [], [], [], []
    curved = 0
    for shape in shapes:
        field = str(shape).split("#@$")[0].split("~")
        match field[0]:
            case "LIB":
                part = _part(str(shape))
                if part and part.ref in parts:
                    warnings.append(f"Two parts are both called {part.ref}; only the first is used.")
                elif part:
                    parts[part.ref] = part
            case "TRACK":
                points = _points(field[4])
                if field[2] == EDGE:
                    lines.append(points)
                elif field[2] in ("1", "2"):
                    tracks += [Track(*a, *b, number(field[1]) * UNIT, SIDES[field[2]], field[3] or None)
                               for a, b in zip(points, points[1:], strict=False)]  # fmt: skip
            case "ARC" if field[2] == EDGE:
                start, _, bend = field[4].partition("A")
                first, last = (re.findall(r"[\d.\-]+", s) for s in (start, bend))
                if start.lstrip().startswith("M") and len(first) == 2 and len(last) > 3:
                    lines.append([tuple(float(v) * UNIT for v in ends) for ends in (first, last[-2:])])
                    curved += 1
            case "CIRCLE" if field[5] == EDGE:
                x, y, r = (number(v) * UNIT for v in field[1:4])
                lines.append(
                    [(x + r * math.cos(t * math.pi / 24), y + r * math.sin(t * math.pi / 24)) for t in range(49)]
                )
            case "RECT" if field[5] == EDGE:
                x, y, w, h = (number(v) * UNIT for v in field[1:5])
                lines.append([(x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y)])
            case "VIA":
                vias.append((number(field[1]) * UNIT, number(field[2]) * UNIT, number(field[3]) * UNIT))
    if curved:
        warnings.append("Rounded corners of the board are drawn straight.")
    if nameless := sum(not p.value for p in parts.values()):
        warnings.append(f"{nameless} parts have no value in this file. Look at what is printed on them.")
    if parts and not lines:
        lines.append(edge_around(parts, warnings))
    return assemble(board_id, name, parts, lines, tracks, vias, warnings)


def _points(text: str) -> list[tuple[float, float]]:
    values = [float(v) * UNIT for v in text.split()]
    return list(zip(values[::2], values[1::2], strict=False))


def _part(text: str) -> Part | None:
    head, *inside = text.split("#@$")
    field = head.split("~")
    about = field[3].split("`")
    about = dict(zip(about[::2], about[1::2], strict=False))
    ref = value = ""
    pads = []
    for shape in inside:
        f = shape.split("~")
        if f[0] == "TEXT" and f[1] == "P":
            ref = f[10].strip()
        elif f[0] == "TEXT" and f[1] == "N":
            value = f[10].strip()
        elif f[0] == "PAD" and f[6] in SIDES:
            x, y, w, h = (number(v) * UNIT for v in f[2:6])
            turn = -number(f[11]) if len(f) > 11 else 0.0
            pads.append(
                Pad(f[8].strip(), f[7].strip() or None, x, y, w, h, turn, SHAPES.get(f[1], "rect"), SIDES[f[6]])
            )
    if not ref or not pads:
        return None
    return Part(ref, value or about.get("value", ""), about.get("package", ""), number(field[1]) * UNIT,
                number(field[2]) * UNIT, by_shape(pads), tuple(pads), bounds(pads))  # fmt: skip
