"""Hostile and broken files. Every one must give a clear BoardError or a sane board, soon, and never anything else."""

import json
import math
import re
import time

import pytest

from backend.board import formats
from backend.board.parse import BoardError
from backend.store.own import plain

KICAD = """(kicad_pcb (version 20221018) (net 0 "") (net 1 "GND") (net 2 "VCC")
(gr_rect (start 0 0) (end 20 20) (layer "Edge.Cuts"))
(gr_arc (start 20 0) (mid 21 1) (end 20 2) (layer "Edge.Cuts"))
(gr_circle (center 5 5) (end 6 5) (layer "Edge.Cuts"))
(footprint "R_0603" (layer "F.Cu") (at 10 10 0) (property "Reference" "R1") (property "Value" "1k")
(pad "1" smd rect (at 0 0) (size 1 1) (layers "F.Cu") (net 1 "GND"))
(pad "2" smd rect (at 2 1 0) (size 1 1.5) (layers "F.Cu") (net 2 "VCC")))
(segment (start 10 10) (end 12 11) (width 0.2) (layer "F.Cu") (net 1))
(via (at 15 15) (size 0.8) (drill 0.4) (layers "F.Cu" "B.Cu") (net 1)))"""

EAGLE = """<?xml version="1.0" encoding="utf-8"?><!DOCTYPE eagle SYSTEM "eagle.dtd"><eagle version="7"><drawing><board>
<plain><wire x1="0" y1="0" x2="20" y2="0" layer="20"/><wire x1="20" y1="0" x2="20" y2="20" curve="10" layer="20"/>
<wire x1="0" y1="20" x2="0" y2="0" layer="20"/><circle x="5" y="5" radius="1" layer="20"/></plain>
<libraries><library name="L"><packages><package name="P">
<smd name="1" x="0" y="0" dx="1" dy="1.5" layer="1" roundness="0" rot="R0"/>
<pad name="2" x="2" y="1" drill="0.8" diameter="1.4" rot="R0"/></package></packages></library></libraries>
<elements><element name="R1" library="L" package="P" value="1k" x="10" y="10" rot="R0"/></elements>
<signals><signal name="GND"><contactref element="R1" pad="1"/>
<wire x1="1" y1="1" x2="3" y2="3" width="0.2" layer="1" curve="45"/>
<via x="15" y="15" drill="0.4" diameter="0.8"/></signal>
<signal name="VCC"><contactref element="R1" pad="2"/></signal></signals></board></drawing></eagle>"""


def lib(ref: str, pads: list[str], package: str = "R0603") -> str:
    return "#@$".join([f"LIB~40~40~package`{package}`~0~~gge1~1", f"TEXT~P~40~40~0.7~0~~3~~4.5~{ref}~~~gge2", *pads])


def easy(*shapes: object, head: object = "3~1.7.5~") -> str:
    return json.dumps({"head": head, "shape": shapes})


def easy_pad(number: object, net: str, x: float = 40, y: float = 40) -> str:
    return f"PAD~RECT~{x}~{y}~4~6~1~{net}~{number}~0~~0~gge3"


def ipc(ref: str, pin: str, net: str, x="+001000", y="+001000", side="01", turn="000") -> str:
    return f"327{net:<14}   {ref:<6}-{pin:<4}       A{side}X{x}Y{y}X0500Y0400R{turn} S0"


EASYEDA = easy(
    "TRACK~1~10~~0 0 80 0 80 80 0 80 0 0~gge4",
    "ARC~1~10~~M80,0 A10,10 0 0 1 85,5~~gge5",
    "CIRCLE~20~20~4~1~10~gge6",
    "RECT~0~0~80~80~10~gge7",
    "TRACK~1~1~GND~40 40 50 50~gge8",
    "VIA~60~60~3.2~GND~0.8~gge9",
    lib("R1", [easy_pad(1, "GND"), easy_pad(2, "VCC", 48, 44)]),
)
IPC = "\n".join(["P  UNITS CUST 0", ipc("R1", "1", "GND"), ipc("R1", "2", "VCC", "+001800", "+001400"), "999"])
BRD = """str_length:
200 300
var_data:
4 1 2 1
format:
0 0
1000 0
1000 800
parts:
R1 5 2
pins:
100 100 -99 1 GND
180 140 1 1
nails:
1 180 140 1 VCC
"""
BVR = """BVRAW_FORMAT_1
<<Layout>>
X Y
0, 0
1, 0
1, 1
<<Pin>>
Part Loc ID Name X Y Layer Net
R1 (T) 1 1 0.1 0.1 1 GND
R1 (T) 2 2 0.18 0.14 1 VCC
"""
SAMPLES = {
    "kicad": (KICAD, formats.KICAD),
    "eagle": (EAGLE, formats.EAGLE),
    "easyeda": (EASYEDA, formats.EASYEDA),
    "ipc356": (IPC, formats.IPC356),
    "brd": (BRD, formats.BOARDVIEW),
    "bvr": (BVR, formats.BOARDVIEW),
}


