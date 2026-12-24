"""Read an Eagle board (version 6 or later, which is XML) into the same shape as a KiCad board."""

from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET
from collections import defaultdict
from dataclasses import replace

from backend.board.parse import MAX_BYTES, Board, BoardError, Pad, Part, Track, assemble, bounds

MAX_ELEMENTS = 400_000
_DOCTYPE = re.compile(r"<!DOCTYPE[^>\[]*>")
_ROT = re.compile(r"^S?(M?)R?(-?\d+(?:\.\d+)?)$")
_SKIP = re.compile(r"fiducial|^FID|stand-?off|mounting|logo|osh|creative_?commons", re.I)
_JUMPER = re.compile(r"solder_?jumper|^SJ|jumper|^SMT-JUMPER|^PAD-JUMPER", re.I)
_CLOSED = re.compile(r"(?<!NO_)NC(_|$)|closed|(?<!NO_)TRACE(?!.*NO)", re.I)
_EMPTY = re.compile(r"^(DNP|DNI|NOPOP|NO ?POP|NF|DNF|DO NOT POPULATE)\b", re.I)
_SHAPES = {"square": "rect", "long": "oval", "offset": "oval"}


def _number(node: ET.Element, name: str, other: float = 0.0) -> float:
    raw = node.get(name)
    if raw is None:
        return other
    try:
        found = float(raw)
    except ValueError as err:
        raise BoardError("The board file contains a coordinate that is not a number.") from err
    if not math.isfinite(found):
        raise BoardError("The board file contains a coordinate that is not a number.")
    return found


def _turn(node: ET.Element) -> tuple[bool, float]:
    """R90, MR90 or SR0 as (mirrored, degrees counter-clockwise)."""
    m = _ROT.match(node.get("rot", "R0"))
    return (bool(m[1]), float(m[2])) if m else (False, 0.0)


class _Spot:
    """Where a package sits. Eagle turns counter-clockwise with y pointing up; M flips the turned part to the back."""

    def __init__(self, element: ET.Element):
        self.x, self.y = _number(element, "x"), _number(element, "y")
        self.flipped, angle = _turn(element)
        self.angle = -angle if self.flipped else angle
        t = math.radians(self.angle)
        self.cos, self.sin = math.cos(t), math.sin(t)

    def __call__(self, x: float, y: float) -> tuple[float, float]:
        x = -x if self.flipped else x
        return self.x + x * self.cos - y * self.sin, self.y + x * self.sin + y * self.cos


def _arc(x1: float, y1: float, x2: float, y2: float, degrees: float) -> list[tuple[float, float]]:
    """The points of a wire. `degrees` is how far it bends, counter-clockwise with y pointing up."""
    sweep, chord = math.radians(degrees), math.hypot(x2 - x1, y2 - y1)
    if abs(degrees) < 0.1 or abs(degrees) >= 360 or chord < 1e-6:
        return [(x1, y1), (x2, y2)]
    away = 1 / (2 * math.tan(sweep / 2))
    cx, cy = (x1 + x2) / 2 - (y2 - y1) * away, (y1 + y2) / 2 + (x2 - x1) * away
    first, radius = math.atan2(y1 - cy, x1 - cx), math.hypot(x1 - cx, y1 - cy)
    steps = max(4, int(abs(sweep) / (math.pi / 24)))
    turns = [first + sweep * i / steps for i in range(steps + 1)]
    return [(cx + radius * math.cos(t), cy + radius * math.sin(t)) for t in turns]


def _wire(node: ET.Element) -> list[tuple[float, float]]:
    ends = [_number(node, k) for k in ("x1", "y1", "x2", "y2")]
    return _arc(*ends, _number(node, "curve"))


def _edges(owner: ET.Element | None) -> list[list[tuple[float, float]]]:
    lines = []
    for node in owner if owner is not None else ():
        if node.get("layer") != "20":
            continue
        if node.tag == "wire":
            lines.append(_wire(node))
        elif node.tag == "circle":
            x, y, r = (_number(node, k) for k in ("x", "y", "radius"))
            turns = [2 * math.pi * i / 64 for i in range(65)]
            lines.append([(x + r * math.cos(t), y + r * math.sin(t)) for t in turns])
    return lines


