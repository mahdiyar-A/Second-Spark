"""What people say when something went wrong, in their own words and without naming a part or a line."""

from __future__ import annotations

import re

from backend.ai.text import quantities
from backend.engine import safety
from backend.engine.draft import ohms_of

from .board import Fact, amount, capital, names
from .compose import Look, _next, cite, good, job

_NAMED = re.compile(r"\b[A-Z]{1,3}\d{1,3}\b")
_NEG = r"(?:not|n['’]?t|never|no\s+longer|stopped|refuses?\s+to|fails?\s+to)"
_TINY = re.compile(r"QFN|BGA|DFN|LGA|WLCSP|0201|CSP", re.I)


def _rail(look: Look) -> str:
    desk = look.desk
    outs = [r["out"] for r in desk.regs.values() if r["out"] in desk.power]
    return max(outs, key=lambda n: len(desk.board.nets[n]), default=desk.supply["net"])


def _caps(look: Look, net: str) -> list[str]:
    desk = look.desk
    return [r for r in desk.on(net) if desk.kinds[r] == "capacitor" and desk.model.ground in desk.nets(r)]


def _ohms(look: Look) -> str:
    """The unpowered check of the input and the main rail, which finds a short without making it worse."""
    desk = look.desk
    spots = [s for n in dict.fromkeys([desk.supply["net"], _rail(look)]) if (s := look.spot(f"R:{n}"))]
    said = names([f"{desk.line(s.nets[0])} should read {good(s.data['healthy']).rstrip(',')}{cite(s)}" for s in spots])
    return f"With it unplugged, measure ohms to ground: {said}. A line that reads only a few ohms has the short on it."


def _over(look: Look) -> str:
    desk, net = look.desk, look.desk.supply["net"]
    given = max((q.value for q in quantities(look.asked.text) if q.unit == "V"), default=0)
    healthy = desk.volts(net) or 0
    if not given or given < 1.15 * healthy:
        return ""
    fact = look.net(net)
    first = [r for r in desk.on(net) if desk.kinds[r] in ("chip", "regulator", "diode", "fuse")][:4]
    caps = _caps(look, net)[:3]
    said = [f"{given:g} V is far above what {desk.line(net)} is made for."]
    if first:
        said.append(f"The parts that took it first are {names(first)}, straight on that line{cite(fact)}.")
    if caps:
        said.append(f"{names(caps)} sit there too, and a capacitor pushed past its rating often ends up shorted.")
    said.append("Leave it unplugged and look for a burn, a crack or a blister on those parts.")
    return " ".join([*said, _ohms(look)])


def _wet(look: Look) -> str:
    return (
        "Unplug it at once, take out any battery, and do not power it to see if it still works. Liquid does its harm "
        "while there is power on the board. Brush it clean with isopropyl alcohol, 90% or stronger, above all under "
        f"the chips and in the sockets, and let it dry for a day. Then look for green or white crust. {_ohms(look)}"
    )


def _shorted(look: Look) -> str:
    """Warm at the plug and nothing runs."""
    desk, entry, rail = look.desk, look.desk.supply["net"], _rail(look)
    caps, after = _caps(look, entry), [c for c in _caps(look, rail) if rail != entry]
    if not caps and not after:
        return ""
    sample = look.fail((caps or after)[0], "short")
    about = "Yes, it could. " if re.search(r"\bcap(?:acitor)?s?\b", look.asked.text, re.I) else ""
    said = [
        f"{about}Warm and lifeless together usually means a short, and a capacitor that failed inside is a common "
        "cause. Keep it unplugged."
    ]
    if caps:
        said.append(f"On {desk.line(entry)} it could be {names(caps[:5], last='or')}{cite(look.net(entry))}.")
    if after:
        said.append(f"On {desk.line(rail)} it could be {names(after[:5], last='or')}{cite(look.net(rail))}.")
    said.append(_ohms(look))
    if sample:
        said.append("Parts on one line read the same, so lift them one at a time and measure again after each.")
    return " ".join(said)


