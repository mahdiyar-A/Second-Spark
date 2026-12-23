"""Two boards of the same kind, one working and one not. No file is needed: the working board is the reference.

Repairers do this when a gadget has no drawing. Each point is read the same way on both boards.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .model import OL

KINDS = {"diode": "V", "ohms": "Ω", "volts": "V"}
RANK = {"short": 0, "open": 1, "missing": 2, "low": 3, "high": 4, "same": 9}


@dataclass(frozen=True)
class Point:
    name: str
    kind: str  # "diode", "ohms" or "volts"
    good: float
    bad: float


def judge(p: Point) -> tuple[str, str]:
    """(state, what it means). The limits are wide, because two healthy boards never read exactly the same."""
    if p.kind == "volts":
        if p.good < 0.1:
            return (
                ("same", "Both read about nothing.") if p.bad < 0.3 else ("high", "Voltage where there should be none.")
            )
        share = p.bad / p.good
        if share < 0.15:
            return (
                "missing",
                "The voltage never gets here. The break or the short is before this point, or right at it.",
            )
        if share < 0.9:
            return "low", "The voltage sags. Something is pulling it down, or its supply is weak."
        if share > 1.1:
            return "high", "Too much voltage. Look at the part that sets it, before it harms others."
        return "same", "The same on both boards."
    short = p.bad < (0.05 if p.kind == "diode" else 5)
    if short and p.good > (0.1 if p.kind == "diode" else 20):
        return "short", "Shorted to ground here, and not on the working board."
    if p.bad == OL and p.good != OL:
        return "open", "No path at all, but the working board has one. A joint, a track or a part is broken."
    if p.good == OL:
        return ("same", "No path on either board.") if p.bad == OL else ("low", "A path that the working board lacks.")
    if p.kind == "diode":
        gap, limit = p.bad - p.good, max(0.03, 0.1 * p.good)
    else:
        gap, limit = math.log10((p.bad + 1) / (p.good + 1)), 0.18
    if abs(gap) <= limit:
        return "same", "The same on both boards, within what two boards normally differ."
    if gap < 0:
        return "low", "Lower than on the working board. A part on this line may be leaking."
    return "high", "Higher than on the working board. Something that should be joined to this line may not be."


def study(points: list[Point]) -> dict:
    rows = []
    for i, p in enumerate(points):
        state, note = judge(p)
        rows.append({"at": i, "name": p.name, "kind": p.kind, "state": state, "note": note})
    odd = sorted((r for r in rows if r["state"] != "same"), key=lambda r: (RANK[r["state"]], r["at"]))
    return {"rows": rows, "headline": _headline(rows, odd), "next": _advice(points, odd)}


def _headline(rows: list[dict], odd: list[dict]) -> str:
    if not rows:
        return "Read the same point on both boards to begin."
    if not odd:
        return f"All {len(rows)} points match. The fault is somewhere you have not measured yet."
    first = odd[0]
    more = f" {len(odd) - 1} more also {'differs' if len(odd) == 2 else 'differ'}." if len(odd) > 1 else ""
    return f"Start at {first['name']}. {first['note']}{more}"


def _advice(points: list[Point], odd: list[dict]) -> list[str]:
    if not points:
        return [
            "Unplug both boards. Put the black probe on ground, such as the metal of the USB socket.",
            "Set the meter to diode mode and touch the red probe to one pin of a connector on each board.",
        ]
    if not odd:
        return [
            "Move along: try the other pins of the same connector, then each side of every large capacitor.",
            "If everything matches with the power off, measure volts next.",
        ]
    first, name = odd[0], odd[0]["name"]
    if first["state"] == "short":
        return [
            f"Find every part joined to {name}. Capacitors to ground are the usual cause of a short.",
            "Look for the one that warms up, or lift one at a time and read again.",
        ]
    if first["state"] == "open":
        return [
            f"Follow the track from {name} to the next part and read there.",
            "The break is between the last point that matches and the first one that does not.",
        ]
    if first["state"] in ("missing", "low") and points[first["at"]].kind == "volts":
        return [
            f"Go one step back towards the plug from {name} and read volts again.",
            "Then unplug it and check that point for a short to ground.",
        ]
    return [f"Read the neighbours of {name} on both boards. The largest difference is closest to the fault."]