def _pads(package: ET.Element, spot: _Spot, nets: dict[str, str]) -> list[Pad]:
    found = []
    for node in package:
        if node.tag not in ("smd", "pad"):
            continue
        number, (_, own) = node.get("name", ""), _turn(node)
        x, y = spot(_number(node, "x"), _number(node, "y"))
        angle = spot.angle + (-own if spot.flipped else own)
        if node.tag == "smd":
            w, h = _number(node, "dx"), _number(node, "dy")
            shape = "roundrect" if _number(node, "roundness") else "rect"
            side = "back" if (node.get("layer") == "16") != spot.flipped else "front"
        else:
            drill = _number(node, "drill")
            w = h = _number(node, "diameter") or drill + 2 * min(max(drill * 0.25, 0.254), 0.508)
            shape, side = _SHAPES.get(node.get("shape", ""), "circle"), "both"
            w = w * 2 if shape == "oval" else w
        found.append(Pad(number, nets.get(number), x, -y, w, h, angle % 360, shape, side))
    return found


def _part(element: ET.Element, package: ET.Element, nets: dict[str, str]) -> Part | None:
    ref, name = element.get("name", ""), package.get("name", "")
    value = element.get("value", "").strip()
    if not ref or element.get("populate") == "no" or _EMPTY.match(value) or _SKIP.search(f"{name}"):
        return None
    if not value:
        kept = {a.get("name", "").upper(): a.get("value", "") for a in element.iter("attribute")}
        value = kept.get("VALUE", "")
    spot = _Spot(element)
    pads = _pads(package, spot, nets)
    if not any(p.net for p in pads):
        return None
    if _JUMPER.search(name) and all(p.side != "both" for p in pads):
        ends = {p.net for p in pads if p.net}
        if len(pads) != 2 or len(ends) != 2 or not _CLOSED.search(name):
            return None  # an open solder jumper is only bare copper
        value = "0R"  # drawn closed: a thin track joins the two pads
        name = f"NC_TRACE_{name}"
    return Part(ref, value, name, spot.x, -spot.y, "back" if spot.flipped else "front", tuple(pads), bounds(pads))


_GROUND = re.compile(r"^[ADP]?GND\d*$|^VSS$|^0V$", re.I)
_SUPPLY = re.compile(r"^\+?\d(\.\d|V\d)?V?$|VCC|VDD|VBUS|VUSB|VIN|^\+?(3\.3|3V3|5)V?$|^V\+$|VBAT|VRAW|^RAW$", re.I)
_SOURCE = re.compile(r"VBUS|VUSB|USB_?V|^VIN|^RAW$|BAT", re.I)


def _polar(parts: dict[str, Part]) -> dict[str, Part]:
    """Give diodes and lights with pads called 1 and 2 a known direction, where the lines around them show it."""
    joins: dict[str, set[str]] = defaultdict(set)
    for part in parts.values():
        nets = {p.net for p in part.pads if p.net}
        if len(nets) == 2 and re.match(r"R\d|JP", part.ref):
            for net in nets:
                joins[net] |= nets - {net}

    def pull(net: str) -> int:
        """-1 near ground, +1 near a supply, looking through one resistor."""
        near = {net} | joins[net]
        low, high = any(_GROUND.search(n) for n in near), any(_SUPPLY.search(n) for n in near)
        return high - low

    done = dict(parts)
    for ref, part in parts.items():
        light = bool(re.search(r"LED", f"{part.footprint} {ref} {part.value}", re.I))
        if [p.number for p in part.pads] not in (["1", "2"], ["2", "1"]):
            continue
        if not light and not re.match(r"D\d+$", ref):
            continue
        one, two = part.pads
        if not one.net or not two.net or one.net == two.net:
            continue
        if light:
            first, second = pull(one.net), pull(two.net)
        else:  # a diode to ground guards a line; one in the supply lets power in
            first, second = (2 * bool(_GROUND.search(n)) + bool(_SOURCE.search(n)) for n in (one.net, two.net))
        if first != second:
            names = ("A", "K") if first > second else ("K", "A")
            pads = tuple(replace(p, number=n) for p, n in zip(part.pads, names, strict=True))
            done[ref] = replace(part, pads=pads)
    return done


