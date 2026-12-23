"""The electrical model of one board: its healthy circuit, its faults, and what a meter would read.

`expected.yaml` holds the hand-written facts. Nothing here knows about suspects or probabilities.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

import yaml

from backend.board.graph import ends_of, kind_of, probe_point, role_of
from backend.board.parse import Board, load_board

from .circuit import GND, Circuit, Led, Ohmmeter, Resistor, Solution, Source

BOARDS_DIR = Path(__file__).resolve().parents[2] / "boards"
OL = math.inf
CC_RANGE = (4100.0, 6300.0)  # the pull-down a USB-C charger accepts as "something is plugged in"
WARM_WATTS = 0.08  # enough heat to find with a drop of alcohol or a thermal camera
CLEAR_OHMS = 150.0
HEAT_COST = 4.5  # dear, because a shorted board has to be powered to do it
LIFT_COST = {"capacitor": 6.0, "regulator": 7.0, "chip": 14.0}

Value = float | str
Scale = Callable[[str], float]


def exact(_name: str) -> float:
    return 1.0


@dataclass(frozen=True)
class Fault:
    part: str
    mode: str
    size: float = 0.0  # ohms for shorts and opens, a factor for wrong resistors, volts for regulators


@dataclass(frozen=True)
class Test:
    id: str
    type: str
    target: str
    label: str
    how: str
    powered: bool
    cost: float
    unit: str
    low: float | None = None
    high: float | None = None
    why: str = ""
    choices: tuple[tuple[str, str], ...] = ()
    healthy_choice: str = ""

    def is_healthy(self, value: Value) -> bool:
        if isinstance(value, str):
            return value == self.healthy_choice
        return (self.low or 0) <= value <= (OL if self.high is None else self.high)


class BoardModel:
    def __init__(self, board: Board, facts: dict, faults: dict):
        self.board, self.facts, self.fault_list = board, facts, faults
        self.id = board.id
        self.ground: str = facts["ground"][0]
        self.kinds = {ref: kind_of(board, ref) for ref in board.parts}
        for ref in facts["regulators"]:
            self.kinds[ref] = "regulator"
        for ref in [facts["supply"]["part"], *facts["headers"]]:
            self.kinds[ref] = "connector"
        for ref in facts.get("switches", {}):
            self.kinds[ref] = "switch"
        self.symptoms: dict[str, dict] = facts["symptoms"]
        self.one_way: dict[str, float] = {**facts.get("leds", {}), **facts.get("diodes", {})}  # volts each one takes
        # Some chips make a small supply for themselves. They feed a rail like a regulator, but are not suspects as one.
        self.feeds: dict[str, dict] = {**facts["regulators"], **facts.get("inner", {})}

    # ---- names

    def node(self, net: str | None) -> str:
        return GND if net == self.ground else (net or "")

    def nets_of(self, ref: str) -> tuple[str, str]:
        part = self.board.parts[ref]
        a, b = ends_of(self.board, ref)
        return self.node(part.pad(a).net), self.node(part.pad(b).net)

    def role(self, net: str) -> str:
        return role_of(net, self.facts["ground"], self.facts["power"])

    def net_label(self, net: str) -> str:
        return self.facts["net_labels"].get(net, net.strip("/").replace("_", " "))

    # ---- circuits

    def _core(self, fault: Fault | None, tol: Scale, removed: str) -> Circuit:
        """Everything that conducts whether or not the board is powered."""
        c, facts = Circuit(), self.facts
        part, mode, size = (fault.part, fault.mode, fault.size) if fault else ("", "", 0.0)
        for ref, ohms in {**facts["resistors"], **facts.get("ferrites", {})}.items():
            value = ohms * tol(ref)
            if ref == part:
                value = {"open": size, "short": size, "wrong": ohms * size}[mode]
            if value < 1e9:
                c.resistors.append(Resistor(ref, *self.nets_of(ref), value))
        if part and part != removed and mode == "short" and self.kinds[part] in LIFT_COST:
            c.resistors.append(Resistor(part, self._shorts_from(part), GND, size))
        if part and mode == "through":
            reg = facts["regulators"][part]
            c.resistors.append(Resistor(part, reg["in"], reg["out"], size))
        for ref, sw in facts.get("switches", {}).items():
            on = sw["stuck_on"] if ref == part else sw.get("rests_on")
            if on:
                c.resistors.append(Resistor(ref, sw["pin"], self.node(on), 0.1))
        for ref, pins in facts["headers"].items():
            for pin in pins:
                ohms = size if ref == part and mode == f"open_{pin}" else 0.03
                if ohms < 1e9:
                    net = self.board.parts[ref].pad(pin).net
                    c.resistors.append(Resistor(ref, self.node(net), f"{ref}.{pin}", ohms))
        supply = facts["supply"]
        ohms = size if supply["part"] == part else 0.03
        if ohms < 1e9:
            c.resistors.append(Resistor(supply["part"], "plug", supply["net"], ohms))
        return c

    def off_circuit(self, fault: Fault | None = None, tol: Scale = exact, removed: str = "") -> Circuit:
        c = self._core(fault, tol, removed)
        for load in self.facts.get("loads", []):
            c.resistors.append(Resistor(load["part"], load["net"], GND, load["unpowered"] * tol("off:" + load["net"])))
        for ref, reg in self.feeds.items():
            c.resistors.append(Resistor(ref, reg["in"], GND, reg["off_in"] * tol("off:in")))
            c.resistors.append(Resistor(ref, reg["out"], GND, reg["off_out"] * tol("off:out")))
        return c

    def on_circuit(self, fault: Fault | None, tol: Scale, ohms: Ohmmeter, flip: bool = False) -> Circuit:
        c, facts = self._core(fault, tol, ""), self.facts
        part, mode, size = (fault.part, fault.mode, fault.size) if fault else ("", "", 0.0)
        for load in facts.get("loads", []):
            c.resistors.append(Resistor(load["part"], load["net"], GND, load["running"] * tol("on:" + load["net"])))
        for pull in facts.get("pulls", []):
            c.resistors.append(Resistor(pull["part"], pull["from"], pull["to"], pull["ohms"] * tol("pull")))
        for ref, volts in self.one_way.items():
            if not (ref == part and mode == "open"):
                cathode, anode = self.nets_of(ref)
                ohms_on = 0.1 if ref in facts.get("diodes", {}) else 15.0
                c.leds.append(Led(ref, anode, cathode, volts * tol(ref), ohms_on))
        for ref, reg in self.feeds.items():
            volts = reg["volts"] * tol(ref)
            if ref == part:
                volts = {"dead": size, "wrong": size}.get(mode, volts)
            if volts > 0.01 and not (ref == part and mode == "through"):
                c.sources.append(Source(ref, reg["out"], volts, reg["limit"], reg["in"], reg["dropout"]))
        supply = facts["supply"]
        pin = supply.get("cc_flipped" if flip else "cc")
        if pin is None or CC_RANGE[0] <= ohms.between(pin) <= CC_RANGE[1]:
            c.sources.append(Source("supply", "plug", supply["volts"] * tol("supply"), supply["limit"], ohms=0.08))
        return c

    # ---- tests

    @cached_property
    def tests(self) -> dict[str, Test]:
        found = [self._listed(test_id, spec) for test_id, spec in self.facts["expected"].items()]
        for symptom, spec in self.symptoms.items():
            if "look" in spec:
                found.append(
                    Test(f"S:{symptom}", "visual", symptom, spec["look"], "Look; no meter needed.", True, 0.4, "",
                         why="On a healthy board the answer is no",
                         choices=(("yes", "Yes"), ("no", "No")), healthy_choice="no")
                )  # fmt: skip
        for net in self.facts["power"]:
            parts = self._heaters(net)
            if parts:
                choices = tuple((ref, ref) for ref in parts) + (("none", "None of them"),)
                feed = "" if net not in self.facts.get("inject", []) else (
                    "The little regulator here gives too little current to warm a short, so unplug the board and feed "
                    "this line 1 volt from a bench supply set to 1 amp at most. "
                )  # fmt: skip
                found.append(
                    Test(f"H:{net}", "heat", net, f"Which part on the {self.net_label(net)} warms up first?",
                         feed + "Put a drop of alcohol on each part and see which dries first, or use a thermal "
                         "camera. Do not use your finger. Ignore the regulator; it always runs warm.",
                         True, HEAT_COST, "", why="On a healthy board none of them warms up", choices=choices,
                         healthy_choice="none")
                )  # fmt: skip
        for ref, modes in self.fault_list["faults"].items():
            if self.kinds[ref] not in LIFT_COST or "short" not in modes:
                continue
            net = self.net_label(self._shorts_from(ref))
            found.append(
                Test(f"X:{ref}", "lift", ref, f"Lift {ref} off and check for the short again",
                     f"Power off and unplugged. Unsolder {ref}, then measure ohms from the {net} to ground.",
                     False, LIFT_COST[self.kinds[ref]], "", why=f"A healthy board has no short with or without {ref}",
                     choices=(("gone", "No short now"), ("still", "Still shorted")), healthy_choice="gone")
            )  # fmt: skip
        return {t.id: t for t in found}

    def _shorts_from(self, ref: str) -> str:
        """The net that a short inside this part would pull to ground."""
        kind = self.kinds[ref]
        if kind == "capacitor":
            a, b = self.nets_of(ref)
            return a if b == GND else b
        if kind == "regulator":
            return self.facts["regulators"][ref]["out"]
        return next(load["net"] for load in self.facts["loads"] if load["part"] == ref)

    def _listed(self, test_id: str, spec: dict) -> Test:
        code, target = test_id.split(":", 1)
        low, high, why = spec["low"], spec["high"], spec["why"]
        part = self.board.parts.get(target)
        value = part.value if part else ""
        match code:
            case "V":
                flipped = target.endswith("@flip")
                net = target.removesuffix("@flip")
                ref, _, pin = net.partition(".")
                if ref in self.facts["headers"] and pin:
                    label = f"Voltage at {ref} pin {pin}"
                    how = f"Power on. Black probe on ground, red probe on the metal of {ref} pin {pin} itself."
                else:
                    label = f"Voltage: {self.net_label(net)}"
                    how = "Power on. Black probe on ground, red probe on the marked pad."
                if flipped:
                    label += ", plug turned over"
                    how = "Turn the USB-C plug over first. " + how
                cost = 1.7 if flipped else 1.4
                return Test(test_id, "voltage", target, label, how, True, cost, "V", low, high, why)
            case "R" if part is None:
                label = f"Ohms to ground: {self.net_label(target)}"
                how = "Power off and unplugged. One probe on ground, one on the marked pad. Wait for it to settle."
                return Test(test_id, "resistance", target, label, how, False, 1.0, "Ω", low, high, why)
            case "R":
                how = f"Power off and unplugged. One probe on each end of {target}."
                return Test(test_id, "resistance", target, f"Ohms across {target} ({value})", how, False, 1.1, "Ω",
                            low, high, why)  # fmt: skip
            case "D":
                how = f"Power off. Meter on diode mode, red probe on the + side of {target}, black on the other side."
                return Test(test_id, "diode", target, f"Diode check on {target}", how, False, 1.1, "V", low, high, why)
            case "C":
                net = self.net_label(self.facts["supply"]["net"])
                how = f"Unplugged. One probe on the power contact inside {target}, one on the {net} copper."
                return Test(test_id, "continuity", target, f"Continuity through {target}", how, False, 1.2, "Ω",
                            low, high, why)  # fmt: skip
        raise ValueError(f"unknown test {test_id}")

    def _joined(self, ref: str) -> set[str]:
        return {self.node(p.net) for p in self.board.parts[ref].pads if p.net}

    def _heaters(self, net: str) -> list[str]:
        listed = self.fault_list["faults"]
        refs = {ref for ref, _ in self.board.nets[net]}
        return sorted(r for r in refs if self.kinds[r] in ("capacitor", "chip") and "short" in listed.get(r, {}))

    def touches(self, test: Test, part: str, reading: Value) -> bool:
        """Whether a test looks at this part directly, not only at something it affects."""
        if test.type == "visual":
            return False
        if test.type == "heat":
            return reading == part
        target = test.target.removesuffix("@flip")
        if target in self.board.parts:
            return target == part
        ref, _, pin = target.partition(".")
        if ref in self.facts["headers"] and pin:
            return ref == part
        return any(ref == part for ref, _ in self.board.nets[target])

    def points(self, test: Test) -> list[dict]:
        """Where the probes go."""
        board, code, target = self.board, test.id[0], test.target.removesuffix("@flip")

        def point(ref: str, number: str, lead: str) -> dict:
            pad = board.parts[ref].pad(number)
            x, y = round(pad.x, 3), round(pad.y, 3)
            return {"part": ref, "pad": number, "net": pad.net, "x": x, "y": y, "lead": lead}

        if test.type in ("visual", "heat"):
            return []
        if test.type == "lift":
            net = self._shorts_from(target)
            pad = next(p for p in board.parts[target].pads if p.net == net)
            low = next(p for p in board.parts[target].pads if p.net == self.ground)
            return [point(target, pad.number, "red"), point(target, low.number, "black")]
        if code == "C":
            supply = self.facts["supply"]
            ref, pad = probe_point(board, supply["net"], skip=supply["part"])
            return [point(supply["part"], str(supply["pad"]), "red"), point(ref, pad.number, "black")]
        if target in board.parts:  # across a part; diodes have the anode second
            a, b = ends_of(board, target)
            if code == "D":
                a, b = b, a
            return [point(target, a, "red"), point(target, b, "black")]
        ref, _, pin = target.partition(".")
        if ref in self.facts["headers"] and pin:
            red = point(ref, pin, "red")
        else:
            middle = board.parts[next(iter(self.feeds), self.facts["supply"]["part"])]
            near = (middle.x, middle.y)
            ref, pad = probe_point(board, target, near, skip=self.facts["supply"]["part"])
            red = point(ref, pad.number, "red")
        ref, pad = probe_point(board, self.ground, (red["x"], red["y"]), skip=self.facts["supply"]["part"])
        return [red, point(ref, pad.number, "black")]

    # ---- readings

    def readings(self, fault: Fault | None = None, tol: Scale = exact) -> dict[str, Value]:
        """Every test's reading on a board with this fault, with a perfect meter."""
        return self.examine(fault, tol)[0]

    def examine(self, fault: Fault | None = None, tol: Scale = exact) -> tuple[dict[str, Value], set[str]]:
        """Every reading, and every symptom a person would notice."""
        ohms = self.off_circuit(fault, tol).resistances()
        now = self.on_circuit(fault, tol, ohms).solve()
        flipped = self.on_circuit(fault, tol, ohms, flip=True).solve() if "cc" in self.facts["supply"] else now
        seen = self._seen(fault, now, flipped, ohms)
        return {t.id: self._read(t, fault, tol, now, flipped, ohms, seen) for t in self.tests.values()}, seen

    def _read(self, test: Test, fault: Fault | None, tol: Scale, now: Solution, flipped: Solution,
              ohms: Ohmmeter, seen: set[str]) -> Value:  # fmt: skip
        target = test.target
        match test.type:
            case "voltage":
                net = target.removesuffix("@flip")
                return (flipped if net != target else now).v(net)
            case "resistance":
                return ohms.between(*self.nets_of(target)) if target in self.board.parts else ohms.between(target)
            case "continuity":
                return ohms.between("plug", self.facts["supply"]["net"])
            case "diode":
                cathode, anode = self.nets_of(target)
                around = 0.001 * ohms.between(anode, cathode)  # the meter pushes 1 mA
                lit = OL if fault and fault.part == target and fault.mode == "open" else (
                    self.one_way[target] * tol(target))  # fmt: skip
                volts = min(around, lit)
                return volts if volts < 3.3 else OL
            case "visual":
                return "yes" if target in seen else "no"
            case "heat":
                warm = [r for r in self._heaters(target) if now.watts.get(r, 0) > WARM_WATTS]
                shorted = [r for r in warm if fault and fault.part == r]
                if target in self.facts.get("inject", []) and fault and fault.mode == "short":
                    fed = self.node(target)
                    shorted = [r for r in self._heaters(target) if r == fault.part and fed in self._joined(r)]
                return shorted[0] if shorted else "none"
            case "lift":
                net = self._shorts_from(target)
                if fault and fault.part == target:
                    ohms = self.off_circuit(fault, tol, removed=target).resistances()
                return "still" if ohms.between(net) < CLEAR_OHMS else "gone"
        raise ValueError(test.type)

    def _seen(self, fault: Fault | None, now: Solution, flipped: Solution, ohms: Ohmmeter) -> set[str]:
        def true(rule: dict) -> bool:
            ((name, arg),) = rule.items()
            match name:
                case "any":
                    return any(true(r) for r in arg)
                case "below":
                    return now.v(arg[0]) < arg[1]
                case "above":
                    return now.v(arg[0]) > arg[1]
                case "led_off":
                    return now.amps.get(arg, 0.0) < 0.0003
                case "amps_above":
                    return now.amps.get("supply", 0.0) > arg
                case "shorted":
                    return ohms.between(arg) < 100
                case "flip_differs":
                    return abs(now.v(arg) - flipped.v(arg)) > 1
                case "broken":
                    return fault is not None and fault.part in arg and fault.mode in ("open", "wrong")
            raise ValueError(f"unknown symptom rule {name}")

        return {symptom for symptom, spec in self.symptoms.items() if true(spec["when"])}

    # ---- words

    def fault_label(self, part: str, mode: str) -> str:
        value = self.board.parts[part].value
        kind = self.kinds[part]
        if mode.startswith("open_"):
            return f"{part} has a broken solder joint on pin {mode[5:]}"
        return {
            "open": f"{part} has a broken joint on its power contact" if kind == "connector"
            else f"{part} is broken or missing",
            "short": f"{part} is shorted inside",
            "wrong": f"{part} is the wrong part (it should be {value})",
            "dead": f"{part} gives no output",
            "through": f"{part} lets the full input voltage straight through",
            "stuck": f"{part} is stuck in the pressed position" if kind == "switch" and
            not self.facts["switches"][part].get("rests_on") else f"{part} is stuck in the wrong position",
        }.get(mode, f"{part}: {mode}")  # fmt: skip


def show(value: Value, unit: str) -> str:
    """The way a meter would show it."""
    if isinstance(value, str):
        return value
    if value == OL:
        return "OL"
    if unit == "V":
        return f"{value:.2f} V"
    for limit, scale, suffix, digits in ((1e6, 1e6, "MΩ", 2), (1e4, 1e3, "kΩ", 1), (1e3, 1e3, "kΩ", 2)):
        if value >= limit * 0.9995:
            return f"{value / scale:.{digits}f} {suffix}"
    return f"{value:.1f} Ω" if value < 100 else f"{value:.0f} Ω"


def load_model(board_id: str, root: Path = BOARDS_DIR) -> BoardModel:
    folder = root / board_id
    facts = yaml.safe_load((folder / "expected.yaml").read_text(encoding="utf-8"))
    faults = yaml.safe_load((folder / "faults.yaml").read_text(encoding="utf-8"))
    return BoardModel(load_board(folder / "board.kicad_pcb", board_id, facts["name"]), facts, faults)


def board_ids(root: Path = BOARDS_DIR) -> list[str]:
    return sorted(p.parent.name for p in root.glob("*/expected.yaml"))
