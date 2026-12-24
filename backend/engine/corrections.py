"""What a person corrected on a board: values, line names and healthy ranges. Never the connections or the layout."""

from __future__ import annotations

import math
import re
from collections.abc import Iterable
from dataclasses import replace

from backend.board.graph import kind_of
from backend.board.parse import Board, BoardError

BY_YOU = "Set by you"
MOST = {"V": 60.0, "R": 1e9, "D": 4.0, "C": 1e6}  # by the first letter of the test
ABOUT = {"how", "maker", "url", "licence", "blurb", "mask"}
NOT_FITTED = re.compile(r"(NA|DNP|DNI|DNF|NOPOP)\b", re.I)
FARADS = re.compile(r"^\s*\d+(?:[.,]\d+)?\s*(?:[pnuµμm]\d*)?\s*F?\b", re.I)


def check(board: Board, plan) -> None:
    """Refuse a correction that does not fit this board, in words a person can act on."""
    from .draft import ohms_of

    for ref, value in plan.values.items():
        if ref not in board.parts:
            raise BoardError(f"There is no part {ref[:20]} on this board.")
        if not value.strip() or len(value) > 60 or not value.isprintable():
            raise BoardError(f"Write the value of {ref} in 1 to 60 characters.")
        kind = kind_of(board, ref)
        if kind == "resistor" and ohms_of(value) is None:
            raise BoardError(f"Write {ref} the way it is printed, like 4.7k, 330 or 10M.")
        if kind == "capacitor" and not FARADS.match(value):
            raise BoardError(f"Write {ref} the way it is sold, like 100nF or 10uF.")
    changed = corrected(board, plan)
    makers = {r.ref for r in plan.regulators}
    for ref in plan.values:
        if ref not in makers and kind_of(changed, ref) != kind_of(board, ref):
            raise BoardError(f"{ref} would become a different kind of part with that value. Values can be corrected "
                             "here, but not what a part is.")  # fmt: skip
    for net, label in plan.labels.items():
        if net not in board.nets:
            raise BoardError("One of the renamed lines is not on this board.")
        if not label.strip() or len(label) > 60 or not label.isprintable():
            raise BoardError("Write the name of a line in 1 to 60 characters.")
    for spot, (low, high) in plan.healthy.items():
        most = MOST.get(spot[:1] if spot[1:2] == ":" else "", 0)
        ends = [low] if high is None else [low, high]
        if not all(math.isfinite(v) and 0 <= v <= most for v in ends) or (high is not None and high < low):
            raise BoardError("A healthy range needs a lowest and a highest number, and the lowest comes first.")
        if high is None and spot[:1] != "R":
            raise BoardError("Give this spot a highest number too.")
    if set(plan.about) - ABOUT or any(len(v) > 400 for v in plan.about.values()):
        raise BoardError("This board pack is damaged. Read the design file again.")
    url = plan.about.get("url", "")
    if url and not re.match(r"https?://[^\s\"'<>]+$", url):
        raise BoardError("This board pack is damaged. Read the design file again.")


def corrected(board: Board, plan) -> Board:
    """The same board with the corrected values printed on its parts."""
    if not plan.values:
        return board
    parts = {ref: replace(p, value=plan.values.get(ref, p.value).strip()) for ref, p in board.parts.items()}
    return replace(board, parts=parts)


def check_spots(plan, known: Iterable[str]) -> None:
    if set(plan.healthy) - set(known):
        raise BoardError("One of the healthy ranges belongs to a spot this board does not have.")


def apply(facts: dict, plan) -> None:
    """Healthy ranges last: they say what is accepted, and do not change the circuit that was solved."""
    facts["healthy"] = {spot: list(ends) for spot, ends in plan.healthy.items()}
    for spot, (low, high) in plan.healthy.items():
        if spot in facts["expected"]:
            facts["expected"][spot] = {"low": low, "high": high, "why": BY_YOU}
    about = plan.about
    if about.get("how") == "sketch":
        facts["blurb"] = "A sketch, made from what you could see on the board."
        facts["source"]["built"] = ("This is a sketch from what you wrote down, with simple parts filled in. It is not "
                                    "the maker's design, so trust your eyes and the data sheets over it.")  # fmt: skip
    for key, name in (("maker", "author"), ("url", "url"), ("licence", "licence")):
        if about.get(key):
            facts["source"][name] = about[key]
    for key in ("blurb", "mask"):
        if about.get(key) and (key != "mask" or about[key] in ("green", "blue", "black")):
            facts[key] = about[key]
    if about.get("how") == "copy":
        facts["source"]["built"] = ("Your own copy of a published design, with your corrections. Healthy readings are "
                                    "worked out, not measured on a real one.")  # fmt: skip


