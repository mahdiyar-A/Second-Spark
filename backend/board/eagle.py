"""Read an Autodesk Eagle board into the shared board model."""

from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET
from itertools import pairwise

from backend.board.parse import MAX_BYTES, Board, BoardError, Pad, Part, Track

SHAPES = {"round": "circle", "square": "rect", "octagon": "circle", "long": "oval", "offset": "oval"}
# The rest of the app tells parts apart by KiCad's package names. Eagle's say less, so the letters of the part help.
KINDS = (
    (re.compile(r"^LED\d", re.I), "LED_"),
    (re.compile(r"^R\d", re.I), "R_"),
    (re.compile(r"^C\d", re.I), "C_"),
    (re.compile(r"^D\d", re.I), "D_"),
    (re.compile(r"^(SW|S)\d", re.I), "SW_"),
    (re.compile(r"^(J|JP|P|CN|CON|SV|USB)\d", re.I), "Conn_"),
)


def is_eagle(text: str) -> bool:
    """Check the start of a file for an Eagle root element."""
    return bool(re.match(r"\ufeff?\s*(?:(?:<\?.*?\?>|<!--.*?-->|<!DOCTYPE[^>]*>)\s*)*<eagle[\s/>]", text[:4096], re.S))


def _number(node: ET.Element, key: str, default: float | None = None) -> float:
    raw = node.get(key)
    if raw is None and default is not None:
        return default
    try:
        result = float(raw)  # type: ignore[arg-type]
    except (TypeError, ValueError) as err:
        raise BoardError("The Eagle board contains a coordinate that is not a number.") from err
    if not math.isfinite(result):
        raise BoardError("The Eagle board contains a coordinate that is not a number.")
    return result


def _rot(value: str | None) -> tuple[float, bool]:
    if not value:
        return 0.0, False
    match = re.fullmatch(r"S?M?R?([+-]?(?:\d+(?:\.\d*)?|\.\d+))", value)
    if not match:
        raise BoardError("The Eagle board contains a rotation that is not a number.")
    try:
        angle = float(match.group(1))
    except ValueError as err:
        raise BoardError("The Eagle board contains a rotation that is not a number.") from err
    if not math.isfinite(angle):
        raise BoardError("The Eagle board contains a rotation that is not a number.")
    return angle, "M" in value


def _place(ex: float, ey: float, angle: float, mirror: bool, x: float, y: float) -> tuple[float, float]:
    t = math.radians(angle)
    px, py = x * math.cos(t) - y * math.sin(t), x * math.sin(t) + y * math.cos(t)
    return ex - px if mirror else ex + px, ey + py


def _arc(x1: float, y1: float, x2: float, y2: float, sweep: float) -> list[tuple[float, float]]:
    if abs(sweep) < 1e-9 or math.hypot(x2 - x1, y2 - y1) < 1e-9:
        return [(x1, y1), (x2, y2)]
    chord = math.hypot(x2 - x1, y2 - y1)
    half = math.radians(sweep) / 2
    radius = chord / (2 * math.sin(abs(half)))
    midx, midy = (x1 + x2) / 2, (y1 + y2) / 2
    sign = 1 if sweep > 0 else -1
    ox = midx - sign * (y2 - y1) / chord * radius * math.cos(half)
    oy = midy + sign * (x2 - x1) / chord * radius * math.cos(half)
    start = math.atan2(y1 - oy, x1 - ox)
    steps = max(4, int(abs(sweep) / 7.5))
    return [(ox + radius * math.cos(start + math.radians(sweep) * i / steps),
             oy + radius * math.sin(start + math.radians(sweep) * i / steps)) for i in range(steps + 1)]


def _footprint(ref: str, package: str) -> str:
    if re.match(r"\d+X\d+", package, re.I):  # 1X06: a pin header
        return f"PinHeader_{package}"
    kind = next((start for pattern, start in KINDS if pattern.match(ref)), "")
    if kind == "D_" and "led" in package.lower():
        kind = "LED_"
    if kind == "R_":  # KiCad's resistors go on with their size: R_0603
        return kind + (package[m.start() :] if (m := re.search(r"\d", package)) else f"0_{package}")
    return kind + package


