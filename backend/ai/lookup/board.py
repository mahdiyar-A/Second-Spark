"""Everything that can be looked up or worked out about one board. Each lookup hands back a Fact that can be cited."""

from __future__ import annotations

import math
import re
from collections import deque
from dataclasses import dataclass, field
from functools import cached_property, lru_cache

import numpy as np

from backend.board.graph import ends_of
from backend.engine import repair, sandbox
from backend.engine.draft import PINOUTS, name_of, ohms_of
from backend.engine.hypotheses import Predictions
from backend.engine.model import CC_RANGE, GND, OL, Fault, exact, show
from backend.engine.spots import FLOATS, Spot, spots

from .jobs import job_of

LED_GUESS = 2.0  # volts an LED takes when nobody wrote down its real figure
WARM = 0.1  # watts a small part gives off before a finger-sized area feels warm


@dataclass(frozen=True)
class Fact:
    """One thing that was looked up. `say` is the full finding; `detail` is the line shown under the source."""

    key: str
    kind: str  # part, line, spot, reading, simulation, board or web
    label: str
    detail: str
    say: str = ""
    parts: tuple[str, ...] = ()
    nets: tuple[str, ...] = ()
    url: str = ""
    data: dict = field(default_factory=dict, compare=False)

    @property
    def text(self) -> str:
        return self.say or self.detail


def names(items: list[str], most: int = 0, last: str = "and") -> str:
    items = list(items)
    if most and len(items) > most:
        items = [*items[: most - 1], f"{len(items) - most + 1} more"]
    return "".join(items) if len(items) < 2 else f"{', '.join(items[:-1])} {last} {items[-1]}"


def farads(value: str) -> float | None:
    """100n, 22uF, 4u7, 0.1uF, 22p."""
    text = value.replace("µ", "u").replace("μ", "u").strip()
    scale = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3}
    if m := re.match(r"(\d+)([pnu])(\d+)", text, re.I):
        return float(f"{m[1]}.{m[3]}") * scale[m[2].lower()]
    if m := re.match(r"(\d*\.?\d+)\s*([pnum])F?\b", text, re.I):
        return float(m[1]) * scale[m[2].lower()]
    return None


def amount(value: float, unit: str) -> str:
    """1.15 mA, 0.19 W, 2 ms, 100 nF."""
    if value == 0:
        return f"0 {unit}"
    if unit == "A" and 1e-4 <= abs(value) < 1e-3:
        return f"{value * 1000:.2f} mA"
    sizes = ((1, ""), (1e-3, "m"), (1e-6, "µ"), (1e-9, "n"), (1e-12, "p"))
    scale, prefix = next((s for s in sizes if abs(value) >= s[0] * 0.9995), sizes[-1])
    number = value / scale
    digits = 0 if number >= 99.95 or abs(number - round(number)) < 0.005 else 1 if number >= 9.95 else 2
    text = f"{number:.{digits}f}"
    return f"{text.rstrip('0').rstrip('.') if '.' in text else text} {prefix}{unit}"


def watts(value: float) -> str:
    return f"{value:.2f} W" if value >= 0.095 else amount(value, "W")


def _first(text: str) -> str:
    return re.split(r"(?<=[.!?])\s", text.strip())[0].rstrip(".")


def lower(text: str) -> str:
    return text[:1].lower() + text[1:] if text[1:2].islower() or text[1:2] == " " else text


def capital(text: str) -> str:
    return text[:1].upper() + text[1:]


_DULL = set(
    "the for this that board does did with what why how when where who are was has have had can "
    "could should would will "
    "and but not you your from into onto out off there here its use used using work works make makes made get gets got "
    "drop keep keeps many much any all one two some thing things need needs part parts please tell about want".split()
)
_NOUN = {
    "regulator": "the regulator",
    "crystal": "the crystal",
    "fuse": "the fuse",
    "led": "the light",
    "diode": "the diode",
    "ferrite": "the filter coil",
    "switch": "the button",
    "connector": "the connector",
    "chip": "the chip",
}
PLURAL = {
    "led": "lights",
    "chip": "chips",
    "switch": "buttons and switches",
    "ferrite": "filter coils",
    "connector": "connectors",
    "fuse": "fuses",
    "other": "other parts",
    "crystal": "crystals",
}


def plural(kind: str) -> str:
    return PLURAL.get(kind, kind + "s")