def each(**bugs: str):
    """Every format. A bug that is known is named here, and the test says so the day it is mended."""
    return pytest.mark.parametrize("kind", [
        pytest.param(k, marks=pytest.mark.xfail(strict=True, reason=bugs[k])) if k in bugs else k for k in SAMPLES
    ])  # fmt: skip



def sane(board) -> None:
    pads = [p for part in board.parts.values() for p in part.pads]
    numbers = [board.width, board.height, *(v for line in board.outline for point in line for v in point)]
    numbers += [v for part in board.parts.values() for v in (part.x, part.y, *part.bbox)]
    numbers += [v for p in pads for v in (p.x, p.y, p.w, p.h, p.angle)]
    numbers += [v for t in board.tracks for v in (t.x1, t.y1, t.x2, t.y2, t.width)]
    numbers += [v for via in board.vias for v in via]
    assert all(math.isfinite(v) for v in numbers), "a number that is not finite"
    assert board.width >= 0 and board.height >= 0
    assert board.parts and all(ref == part.ref for ref, part in board.parts.items())
    joined = {(part.ref, p.number, p.net) for part in board.parts.values() for p in part.pads}
    assert all((*pin, net) in joined for net, pins in board.nets.items() for pin in pins)
    json.dumps(plain(board), allow_nan=False)


def read(text: str | bytes, seconds: float = 5):
    """The board, or None if the file was refused in plain words."""
    start = time.perf_counter()
    try:
        board = formats.read(text)
    except BoardError as err:
        board = None
        assert re.match(r"[A-Z].*\s", str(err)) and not re.search(r"Error|Traceback|NoneType", str(err)), str(err)
    took = time.perf_counter() - start
    assert took < seconds, f"took {took:.1f} s"
    if board:
        sane(board)
    return board


def every(texts) -> None:
    """Read them all, then name each one that broke the rules, not only the first."""
    broken = []
    for label, text in texts:
        try:
            read(text)
        except Exception as err:  # any escape at all is what these tests look for
            broken.append(f"{label}: {type(err).__name__}: {str(err).splitlines()[0][:90]}")
    assert not broken, f"{len(broken)} broken\n" + "\n".join(broken[:40])


@each()
def test_the_plain_sample_is_read(kind):
    text, name = SAMPLES[kind]
    assert formats.sniff(text) == name
    board = read(text)
    assert list(board.parts) == ["R1"]
    assert board.nets == {"GND": (("R1", "1"),), "VCC": (("R1", "2"),)}


@each()
def test_cut_short(kind):
    text, _ = SAMPLES[kind]
    every((f"cut at {n}", text[:n]) for n in range(0, len(text), 7))


NASTY = ("1e308", "-1e308", "1e999", "nan", "inf", "-", "", "abc", "9" * 400, "-5", "0", "1.5", "\u0663", "1_0")


@each(
    kicad="a 1e308 arc escapes as ValueError, a 1e308 circle gives infinite points",
    eagle="huge wire ends that bend give points that are not finite",
    easyeda="inf, nan and 1e999 are taken as coordinates",
    brd="a very long number escapes as OverflowError",
    bvr="inf, nan and 1e308 are taken as coordinates",
)
def test_every_number_replaced(kind):
    """Each number of the file in turn becomes something it should not be."""
    text, _ = SAMPLES[kind]
    spots = [m.span() for m in re.finditer(r"-?\d+(?:\.\d+)?", text)]
    every(
        (f"{bad[:12]!r} at {text[max(0, a - 24) : b]!r}", text[:a] + bad + text[b:]) for a, b in spots for bad in NASTY
    )


@each()
def test_every_word_left_out(kind):
    text, _ = SAMPLES[kind]
    spots = [m.span() for m in re.finditer(r"[^\s~]+[\s~]?", text)]
    every((f"without {text[a:b]!r}", text[:a] + text[b:]) for a, b in spots)


@each()
def test_every_line_doubled_or_dropped(kind):
    rows = SAMPLES[kind][0].splitlines()
    every((f"line {i} twice", "\n".join(rows[:i] + [rows[i]] + rows[i:])) for i in range(len(rows)))
    every((f"no line {i}", "\n".join(rows[:i] + rows[i + 1 :])) for i in range(len(rows)))


