"""A board drawn from what a person can see on it: a plug, a fuse, regulators, chips and lights, in a tidy row each."""

from __future__ import annotations

import re
from dataclasses import dataclass, replace

from .graph import kind_of
from .parse import Board, BoardError, Pad, Part, Track, assemble, bounds

STEP = 13.0  # from one voltage line to the next


@dataclass(frozen=True)
class Maker:
    """A regulator: what is printed on it, and what goes in and comes out."""

    marking: str
    into: float
    out: float


@dataclass(frozen=True)
class User:
    """A chip or a light, and the line that feeds it: 0 is the input, 1 the first regulator."""

    name: str
    line: int


@dataclass(frozen=True)
class Seen:
    name: str
    plug: str
    volts: float
    fuse: bool
    makers: tuple[Maker, ...]
    chips: tuple[User, ...]
    lights: tuple[User, ...]


@dataclass(frozen=True)
class Drawn:
    board: Board
    feeds: tuple[tuple[str, str, str, float], ...]  # ref, line in, line out, volts
    labels: dict[str, str]
    jobs: dict[str, str]


class _Pen:
    def __init__(self):
        self.parts: dict[str, Part] = {}
        self.tracks: list[Track] = []
        self.count: dict[str, int] = {}

    def part(
        self, letter: str, value: str, shape: str, kind: str, *pads: tuple[str, str | None, float, float, float, float]
    ) -> str:
        self.count[letter] = self.count.get(letter, 0) + 1
        ref = f"{letter}{self.count[letter]}"
        made = tuple(Pad(n, net, x, y, w, h, 0.0, "rect", "front") for n, net, x, y, w, h in pads)
        x1, y1, x2, y2 = box = bounds(made)
        self.parts[ref] = Part(ref, value, shape, (x1 + x2) / 2, (y1 + y2) / 2, "front", made, box)
        board = Board("", "", self.parts, {}, (), (), (), 0, 0)
        if kind_of(board, ref) != kind:  # a chip called L298 is still a chip
            self.parts[ref] = replace(self.parts[ref], value=f"{value} chip")
            if kind_of(board, ref) != kind:
                raise BoardError(f"{value} looks like a voltage regulator. Add it as one, with its volts in and out.")
        return ref

    def wire(self, net: str, *points: tuple[float, float], side: str = "front") -> None:
        self.tracks += [Track(*a, *b, 0.9, side, net) for a, b in zip(points, points[1:], strict=False)]


