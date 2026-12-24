"""Every (part, fault) pair worth suspecting, and what each test would read if it were true."""

from __future__ import annotations

import math
from dataclasses import dataclass
from functools import cached_property

import numpy as np

from .corrections import to_circuit
from .model import OL, BoardModel, Fault, Test, Value

UNKNOWN_PRIOR = 0.05

# How bad the fault is changes the reading, so each one is tried at several sizes.
SIZES: dict[str, tuple[float, ...]] = {
    "short": (0.25, 0.7, 1.5, 3.0, 6.0),
    "open": (OL, 200_000.0),
    "wrong": (0.1, 0.4, 3.0, 10.0),
    "dead": (0.0, 0.3),
    "through": (0.3,),
    "stuck": (0.0,),
}
REGULATOR_VOLTS = (1.8, 2.3, 2.8, 5.0)
CHIP_LEAK = (0.4, 2.5)  # powered-off chips vary this much, so ohms measured through them are less certain

# Noise model: mostly a small error, sometimes a slip. A slip usually looks like touching nothing.
SLIP = 0.03
NO_CONTACT = 0.02
OHM_SIGMA = 0.06  # in decades
WRONG_VALUE_SIGMA = 0.3  # a wrong resistor could be almost any value
VOLT_RANGE, OHM_DECADES = 6.0, 7.0


def scale_ohms(ohms: float | np.ndarray) -> float | np.ndarray:
    return np.log10(np.asarray(ohms) + 1.0)


@dataclass(frozen=True)
class Hypothesis:
    part: str
    mode: str
    prior: float


class Predictions:
    """Predicted readings for every hypothesis at every size, plus how likely any reading is under each."""

    def __init__(self, model: BoardModel):
        self.model = model
        listed = [
            Hypothesis(part, mode, float(weight))
            for part, modes in model.fault_list["faults"].items()
            for mode, weight in modes.items()
        ]
        total = sum(h.prior for h in listed)
        self.hypotheses = [Hypothesis(h.part, h.mode, h.prior / total * (1 - UNKNOWN_PRIOR)) for h in listed]
        self.parts = list(dict.fromkeys(h.part for h in self.hypotheses))
        self.part_of = np.array([self.parts.index(h.part) for h in self.hypotheses])
        self.prior = np.array([h.prior for h in self.hypotheses] + [UNKNOWN_PRIOR])
        self.healthy = model.readings()

        owner: list[int] = []
        rows: list[dict[str, Value]] = []
        noticed: list[set[str]] = []
        spreads: list[dict[str, float]] = []
        for i, h in enumerate(self.hypotheses):
            for size in self._sizes(h):
                fault = Fault(h.part, h.mode, size)
                readings, seen = model.examine(fault)
                owner.append(i)
                rows.append(readings)
                noticed.append(seen)
                spreads.append(self._spread(fault))
        self.owner = np.array(owner)
        self.share = 1.0 / np.bincount(self.owner)[self.owner]  # weight of a size within its hypothesis
        # A short can be any size, so allow for the gaps between the sizes tried.
        self.loose = np.array([3.0 if self.hypotheses[i].mode in ("short", "wrong", "dead") else 1.0 for i in owner])
        self.table = {t: [row[t] for row in rows] for t in model.tests}
        self.sigma = {t: np.array([s[t] for s in spreads]) for t in spreads[0]}
        self.healthy_sigma = self._spread(None)
        self.symptom_seen = {
            s: np.bincount(self.owner, self.share * np.array([s in seen for seen in noticed])) for s in model.symptoms
        }

    def _sizes(self, h: Hypothesis) -> tuple[float, ...]:
        if h.mode == "wrong" and self.model.kinds[h.part] == "regulator":
            return REGULATOR_VOLTS
        if h.mode == "short" and self.model.kinds[h.part] == "resistor":
            return (0.2,)
        return SIZES[h.mode.split("_")[0]]

    def _spread(self, fault: Fault | None) -> dict[str, float]:
        """How uncertain each ohms reading is, given how much powered-off chips vary."""
        low, high = (self.model.readings(fault, _leak(leak)) for leak in CHIP_LEAK)
        found = {}
        for test in self.model.tests.values():
            if test.type == "resistance":
                a, b = (min(r[test.id], 5e6) for r in (low, high))
                if fault and fault.mode == "wrong" and test.target == fault.part:
                    found[test.id] = WRONG_VALUE_SIGMA
                    continue
                found[test.id] = math.hypot(OHM_SIGMA, abs(float(scale_ohms(b) - scale_ohms(a))) / 2)
        return found

    def likelihood(self, test: Test, reading: Value) -> np.ndarray:
        """P(reading | hypothesis), one per hypothesis, with "something else" last."""
        ends, healthy = self.model.facts.get("healthy", {}).get(test.id), self.healthy[test.id]
        if ends and not isinstance(reading, str) and not isinstance(healthy, str):
            reading = to_circuit(healthy, *ends, reading)
        return self._likelihood(test, reading)

    def _likelihood(self, test: Test, reading: Value) -> np.ndarray:
        each = density(test, reading, self.table[test.id], self.sigma.get(test.id, OHM_SIGMA), self.loose)
        known = np.bincount(self.owner, each * self.share)
        # Something else is wrong: most tests look healthy, but anything could happen.
        healthy = density(
            test, reading, [self.healthy[test.id]], self.healthy_sigma.get(test.id, OHM_SIGMA)
        )[0]
        # An odd reading taken across one part is about that part, not about something unlisted.
        odd = 0.02 if test.target in self.model.board.parts else 0.1
        return np.append(known, (1 - odd) * healthy + odd * _anything(test, reading))

    @cached_property
    def outcomes(self) -> dict[str, tuple[np.ndarray, np.ndarray]]:
        """Per test: P(outcome | hypothesis) for every distinct predicted outcome, and each size's outcome."""
        found = {}
        for test in self.model.tests.values():
            distinct: dict[Value, int] = {}
            which = []
            for value in self.table[test.id]:
                key = value if isinstance(value, str) or math.isinf(value) else float(f"{value:.2g}")
                which.append(distinct.setdefault(key, len(distinct)))
            matrix = np.array([self._likelihood(test, value) for value in distinct])
            found[test.id] = (matrix, np.array(which))
        return found


