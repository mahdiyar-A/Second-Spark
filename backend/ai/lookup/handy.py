"""Short practical questions: which part does it, where to connect, a pad that came off, a part that got lost."""

from __future__ import annotations

import re

from backend.engine.model import show

from .board import Fact, amount, capital, farads, names
from .complaints import _charger
from .compose import Look, cite, job, spare_of

_GENERIC = set(
    "the and for lost lifted tiny small little part capacitor resistor with from this that board line".split()
)


def _pins_on(look: Look, ref: str, net: str) -> str:
    """ "pin 2 of J3": where a part touches a line."""
    pins = list(dict.fromkeys(p.number for p in look.desk.board.parts[ref].pads if p.net == net and p.number))
    return f"{'pins' if len(pins) > 1 else 'pin'} {names(pins, 3)} of {ref}" if pins else ref


def _asked_line(look: Look, made_only: bool = False) -> str:
    """The supply line somebody means by its volts. The first number wins: "makes 3.3 from the 5 V"."""
    desk, text = look.desk, re.sub(r"\b(\d)\s?v\s?(\d)\b", r"\1.\2 V", look.asked.text, flags=re.I)
    made = {r["out"] for r in desk.regs.values()}
    for want in (
        float(x) for x in re.findall(r"(?<![\w.])(\d{1,2}(?:\.\d+)?)(?=\s?v(?:olts?)?\b|\s|$|[?.,])", text, re.I)
    ):
        near = [n for n in desk.power if (v := desk.volts(n)) and abs(v - want) < 0.08 * want]
        near = [n for n in near if n != desk.supply["net"]] if made_only else near
        if near:
            return max(near, key=lambda n: (n in made, len(desk.board.nets[n])))
    return ""


def _makes(look: Look) -> str:
    desk, net = look.desk, _asked_line(look, True)
    ref = next((r for r, x in desk.regs.items() if x["out"] == net), "")
    if not ref and net and (way := look.trace(net)) and way.data["steps"]:
        ref = way.data["steps"][-1][0]
    if not ref or desk.kinds[ref] == "connector":
        return ""
    seat = look.seat(ref)
    into = desk.regs[ref]["in"] if ref in desk.regs else ""
    takes = f" It takes its power from {desk.line(into)}{cite(look.net(into))}." if into else ""
    return f"{ref} makes it. {job(desk, ref)}{cite(look.part(ref))}{takes} {seat.text}{cite(seat)}"


def _fills(look: Look) -> str:
    desk, ref = look.desk, _charger(look)
    if not ref:
        return "No part on this board charges a battery, as far as the design shows."
    seat = look.seat(ref)
    return f"{ref} does. {job(desk, ref)}{cite(look.part(ref))} {seat.text}{cite(seat)}"


def _tap(look: Look) -> str:
    """Where to take a supply from."""
    desk, net = look.desk, _asked_line(look)
    plugs = [r for r in desk.on(net) if desk.kinds[r] == "connector"] if net else []
    if not plugs:
        return ""
    ground = next((_pins_on(look, r, desk.model.ground) for r in plugs if desk.model.ground in desk.nets(r)), "")
    spot = look.spot(f"V:{net}")
    reads = f" A healthy board gives {spot.data['healthy']} there{cite(spot)}." if spot else ""
    back = f" Take ground from {ground}." if ground else ""
    more = f" The same line is on {names([_pins_on(look, r, net) for r in plugs[1:4]])}." if plugs[1:] else ""
    return f"From {_pins_on(look, plugs[0], net)}, which is {desk.line(net)}{cite(look.net(net))}.{more}{back}{reads}"


def _way_in(look: Look) -> str:
    desk = look.desk
    plug, net = desk.supply["part"], desk.supply["net"]
    others = [r for r in desk.on(net) if desk.kinds[r] == "connector" and r != plug][:3]
    spot = look.spot(f"V:{net}")
    said = [f"Power comes in at {plug}, on {_pins_on(look, plug, net).split(' of ')[0]}{cite(look.part(plug))}."]
    if others:
        said.append(f"{names([_pins_on(look, r, net) for r in others])} join the same line{cite(look.net(net))}.")
    if spot:
        said.append(f"It should read {spot.data['healthy']}{cite(spot)}.")
    return " ".join(map(capital, said))


