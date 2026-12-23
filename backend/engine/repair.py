"""After the verdict: how to swap the part, and whether the swap worked."""

from __future__ import annotations

import re
from collections.abc import Iterable

from .model import BoardModel, Test, Value

COMPLAINT = "complaint"  # the last retest is always the person's own words: does it work now?

_SIZES = {"0201": "very tiny", "0402": "tiny", "0603": "small", "0805": "easy to hold", "1206": "large"}
_HAND = ("resistor", "capacitor", "led", "diode", "ferrite", "fuse")


def spare(model: BoardModel, ref: str) -> str:
    """What to order: the value, the kind and the size printed in the board file."""
    part, kind = model.board.parts[ref], model.kinds[ref]
    size = re.search(r"_(0201|0402|0603|0805|1206|1210|2512)_", part.footprint)
    words = {"led": "LED", "ferrite": "coil or ferrite bead", "chip": "chip", "other": "part"}.get(kind, kind)
    name = re.sub(r"^D_", "", part.value).replace("_", " ")
    value = "" if name.lower() in ("led", "~", "", kind) else f"{name} "
    if kind == "fuse" and "fuse" in value.lower():
        words, value = value.strip(), ""
    case = re.sub(r"^(CP?|D|L|R|LED|Fuse)_", "", part.footprint).split("_")[0].replace("EIA-", "")
    shape = f", package {case}" if kind != "connector" else ""
    if size:
        shape = f", size {size[1]} ({_SIZES.get(size[1], 'large')})"
    return f"{value}{words}{shape}"


def card(model: BoardModel, ref: str, mode: str = "") -> dict:
    """A short work card for the swap. Written by hand for each kind of part."""
    kind = model.kinds[ref]
    joint = mode.startswith("open") and kind == "connector"
    tools = ["Fine soldering iron at about 330 °C", "Flux", "Tweezers", "Magnifier"]
    first = "Unplug the board and wait ten seconds. Work in a room with moving air."
    last = "Look for solder bridges, then check there is no short from power to ground before you plug it in."
    if joint:
        return {
            "part": ref,
            "action": f"Reflow {ref}",
            "spare": "No new part needed at first.",
            "tools": tools,
            "steps": [
                first,
                f"Put flux on the pins of {ref}.",
                "Touch each pin with the iron and a little fresh solder until it flows and shines.",
                last,
            ],
            "caution": "If a pin moves, the pad under it may be torn. Then the socket must be replaced.",
        }
    if kind in _HAND:
        turn = {
            "led": "The marked end is the cathode. Fit the new one the same way round.",
            "diode": "The stripe marks the cathode. Fit the new one the same way round.",
        }.get(kind, "")
        if kind == "capacitor" and model.board.parts[ref].footprint.upper().startswith("CP_"):
            turn = "The striped end of this kind is plus. Fit the new one the same way round."
        steps = [
            first,
            f"Put flux and a little extra solder on both ends of {ref}.",
            "Heat one end, then the other, until the part slides off.",
            "Clean the two pads.",
            "Tin one pad, hold the new part on it, heat, then solder the other end.",
            *([turn] if turn else []),
            last,
        ]
        caution = "Do not pull before the solder is fully melted, or the pad comes off with the part."
    elif kind in ("regulator", "chip", "crystal", "other"):
        tools = ["Hot air at about 350 °C, low flow", *tools[1:], "Heat-proof tape"]
        steps = [
            first,
            f"Take a photo so you know which way round {ref} sits. Find the dot that marks pin 1.",
            "Cover nearby plastic with tape and put flux along the pins.",
            "Warm it evenly until the solder shines, then lift it straight up.",
            "Clean the pads with braid.",
            "Fit the new part with pin 1 on the mark, and solder it.",
            last,
        ]
        caution = "This one needs hot air and some practice. A repair cafe can do it if you have never used one."
    else:
        tools.append("Solder sucker or braid")
        steps = [
            first,
            f"Put flux on the pins of {ref} and add fresh solder.",
            "Clear one pin at a time with braid.",
            "Ease the part out without force.",
            "Fit the new one flat, solder one pin, check, then do the rest.",
            last,
        ]
        caution = "Force tears pads. If it does not move, add flux and heat again."
    return {
        "part": ref,
        "action": f"Replace {ref}",
        "spare": spare(model, ref),
        "tools": tools,
        "steps": steps,
        "caution": caution,
    }


def to_retest(tests: dict[str, Test], clues: Iterable[tuple[str, Value]]) -> list[str]:
    """Readings that were not healthy, in the order they were taken. A lifted part cannot be lifted again."""
    return [t for t, v in clues if tests[t].type != "lift" and not tests[t].is_healthy(v)] + [COMPLAINT]


def result(tests: dict[str, Test], wanted: list[str], after: dict[str, Value]) -> str:
    """'waiting', 'works', 'mixed' (it runs, but a reading is still off) or 'still_bad'."""
    if any(t not in after for t in wanted):
        return "waiting"
    bad = [t for t in wanted if t != COMPLAINT and not tests[t].is_healthy(after[t])]
    if after[COMPLAINT] != "yes":
        return "still_bad"
    return "mixed" if bad else "works"
