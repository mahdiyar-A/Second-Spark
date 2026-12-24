"""Work out the electrical facts of a board nobody has described yet, from its KiCad file alone.

`suggest` makes a short plan a person can check: where power comes in, which net is ground, what each regulator makes.
`describe` turns the checked plan into the same facts and fault list the built-in boards have. Healthy readings are not
guessed: they are solved from the circuit. What the file cannot tell (how a chip behaves inside) is left out.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace

from backend.board.graph import ends_of, kind_of
from backend.board.parse import Board, BoardError

from . import corrections
from .model import GND, OL, BoardModel, Fault, show

__all__ = ["BoardPlan", "Regulator", "check_plan", "describe", "may_regulate", "replace", "sketch", "suggest"]

MAX_FAULTS = 90
MAX_PARTS = 260
LED_VOLTS = 2.0
SUPPLY_NAME = re.compile(r"vbus|^/?\+?5v|vin|vusb|usb_?5v|vsys|^/?vcc|bat", re.I)
GROUND_NAME = re.compile(r"^/?(a|d|p)?gnd\d*$|^/?vss$|^/?0v$", re.I)
RESET_NAME = re.compile(r"n?re?se?t|^/?~?\{?en\}?$|/en$|/run$|^run$", re.I)
CC_NAME = re.compile(r"cc1|cc2", re.I)
USB_POWER = re.compile(r"VBUS|VCC|[AB][49]B?[1249]*$")  # what a USB socket calls its supply contacts
VOLTS = (
    (re.compile(r"(\d{1,2})v(\d{1,2})", re.I), lambda m: float(f"{m[1]}.{m[2]}")),
    (re.compile(r"(\d{1,2}(?:\.\d{1,2})?)\s*v", re.I), lambda m: float(m[1])),
    (re.compile(r"-(\d\.\d{1,2})"), lambda m: float(m[1])),
    (re.compile(r"[A-Z](\d)(\d)2[A-Z]{2}"), lambda m: float(f"{m[1]}.{m[2]}")),  # XC6206P332MR
    (re.compile(r"-(\d)(\d)\b"), lambda m: float(f"{m[1]}.{m[2]}")),
    (re.compile(r"ST(\d)(\d)T3|-(\d)(\d)GJ5"), lambda m: float(f"{m[1] or m[3]}.{m[2] or m[4]}")),  # NCP1117, RT9080
)
# Regulator families whose pins never move: (pattern, in, out, dropout, most current).
PINOUTS = (
    (re.compile(r"1117", re.I), "3", "2", 1.1, 0.9),
    (re.compile(r"XC6206|MCP170[02]|ME6206|662K", re.I), "3", "2", 0.25, 0.2),
    (re.compile(r"AP2112|LP2985|MIC52|RT9\d{3}|SPX3819|TLV70|ME6211|AP212|TLV755|LP5907", re.I), "1", "5", 0.3, 0.5),
    (re.compile(r"HT7[1357]", re.I), "2", "3", 0.1, 0.1),
    (re.compile(r"L?M?78\d\d|780\d", re.I), "1", "3", 2.0, 1.0),
)
# Single-cell chargers. With no battery fitted they hold their output at 4.2 V.
CHARGERS = (
    (re.compile(r"MCP7383[12](?!T?-[3-9])|MCP73812|LTC4054|TP4054|BL4054", re.I), "4", "3"),
    (re.compile(r"TP4056", re.I), "4", "5"),
)
SAME = re.compile(r"/?\+?5(\.0)?V$", re.I)  # the main 5 V line, which a transistor joins to USB
LIMITS = (*PINOUTS, *((pattern, into, out, 0.1, 0.5) for pattern, into, out in CHARGERS))
# Switching regulators that only step down. Their output is found on the far side of the coil.
STEP_DOWN = re.compile(r"AP6[23]\d{3}|AP3429|TPS62\d{2,3}|TPS56\d{3}|TLV62\d{3}|SY80\d{2}|LMR14\d{3}|MP2307", re.I)
WEIGHTS = {
    "connector": {"open": 1.5}, "regulator": {"dead": 1.4, "short": 0.6, "wrong": 0.3, "through": 0.4},
    "chip": {"short": 0.8}, "capacitor": {"short": 0.6}, "resistor": {"open": 0.5, "wrong": 0.3},
    "ferrite": {"open": 0.6}, "fuse": {"open": 1.0}, "diode": {"open": 0.8}, "led": {"open": 0.8},
}  # fmt: skip


@dataclass(frozen=True)
class Regulator:
    ref: str
    into: str
    out: str
    volts: float


@dataclass(frozen=True)
class BoardPlan:
    ground: str
    part: str  # where power comes in
    net: str
    volts: float
    regulators: tuple[Regulator, ...] = ()
    jobs: dict[str, str] = field(default_factory=dict)
    name: str = "Your board"
    # Corrections by the person, on top of what the file says.
    values: dict[str, str] = field(default_factory=dict)  # part to printed value
    labels: dict[str, str] = field(default_factory=dict)  # line to name
    healthy: dict[str, tuple[float, float | None]] = field(default_factory=dict)  # spot to range
    about: dict[str, str] = field(default_factory=dict)  # where the board comes from


def ohms_of(value: str) -> float | None:
    """5.1k, 5k1, 4K7, 100R, 0R, 1M, 330, 27R 1%. None when it does not say."""
    text = value.replace("Ω", "R").replace(",", ".").split("/")[0].strip()
    if m := re.match(r"(\d+)([RkKMm])(\d+)\b", text):
        number, unit = float(f"{m[1]}.{m[3]}"), m[2]
    elif m := re.match(r"(\d+(?:\.\d+)?)\s*([RkKM]?)(?:eg)?(?:ohms?)?(?:\b|$)", text, re.I):
        number, unit = float(m[1]), m[2]
    else:
        return None
    found = number * {"k": 1e3, "K": 1e3, "M": 1e6}.get(unit, 1.0)
    return found if found <= 1e8 else None


def volts_of(text: str) -> float | None:
    for pattern, read in VOLTS:
        if m := pattern.search(text):
            volts = read(m)
            if 0.6 <= volts <= 30:
                return volts
    return 5.0 if re.search("vbus|vusb", text, re.I) else None


def name_of(net: str) -> str:
    return re.sub(r"^Net-\((.+?)-?(Pad)?([^-()]*)\)$", r"\1 pin \3", net).strip("/").replace("_", " ").replace("~", "")


def suggest(board: Board, name: str = "") -> BoardPlan:
    """A first guess. The person checks it, so a wrong guess costs a click, not a wrong diagnosis."""
    if len(board.parts) > MAX_PARTS:
        raise BoardError(f"This board has {len(board.parts)} parts. The bench can take up to {MAX_PARTS}.")
    if not board.nets:
        raise BoardError("No part on this board is connected to anything, so there is nothing to work out.")
    sizes = {n: len(pins) for n, pins in board.nets.items()}
    named = [n for n in sizes if GROUND_NAME.match(n)]
    ground = max(named or sizes, key=sizes.get)

    def doors():
        for ref, part in board.parts.items():
            if kind_of(board, ref) != "connector":
                continue
            usb = bool(re.search(r"usb|4uconn|microb|minib", f"{part.footprint} {part.value}", re.I))
            for net in {p.net for p in part.pads if p.net and p.net != ground}:
                m = SUPPLY_NAME.search(net)
                fed = any(p.net == net and USB_POWER.match(p.number) for p in part.pads)
                sure = usb and (fed or bool(re.search("vbus|5v|v_?usb", net, re.I)))
                yield sure * 8 + bool(m) * 3 + (volts_of(net) == 5) + _rank(net), ref, net

    found = sorted(doors(), key=lambda d: (-d[0], d[1], d[2]))
    if not found:
        raise BoardError("This board has no connector, so the bench cannot tell where power comes in.")
    score, part, net = found[0]
    regulators = []
    for ref in board.parts:
        if guess := _regulator(board, ref, ground):
            regulators.append(guess)
    volts = 5.0 if score >= 8 else volts_of(net) or (3.7 if re.search("bat", net, re.I) else 5.0)
    plan = BoardPlan(ground, part, net, volts, tuple(regulators), {}, name or board.name)
    return _without_other_doors(board, plan)


def _rank(net: str) -> float:
    """Between lines that could all be the way in: the raw input first, a battery last."""
    if re.search("bat", net, re.I):
        return -1.0
    if re.search(r"^(vin|raw|vraw)$", net, re.I):
        return 0.5
    return 2.5 if re.fullmatch(r"\+?3(\.|v)3v?", net, re.I) else 0.0


def _without_other_doors(board: Board, plan: BoardPlan) -> BoardPlan:
    """Leave out a regulator that only works from another way in, such as the 5 V one behind a barrel jack."""
    kept = tuple(r for r in plan.regulators if r.volts < plan.volts)
    if len(kept) == len(plan.regulators):
        return plan
    try:
        reached = _Draft(board, replace(plan, regulators=kept)).power
    except BoardError:
        return plan
    return replace(plan, regulators=tuple(r for r in plan.regulators if r in kept or r.into in reached))


def _nameless(board: Board, ref: str, ground: str) -> bool:
    """Netlists do not say what a chip is. A small one between two lines named after voltages is a fair guess."""
    part = board.parts[ref]
    nets = {p.net for p in part.pads if p.net}
    return (not part.value.strip() and bool(re.match(r"(U|IC|VR|REG)\d", ref)) and len(part.pads) <= 6 and ground in nets
            and len({volts_of(n) for n in nets - {ground}} - {None}) > 1)  # fmt: skip


def _regulator(board: Board, ref: str, ground: str) -> Regulator | None:
    part = board.parts[ref]
    if kind_of(board, ref) != "regulator" and not _nameless(board, ref, ground):
        return None
    at = {p.number: p.net for p in part.pads if p.net and p.net != ground}
    volts = volts_of(part.value)
    for pattern, into, out in CHARGERS:
        if pattern.search(part.value):
            return Regulator(ref, at[into], at[out], 4.2) if into in at and out in at else None
    if STEP_DOWN.search(part.value):
        return _step_down(board, ref, at, volts)
    for pattern, into, out, *_ in PINOUTS:
        if pattern.search(part.value) and into in at and out in at:
            return Regulator(ref, at[into], at[out], volts or volts_of(at[out]) or 3.3)
    if set(at) >= {"1", "5"} and re.match(r"SOT-?23-?5", part.footprint) and "2" not in at and volts:
        return Regulator(ref, at["1"], at["5"], volts)  # the usual five-leg shape: in, ground, enable, spare, out
    known = [(v, n) for n in dict.fromkeys(at.values()) if (v := volts_of(n))]
    if len(known) < 2:
        return None
    (low, out), (_, into) = min(known), max(known)
    return Regulator(ref, into, out, volts or low)


def _step_down(board: Board, ref: str, at: dict[str, str], volts: float | None) -> Regulator | None:
    """Follow the switching pin through its coil. Only when the drawing leaves no doubt."""
    mine, found = set(at.values()), []
    for coil, part in board.parts.items():
        nets = {p.net for p in part.pads if p.net}
        if kind_of(board, coil) == "ferrite" and len(nets) == 2 and len(nets & mine) >= 1:
            for switched in nets & mine:
                (out,) = nets - {switched}
                if len(board.nets[switched]) <= 6 and not volts_of(switched):
                    found.append((switched, out))
    if len(found) != 1:
        return None
    (switched, out), volts = found[0], volts or volts_of(found[0][1])
    ins = [n for n in mine - {switched, out} if SUPPLY_NAME.search(n) and not re.search("en|pg", n, re.I)]
    if re.search("SY8089", board.parts[ref].value) and at.get("3") == switched and "2" not in at:
        ins = [at["4"]] if "4" in at else []
    return Regulator(ref, ins[0], out, volts) if len(ins) == 1 and volts else None


def may_regulate(board: Board, ref: str) -> bool:
    """Whether a person might want to say that this part makes a supply."""
    nets = {p.net for p in board.parts[ref].pads if p.net}
    return kind_of(board, ref) in ("regulator", "chip", "other") and len(nets) >= 3


def sketch(board: Board, plan: BoardPlan) -> dict:
    return _Draft(board, plan).facts()


def check_plan(board: Board, plan: BoardPlan) -> None:
    """Refuse a plan the solver could not use, with a message a person can act on."""
    if plan.ground not in board.nets:
        raise BoardError("Choose which line is ground.")
    if plan.part not in board.parts or plan.net not in {p.net for p in board.parts[plan.part].pads}:
        raise BoardError("Choose a power input: a connector and the line it feeds.")
    if plan.net == plan.ground:
        raise BoardError("Power and ground cannot be the same line.")
    if not 1.0 <= plan.volts <= 24:
        raise BoardError("The bench only works on boards fed with 1 to 24 volts.")
    outs = [r.out for r in plan.regulators]
    for r in plan.regulators:
        if r.ref not in board.parts or r.into not in board.nets or r.out not in board.nets:
            raise BoardError(f"The regulator {r.ref} is joined to a line this board does not have.")
        if r.into == r.out or plan.ground in (r.into, r.out) or not 0.6 <= r.volts <= 24:
            raise BoardError(f"Check {r.ref}: it needs two different lines and a voltage between 0.6 and 24.")
    if len(set(outs)) != len(outs) or plan.net in outs:
        raise BoardError("Two supplies feed the same line in this plan. Remove one of them.")
    corrections.check(board, plan)


class _Draft:
    def __init__(self, board: Board, plan: BoardPlan):
        check_plan(board, plan)
        self.board, self.plan = board, plan = corrections.corrected(board, plan), plan
        self.kinds = {ref: kind_of(board, ref) for ref in board.parts}
        self.fed = {r.ref: r for r in plan.regulators}
        self.simple = {
            ref: tuple(board.parts[ref].pad(n).net for n in ends_of(board, ref))
            for ref, kind in self.kinds.items()
            if kind in ("resistor", "capacitor", "led", "diode", "ferrite", "fuse")
            and len({p.number for p in board.parts[ref].pads if p.number}) == 2
        }
        self.simple = {ref: nets for ref, nets in self.simple.items() if all(nets) and nets[0] != nets[1]}
        self.inner: dict[str, dict] = {}  # what passes power on or makes a small supply, but is not a suspect
        self.power = self._power()

    def _power(self) -> dict[str, float]:
        """Follow the power from the input: through fuses, coils, diodes and regulators. Net to rough volts."""
        reach, queue = {self.plan.net: self.plan.volts}, [self.plan.net]
        while queue:
            net = queue.pop(0)
            for ref, (a, b) in self.simple.items():
                kind, other = self.kinds[ref], b if a == net else a if b == net else None
                wire = kind == "resistor" and (ohms_of(self.board.parts[ref].value) or 1) < 0.5 and "0" in (
                    self.board.parts[ref].value)  # fmt: skip
                passes = kind in ("ferrite", "fuse") or wire or (kind == "diode" and net == b)
                if passes and other and other != self.plan.ground and other not in reach:
                    reach[other] = reach[net] - (0.3 if kind == "diode" else 0)
                    queue.append(other)
            for r in self.plan.regulators:
                if r.into == net and r.out not in reach:
                    reach[r.out] = min(r.volts, reach[net])
                    queue.append(r.out)
            if not queue:
                queue += self._passed_on(reach)
        return reach

    def _passed_on(self, reach: dict[str, float]) -> list[str]:
        """Two things the file does not say in words, but whose pins never move."""
        for ref, part in self.board.parts.items():
            at = {p.number: p.net for p in part.pads if p.net}
            if ref in self.inner:
                continue
            if len(set(at.values())) == 3 == len(at) and re.match(r"(Q|T|TR|FET)\d", ref):
                for into in [n for n in at.values() if n in reach]:
                    out = next((n for n in at.values() if n not in reach and n != self.plan.ground and SAME.match(n)
                                and abs((volts_of(n) or 0) - reach[into]) < 0.5), None)  # fmt: skip
                    gate = set(at.values()) - {into, out}
                    if out is None or gate & (set(reach) | {self.plan.ground}):
                        continue  # the gate must hang on the other way in, so the switch is on when that is empty
                    self.inner[ref] = {"in": into, "out": out, "volts": self.plan.volts, "dropout": 0.02,
                                       "limit": 1.5, "off_in": 50000, "off_out": 50000}  # fmt: skip
                    reach[out] = reach[into]
                    return [out]
            if re.search("RP2040", f"{part.value} {part.footprint}") and at.get("44") in reach:
                out = at.get("45")
                if out and out not in reach and out == at.get("23") == at.get("50"):
                    self.inner[ref] = {"in": at["44"], "out": out, "volts": 1.1, "dropout": 0.3, "limit": 0.1,
                                       "off_in": 40000, "off_out": 9000}  # fmt: skip
                    reach[out] = 1.1
                    return [out]
        return []

    def facts(self) -> dict:
        b, plan, ground = self.board, self.plan, self.plan.ground
        kinds = self.kinds
        resistors = {
            ref: ohms
            for ref in self.simple
            if kinds[ref] == "resistor" and (ohms := ohms_of(b.parts[ref].value)) is not None
        }
        loads, headers = [], {}
        for ref, part in b.parts.items():
            made = self.inner.get(ref, {}).get("out")
            nets = [n for n in dict.fromkeys(p.net for p in part.pads) if n in self.power and n != made]
            if kinds[ref] == "chip" and ref not in self.fed:
                for i, net in enumerate(nets[:3]):
                    running = self.power[net] / (0.03 if i == 0 else 0.003)
                    loads.append({"part": ref, "net": net, "running": round(running, 1), "unpowered": 25000})
            if kinds[ref] == "connector" and ref != plan.part and sum(map(len, headers.values())) < 8:
                pins = [next(p.number for p in part.pads if p.net == net) for net in nets]
                if pins:
                    headers[ref] = pins[:3]
        regulators = {}
        for r in plan.regulators:
            if r.into in self.power:
                drop, limit = next(((d, a) for p, _, _, d, a in LIMITS if p.search(b.parts[r.ref].value)), (0.3, 0.8))
                regulators[r.ref] = {"in": r.into, "out": r.out, "volts": r.volts, "dropout": drop, "limit": limit,
                                     "off_in": 50000, "off_out": 30000}  # fmt: skip
        supply = {"part": plan.part, "net": plan.net, "volts": plan.volts, "limit": 1.5,
                  "pad": next(p.number for p in b.parts[plan.part].pads if p.net == plan.net)}  # fmt: skip
        ccs = [p.net for n in ("A5", "B5") for p in b.parts[plan.part].pads if p.number == n and p.net]
        pulled = {net for ref, (x, y) in self.simple.items() if ref in resistors and 4100 <= resistors[ref] <= 6300
                  for net, end in ((x, y), (y, x)) if end == ground}  # fmt: skip
        if len(ccs) == 2 and set(ccs) <= pulled:
            supply |= {"cc": ccs[0], "cc_flipped": ccs[1]}
        return {
            "name": plan.name[:60] or "Your board", "blurb": "Read from your own design file.", "difficulty": 3,
            "minutes": 6, "mask": "green",
            "source": {"url": "", "author": "you", "licence": "yours", "built": "Healthy readings are worked out from "
                       "the drawing, not measured."},
            "ground": [ground], "power": list(self.power),
            "net_labels": {ground: plan.labels.get(ground, "ground"), **{n: self._label(n) for n in b.nets if n != ground}},
            "supply": supply, "regulators": regulators, "resistors": resistors,
            "ferrites": {r: 0.2 for r in self.simple if kinds[r] in ("ferrite", "fuse")},
            "leds": {r: LED_VOLTS for r in self.simple if kinds[r] == "led"},
            "diodes": {r: 0.3 for r in self.simple if kinds[r] == "diode"},
            "inject": [r["out"] for r in regulators.values() if r["limit"] < 0.5],
            "inner": self.inner, "loads": loads, "pulls": [], "switches": {}, "headers": headers,
            "jobs": {ref: plan.jobs.get(ref, "")[:300] or self._job(ref) for ref in b.parts}, "symptoms": {}, "expected": {},
        }  # fmt: skip

    def _label(self, net: str) -> str:
        if net in self.plan.labels:
            return self.plan.labels[net].strip()
        if net == self.plan.net:
            return f"{self.plan.volts:g} V input"
        if net in self.power:
            return f"{name_of(net)} rail"
        return name_of(net)

    def _job(self, ref: str) -> str:
        kind, nets = self.kinds[ref], self.simple.get(ref)
        said = [self._label(n) if n != self.plan.ground else "ground" for n in nets or ()]
        if ref == self.plan.part:
            return "The way in for power."
        if ref in self.fed:
            r = self.fed[ref]
            if any(p.search(self.board.parts[ref].value) for p, *_ in CHARGERS):
                return f"The battery charger. It takes the {self._label(r.into)} and holds the battery at {r.volts:g} V."
            return f"The voltage regulator. It makes {r.volts:g} V from the {self._label(r.into)}."
        match kind:
            case "capacitor" if nets and self.plan.ground in nets:
                other = said[0] if nets[1] == self.plan.ground else said[1]
                return f"Keeps the {other} steady."
            case "resistor" | "capacitor" if nets:
                return f"Joins {said[0]} to {said[1]}."
            case "ferrite" if nets:
                return f"Lets power through from {said[1]} to {said[0]} but blocks fast noise."
            case "fuse":
                return "A fuse. It cuts the power on overload."
            case "diode" if nets:
                return f"Lets current flow from {said[1]} to {said[0]}, and never back."
            case "led":
                return "A light."
        return {
            "chip": "A chip.", "connector": "A connector for other things.", "switch": "A button or a switch.",
            "crystal": "The crystal. It gives a chip its steady beat.", "regulator": "A voltage regulator.",
        }.get(kind, "A part the bench does not test.")  # fmt: skip


def describe(board: Board, plan: BoardPlan) -> tuple[dict, dict]:
    """The facts and the fault list for a board, ready for BoardModel."""
    draft = _Draft(board, plan)
    board, facts = draft.board, draft.facts()
    add_symptoms(board, facts)
    add_expected(board, facts)
    faults = find_faults(board, facts)
    corrections.apply(facts, plan)
    return facts, faults


def add_symptoms(board: Board, facts: dict) -> None:
    """What a person could notice, written as rules on the solved circuit."""
    if facts["symptoms"]:
        return
    model = BoardModel(board, facts | {"expected": {}}, {"faults": {}})
    now = model.on_circuit(None, lambda _: 1.0, model.off_circuit().resistances()).solve()
    if now.v(facts["supply"]["net"]) < facts["supply"]["volts"] * 0.8:
        raise BoardError("With this plan the board would not switch on even when healthy. Check the power input, "
                         "the regulators and their voltages.")  # fmt: skip
    found = {}
    lit = [ref for ref in facts["leds"] if now.amps.get(ref, 0) > 0.0004]
    for ref in lit[:2]:
        found[f"dark_{ref}" if len(lit) > 1 else "dark"] = {
            "label": f"The light {ref} stays off", "when": {"led_off": ref},
            "complaint": f"The little light, {ref}, never comes on any more.",
            "look": f"Plug the board in. Does the light {ref} stay off?",
        }  # fmt: skip
    limits = []
    fed = [r["out"] for r in facts["regulators"].values()] + [load["net"] for load in facts["loads"]]
    for net in list(dict.fromkeys(fed or facts["power"][-1:])):
        if (volts := now.v(net)) > 0.5:
            limits += [{"below": [net, round(volts * 0.88, 2)]}, {"above": [net, round(volts * 1.15, 2)]}]
    for net in board.nets:
        if RESET_NAME.search(net) and net not in facts["power"] and (volts := now.v(net)) > 1.5:
            limits.append({"below": [net, round(volts * 0.6, 2)]})
    if limits:
        found["no_run"] = {
            "label": "It does not start or does nothing", "when": {"any": limits},
            "complaint": "It just does nothing when I plug it in.",
            "look": "Plug the board in. Does it fail to start or do its job?",
        }  # fmt: skip
    pins = [f"{ref}.{pin}" for ref, pins in facts["headers"].items() for pin in pins]
    if rules := [{"below": [p, round(now.v(p) * 0.88, 2)]} for p in pins if now.v(p) > 0.5]:
        found["no_header"] = {
            "label": "What I connect to it gets no power", "when": {"any": rules},
            "complaint": "Whatever I connect to it gets no power.",
        }  # fmt: skip
    if "cc" in facts["supply"]:
        found["one_way"] = {
            "label": "It only works with the USB plug one way up", "when": {"flip_differs": facts["supply"]["net"]},
            "complaint": "It works one way up, but not if I turn the plug over.",
            "look": "Turn the USB-C plug over. Does the board behave differently?",
        }  # fmt: skip
    found["hot"] = {
        "label": "Something gets hot, or the supply cuts out",
        "when": {"amps_above": round(max(0.3, now.amps.get("supply", 0) * 2.2), 3)},
        "complaint": "It gets warm and the supply keeps cutting out.",
        "look": "Does the supply cut out, or does anything smell or feel warm from a few centimetres away?",
    }  # fmt: skip
    facts["symptoms"] = found


def add_expected(board: Board, facts: dict) -> None:
    """Healthy limits for every useful test, solved from the circuit and widened for ordinary part tolerances."""
    listed = facts["expected"]
    model = BoardModel(board, facts | {"expected": {}}, {"faults": {}})
    ohms = model.off_circuit().resistances()
    now = model.on_circuit(None, lambda _: 1.0, ohms).solve()
    flipped = "cc" in facts["supply"]
    for net in facts["power"]:
        volts = now.v(net)
        if volts > 0.5:
            _add(listed, f"V:{net}", round(volts * 0.95, 2), round(volts * 1.05, 2), "Worked out from the circuit")
        between = ohms.between(net)
        floor = 1500 if between > 4000 else round(between * 0.4, 1)
        _add(listed, f"R:{net}", floor, None, "Only the chips load this line with the power off")
    if flipped:
        net = facts["supply"]["net"]
        _add(listed, f"V:{net}@flip", listed[f"V:{net}"]["low"], listed[f"V:{net}"]["high"], "A healthy USB-C "
             "socket works either way up")  # fmt: skip
    for ref, pins in facts["headers"].items():
        for pin in pins:
            volts = now.v(f"{ref}.{pin}")
            if volts > 0.5:
                _add(listed, f"V:{ref}.{pin}", round(volts * 0.95, 2), round(volts * 1.05, 2),
                     "Joined straight to its rail")  # fmt: skip
    for net in board.nets:
        if RESET_NAME.search(net) and net not in facts["power"] and now.v(net) > 1.5:
            volts, floor = now.v(net), round(min(ohms.between(net), 1e5) * 0.3)
            _add(listed, f"V:{net}", round(volts * 0.9, 2), round(volts * 1.06, 2), "A resistor holds it high")
            _add(listed, f"R:{net}", floor, None, "Nothing should pull this line down")
    for ref, marked in facts["resistors"].items():
        between = ohms.between(*model.nets_of(ref))
        if between == OL:
            continue
        slack = 0.06 * between + 0.6
        why = f"The part is marked {show(marked, 'Ω')}"
        if between < marked * 0.93:
            why += ", and other paths on the board bring it down"
        _add(listed, f"R:{ref}", round(max(between - slack, 0), 1), round(between + slack, 1), why)
    for ref in facts["ferrites"]:
        _add(listed, f"R:{ref}", 0, 3, "This part is almost a plain wire to a meter")
    for ref, volts in {**facts["leds"], **facts["diodes"]}.items():
        _add(listed, f"D:{ref}", round(volts * 0.6, 2), round(volts * 1.6, 2),
             "A working diode shows its own voltage drop")  # fmt: skip
    _add(listed, f"C:{facts['supply']['part']}", 0, 2, "The input contact should join straight to its line")


def _add(listed: dict, test_id: str, low: float, high: float | None, why: str) -> None:
    listed.setdefault(test_id, {"low": low, "high": high, "why": why})


def find_faults(board: Board, facts: dict) -> dict:
    """Every fault worth suspecting: one a person would notice, and that some test on this board can show."""
    everything = {"faults": {}, "checks": [], "outside": [], "unlisted": []}
    model = BoardModel(board, facts, everything)
    healthy, _ = model.examine()
    wanted: list[tuple[float, str, str]] = []
    live = set(facts["power"])
    for ref, kind in model.kinds.items():
        modes = dict(WEIGHTS.get(kind, {}))
        if ref in facts["headers"]:
            modes = {f"open_{pin}": 0.5 for pin in facts["headers"][ref]}
        elif kind == "connector" and ref != facts["supply"]["part"]:
            continue
        elif ref in facts.get("switches", {}):
            modes = {"stuck": 0.7}
        elif kind == "regulator" and ref not in facts["regulators"]:
            continue
        elif kind == "regulator" and facts["regulators"][ref]["out"] not in {p.net for p in board.parts[ref].pads}:
            modes.pop("short")
        elif kind == "chip" and not any(load["part"] == ref for load in facts["loads"]):
            continue
        elif kind == "capacitor" and GND not in model.nets_of(ref):
            continue
        elif kind in ("resistor", "ferrite", "fuse", "led", "diode") and not any(
            ref in facts[k] for k in ("resistors", "ferrites", "leds", "diodes")
        ):
            continue
        for mode, weight in modes.items():
            size = {"open": OL, "short": 0.5, "wrong": 0.1 if kind == "resistor" else 1.8, "through": 0.3}
            try:
                readings, seen = model.examine(Fault(ref, mode, size.get(mode.split("_")[0], 0.0)))
            except (ArithmeticError, RuntimeError):
                continue
            tests = model.tests
            shown = any(tests[t].is_healthy(healthy[t]) and not tests[t].is_healthy(v) for t, v in readings.items())
            if seen and (shown or mode == "short"):
                near = bool(live & {p.net for p in board.parts[ref].pads})
                wanted.append((weight * (1 if near else 0.6), ref, mode))
    wanted.sort(key=lambda w: -w[0])
    faults: dict[str, dict[str, float]] = {}
    for weight, ref, mode in wanted[:MAX_FAULTS]:
        faults.setdefault(ref, {})[mode] = round(weight, 2)
    if len(faults) < 2:
        raise BoardError("The bench found fewer than two parts it could test on this board. Check the power input "
                         "and the regulators.")  # fmt: skip
    return everything | {
        "faults": faults,
        "checks": ["Shorts on the power lines", "Dead or wrong regulators", "Broken joints in the power path",
                   "Resistors whose value is printed in the file"],
        "outside": ["Anything inside a chip that still takes power normally", "Problems in the program",
                    "Faults that come and go", "Capacitors that have lost their capacity",
                    f"{len(board.parts) - len(faults)} parts that are not on the suspect list"],
    }  # fmt: skip
