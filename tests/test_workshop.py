"""Swap and retest, break it yourself, bring your own board, compare two boards, and saved steps."""

import json

import pytest
from conftest import BOARD_IDS, BOARDS
from fastapi.testclient import TestClient

from backend.api import routes
from backend.engine import draft, sandbox
from backend.engine.model import BoardModel
from backend.store.db import CaseStore
from backend.store.sealed import SealedStore

FILE = (BOARDS / "stm32-mini" / "board.kicad_pcb").read_text()


@pytest.fixture(params=["sqlite", "sealed"])
def client(request, tmp_path):
    db = CaseStore(tmp_path / "c.sqlite3") if request.param == "sqlite" else SealedStore("a key for tests only")
    routes.app.dependency_overrides[routes.store] = lambda: db
    client = TestClient(routes.app)
    client.db = db
    yield client
    routes.app.dependency_overrides.clear()


def solve(client, case):
    case = client.post(f"/api/cases/{case['id']}/safety", json={"confirm": True}).json()
    while case["next"] and case["verdict"]["state"] == "open":
        test = case["next"][0]["id"]
        value = client.post(f"/api/cases/{case['id']}/measure", json={"test_id": test}).json()["value"]
        got = client.post(f"/api/cases/{case['id']}/clues", json={"test_id": test, "value": value})
        assert got.status_code == 201, got.text
        case = got.json()
    return case


def planted(client, board="usbc-power", part="C2", mode="short"):
    got = client.post("/api/plants", json={"board": board, "part": part, "mode": mode})
    assert got.status_code == 201, got.text
    code = got.json()["code"]
    return client.post(f"/api/plants/{code}/open").json()


def swap(client, case, part):
    case = client.post(f"/api/cases/{case['id']}/fix", json={"part": part}).json()
    for row in case["fix"]["rows"]:
        case = client.post(f"/api/cases/{case['id']}/retest", json={"test_id": row["test_id"]}).json()
    return case


def test_the_right_swap_works_and_the_wrong_one_does_not(client):
    case = solve(client, planted(client))
    assert case["verdict"]["part"] == "C2" and case["planted"]
    wrong = swap(client, case, "R1")
    assert wrong["fix"]["result"] == "still_bad" and wrong["fix"]["rows"][-1]["after"] == "No"
    assert next(q["p"] for q in wrong["suspects"] if q["part"] == "R1") < 0.01
    right = swap(client, wrong, "C2")
    assert right["fix"]["result"] == "works" and all(r["ok"] for r in right["fix"]["rows"])
    assert right["fix"]["card"]["steps"] and right["fix"]["card"]["spare"].startswith("1uF")


def test_retest_only_takes_what_is_on_the_list(client):
    case = planted(client)
    url = f"/api/cases/{case['id']}"
    assert client.post(f"{url}/retest", json={"test_id": "complaint"}).status_code == 409
    assert client.post(f"{url}/fix", json={"part": "Z9"}).status_code == 422
    case = client.post(f"{url}/fix", json={"part": "C2"}).json()
    assert client.post(f"/api/cases/{case['id']}/retest", json={"test_id": "V:+5V"}).status_code == 422


@pytest.mark.parametrize("board", BOARD_IDS)
def test_every_listed_way_to_break_a_board_can_be_shown(client, board):
    for part in client.get(f"/api/boards/{board}/faults").json()[:12]:
        for mode in part["modes"]:
            got = client.post(f"/api/boards/{board}/break", json={"part": part["part"], "mode": mode["mode"]})
            assert got.status_code == 200, got.text
            view = got.json()
            assert view["label"] and view["readings"] and "Infinity" not in got.text


def test_a_plant_code_keeps_its_secret(client):
    got = client.post("/api/plants", json={"board": "usbc-power", "part": "C2", "mode": "short"})
    code = got.json()["code"]
    first, second = (client.post(f"/api/plants/{code}/open").json() for _ in range(2))
    assert first["id"] != second["id"] and "truth" not in json.dumps(first)
    assert client.post("/api/plants/nothing/open").status_code == 404
    assert client.post(f"/api/plants/{first['id']}/open").status_code == 404
    bad = {"board": "usbc-power", "part": "C2", "mode": "melted"}
    assert client.post("/api/plants", json=bad).status_code == 422


