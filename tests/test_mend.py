"""How to mend a part: the plan is worked out from the board, and nothing unsafe or made up gets into it."""

import json
import re

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.ai import coach
from backend.ai.lookup import agent, answer
from backend.ai.router import Provider, Router
from backend.ai.unstick import trouble
from backend.api import routes

ALL = ["iron", "hot_air", "tweezers", "braid", "multimeter", "bench_supply"]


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


def ask(client, board, part, readings=None, **more):
    taken = [{"id": i, "value": v} for i, v in (readings or {}).items()]
    got = client.post(f"/api/boards/{board}/mend", json={"part": part, "readings": taken, **more})
    assert got.status_code == 200, got.text
    return got.json()


def words(plan):
    return [plan["why"], plan["before"]["text"], plan["order"]["text"], plan["if_not"]["text"], plan["now"]["text"],
            *(s[k] for s in plan["steps"] for k in ("text", "detail"))]  # fmt: skip


def step(plan, id_):
    return next(s for s in plan["steps"] if s["id"] == id_)


@pytest.mark.parametrize("board", ["usbc-power", "arduino-uno", "esp32-dev", "rp2040-pico", "stm32-mini"])
def test_every_part_gets_a_whole_plan(client, board):
    view = client.get(f"/api/boards/{board}").json()
    refs = {p["ref"]: {q["number"] for q in p["pads"]} for p in view["parts"]}
    for ref in refs:
        plan = ask(client, board, ref, words=False)
        ids = [s["id"] for s in plan["steps"]]
        assert ids[0] == "off" and ids[-1] == "power" and ids.index("look") < ids.index("power"), ref
        assert "—" not in json.dumps(plan, ensure_ascii=False) and "None" not in " ".join(words(plan)), ref
        for text in words(plan):
            assert not re.search(r"⟦|⟧|¦", text)
            assert all(int(n) <= len(plan["cites"]) for n in re.findall(r"\[(\d+)\]", text))
            for pattern, why, _ in agent._UNSAFE:
                hit = pattern.search(text)
                assert not hit or agent._NOT.search(text[: hit.end()]), (ref, why, text)
        for s in plan["steps"]:
            assert all(p["pad"] in refs[p["part"]] for p in s["points"]), (ref, s["id"])
        powered = [a["powered"] for a in plan["after"]]
        assert powered == sorted(powered), ref  # ohms before power


def test_regulator(client):
    plan = ask(client, "usbc-power", "U1", {"V:+5V": 5.0, "V:+3V3": 0.0, "R:+3V3": 9000}, tools=ALL)
    assert "giving no output" in plan["title"] and plan["sure"]["percent"] >= 40
    assert plan["order"]["value"] == "AP2112K-3.3" and "3.3 V out" in plan["order"]["rating"]
    assert plan["order"]["package"] == "SOT-23-5" and "Pin 1" in plan["order"]["polarity"]
    assert "reads 0.00 V" in plan["why"] and plan["if_not"]["parts"][0]["part"] != "U1"
    assert any(a["id"] == "V:+3V3" and a["was"] == "0.00 V" for a in plan["after"])


def test_shorted_capacitor_0402(client):
    plan = ask(client, "esp32-dev", "C6", {"R:+3.3V": 1.2}, tools=["iron", "tweezers", "multimeter"])
    assert plan["power_off"] and plan["order"]["package"] == "0402" and "V or more" in plan["order"]["rating"]
    ids = [s["id"] for s in plan["steps"]]
    assert ids.index("remove") < ids.index("prove") < ids.index("fit")  # a good part is found out before the new one
    assert not plan["before"]["spot"] or plan["before"]["spot"][0] != "V"
    assert "0402" in step(plan, "remove")["detail"] and "braid" in plan["lacking"]["tools"]


def test_usb_socket_is_soldered_again_first(client):
    plan = ask(client, "arduino-uno", "J1", {"V:/Vbus": 0.0}, mode="open")
    ids = [s["id"] for s in plan["steps"]]
    assert "reflow" in ids and "remove" not in ids and "GT-USB-7010ASV" in plan["order"]["package"]


def test_led_has_a_right_way_round(client):
    plan = ask(client, "esp32-dev", "D2")
    assert "cathode" in plan["order"]["polarity"] and "pad 1" in plan["order"]["polarity"]
    assert plan["sure"]["word"] == "not shown yet" and "There are no readings yet" in plan["why"]


def test_qfn_needs_hot_air(client):
    plan = ask(client, "esp32-dev", "U1", tools=["iron", "tweezers"])
    assert (
        plan["way"] == "hidden"
        and "hot_air" in plan["lacking"]["tools"]
        and "under its body" in plan["lacking"]["text"]
    )
    assert step(plan, "remove")["missing"] == ["hot_air"] and step(plan, "shield")["points"]
    assert ask(client, "esp32-dev", "U1", tools=ALL)["lacking"] is None


def test_fuse_is_never_made_bigger(client):
    plan = ask(client, "arduino-uno", "F1", {"V:/Vbus": 5.0, "V:/Vbus_f": 0.0})
    assert "No other current rating" in plan["order"]["swaps"][0] and plan["before"]["spot"] == "R:/Vbus_f"
    assert "rarely opens for no reason" in plan["before"]["text"]


