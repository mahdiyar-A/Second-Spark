"""IPC-D-356 netlists: the electrical test file nearly every board program can write. Fixed columns, one pad a line."""

from __future__ import annotations

import re

from .formats import by_shape, edge_around, shape_from
from .parse import Board, BoardError, Pad, Part, assemble, bounds

RECORD = re.compile(
    r"(?P<op>[03][0-9]7)(?P<net>.{14})...(?P<ref>.{6})(?P<dash>.)(?P<pin>.{4})(?P<mid>.)(?P<hole>.{6})"
    r"A(?P<side>\d\d)X(?P<x>[+\- ]\d{6})Y(?P<y>[+\- ]\d{6})"
    r"(?:X(?P<w>[\d ]{4}))?(?:Y(?P<h>[\d ]{4}))?(?:R(?P<turn>[\d ]{3}))?"
)  # fmt: skip


def parse_ipc356(text: str, board_id: str, name: str = "") -> Board:
    scale, renamed = 0.00254, {}  # a ten thousandth of an inch, in millimetres
    pads: dict[str, list[Pad]] = {}
    vias, warnings, unread, most_side = [], [], 0, 1
    records = []
    for line in text.splitlines():
        line = line.rstrip().ljust(80)
        if line.startswith("P  UNITS"):
            words = line[8:].split()
            # CUST 0 and CUST 2 count in inches, CUST 1 in thousandths of a millimetre.
            if words[:2] not in (["CUST", "0"], ["CUST", "1"], ["CUST", "2"], ["CUST"]):
                warnings.append("The file does not say its units clearly. Inches are assumed; only the drawing depends "
                                "on it.")  # fmt: skip
            scale = 0.001 if words[:2] == ["CUST", "1"] else 0.00254
        elif alias := re.match(r"P  NNAME(\S{1,5})\s+(\S.*)", line):
            renamed[alias[1]] = alias[2].strip()
        elif line[:3] in ("317", "327", "307", "367"):
            if m := RECORD.match(line):
                records.append(m)
                most_side = max(most_side, int(m["side"]))
            else:
                unread += 1
    seen = set()
    for m in records:
        net, ref, pin = m["net"].strip(), m["ref"].strip(), m["pin"].strip()
        net = None if net in ("", "N/C", "NC") else renamed.get(net, net)
        x, y = int(m["x"].replace(" ", "+")) * scale, -int(m["y"].replace(" ", "+")) * scale
        w = int((m["w"] or "").strip() or 0) * scale or 0.8
        h = int((m["h"] or "").strip() or 0) * scale or w
        if ref == "VIA" or not ref:
            vias.append((x, y, w))
            continue
        if m["op"] == "367" or not pin:
            continue
        side = "both" if m["op"] == "317" and m["side"] == "00" else "back" if int(m["side"]) > 1 else "front"
        here = pads.setdefault(ref, [])
        if (spot := (ref, pin, round(x, 2), round(y, 2))) in seen:
            continue
        seen.add(spot)
        here.append(
            Pad(pin, net, x, y, w, h, -float((m["turn"] or "").strip() or 0), "circle" if h == w else "rect", side)
        )
    if not pads:
        raise BoardError("This netlist names no parts. When you export it, choose IPC-D-356 with component names.")
    parts = {}
    for ref, own in pads.items():
        x1, y1, x2, y2 = box = bounds(own)
        parts[ref] = Part(ref, "", shape_from(ref, len({p.number for p in own})), (x1 + x2) / 2, (y1 + y2) / 2,
                          by_shape(own), tuple(own), box)  # fmt: skip
    warnings.append("An IPC-D-356 file does not hold part values. Resistors have no ohms and chips no names until you "
                    "write them in: open the board, pick a part and press Correct it.")  # fmt: skip
    warnings.append("The copper lines between the pads are not in this file, so the drawing shows only the pads.")
    if any(len(m["ref"].strip()) == 6 for m in records):
        warnings.append("This format cuts part names to six letters, so long names may be shortened.")
    if unread:
        warnings.append(f"{unread} lines of the file could not be read and were left out.")
    return assemble(board_id, name, parts, [edge_around(parts, warnings, vias)], [], vias, warnings)
