"""A small DC circuit solver (nodal analysis). Every simulated reading comes from here, not from a script.

Supplies, regulators and LEDs are piecewise linear: each is in one of a few states, and inside a state
the circuit is linear. We solve, check every state still holds, and repeat until nothing changes.
"""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass, field

import numpy as np

GND = "GND"
METER_OHMS = 1e7  # a typical multimeter's input resistance, so a floating node reads about 0 V
OPEN_OHMS = 5e6  # above this the meter shows "OL"
JOINT_OHMS = 0.02


class CircuitError(RuntimeError):
    pass


@dataclass(frozen=True)
class Resistor:
    part: str
    a: str
    b: str
    ohms: float


@dataclass(frozen=True)
class Led:
    part: str
    anode: str
    cathode: str
    volts: float
    ohms: float = 15.0


@dataclass(frozen=True)
class Source:
    """A supply (`vin` is None) or a linear regulator, which passes its output current through from vin."""

    part: str
    out: str
    volts: float
    limit: float
    vin: str | None = None
    dropout: float = 0.0
    ohms: float = 0.05


@dataclass(frozen=True)
class Solution:
    volts: dict[str, float]
    amps: dict[str, float]  # by part
    watts: dict[str, float]  # by part

    def v(self, node: str) -> float:
        return 0.0 if node == GND else self.volts.get(node, 0.0)


