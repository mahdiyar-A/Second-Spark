from dataclasses import asdict

import pytest
from pydantic import TypeAdapter

from backend.board.eagle import is_eagle, parse_eagle
from backend.board.graph import kind_of
from backend.board.parse import Board, BoardError
from backend.engine.draft import suggest
from backend.store.own import OwnBoards, plain

XML = '''<eagle><drawing><board><plain><wire x1="0" y1="0" x2="20" y2="0" width="0.2" layer="20"/>
<wire x1="20" y1="0" x2="20" y2="10" width="0.2" layer="20"/></plain><libraries><library name="L"><packages>
<package name="P"><smd name="1" x="0" y="0" dx="1" dy="1" layer="1"/><pad name="2" x="2" y="0" drill="0.8"/></package>
</packages></library></libraries><elements><element name="U1" library="L" package="P" value="chip" x="5" y="5"/>
<element name="R1" library="L" package="P" value="res" x="10" y="5" rot="R90"/></elements><signals>
<signal name="GND"><contactref element="U1" pad="1"/><contactref element="R1" pad="1"/>
<wire x1="5" y1="5" x2="10" y2="5" width="0.2" layer="1"/><via x="7" y="5" drill="0.3"/></signal>
</signals></board></drawing></eagle>'''


def test_parts_nets_tracks_via_orientation_and_store_round_trip():
    board = parse_eagle(XML, "e", "Example")
    assert list(board.parts) == ["R1", "U1"]
    assert board.parts["U1"].pad("1").net == "GND"
    assert board.nets == {"GND": (("R1", "1"), ("U1", "1"))}
    assert board.parts["U1"].pad("1").y == 5
    assert board.parts["R1"].pad("1").x == 10
    assert board.parts["R1"].pad("1").y == 5
    assert board.parts["R1"].pad("2").x == 10
    assert board.parts["R1"].pad("2").y == 3
    assert board.parts["U1"].pad("2").w == pytest.approx(1.3)
    assert board.parts["U1"].pad("1").side == "front"
    assert board.tracks[0].side == "front" and board.tracks[0].net == "GND"
    assert board.vias[0][2] == pytest.approx(0.8)
    assert TypeAdapter(Board).validate_python(board) == board
    assert plain(board)


def test_mirrored_rotations_and_sides():
    # A pad 2 mm right and 1 mm up. MR0 sends it left: (-2, 1). MR90 turns it to (-1, 2) first, then mirrors to (1, 2).
    base = XML.replace('x="2" y="0" drill', 'x="2" y="1" rot="R30" drill')
    for rot, x, y, angle in (("MR0", 8, 4, 330), ("MR90", 11, 3, 240), ("SMR90", 11, 3, 240)):
        part = parse_eagle(base.replace('rot="R90"', f'rot="{rot}"'), "e").parts["R1"]
        assert part.side == part.pad("1").side == "back"
        assert part.pad("2").side == "both"
        assert (part.pad("2").x, part.pad("2").y) == pytest.approx((x, y))
        assert part.pad("2").angle == pytest.approx(angle)


def test_y_flip_origin_curve_and_urn_selection():
    xml = '''<eagle><drawing><board><plain><wire x1="4" y1="8" x2="8" y2="8" curve="90" layer="20"/></plain>
    <libraries>
    <library name="L" urn="one"><packages><package name="P"><pad name="1" x="0" y="0" drill="1"/></package></packages>
    </library><library name="L" urn="two"><packages><package name="P"><pad name="2" x="0" y="0" drill="1"/></package>
    </packages></library>
    </libraries><elements><element name="A" library="L" library_urn="two" package="P" x="6" y="8"/></elements>
    </board></drawing></eagle>'''
    board = parse_eagle(xml, "curve")
    assert board.parts["A"].pads[0].number == "2"
    # A quarter turn counter-clockwise from (4, 8) to (8, 8) hangs below the chord, by 2 * sqrt(2) - 2.
    assert board.parts["A"].x == pytest.approx(2) and board.parts["A"].y == pytest.approx(0)
    assert (board.width, board.height) == pytest.approx((4, 0.8284), abs=1e-3)


