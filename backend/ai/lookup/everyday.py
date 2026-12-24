"""Questions people ask about any board, which are not about one part or one line."""

from __future__ import annotations

import re

from backend.engine import safety
from backend.engine.draft import ohms_of

from .board import amount, capital, farads, lower, names, watts
from .complaints import complaint, matches
from .compose import Look, cite, good, job


def _thanks(look: Look) -> str:
    return "You are welcome. If a reading looks odd later, type it in and it can be judged."


def _burning(look: Look) -> str:
    desk = look.desk
    said = [f"Unplug it now and leave it unplugged. {safety.HEAT}"]
    net = next((r["out"] for r in desk.regs.values()), desk.supply["net"])
    spots = [s for s in (look.spot(f"R:{n}") for n in dict.fromkeys([desk.supply["net"], net])) if s]
    if spots:
        said.append(
            "When it has cooled, look for a dark or cracked part. Then measure ohms to ground, still unplugged: "
            + names(
                [f"{desk.line(s.nets[0])} should read {good(s.data['healthy']).rstrip(',')}{cite(s)}" for s in spots]
            )
            + "."
        )
        said.append(
            "The line that reads only a few ohms is the one with the short on it. Do not plug it in again "
            "before that is found."
        )
    return " ".join(said)


def _overview(look: Look) -> str:
    desk = look.desk
    net = next((r["out"] for r in desk.regs.values() if r["out"] in desk.power), None)
    blurb = desk.facts["blurb"]
    if re.match(r"(?:A|An|The)\s", blurb):
        blurb = f"This is {lower(blurb)}"
    elif re.match(r"[A-Z][a-z]+s\s", blurb):  # "Takes 5 V from ..."
        blurb = f"This board {lower(blurb)}"
    said = [f"{blurb}{cite(look.about())}"]
    if net and (way := look.trace(net)):
        said.append(f"{way.text.replace('; then', ', then')}{cite(way)}")
    chips = [r for r in desk.board.parts if desk.kinds[r] == "chip" and desk.jobs.get(r)]
    said += [f"{job(desk, r)}{cite(look.part(r))}" for r in chips[:3]]
    outs = [
        r for r in desk.board.parts if desk.kinds[r] == "connector" and r != desk.supply["part"] and desk.jobs.get(r)
    ]
    if outs and len(chips) < 2:
        said.append(f"{job(desk, outs[0])}{cite(look.part(outs[0]))}")
    return " ".join(said)


def _tools(look: Look) -> str:
    desk = look.desk
    net = next((r["out"] for r in desk.regs.values()), desk.supply["net"])
    spot = look.spot(f"V:{net}")
    small = [r for r, p in desk.board.parts.items() if re.search(r"_0402_|QFN|BGA", p.footprint)]
    said = (
        f"To find a fault: a multimeter with volts, ohms and a diode check, thin probe tips and the "
        f"cable you normally use. That is enough for a check such "
        f"as {desk.line(net)}, {spot.data['healthy']}.{cite(spot)}"
    )
    if small:
        return (
            said + f" To swap parts you also need a fine soldering iron, flux and "
            f"braid. {names(small, 3)} {'are' if len(small) > 1 else 'is'} tiny "
            f"or {'have' if len(small) > 1 else 'has'} hidden pads, and that takes hot "
            f"air.{cite(look.part(small[0]))}"
        )
    return said + " To swap a part you also need a soldering iron with a fine tip, solder, flux and braid."


def _polarity(look: Look) -> str:
    desk = look.desk
    refs = [r for r in look.asked.parts if desk.kinds[r] in ("capacitor", "resistor")]
    if not refs:
        return ""
    ref = refs[0]
    if desk.kinds[ref] == "resistor":
        return f"No. {ref} is a resistor, so it works either way round.{cite(look.part(ref))}"
    case = desk.board.parts[ref].footprint
    if re.search(r"CP_|polar|tantal|elec", case, re.I):
        plus = desk.board.parts[ref].pads[0].net
        return (
            f"Yes. {ref} has the outline of a tantalum or electrolytic capacitor, and those have a plus "
            f"side. On this drawing pad 1, the plus, goes to {desk.line(plus)}.{cite(look.spare(ref))} "
            "Fitted the wrong way round it can fail badly."
        )
    return (
        f"No. {ref} has the outline of a ceramic capacitor, which works either way "
        f"round.{cite(look.spare(ref))} Its two sides go "
        f"to {names([desk.line(n) for n in desk.ends(ref)])}."
    )


