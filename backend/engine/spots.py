"""What a healthy board should read at every line and across every part, and what is odd about a set of readings."""

from __future__ import annotations

import math
from dataclasses import dataclass, replace

from backend.board.graph import probe_point

from .corrections import BY_YOU
from .model import OL, BoardModel, Test, Value, exact

FLOATS = 20e6  # ohms: above this nothing on the board holds the line


@dataclass(frozen=True)
class Spot:
    """One place to put the probes. `sure` is False where a chip can also drive the line."""

    test: Test
    value: float
    net: str | None
    part: str | None
    sure: bool
    points: tuple[dict, ...]
    listed: bool  # the fault finder can weigh it


def spots(model: BoardModel) -> dict[str, Spot]:
    ohms = model.off_circuit().resistances()
    now = model.on_circuit(None, exact, ohms).solve()
    facts, board = model.facts, model.board
    found: dict[str, Spot] = {}

    def keep(test: Test, value: float, net: str | None, part: str | None, sure: bool, listed: bool, points) -> None:
        if ends := facts.get("healthy", {}).get(test.id):  # the person knows better
            low, high = ends
            test = replace(test, low=low, high=high, why=BY_YOU)
            sure = True
            if not test.is_healthy(value):
                value = low if high is None else round((low + high) / 2, 4)
        found[test.id] = Spot(test, value, net, part, sure, tuple(points), listed)

    healthy, _ = model.examine()
    # A charger pulls the two USB-C sensing lines up itself, by an amount the board does not decide.
    outside = {facts["supply"].get("cc"), facts["supply"].get("cc_flipped")}
    for test in model.tests.values():
        value = healthy.get(test.id)
        if test.choices or not isinstance(value, float | int):
            continue
        target = test.target.removesuffix("@flip")
        ref = target.partition(".")[0]
        part = ref if ref in board.parts else None
        net = None if part else target
        if part and "." in target:
            net = board.parts[part].pad(target.partition(".")[2]).net
        keep(test, float(value), net, part, True, True, model.points(test))

    for net, pins in board.nets.items():
        if net == model.ground or len(pins) < 2:
            continue
        label, node = model.net_label(net), model.node(net)
        try:
            ref, pad = probe_point(board, net)
        except (KeyError, StopIteration, ValueError):
            continue
        low = ground_point(model)
        spot = {"part": ref, "pad": pad.number, "net": net, "x": round(pad.x, 3), "y": round(pad.y, 3), "lead": "red"}
        at = [spot, *([low] if low else [])]
        held, volts = ohms.between(node), now.v(node)
        chip = net not in facts["power"] and _driven(model, net)
        if f"V:{net}" not in found and held < FLOATS and net not in outside:
            slack = max(0.1, volts * 0.1)
            test = Test(f"V:{net}", "voltage", net, f"Voltage: {label}",
                        "Power on. Black probe on ground, red probe on the marked pad.", True, 1.4, "V",
                        round(max(volts - slack, 0), 2), round(volts + slack, 2),
                        "A chip can also drive this line, so it may move while a program runs" if chip else
                        "Worked out from the circuit")  # fmt: skip
            keep(test, volts, net, None, not chip, False, at)
        if f"R:{net}" not in found:
            floor = None if held > FLOATS else round(held * 0.4, 1)
            test = Test(f"R:{net}", "resistance", net, f"Ohms to ground: {label}",
                        "Power off and unplugged. One probe on ground, one on the marked pad.", False, 1.0, "Ω",
                        floor if floor is not None else 20_000, None,
                        "Nothing on the board joins this line to ground" if floor is None else
                        "Worked out from the parts that join this line to ground")  # fmt: skip
            keep(test, OL if held > FLOATS else held, net, None, not chip, False, at)
    return found


def _driven(model: BoardModel, net: str) -> bool:
    """Whether a chip can move this line, straight or through one small part."""
    fixed, seen = {model.ground, *model.facts["power"]}, {net}
    for ref, _ in model.board.nets[net]:
        if model.kinds[ref] in ("resistor", "led", "diode"):
            seen |= {p.net for p in model.board.parts[ref].pads if p.net and p.net not in fixed}
    return any(model.kinds[r] in ("chip", "regulator") for n in seen for r, _ in model.board.nets[n])


def ground_point(model: BoardModel) -> dict | None:
    try:
        ref, pad = probe_point(model.board, model.ground)
    except (KeyError, StopIteration, ValueError):
        return None
    return {"part": ref, "pad": pad.number, "net": model.ground, "x": round(pad.x, 3), "y": round(pad.y, 3),
            "lead": "black"}  # fmt: skip


def judge(spot: Spot, value: Value) -> str:
    """"ok", "low" or "high"."""
    test = spot.test
    if test.is_healthy(value):
        return "ok"
    return "low" if value < (test.low or 0) else "high"


def note(model: BoardModel, spot: Spot, value: float, state: str) -> str:
    """One plain sentence on what an odd reading usually means here."""
    test = spot.test
    if state == "ok":
        return "This is what a healthy board reads."
    if test.type == "voltage":
        if value < 0.2:
            return "Nothing arrives here. The supply does not reach this line, or something pulls it to ground."
        if state == "low":
            return "Lower than it should be. Something loads this line, or a joint on the way in is poor."
        return "Higher than it should be. Look at what makes this voltage, or for a lost connection to ground."
    if test.type == "diode":
        if value == OL:
            return "No current gets through. The part or a joint is open, or the probes are the wrong way round."
        return "It should drop more than this. The part may be shorted." if state == "low" else "The drop is too high."
    if test.type == "continuity":
        return "This joint should be almost zero ohms. It may be cracked."
    if spot.part:
        if state == "high":
            return "More than it should be. The part or a joint is open, or a wrong value is fitted."
        return "Less than it should be. Another path carries current here, or the part has the wrong value."
    if value < 10:
        return "Close to a dead short to ground. Do not power the board. Look for a shorted part on this line."
    return "Too low. Something on this line leaks to ground."


def neighbours(model: BoardModel, ref: str) -> dict[str, list[str]]:
    """Every line this part is on, and what else is on it."""
    nets = dict.fromkeys(p.net for p in model.board.parts[ref].pads if p.net)
    return {n: list(dict.fromkeys(r for r, _ in model.board.nets[n] if r != ref)) for n in nets}


def finite(value: float) -> float | None:
    return None if math.isinf(value) else round(value, 4)
