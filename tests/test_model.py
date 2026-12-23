import pytest
from conftest import BOARD_IDS

from backend.engine.model import OL, Fault, load_model, show


@pytest.fixture(scope="module")
def models():
    return {b: load_model(b) for b in BOARD_IDS}


@pytest.mark.parametrize("board_id", BOARD_IDS)
def test_a_healthy_board_reads_inside_every_hand_written_range(models, board_id):
    model = models[board_id]
    readings = model.readings()
    wrong = {t.id: readings[t.id] for t in model.tests.values() if not t.is_healthy(readings[t.id])}
    assert wrong == {}


@pytest.mark.parametrize("board_id", BOARD_IDS)
def test_facts_only_name_things_on_the_board(models, board_id):
    model = models[board_id]
    parts, nets = set(model.board.parts), set(model.board.nets)
    assert set(model.facts["jobs"]) == parts
    assert set(model.fault_list["faults"]) <= parts
    assert set(model.facts["power"] + model.facts["ground"]) <= nets
    assert set(model.facts["net_labels"]) <= nets
    for test in model.tests.values():
        for point in model.points(test):
            assert model.board.parts[point["part"]].pad(point["pad"]).net == point["net"]


# (board, fault, test, hand-worked reading, tolerance)
BY_HAND = [
    ("usbc-power", Fault("U1", "dead"), "V:+3V3", 0.0, 0.02),
    ("usbc-power", Fault("U1", "dead"), "V:+5V", 5.0, 0.05),
    ("usbc-power", Fault("R1", "open", OL), "V:+5V", 0.0, 0.02),  # the charger never switches on
    ("usbc-power", Fault("R1", "open", OL), "V:+5V@flip", 5.0, 0.05),  # the other way up it uses R2
    ("usbc-power", Fault("C2", "short", 1.0), "V:+3V3", 0.6, 0.02),  # 0.6 A limit * 1 ohm
    ("usbc-power", Fault("J2", "open_2", OL), "V:J2.2", 0.0, 0.02),
    ("usbc-power", Fault("J2", "open_2", OL), "V:+3V3", 3.3, 0.05),
    ("stm32-mini", Fault("D1", "open", OL), "V:/PWR_LED_K", 0.0, 0.02),  # R3 pulls it to ground
    ("stm32-mini", Fault("C8", "short", 1.0), "V:/NRST", 0.0, 0.02),
    ("stm32-mini", Fault("SW1", "stuck"), "V:/BOOT0", 3.3, 0.05),
    ("stm32-mini", Fault("FB1", "open", OL), "V:+3.3VA", 0.0, 0.02),
    ("stm32-mini", Fault("C11", "short", 1.0), "V:VBUS", 1.5, 0.05),  # 1.5 A limit * 1 ohm
    ("stm32-breakout", Fault("R3", "wrong", 10), "R:R3", 15000, 100),
    ("stm32-breakout", Fault("RST", "stuck"), "R:/NRST", 0.1, 0.05),
]


@pytest.mark.parametrize(("board_id", "fault", "test", "reading", "within"), BY_HAND)
def test_fault_readings_match_hand_arithmetic(models, board_id, fault, test, reading, within):
    assert models[board_id].readings(fault)[test] == pytest.approx(reading, abs=within)


def test_symptoms_follow_from_the_physics(models):
    mini = models["stm32-mini"]

    def seen(fault):
        r = mini.readings(fault)
        return {t.target for t in mini.tests.values() if t.type == "visual" and r[t.id] == "yes"}

    assert seen(None) == set()
    assert seen(Fault("D1", "open", OL)) == {"dark"}
    assert seen(Fault("R2", "open", OL)) == {"no_usb"}
    assert {"dark", "no_run", "no_usb", "hot"} == seen(Fault("C12", "short", 1.0))


@pytest.mark.parametrize(
    ("value", "unit", "text"),
    [(3.3, "V", "3.30 V"), (OL, "Ω", "OL"), (0.3, "Ω", "0.3 Ω"), (1500, "Ω", "1.50 kΩ"), (5100, "Ω", "5.10 kΩ"),
     (10000, "Ω", "10.0 kΩ"), (2.2e6, "Ω", "2.20 MΩ")],
)  # fmt: skip
def test_meter_display(value, unit, text):
    assert show(value, unit) == text
