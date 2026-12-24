"""The board library: every card opens, says where it is from, and the finder works on it."""

import json

import pytest

from backend.engine.bench import Bench, draw_truth
from backend.engine.hypotheses import Predictions
from backend.engine.planner import run_alone
from backend.store import library

CARDS = library.index()
OPEN = ("CC-BY-SA", "CC-BY-4.0", "CC0-1.0", "CERN-OHL", "MIT", "BSD", "Apache-2.0", "GPL", "TAPR", "Unlicense")
KINDS = {
    "Development board", "Power board", "Charger", "USB adapter", "Sensor board", "Motor driver", "Display board",
    "Radio board", "Other",
}  # fmt: skip


def test_the_index_and_the_files_agree():
    files = {f.stem for f in library.LIBRARY.glob("*.json")} - {"index"}
    assert {c["id"].removeprefix("lib-") for c in CARDS} == files and len(CARDS) == len(files) >= 50
    assert len({c["name"] for c in CARDS}) == len(CARDS)
    assert (library.LIBRARY / "index.json").stat().st_size < 700_000
    assert sum(f.stat().st_size for f in library.LIBRARY.rglob("*") if f.is_file()) < 25_000_000


@pytest.mark.parametrize("card", CARDS, ids=lambda c: c["id"])
def test_every_board_opens(card):
    kept = json.loads((library.LIBRARY / f"{card['id'].removeprefix('lib-')}.json").read_text("utf-8"))
    about, plan = kept["about"], kept["plan"]
    assert about["licence"].startswith(OPEN) and "NC" not in about["licence"] and "ND" not in about["licence"]
    assert about["commit"] in about["url"] and about["url"].startswith("https://github.com/") and about["path"]
    assert card["kind"] in KINDS and card["mask"] in ("green", "blue", "black") and card["blurb"].endswith(".")
    model = library.model_from(kept, card["id"])
    assert plan["ground"] in model.board.nets and plan["net"] in model.board.nets
    assert plan["part"] in model.board.parts and 2.5 <= plan["volts"] <= 13
    assert len(model.board.parts) == card["parts"] and card["suspects"] >= 6
    now = model.on_circuit(None, lambda _: 1.0, model.off_circuit().resistances()).solve()
    for r in plan["regulators"]:
        assert now.v(r["out"]) == pytest.approx(r["volts"], rel=0.05)


@pytest.mark.parametrize("card", CARDS[:: max(1, len(CARDS) // 6)][:6], ids=lambda c: c["id"])
def test_a_hidden_fault_is_found(card):
    model = library.open_board(card["id"])
    pred, found = Predictions(model), 0
    for seed in range(5):
        truth = draw_truth(model, seed)
        _, said = run_alone(pred, truth.symptoms, Bench(model, truth).read)
        found += said.part == truth.part
    assert found >= 4
