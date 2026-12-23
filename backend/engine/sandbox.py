"""Break a healthy board on purpose and look at everything at once: every reading, every line, every light."""

from __future__ import annotations

from .bench import Truth
from .hypotheses import Predictions
from .model import OL, BoardModel, Fault, Value

SIZE = {"open": OL, "short": 0.8, "wrong": 10.0, "dead": 0.1, "through": 0.3, "stuck": 0.0}


LIT = 0.0003  # amps: enough for an eye to notice an LED


def choices(pred: Predictions) -> list[dict]:
    model, found = pred.model, {}
    for h in pred.hypotheses:
        one = found.setdefault(h.part, {"part": h.part, "kind": model.kinds[h.part], "modes": []})
        one["modes"].append({"mode": h.mode, "label": model.fault_label(h.part, h.mode)})
    return list(found.values())


def is_listed(pred: Predictions, part: str, mode: str) -> bool:
    return any(h.part == part and h.mode == mode for h in pred.hypotheses)


def fault_of(model: BoardModel, part: str, mode: str) -> Fault:
    if mode == "wrong" and model.kinds[part] == "regulator":
        return Fault(part, mode, 1.8)
    if mode == "short" and model.kinds[part] == "resistor":
        return Fault(part, mode, 0.1)
    return Fault(part, mode, SIZE[mode.split("_")[0]])


def compare(model: BoardModel, part: str, mode: str, fault: Fault | None = None) -> dict:
    """The same board twice, healthy and broken, solved from the same circuit. `fault` can name an exact size."""
    fault = fault or fault_of(model, part, mode)
    healthy, _ = model.examine()
    broken, seen = model.examine(fault)

    def solved(f: Fault | None):
        return model.on_circuit(f, lambda _: 1.0, model.off_circuit(f).resistances()).solve()

    before, after = solved(None), solved(fault)
    nets = [n for n in model.board.nets if n != model.ground and (n in before.volts or n in after.volts)]
    return {
        "fault": fault, "healthy": healthy, "broken": broken, "seen": seen,
        "nets": [(n, round(before.v(n), 3), round(after.v(n), 3)) for n in nets],
        "amps": (round(before.amps.get("supply", 0.0), 3), round(after.amps.get("supply", 0.0), 3)),
        "lights": [{"part": r, "before": before.amps.get(r, 0.0) > LIT, "after": after.amps.get(r, 0.0) > LIT}
                   for r in model.facts.get("leds", {})],
    }  # fmt: skip


def plant(model: BoardModel, part: str, mode: str, seed: int) -> Truth | None:
    """The hidden fault for somebody else's case, or None when nobody would notice this one."""
    fault = fault_of(model, part, mode)
    seen = model.examine(fault)[1]
    symptoms = tuple(s for s in model.symptoms if s in seen)[:2]
    if not symptoms:
        return None
    return Truth(part, mode, fault.size, seed, model.fault_label(part, mode), True, symptoms)


def changed(a: Value, b: Value) -> bool:
    if isinstance(a, str) or isinstance(b, str) or OL in (a, b):
        return a != b
    return abs(a - b) > max(0.05, 0.12 * max(abs(a), abs(b)))
