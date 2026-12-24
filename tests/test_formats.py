"""Every file format, the board drawn by hand, and corrections. The sample files here are written by hand."""

import json

import pytest
from fastapi.testclient import TestClient

from backend.api import routes
from backend.board import formats
from backend.board.graph import kind_of
from backend.board.parse import BoardError
from backend.engine import draft


def record(net, ref, pin, x, y, op=327, side=1, mid=" "):
    hole = "D0394P" if op == 317 else "      "
    return (
        f"{op}{net:<14.14}   {ref:<6.6}{'-' if pin else ' '}{pin:<4}{mid}{hole}"
        f"A{side:02}X{x:+07}Y{y:+07}X0500Y0400R000 S0"
    ).ljust(80)


IPC = "\n".join([
    "C  written by hand", "P  JOB   demo", "P  UNITS CUST 0", "P  NNAMEM0001 Net-(D1-Pad2)",
    record("VBUS", "J1", "1", 1000, 9000, 317, 0), record("GND", "J1", "2", 1000, 7000, 317, 0),
    record("VBUS", "U1", "3", 6000, 9000), record("GND", "U1", "1", 6000, 7000), record("3V3", "U1", "2", 8000, 8000),
    record("3V3", "C1", "1", 10000, 9000), record("GND", "C1", "2", 10000, 8000),
    record("3V3", "R1", "1", 12000, 9000), record("M0001", "R1", "2", 12000, 8000),
    record("GND", "D1", "1", 12000, 6000), record("M0001", "D1", "2", 12000, 7000),
    record("GND", "VIA", "", 5000, 5000, 317, 0, "M"), "999",
])  # fmt: skip

BRD = """str_length: 
200 300
var_data:
4 2 4 0
Format:
0 0
1000 0
1000 800
0 800
Parts:
J1 5 2
C1 10 4
Pins:
100 100 -99 1 VBUS
100 200 -99 1 GND
500 100 -99 2 VBUS
500 150 -99 2 GND
Nails:
"""
BVR = """BVRAW_FORMAT_1
<<Layout>>
X Y
0, 0
1.0, 0
1.0, 0.8
<<Pin>>
Part Loc ID Name X Y Layer Net
J1 (T) 1 1 0.1 0.1 1 VBUS
J1 (T) 2 2 0.1 0.2 1 GND
C1 (B) 1 1 0.5 0.1 1 VBUS
C1 (B) 2 2 0.5 0.15 1 GND
"""


def lib(ref, value, package, x, y, *pads):
    text = "#@$".join([
        f"LIB~{x}~{y}~package`{package}`~0~~gge1~1", f"TEXT~P~{x}~{y}~0.7~0~~3~~4.5~{ref}~M 1 1~~gge2",
        f"TEXT~N~{x}~{y}~0.7~0~~3~~4.5~{value}~M 1 1~none~gge3",
        *(f"PAD~RECT~{px}~{py}~4~3~{layer}~{net}~{n}~0~~0~gge4" for n, net, px, py, layer in pads),
    ])  # fmt: skip
    return text


EASY = json.dumps({"head": "3~1.7.5~", "canvas": "CA~1~1", "shape": [
    "TRACK~1~10~~0 0 200 0 200 100 0 100 0 0~gge9", "TRACK~1~1~VBUS~10 20 60 20~gge8", "VIA~50~50~3.2~GND~0.8~gge7",
    lib("J1", "Power", "CONN-TH_2P", 10, 20, ("1", "VBUS", 10, 20, 11), ("2", "GND", 10, 40, 11)),
    lib("R1", "4.7k", "R0805", 60, 20, ("1", "VBUS", 60, 20, 1), ("2", "GND", 60, 30, 1)),
]})  # fmt: skip


@pytest.fixture(scope="module")
def client():
    with TestClient(routes.app) as c:
        yield c


def test_ipc356_gives_parts_pins_and_nets():
    board = formats.read(IPC, "board.ipc", name="Demo")
    assert formats.sniff(IPC) == formats.IPC356
    assert set(board.parts) == {"J1", "U1", "C1", "R1", "D1"} and len(board.vias) == 1
    assert board.nets["Net-(D1-Pad2)"] == (("D1", "2"), ("R1", "2"))
    assert board.parts["R1"].pad("1").y < board.parts["R1"].pad("2").y  # the file counts up, the drawing down
    assert abs(board.parts["R1"].x - board.parts["J1"].x - 11000 * 0.00254) < 1e-6
    assert [kind_of(board, r) for r in ("J1", "C1", "R1")] == ["connector", "capacitor", "resistor"]
    assert any("values" in w for w in board.warnings) and board.outline
    assert [(r.ref, r.out, r.volts) for r in draft.suggest(board).regulators] == [("U1", "3V3", 3.3)]
    metric = formats.read(IPC.replace("CUST 0", "CUST 1"), "")
    assert abs(metric.parts["R1"].x - metric.parts["J1"].x - 11.0) < 1e-6