def _charger(look: Look) -> str:
    desk = look.desk
    return next((r for r in desk.board.parts if re.search(r"battery charger", desk.jobs.get(r, ""), re.I)), "")


def charge_amps(look: Look) -> tuple[float, str]:
    """How much current the battery charger gives, and the resistor that sets it. Zero when the design does not say."""
    desk, ref = look.desk, _charger(look)
    if not ref or not re.match(r"MCP7383[12]|TP4054|BL4054|LTC4054", desk.board.parts[ref].value, re.I):
        return 0.0, ""
    line = next((p.net for p in desk.board.parts[ref].pads if p.number == "5"), None)
    sets = (
        [r for r in desk.on(line) if desk.kinds[r] == "resistor" and desk.model.ground in desk.nets(r)] if line else []
    )
    ohms = ohms_of(desk.board.parts[sets[0]].value.strip("\\ ")) if len(sets) == 1 else None
    # these chips put 1 V on that pin and pass on a thousand times its current
    return (1000 / ohms, sets[0]) if ohms else (0.0, "")


def _cell(look: Look) -> str:
    """How fast this board charges, against how big the cell is. Too fast for a small cell can start a fire."""
    ref = _charger(look)
    size = re.search(r"(\d+(?:[.,]\d+)?)\s?(m?)Ah\b", look.asked.text, re.I)
    rule = (
        "A lithium cell should not take more current than its own size: 100 mA for a 100 mAh cell, 500 mA for a "
        "500 mAh one. Half of that is kinder. Follow the data sheet of the cell where it says less."
    )
    if not ref:
        return (
            "No, not as far as the design shows. I find no battery charger on this board, and a lithium cell must only "
            "be charged by a chip made for it."
        )
    amps, setter = charge_amps(look)
    if not amps:
        return (
            f"It depends on the charging current, and this design does not say it plainly{cite(look.part(ref))}. "
            f"{rule} Look up how {ref} is set before you connect a small cell."
        )
    said = f"{ref} charges at about {amount(amps, 'A')} here, set by {setter}{cite(look.part(ref), look.part(setter))}."
    changed = f"Some boards have a jumper that raises this, so see that nothing else is joined to {setter}."
    if not size:
        return f"{said} {rule} {changed}"
    cell = float(size[1].replace(",", ".")) * (0.001 if size[2] else 1)
    if amps > 1.05 * cell:
        return (
            f"No, not as it is. {said} That is {amps / cell:.2g} times what a {amount(cell, 'A')}h cell should take, "
            f"and it can overheat. {rule} A larger resistor at {setter} lowers the current."
        )
    return f"Yes, if it is a single 3.7 V lithium cell with a protection circuit. {said} {rule} {changed}"


def _charging(look: Look) -> str:
    desk = look.desk
    ref = _charger(look)
    if not ref:
        return ""
    entry = look.spot(f"V:{desk.supply['net']}")
    said = [f"Start at the input, then follow the current to the cell. {job(desk, ref)}{cite(look.part(ref))}"]
    if entry:
        said.append(
            f"With USB in and no battery, {desk.line(desk.supply['net'])} should read {entry.data['healthy']}"
            f"{cite(entry)}. If that is missing, look at the cable and {desk.supply['part']}."
        )
    said.append(
        f"If it is there, {ref} or the joints around it are next. A cell that was drained very low can also refuse to "
        "charge, so try a second known good battery before you replace a part."
    )
    return " ".join(said)