def _way_round(look: Look) -> str:
    desk = look.desk
    ref = next((r for r in look.asked.parts), "")
    if not ref:
        return ""
    if desk.kinds[ref] in ("capacitor", "resistor"):
        return _polarity(look)
    fact = look.part(ref)
    if desk.kinds[ref] in ("led", "diode"):
        pads = {p.number: p.net for p in desk.board.parts[ref].pads}
        if set(pads) >= {"1", "2"}:
            mark = (
                "The stripe on the part marks it."
                if desk.kinds[ref] == "diode"
                else "On most small lights a green mark or a cut corner shows it."
            )
            return (
                f"Pad 1 of {ref} is the cathode, the minus side. It goes to {desk.line(pads['1'])}, and the "
                f"other side goes to {desk.line(pads['2'])}.{cite(fact)} "
                f"{mark} In the diode check it conducts with the red probe on pad 2."
            )
    return (
        f"Match pin 1. {ref} has a dot or a cut corner at pin 1, and pin 1 goes "
        f"to {desk.line(desk.board.parts[ref].pads[0].net)}.{cite(fact)} Take a photo before you lift the "
        f"old one."
    )


def _backwards(look: Look) -> str:
    desk = look.desk
    j = desk.supply["part"]
    if (
        look.asked.parts
        and look.asked.parts != [j]
        and desk.kinds[look.asked.parts[0]] != "connector"
        or look.asked.nets
    ):
        return ""
    if "cc" in desk.supply and "cc_flipped" in desk.supply:
        rs = [
            next((r for r in desk.on(desk.supply[k]) if desk.kinds[r] == "resistor"), "") for k in ("cc", "cc_flipped")
        ]
        if all(rs):
            fact = look.fail(rs[1], "open")
            text = (
                f"Nothing bad happens at {desk.who(j)}: the plug works either way up. {rs[0]} tells the charger "
                f"about one way and {rs[1]} about the other, so a board that works only one way up points at one "
                f"of those two.{cite(fact)}"
            )
        else:
            text = f"The plug of {desk.who(j)} works either way up.{cite(look.part(j))}"
    else:
        text = f"The plug of {desk.who(j)} only fits one way.{cite(look.part(j))}"
    pins = [
        r for r in desk.board.parts if desk.kinds[r] == "connector" and r != j and set(desk.nets(r)) & set(desk.power)
    ]
    if pins:
        text += (
            f" The pins on {names(pins, 3)} are different: plus and minus swapped there can kill chips at "
            f"once.{cite(look.part(pins[0]))}"
        )
    return text


def _drives(look: Look) -> str:
    desk = look.desk
    ref = next((r for r, x in desk.regs.items() if x["out"] in look.asked.nets), None)
    m = re.search(r"\b(servo|motor|relay|pump|fan|led\s+strip|speaker|solenoid)s?\b", look.asked.text, re.I)
    if (
        m
        and not ref
        and (net := next((n for n in look.asked.nets if n in desk.power), None))
        and (way := look.trace(net))
    ):
        small = [r for r, _ in way.data["steps"] if desk.kinds[r] in ("fuse", "diode")]
        through = f" goes through {names(small)} first, and" if small else " also feeds the rest of the board, so"
        return (
            f"Better not. Whatever {desk.line(net)} gives{through} a {m[1].lower()} draws short gulps far "
            f"above its average.{cite(way)} "
            f"Each gulp makes the line dip, and the chips on it can restart. Give the {m[1].lower()} its "
            f"own supply and join only the grounds."
        )
    if not ref or not m:
        return ""
    s = look.sums(ref)
    left = max(s.data["limit"] - s.data["amps"], 0)
    return (
        f"Better not. {capital(desk.who(ref))} has about {amount(left, 'A')} left at most, and every "
        f"100 mA of it adds {watts(0.1 * s.data['drop'])} of heat.{cite(s)} "
        f"A {m[1].lower()} draws short gulps far above its average, and each one "
        f"makes {desk.line(desk.regs[ref]['out'])} dip. "
        f"Give it its own supply and join only the grounds."
    )


