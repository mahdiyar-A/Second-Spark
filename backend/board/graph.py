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
# How Eagle libraries (SparkFun, Adafruit) and other makers call things. These drawings say little in the part's own name,
# so the shape of the footprint is asked first and the letter in front of the number only after that.
_SHAPES = (
    ("other", re.compile(r"RESPACK|CAT16|TESTPOINT|TEST[-_]POINT|^PAD\.|^TPB|FIDUCIAL", re.I)),
    ("led", re.compile(r"^CHIP-?LED|^LED[-_]?(\d|[TS]H)|^LED\d?MM", re.I)),
    ("connector", re.compile(
        r"^4UCONN|^USB|MICROB|MINIB|^JST|QWIIC|^STEMMA|DCJACK|POWER_JACK|^TERMBLOCK|SCREW-?TERM|^[1-4]X\d{1,2}(\D|$)|"
        r"^ARDUINO_?R3|^FEATHERWING|^U\.FL|BOX_POSTS|AVR_ISP|MICRO-?SD|^SD_|HEADER|AUDIO-JACK|^SMA-(EDGE|J)|CASTELLATED|"
        r"^MOLEX|^CORTEX", re.I)),
    ("switch", re.compile(r"^BTN_|KMR2|RKB2|^EVQ|TACTILE|TACT|^SPDT|^DPDT|^EG1\d{3}|DIPSWITCH|^AYZ0202|^PEC11|^SWITCH",
                          re.I)),
    ("crystal", re.compile(r"^RESONATOR|^CRYSTAL|^XTAL|^HC49", re.I)),
)  # fmt: skip
_REGULATORS = re.compile(
    r"NCP1117|MIC52\d\d|RT9080|RT9193|SPX3819|AP2112|TLV70\d|TLV755|LP5907|LP2985|MCP170[02]|AP2127|XC6206|"
    r"MCP7383[12]|TP405[46]|(?:LTC|BL)4054|MCP73812|^V_REG|^VREG|AP63\d{3}|AP3429|AP62\d{3}|TPS62\d{2,3}|TPS56\d{3}|TLV62\d{3}|SY8\d{3}|LMR14\d{3}|MP2307|MPM3610", re.I
)  # fmt: skip
_COLOUR = re.compile(r"(red|green|blue|yellow|orange|white|amber|pink)\b", re.I)
_LETTERS = (
    ("resistor", re.compile(r"^R\d"), re.compile(r"^\d+(\.\d+)?\s*(R|k|M|Meg|ohms?|Ω|E)?\d*(\W|$)", re.I)),
    ("capacitor", re.compile(r"^P?C\d"), re.compile(r"\d\s*(u|µ|μ|n|p)|^\.?\d", re.I)),
    ("ferrite", re.compile(r"^(FB|L)\d"), re.compile(r"")),
    ("diode", re.compile(r"^D\d"), re.compile(r"")),
)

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
    ends = len({p.number for p in part.pads})
    if found := _by_shape(part.footprint, part.value, ref, ends):
        return found
    if re.match(r"ESP-?(12|07|01|32|8266)|RFM\d\d|E32-", value := part.value, re.I) and len(part.pads) > 4 and value:
        return "chip"  # a radio module, whatever its number starts with
    for kind, pattern in _KINDS:
        if any(pattern.search(text) for text in (part.footprint, part.value, ref)):
            return kind
    if ends == 2 and re.match(r"D_|D\d+$", part.footprint + part.ref):
        return "diode"
    return "chip" if len(part.pads) > 4 else "other"


def _by_shape(footprint: str, value: str, ref: str, ends: int) -> str | None:
    """The kind of a part from an Eagle library, or None when this is not how its drawing is named."""
    if footprint.startswith("NC_TRACE"):
        return "resistor"  # a solder jumper drawn closed
    if re.match(r"^(R|C|CP|D|L|LED|SW|Crystal)_[A-Z0-9]", footprint) or ":" in footprint:
        return None  # KiCad names
    for kind, pattern in _SHAPES:
        if pattern.search(footprint) and not (kind == "led" and ends != 2):
            return kind
    if _REGULATORS.search(value) and ends > 2:
        return "regulator"
    if re.fullmatch(r"[1-9]\.?\d?V( LDO)?", value) and re.match(r"SOT-?23-?5|SOT-?223", footprint):
        return "regulator"
    if ends == 2 and re.match(r"^(LED|D|L)\d", ref) and _COLOUR.match(value):
        return "led"
    if ends == 2 and "LED" not in f"{ref} {footprint} {value}".upper():
        for kind, letter, says in _LETTERS:
            if letter.search(ref) and says.search(value):
                return kind
    if re.match(r"^(Q|K|TP|JP|J|X|MS)\d", ref) and not re.search(r"Crystal|^SOT|QFN|WROOM", footprint, re.I):
        return {"J": "connector", "Q": "other", "K": "other", "T": "other"}.get(ref[0]) if ends > 1 else "other"
    if re.match(r"^(U?EXT|CON|CN)\d*$", ref) and ends > 1:
        return "connector"
    if re.match(r"^Q\d", ref) and re.match(r"^S(OT|C)", footprint):
        return "other"
    if (
        re.match(r"^[XL]\d", ref)
        and ends > 2
        and not re.search(r"crystal|xtal|CSTC|\dHz|INDUCTOR|CHOKE", footprint + value, re.I)
    ):
        return "chip" if ends > 4 else "other"
    return None


def ends_of(board: Board, ref: str) -> tuple[str, str]:
    """The two pads of a simple part, first and second. For diodes and LEDs the first is the cathode."""
    numbers = list(dict.fromkeys(p.number for p in board.parts[ref].pads if p.number))
    for pair in (("1", "2"), ("K", "A"), ("C", "A"), ("CATHODE", "ANODE"), ("-", "+")):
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