def _bus(look: Look) -> str:
    desk = look.desk
    lines = [n for n in desk.board.nets if re.search(r"(?<![A-Z])(?:SDA|SCL)(?![A-Z])", n.upper())]
    if not lines:
        return ""
    rail = _rail(look)
    spot = look.spot(f"V:{rail}")
    said = ["Check three things in this order: power, the two bus lines, then the address in your program."]
    if spot:
        said.append(f"{capital(desk.line(rail))} should read {spot.data['healthy']}{cite(spot)}.")
    pulls: list[str] = []
    facts: list[Fact] = []
    for n in lines[:4]:
        ups = [r for r in desk.on(n) if desk.kinds[r] == "resistor" and set(desk.nets(r)) & set(desk.power)]
        if ups:
            facts.append(look.net(n))
        pulls += ups
    pulls = list(dict.fromkeys(pulls))
    if pulls:
        said.append(
            f"With nothing talking, SDA and SCL rest high, held up by {names(pulls[:4])}{cite(*facts[:2])}. If one of "
            "them sits near 0 V, look for a solder bridge or a loose pull-up."
        )
    else:
        said.append(
            "With nothing talking, SDA and SCL rest high. If one sits near 0 V, it is shorted or not pulled up."
        )
    said.append("Swapped SDA and SCL wires, or no shared ground, look exactly like a dead sensor.")
    return " ".join(said)


def _unseen(look: Look) -> str:
    """The computer does not find it."""
    desk = look.desk
    talk = next((r for r in desk.board.parts if re.search(r"^The USB chip", desk.jobs.get(r, ""))), "")
    main = next((r for r in desk.board.parts if re.search(r"runs (?:your|the) program", desk.jobs.get(r, ""))), "")
    data = [n for n in desk.board.nets if re.search(r"USB.?D|(?<![A-Z])D[+\-PM](?![A-Z])", n.upper())]
    said = [
        "Try another cable first. Many only carry power, and then the light comes on and the computer sees nothing."
    ]
    plug = desk.supply["part"]
    if data:
        said.append(
            f"Next, look at the joints of {plug}: its two data contacts are separate from the power ones, so either can "
            f"break alone{cite(look.net(data[0]))}."
        )
    if talk:
        said.append(f"After that comes {talk}, which speaks to the computer for the main chip{cite(look.part(talk))}.")
    elif main:
        said.append(
            f"There is no separate USB chip here: {main} speaks to the computer itself{cite(look.part(main))}, so a "
            "program that crashes early can hide the board. Start it in its bootloader and see if it shows up."
        )
    if spot := look.spot(f"V:{_rail(look)}"):
        said.append(f"And check {desk.line(_rail(look))}, {spot.data['healthy']}{cite(spot)}.")
    return " ".join(said)


def _weakest(look: Look) -> str:
    desk, plug = look.desk, look.desk.supply["part"]
    regs = [r for r in desk.regs][:2]
    said = [f"Start with {plug}, because every plug and unplug bends its joints{cite(look.part(plug))}."]
    if regs:
        said.append(
            f"Then {names(regs)}, which {'carries' if len(regs) == 1 else 'carry'} the current of the whole board and "
            f"{'turns' if len(regs) == 1 else 'turn'} the difference into heat{cite(look.sums(regs[0]))}."
        )
    caps = _caps(look, desk.supply["net"])[:3]
    if caps:
        said.append(
            f"Third, the ceramic capacitors at the input, {names(caps)}: they crack when a board is bent and can then "
            f"short{cite(look.net(desk.supply['net']))}."
        )
    said.append("That order comes from how each part is used here, not from a count of real repairs.")
    return " ".join(said)


def _fell(look: Look) -> str:
    desk, text = look.desk, look.asked.text
    near = [r for r in look.asked.parts if desk.kinds[r] != "capacitor"][:1] or list(desk.regs)[:1]
    if not re.search(r"\b(?:brown|tan|beige)\b", text, re.I) or not near:
        return ""
    nets = [n for n in desk.nets(near[0]) if n != desk.model.ground]
    caps = list(dict.fromkeys(c for n in nets for c in _caps(look, n)))[:5]
    if not caps:
        return ""
    fact = look.sums(caps[0])
    return (
        f"A small brown part without print is almost always a ceramic capacitor. By {near[0]} that is "
        f"{names(caps, last='or')}{cite(*[look.net(n) for n in nets[:2]])}: tap each one on the board and look for the "
        f"empty pads. The board will often still run without it, because the steady voltages stay the same{cite(fact)}, "
        "but it can restart or misread when the load jumps. Before you power it, see that the two empty pads do not "
        "touch and that the loose part is not lying under a chip. Then fit a new one of the same value."
    )