def _read(text: str) -> ET.Element:
    if len(text) > MAX_BYTES:
        raise BoardError("This file is larger than 10 MB. Export a smaller board and try again.")
    text = text.lstrip("\ufeff \r\n\t")
    if not text.startswith("<"):
        raise BoardError("This Eagle file is in the old format. Open it in Eagle 6 or later, or in KiCad, save it "
                         "again and bring the new file.")  # fmt: skip
    text = _DOCTYPE.sub("", text, count=1)
    if "<!DOCTYPE" in text or "<!ENTITY" in text:
        raise BoardError("This file holds definitions the bench does not open.")
    if text.count("<") > MAX_ELEMENTS:
        raise BoardError("This board is too large for the bench.")
    try:
        root = ET.fromstring(text)
    except (ET.ParseError, ValueError, RecursionError) as err:
        raise BoardError("This file is damaged or is not an Eagle board.") from err
    if root.tag != "eagle":
        raise BoardError("This is not an Eagle board. Choose the file that ends in .brd.")
    board = root.find("drawing/board")
    if board is None:
        raise BoardError("This is an Eagle drawing without a board. Choose the file that ends in .brd.")
    return board


def parse_eagle(text: str, board_id: str, name: str = "") -> Board:
    board = _read(text)
    packages: dict[tuple[str, str], ET.Element] = {}
    for library in board.iterfind("libraries/library"):
        for package in library.iterfind("packages/package"):
            for key in (library.get("urn"), library.get("name")):
                if key is not None:
                    packages.setdefault((key, package.get("name", "")), package)

    joined: dict[str, dict[str, str]] = defaultdict(dict)
    tracks, vias = [], []
    for signal in board.iterfind("signals/signal"):
        net = signal.get("name", "")
        for node in signal:
            if node.tag == "contactref":
                joined[node.get("element", "")][node.get("pad", "")] = net
            elif node.tag == "wire":
                layer = node.get("layer", "")
                if not layer.isdigit() or not 1 <= int(layer) <= 16:
                    continue
                side = {"1": "front", "16": "back"}.get(layer, "inner")
                points, width = _wire(node), _number(node, "width")
                for (x1, y1), (x2, y2) in zip(points, points[1:], strict=False):
                    tracks.append(Track(x1, -y1, x2, -y2, width, side, net))
            elif node.tag == "via":
                drill = _number(node, "drill")
                size = _number(node, "diameter") or drill + 2 * min(max(drill * 0.25, 0.2), 0.508)
                vias.append((_number(node, "x"), -_number(node, "y"), size))

    parts: dict[str, Part] = {}
    warnings: list[str] = []
    lines = _edges(board.find("plain"))
    for element in board.iterfind("elements/element"):
        wanted = element.get("package", "")
        package = packages.get((element.get("library_urn", ""), wanted))
        if package is None:
            package = packages.get((element.get("library", ""), wanted))
        if package is None:
            warnings.append(f"The drawing of {element.get('name', 'a part')} is missing, so it is left out.")
            continue
        spot = _Spot(element)
        lines += [[spot(x, y) for x, y in line] for line in _edges(package)]
        ref = element.get("name", "")
        if ref in parts:
            warnings.append(f"Two parts are both called {ref}; only the first is used.")
            continue
        part = _part(element, package, joined.get(ref, {}))
        if part is not None:
            parts[ref] = part
    flat = [[(x, -y) for x, y in line] for line in lines]
    return assemble(board_id, name, _polar(parts), flat, tracks, vias, warnings)