def draw(seen: Seen) -> Drawn:
    pen, volts = _Pen(), [seen.volts, *(m.out for m in seen.makers)]
    entry = "INPUT"
    fed = "INPUT_AFTER_FUSE" if seen.fuse else entry
    nets = [fed, *(f"LINE_{i}_{m.out:g}V" for i, m in enumerate(seen.makers, 1))]
    labels = {entry: f"{seen.volts:g} V input"}
    if seen.fuse:
        labels[fed] = f"{seen.volts:g} V after the fuse"
    jobs: dict[str, str] = {}
    source: list[int] = []
    for i, m in enumerate(seen.makers, 1):
        if m.out >= m.into:
            raise BoardError(f"{m.marking} gives out as much as it takes in, or more. The bench can only work with "
                             "regulators that lower the voltage.")  # fmt: skip
        near = [k for k in range(i) if abs(volts[k] - m.into) <= max(0.3, m.into * 0.08)]
        if not near:
            raise BoardError(f"{m.marking} takes in {m.into:g} V, but no line above it carries that. Check its volts "
                             "in, or list the regulator that feeds it first.")  # fmt: skip
        source.append(near[0])
        same = sum(abs(q.out - m.out) < 0.01 for q in seen.makers) > 1
        labels[nets[i]] = f"{m.out:g} V line" + (f" from {m.marking}" if same else "")

    usb = "USB_" if re.search("usb", seen.plug, re.I) else "TerminalBlock_"
    plug = pen.part("J", seen.plug or "Power input", usb + "seen", "connector",
                    ("1", entry, 3.5, -5.5, 2.6, 2.6), ("2", "GND", 3.5, 0.5, 2.6, 2.6))  # fmt: skip
    trunk = 14.0
    if seen.fuse:
        fuse = pen.part(
            "F", "Fuse", "Fuse_seen", "fuse", ("1", entry, 8.0, -5.5, 1.4, 2.2), ("2", fed, 11.0, -5.5, 1.4, 2.2)
        )
        pen.wire(entry, (3.5, -5.5), (8.0, -5.5))
        pen.wire(fed, (11.0, -5.5), (trunk, -5.5))
        jobs[fuse] = "The fuse you saw. It cuts the power on overload."
    else:
        pen.wire(entry, (3.5, -5.5), (trunk, -5.5))

    feeds, right = [], 30.0
    for i, net in enumerate(nets):
        top = i * STEP - 5.5  # the height of this line's wire
        x = trunk + 3.0
        if i:
            m, into = seen.makers[i - 1], nets[source[i - 1]]
            if source[i - 1]:
                x0, y0 = trunk + 1.4 * i, source[i - 1] * STEP - 5.5
                pen.wire(into, (trunk + 17, y0), (x0, y0), (x0, top), (x + 1, top), side="back")
            else:
                pen.wire(into, (trunk, -5.5), (trunk, top), (x + 1, top))
            c = _cap(pen, into, x + 1, top)
            jobs[c] = f"Steadies what goes into {m.marking}. Nearly every regulator has one; the value is assumed."
            pen.wire(into, (x + 1, top), (x + 5, top))
            ref = pen.part("U", m.marking, "SOT-223_LDO", "regulator", ("1", "GND", x + 7.3, top + 4.6, 1.4, 1.8),
                           ("3", into, x + 5, top, 1.4, 1.8), ("2", net, x + 9.6, top, 1.4, 1.8))  # fmt: skip
            feeds.append((ref, into, net, m.out))
            pen.wire(net, (x + 9.6, top), (x + 13, top))
            x += 13
        c = _cap(pen, net, x, top)
        jobs[c] = f"Keeps the {labels[net]} steady. Drawn in because nearly every board has one; the value is assumed."
        start = trunk if not i else x
        for chip in (c for c in seen.chips if c.line == i):
            x += 7.5
            pads = [(str(k + 1), net if k == 0 else None, x + (k - 1.5) * 1.27, top, 0.7, 1.7) for k in range(4)]
            pads += [
                (str(8 - k), "GND" if k == 3 else None, x + (k - 1.5) * 1.27, top + 5.2, 0.7, 1.7) for k in range(4)
            ]
            ref = pen.part("U", chip.name, "Seen_chip", "chip", *pads)
            jobs[ref] = f"{chip.name}, fed by the {labels[net]}."
        for light in (q for q in seen.lights if q.line == i):
            if volts[i] < 2.5:
                raise BoardError(
                    f"A light needs more than the {volts[i]:g} V of that line. Choose another line for it."
                )
            x += 7
            mid = f"LIGHT_{pen.count.get('D', 0) + 1}"
            ohms = "1k" if volts[i] <= 6 else "4.7k" if volts[i] <= 15 else "10k"
            r = pen.part(
                "R", ohms, "R_seen", "resistor", ("1", net, x, top, 1.3, 1.1), ("2", mid, x, top + 2.1, 1.3, 1.1)
            )
            pen.wire(mid, (x, top + 2.1), (x, top + 4.2))
            d = pen.part("D", light.name or "LED", "LED_seen", "led", ("1", "GND", x, top + 6.4, 1.3, 1.1),
                         ("2", mid, x, top + 4.2, 1.3, 1.1))  # fmt: skip
            labels[mid] = f"between {r} and the light {d}"
            jobs[r] = (
                f"Holds back the current for the light {d}. Its value is assumed, so correct it if you can read it."
            )
            jobs[d] = f"{light.name or 'A light'}, fed by the {labels[net]}."
        pen.wire(net, (start, top), (x, top))
        right = max(right, x + 5)
    jobs[plug] = "The way in for power."
    bottom = (len(nets) - 1) * STEP + 5
    edge = [(0, -11.5), (right, -11.5), (right, bottom), (0, bottom), (0, -11.5)]
    board = assemble("own", seen.name, pen.parts, [edge], pen.tracks, [], [])
    return Drawn(board, tuple(feeds), labels, jobs)


def _cap(pen: _Pen, net: str, x: float, y: float) -> str:
    return pen.part("C", "10uF", "C_seen", "capacitor", ("1", net, x, y, 1.4, 1.3), ("2", "GND", x, y + 2.6, 1.4, 1.3))
