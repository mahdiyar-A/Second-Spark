"""The board as a graph: parts and nets are nodes, pads are the edges between them."""

from __future__ import annotations

import re

from .parse import Board, Pad

_KINDS = (
    ("crystal", re.compile(r"^(Y|X)\d|crystal|xtal", re.I)),
    ("ferrite", re.compile(r"^FB\d|^L_\d|^L\d+$", re.I)),
    ("fuse", re.compile(r"^Fuse|polyfuse|^F\d+$", re.I)),
    ("led", re.compile(r"\bLED(_|\b)", re.I)),
    ("switch", re.compile(r"^SW_|^SW\d", re.I)),
    ("connector", re.compile(r"^(USB|PinHeader|PinSocket|Conn|JST|Arduino_|TerminalBlock|Barrel)", re.I)),
    ("regulator", re.compile(r"AMS1117|LM1117|LD1117|NCP1117|TLV1117|AP2112|LM780|L780|LDO|AP7|XC6206|MCP170|"
                             r"ME6211|MIC52|RT9\d{3}|SPX3819|LP2985|TLV7|HT73|ADP3338", re.I)),
    ("resistor", re.compile(r"^R_\d", re.I)),
    ("capacitor", re.compile(r"^CP?_", re.I)),
)  # fmt: skip
# Easy places to rest a probe, best first.
_EASY = (
    "capacitor",
    "resistor",
    "led",
    "diode",
    "fuse",
    "ferrite",
    "switch",
    "connector",
    "regulator",
    "crystal",
    "chip",
    "other",
)


def kind_of(board: Board, ref: str) -> str:
    part = board.parts[ref]
    for kind, pattern in _KINDS:
        if any(pattern.search(text) for text in (part.footprint, part.value, ref)):
            return kind
    if len({p.number for p in part.pads}) == 2 and re.match(r"D_|D\d+$", part.footprint + part.ref):
        return "diode"
    return "chip" if len(part.pads) > 4 else "other"


def ends_of(board: Board, ref: str) -> tuple[str, str]:
    """The two pads of a simple part, first and second. For diodes and LEDs the first is the cathode."""
    numbers = list(dict.fromkeys(p.number for p in board.parts[ref].pads if p.number))
    for pair in (("1", "2"), ("K", "A"), ("C", "A")):
        if set(pair) <= set(numbers):
            return pair
    return (numbers[0], numbers[1]) if len(numbers) > 1 else (numbers[0], numbers[0])


def role_of(net: str, ground: list[str], power: list[str]) -> str:
    return "ground" if net in ground else "power" if net in power else "signal"


def neighbours(board: Board, ref: str) -> set[str]:
    """Parts that share a net with this one."""
    nets = {p.net for p in board.parts[ref].pads if p.net}
    return {other for net in nets for other, _ in board.nets[net]} - {ref}


def probe_point(board: Board, net: str, near: tuple[float, float] | None = None, skip: str = "") -> tuple[str, Pad]:
    """The easiest pad on a net to touch: a big, uncrowded part, close to `near` if given."""

    def effort(item: tuple[str, str]) -> tuple[float, str]:
        ref, number = item
        pad = board.parts[ref].pad(number)
        score = _EASY.index(kind_of(board, ref)) * 4.0 - min(pad.w * pad.h, 4)
        if near:
            score += ((pad.x - near[0]) ** 2 + (pad.y - near[1]) ** 2) ** 0.5 * 0.5
        return score, ref

    ref, number = min((i for i in board.nets[net] if i[0] != skip), key=effort)
    return ref, board.parts[ref].pad(number)
