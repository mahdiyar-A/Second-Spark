import math

import pytest
from conftest import BOARD_IDS

from backend.board.parse import BoardError, parse_board, search
from backend.board.sexpr import SexprError, parse

PART_COUNTS = {
    "usbc-power": 8,
    "stm32-mini": 28,
    "stm32-breakout": 33,
    "arduino-uno": 38,
    "arduino-nano": 31,
    "esp32-dev": 29,
    "rp2040-pico": 58,
}

# Read by hand from the schematics, not from the parser's output.
KNOWN_PADS = {
    "usbc-power": [("U1", "1", "+5V"), ("U1", "5", "+3V3"), ("U1", "4", None), ("J2", "2", "+3V3")],
    "stm32-mini": [("U2", "3", "VBUS"), ("D1", "2", "+3.3V"), ("FB1", "1", "+3.3VA"), ("R1", "2", "/BOOT0")],
    "stm32-breakout": [("RST", "2", "/NRST"), ("USB", "1", "VBUS"), ("BOOT", "1", "+3.3V")],
    "arduino-uno": [("F1", "1", "/Vbus"), ("D3", "1", "+5V"), ("U4", "3", "+5V"), ("U3", "1", "GND")],
    "arduino-nano": [("U2", "3", "VCC"), ("U3", "7", "/Vbus_f"), ("A1", "27", "+5V"), ("J2", "2", "+5V")],
    "esp32-dev": [("U3", "3", "VBUS"), ("U3", "2", "+3.3V"), ("U1", "7", "VBUS"), ("U2", "2", "+3.3V")],
    "rp2040-pico": [("D1", "2", "VBUS"), ("U1", "3", "VCC"), ("U1", "2", "+3.3V"), ("U2", "45", "+1V1")],
}


@pytest.mark.parametrize("board_id", BOARD_IDS)
def test_loads_every_part(boards, board_id):
    board = boards[board_id]
    assert len(board.parts) == PART_COUNTS[board_id]
    for ref, pad, net in KNOWN_PADS[board_id]:
        assert board.parts[ref].pad(pad).net == net


@pytest.mark.parametrize("board_id", BOARD_IDS)
def test_every_pad_is_on_the_board(boards, board_id):
    board = boards[board_id]
    for part in board.parts.values():
        for pad in part.pads:
            assert -3 <= pad.x <= board.width + 3 and -3 <= pad.y <= board.height + 3, (part.ref, pad.number)


@pytest.mark.parametrize("board_id", BOARD_IDS)
def test_tracks_meet_pads_so_rotation_is_right(boards, board_id):
    """If pads were turned the wrong way, tracks would end in empty space or on another net."""
    board = boards[board_id]
    # Pads with no number are only openings in the paste layer.
    pads = [(ref, p) for ref, part in board.parts.items() for p in part.pads if p.number]

    def inside(pad, x, y):
        t = math.radians(pad.angle)
        dx, dy = x - pad.x, y - pad.y
        u, v = dx * math.cos(t) - dy * math.sin(t), dx * math.sin(t) + dy * math.cos(t)
        if pad.shape == "circle":
            return math.hypot(u, v) <= pad.w / 2 + 0.01
        return abs(u) <= pad.w / 2 + 0.01 and abs(v) <= pad.h / 2 + 0.01

    touched = set()
    for track in board.tracks:
        for x, y in ((track.x1, track.y1), (track.x2, track.y2)):
            for ref, pad in pads:
                if pad.side in (track.side, "both") and inside(pad, x, y):
                    assert pad.net == track.net, (ref, pad.number, track.net)
                    touched.add((ref, pad.number))
    wired = {(r, p.number) for r, p in pads if p.net and p.net != "GND"}
    assert len(touched & wired) / len(wired) > 0.8


@pytest.mark.parametrize("board_id", BOARD_IDS)
def test_searching_a_reference_returns_that_part_first(boards, board_id):
    board = boards[board_id]
    for ref in board.parts:
        assert search(board, ref.lower())[0].id == ref


def test_search_finds_values_and_nets(boards):
    board = boards["stm32-mini"]
    assert search(board, "ams1117")[0].id == "U2"
    assert search(board, "nrst")[0].id == "/NRST"
    assert search(board, "  ") == [] and search(board, "zzz") == []


@pytest.mark.parametrize(
    ("text", "says"),
    [
        ("", "damaged"),
        ("(kicad_pcb (version 1)", "damaged"),
        ("(kicad_pcb) extra", "damaged"),
        ("hello", "damaged"),
        ("(kicad_sch (version 1))", "not a KiCad board"),
        ("(kicad_pcb (version 1))", "nothing to test"),
        ('(kicad_pcb (footprint "R" (at nan 0) (property "Reference" "R1") (pad "1" smd rect (at 0 0))))', "not a"),
    ],
)
def test_bad_files_fail_with_a_useful_message(text, says):
    with pytest.raises(BoardError, match=says):
        parse_board(text, "x")


def test_huge_file_is_refused():
    with pytest.raises(BoardError, match="10 MB"):
        parse_board("(" + "a " * 5_000_001 + ")", "x")


def test_old_format_with_numbered_nets_and_fp_text():
    text = """(kicad_pcb (net 0 "") (net 1 "GND")
      (module R_0603 (layer F.Cu) (at 10 10 90) (fp_text reference R1 (at 0 0)) (fp_text value 10k (at 0 0))
        (pad 1 smd rect (at -1 0 90) (size 1 1) (layers F.Cu) (net 1 GND))
        (pad 2 smd rect (at 1 0 90) (size 1 1) (layers F.Cu) (net 1))))"""
    part = parse_board(text, "old").parts["R1"]
    assert part.value == "10k" and [p.net for p in part.pads] == ["GND", "GND"]
    assert part.pad("1").y > part.pad("2").y  # turned 90 degrees counter-clockwise: pad 1 points down


def test_parser_handles_escapes_and_deep_nesting():
    assert parse(r'(a "say \"hi\"" (b))') == ["a", 'say "hi"', ["b"]]
    depth = 20_000
    assert parse("(" * depth + ")" * depth)
    with pytest.raises(SexprError):
        parse("(a))")
