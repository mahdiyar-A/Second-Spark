import ast
import random
from pathlib import Path

import numpy as np
import pytest
from conftest import BOARD_IDS

import backend.engine
from backend.engine import safety
from backend.engine.bench import Bench, Truth, draw_truth
from backend.engine.hypotheses import Predictions
from backend.engine.model import OL, load_model
from backend.engine.planner import decide, expected_gain, plan, run_alone
from backend.engine.update import HINT_CAP, Case, Clue, by_part, evidence_bits, posterior


@pytest.fixture(scope="module")
def preds():
    return {b: Predictions(load_model(b)) for b in BOARD_IDS}


def test_the_engine_never_imports_the_language_side_or_the_network():
    folder = Path(backend.engine.__file__).parent
    for file in [*folder.glob("*.py"), *(folder.parent / "board").glob("*.py")]:
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else (
                [node.module or ""] if isinstance(node, ast.ImportFrom) else [])  # fmt: skip
            for name in names:
                assert not name.startswith(("backend.ai", "backend.api", "httpx", "requests", "urllib", "socket")), file


@pytest.mark.parametrize("board_id", BOARD_IDS)
def test_probabilities_add_up_and_include_the_unknown(preds, board_id):
    pred = preds[board_id]
    p = posterior(pred, Case(tuple(pred.model.symptoms)[:1]))
    assert p.sum() == pytest.approx(1) and (p > 0).all()
    assert by_part(pred, p)[None] > 0


@pytest.mark.parametrize("board_id", BOARD_IDS)
def test_no_readings_means_no_verdict(preds, board_id):
    pred = preds[board_id]
    for symptom in pred.model.symptoms:
        assert decide(pred, Case((symptom,))).state == "open"


@pytest.mark.parametrize("board_id", BOARD_IDS)
def test_every_listed_fault_with_a_symptom_is_solved_on_a_clean_bench(preds, board_id):
    pred = preds[board_id]
    model = pred.model
    missed = []
    for h in pred.hypotheses:
        size = pred._sizes(h)[0]
        bench = Bench(model, Truth(h.part, h.mode, size, 1, ""))
        if not bench.seen:
            continue  # nobody would notice this one
        _, result = run_alone(pred, (sorted(bench.seen)[0],), bench.read)
        if result.part != h.part:
            missed.append((h.part, h.mode, result.state, result.part, result.remaining))
    assert all(state == "not_solved" and part in left for part, _, state, _, left in missed), missed
    assert len(missed) <= 2, missed


@pytest.mark.parametrize("board_id", BOARD_IDS)
def test_one_missed_pad_cannot_convict(preds, board_id):
    """Any single 0 V or OL reading on an otherwise untested board must leave the case open."""
    pred = preds[board_id]
    for test in pred.model.tests.values():
        if test.choices:
            continue
        slip = 0.0 if test.type == "voltage" else OL
        for symptom in pred.model.symptoms:
            result = decide(pred, Case((symptom,), (Clue(test.id, slip),)))
            assert result.state != "solved", (symptom, test.id, result)


def test_a_verdict_needs_a_reading_on_the_part_itself(preds):
    pred = preds["stm32-mini"]
    # Everything except the light itself checks out, so D1 is suspected only by elimination.
    readings = {"S:no_run": "no", "S:no_usb": "no", "S:hot": "no", "R:R3": 1500.0, "V:+3.3V": 3.3, "R:R2": 1500.0}
    case = Case(("dark",), tuple(Clue(t, v) for t, v in readings.items()))
    p = by_part(pred, posterior(pred, case))
    assert max(p, key=p.get) == "D1" and decide(pred, case).state == "open"
    assert plan(pred, case)[0].test.id == "D:D1"
    solved = Case(case.symptoms, (*case.clues, Clue("D:D1", OL)))
    result = decide(pred, solved)
    assert (result.state, result.part, result.mode) == ("solved", "D1", "open")