@pytest.mark.parametrize("text", [BRD, BVR])
def test_boardview_files(text):
    board = formats.read(text)
    assert formats.sniff(text) == formats.BOARDVIEW
    assert set(board.nets) == {"VBUS", "GND"} and board.parts["C1"].side == "back"
    assert abs(board.parts["C1"].pad("1").x - 500 * 0.0254) < 1e-6 and abs(board.width - 25.4) < 1e-6


def test_eagle_goes_to_its_own_reader():
    text = '<?xml version="1.0"?>\n<!DOCTYPE eagle SYSTEM "eagle.dtd">\n<eagle version="9.6.2"></eagle>'
    assert formats.sniff(text) == formats.EAGLE
    with pytest.raises(BoardError):
        formats.read(text, "x.brd")


def test_easyeda_board():
    board = formats.read(EASY)
    assert board.parts["R1"].value == "4.7k" and set(board.nets) == {"VBUS", "GND"}
    assert abs(board.width - 200 * 0.254) < 1e-6 and board.parts["J1"].pad("1").side == "both"
    assert len(board.tracks) == 1 and kind_of(board, "R1") == "resistor"
    with pytest.raises(BoardError, match="not a board"):
        formats.read(EASY.replace("3~1.7.5", "1~1.7.5"))


@pytest.mark.parametrize("text, name, word", [
    ("PK\x03\x04 zipped", "a.zip", "Unpack"), ("%PDF-1.4 something", "a.pdf", "PDF"),
    ("G04 top*\n%FSLAX46Y46*%\n%MOMM*%", "a.gtl", "names of the parts"), ("rubbish", "a.pcbdoc", "Altium"),
    ("just words in a file", "notes.txt", "does not look"), ("#\ufffdc(", "a.brd", "scrambled"),
])  # fmt: skip
def test_other_files_get_a_reason(text, name, word):
    with pytest.raises(BoardError, match=word):
        formats.read(text, name)


@pytest.mark.parametrize("text", [IPC[:900], BRD[:150], BVR[:120], EASY[:200], EASY[:-40],
                                  BRD.replace(" 1 VBUS", " 9 VBUS"), BRD.replace("J1 5 2", "J1 5"),
                                  '{"head": 3, "shape": [5, null, "LIB~1"]}'])  # fmt: skip
def test_cut_files_never_crash(text):
    try:
        formats.read(text)
    except BoardError:
        pass


SEEN = {"name": "Old radio", "plug": "Barrel jack", "volts": 12, "fuse": True,
        "regulators": [{"marking": "7805", "into": 12, "out": 5}, {"marking": "AMS1117-3.3", "into": 5, "out": 3.3}],
        "chips": [{"name": "L298", "line": 0}, {"name": "ATmega328P", "line": 1}, {"name": "ESP32", "line": 2}],
        "lights": [{"name": "Red light", "line": 1}]}  # fmt: skip


def test_a_board_from_what_you_can_see(client):
    got = client.post("/api/boards/sketch", json=SEEN)
    assert got.status_code == 200, got.text
    built = got.json()
    board = built["card"]["id"]
    kinds = {p["ref"]: p["kind"] for p in built["view"]["parts"]}
    assert sorted(kinds.values()) == sorted(["connector", "fuse", "regulator", "regulator", *["chip"] * 3, "resistor",
                                             "led", *["capacitor"] * 5])  # fmt: skip
    assert "sketch" in built["view"]["blurb"] and "sketch" in built["view"]["source"]["built"]
    spots = {s["id"]: s for s in client.get(f"/api/boards/{board}/spots").json()}
    volts = sorted(
        round(s["value"], 1) for s in spots.values() if s["type"] == "voltage" and s["net"] and "LINE" in s["net"]
    )
    assert volts == [3.3, 5.0]
    dead = client.post(f"/api/boards/{board}/check", json={"readings": [
        {"id": next(i for i in spots if i.startswith("V:LINE_1")), "value": 5.0},
        {"id": next(i for i in spots if i.startswith("V:LINE_2")), "value": 0.0}]}).json()  # fmt: skip
    regulator = next(p["ref"] for p in built["view"]["parts"] if p["value"] == "AMS1117-3.3")
    assert dead["suspects"][0]["part"] in (regulator, None) or regulator in [s["part"] for s in dead["suspects"]]
    assert any("assumed" in d["title"] for d in client.post(f"/api/boards/{board}/doubts").json())


@pytest.mark.parametrize("change", [
    {"volts": 0}, {"volts": 230}, {"name": ""}, {"name": "<b>"},
    {"regulators": [{"marking": "x", "into": 9, "out": 5}]},
    {"regulators": [{"marking": "boost", "into": 5, "out": 12}]}, {"chips": [{"name": "a", "line": 4}]},
    {"chips": [{"name": "AMS1117", "line": 0}]}, {"regulators": SEEN["regulators"] * 3},
])  # fmt: skip
def test_impossible_sketches_are_refused(client, change):
    assert client.post("/api/boards/sketch", json={**SEEN, **change}).status_code == 422


def test_the_smallest_sketch_works(client):
    seen = {"name": "Toy", "plug": "Battery", "volts": 3, "chips": [{"name": "Chip", "line": 0}]}
    assert client.post("/api/boards/sketch", json=seen).status_code == 200