class Desk:
    """One board with its healthy circuit solved, ready to be asked about. Built once and kept."""

    def __init__(self, pred: Predictions):
        self.pred, self.model = pred, pred.model
        self.board, self.facts = self.model.board, self.model.facts
        self.ohms = self.model.off_circuit().resistances()
        self.now = self.model.on_circuit(None, exact, self.ohms).solve()
        self.spots: dict[str, Spot] = spots(self.model)
        self.jobs: dict[str, str] = {ref: job_of(self.model, ref) for ref in self.board.parts}
        self.kinds = self.model.kinds
        self.supply = self.facts["supply"]
        self.regs: dict[str, dict] = self.facts["regulators"]

    # ---- names

    def line(self, net: str) -> str:
        """A line as it reads inside a sentence: "the 3.3 V rail", "the GPIO25 line"."""
        if net == self.model.ground:
            return "ground"
        label = self.model.net_label(net).split(",")[0].strip()
        label = re.sub(r"~?\{(.+?)\}", r"\1", name_of(label) if label.startswith("Net-(") else label)
        if m := re.fullmatch(r"(\S+) pin (\S+)", label):
            return f"the line at {m[1]} pin {m[2]}"
        if re.search(
            r"\b(line|rail|supply|signal|input|output|button|side|parts|pin|minus|plus|clock|data|USB|diode|fuse)$",
            label,
        ):
            return f"the {label}"
        if re.match(r"\d|clean |middle ", label):
            return f"the {label}"
        return f"the {label} line"

    def who(self, ref: str) -> str:
        """A part as it reads inside a sentence: "the USB chip U1", "the power light D2", "R5"."""
        kind, job = self.kinds[ref], self.jobs.get(ref, "")
        if re.fullmatch(r"[A-Za-z]{3,}", ref):  # boards that call a part USB or RESET
            return f"the {ref} {'button' if kind == 'switch' else 'connector' if kind == 'connector' else 'part'}"
        first = _first(job)
        if kind in ("connector", "chip", "switch", "led") and (
            m := re.match(
                r"The ((?:[\w/.-]+ ){1,3}?)"
                r"(socket|chip|module|button|light|header|memory|sensor)\b",
                first,
            )
        ):
            return f"the {m[1]}{m[2]} {ref}"
        if kind == "led" and "power light" in job:
            return f"the power light {ref}"
        if kind == "connector" and "usb" in self.board.parts[ref].footprint.lower():
            return f"the USB socket {ref}"
        return f"{_NOUN.get(kind, '')} {ref}".strip()

    def label(self, test_id: str) -> str:
        """A spot's name inside a sentence: "the voltage on the 3.3 V rail"."""
        code, _, target = test_id.partition(":")
        net, flipped = target.removesuffix("@flip"), target.endswith("@flip")
        if net in self.board.nets:
            what = "the voltage on" if code == "V" else "ohms to ground from"
            return f"{what} {self.line(net)}{' with the plug turned over' if flipped else ''}"
        ref, _, pin = net.partition(".")
        if code == "V":
            return f"the voltage at {ref} pin {pin}"
        return {"R": f"ohms across {ref}", "D": f"the diode check on {ref}", "C": f"the joint inside {ref}"}.get(
            code
        ) or lower(self.model.tests[test_id].label)

    def value(self, ref: str) -> str:
        text = self.board.parts[ref].value.replace("_", " ").strip()
        plain = not re.search(r"\d", text) or text.lower().startswith(("conn ", "usb c", "testpoint", "sw "))
        return "" if text in ("~", "", ref) or plain else text

    def nets(self, ref: str) -> list[str]:
        return list(dict.fromkeys(p.net for p in self.board.parts[ref].pads if p.net))

    def ends(self, ref: str) -> tuple[str, str]:
        a, b = ends_of(self.board, ref)
        return self.board.parts[ref].pad(a).net or "", self.board.parts[ref].pad(b).net or ""

    def on(self, net: str) -> list[str]:
        return list(dict.fromkeys(r for r, _ in self.board.nets.get(net, ())))

    def volts(self, net: str) -> float | None:
        """Healthy volts, or None where no part on the board sets them."""
        if net == self.model.ground:
            return 0.0
        spot = self.spots.get(f"V:{net}")
        if spot:
            return spot.value
        return None

    @property
    def power(self) -> list[str]:
        return [n for n in self.facts["power"] if n in self.board.nets]

    def feeders(self, net: str) -> list[str]:
        return [r for r, g in self.model.feeds.items() if g["out"] == net]

    # ---- the way power goes

    @cached_property
    def _steps(self) -> dict[str, list[tuple[str, str, int]]]:
        """From each net: (part, next net, cost), only in the direction current can flow."""
        out: dict[str, list[tuple[str, str, int]]] = {}
        f, m = self.facts, self.model

        def add(a: str, b: str, ref: str, cost: int) -> None:
            if a and b and a != b and self.model.ground not in (a, b):
                out.setdefault(a, []).append((ref, b, cost))

        for ref in {**f.get("ferrites", {}), **f["resistors"]}:
            a, b = self.ends(ref)
            cost = 1 if ref in f.get("ferrites", {}) else 5
            add(a, b, ref, cost), add(b, a, ref, cost)
        for ref in f.get("diodes", {}):
            cathode, anode = self.ends(ref)
            add(anode, cathode, ref, 1)
        for ref, reg in m.feeds.items():
            add(reg["in"], reg["out"], ref, 1)
        for pull in f.get("pulls", []):
            add(pull["from"], pull["to"], pull["part"], 12)
        return out

    def path(self, net: str) -> list[tuple[str, str]]:
        """(part, line after it) from the power input to `net`, or nothing when no power reaches it."""
        start = self.supply["net"]
        best, back, queue = {start: 0}, {}, deque([start])
        while queue:
            here = queue.popleft()
            for ref, there, cost in self._steps.get(here, []):
                if best[here] + cost < best.get(there, 99):
                    best[there], back[there] = best[here] + cost, (ref, here)
                    queue.append(there)
        if net not in best:
            return []
        steps, here = [], net
        while here != start:
            ref, before = back[here]
            steps.append((ref, here))
            here = before
        return [(self.supply["part"], start), *reversed(steps)]

    # ---- lookups that make facts

    def pins(self, ref: str) -> list[str]:
        part = self.board.parts[ref]
        seen = {}
        for p in part.pads:
            if p.net:
                seen.setdefault(p.number, f"pin {p.number}: {self.line(p.net)}")
        return list(seen.values())

    def part(self, ref: str) -> Fact:
        part, kind = self.board.parts[ref], self.kinds[ref]
        value, job = self.value(ref), self.jobs.get(ref, "").rstrip(".")
        size = re.search(r"_(0201|0402|0603|0805|1206|1210)_", part.footprint)
        where = "" if len(self.pins(ref)) > 8 else "; " + ", ".join(self.pins(ref))
        kind_word = {"led": "LED", "other": "part"}.get(kind, kind)
        say = f"{ref} is a {kind_word}{f' marked {value}' if value else ''}. Job here: {job or 'not known'}{where}."
        if len(self.pins(ref)) > 8:
            power = [self.line(n) for n in self.nets(ref) if n in self.power]
            say += f" It has {len(self.pins(ref))} connected pins" + (
                f", and runs from {names(power)}." if power else "."
            )
        if size:
            say += f" Size {size[1]}."
        detail = f"{value + ': ' if value else ''}{job or 'job not known'}"
        return Fact(
            f"part:{ref}",
            "part",
            ref,
            detail,
            say,
            (ref,),
            tuple(n for n in self.nets(ref) if n != self.model.ground)[:6],
        )

    def spot(self, spot_id: str) -> Fact | None:
        from backend.api.views import healthy_text

        s = self.spots.get(spot_id)
        if s is None:
            return None
        t = s.test
        healthy = healthy_text(t)
        exact_value = f", about {show(s.value, t.unit)} worked out" if s.value != OL and t.unit == "V" else ""
        say = f"{t.label}: a healthy board reads {healthy}{exact_value}. {t.why.rstrip('.')}. {t.how}"
        nets = (s.net,) if s.net else ()
        return Fact(
            f"spot:{spot_id}",
            "spot",
            t.label,
            f"Healthy: {healthy}. {t.why.rstrip('.')}.",
            say,
            (s.part,) if s.part else (),
            nets,
            data={"healthy": healthy, "spot": s},
        )

    def net(self, net: str) -> Fact:
        refs = [r for r in self.on(net)]
        volts = self.volts(net)
        state = (
            f"{volts:.2f} V on a healthy board" if volts is not None else "no fixed voltage: a chip or a plug sets it"
        )
        by_kind: dict[str, list[str]] = {}
        for r in refs:
            by_kind.setdefault(self.kinds[r], []).append(r)
        groups = "; ".join(f"{plural(k) if len(v) > 1 else k}: {', '.join(v)}" for k, v in by_kind.items())
        label = capital(re.sub(r"^the ", "", self.line(net)))
        say = f"{capital(self.line(net))} joins {len(refs)} parts ({groups}). {capital(state)}."
        return Fact(
            f"net:{net}",
            "line",
            label,
            f"{len(refs)} parts on it, {state}",
            say,
            tuple(refs[:40]),
            (net,),
            data={"refs": refs, "kinds": by_kind},
        )

    def trace(self, net: str) -> Fact | None:
        steps = self.path(net)
        if not steps:
            return None
        said = [f"{self.who(self.supply['part'])} brings in {self.line(self.supply['net'])}"]
        for ref, after in steps[1:]:
            v = self.volts(after)
            does = "turns it into" if self.kinds[ref] in ("regulator", "chip") else "passes it on to"
            said.append(f"{self.who(ref)} {does} {self.line(after)}" + (f" ({v:.2f} V)" if v else ""))
        text = "; then ".join(said)
        short = ", ".join(r for r, _ in steps)
        return Fact(
            f"path:{net}",
            "line",
            f"Way to {self.line(net)}",
            f"Power gets there through {short}",
            capital(text) + ".",
            tuple(r for r, _ in steps),
            tuple(n for _, n in steps),
            data={"steps": steps},
        )

    # ---- what if a part fails

    def modes(self, ref: str) -> list[str]:
        """Ways this part can fail that the circuit model can really solve, most common first."""
        listed = self.model.fault_list["faults"].get(ref, {})
        found = sorted(listed, key=lambda m: -listed[m])
        kind, f = self.kinds[ref], self.facts
        extra: list[str] = []
        if ref in f["resistors"]:
            extra = ["open", "short"]
        elif ref in f.get("ferrites", {}) or ref in self.model.one_way or ref == self.supply["part"]:
            extra = ["open"]
        elif ref in self.regs:
            extra = ["dead", "short", "through"]
        elif kind == "capacitor" and GND in self.model.nets_of(ref):
            extra = ["short"]
        elif kind == "chip" and any(load["part"] == ref for load in f.get("loads", [])):
            extra = ["short"]
        elif ref in f.get("switches", {}):
            extra = ["stuck"]
        return found + [m for m in extra if m not in found]

    def fail(self, ref: str, mode: str, size: float | None = None) -> Fact | None:
        """Solve the board again with this part broken, and say what moves."""
        fault = Fault(ref, mode, size) if size is not None else None
        return _fail(self, ref, mode, fault)

    def causes(self, spot_id: str, value: float) -> list[tuple[str, str, str]]:
        """(part, mode, typical reading) for each single fault that would give about this reading."""
        table = self.pred.table.get(spot_id)
        if table is None or isinstance(value, str):
            return []
        unit = self.model.tests[spot_id].unit
        found: dict[tuple[str, str], tuple[float, float]] = {}
        for i, h in enumerate(self.pred.hypotheses):
            for row in np.flatnonzero(self.pred.owner == i):
                v = table[row]
                if isinstance(v, str):
                    continue
                if OL in (v, value):
                    off = 0.0 if v == value else 9.0
                elif unit == "V":
                    off = abs(v - value) / max(0.25, 0.12 * value)
                else:
                    off = abs(math.log10(v + 1) - math.log10(value + 1)) / 0.12
                if off <= 1 and off < found.get((h.part, h.mode), (9, 0))[0]:
                    found[h.part, h.mode] = (off, v)
        prior = {(h.part, h.mode): h.prior for h in self.pred.hypotheses}
        order = sorted(found, key=lambda k: -prior[k] * (1.2 - found[k][0]))
        return [(p, m, show(found[p, m][1], unit)) for p, m in order]

    # ---- sums

    def sums(self, ref: str) -> Fact | None:
        """Current, heat, ratios and times worked out for one part."""
        kind = self.kinds[ref]
        work = {
            "resistor": self._resistor,
            "led": self._led,
            "regulator": self._regulator,
            "capacitor": self._capacitor,
            "diode": self._diode,
            "fuse": self._through,
            "ferrite": self._through,
        }.get(kind)
        found = work(ref) if work else self._load(ref)
        if not found:
            return None
        say, detail, data = found
        return Fact(
            f"sums:{ref}",
            "part",
            f"{ref}, worked out",
            detail,
            say,
            (ref,),
            tuple(n for n in self.nets(ref) if n != self.model.ground)[:4],
            data=data,
        )

    def _resistor(self, ref: str):
        ohms = self.facts["resistors"].get(ref) or ohms_of(self.board.parts[ref].value)
        if not ohms:
            return None
        a, b = self.ends(ref)
        cc = {self.supply.get("cc"), self.supply.get("cc_flipped")} - {None}
        if cc & {a, b}:
            side = "one way up" if self.supply.get("cc") in (a, b) else "the other way up"
            return (
                f"{ref} joins {self.line(next(iter(cc & {a, b})))} to ground through {show(ohms, 'Ω')}. A USB-C "
                f"charger "
                f"looks for about 5.1 kΩ there, roughly {show(CC_RANGE[0], 'Ω')} to {show(CC_RANGE[1], 'Ω')}, "
                f"before it "
                f"switches 5 V on when the plug is {side}.",
                f"{show(ohms, 'Ω')} to ground tells a USB-C charger to switch on",
                {"cc": side, "ohms": ohms},
            )
        if split := self.divider(ref):
            return split
        va, vb = self.volts(a), self.volts(b)
        led = next((r for n in (a, b) for r in self.on(n) if self.kinds[r] == "led"), None)
        if led and led not in self.facts.get("leds", {}):
            return self._led(led)
        if va is None or vb is None:
            return None
        drop = abs(va - vb)
        amps = drop / ohms
        if amps < 2e-6:
            return (
                f"On a healthy board both ends of {ref} sit at the same voltage, so almost no current flows in its "
                f"{show(ohms, 'Ω')}.",
                "Almost no current in normal use",
                {"amps": 0.0, "ohms": ohms},
            )
        text = (
            f"{ref} is {show(ohms, 'Ω')} with {drop:.2f} V across it, so about {amount(amps, 'A')} flows "
            f"and it gives off "
            f"{watts(drop * amps)}."
        )
        return (
            text,
            f"{drop:.2f} V / {show(ohms, 'Ω')} = {amount(amps, 'A')}",
            {"amps": amps, "ohms": ohms, "drop": drop},
        )

    def divider(self, ref: str):
        """Resistors in a row from a supply to ground, with something tapping the middle."""
        res, ground = self.facts["resistors"], self.model.ground

        def walk(net: str, came: str, chain: list[str], taps: list[str]):
            if net == ground or net in self.power:
                return net, chain, taps
            on = [r for r in self.on(net) if r in res and r != came]
            if len(on) != 1:
                return None
            a, b = self.ends(on[0])
            return walk(b if a == net else a, on[0], [*chain, on[0]], [*taps, net]) if len(chain) < 6 else None

        if ref not in res:
            return None
        a, b = self.ends(ref)
        left, right = walk(a, ref, [], []), walk(b, ref, [], [])
        if not left or not right or {left[0], right[0]} & {ground} == set() or left[0] == right[0]:
            return None
        if left[0] == ground:
            left, right = right, left
        order = [*reversed(left[1]), ref, *right[1]]
        middles = [*reversed(left[2]), *right[2]]
        total, top = sum(res[r] for r in order), left[0]
        tapped = [n for n in middles if any(self.kinds[r] in ("chip", "connector") for r in self.on(n))]
        if len(order) < 2 or not tapped:
            return None
        at = tapped[0]
        below = sum(res[r] for r in order[middles.index(at) + 1 :])
        share, volts = below / total, self.volts(top) or 0
        return (
            f"{names(order)} stand in a row from {self.line(top)} to ground. {capital(self.line(at))} taps in where "
            f"{show(below, 'Ω')} of the {show(total, 'Ω')} is below it, so it sits at {100 * share:.0f}% "
            f"of {volts:.2f} V: "
            f"{share * volts:.2f} V.",
            f"{show(below, 'Ω')} / {show(total, 'Ω')} x {volts:.2f} V = {share * volts:.2f} V",
            {"divider": order, "at": at, "volts": share * volts, "top": top},
        )

    def _led(self, ref: str):
        listed = self.facts.get("leds", {})
        cathode, anode = self.ends(ref)
        series = next(
            (
                r
                for n in (anode, cathode)
                for r in self.on(n)
                if self.kinds[r] == "resistor" and n != self.model.ground and n not in self.power
            ),
            None,
        )
        if ref in listed and (amps := self.now.amps.get(ref, 0.0)) > 2e-5:
            text = f"{ref} takes about {listed[ref]:g} V and runs on {amount(amps, 'A')} on a healthy board"
            text += f", set by {series} ({self.value(series)})." if series else "."
            return (
                text,
                f"About {amount(amps, 'A')} at {listed[ref]:g} V",
                {"amps": amps, "series": series, "lit": True},
            )
        ohms = self.facts["resistors"].get(series) or ohms_of(self.board.parts[series].value) if series else None
        if not series or not ohms:
            return None
        a, b = self.ends(series)
        drive = b if a in (anode, cathode) else a
        chip = next((r for r in self.on(drive) if self.kinds[r] == "chip"), None)
        rail = next((load["net"] for load in self.facts.get("loads", []) if load["part"] == chip), None)
        if not chip or not rail:
            return None
        volts = self.volts(rail) or 0
        amps = max(volts - LED_GUESS, 0) / ohms
        return (
            f"{ref} is driven by {self.who(chip)} over {self.line(drive)}, through {series} "
            f"({show(ohms, 'Ω')}). It is dark "
            f"until the program switches that line to {volts:.1f} V; then roughly {amount(amps, 'A')} flows "
            f"if the light "
            f"takes about {LED_GUESS:g} V.",
            f"({volts:.1f} V - {LED_GUESS:g} V) / {show(ohms, 'Ω')} = {amount(amps, 'A')}, only when the "
            f"program drives it",
            {"amps": amps, "series": series, "chip": chip, "drive": drive, "lit": False},
        )

    def _regulator(self, ref: str):
        reg = self.regs.get(ref)
        if not reg:
            return None
        into, out = self.volts(reg["in"]) or 0, self.volts(reg["out"]) or reg["volts"]
        amps, drop = self.now.amps.get(ref, 0.0), into - out
        heat, spare = amps * drop, drop - reg["dropout"]
        text = (
            f"{ref} takes in {into:.2f} V and gives out {out:.2f} V, so it burns {drop:.2f} V times the "
            f"current as heat. "
        )
        if amps > 0.002:
            text += f"The parts on this board draw about {amount(amps, 'A')} through it, which makes {watts(heat)}. "
        else:
            text += f"With nothing plugged in it makes almost no heat; 100 mA of load would make {watts(0.1 * drop)}. "
        text += (
            f"It needs about {reg['dropout']:g} V of headroom and has {drop:.2f} V. It can pass about "
            f"{amount(reg['limit'], 'A')}."
        )
        if heat > 0.0005:
            detail = f"{into:.2f} V in, {out:.2f} V out: {drop:.2f} V x {amount(amps, 'A')} = {watts(heat)}"
        else:
            detail = f"{into:.2f} V in, {out:.2f} V out, almost no load on a bare board"
        return (
            text,
            detail,
            {
                "in": into,
                "out": out,
                "amps": amps,
                "watts": heat,
                "drop": drop,
                "spare": spare,
                "limit": reg["limit"],
                "dropout": reg["dropout"],
            },
        )

    def _capacitor(self, ref: str):
        size = farads(self.board.parts[ref].value)
        a, b = self.ends(ref)
        ground = self.model.ground
        if ground not in (a, b):
            return (
                f"{ref} sits between {self.line(a)} and {self.line(b)}. No steady current passes a capacitor, "
                f"so it only "
                f"hands over quick changes.",
                "Passes only quick changes",
                {"role": "series"},
            )
        net = a if b == ground else b
        others = [r for r in self.on(net) if r != ref and self.kinds[r] == "capacitor"]
        volts = self.volts(net)
        if any(self.kinds[r] == "crystal" for r in self.on(net)):
            return (
                f"{ref} ({self.value(ref)}) loads one side of the crystal. Its size trims the beat, so the two sides "
                "should match.",
                "Crystal load capacitor",
                {"role": "crystal", "net": net, "farads": size},
            )
        if net in self.power:
            total = sum(filter(None, (farads(self.board.parts[r].value) for r in [ref, *others])))
            role = "holds a small reserve of charge" if (size or 0) >= 9e-7 else "catches very fast dips"
            text = f"{ref} ({self.value(ref)}) sits from {self.line(net)} ({volts or 0:.2f} V) to ground and {role}."
            if others:
                text += (
                    f" {len(others)} other capacitor{'s' if len(others) > 1 else ''} "
                    f"share{'' if len(others) > 1 else 's'} "
                    f"that line: {names(others, 8)}, about {amount(total, 'F')} in all."
                )
            return (
                text,
                f"{role}, beside {len(others)} others on the line" if others else role,
                {"role": "reserve" if (size or 0) >= 9e-7 else "fast", "net": net, "farads": size, "others": others},
            )
        if timing := self.delay(net):
            return timing
        return (
            f"{ref} sits from {self.line(net)} to ground and smooths what happens on it.",
            "Smooths the line",
            {"role": "smooth", "net": net, "farads": size},
        )

    def delay(self, net: str):
        """How long a resistor takes to fill the capacitors on a line."""
        caps = [r for r in self.on(net) if self.kinds[r] == "capacitor" and self.model.ground in self.nets(r)]
        size = sum(filter(None, (farads(self.board.parts[r].value) for r in caps)))
        ups = [
            r for r in self.on(net) if r in self.facts["resistors"] and (set(self.ends(r)) - {net}) & set(self.power)
        ]
        if not size or not ups:
            return None
        ohms = 1 / sum(1 / self.facts["resistors"][r] for r in ups)
        tau = ohms * size
        return (
            f"{names(ups)} ({show(ohms, 'Ω')}) fill{'s' if len(ups) == 1 else ''} {names(caps)} "
            f"({amount(size, 'F')}) on "
            f"{self.line(net)}. That takes about {amount(tau, 's')} to get two thirds of the way, a short pause after "
            f"power-up or a button press.",
            f"{show(ohms, 'Ω')} x {amount(size, 'F')} = {amount(tau, 's')}",
            {"role": "delay", "net": net, "seconds": tau, "caps": caps, "ups": ups},
        )

    def _diode(self, ref: str):
        if ref not in self.facts.get("diodes", {}):
            return None
        cathode, anode = self.ends(ref)
        va, vc, amps = self.volts(anode), self.volts(cathode), self.now.amps.get(ref, 0.0)
        if va is None or vc is None or amps < 1e-6:
            return (
                f"{ref} lets current go from {self.line(anode)} to {self.line(cathode)} only. Nothing flows in it when "
                f"the board runs from {self.who(self.supply['part'])}.",
                "Carries nothing in normal use",
                {"amps": 0.0},
            )
        return (
            f"{ref} lets current go from {self.line(anode)} ({va:.2f} V) to {self.line(cathode)} ({vc:.2f} "
            f"V) and never "
            f"back. It costs {va - vc:.2f} V and carries about {amount(amps, 'A')}.",
            f"{va:.2f} V in, {vc:.2f} V out, about {amount(amps, 'A')}",
            {"amps": amps, "drop": va - vc},
        )

    def _through(self, ref: str):
        amps = self.now.amps.get(ref, 0.0)
        a, b = self.ends(ref)
        return (
            f"{ref} joins {self.line(a)} to {self.line(b)}, and a meter sees almost a plain wire. About "
            f"{amount(amps, 'A')} passes through it on a healthy board.",
            f"Nearly 0 Ω, carries about {amount(amps, 'A')}",
            {"amps": amps},
        )

    def _load(self, ref: str):
        loads = [x for x in self.facts.get("loads", []) if x["part"] == ref]
        if ref == self.supply["part"]:
            amps = self.now.amps.get("supply", 0.0)
            if amps < 0.0005:
                return (
                    f"With nothing else plugged in, the board draws almost nothing from {self.who(ref)}.",
                    "Almost no current on a bare board",
                    {"amps": amps},
                )
            return (
                f"With nothing else plugged in, the whole board draws about {amount(amps, 'A')} from {self.who(ref)}, "
                f"so {watts(amps * self.supply['volts'])}.",
                f"About {amount(amps, 'A')} at {self.supply['volts']:g} V",
                {"amps": amps},
            )
        if not loads:
            return None
        said = [f"{amount((self.volts(x['net']) or 0) / x['running'], 'A')} from {self.line(x['net'])}" for x in loads]
        total = sum((self.volts(x["net"]) or 0) ** 2 / x["running"] for x in loads)
        return (
            f"The bench counts on {self.who(ref)} taking about {names(said)} while it runs, so roughly {watts(total)}. "
            "What the program does changes this a lot.",
            f"About {names(said)}, a typical figure",
            {"watts": total},
        )

    # ---- other things

    def seat(self, ref: str) -> Fact:
        """Where to find a part: which area of the board, and what is next to it."""
        part, b = self.board.parts[ref], self.board
        xs = [x for p in b.parts.values() for x in (p.bbox[0], p.bbox[2])]
        ys = [y for p in b.parts.values() for y in (p.bbox[1], p.bbox[3])]
        points = [pt for line in b.outline for pt in line]
        if points:
            xs, ys = [p[0] for p in points], [p[1] for p in points]
        cx, cy = (part.bbox[0] + part.bbox[2]) / 2, (part.bbox[1] + part.bbox[3]) / 2
        fx, fy = (cx - min(xs)) / max(max(xs) - min(xs), 1), (cy - min(ys)) / max(max(ys) - min(ys), 1)
        across = "left" if fx < 0.36 else "right" if fx > 0.64 else ""
        down = "top" if fy < 0.36 else "bottom" if fy > 0.64 else ""
        area = f"near the {down} {across}".replace("  ", " ").strip() if down or across else "in the middle"
        area = (
            area + " corner"
            if down and across
            else area + " edge"
            if (down or across) and (min(fx, fy) < 0.12 or max(fx, fy) > 0.88)
            else area
        )
        near = sorted(
            (r for r, p in b.parts.items() if r != ref and p.side == part.side and self.kinds[r] != "other"),
            key=lambda r: math.dist((b.parts[r].x, b.parts[r].y), (part.x, part.y)),
        )[:2]
        side = "front" if part.side == "front" else "back"
        say = f"{ref} is {area} on the {side} of the board as drawn, closest to {names([self.who(r) for r in near])}."
        return Fact(f"seat:{ref}", "part", f"{ref}, where it sits", f"{capital(area)}, {side} side", say, (ref,))

    def spare(self, ref: str) -> Fact:
        card = repair.card(self.model, ref)
        say = (
            f"To replace {ref} you need: {card['spare']}. Tools: {', '.join(card['tools'])}. Steps: "
            f"{' '.join(card['steps'])} {card['caution']}"
        )
        return Fact(f"spare:{ref}", "part", f"{ref}, the spare", capital(card["spare"]), say, (ref,), data=card)

    def about(self) -> Fact:
        src, f = self.facts["source"], self.facts
        kinds: dict[str, int] = {}
        for k in self.kinds.values():
            kinds[k] = kinds.get(k, 0) + 1
        limits = self.model.fault_list
        say = (
            f"{f['name']} by {src['author']}, licence {src['licence']}. {len(self.board.parts)} parts on "
            f"{len(self.board.nets)} lines. It takes {self.supply['volts']:g} V in at {self.who(self.supply['part'])}. "
            f"{src['built']} The bench cannot see: {'; '.join(limits['outside'])}."
        )
        if limits["checks"]:
            say += f" It can weigh: {'; '.join(limits['checks'])}."
        return Fact(
            "board",
            "board",
            f["name"],
            f"By {src['author']}, {src['licence']}. {src['built']}",
            say,
            url=src["url"],
            data={"kinds": kinds},
        )

    def find(self, words: str) -> Fact | None:
        """Parts by role, value or package."""
        said = {w for w in re.findall(r"[a-z0-9.]{3,}", words.lower())} - _DULL
        scored = []
        for ref, p in self.board.parts.items():
            hay = f"{ref} {p.value} {p.footprint} {self.kinds[ref]} {self.jobs.get(ref, '')}".lower()
            hits = sum(bool(re.search(rf"(?<![a-z0-9]){re.escape(w)}", hay)) for w in said)
            if hits:
                scored.append((-hits, ref))
        if not scored:
            return None
        best = min(scored)[0]
        refs = [r for s, r in sorted(scored) if s == best][:12]
        rows = "; ".join(f"{r} ({self.value(r) or self.kinds[r]}): {self.jobs.get(r, '')}" for r in refs)
        return Fact(
            f"find:{' '.join(sorted(said))}", "part", f"{len(refs)} matching parts", names(refs, 8), rows, tuple(refs)
        )

    def pinout(self, name: str) -> tuple | None:
        """(in pin, out pin, headroom, most current) for a regulator family with a known pinout."""
        return next((tuple(rest) for pattern, *rest in PINOUTS if pattern.search(name)), None)

    @cached_property
    def floating(self) -> set[str]:
        return {n for n in self.board.nets if self.ohms.between(self.model.node(n)) > FLOATS}