def to_circuit(healthy: float, low: float, high: float | None, reading: float) -> float:
    """A reading on the person's scale, moved to the scale of the solved circuit: inside their range is healthy."""
    if math.isinf(reading) or math.isinf(healthy):
        return healthy if low <= reading <= (math.inf if high is None else high) else reading
    if low <= reading <= (math.inf if high is None else high):
        return healthy
    edge = low if reading < low else high
    return reading * healthy / edge if edge else healthy + reading


def doubts(model, plan=None) -> list[dict]:
    """Values worth a second look, most telling first. Plain rules over the drawing and the solved facts."""
    from .draft import CHARGERS, ohms_of, volts_of

    board, facts, found = model.board, model.facts, []
    fixed = plan.values if plan else {}
    named = plan.labels if plan else {}

    def say(kind: str, target: str, title: str, reason: str) -> None:
        found.append({"kind": kind, "id": target, "title": title, "reason": reason})

    for ref, reg in facts["regulators"].items():
        value = board.parts[ref].value
        if any(pattern.search(value) for pattern, *_ in CHARGERS):  # these always charge to 4.2 V
            continue
        printed, name = volts_of(value), volts_of(reg["out"])
        if printed is None and name is None:
            say(
                "part",
                ref,
                f"{ref} makes {reg['volts']:g} V",
                f"Nothing in the file says so. Its value is {value or 'not given'}, so the voltage is a guess.",
            )
        elif printed is not None and abs(printed - reg["volts"]) > 0.11:
            say("part", ref, f"{ref} makes {reg['volts']:g} V", f"Its marking, {value}, reads like {printed:g} V.")
        elif name is not None and abs(name - reg["volts"]) > 0.11 and reg["out"] not in named:
            say("net", reg["out"], f"{model.net_label(reg['out'])}",
                f"The name of this line says {name:g} V, but {ref} makes {reg['volts']:g} V.")  # fmt: skip
        if reg["volts"] > facts["supply"]["volts"]:
            say("part", ref, f"{ref} makes {reg['volts']:g} V", "That is more than the board is fed with.")
    supply = facts["supply"]
    if (name := volts_of(supply["net"])) and abs(name - supply["volts"]) > 0.3:
        say("part", supply["part"], f"Power comes in at {supply['volts']:g} V", f"The line it feeds is called "
            f"{model.net_label(supply['net'])}, which sounds like {name:g} V.")  # fmt: skip
    fed = {load["part"] for load in facts["loads"]}
    for ref, kind in model.kinds.items():
        value = board.parts[ref].value.strip()
        if NOT_FITTED.match(value):
            continue
        if kind == "resistor" and ref not in facts["resistors"] and len({p.net for p in board.parts[ref].pads}) > 1:
            printed = ohms_of(value)
            if printed is None:
                say("part", ref, f"{ref} has no readable value", f"The file says {value or 'nothing'}. Without its "
                    "ohms this resistor is left out of the circuit.")  # fmt: skip
        elif kind == "chip" and ref not in fed and ref not in facts["regulators"] and len(board.parts[ref].pads) > 5:
            say("part", ref, f"{ref} has no supply", "None of its pins is on a line the bench knows to be powered, so "
                "it takes no part in the readings.")  # fmt: skip
        elif kind in ("chip", "regulator") and (not value or value in (ref, "?", "~", "U", "IC")):
            say("part", ref, f"{ref} has no value", "The file does not say which chip this is. Look at what is printed "
                "on it.")  # fmt: skip
    if facts["source"].get("built", "").startswith("This is a sketch"):
        for ref in facts["resistors"]:
            if ref not in fixed:
                say("part", ref, f"{ref} is assumed", f"The sketch gave it {board.parts[ref].value}. Read the number "
                    "printed on the real one.")  # fmt: skip
    return found[:14]
