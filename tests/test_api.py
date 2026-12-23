import json

import pytest
from fastapi.testclient import TestClient

from backend.api import routes
from backend.store.db import CaseStore


@pytest.fixture
def client(tmp_path):
    db = CaseStore(tmp_path / "cases.db")
    routes.app.dependency_overrides[routes.store] = lambda: db
    with TestClient(routes.app) as c:
        c.db = db
        yield c
    routes.app.dependency_overrides.clear()


def start(client, board="usbc-power", **extra):
    return client.post("/api/cases", json={"board": board, "mode": "practice", **extra}).json()


def play(client, case):
    """Do what the planner says until it stops asking."""
    url = f"/api/cases/{case['id']}"
    client.post(f"{url}/safety", json={"confirm": True})
    while case["verdict"]["state"] == "open":
        test = case["next"][0]
        read = client.post(f"{url}/measure", json={"test_id": test["id"]}).json()
        case = client.post(f"{url}/clues", json={"test_id": test["id"], "value": read["value"]}).json()
    return case


def test_boards_and_geometry(client):
    boards = client.get("/api/boards").json()
    assert [b["difficulty"] for b in boards] == [1, 2, 3]
    for b in boards:
        view = client.get(f"/api/boards/{b['id']}").json()
        assert len(view["parts"]) == b["parts"] and view["tracks"] and view["source"]["licence"]
    assert client.get("/api/boards/nope").status_code == 404


def test_a_whole_practice_case(client):
    case = play(client, start(client))
    accept = case["verdict"]["state"] == "solved"
    done = client.post(f"/api/cases/{case['id']}/verdict", json={"accept": accept}).json()
    assert done["closed_at"] and done["outcome"]["truth"]["label"] and done["outcome"]["lesson"]
    assert done["outcome"]["tests_used"] == len(done["clues"]) == done["outcome"]["planner_tests"]
    assert done["next"] == [] and done["tests"] == []
    assert client.get("/api/cases").json()[0]["id"] == case["id"]
    again = client.post(f"/api/cases/{case['id']}/clues", json={"test_id": "V:+5V"})
    assert again.status_code == 409 and "closed" in again.json()["detail"]


def test_the_hidden_fault_never_leaves_the_server_early(client):
    for _ in range(5):
        case = start(client, "stm32-mini")
        saved = client.db.get(case["id"])["body"]
        assert saved["truth"]["seed"]
        texts = [json.dumps(case), client.get(f"/api/cases/{case['id']}").text, client.get("/api/cases").text]
        for text in texts:
            assert "truth" not in text and str(saved["truth"]["seed"]) not in text
        assert case["outcome"] is None


def test_powered_tests_wait_for_the_safety_note(client):
    case = start(client)
    url = f"/api/cases/{case['id']}"
    for path in ("measure", "clues"):
        refused = client.post(f"{url}/{path}", json={"test_id": "V:+5V", "value": 5})
        assert refused.status_code == 409 and "safety" in refused.json()["detail"]
    assert client.post(f"{url}/measure", json={"test_id": "R:+5V"}).status_code == 200
    assert client.post(f"{url}/safety", json={"confirm": True}).json()["safety"]["confirmed"]
    assert client.post(f"{url}/measure", json={"test_id": "V:+5V"}).status_code == 200


def test_repair_mode_uses_the_persons_own_readings(client):
    body = {"board": "stm32-mini", "mode": "repair", "symptoms": ["dark"]}
    case = client.post("/api/cases", json=body).json()
    url = f"/api/cases/{case['id']}"
    assert not case["simulated"]
    assert client.post(f"{url}/measure", json={"test_id": "D:D1"}).status_code == 409
    case = client.post(f"{url}/clues", json={"test_id": "D:D1", "value": None}).json()
    assert case["clues"][0]["display"] == "OL" and case["clues"][0]["value"] is None
    assert not case["clues"][0]["ok"]
    d1 = next(s for s in case["suspects"] if s["part"] == "D1")
    assert d1["evidence"][0]["bits"] > 0 and d1["evidence"][0]["expected"] == "OL"
    assert client.delete(f"{url}/clues/last").json()["clues"] == []
    assert client.delete(f"{url}/clues/last").status_code == 409
    closed = client.post(f"{url}/verdict", json={"accept": False}).json()
    assert closed["outcome"]["truth"] is None and closed["outcome"]["correct"] is None
    assert client.get("/api/cases").json() == []  # real repairs stay private


@pytest.mark.parametrize(
    ("body", "status"),
    [
        ({"test_id": "V:nope", "value": 1}, 422),
        ({"test_id": "R:R3", "value": -4}, 422),
        ({"test_id": "R:R3", "value": "lots"}, 422),
        ({"test_id": "R:R3", "value": "nan"}, 422),
        ({"test_id": "R:R3"}, 201),
    ],
)
def test_bad_readings_get_a_sentence(client, body, status):
    case = client.post("/api/cases", json={"board": "stm32-mini", "mode": "repair", "symptoms": ["dark"]}).json()
    answer = client.post(f"/api/cases/{case['id']}/clues", json=body)
    assert answer.status_code == status
    if status == 422:
        assert isinstance(answer.json()["detail"], str)


def test_the_same_reading_is_not_counted_twice(client):
    case = client.post("/api/cases", json={"board": "stm32-mini", "mode": "repair", "symptoms": ["dark"]}).json()
    url = f"/api/cases/{case['id']}/clues"
    assert client.post(url, json={"test_id": "R:R3", "value": 1500}).status_code == 201
    assert client.post(url, json={"test_id": "R:R3", "value": 1500}).status_code == 409


def test_mains_devices_and_empty_cases_are_turned_away(client):
    mains = client.post("/api/cases", json={"board": "stm32-mini", "mode": "repair", "text": "my 230V kettle died"})
    assert mains.status_code == 422 and "mains" in mains.json()["detail"]
    empty = client.post("/api/cases", json={"board": "stm32-mini", "mode": "repair"})
    assert empty.status_code == 422


def test_verdict_cannot_be_confirmed_before_there_is_one(client):
    case = start(client)
    assert client.post(f"/api/cases/{case['id']}/verdict", json={"accept": True}).status_code == 409


def test_the_case_goes_on_when_the_coach_breaks(client, monkeypatch):
    monkeypatch.setattr(routes.coaching, "_call", lambda *_: None)
    case = start(client)
    coach = client.post(f"/api/cases/{case['id']}/coach", json={"moment": "next"}).json()
    assert coach["text"] and coach["source"] == "rule-based"
    assert client.post(f"/api/cases/{case['id']}/clues/parse", json={"text": "3v3 is 0"}).json()["ok"] is False
    assert client.post(f"/api/cases/{case['id']}/challenge", json={"text": "U99 is dead"}).status_code == 503


def test_unknown_case_and_route(client):
    assert client.get("/api/cases/nope").status_code == 404
    assert client.get("/api/what").status_code == 404