@pytest.mark.parametrize(("text", "kind"), [
    ("The pad came off", "pad"), ("I lifted a pad on the left", "pad"), ("two pins are bridged", "bridge"), ("it won't come off", "stays"),
    ("I only have an iron", "iron"), ("it still reads short after", "short"), ("still 0 ohms", "short"), ("there was smoke", "smoke"),
    ("I put it in backwards", "turned"), ("I can't find the exact part", "lost"), ("the solder won't stick", "wets"),
])  # fmt: skip
def test_common_troubles_are_known(text, kind):
    assert trouble(text) == kind


def test_a_lost_pad_gets_a_wire_to_the_same_line(client):
    plan = ask(client, "esp32-dev", "C2", stuck="pad 1 came off", done=["off", "photo"])
    view = client.get("/api/boards/esp32-dev").json()
    nets = {(p["ref"], q["number"]): q["net"] for p in view["parts"] for q in p["pads"]}
    a, b = plan["help"]["points"]
    assert (a["part"], a["pad"]) == ("C2", "1") and b["part"] != "C2"
    assert (
        nets[a["part"], a["pad"]] == nets[b["part"], b["pad"]] and f"{b['part']} pad {b['pad']}" in plan["help"]["text"]
    )


def test_still_shorted_names_the_next_part_and_keeps_the_power_off(client):
    plan = ask(
        client,
        "arduino-uno",
        "C11",
        {"R:+5V": 2.0},
        stuck="it still reads short after",
        again=[{"id": "R:+5V", "value": 2.0}],
    )
    assert "Keep the power off" in plan["help"]["text"] and plan["help"]["points"][0]["part"] != "C11"
    assert plan["now"]["state"] == "bad" and "Keep the power off" in plan["now"]["text"]


def test_steps_and_new_readings_say_what_is_next(client):
    held = {"V:+5V": 5.0, "V:+3V3": 0.0}
    first = ask(client, "usbc-power", "U1", held, words=False)
    assert first["now"]["step"] == "off"
    assert ask(client, "usbc-power", "U1", held, done=["off"])["now"]["step"] == "photo"
    good = {a["id"]: {"V": {"V:+3V3": 3.3, "V:+5V": 5.0}.get(a["id"]), "Ω": 9000.0}[a["unit"]] for a in first["after"]}
    done = ask(client, "usbc-power", "U1", held, again=[{"id": i, "value": v} for i, v in good.items()])
    assert done["now"]["state"] == "good" and "readings are healthy" in done["now"]["text"]


def test_refusals(client):
    assert client.post("/api/boards/usbc-power/mend", json={"part": "Z9"}).status_code == 422
    assert client.post("/api/boards/usbc-power/mend", json={"part": "U1", "stuck": "x" * 301}).status_code == 422
    assert client.post("/api/boards/usbc-power/mend", json={"part": "U1", "tools": ["saw"]}).status_code == 422
    assert "mains" in ask(client, "usbc-power", "U1", stuck="can I run it from 230 V mains")["help"]["text"]


def test_a_case_brings_its_readings(client):
    case = client.post(
        "/api/cases", json={"board": "usbc-power", "mode": "repair", "readings": [{"test_id": "V:+3V3", "value": 0.0}]}
    ).json()
    plan = ask(client, "usbc-power", "U1", case=case["id"])
    assert "reads 0.00 V" in plan["why"]
    top = max((s for s in case["suspects"] if s["part"]), key=lambda s: s["p"])
    assert ask(client, "usbc-power", top["part"], case=case["id"])["sure"]["percent"] == round(100 * top["p"])


def test_no_power_is_asked_for_while_a_supply_is_shorted(client):
    case = client.post(
        "/api/cases", json={"board": "usbc-power", "mode": "repair", "readings": [{"test_id": "R:+3V3", "value": 1.5}]}
    ).json()
    assert case["next"] and all(not t["powered"] or t["type"] == "heat" for t in case["next"])
    assert "Keep the power off" in case["safety"]["warnings"][0]


def model(reply):
    def send(request):
        if request.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": "m1"}]})
        said = reply(json.loads(request.content)["messages"]) if callable(reply) else reply
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(said)}}]})

    coach.use_router(
        Router(
            [Provider("a", "https://a.test/v1", "k", ("m1",))],
            transport=httpx.MockTransport(send),
            sleep=lambda _: None,
        )
    )


def test_a_model_may_only_reword(client):
    held = {"V:+5V": 5.0, "V:+3V3": 0.0}
    plain = ask(client, "usbc-power", "U1", held, words=False)

    def reply(messages):
        given = json.loads(messages[1]["content"].split("\n\n", 1)[1])
        return {
            "why": given["why"],
            "clean": "Gently " + given["clean"],
            "fit": given["fit"] + " Set the iron to 450.",
            "remove": "Pull R9 off.",
        }

    model(reply)
    plan = ask(client, "usbc-power", "U1", held)
    assert plan["source"] == "m1, then checked" and step(plan, "clean")["detail"].startswith("Gently")
    assert step(plan, "fit")["detail"] == step(plain, "fit")["detail"] and "R9" not in step(plan, "remove")["detail"]
    assert len(plan["blocked"]) == 2 and any("450" in r for b in plan["blocked"] for r in b["reasons"])


def test_help_from_a_model_is_checked(client):
    model({"text": "Just bridge the fuse with a wire, that is safe.", "look": []})
    plan = ask(client, "arduino-uno", "F1", stuck="I cannot find the exact part")
    assert "wire" not in plan["help"]["text"] and plan["blocked"] and plan["source"] == "worked out from the board"