@dataclass
class Circuit:
    resistors: list[Resistor] = field(default_factory=list)
    leds: list[Led] = field(default_factory=list)
    sources: list[Source] = field(default_factory=list)

    def _nodes(self) -> dict[str, int]:
        names: dict[str, int] = {}
        for r in self.resistors:
            names.setdefault(r.a, len(names)), names.setdefault(r.b, len(names))
        for d in self.leds:
            names.setdefault(d.anode, len(names)), names.setdefault(d.cathode, len(names))
        for s in self.sources:
            names.setdefault(s.out, len(names))
            if s.vin:
                names.setdefault(s.vin, len(names))
        names.pop(GND, None)
        return {name: i for i, name in enumerate(names)}

    def _passive(self, index: dict[str, int], leak: float) -> np.ndarray:
        g = np.eye(len(index)) * leak
        for r in self.resistors:
            _stamp(g, index.get(r.a), index.get(r.b), 1 / max(r.ohms, 1e-4))
        return g

    def solve(self) -> Solution:
        index = self._nodes()
        base = self._passive(index, 1 / METER_OHMS)
        states = tuple(["on"] * len(self.sources) + ["off"] * len(self.leds))
        seen = set()
        while states not in seen:
            seen.add(states)
            volts = self._linear(index, base, states)
            now = self._states(volts)
            if now == states:
                return self._solution(volts, states)
            states = now
        # The quick method went round in a circle. Change one state at a time, which nearly always settles.
        for _ in range(20 * len(states)):
            volts = self._linear(index, base, states)
            now = self._states(volts)
            if now == states:
                return self._solution(volts, states)
            i = next(i for i, (a, b) in enumerate(zip(states, now, strict=True)) if a != b)
            states = (*states[:i], now[i], *states[i + 1 :])
        # Last, try every combination.
        choices = [("on", "drop", "limit", "off") if s.vin else ("on", "limit") for s in self.sources]
        for states in itertools.product(*choices, *[("off", "on")] * len(self.leds)):
            volts = self._linear(index, base, states)
            if self._states(volts) == states:
                return self._solution(volts, states)
        raise CircuitError("no steady state found")

    def _linear(self, index: dict[str, int], base: np.ndarray, states: tuple[str, ...]) -> dict[str, float]:
        g, rhs = base.copy(), np.zeros(len(index))
        for s, state in zip(self.sources, states, strict=False):
            out, vin = index[s.out], index.get(s.vin) if s.vin else None
            if state == "off":
                continue
            if state == "limit":
                rhs[out] += s.limit
                if vin is not None:
                    rhs[vin] -= s.limit
                continue
            # Output current = conductance * (target - v_out); the target follows vin when in dropout.
            k = 1 / s.ohms
            target = s.volts if state == "on" else -s.dropout
            for row, sign in ((out, 1), (vin, -1)):
                if row is None:
                    continue
                g[row, out] += sign * k
                rhs[row] += sign * k * target
                if state == "drop" and vin is not None:
                    g[row, vin] -= sign * k
        for d, state in zip(self.leds, states[len(self.sources) :], strict=True):
            if state == "on":
                a, c, k = index.get(d.anode), index.get(d.cathode), 1 / d.ohms
                _stamp(g, a, c, k)
                if a is not None:
                    rhs[a] += k * d.volts
                if c is not None:
                    rhs[c] -= k * d.volts
        solved = np.linalg.solve(g, rhs)
        return {name: float(solved[i]) for name, i in index.items()}

    def _states(self, volts: dict[str, float]) -> tuple[str, ...]:
        def v(node: str) -> float:
            return 0.0 if node == GND else volts[node]

        states = []
        for s in self.sources:
            headroom = v(s.vin) - s.dropout if s.vin else math.inf
            target = min(s.volts, headroom)
            if s.vin and target <= v(s.out) - 1e-9 and target < s.volts:
                states.append("off")
            elif (target - v(s.out)) / s.ohms > s.limit + 1e-9:
                states.append("limit")
            else:
                states.append("drop" if headroom < s.volts else "on")
        states += ["on" if v(d.anode) - v(d.cathode) > d.volts else "off" for d in self.leds]
        return tuple(states)

    def _solution(self, volts: dict[str, float], states: tuple[str, ...]) -> Solution:
        amps: dict[str, float] = {}
        watts: dict[str, float] = {}

        def v(node: str) -> float:
            return 0.0 if node == GND else volts[node]

        def add(part: str, current: float, drop: float) -> None:
            amps[part] = max(amps.get(part, 0.0), abs(current))
            watts[part] = watts.get(part, 0.0) + abs(current * drop)

        for r in self.resistors:
            drop = v(r.a) - v(r.b)
            add(r.part, drop / max(r.ohms, 1e-4), drop)
        for d, state in zip(self.leds, states[len(self.sources) :], strict=True):
            drop = v(d.anode) - v(d.cathode)
            add(d.part, (drop - d.volts) / d.ohms if state == "on" else 0.0, drop)
        for s, state in zip(self.sources, states, strict=False):
            headroom = v(s.vin) - s.dropout if s.vin else math.inf
            current = {"off": 0.0, "limit": s.limit}.get(state)
            if current is None:
                current = (min(s.volts, headroom) - v(s.out)) / s.ohms
            add(s.part, current, (v(s.vin) if s.vin else s.volts) - v(s.out))
        return Solution(volts, amps, watts)

    def resistances(self) -> Ohmmeter:
        """Power off. LEDs and regulators do not conduct at an ohmmeter's small test voltage."""
        index = self._nodes()
        return Ohmmeter(index, np.linalg.inv(self._passive(index, 1e-9)))


@dataclass(frozen=True)
class Ohmmeter:
    index: dict[str, int]
    inverse: np.ndarray

    def between(self, a: str, b: str = GND) -> float:
        if a == b:
            return 0.0
        if any(n != GND and n not in self.index for n in (a, b)):
            return math.inf  # nothing conducts from that point
        i, j, z = self.index.get(a), self.index.get(b), self.inverse
        ohms = 0.0
        if i is not None:
            ohms += z[i, i]
        if j is not None:
            ohms += z[j, j]
        if i is not None and j is not None:
            ohms -= 2 * z[i, j]
        return math.inf if ohms > OPEN_OHMS else max(float(ohms), 0.0)


def _stamp(g: np.ndarray, a: int | None, b: int | None, k: float) -> None:
    if a is not None:
        g[a, a] += k
    if b is not None:
        g[b, b] += k
    if a is not None and b is not None:
        g[a, b] -= k
        g[b, a] -= k