def _hot_air(look: Look) -> str:
    desk = look.desk
    ref = next(iter(look.asked.parts), "")
    if not ref:
        return ""
    case = desk.board.parts[ref].footprint
    fact = look.spare(ref)
    if _TINY.search(case):
        return (
            f"Yes, for {ref} you do. Its joints are under the body, where an iron cannot reach{cite(fact)}. Hot air "
            "with plenty of flux melts them all at once."
        )
    legs = len(desk.board.parts[ref].pads)
    return (
        f"No. {ref} has {legs} joints you can reach from the side, so a normal iron does it{cite(fact)}. Add flux and "
        "fresh solder to every joint, heat them in turn until the part slides off, then clean the pads with braid. Hot "
        "air is only quicker, and it can blow small neighbours away."
    )


def _turned(look: Look) -> str:
    desk = look.desk
    ref = next((r for r in look.asked.parts if desk.kinds[r] in ("chip", "regulator", "diode", "led")), "")
    if not ref:
        return ""
    if desk.kinds[ref] == "led":
        return (
            f"Probably not. A light fitted the wrong way round just stays dark{cite(look.part(ref))}. Turn it round, "
            "with the power off, and it will most likely work."
        )
    lines = [desk.line(n) for n in desk.nets(ref)][:3]
    said = (
        f"Maybe, and you cannot tell by looking. {ref} sits between {names(lines)}{cite(look.part(ref))}, so turned "
        "round, power reaches pins that are not made for it. If it was never powered like that, it is fine: turn it "
        "round. If it was powered, fit a new one, because a stressed part can work today and fail later."
    )
    return f"{said} {_ohms(look)}"


def _main(look: Look) -> str:
    desk = look.desk
    return next((r for r in desk.board.parts if re.search(r"runs (?:your|the) program", desk.jobs.get(r, ""))), "")


def _restarts(look: Look) -> str:
    """It starts, stops and starts again, so the power is there and something interrupts it."""
    desk, rail = look.desk, _rail(look)
    if _main(look) == "":
        return ""
    said = [
        "A board that restarts is getting power, so think of a dip, not of a dead part. Try another cable and a "
        "stronger supply first, with nothing else connected to the board. Then load a program that does almost nothing: "
        "if that runs steadily, your own program is what restarts it."
    ]
    if spot := look.spot(f"V:{rail}"):
        said.append(
            f"If it still restarts, watch {desk.line(rail)} while it happens. It should stay at {spot.data['healthy']}"
            f"{cite(spot)}, though a meter is too slow to show the shortest dips."
        )
    if caps := _caps(look, rail)[:3]:
        said.append(
            f"If it dips, look at the joints of {names([desk.supply['part'], *caps])}, which feed and steady that "
            f"line{cite(look.net(rail))}."
        )
    return " ".join(said)


def _touchy(look: Look) -> str:
    """It comes and goes with a press or a bend: a contact that opens, and not a part that failed."""
    desk, rail, entry = look.desk, _rail(look), look.desk.supply["net"]
    regs = list(desk.regs)[:1]
    line = [r for r in dict.fromkeys([desk.supply["part"], *regs, _main(look)]) if r]
    said = [
        "That points at a joint or a contact that opens when the board moves, not at a dead part. A drop cracks solder "
        f"joints, the big and heavy parts first. Begin with {names(line)}{cite(*[look.part(r) for r in line])}.",
        "Unplug it and look at each joint from the side, in good light: a dull ring or a hairline around a pin is a crack.",
    ]
    spots = [s for n in dict.fromkeys([entry, rail]) if (s := look.spot(f"V:{n}"))]
    if spots:
        reads = [f"{desk.line(s.nets[0])} should stay at {s.data['healthy']}{cite(s)}" for s in spots]
        said.append(
            "To catch it, clip the meter on, plug it in, and press beside one part at a time with a dry wooden stick: "
            f"{names(reads)}. The place where "
            "it jumps is the joint."
        )
    said.append("Then heat that joint again with fresh solder and flux, with the power off.")
    return " ".join(said)