MODE_SAID = {
    "open": "open",
    "short": "shorted inside",
    "dead": "giving no output",
    "wrong": "the wrong value",
    "through": "letting the full input through",
    "stuck": "stuck in the pressed position",
}


def said_mode(desk: Desk, ref: str, mode: str) -> str:
    if mode.startswith("open_"):
        return f"open at pin {mode[5:]}"
    if mode == "stuck" and desk.facts["switches"][ref].get("rests_on"):
        return "stuck in the other position"
    return "giving the wrong voltage" if mode == "wrong" and desk.kinds[ref] == "regulator" else MODE_SAID[mode]


@lru_cache(maxsize=600)
def _fail(desk: Desk, ref: str, mode: str, fault: Fault | None) -> Fact | None:
    try:
        r = sandbox.compare(desk.model, ref, mode, fault)
    except (KeyError, ArithmeticError, RuntimeError, StopIteration, ValueError):
        return None
    moved = [(n, a, b) for n, a, b in r["nets"] if abs(a - b) > max(0.12, 0.06 * max(a, b))]
    order = {n: i for i, n in enumerate(desk.power)}
    moved.sort(key=lambda x: (order.get(x[0], 99), -abs(x[1] - x[2])))
    rails = [m for m in moved if m[0] in order]
    held = [n for n in desk.power if n not in {m[0] for m in moved}]
    out_pins = []
    for head, pins in desk.facts["headers"].items():
        for pin in pins:
            a, b = r["healthy"].get(f"V:{head}.{pin}"), r["broken"].get(f"V:{head}.{pin}")
            if isinstance(a, float) and isinstance(b, float) and abs(a - b) > 0.3 and not rails:
                out_pins.append((head, pin, a, b))
    lights = [(x["part"], x["before"], x["after"]) for x in r["lights"] if x["before"] != x["after"]]
    seen = [desk.model.symptoms[s]["label"] for s in desk.model.symptoms if s in r["seen"]]
    before, after = r["amps"]
    odd = [
        t
        for t, v in r["broken"].items()
        if t in desk.model.tests
        and not desk.model.tests[t].choices
        and desk.model.tests[t].is_healthy(r["healthy"][t])
        and not desk.model.tests[t].is_healthy(v)
    ]
    how = f"{ref} {said_mode(desk, ref, mode)}"
    bits = [f"{desk.line(n)} goes from {a:.2f} V to {b:.2f} V" for n, a, b in moved[:6]]
    bits += [f"{h} pin {p} goes from {a:.2f} V to {b:.2f} V" for h, p, a, b in out_pins]
    if held:
        bits.append(f"{names([desk.line(n) for n in held])} stay{'s' if len(held) == 1 else ''} as before")
    bits += [f"the light {p} goes {'on' if b else 'off'}" for p, _, b in lights]
    if abs(after - before) > max(0.02, 0.15 * max(before, after)):
        bits.append(f"the current from the supply goes from {amount(before, 'A')} to {amount(after, 'A')}")
    say = (
        f"With {how}: {'; '.join(bits)}."
        if moved or lights or out_pins
        else (f"With {how}, no steady voltage on the board changes{'' if not odd else ' by much'}.")
    )
    if odd:
        tests = desk.model.tests
        say += (
            " Readings that give it away: "
            + "; ".join(f"{desk.label(t)} reads {show(r['broken'][t], tests[t].unit)}" for t in odd[:4])
            + "."
        )
    if seen:
        say += f" You would notice: {'; '.join(lower(s) for s in seen)}."
    worst = rails[0] if rails else moved[0] if moved else None
    detail = (
        f"{capital(desk.line(worst[0]))}: {worst[1]:.2f} V to {worst[2]:.2f} V"
        if worst
        else f"{len(odd)} readings change"
        if odd
        else "No steady reading changes"
    )
    return Fact(
        f"fail:{ref}:{mode}:{fault.size if fault else ''}",
        "simulation",
        capital(how),
        detail,
        say,
        (ref,),
        tuple(m[0] for m in moved[:5]),
        data={
            "moved": moved,
            "rails": rails,
            "held": held,
            "lights": lights,
            "seen": seen,
            "odd": odd,
            "amps": (before, after),
            "how": how,
            "pins": out_pins,
            "broken": r["broken"],
        },
    )


@lru_cache(maxsize=40)
def desk_of(pred: Predictions) -> Desk:
    return Desk(pred)
