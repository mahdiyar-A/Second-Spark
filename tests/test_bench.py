import pytest

from backend.engine.hypotheses import Predictions
from backend.engine.model import load_model
from bench.inject import FIRST_SEED, cases
from bench.run import interval, play, summary


def test_splits_do_not_overlap():
    assert FIRST_SEED["heldout"] - FIRST_SEED["tune"] > 100_000


def test_one_case_in_ten_is_outside_the_list():
    model = load_model("stm32-mini")
    assert [t.listed for t, _ in cases(model, "tune", 20)].count(False) == 2


@pytest.mark.parametrize(("hits", "total", "text"), [(0, 0, "none"), (50, 100, "50.0% (40.4% to 59.6%)")])
def test_interval(hits, total, text):
    assert interval(hits, total) == text


def test_a_short_run_meets_the_limit_for_wrong_verdicts():
    results = play(Predictions(load_model("usbc-power")), "tune", 30)
    assert summary(results)["cases"] == "30"
    assert sum(r.state == "solved" and not r.right for r in results) <= 1