def _diameter(drill: float, diameter: float) -> float:
    if diameter > 0:
        return diameter
    return drill + 2 * min(0.5, max(0.25, drill * 0.25))


def parse_eagle(text: str, board_id: str, name: str = "") -> Board:
    if len(text) > MAX_BYTES:
        raise BoardError("This file is larger than 10 MB. Export a smaller board and try again.")
    if "<!ENTITY" in text.upper():
        raise BoardError("This Eagle file uses entities that cannot be read. Export the board without entities.")
    try:
        root = ET.fromstring(text.removeprefix("\ufeff"))
    except ET.ParseError as err:
        raise BoardError(f"This file is damaged or is not an Eagle board ({err}).") from err
    if root.tag != "eagle":
        raise BoardError("This is not an Eagle board. Choose the file that ends in .brd.")
    drawing = root.find("drawing")
    board = drawing.find("board") if drawing is not None else None
    if board is None:
        raise BoardError("This Eagle file has no board. Choose the .brd file, not a schematic or library.")

    packages: dict[tuple[str, str, str], ET.Element] = {}  # two libraries can share a name and differ by urn
    for lib in board.findall("libraries/library"):
        for package in lib.findall("packages/package"):
            packages[(lib.get("name", ""), lib.get("urn", ""), package.get("name", ""))] = package

    def package_of(element: ET.Element) -> ET.Element | None:
        library, package = element.get("library", ""), element.get("package", "")
        exact = packages.get((library, element.get("library_urn", ""), package))
        return exact if exact is not None else packages.get((library, "", package))

    net_of: dict[tuple[str, str], str] = {}
    for signal in board.findall("signals/signal"):
        for contact in signal.findall("contactref"):
            net_of[(contact.get("element", ""), contact.get("pad", ""))] = signal.get("name", "")
    warnings: list[str] = []
    parts: dict[str, Part] = {}
    placed: list[tuple[ET.Element, ET.Element]] = []
    for element in board.findall("elements/element"):
        ref = element.get("name", "")
        if element.get("populate", "yes").lower() == "no":
            continue
        package = package_of(element)
        if package is None:
            continue
        placed.append((package, element))
        ex, ey = _number(element, "x"), _number(element, "y")
        angle, mirror = _rot(element.get("rot"))
        pads = []
        for node in list(package.findall("smd")) + list(package.findall("pad")):
            x, y = _number(node, "x"), _number(node, "y")
            px, py = _place(ex, ey, angle, mirror, x, y)
            pa, _ = _rot(node.get("rot"))
            pad_angle = (-(angle + pa) if mirror else angle + pa) % 360
            if node.tag == "smd":
                w, h = _number(node, "dx"), _number(node, "dy")
                side = "back" if (node.get("layer") == "16") != mirror else "front"
                shape = "roundrect" if _number(node, "roundness", 0) > 0 else "rect"
            else:
                drill = _number(node, "drill")
                w = h = _diameter(drill, _number(node, "diameter", 0))
                shape = SHAPES.get(node.get("shape", "round"), "circle")
                if shape == "oval":
                    w *= 2
                side = "both"
            number = node.get("name", "")
            pads.append(Pad(number, net_of.get((ref, number)) or None, px, -py, w, h, pad_angle, shape, side))
        if not ref or not pads:
            continue
        if ref in parts:
            warnings.append(f"Two parts are both called {ref}; only the first is used.")
            continue
        xs, ys = [], []
        for pad in pads:
            t = math.radians(pad.angle)
            dx = (abs(pad.w * math.cos(t)) + abs(pad.h * math.sin(t))) / 2
            dy = (abs(pad.w * math.sin(t)) + abs(pad.h * math.cos(t))) / 2
            xs.extend((pad.x - dx, pad.x + dx))
            ys.extend((pad.y - dy, pad.y + dy))
        parts[ref] = Part(ref, element.get("value", ""), _footprint(ref, element.get("package", "")), ex, -ey,
                          "back" if mirror else "front", tuple(pads), (min(xs), min(ys), max(xs), max(ys)))
    if not parts:
        raise BoardError("This board has no parts with pads, so there is nothing to test.")

    plain = board.find("plain")
    outline: list[list[tuple[float, float]]] = []
    def add_geometry(owner: ET.Element, element: ET.Element | None = None) -> None:
        ea, em = _rot(element.get("rot") if element is not None else None)
        ex = _number(element, "x", 0) if element is not None else 0
        ey = _number(element, "y", 0) if element is not None else 0
        for wire in owner.findall("wire"):
            if wire.get("layer") != "20":
                continue
            a = (_number(wire, "x1"), _number(wire, "y1"))
            b = (_number(wire, "x2"), _number(wire, "y2"))
            pts = _arc(*a, *b, _number(wire, "curve", 0)) if wire.get("curve") else [a, b]
            outline.append([_place(ex, ey, ea, em, x, y) for x, y in pts])
        for circle in owner.findall("circle"):
            if circle.get("layer") != "20":
                continue
            cx, cy, radius = _number(circle, "x"), _number(circle, "y"), _number(circle, "radius")
            steps = [2 * math.pi * i / 64 for i in range(65)]
            pts = [(cx + radius * math.cos(t), cy + radius * math.sin(t)) for t in steps]
            outline.append([_place(ex, ey, ea, em, x, y) for x, y in pts])
        for rect in owner.findall("rectangle"):
            if rect.get("layer") == "20":
                x1, y1, x2, y2 = (_number(rect, k) for k in ("x1", "y1", "x2", "y2"))
                outline.append([_place(ex, ey, ea, em, x, y) for x, y in ((x1,y1),(x2,y1),(x2,y2),(x1,y2),(x1,y1))])
    if plain is not None:
        add_geometry(plain)
    for package, element in placed:  # some boards take their edge from a ready-made package
        add_geometry(package, element)
    outline = [[(x, -y) for x, y in line] for line in outline]
    xs = [x for line in outline for x, _ in line] or [x for p in parts.values() for x in p.bbox[::2]]
    ys = [y for line in outline for _, y in line] or [y for p in parts.values() for y in p.bbox[1::2]]
    if not outline:
        warnings.append("This board has no outline; its edges are estimated from the parts.")
    ox, oy = min(xs), min(ys)
    width, height = max(xs) - ox, max(ys) - oy
    moved = {}
    for ref, part in sorted(parts.items()):
        pads = tuple(Pad(p.number, p.net, p.x - ox, p.y - oy, p.w, p.h, p.angle, p.shape, p.side) for p in part.pads)
        a, b, c, d = part.bbox
        moved[ref] = Part(part.ref, part.value, part.footprint, part.x - ox, part.y - oy, part.side, pads,
                          (a - ox, b - oy, c - ox, d - oy))
    nets: dict[str, list[tuple[str, str]]] = {}
    for part in moved.values():
        for pad in part.pads:
            if pad.net and (part.ref, pad.number) not in nets.setdefault(pad.net, []):
                nets[pad.net].append((part.ref, pad.number))
    tracks: list[Track] = []
    vias = []
    for signal in board.findall("signals/signal"):
        net = signal.get("name") or None
        for wire in signal.findall("wire"):
            layer = _number(wire, "layer", 0)
            if not 1 <= layer <= 16:
                continue
            x1, y1, x2, y2 = (_number(wire, k) for k in ("x1", "y1", "x2", "y2"))
            side = "front" if layer == 1 else "back" if layer == 16 else "inner"
            points = _arc(x1, y1, x2, y2, _number(wire, "curve", 0)) if wire.get("curve") else [(x1, y1), (x2, y2)]
            trace = _number(wire, "width")
            for (ax, ay), (bx, by) in pairwise(points):
                tracks.append(Track(ax - ox, -ay - oy, bx - ox, -by - oy, trace, side, net))
        for via in signal.findall("via"):
            x, y, drill = _number(via, "x"), _number(via, "y"), _number(via, "drill")
            vias.append((x - ox, -y - oy, _diameter(drill, _number(via, "diameter", 0))))
    return Board(board_id, name or board_id, moved, {k: tuple(v) for k, v in nets.items()},
                 tuple(tuple((x - ox, y - oy) for x, y in line) for line in outline), tuple(tracks), tuple(vias),
                 width, height, tuple(warnings))