def _meant(look: Look, kinds: tuple[str, ...] = ()) -> list[str]:
    """The parts somebody means, narrowed by the words around them: "the reset cap", "the cap by the wifi module"."""
    desk = look.desk
    said = look.asked.parts
    if not said and re.search(r"\bcap(?:acitor)?\b", look.asked.text, re.I):  # too many to have been listed
        said = [r for r in desk.board.parts if desk.kinds[r] == "capacitor"]
    refs = [r for r in said if not kinds or desk.kinds[r] in kinds]
    if len(refs) < 2:
        return refs
    words = {w for w in re.findall(r"[a-z0-9]{3,}", look.asked.text.lower())} - _GENERIC
    if "reset" in words:
        words |= {"restarts", "restart", "rst"}

    def fits(ref: str) -> int:
        about = f"{desk.jobs.get(ref, '')} {' '.join(desk.line(n) for n in desk.nets(ref))}".lower()
        return sum(w in about for w in words)

    best = max(map(fits, refs))
    return [r for r in refs if fits(r) == best] if best else refs


def _lifted(look: Look) -> str:
    """A pad came off: a wire may go anywhere on the same line, and only there."""
    desk = look.desk
    refs = _meant(look)
    if len(refs) != 1:
        return ""
    ref, said, facts = refs[0], [], []
    nets = [n for n in desk.nets(ref) if n]
    if desk.kinds[ref] == "connector" and re.search(r"\bpower\b|\bplus\b|\bvcc\b|\d\s?v\b", look.asked.text, re.I):
        nets = [n for n in nets if n in desk.power] or nets
    for net in nets[:3]:
        if net == desk.model.ground:
            said.append("the end on ground may go to any ground")
            continue
        spots = [
            _pins_on(look, r, net) for r in sorted(desk.on(net), key=lambda r: desk.kinds[r] != "connector") if r != ref
        ]
        facts.append(look.net(net))
        if spots:
            said.append(f"the end on {desk.line(net)} has to reach {names(spots[:3], last='or')}")
    if not facts or not said:
        return ""
    return (
        f"Yes, with a thin wire, but only to the same line. For {ref}, {names(said)}{cite(*facts[:3])}. Any other spot would "
        "join two lines that must stay apart. Work with the power off, keep the wire short, and glue it down so that it "
        "cannot pull the next pad off. Then check with the meter: near zero ohms along the wire, and no short to its "
        "neighbours."
    )


def _left_off(look: Look) -> str:
    desk = look.desk
    refs = _meant(look, ("capacitor",))
    if not refs or len(refs) > 4:
        return ""
    ref = refs[0]
    beside = [r for r, x in desk.regs.items() if len(refs) == 1 and {x["in"], x["out"]} & set(desk.nets(ref))]
    size = farads(desk.board.parts[ref].value)
    big = bool(size and size >= 1e-6)
    lead = (
        f"That is {ref}."
        if len(refs) == 1
        else f"By your words it is one of {names(refs, last='or')}: look for the empty pads."
    )
    fact, spare = look.sums(ref), look.spare(ref)
    risk = (
        f"{names(beside)} may need it to stay steady, so its output can wobble"
        if beside and big
        else "a chip can restart or misread when the load jumps"
    )
    return (
        f"{lead} The board may well start without it, because the steady voltages stay the same{cite(fact)}, but do not leave "
        f"it like that: {risk}. {job(desk, ref)}{cite(look.part(ref))} See that the empty pads do not touch, keep the test "
        f"short, and then fit {spare_of(spare)}{cite(spare)}."
    )


def set_by(look: Look, ref: str, new: float, old: float) -> str:
    """Another resistor where one sets the charging current. More current is the dangerous way."""
    chip, line = charge_line(look, ref)
    if not chip:
        return ""
    now, then = amount(1000 / old, "A"), amount(1000 / new, "A")
    fact = look.net(line)
    says = f"{ref} helps set the charging current of {chip}{cite(look.part(ref), fact)}. On its own, {show(old, 'Ω')} gives about {now} and {show(new, 'Ω')} gives about {then}."
    if new >= old:
        return f"Yes, and it only charges slower. {says} A lower current is always safe for the cell."
    return (
        f"Only if the cell is big enough. {says} A lithium cell should not take more current than its own size, so {then} "
        "needs a cell of at least that many amp hours."
    )


