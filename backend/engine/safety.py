"""Safety rules. Every word here is fixed text: none of it is ever written or changed by a language model."""

from __future__ import annotations

import re

POWERED = (
    "This test needs the board switched on. Use only a USB port or a USB charger, hold one probe in each hand by "
    "its plastic, and do not let a probe tip touch two pads at once."
)
CAPACITORS = "Unplug the board and wait ten seconds before measuring ohms or touching parts. Capacitors hold charge."
HEAT = "Never check for heat with a finger. A shorted part can burn you."
BATTERY = (
    "If the device has a lithium battery, disconnect it first. Stop at once if the battery is swollen, dented, "
    "hot or smells sweet, and take it to a recycling point."
)
KEEP_OFF = "A supply line is almost joined to ground. Keep the power off until the short is found."
MAINS_REFUSAL = (
    "This sounds like a mains-powered device. Second Spark does not help with those, because the inside can kill "
    "you even when it is unplugged. Take it to a qualified repairer."
)

_MAINS = re.compile(
    r"\bmains\b|\b(1[012]0|2[2-4]0)\s*v(olts?|ac)?\b|\bwall (socket|outlet|plug|power)\b|\bmicrowave\b"
    r"|\bpower supply unit\b|\bPSU\b|\bfridge\b|\bwashing machine\b|\bkettle\b|\btoaster\b|\bCRT\b"
    r"|\b(hair ?dryer|space heater|vacuum cleaner)\b",
    re.I,
)
_BATTERY = re.compile(r"\bbatter(y|ies)\b|\bli-?(ion|po)\b|\blithium\b|\bpower ?bank\b", re.I)


def refuse(text: str) -> str | None:
    """A refusal to show instead of opening the case, or None."""
    return MAINS_REFUSAL if _MAINS.search(text) else None


def warnings(text: str = "") -> list[str]:
    return [POWERED, CAPACITORS, HEAT] + ([BATTERY] if _BATTERY.search(text) else [])