def corrected(client, pack, **change):
    return client.post("/api/boards/build", json={"board": pack["board"], "plan": {**pack["plan"], **change}})


def test_corrections_reach_every_part_of_the_engine(client):
    old = client.post("/api/boards/sketch", json=SEEN).json()
    pack, line = old["pack"], "LINE_1_5V"
    new = corrected(client, pack, values={"R1": "2k2"}, labels={line: "Logic power"}, healthy={f"V:{line}": [4.0, 4.4]},
                    jobs={**pack["plan"]["jobs"], "U2": "Runs the show"})  # fmt: skip
    assert new.status_code == 200, new.text
    new = new.json()
    board = new["card"]["id"]
    assert board != old["card"]["id"]
    parts = {p["ref"]: p for p in new["view"]["parts"]}
    assert parts["R1"]["value"] == "2k2" and parts["U2"]["job"] == "Runs the show"
    assert next(n["label"] for n in new["view"]["nets"] if n["name"] == line) == "Logic power"
    spots = {s["id"]: s for s in client.get(f"/api/boards/{board}/spots").json()}
    mine = spots[f"V:{line}"]
    assert (mine["low"], mine["high"], mine["why"]) == (4.0, 4.4, "Set by you") and 4.0 <= mine["value"] <= 4.4
    assert spots["R:R1"]["high"] < 3000

    def look(value):
        return client.post(
            f"/api/boards/{board}/check", json={"readings": [{"id": f"V:{line}", "value": value}]}
        ).json()

    assert look(4.2)["off"] == 0 and look(5.0)["off"] == 1
    # The fault finder agrees: 4.2 V is healthy here, so it must not point at the regulator more than no reading does.
    ranked = {s["part"]: s["p"] for s in look(4.2)["suspects"]}
    assert ranked.get("U1", 0) < 0.2


@pytest.mark.parametrize("change", [
    {"values": {"R9": "1k"}}, {"values": {"R1": "lots"}}, {"values": {"R1": ""}}, {"values": {"C1": "big"}},
    {"labels": {"NOPE": "x"}}, {"labels": {"GND": "x" * 90}}, {"healthy": {"V:NOPE": [1, 2]}},
    {"healthy": {"V:LINE_1_5V": [5, 4]}}, {"healthy": {"V:LINE_1_5V": [4, 900]}},
    {"healthy": {"V:LINE_1_5V": [4, None]}},
    {"healthy": {"what": [1, 2]}}, {"healthy": {"V:LINE_1_5V": "x"}}, {"values": {"U2": "AMS1117-3.3"}}, {"values": 4},
    {"about": {"url": "javascript:alert(1)"}}, {"about": {"other": "x"}},
])  # fmt: skip
def test_corrections_that_do_not_fit_are_refused(client, change):
    pack = client.post("/api/boards/sketch", json=SEEN).json()["pack"]
    if change == {"values": {"U2": "AMS1117-3.3"}}:  # the first chip on the sketch
        chip = next(r for r, p in pack["board"]["parts"].items() if p["value"].startswith("L298"))
        change = {"values": {chip: "AMS1117-3.3"}}
    assert corrected(client, pack, **change).status_code == 422, change


def test_boards_without_corrections_keep_their_old_name(boards):
    from dataclasses import asdict

    from backend.store.own import fingerprint

    board = next(iter(boards.values()))
    plan = draft.suggest(board, "x")
    keys = ("ground", "part", "net", "volts", "regulators", "jobs", "name")
    import hashlib

    text = json.dumps([asdict(board), {k: asdict(plan)[k] for k in keys}], sort_keys=True, separators=(",", ":"))
    assert fingerprint(board, plan) == hashlib.sha256(text.encode()).hexdigest()[:20]


def test_hand_checked_boards_are_not_copied(client):
    got = client.get("/api/boards/usbc-power/pack")
    assert got.status_code == 409 and "by hand" in got.json()["detail"]
    assert client.get("/api/boards/nothing/pack").status_code == 404


def test_a_library_board_becomes_your_own_copy(client, boards, tmp_path, monkeypatch):
    from backend.store import library
    from backend.store.own import plain

    board = boards["usbc-power"]
    about = {"name": "Shelf board", "maker": "Somebody", "licence": "CC BY 4.0", "url": "https://example.org/x",
             "blurb": "A power board.", "mask": "blue"}  # fmt: skip
    (tmp_path / "shelf.json").write_text(
        json.dumps({"board": plain(board), "plan": plain(draft.suggest(board)), "about": about})
    )
    monkeypatch.setattr(library, "LIBRARY", tmp_path)
    monkeypatch.setattr(library, "_ids", lambda: frozenset(["lib-shelf"]))
    pack = client.get("/api/boards/lib-shelf/pack").json()
    built = corrected(client, pack, volts=9)
    assert built.status_code == 200, built.text
    view = built.json()["view"]
    assert view["name"] == "Shelf board" and view["mask"] == "blue"
    assert view["source"]["author"] == "Somebody" and view["source"]["licence"] == "CC BY 4.0"
    assert "copy" in view["source"]["built"]