def _chip_dead(look: Look) -> str:
    """Rule everything else out first. A main chip is rarely the cause, and it is the hardest part to replace."""
    desk, rail, ref = look.desk, _rail(look), _main(look)
    if not ref:
        return ""
    said = [f"Rule out the rest first, because {ref} is the hardest part to replace{cite(look.part(ref))}."]
    if spot := look.spot(f"V:{rail}"):
        said.append(
            f"One: {desk.line(rail)} has to read {spot.data['healthy']}{cite(spot)}. Without that no chip can run."
        )
    said.append(
        "Two: hold its boot button or pin while you plug it in, and see if the computer or the programmer finds it. If it "
        "answers, the chip lives and the program is the problem."
    )
    if ohms := look.spot(f"R:{rail}"):
        said.append(
            f"Three: unplugged, {desk.line(rail)} should read {good(ohms.data['healthy']).rstrip(',')} to ground"
            f"{cite(ohms)}. A few ohms there can be a chip that shorted inside, or any other part on that line."
        )
    said.append("Good power, no short and no answer from it: then the chip, its clock or its joints are what is left.")
    return " ".join(said)


def _stuck(look: Look) -> str:
    """The sensor answers with the same number each time."""
    if not re.search(
        r"\bsensor|temperature|humidity|pressure", " ".join([look.asked.text, *look.desk.jobs.values()]), re.I
    ):
        return ""
    bus = _bus(look)
    if not bus:
        return ""
    return (
        "A reading that never moves is most often no reading at all: the program asks, nothing answers, and it prints its "
        f"empty value. Run a bus scan program first. If the scan finds nothing, the wiring is the problem. {bus} If the "
        "scan does find it, look at how the program starts the sensor."
    )


def _dead(look: Look) -> str:
    return _next(look)


