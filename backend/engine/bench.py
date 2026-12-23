"""A simulated repair bench with a hidden fault. Used by practice mode and by the benchmark.

It must not be as tidy as the engine's own picture of the board: part values drift, the meter is not
perfect, faults come in sizes the engine does not list, and sometimes a probe misses its pad.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

from .model import OL, BoardModel, Fault, Value


@dataclass(frozen=True)
class Truth:
    part: str
    mode: str
    size: float
    seed: int
    label: str
    listed: bool = True
    symptoms: tuple[str, ...] = ()


class Bench:
    def __init__(self, model: BoardModel, truth: Truth, slips: float = 0.0, drift: float = 1.0):
        self.model, self.truth, self.slips, self.drift = model, truth, slips, drift
        self._drift: dict[str, float] = {}
        fault = Fault(truth.part, truth.mode, truth.size) if truth.listed else None
        self._exact, self.seen = model.examine(fault, self._tolerance)
        for symptom in truth.symptoms if not truth.listed else ():
            if f"S:{symptom}" in self._exact:
                self._exact[f"S:{symptom}"] = "yes"

    def _tolerance(self, name: str) -> float:
        if name not in self._drift:
            r = random.Random(f"{self.truth.seed}/{name}")
            if name.startswith("off:"):
                self._drift[name] = math.exp(r.gauss(0, 0.6))
            elif name.startswith("on:"):
                self._drift[name] = math.exp(r.gauss(0, 0.25))
            elif name == "supply":
                self._drift[name] = r.uniform(0.97, 1.04)
            elif name in self.model.facts["regulators"]:
                self._drift[name] = r.gauss(1, 0.008)
            elif name in self.model.facts.get("leds", {}):
                self._drift[name] = r.gauss(1, 0.04)
            else:
                self._drift[name] = r.gauss(1, 0.01)
            self._drift[name] = max(self._drift[name], 0.01) ** self.drift
        return self._drift[name]

    def read(self, test_id: str) -> Value:
        """The same probe on the same pad gives the same answer, so a case can be replayed."""
        r = random.Random(f"{self.truth.seed}/read/{test_id}")
        value, test = self._exact[test_id], self.model.tests[test_id]
        slipped = r.random() < self.slips
        if test.choices:
            hazy = {"heat": 5, "visual": 1, "lift": 0}[test.type] * self.slips
            return r.choice(test.choices)[0] if r.random() < hazy else value
        if slipped:
            return 0.0 if test.type == "voltage" else OL
        if value == OL:
            return OL
        if test.unit == "V":
            return round(max(value * r.gauss(1, 0.006 * self.drift) + r.gauss(0, 0.004), 0.0), 2)
        read = value * r.gauss(1, 0.012 * self.drift) + r.uniform(0.05, 0.3)  # the leads add a little
        return OL if read > 5e6 else float(f"{read:.3g}")


def draw_truth(model: BoardModel, seed: int, listed: bool = True) -> Truth:
    """A random fault that a person would notice, with the symptoms they would report."""
    r = random.Random(f"{model.id}/{seed}")
    if not listed:
        odd = r.choice(model.fault_list["unlisted"])
        return Truth(odd["part"], odd["mode"], 0.0, seed, odd["label"], False, tuple(odd["symptoms"]))
    choices = [(p, m, w) for p, modes in model.fault_list["faults"].items() for m, w in modes.items()]
    while True:
        part, mode, _ = r.choices(choices, [w for *_, w in choices])[0]
        truth = Truth(part, mode, _size(model, part, mode, r), seed, model.fault_label(part, mode))
        bench = Bench(model, truth)
        seen = [s for s in model.symptoms if s in bench.seen]
        if seen:
            r.shuffle(seen)
            return Truth(part, mode, truth.size, seed, truth.label, True, tuple(seen[: r.choice((1, 1, 2))]))


def _size(model: BoardModel, part: str, mode: str, r: random.Random) -> float:
    if mode.startswith("open"):
        return OL if r.random() < 0.75 else 10 ** r.uniform(4.8, 6)  # a cracked joint still conducts a little
    if mode == "wrong":
        if model.kinds[part] == "regulator":
            return r.choice((1.5, 1.8, 2.5, 3.0, 5.0))
        return r.choice((0.1, 0.22, 0.47, 2.2, 4.7, 10.0, 22.0))
    if mode == "short":
        return 0.1 if model.kinds[part] == "resistor" else 10 ** r.uniform(math.log10(0.2), math.log10(9))
    if mode == "dead":
        return r.uniform(0, 0.4)
    if mode == "through":
        return 10 ** r.uniform(-1, 0)
    return 0.0
