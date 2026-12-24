"""Eagle boards become the same kind of board as KiCad ones."""

import pytest

from backend.board.eagle import parse_eagle
from backend.board.graph import ends_of, kind_of
from backend.board.parse import BoardError
from backend.engine.draft import suggest

BRD = """<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE eagle SYSTEM "eagle.dtd">
<eagle version="9.6.2"><drawing><board>
<plain>
<wire x1="0" y1="0" x2="30" y2="0" width="0" layer="20"/><wire x1="30" y1="0" x2="30" y2="20" width="0" layer="20"/>
<wire x1="30" y1="20" x2="0" y2="20" width="0" layer="20"/><wire x1="0" y1="20" x2="0" y2="0" width="0" layer="20"/>
</plain>
<libraries><library name="parts" urn="urn:x:1"><packages>
<package name="USB-MICROB"><smd name="VBUS" x="-1" y="0" dx="0.4" dy="1.4" layer="1"/>
<smd name="GND@1" x="1" y="0" dx="0.4" dy="1.4" layer="1"/><smd name="GND@2" x="2" y="0" dx="0.4" dy="1.4" layer="1"/>
</package>
<package name="SOT23-5">{sot}</package>
<package name="0603"><smd name="1" x="-0.8" y="0" dx="1" dy="0.8" layer="1"/>
<smd name="2" x="0.8" y="0" dx="1" dy="0.8" layer="1"/></package>
<package name="CHIPLED_0603"><smd name="1" x="0" y="0.8" dx="0.8" dy="0.8" layer="1"/>
<smd name="2" x="0" y="-0.8" dx="0.8" dy="0.8" layer="1"/></package>
<package name="LOGO"><wire x1="0" y1="0" x2="1" y2="1" width="0.1" layer="21"/></package>
</packages></library></libraries>
<elements>
<element name="X1" library="old name" library_urn="urn:x:1" package="USB-MICROB" value="" x="5" y="10"/>
<element name="U1" library="parts" package="SOT23-5" value="AP2112K-3.3" x="12" y="10" rot="R90"/>
<element name="C1" library="parts" package="0603" value="10uF" x="20" y="10" rot="MR90"/>
<element name="R1" library="parts" package="0603" value="1K" x="20" y="5"/>
<element name="D1" library="parts" package="CHIPLED_0603" value="GREEN" x="24" y="5"/>
<element name="L1" library="parts" package="LOGO" value="" x="1" y="1"/>
</elements>
<signals>
<signal name="GND"><contactref element="X1" pad="GND@1"/><contactref element="X1" pad="GND@2"/>
<contactref element="U1" pad="2"/><contactref element="C1" pad="2"/><contactref element="D1" pad="2"/>
<via x="10" y="4" extent="1-16" drill="0.3"/></signal>
<signal name="VBUS"><contactref element="X1" pad="VBUS"/><contactref element="U1" pad="1"/>
<contactref element="U1" pad="3"/><wire x1="4" y1="10" x2="11" y2="10" width="0.4" layer="1"/>
<wire x1="4" y1="10" x2="8" y2="10" width="0.2" layer="16" curve="180"/></signal>
<signal name="3.3V"><contactref element="U1" pad="5"/><contactref element="C1" pad="1"/>
<contactref element="R1" pad="1"/></signal>
<signal name="N$1"><contactref element="R1" pad="2"/><contactref element="D1" pad="1"/></signal>
</signals></board></drawing></eagle>""".replace(
    "{sot}",
    "".join(f'<smd name="{i}" x="{i - 3}" y="{-1 if i < 4 else 1}" dx="0.5" dy="1" layer="1"/>' for i in range(1, 6)),
)


@pytest.fixture(scope="module")
def board():
    return parse_eagle(BRD, "t", "Test")


def test_parts_lines_and_edge(board):
    assert (board.width, board.height) == (30, 20)
    assert set(board.parts) == {"X1", "U1", "C1", "R1", "D1"}
    assert set(board.nets) == {"GND", "VBUS", "3.3V", "N$1"}
    assert {kind_of(board, r) for r in ("X1", "U1", "C1", "R1", "D1")} == {
        "connector", "regulator", "capacitor", "resistor", "led",
    }  # fmt: skip


def test_y_points_down_and_turns_go_the_right_way(board):
    pad = board.parts["X1"].pad("VBUS")
    assert (pad.x, pad.y) == (4, 10)
    first = board.parts["U1"].pad("1")  # (-2, -1) turned by 90 degrees is (1, -2), and y is then turned over
    assert (round(first.x, 3), round(first.y, 3)) == (13, 12)


def test_a_part_on_the_back_is_turned_and_then_mirrored(board):
    part = board.parts["C1"]
    assert part.side == "back" and {p.side for p in part.pads} == {"back"}
    assert (round(part.pad("1").x, 3), round(part.pad("1").y, 3)) == (20, 10.8)


def test_tracks_and_bends(board):
    front = [t for t in board.tracks if t.side == "front"]
    back = [t for t in board.tracks if t.side == "back"]
    assert len(front) == 1 and front[0].net == "VBUS" and front[0].width == 0.4
    assert len(back) > 4 and max(abs(t.y1 - 10) for t in back) == pytest.approx(2, abs=0.05)
    assert len(board.vias) == 1


def test_a_light_gets_its_direction_from_the_lines_around_it(board):
    assert ends_of(board, "D1") == ("K", "A")
    assert board.parts["D1"].pad("K").net == "GND"


def test_the_plan(board):
    plan = suggest(board)
    assert (plan.part, plan.net, plan.volts, plan.ground) == ("X1", "VBUS", 5.0, "GND")
    assert [(r.ref, r.into, r.out, r.volts) for r in plan.regulators] == [("U1", "VBUS", "3.3V", 3.3)]


@pytest.mark.parametrize(
    "text, said",
    [
        ("\x10\x80binary", "old format"),
        ('<!DOCTYPE eagle [<!ENTITY a "b">]><eagle/>', "definitions"),
        ('<!DOCTYPE eagle SYSTEM "eagle.dtd"><!ENTITY a "b"><eagle/>', "definitions"),
        ("<eagle><drawing>", "damaged"),
        ("<svg/>", "not an Eagle board"),
        ("<eagle><drawing><schematic/></drawing></eagle>", "without a board"),
        ("<eagle><drawing><board/></drawing></eagle>", "no parts"),
        (BRD.replace('x="5" y="10"', 'x="nan" y="10"'), "not a number"),
    ],
)
def test_bad_files_get_a_kind_answer(text, said):
    with pytest.raises(BoardError, match=said):
        parse_eagle(text, "t")