def test_real_file_header_and_a_bad_layer():
    text = '\ufeff<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE eagle SYSTEM "eagle.dtd">\n' + XML
    assert is_eagle(text) and list(parse_eagle(text, "e").parts) == ["R1", "U1"]
    assert not is_eagle("(kicad_pcb (version 20221018))")
    with pytest.raises(BoardError, match="not a number"):
        parse_eagle(XML.replace('width="0.2" layer="1"', 'width="0.2" layer="top"'), "e")


def test_populate_no_and_detection():
    xml = XML.replace('<element name="R1"', '<element populate="no" name="R1"')
    assert is_eagle('<?xml version="1.0"?><!DOCTYPE eagle SYSTEM "eagle.dtd"><eagle/>')
    assert list(parse_eagle(xml, "e").parts) == ["U1"]


@pytest.mark.parametrize("xml, message", [
    ("x" * 10_000_001, "10 MB"),
    ("<eagle>", "damaged"),
    ("<not-eagle/>", "not an Eagle board"),
    ("<eagle><drawing><schematic/></drawing></eagle>", "no board"),
    ("<!ENTITY x 'y'><eagle/>", "entities"),
    (XML.replace('x=\"5\"', 'x=\"nan\"', 1), "not a number"),
    (XML.replace('<element name="U1"', '<element name="U1" populate="no"').replace(
        '<element name="R1"', '<element name="R1" populate="no"'), "nothing to test"),
])
def test_errors_are_actionable(xml, message):
    with pytest.raises(BoardError, match=message):
        parse_eagle(xml, "x")


def small_board(*elements: tuple[str, str, str, dict]) -> str:
    """Elements as (ref, package, value, {pad: net}), each with its pads in a row."""
    packages = {package: pads for _, package, _, pads in elements}
    nets = {net for *_, pads in elements for net in pads.values()}
    library = "".join(
        f'<package name="{name}">'
        + "".join(f'<smd name="{pad}" x="{i}" y="0" dx="0.6" dy="0.8" layer="1"/>' for i, pad in enumerate(pads))
        + "</package>"
        for name, pads in packages.items()
    )
    placed = "".join(
        f'<element name="{ref}" library="L" package="{package}" value="{value}" x="{i * 6}" y="0"/>'
        for i, (ref, package, value, _) in enumerate(elements)
    )
    signals = "".join(
        f'<signal name="{net}">'
        + "".join(
            f'<contactref element="{ref}" pad="{pad}"/>'
            for ref, _, _, pads in elements
            for pad, on in pads.items()
            if on == net
        )
        + "</signal>"
        for net in sorted(nets)
    )
    return (
        f'<eagle><drawing><board><libraries><library name="L"><packages>{library}</packages></library></libraries>'
        f"<elements>{placed}</elements><signals>{signals}</signals></board></drawing></eagle>"
    )


def test_eagle_package_names_reach_the_bench():
    board = parse_eagle(
        small_board(
            ("JP1", "1X02", "POWER", {"1": "VCC", "2": "GND"}),
            ("C1", "C0603", "10uF", {"1": "VCC", "2": "GND"}),
            ("U1", "SOT223", "AMS1117-3.3", {"1": "GND", "2": "3V3", "3": "VCC"}),
            ("R1", "0603", "1k", {"1": "3V3", "2": "N$1"}),
            ("D1", "LED0603", "RED", {"A": "N$1", "C": "GND"}),
        ),
        "e",
        "Small",
    )
    kinds = {ref: kind_of(board, ref) for ref in board.parts}
    assert kinds == {"C1": "capacitor", "D1": "led", "JP1": "connector", "R1": "resistor", "U1": "regulator"}
    plan = suggest(board)
    assert (plan.ground, plan.part, plan.net) == ("GND", "JP1", "VCC")
    assert [(r.ref, r.into, r.out, r.volts) for r in plan.regulators] == [("U1", "VCC", "3V3", 3.3)]
    learned = OwnBoards().learn({"board": plain(board), "plan": asdict(plan)})
    assert learned.outcomes