@each(kicad="a leading byte order mark is refused", easyeda="a leading byte order mark is refused")
def test_a_leading_mark(kind):
    text, _ = SAMPLES[kind]
    board = read("\ufeff" + text)
    assert board and board.nets == read(text).nets


@each(ipc356="the old line end, a lone CR, is not recognised")
def test_line_ends(kind):
    text, _ = SAMPLES[kind]
    for other in ("\n\n" + text, text.replace("\n", "\r\n"), text.replace("\n", "\r")):
        board = read(other)
        assert board and board.nets == read(text).nets


@each()
def test_names_in_any_alphabet(kind):
    board = read(SAMPLES[kind][0].replace("GND", "\u5730\u7ebf\u03a9"))  # as long as GND, for the fixed columns
    assert "\u5730\u7ebf\u03a9" in board.nets


@each()
def test_bytes_that_are_not_text(kind):
    raw = SAMPLES[kind][0].encode()
    every([("utf-16", raw.decode().encode("utf-16")), ("nul", raw.replace(b"1", b"\0")), ("high", raw + b"\xff\xfe")])


def test_nothing_in_it():
    every((repr(t[:9]), t) for t in ("", " \r\n\t", "\ufeff", "\0" * 50, b"\x00\xff\x80", "{}", "[]", "<eagle/>",
                                     "(kicad_pcb)", "()", "(", "str_length:\nvar_data:", "BVRAW_FORMAT_1"))  # fmt: skip


def test_json_of_the_wrong_kind():
    odd = (None, True, 3, "x", [], [None], [[]], {}, {"a": None})
    every((f"head {v}", json.dumps({"head": v, "shape": [lib("R1", [easy_pad(1, "GND")])]})) for v in odd)
    every((f"shape {v}", json.dumps({"head": "3", "shape": v})) for v in odd)
    every((f"item {v}", easy(v, lib("R1", [easy_pad(1, "GND")]))) for v in odd)
    every((f"dataStr {v}", json.dumps({"dataStr": v, "head": "3"})) for v in odd)


def test_two_of_the_same_name():
    pad = '(pad "1" smd rect (at 0 0) (size 1 1) (layers "F.Cu") (net 1 "GND"))'
    every([
        ("kicad pads", KICAD.replace(pad, pad * 3)),
        ("eagle package", EAGLE.replace("</packages>", '<package name="P"/></packages>')),
        ("eagle pads", EAGLE.replace('<pad name="2"', '<pad name="1"')),
        ("eagle signals", EAGLE.replace('signal name="VCC"', 'signal name="GND"')),
        ("easyeda pads", EASYEDA.replace("VCC~2~", "VCC~1~")),
        ("ipc pads", IPC.replace("-2   ", "-1   ")),
        ("bvr pads", BVR.replace("2 2 0.18", "2 1 0.18")),
    ])  # fmt: skip


PART = re.search(r"<element .*?/>", EAGLE)[0]
TWICE = {
    "kicad": lambda: KICAD.replace("(segment", KICAD[KICAD.index("(footprint") : KICAD.index("(segment")] + "(segment"),
    "eagle": lambda: EAGLE.replace(PART, PART + PART.replace("10", "15")),
    "easyeda": lambda: easy(lib("R1", [easy_pad(1, "GND")]), lib("R1", [easy_pad(1, "GND", 90, 90)], "OTHER")),
}


@pytest.mark.parametrize("kind", [
    "kicad", "easyeda", pytest.param("eagle", marks=pytest.mark.xfail(strict=True, reason="the last one wins, unsaid")),
])  # fmt: skip
def test_two_parts_of_the_same_name_are_pointed_out(kind):
    assert any("both called R1" in w for w in read(TWICE[kind]()).warnings)


H = math.sqrt(0.5)
# A pad 2 to the right and 1 along the second axis of a part at 10, 10, worked out by hand. Y points down.
KICAD_TURNS = {
    0: (12, 11), 90: (11, 8), 180: (8, 9), 270: (9, 12), 45: (10 + 3 * H, 10 - H), -90: (9, 12), 450: (11, 8),
}  # fmt: skip
EAGLE_TURNS = {
    "R0": (12, 9), "R90": (9, 8), "R180": (8, 11), "R270": (11, 12), "R45": (10 + H, 10 - 3 * H),
    "MR0": (8, 9), "MR90": (11, 8), "MR180": (12, 11), "MR270": (9, 12), "MR45": (10 - H, 10 - 3 * H),
    "R-90": (11, 12), "R450": (9, 8), "SMR90": (11, 8),
}  # fmt: skip