def test_evidence_can_overturn_the_strongest_hint(preds):
    pred = preds["stm32-mini"]
    clues = (Clue("S:no_run", "no"), Clue("D:D1", OL), Clue("R:R3", 1490.0))
    hinted = Case(("dark",), clues, {"R3": 1e9, "D1": 0.0})
    assert by_part(pred, posterior(pred, hinted))["D1"] > 0.9
    before = by_part(pred, posterior(pred, Case(("dark",))))
    after = by_part(pred, posterior(pred, Case(("dark",), hints={"R3": 1e9})))
    assert after["R3"] / before["R3"] <= HINT_CAP + 1e-9


def test_evidence_points_the_right_way(preds):
    pred = preds["stm32-mini"]
    case = Case(("dark",), (Clue("D:D1", OL), Clue("R:R3", 1500.0)))
    against_d1, _ = evidence_bits(pred, case, "D1")
    _, for_r3 = evidence_bits(pred, case, "R3")
    assert against_d1 > 2 and for_r3 < -2


def test_order_of_clues_does_not_matter(preds):
    pred = preds["stm32-breakout"]
    clues = [Clue("V:VBUS", 5.02), Clue("R:+3.3V", 1.4), Clue("H:+3.3V", "C6"), Clue("R:/BOOT0", 9900.0)]
    a = posterior(pred, Case(("hot",), tuple(clues)))
    random.Random(1).shuffle(clues)
    assert np.allclose(a, posterior(pred, Case(("hot",), tuple(clues))))


def test_a_healthy_looking_board_ends_in_not_solved(preds):
    pred = preds["stm32-mini"]
    truth = draw_truth(pred.model, 5, listed=False)
    case, result = run_alone(pred, truth.symptoms, Bench(pred.model, truth).read)
    assert result.state == "not_solved" and "cannot see" in result.reason
    assert len(case.clues) <= 14


@pytest.mark.parametrize("board_id", BOARD_IDS)
def test_planner_never_repeats_a_test_and_gains_are_sane(preds, board_id):
    pred = preds[board_id]
    symptom = next(iter(pred.model.symptoms))
    case = Case((symptom,), (Clue("V:" + pred.model.facts["power"][0], 5.0),))
    plans = plan(pred, case)
    assert not {x.test.id for x in plans} & {case.clues[0].test_id, f"S:{symptom}"}
    p = posterior(pred, case)
    entropy = -sum(v * np.log2(v) for v in by_part(pred, p).values() if v > 0)
    assert all(0 <= expected_gain(pred, p, x.test.id) <= entropy + 0.3 for x in plans)


def test_planner_needs_fewer_clues_than_random_order(preds):
    pred, planned, random_order = preds["stm32-mini"], 0, 0
    for seed in range(25):
        truth = draw_truth(pred.model, seed)
        bench, r = Bench(pred.model, truth), random.Random(seed)
        planned += len(run_alone(pred, truth.symptoms, bench.read)[0].clues)
        by_chance = run_alone(pred, truth.symptoms, bench.read, lambda _, plans, r=r: r.choice(plans).test.id)
        random_order += len(by_chance[0].clues)
    assert planned < 0.7 * random_order


def test_the_bench_is_repeatable_but_not_the_same_as_the_engine(preds):
    model = preds["stm32-mini"].model
    truth = draw_truth(model, 3)
    first, again = Bench(model, truth), Bench(model, truth)
    assert all(first.read(t) == again.read(t) for t in model.tests)
    assert any(first.read(t) != v for t, v in model.readings().items())


@pytest.mark.parametrize(
    "text",
    ["my microwave is dead", "the mains lead sparks", "It plugs into 230V", "240 volts comes in", "wall outlet", "PSU"],
)
def test_mains_devices_are_refused(text):
    assert safety.refuse(text)


@pytest.mark.parametrize("text", ["USB board is dead", "no 3.3 V", "reads 0.23 V", "it plugs into my laptop"])
def test_ordinary_boards_are_not_refused(text):
    assert safety.refuse(text) is None


def test_battery_warning_only_when_it_matters():
    assert safety.BATTERY in safety.warnings("it has a lithium battery")
    assert safety.BATTERY not in safety.warnings("no light")