def link(look: Look, ref: str, new: float) -> str:
    """A resistor of zero ohms is a bridge that can be taken off. What sits behind it decides what a real one does."""
    desk = look.desk
    behind = [r for n in desk.nets(ref) if n not in (*desk.power, desk.model.ground) for r in desk.on(n) if r != ref]
    lit = next((r for r in behind if desk.kinds[r] == "resistor" and "light" in desk.jobs.get(r, "")), "")
    says = f"{ref} is a plain link of 0 Ω{cite(look.part(ref))}"
    if lit and len(behind) == 1:
        return (
            f"Yes, it still works. {says}, and all it feeds is {lit}. {job(desk, lit)}{cite(look.part(lit))} Another "
            f"{show(new, 'Ω')} there means less current, so the light only gets dimmer. A bit of wire is the closer match."
        )
    return (
        f"Better not. {says} between {names([desk.line(n) for n in desk.nets(ref)])}. With {show(new, 'Ω')} there, whatever is "
        "behind it gets less voltage as soon as it draws current. A bit of wire is the right stand-in."
    )


def charge_line(look: Look, ref: str) -> tuple[str, str]:
    """The charger and its current-setting line, when this part sits on it."""
    desk, chip = look.desk, _charger(look)
    if not chip or not re.match(r"MCP7383[12]|TP4054|BL4054|LTC4054", desk.board.parts[chip].value, re.I):
        return "", ""
    line = next((p.net for p in desk.board.parts[chip].pads if p.number == "5"), None)
    near = {n for r in desk.on(line) for n in desk.nets(r)} - {desk.model.ground} if line else set()
    return (
        (chip, line)
        if line and (line in desk.nets(ref) or desk.kinds[ref] == "switch" and near & set(desk.nets(ref)))
        else ("", "")
    )


def _selector(look: Look) -> str:
    """A bank of switches that picks the charging current."""
    desk = look.desk
    ref = next((r for r in look.asked.parts if desk.kinds[r] == "switch"), "")
    chip, line = charge_line(look, ref) if ref else ("", "")
    if not chip:
        return ""
    sets = [r for r in desk.on(line) if desk.kinds[r] == "resistor" and set(desk.nets(r)) & set(desk.nets(ref))]
    fact: Fact = look.net(line)
    return (
        f"{ref} picks how fast {chip} charges. Each switch joins one of {names(sets, 6)} to ground{cite(look.part(ref), fact)}, "
        "and a smaller resistance means more charging current. Set it for the cell you have: a lithium cell should not take "
        "more current than its own size, so 500 mA needs at least 500 mAh. Change it only with the power off."
    )


_V33 = r"(?:\d\.\d\s?v?|\dv\d|\d\s?v(?:olts?)?)"
_SAID = tuple(
    (re.compile(p, re.I), say)
    for p, say in (
        (
            rf"\b(?:part|which|what|who|where)\b[^?]*\b(?:makes?|made|turns?|generates?|generated|produces?|creates?|steps?|converts?)\b"
            rf"[^?]*\b{_V33}(?!\w)|\bwhere\b[^?]*\b{_V33}\s+(?:is\s+|gets?\s+)?(?:made|generated|produced)\b",
            _makes,
        ),
        (
            r"\b(?:which|what)\s+(?:part|chip|bit|thing|one)?\s*(?:charges|is\s+charging|does\s+the\s+charging)\b",
            _fills,
        ),
        (rf"\bwhere\b[^?]*\b(?:get|tap|take|grab|find)\b[^?]*\b{_V33}\s*(?:out|from|on|here|\?|$)", _tap),
        (
            r"\bwhere\b[^?]*\bpower\s+(?:input|in\b|goes\s+in|plug)|\bwhere\s+(?:do|can)\s+i\s+(?:plug|connect|power)\b",
            _way_in,
        ),
        (
            r"\b(?:lifted|lifting|ripped|torn|tore|peeled|pulled)\b(?![^?]*\bwhat\s+value)[^?]*\b(?:pads?|traces?|tracks?)\b"
            r"|\b(?:pad|trace|track)\s+(?:\w+\s+){0,2}(?:lifted|came\s+off|fell\s+off|is\s+gone|ripped|peeled)\b(?![^?]*\bwhat\s+value)",
            _lifted,
        ),
        (
            r"\b(?:leave|leaving|left)\b[^?]*\b(?:off|out|empty)\b|\b(?:run|work|boot|use)\w*\b[^?]*\bwithout\s+(?:it|that)\b",
            _left_off,
        ),
        (r"\b(?:what|why)\b[^?]*\b(?:for|do|does)\b", _selector),
    )
)


def matches(text: str) -> bool:
    return any(p.search(text) for p, say in _SAID if say is not _selector)


def handy(look: Look) -> str:
    return next((said for p, say in _SAID if p.search(look.asked.text) and (said := say(look))), "")


__all__ = ["handy", "link", "matches", "set_by"]