@pytest.mark.parametrize("turn", KICAD_TURNS)
def test_kicad_turned_part(turn):
    pad = read(KICAD.replace("(at 10 10 0)", f"(at 10 10 {turn})")).parts["R1"].pad("2")
    assert (pad.x, pad.y) == pytest.approx(KICAD_TURNS[turn])


@pytest.mark.parametrize("turn", EAGLE_TURNS)
def test_eagle_turned_part(turn):
    straight = EAGLE.replace(' curve="10"', "")
    part = read(straight.replace('x="10" y="10" rot="R0"', f'x="10" y="10" rot="{turn}"')).parts["R1"]
    assert (part.pad("2").x, part.pad("2").y) == pytest.approx(EAGLE_TURNS[turn])
    assert part.side == part.pad("1").side == ("back" if "M" in turn else "front")


@pytest.mark.parametrize("turn", ["000", "090", "180", "270", "045", "999"])
def test_ipc356_back_side_and_turns(turn):
    board = read("\n".join(ipc("U1", str(i), "GND", side="02", turn=turn) for i in (1, 2)))
    assert board.parts["U1"].side == "back"


@pytest.mark.parametrize("turn", ["0", "90", "-90", "45", "450", "360"])
def test_easyeda_back_side_and_turns(turn):
    pad = f"PAD~RECT~40~40~4~6~2~GND~1~0~~{turn}~gge3"
    assert read(easy(lib("R1", [pad]))).parts["R1"].side == "back"


DEEP = 5000
EAGLE_PADS = "".join(f'<smd name="p{i}" x="{i}" y="0" dx="1" dy="1" layer="1"/>' for i in range(5000))
HEAVY = {
    "kicad nested": lambda: "(kicad_pcb " + "(a " * DEEP + ")" * DEEP + ")",
    "json nested": lambda: '{"head":"3","shape":' + "[" * DEEP + "]" * DEEP + "}",
    "json nested deeper": lambda: '{"head":"3","shape":' + "[" * 200_000 + "]" * 200_000 + "}",
    "xml nested": lambda: "<eagle>" + "<a>" * DEEP + "</a>" * DEEP + "</eagle>",
    "xml nested deeper": lambda: "<eagle>" + "<a>" * 200_000 + "</a>" * 200_000 + "</eagle>",
    "kicad open quote": lambda: '(kicad_pcb "' + "\\a" * 500_000,
    "eagle long package name": lambda: EAGLE.replace('"P"', '"' + "NO_NC" * 40_000 + '"'),
    "easyeda arc digits": lambda: easy(f"ARC~1~10~~M1,1 A{'9' * 16_000}x~~g", lib("R1", [easy_pad(1, "GND")])),
    "easyeda arc numbers": lambda: easy(f"ARC~1~10~~M1,1 A{'9 ' * 40_000}x~~g", lib("R1", [easy_pad(1, "GND")])),
    "ipc long lines": lambda: IPC + "\n" + ("3" * 200_000 + "\n") * 5,
    "blank megabytes": lambda: " \n" * 2_000_000,
    "eagle 5000 pads on one net": lambda: EAGLE.replace("</package>", EAGLE_PADS + "</package>").replace(
        "</signal>", "".join(f'<contactref element="R1" pad="p{i}"/>' for i in range(5000)) + "</signal>", 1
    ),
    "easyeda 5000 pads on one net": lambda: easy(
        lib("U1", [easy_pad(i, "GND", i % 90, i // 90) for i in range(5000)])
    ),
    "ipc 8000 pads on one part": lambda: "\n".join(
        ipc("U1", f"{i}", f"N{i % 500}", f"+{i % 100 * 100:06}", f"+{i // 100 * 100:06}") for i in range(8000)
    ),
    "brd 5000 pads on one net": lambda: BRD.split("pins:")[0] + "pins:\n" + "100 100 0 1 GND\n" * 5000,
    "easyeda 5000 parts": lambda: easy(*(lib(f"R{i}", [easy_pad(1, f"N{i}", i % 90)]) for i in range(5000))),
}  # fmt: skip


SLOW = {
    "easyeda arc digits": "the arc pattern in easyeda.py retries from every digit, so time grows with the square",
    "ipc 8000 pads on one part": "each pad is compared with all pads before it in ipc356.py",
}


@pytest.mark.parametrize("kind", [
    pytest.param(k, marks=pytest.mark.xfail(strict=True, reason=SLOW[k])) if k in SLOW else k for k in HEAVY
])  # fmt: skip
def test_large_or_deep_files_do_not_hang(kind):
    read(HEAVY[kind](), 1 if kind in SLOW else 5)  # about 5 s today; a few hundredths once mended
