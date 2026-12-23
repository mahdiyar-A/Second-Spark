"""The board as a graph: parts and nets are nodes, pads are the edges between them."""

from __future__ import annotations

import re

from .parse import Board, Pad

_KINDS = (
    ("crystal", re.compile(r"^(Y|X)\d|crystal|xtal", re.I)),
    ("ferrite", re.compile(r"^FB\d", re.I)),
    ("led", re.compile(r"\bLED_", re.I)),
    ("switch", re.compile(r"^SW_|^SW\d", re.I)),
    ("connector", re.compile(r"^(USB|PinHeader|PinSocket|Conn|JST)", re.I)),
    ("regulator", re.compile(r"AMS1117|AP2112|LM7805|LDO|AP7", re.I)),
    ("resistor", re.compile(r"^R_\d", re.I)),
    ("capacitor", re.compile(r"^CP?_\d", re.I)),
)
# Easy places to rest a probe, best first.
_EASY = ("capacitor", "resistor", "led", "ferrite", "switch", "connector", "regulator", "crystal", "chip", "other")


def kind_of(board: Board, ref: str) -> str:
    part = board.parts[ref]
    for kind, pattern in _KINDS:
        if any(pattern.search(text) for text in (part.footprint, part.value, ref)):
            return kind
    return "chip" if len(part.pads) > 4 else "other"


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