def _leak(factor: float):
    return lambda name: factor if name.startswith("off:") else 1.0


def _anything(test: Test, reading: Value) -> float:
    if test.choices:
        return 1 / len(test.choices)
    if test.unit == "V":
        return 0.3 if reading == OL else 0.7 / VOLT_RANGE
    return 0.3 if reading == OL else 0.7 / OHM_DECADES


def density(
    test: Test, reading: Value, predicted: list[Value], ohm_sigma: float | np.ndarray = OHM_SIGMA,
    loose: float | np.ndarray = 1.0,
) -> np.ndarray:
    """How likely this reading is for each predicted one. Never zero, so no single reading is final."""
    if test.type == "heat":
        # Missing a warm part is much more common than seeing one that is not there. On a crowded rail a neighbour
        # is easily mistaken for it, so heat alone never reaches a verdict: the part still has to be lifted.
        others = max(len(test.choices) - 2, 1)
        warm = 0.80 if reading != "none" else 0.08
        return np.array([
            (0.90 if reading == "none" else 0.10 / (others + 1)) if p == "none"
            else warm if reading in (p, "none") else 0.12 / others
            for p in predicted
        ])  # fmt: skip
    if test.choices:
        right = {"visual": 0.96, "lift": 0.97}[test.type]
        wrong = (1 - right) / (len(test.choices) - 1)
        return np.array([right if p == reading else wrong for p in predicted])

    values = np.array(predicted, dtype=float)
    is_open = np.isinf(values)
    if reading == OL:
        # Probes that miss the pad also read OL. Very high ohms can go either way.
        near = np.where(is_open, 0.0, np.clip((np.where(is_open, 0, values) - 1e6) / 4e6, 0, 1))
        return np.where(is_open, 0.97, NO_CONTACT + 0.9 * near)

    if test.unit == "V":
        gap = float(reading) - np.where(is_open, 0, values)
        sigma = (0.04 + 0.025 * np.abs(np.where(is_open, 0, values))) * loose
        flat = SLIP / VOLT_RANGE
        # A probe that misses the pad reads about 0 V.
        missed = NO_CONTACT * _bell(float(reading), 0.04) if test.type == "voltage" else 0.0
    else:
        gap = scale_ohms(float(reading)) - scale_ohms(np.where(is_open, 0, values))
        sigma = np.broadcast_to(np.maximum(ohm_sigma, OHM_SIGMA * loose / 1.5), values.shape)
        flat, missed = SLIP / OHM_DECADES, 0.0
    close = _bell(gap, sigma) * (1 - SLIP - NO_CONTACT) + flat + missed
    return np.where(is_open, flat, close)


def _bell(gap: float | np.ndarray, sigma: float | np.ndarray) -> float | np.ndarray:
    return np.exp(-0.5 * (gap / sigma) ** 2) / (sigma * math.sqrt(2 * math.pi))
