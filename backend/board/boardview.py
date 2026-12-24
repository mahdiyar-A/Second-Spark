"""Boardview files from repair benches: the plain text .brd and .bvr forms that OpenBoardView reads."""

from __future__ import annotations

import re

from .formats import by_shape, edge_around, shape_from
from .parse import Board, BoardError, Pad, Part, assemble, bounds

MIL = 0.0254
BLOCKS = {"str_length:": "", "var_data:": "count", "format:": "edge", "parts:": "parts", "pins1:": "parts",
          "pins:": "pins", "pins2:": "pins", "nails:": "nails"}  # fmt: skip


def parse_boardview(text: str, board_id: str, name: str = "") -> Board:
    edge, pads = _bvr(text) if "BVRAW_FORMAT_1" in text[:6000] else _brd(text)
    if not pads:
        raise BoardError("This boardview file lists no pins, so there is nothing to test.")
    parts = {}
    for ref, own in pads.items():
        x1, y1, x2, y2 = box = bounds(own)
        parts[ref] = Part(ref, "", shape_from(ref, len(own)), (x1 + x2) / 2, (y1 + y2) / 2, by_shape(own), tuple(own),
                          box)  # fmt: skip
    warnings = ["A boardview file does not hold part values. Resistors have no ohms and chips no names until you write "
                "them in: open the board, pick a part and press Correct it.",
                "Pad sizes and copper lines are not in this file, so pads are drawn small and equal."]  # fmt: skip
    return assemble(board_id, name, parts, [edge if len(edge) > 2 else edge_around(parts, warnings)], [], [], warnings)


def _pad(number: str, net: str, x: float, y: float, side: str) -> Pad:
    clean = None if net.upper() in ("", "NC", "N/C", "UNCONNECTED") else net
    return Pad(number, clean, x * MIL, -y * MIL, 0.5, 0.5, 0.0, "circle", side)


def _brd(text: str) -> tuple[list, dict[str, list[Pad]]]:
    block, edge, parts, pins, nails = "", [], [], [], {}
    for line in text.splitlines():
        words = line.split()
        if not words:
            continue
        if len(words) == 1 and words[0].lower() in BLOCKS:
            block = BLOCKS[words[0].lower()]
        elif block == "edge":
            edge.append((int(words[0]) * MIL, -int(words[1]) * MIL))
        elif block == "parts":
            kind = int(words[1])
            parts.append((words[0], "back" if kind == 2 or kind >= 8 else "front", int(words[2])))
        elif block == "pins":
            pins.append((int(words[0]), int(words[1]), int(words[2]), int(words[3]), " ".join(words[4:5])))
        elif block == "nails":
            nails[int(words[0])] = " ".join(words[4:5])
    pads: dict[str, list[Pad]] = {}
    for x, y, probe, owner, net in pins:
        if not 1 <= owner <= len(parts):
            raise BoardError("This boardview file is damaged: a pin belongs to a part that is not listed.")
        ref, side, _ = parts[owner - 1]
        own = pads.setdefault(ref, [])
        own.append(_pad(str(len(own) + 1), net or nails.get(probe, ""), x, y, side))
    return edge, pads


def _bvr(text: str) -> tuple[list, dict[str, list[Pad]]]:
    block, skip, edge, pads = "", False, [], {}
    for line in text.splitlines():
        line = line.strip()
        if m := re.fullmatch(r"<<(\w+)>>", line):
            block, skip = m[1].lower(), True  # the line after a heading names the columns
        elif not line:
            continue
        elif skip:
            skip = False
        elif block == "layout":
            x, y = (float(v) for v in re.split(r"[,\s]+", line)[:2])
            edge.append((x * 1000 * MIL, -y * 1000 * MIL))
        elif block == "pin":
            ref, side, _, number, x, y, _, *net = line.split()
            pads.setdefault(ref, []).append(
                _pad(
                    number,
                    net[0] if net else "",
                    float(x) * 1000,
                    float(y) * 1000,
                    "front" if side == "(T)" else "back",
                )
            )
    return edge, pads
