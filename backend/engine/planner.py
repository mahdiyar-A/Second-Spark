"""Choose the next clue: the test expected to settle the most doubt for the least time and risk."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .hypotheses import Predictions
from .model import Test, Value, show
from .update import (
    MIN_MEASUREMENTS,
    SUPPORT_BITS,
    Case,
    Clue,
    Verdict,
    by_part,
    has_support,
    measurements,
    posterior,
    verdict,
)

WORTH_BITS = 0.03  # below this a test would hardly change anything
MAX_CLUES = 14
LEADING_AT = 0.80


@dataclass(frozen=True)
class Plan:
    test: Test
    gain: float
    confirms: str | None = None  # the leading suspect this test would check directly


def expected_gain(pred: Predictions, p: np.ndarray, test_id: str) -> float:
    """Expected drop in uncertainty, in bits, about WHICH PART is at fault."""
    like, which = pred.outcomes[test_id]
    joint = like * p  # outcome x hypothesis
    overall = joint.sum(axis=1)
    per_part = np.stack([np.bincount(pred.part_of, row, len(pred.parts)) for row in joint[:, :-1]])
    weight = np.bincount(pred.part_of, p[:-1], len(pred.parts))
    owner = pred.part_of[pred.owner]
    within = per_part[which, owner] / np.maximum(weight[owner], 1e-300)
    bits = np.log2(np.maximum(within, 1e-300) / np.maximum(overall[which], 1e-300))
    return max(float((p[pred.owner] * pred.share * bits).sum()), 0.0)


def confirming_bits(pred: Predictions, p: np.ndarray, test_id: str, part: str) -> float:
    """How strongly this test is expected to count against `part`, if `part` really is at fault."""
    like, which = pred.outcomes[test_id]
    mine = np.append(pred.part_of == pred.parts.index(part), False)
    inside = (like[:, mine] * p[mine]).sum(axis=1) / max(p[mine].sum(), 1e-300)
    outside = (like[:, ~mine] * p[~mine]).sum(axis=1) / max(p[~mine].sum(), 1e-300)
    rows = mine[pred.owner]
    weight = p[pred.owner][rows] * pred.share[rows]
    bits = np.log2(np.maximum(inside, 1e-300) / np.maximum(outside, 1e-300))[which[rows]]
    return float((weight * bits).sum() / max(weight.sum(), 1e-300))


def plan(pred: Predictions, case: Case) -> list[Plan]:
    """Every test not yet done, best first. Once one suspect leads clearly, check that suspect directly."""
    p = posterior(pred, case)
    parts = by_part(pred, p)
    parts.pop(None)
    top = max(parts, key=parts.get)
    done = {c.test_id for c in case.clues} | {f"S:{s}" for s in case.symptoms}
    plans = [Plan(t, expected_gain(pred, p, t.id)) for t in pred.model.tests.values() if t.id not in done]
    plans.sort(key=lambda x: (-x.gain / x.test.cost, x.test.id))
    if parts[top] < LEADING_AT or has_support(pred, case, top):
        return plans
    direct = []
    for x in plans:
        if pred.model.touches(x.test, top, top):
            bits = confirming_bits(pred, p, x.test.id, top)
            if bits >= SUPPORT_BITS:
                direct.append((-bits / x.test.cost, x.test.id, Plan(x.test, x.gain, top)))
    checks = [plan for *_, plan in sorted(direct, key=lambda d: d[:2])]
    chosen = {x.test.id for x in checks}
    return checks + [x for x in plans if x.test.id not in chosen]


def decide(pred: Predictions, case: Case, plans: list[Plan] | None = None) -> Verdict:
    plans = plan(pred, case) if plans is None else plans
    room = len(case.clues) < MAX_CLUES and bool(plans)
    useful = measurements(pred, case) < MIN_MEASUREMENTS or any(x.gain >= WORTH_BITS or x.confirms for x in plans)
    return verdict(pred, case, room and useful)


def forecasts(pred: Predictions, case: Case, test: Test, limit: int = 3) -> list[tuple[str, str, Value]]:
    """(part, fault label, reading) for the leading suspects, keeping only different-looking readings."""
    p = posterior(pred, case)
    leaders = sorted(range(len(pred.hypotheses)), key=lambda i: -p[i])
    found: list[tuple[str, str, Value]] = []
    texts: set[str] = set()
    for i in leaders[:12]:
        if p[i] < 0.01:
            break
        rows = np.flatnonzero(pred.owner == i)
        value = pred.table[test.id][rows[len(rows) // 2]]
        text = say(test, value)
        if text not in texts:
            texts.add(text)
            h = pred.hypotheses[i]
            found.append((h.part, pred.model.fault_label(h.part, h.mode), value))
        if len(found) == limit:
            break
    return found


def say(test: Test, value: Value) -> str:
    if isinstance(value, str):
        return dict(test.choices)[value]
    return show(value, test.unit)


def run_alone(pred: Predictions, symptoms: tuple[str, ...], read, order=None) -> tuple[Case, Verdict]:
    """Play a case to the end. `read` maps a test id to a reading; `order` replaces the planner."""
    case = Case(symptoms)
    while True:
        plans = plan(pred, case)
        result = decide(pred, case, plans)
        if result.state != "open":
            return case, result
        test_id = order(case, plans) if order else plans[0].test.id
        case = Case(symptoms, (*case.clues, Clue(test_id, read(test_id))))