def test_a_copy_goes_its_own_way(client):
    case = planted(client)
    saved = client.post(f"/api/cases/{case['id']}/copy").json()
    test = case["next"][0]["id"]
    value = client.post(f"/api/cases/{case['id']}/measure", json={"test_id": test}).json()["value"]
    moved = client.post(f"/api/cases/{case['id']}/clues", json={"test_id": test, "value": value}).json()
    again = client.get(f"/api/cases/{saved['id']}").json()
    assert len(moved["clues"]) == 1 and again["clues"] == []
    assert again["number"] == case["number"]


def test_your_own_board_from_file_to_verdict(client):
    read = client.post("/api/boards/read", json={"file": FILE, "name": "My board"}).json()
    assert read["plan"]["ground"] == "GND" and read["view"]["parts"] and read["source"] == "rule-based"
    built = client.post("/api/boards/build", json={"board": read["board"], "plan": read["plan"]}).json()
    board = built["view"]["id"]
    assert board.startswith("own-") and built["tests"] > 10
    assert board not in [b["id"] for b in client.get("/api/boards").json()]
    case = planted(client, board, "C2", "short")
    assert solve(client, case)["verdict"]["part"] in ("C2", None)

    # Another server has never met the board: it says so, and learns it from the pack.
    routes.own_boards.__init__()
    url = f"/api/cases/{case['id']}/fix"
    assert client.post(url, json={"part": "C2"}).status_code == 428
    pack = {"part": "C2", "own_board": built["pack"]}
    got = client.post(url, json=pack, headers={"x-own-board": "1"})
    assert got.status_code == 200 and got.json()["fix"]["part"] == "C2"


@pytest.mark.parametrize("file", ["not a board at all, just words", "(kicad_pcb (version 2))", "((((" * 9000])
def test_files_that_are_not_boards_are_refused_kindly(client, file):
    got = client.post("/api/boards/read", json={"file": file})
    assert got.status_code == 422 and isinstance(got.json()["detail"], str)


def test_a_wrong_plan_is_refused(client):
    read = client.post("/api/boards/read", json={"file": FILE}).json()
    for change in ({"ground": "NOPE"}, {"volts": -5}, {"volts": 5000}, {"part": "Z9"}, {"jobs": 4}):
        got = client.post("/api/boards/build", json={"board": read["board"], "plan": {**read["plan"], **change}})
        assert got.status_code == 422, change
    damaged = {"own_board": {"board": {}, "plan": 3}}
    assert client.post("/api/plants", json=damaged, headers={"x-own-board": "1"}).status_code == 422


def test_comparing_two_boards(client):
    def study(*points):
        keys = ("name", "kind", "good", "bad")
        sent = {"points": [dict(zip(keys, p, strict=True)) for p in points]}
        return client.post("/api/compare", json=sent)

    got = study(("3.3 V rail", "ohms", 900, 0.6), ("USB pin", "diode", 0.55, 0.56), ("clock", "diode", 0.5, None))
    states = {r["name"]: r["state"] for r in got.json()["rows"]}
    assert states == {"3.3 V rail": "short", "USB pin": "same", "clock": "open"} and got.json()["next"]
    assert study(("rail", "volts", 3.3, None)).status_code == 422
    assert study(("rail", "volts", 3.3, -2)).status_code == 422
    assert study().status_code == 200


def test_drafted_facts_solve_their_own_faults(boards):
    board = boards["stm32-breakout"]
    facts, faults = draft.describe(board, draft.suggest(board, "Drafted"))
    model = BoardModel(board, facts, faults)
    seen = [part["part"] for part in sandbox.choices(routes.Predictions(model))]
    assert "U1" in seen and len(seen) > 10