def _extreme(look: Look) -> str:
    """The biggest, the smallest."""
    desk, text = look.desk, look.asked.text
    kind, read, unit = ("capacitor", farads, "F") if re.search(r"\bcap", text, re.I) else ("resistor", ohms_of, "Ω")
    if not re.search(r"\b(?:capacitors?|caps?|resistors?)\b", text, re.I):
        return ""
    sized = [(v, r) for r, p in desk.board.parts.items() if desk.kinds[r] == kind and (v := read(p.value))]
    if not sized:
        return ""
    most = max(sized)[0] if re.search(r"big|larg|high|most", text, re.I) else min(sized)[0]
    refs = [r for v, r in sized if v == most]
    one = (
        f"{refs[0]} at {amount(most, unit)}"
        if len(refs) == 1
        else f"{names(refs, 6)}, {'both' if len(refs) == 2 else 'all'} {amount(most, unit)}"
    )
    way = "biggest" if most == max(sized)[0] else "smallest"
    return (
        f"The {way} {kind}{'s are' if len(refs) > 1 else ' is'} {one}.{cite(look.part(refs[0]))} {job(desk, refs[0])}"
    )


def _drop(look: Look) -> str:
    desk = look.desk
    refs = [r for r in look.asked.parts if desk.kinds[r] == "diode"] or list(desk.facts.get("diodes") or {})
    live = [(r, s) for r in refs if (s := desk.sums(r)) and s.data.get("amps", 0) > 1e-6 and s.data.get("drop")]
    if not live:
        return ""
    r = max(live, key=lambda x: x[1].data["amps"])[0]
    s = look.sums(r)
    return f"About {s.data['drop']:.2f} V across {r} when the board runs.{cite(s)} {s.text}"


def _ldo(look: Look) -> str:
    desk = look.desk
    ref = next((r for r in look.asked.parts if r in desk.regs), next(iter(desk.regs), None))
    if ref is None:
        return ""
    s = look.sums(ref)
    need = s.data["dropout"]
    lead = (
        f"Yes. {ref} needs only about {need:g} V of headroom."
        if need <= 0.6
        else (
            f"Barely. {ref} is sold as one, but it needs about {need:g} V of headroom, where a modern one "
            f"needs 0.3 V or less."
        )
    )
    return f"{lead} Here it has {s.data['drop']:.2f} V, so it holds {desk.volts(desk.regs[ref]['out']):.2f} V.{cite(s)}"


_ASKED = tuple(
    (re.compile(p, re.I), say)
    for p, say in (
        (r"^\W*(?:thanks|thank\s+you|thx|cheers|great|perfect|got\s+it|ok(?:ay)?\s+thanks)\b[^?]*$", _thanks),
        (
            r"\b(?:smok(?:e|es|ing)|burn(?:ing|t|s)?\s+smell|smells?\s+(?:of\s+|like\s+)?burn\w*|smell\s+burn\w*|on\s+fire|sizzl\w+|sparks?)\b",
            _burning,
        ),
        (
            r"\b(?:what(?:'s|\s+is|\s+does)\s+(?:this|the|my)\s+(?:board|circuit)\s*(?:for|do|about)?\s*\??$|(?:explain|describe|summari[sz]e|walk\s+me\s+through)\b[^?]*\b(?:board|circuit|schematic|it|this)\b"
            r"|how\s+does\s+(?:this|the|my)\s+(?:board|circuit|whole\s+thing)\s+work|\boverview\b)",
            _overview,
        ),
        (r"\b(?:tools?|equipment|what\s+do\s+i\s+need\s+to\s+(?:repair|fix|test|start))\b", _tools),
        (r"\bpolari[sz]ed\b|\bpolarity\b", _polarity),
        (
            r"\b(?:which|what)\s+(?:way|direction)\b|\borientation\b|\bway\s+round\b|\bwhich\s+(?:side|end)\s+is\b|\bcathode\b|\banode\b",
            _way_round,
        ),
        (r"\b(?:backwards?|wrong\s+way|reversed?\s+(?:the\s+)?(?:plug|polarity|power)|upside\s+down)\b", _backwards),
        (
            r"\b(?:power|run|drive|handle|supply)\b[^?]*\b(?:servo|motor|relay|pump|fan|led\s+strip|speaker|solenoid)s?\b",
            _drives,
        ),
        (r"\b(?:biggest|largest|highest|smallest|lowest)\b", _extreme),
        (r"\b(?:diode|voltage)\s+drop\b|\bforward\s+voltage\b", _drop),
        (r"\bLDO\b|\blow[\s-]dropout\b", _ldo),
    )
)


def known(text: str) -> bool:
    return matches(text) or any(p.search(text) for p, _ in _ASKED)


def everyday(look: Look) -> str:
    """The answer to one of these questions, or an empty string when it is about something else after all."""
    if look.asked.readings or look.asked.kind == "swap" and look.asked.value:
        return ""
    if said := complaint(look):
        return said
    for pattern, say in _ASKED:
        if pattern.search(look.asked.text) and (text := say(look)):
            return text
    return ""
