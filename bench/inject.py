"""Make benchmark cases: simulated boards with one hidden fault each.

Tune seeds are for development. Held-out seeds are only for publishing: nobody looks at them while changing the
engine. A tenth of the cases have a fault the engine has never heard of, where "not solved" is the right answer.
"""

from __future__ import annotations

from collections.abc import Iterator

from backend.engine.bench import Bench, Truth, draw_truth
from backend.engine.model import BoardModel

FIRST_SEED = {"tune": 0, "heldout": 1_000_000}
# (share of probe placements that miss the pad, how far parts and the meter drift compared with normal)
CONDITIONS = {"normal": (0.02, 1.0), "rough": (0.06, 3.0)}


def cases(model: BoardModel, split: str, count: int, condition: str = "normal") -> Iterator[tuple[Truth, Bench]]:
    for i in range(count):
        truth = draw_truth(model, FIRST_SEED[split] + i, listed=i % 10 != 9)
        yield truth, Bench(model, truth, *CONDITIONS[condition])
