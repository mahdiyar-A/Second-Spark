"""Bayesian update: from symptoms and clues to suspects, evidence and a verdict.

Everything here is a pure function of the case, so any case can be replayed and argued with.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .hypotheses import Predictions
from .model import Value

SOLVED_AT = 0.90  # raised from 0.80 on the tune set: fewer wrong verdicts for about half a clue more
UNKNOWN_BELOW = 0.10
SUPPORT_BITS = 1.0
MIN_MEASUREMENTS = 2  # one slip of the probe must never convict a part
REPORTED, MISREPORTED = 0.95, 0.04
SWAPPED = 0.02  # a new part did not help: it could still be fitted badly, but look elsewhere first
HINT_CAP = 2.0  # the most a hint from the language model can raise or lower a suspect


@dataclass(frozen=True)
class Clue:
    test_id: str
    value: Value


@dataclass(frozen=True)
class Case:
    symptoms: tuple[str, ...] = ()
    clues: tuple[Clue, ...] = ()
    hints: dict[str, float] = field(default_factory=dict)
    swapped: tuple[str, ...] = ()  # parts already replaced without curing the board

    def upto(self, count: int) -> Case:
        return Case(self.symptoms, self.clues[:count], self.hints, self.swapped)


@dataclass(frozen=True)
class Verdict:
    state: str  # "open", "solved" or "not_solved"
    part: str | None = None
    mode: str | None = None
    p: float = 0.0
    reason: str = ""
    remaining: tuple[str, ...] = ()


def start(pred: Predictions, case: Case) -> np.ndarray:
    p = pred.prior.copy()
    for i, h in enumerate(pred.hypotheses):
        p[i] *= min(max(case.hints.get(h.part, 1.0), 1 / HINT_CAP), HINT_CAP)
        p[i] *= SWAPPED if h.part in case.swapped else 1.0
    for symptom in case.symptoms:
        seen = pred.symptom_seen[symptom]
        p *= np.append(REPORTED * seen + MISREPORTED * (1 - seen), 0.4)
    return p / p.sum()


def posterior(pred: Predictions, case: Case) -> np.ndarray:
    p = start(pred, case)
    for clue in case.clues:
        p = p * pred.likelihood(pred.model.tests[clue.test_id], clue.value)
        p /= p.sum()
    return p


def by_part(pred: Predictions, p: np.ndarray) -> dict[str | None, float]:
    totals = np.bincount(pred.part_of, p[:-1])
    return {**{part: float(totals[i]) for i, part in enumerate(pred.parts)}, None: float(p[-1])}


def evidence_bits(pred: Predictions, case: Case, part: str | None) -> list[float]:
    """For each clue, how much it favours this part over all the others. Positive counts against the part."""
    mine = np.append(pred.part_of == pred.parts.index(part), False) if part else np.append(
        np.zeros(len(pred.hypotheses), bool), True)  # fmt: skip
    p, bits = start(pred, case), []
    for clue in case.clues:
        like = pred.likelihood(pred.model.tests[clue.test_id], clue.value)
        inside = (p * like)[mine].sum() / max(p[mine].sum(), 1e-300)
        outside = (p * like)[~mine].sum() / max(p[~mine].sum(), 1e-300)
        bits.append(float(np.log2(max(inside, 1e-300) / max(outside, 1e-300))))
        p = p * like
        p /= p.sum()
    return bits


def measurements(pred: Predictions, case: Case) -> int:
    return sum(pred.model.tests[c.test_id].type != "visual" for c in case.clues)


def has_support(pred: Predictions, case: Case, part: str) -> bool:
    """Whether a clue taken on this very part counts against it. Suspicion by elimination is not enough."""
    direct = [pred.model.touches(pred.model.tests[c.test_id], part, c.value) for c in case.clues]
    return any(d and b >= SUPPORT_BITS for d, b in zip(direct, evidence_bits(pred, case, part), strict=True))


def best_mode(pred: Predictions, p: np.ndarray, part: str) -> str:
    rows = [i for i, h in enumerate(pred.hypotheses) if h.part == part]
    return pred.hypotheses[max(rows, key=lambda i: p[i])].mode


def verdict(pred: Predictions, case: Case, useful_test_left: bool) -> Verdict:
    p = posterior(pred, case)
    parts = by_part(pred, p)
    unknown = parts.pop(None)
    top = max(parts, key=parts.get)
    remaining = tuple(ref for ref in sorted(parts, key=parts.get, reverse=True) if parts[ref] >= 0.03)[:6]
    supported = has_support(pred, case, top)
    enough = measurements(pred, case) >= MIN_MEASUREMENTS

    if parts[top] >= SOLVED_AT and unknown < UNKNOWN_BELOW and supported and enough:
        return Verdict("solved", top, best_mode(pred, p, top), parts[top], "The readings point to one part.", (top,))
    if useful_test_left:
        if parts[top] >= SOLVED_AT and not supported:
            reason = f"{top} leads, but no reading supports that yet."
        elif parts[top] >= SOLVED_AT and not enough:
            reason = f"{top} leads on one reading. Probes slip, so take one more."
        else:
            reason = "More than one suspect still fits the readings."
        return Verdict("open", p=parts[top], reason=reason, remaining=remaining)
    if unknown >= max(parts[top], 0.3):
        reason = "The readings look healthy, so the cause is probably something these tests cannot see."
    else:
        reason = "The tests left cannot tell the remaining suspects apart."
    return Verdict("not_solved", p=parts[top], reason=reason, remaining=remaining)