_CELL = (
    r"\bcharg\w*\b[^?]*\d\s?m?Ah\b|\d\s?m?Ah\b[^?]*\bcharg\w*|\bcharg\w+\s+(?:current|speed|rate)\b"
    r"|\bhow\s+(?:fast|quick\w*)\b[^?]*\bcharg|\b(?:can|could|may|safe)\b[^?]*\bcharg\w*\b[^?]*\b(?:batter\w+|cell|li-?po)\b"
)
_SAID = tuple(
    (re.compile(p, re.I), say)
    for p, say in (
        (_CELL, _cell),
        (
            r"\b(?:spill\w*|spilt|coffee|tea|water|wet|rain|liquid|beer|soda|juice|drink)\b(?![^?]*\bproof)",
            _wet,
        ),
        (
            r"\b(?:plugged|connected|gave|fed|hooked|put|powered|applied|used)\b[^?]*\d\s?v(?:olts?)?\b[^?]*"
            r"\b(?:mistake|accident\w*|damag\w+|broken?|dead|fried|kill\w*|wrong|now)\b"
            r"|\b(?:mistake|accident\w*)\b[^?]*\d\s?v(?:olts?)?\b",
            _over,
        ),
        (
            r"\b(?:soldered|fitted|installed|mounted|put)\b[^?]*\b(?:backwards?|wrong\s+way|reversed|rotated|upside\s+down"
            r"|other\s+way)\b",
            _turned,
        ),
        (
            r"\b(?:when(?:ever)?|if|every\s+time|unless|until)\s+(?:i|you|it|the\s+board)\b[^?.]{0,20}\b(?:touch|press|push|wiggl|bend|bent|flex|mov|tap|squeez|jiggl|shak|bump)\w*"
            r"(?![^?.]*\b(?:button|reset|switch|key|tweezers|probe)\b)|\bloose\s+(?:contact|connection|joint)\b|\b(?:wiggl|jiggl)\w+\b",
            _touchy,
        ),
        (r"\b(?:fell|came|broke|knocked|ripped|popped)\s+(?:\w+\s+)?off\b", _fell),
        (r"\b(?:need|without|have\s+to\s+have)\b[^?]*\bhot\s*air\b", _hot_air),
        (
            rf"\bcharg\w+\b[^?]*\b{_NEG}\b|{_NEG}\s+(?:\w+\s+)?charg\w+",
            _charging,
        ),
        (
            r"\b(?:warm|hot|heats?)\b[^?]*\b(?:nothing|dead|(?:not|n't|no|never)\s+(?:\w+\s+)?(?:boot|start|run|work|light)\w*)\b"
            r"|\b(?:nothing|dead)\b[^?]*\b(?:warm|hot)\b",
            _shorted,
        ),
        (
            rf"\b(?:i2c|i²c|sda|scl|qwiic|stemma)\b[^?]*{_NEG}|{_NEG}\s+(?:\w+\s+)?(?:see|find|detect|answer|respond|show)\w*"
            r"[^?]*\b(?:i2c|i²c|sensor|display|qwiic)\b|\bsensor\b[^?]*(?:not|n't)\s+(?:\w+\s+)?(?:found|detected|answer\w*|respond\w*)",
            _bus,
        ),
        (
            rf"\b(?:computer|pc|laptop|mac|windows|ide)\b[^?]*{_NEG}\s+(?:\w+\s+)?(?:see|recogni[sz]e|detect|find|show|connect)\w*"
            r"|\bnot\s+(?:recogni[sz]ed|detected)\b|\bno\s+(?:com|serial)\s*port\b|\b(?:can['’]?t|cannot)\s+upload\b",
            _unseen,
        ),
        (
            r"\b(?:which|what)\s+parts?\b[^?]*\b(?:likely|usually|often|commonly|first|tend)\b[^?]*\b(?:fail|break|die|go\s+bad)\w*"
            r"|\bweak(?:est)?\s+(?:point|part|spot)s?\b",
            _weakest,
        ),
        (
            r"\b(?:keeps?|kept|always|constantly|randomly|constant|random|every)\b[^?]*\b(?:re-?start|re-?boot|resett?)(?:s|ing)?\b"
            r"|\b(?:re-?start|re-?boot|reset)(?:s|ing)\b[^?]*\b(?:itself|every|loop|constantly|randomly|time)\b|\bboot\s*-?loop",
            _restarts,
        ),
        (
            r"\b(?:main\s+chip|micro-?controller|mcu|processor|cpu)\b[^?]*\b(?:dead|fried|broken|bad|gone|alive|killed)\b",
            _chip_dead,
        ),
        (
            r"\b(?:temperature|humidity|pressure|value|reading|sensor|it)\b[^?]*\b(?:always|only|just|stuck|constantly)\b"
            r"[^?]*(?:\b(?:zero|same|nan)\b|(?<![\d.])-?(?:0|1|127|255|85)\b(?![.\d]|\s*[a-zµΩ]))",
            _stuck,
        ),
        (
            r"\b(?:totally|completely|just|suddenly|now|is|it's|its)\s+dead\b|\bno\s+(?:sign\s+of\s+)?life\b|\bnothing\s+(?:works|happens)\b"
            r"|\bw[io]n?['’]?t\s+turn\s+on\b",
            _dead,
        ),
    )
)


def by_rule_only(text: str) -> bool:
    """Charging a lithium cell too fast is dangerous, so no model may reword the answer."""
    return bool(re.search(_CELL, text, re.I))


def matches(text: str) -> bool:
    return any(p.search(text) for p, _ in _SAID)


def complaint(look: Look) -> str:
    """The answer to a complaint, or an empty string. A reading or a part by name is answered elsewhere."""
    text = look.asked.text
    if look.asked.readings:
        return ""
    for pattern, say in _SAID:
        if pattern.search(text) and (
            say in (_cell, _over, _turned, _hot_air, _fell, _wet, _touchy) or not _NAMED.search(text)
        ):
            if said := say(look):
                return f"{said} {safety.HEAT}" if say is _shorted else said
    return ""
