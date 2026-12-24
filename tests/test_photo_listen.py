"""Reading a photo of a board, and turning somebody's own words into signs and readings. The models are fakes."""

import json

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.ai import coach
from backend.ai.lookup import answer
from backend.ai.router import Provider, Router, providers_from_env
from backend.api import bench, routes

PICTURE = "data:image/jpeg;base64,/9j/4AAQ"


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    monkeypatch.setenv("SECOND_SPARK_OUTSIDE", "off")
    answer._calls.clear()
    coach.use_router(Router([]))
    yield
    coach.use_router(None)


@pytest.fixture(scope="module")
def client():
    return TestClient(routes.app)


def model(reply, sight=("eye",)):
    sent = []

    def answers(request):
        if request.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": "m1"}, {"id": "eye"}]})
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(reply)}}]})

    coach.use_router(Router([Provider("a", "https://a.test/v1", "k", ("m1",), sight=sight)],
                            transport=httpx.MockTransport(answers), sleep=lambda _: None))  # fmt: skip
    return sent


def photo(client, image=PICTURE):
    return client.post("/api/library/photo", json={"image": image})


def test_a_photo_goes_to_a_model_that_can_see_and_finds_the_board(client):
    sent = model(
        {
            "board": True,
            "name": "Feather M0",
            "chips": [{"marking": "ATSAMD21G18", "is": "chip"}, {"marking": "SPX3819-3.3", "is": "regulator"}],
            "colour": "Black",
            "plug": "micro usb",
            "lights": 2,
        }
    )
    said = photo(client).json()
    assert sent[0]["model"] == "eye" and sent[0]["messages"][1]["content"][1]["image_url"]["url"] == PICTURE
    assert said["matches"] and all("ATSAMD21G18" in m["why"] or "name" in m["why"] for m in said["matches"])
    assert "Feather M0" in said["matches"][0]["name"]
    assert said["draft"]["makers"] == [{"marking": "SPX3819-3.3", "into": 5.0, "out": 3.3}]
    assert said["draft"]["plug"] == "Micro USB" and said["draft"]["chips"] == ["ATSAMD21G18"]


def test_the_labels_of_parts_tell_sister_boards_apart(client):
    model({"chips": [{"marking": "ATSAMD21G18"}], "prints": ["R12", "C14", "U5", "U6"]})
    first = photo(client).json()["matches"][0]["id"]
    held = [
        set(routes.model_of(c["id"]).board.parts) & {"R12", "C14", "U5", "U6"}
        for c in bench._shelf()
        if "samd21" in str(c["chip"]).lower()
    ]
    assert len(set(routes.model_of(first).board.parts) & {"R12", "C14", "U5", "U6"}) == max(map(len, held))


def test_a_board_nobody_knows_gets_a_map_and_no_match(client):
    model({"chips": [{"marking": "XYZ9999QQ"}], "prints": ["LAMP CONTROL V2", "the"], "colour": "green"})
    said = photo(client).json()
    assert said["matches"] == [] and said["draft"]["chips"] == ["XYZ9999QQ"]


@pytest.mark.parametrize(
    "reply",
    [
        {"chips": "none", "prints": 5, "marks": [3], "lights": "many", "name": None},
        {
            "chips": [{"marking": "<script>alert(1)</script>" * 9}, 7],
            "marks": [{"what": "\x00burnt", "where": []}],
            "lights": 99,
        },
    ],
)
def test_odd_replies_are_made_tidy(client, reply):
    model(reply)
    said = photo(client).json()
    assert "<" not in json.dumps(said["seen"]) and said["seen"]["lights"] <= 4
    assert all(len(c["marking"]) <= 40 for c in said["seen"]["chips"])


def test_no_model_with_eyes_says_so(client):
    assert photo(client).status_code == 503
    model({"chips": []}, sight=())
    assert photo(client).status_code == 503


def test_only_small_pictures_are_taken_and_a_cat_is_no_board(client):
    model({"board": False, "chips": []})
    assert photo(client).status_code == 422
    for image in ("https://example.com/a.jpg", "data:text/html;base64,AAAA", "data:image/png;base64,<x>"):
        assert photo(client, image).status_code == 422


def test_free_services_only_use_free_models_that_see():
    found = providers_from_env({"OPENROUTER_API_KEY": "k", "GROQ_API_KEY": "k"})
    assert all(p.sight for p in found)
    assert all(m.endswith(":free") for p in found if p.name == "openrouter" for m in p.sight)


def listen(client, board, text):
    return client.post(f"/api/boards/{board}/listen", json={"text": text}).json()


def test_words_become_signs_and_readings_without_a_model(client):
    said = listen(
        client, "esp32-dev", "The power light is off and the 3.3 V rail only reads 0.4 V. 5 V from USB is 5.02 V"
    )
    assert {r["id"]: r["value"] for r in said["readings"]} == {"V:+3.3V": 0.4, "V:VBUS": 5.02}
    assert [s["id"] for s in said["signs"]] == ["dark"]


def test_a_model_picks_signs_only_from_the_list_and_never_a_reading(client):
    model({"signs": ["no_usb", "made_up"], "about": "aliens landed on it", "readings": [{"id": "V:VBUS", "value": 9}]})
    said = listen(client, "esp32-dev", "my laptop ignores the thing since I dropped it")
    assert [s["id"] for s in said["signs"]] == ["no_usb"] and said["readings"] == [] and said["about"] == ""


def test_a_model_may_not_guess_heat_that_nobody_mentioned(client):
    model({"signs": ["no_usb", "hot"], "about": ""})
    said = listen(client, "esp32-dev", "my laptop ignores it since I dropped it")
    assert [s["id"] for s in said["signs"]] == ["no_usb"]
