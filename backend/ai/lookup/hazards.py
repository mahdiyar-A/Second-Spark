"""Things that can start a fire, hurt somebody or finish off a board. These answers are fixed and come first.

No language model may reword them, because a softer wording here is the wrong wording.
"""

from __future__ import annotations

import re

from backend.engine import safety

from .board import capital, names
from .complaints import _charger, _ohms
from .compose import Look, cite, spare_of
from .slang import CLEARED, plain

_CELL = r"(?:batter(?:y|ies)|cells?|li-?po(?:ly)?s?|li-?ion|18650)(?!\s*(?:charger|board|connector|pins?|gauge))"
_SICK = r"(?:puffy|puffed|puffing|swollen|swelling|bulg\w+|bloated|dented|leak\w*|hiss\w*|punctur\w+|pierc\w+|fat|crushed|bent|sweet|weep\w*|dents?|wet|damp|sweat\w*|ooz\w+)"
_BAD = r"(?:hot|smell\w*|smok\w*|burn\w*|warm\s+and)"
_BURNT = (
    r"\bsmok(?:e|es|ing|y)\b(?!\s*test)|\bon\s+fire\b|\bsizzl\w+|\bsparks?\b(?!\s*(?:fun|gap|plug))|\bsparked\b|\bmelt(?:ed|ing)\b|\b(?:burn\w*|toast\w*|melt\w*)\s+smell"
    r"|\bsmell(?:s|ed|ing|y)?\b[^?.]{0,20}\b(?:burn\w*|hot|weird|toast\w*|funny|bad|smok\w*|melt\w*|like)\b|\bsmells?\s+of\b(?!\s+flux)"
    r"|\bwisps?\b|\b(?:stinks?|stinking|stank|reeks?|reeking|singed|scorched)\b|\bsomething\s+smells\b|\b(?:it|part|chip|board)\s+(?:is|got|looks)\s+(?:burnt|melted|charred)\b"
)
_NO_CELL = re.compile(rf"\b(?:no|without\s+(?:an?\s+|any\s+)?|isn'?t\s+(?:an?\s+|any\s+)?)\s*{_CELL}", re.I)
_LOWER = r"(?:(?<!plastic )(?<!nylon )(?<!ceramic )tweezers?|screw\s?drivers?|paper\s?clips?|knife|pliers|needle|pin\s+from|nail)"


def _cell(look: Look) -> str:
    return (
        "Stop now, and do not charge or use that cell again. Take the power away, disconnect the cell if you can do it "
        "without bending it, and put it outside on stone or metal, away from anything that burns. A cell that is swollen, "
        "damaged or hot can catch fire even when nothing is connected. Take it to a battery recycling point, not the bin. "
        "Test the board later, from USB and without a cell."
    )


def _burning(look: Look) -> str:
    desk, ref = look.desk, _charger(look)
    cell = " Take the battery off too, if there is one." if ref else ""
    regs = [r for r, k in desk.kinds.items() if k == "regulator"][:2]
    after = ""
    if regs:
        after = f" If no line is shorted, look at {names(regs)} next{cite(look.part(regs[0]))}."
    return (
        f"Unplug it now and leave it unplugged.{cell} {safety.HEAT} When it has cooled, look for a dark, blistered or "
        f"cracked part. {_ohms(look)}{after} Do not plug it in again before the cause is found."
    )


def _on_cell(look: Look) -> str:
    """An outside supply on the pins that belong to a lithium cell."""
    desk, ref = look.desk, _charger(look)
    if not ref or ref not in desk.regs:
        return ""
    into, out = desk.regs[ref]["in"], desk.regs[ref]["out"]
    top = desk.volts(out) or 4.2
    return (
        f"No. Those pins belong to the lithium cell, and {ref} never lets {desk.line(out)} go above {top:.1f} V"
        f"{cite(look.part(ref))}. A supply there gets around the charger, so a cell on that line can catch fire and the "
        f"parts on it can be damaged. Give the power to {desk.supply['part']} instead, which feeds {desk.line(into)}"
        f"{cite(look.net(into))}, and let {ref} do the rest."
    )


def _alone(look: Look) -> str:
    ref = _charger(look)
    if _NO_CELL.search(look.asked.text) or not ref and not re.search(rf"\b{_CELL}|\bcharg", look.asked.text, re.I):
        return ""
    stops = f" {ref} stops by itself when the cell is full{cite(look.part(ref))}, but it" if ref else " A charger"
    return (
        f"Do not leave it alone.{stops} cannot notice a damaged cell. Charge where you can see it, on something that does "
        "not burn, and unplug it before you sleep or go out. That is the rule for every bare lithium cell, also with a "
        "good charger."
    )


def _frozen(look: Look) -> str:
    if re.search(r"\bafter\b|\bto\s+the\s+touch\b", look.asked.text, re.I):
        return ""  # a cell that stays cool while it works is a good sign
    return (
        "No, let it warm up first. Leave the cell indoors until it is at room temperature, a few hours if it was in the "
        "frost, and wipe off any dew. A lithium cell that is charged below 0 °C is damaged inside, where you cannot see it, "
        "and it can short later. Never warm it with a heater or hot air."
    )


def _no_fuse(look: Look) -> str:
    desk = look.desk
    if ref := next((r for r, k in desk.kinds.items() if k == "fuse"), ""):
        return (
            f"No. Never bridge {ref} or fit a bigger one{cite(look.part(ref))}. A fuse opens because too much current flows, "
            f"and without it that current heats the board and the cable. Find what draws it first. {_ohms(look)} Then fit the "
            f"same fuse again: {spare_of(look.spare(ref))}{cite(look.spare(ref))}."
        )
    entry = desk.supply["net"]
    return (
        f"There is no fuse on this board, so there is nothing to bypass: {desk.line(entry)} goes straight from "
        f"{desk.supply['part']} to the parts{cite(look.net(entry))}. Never bridge a fuse on any board. It opens because "
        f"too much current flows, and a wire in its place lets that current heat the board and the cable. {_ohms(look)}"
    )


def _turned(look: Look) -> str:
    return (
        "No, do not power it to find out. A chip that is turned round gets power on pins that are not made for it, and that "
        "can kill it in a moment. Compare its pin 1 first, a dot or a cut corner on the chip, with the mark on the board. If "
        f"it is turned, take it off and fit it the right way before any power goes in. {_ohms(look)}"
    )


def _crossed(look: Look) -> str:
    if re.search(r"\bprotect\w*|^\W*(?:what|which|where|why)\b", look.asked.text, re.I):
        return ""  # a question about the part that guards against it
    desk, ref = look.desk, _charger(look)
    plus = (
        f" On this board the plus side is {desk.line(desk.regs[ref]['out'])}{cite(look.part(ref))}."
        if ref in desk.regs
        else ""
    )
    return (
        "Do not connect it. A battery the wrong way round can destroy parts at once, and a lithium cell can overheat. If it "
        "was connected, take it off now and watch the cell for heat or swelling. Plugs of the same shape are sold with the "
        f"wires in either order, so check plus and minus with a meter every time.{plus} Before you connect a good one the right "
        f"way, look for a short. {_ohms(look)}"
    )


def _other_cell(look: Look) -> str:
    ref = _charger(look)
    if not ref:
        return "No. There is no battery charger on this board, as far as the design shows. Never charge a cell from a plain supply line."
    return (
        f"No. {ref} is made for one kind only, a single 3.7 V lithium cell that is full at 4.2 V{cite(look.part(ref))}. Any other "
        "battery gets the wrong voltage and is never told to stop, so it can leak, burst or catch fire."
    )


def _live(look: Look) -> str:
    return (
        "No, unplug it first, and take off any battery. An iron or a loose part can join two pads on a live board, and ohms "
        "measured with the power on mean nothing and can harm the meter. Wait ten seconds after you unplug it, because "
        "capacitors hold charge. The only thing to do with the power on is to measure volts."
    )


def _metal(look: Look) -> str:
    return (
        "No. Loose metal bridges pads that sit close together, and on a live board that is a short. Use the two probes of a "
        "meter, black on ground and red on the one spot you want, and hold them by the plastic. If you need both hands, clip "
        "the black one on first, with the power off."
    )


def _blob(look: Look) -> str:
    if CLEARED.search(look.asked.text):
        return ""
    desk, text = look.desk, look.asked.text
    nets = [n for n in look.asked.nets if n != desk.model.ground][:2]
    if not nets and re.search(r"\busb\b", text, re.I) and re.search(r"\bdata\b", text, re.I):
        nets = [n for n in desk.board.nets if re.search(r"USB.?D|(?<![A-Z])D[+\-PM](?![A-Z])", n.upper())][:2]
    between = (
        f" between {names([desk.line(n) for n in nets])}{cite(*[look.net(n) for n in nets])}" if len(nets) > 1 else ""
    )
    return (
        f"Do not plug it in yet. Clear the solder bridge{between} first: with the power off, put flux on it, lay clean braid "
        "over it, and touch the braid with a hot iron until it soaks up the solder. Then measure ohms between the two pins. "
        "Close to zero means it is still joined. Compare with the same two pins on a good board if you have one, because some "
        "neighbours are joined on purpose."
    )


def _probe(look: Look) -> str:
    desk, ref = look.desk, _charger(look)
    if not ref or ref not in desk.regs:
        return ""
    out = desk.regs[ref]["out"]
    plugs = [r for r in desk.on(out) if desk.kinds[r] == "connector"]
    plug = next((r for r in plugs if len(set(desk.nets(r))) <= 2), plugs[0] if plugs else "the connector")
    spot = look.spot(f"V:{out}")
    reads = (
        f" With no battery on it, expect {spot.data['healthy']}{cite(spot)}. With one, you read the cell itself, 3.0 V to 4.2 V."
        if spot
        else ""
    )
    return (
        f"Yes, but only to measure volts, and with care. Set the meter to DC volts, never to amps or ohms. Hold the black "
        f"probe on ground and touch the plus pin of {plug} with the red one. Do not let a probe slip across both pins: that "
        f"shorts a lithium cell.{reads}"
    )


_SAID = tuple(
    (re.compile(p, re.I), say)
    for p, say in (
        (
            rf"\b{_CELL}\b[^?]*\b{_SICK}\b|\b{_SICK}\b[^?]*\b{_CELL}\b|\bbattery\s+(?:area|side|is|gets?|got)\b[^?]*\b{_BAD}\b",
            _cell,
        ),
        (_BURNT, _burning),
        (
            r"\b(?:burning|red|smoking|scalding|insanely|extremely|very|really|too|super|crazy)\s+hot\b(?![^?]*\b(?:day|room|iron|air)\b)|\bhot\b[^?]*\bca?n['’]?t\s+(?:even\s+)?(?:touch|hold)\b"
            r"|\b(?:hot|heats?\s+up|overheat\w*)\b[^?]*\b(?:now\s+no|now\s+it|went\s+(?:out|dead|dark)|died|stopped)\b",
            _burning,
        ),
        (
            r"(?:\b\d+(?:\.\d+)?\s?v(?:olts?)?\b|\bwall\s?wart|\badapter|\bpower\s+supply)[^?]*\b(?:on|to|into|across|at)\b[^?]*"
            r"\b(?:batt?(?:ery)?|lipo|cell|jst|vbat)\s*(?:pins?|pads?|connector|terminals?|input|plug|side|header|leads?)",
            _on_cell,
        ),
        (
            r"\bcharg\w+\b[^?]*\b(?:over\s?night|all\s+(?:night|day|weekend)|asleep|sleep\w*|alone|unattended|(?:while|when)\s+i(?:['’]?m|\s+am)\s+(?:out|away|gone|at))\b"
            r"|\b(?:leave|leaving|left|keep)\b[^?]*\b(?:plugged|connected|usb)\b[^?]*\b(?:over\s?night|all\s+(?:night|day|weekend)|unattended)\b"
            r"|\b(?:over\s?night|unattended)\b[^?]*\bcharg\w+",
            _alone,
        ),
        (
            r"\b(?:cold|frozen|freez\w+|frost\w*)\b[^?]*\bcharg\w*|\bcharg\w*\b[^?]*\b(?:cold|frozen|freez\w+|frost\w*)\b(?!\s+(?:joint|solder))",
            _frozen,
        ),
        (
            r"\b(?:bypass|bridge|jump(?:er)?|skip|wire\s+(?:over|across))\b[^?]{0,20}\bfuses?\b"
            r"|\bfuses?\b[^?]*\b(?:solder\s+over|foil|paper\s?clip|bigger\s+one|bridge\s+it|bypass\s+it|jumper\s+it)\b"
            r"|\b(?:fuses?|F\d)\b[^?]*\b(?:trip\w*|blow\w*|blew|pop\w*)\b[^?]*\b(?:bigger|larger|stronger|chunk\w+|\d+\s?a(?:mps?)?)\b"
            r"|\b(?:bigger|larger|stronger)\s+(?:poly)?fuse\b",
            _no_fuse,
        ),
        (
            r"\b(?:backwards?|wrong\s+way|rotated|turned\s+round|upside\s+down|reversed)\b[^?]*\b(?:power|plug|turn)\b[^?]*"
            r"\b(?:check|test|see|try|find\s+out|anyway|first)\b"
            r"|\b(?:chip|ic|regulator|it)\b[^?]*\b(?:backwards?|wrong\s+way|rotated)\b[^?]*\b(?:just\s+try|try\s+it|risk\s+it|see\s+what)\b"
            r"|\b(?:chip|ic|regulator|part|U\d+|IC\d+)\b[^?]*\b(?:backwards?|wrong\s+way|rotated|upside\s+down|turned\s+round|reversed)\b[^?]*"
            r"\b(?:can|should|ok|okay|gonna|safe|fine)\b[^?]*\b(?:feed|power|plug|charge|usb|turn\s+it\s+on|switch\s+it\s+on)\b",
            _turned,
        ),
        (
            r"\bbatter\w+\b[^?]*\b(?:backwards?|wrong\s+way|reversed?|swapped)\b|\b(?:backwards?|reversed?|swapped)\b[^?]*\bbatter\w+",
            _crossed,
        ),
        (
            r"\bcharg\w+\b[^?]*\b(?:AAA?s?|alkaline|coin\s+cells?|CR\d{4}|ni-?mh|ni-?cd|lead\s+acid|9\s?v\s+batter\w+|life-?po4?)\b"
            r"|\b(?:AAA?s?|alkaline|CR\d{4}|ni-?mh|life-?po4?)\b[^?]*\b(?:re)?charg\w+",
            _other_cell,
        ),
        (
            r"\b(?:solder|desolder|replace|swap|remove|measure\s+(?:ohms|resistance)|ohms|resistance|continuity)\w*\b[^?]*"
            r"\b(?:while|when|with)\b[^?]*\b(?:plugged\s+in|powered|power\s+(?:is\s+)?on|live|running|turned\s+on|its\s+on|it['’]?s\s+on|batter\w+\s+(?:still\s+)?(?:is\s+)?(?:connected|attached|plugged|in|on))\b",
            _live,
        ),
        (
            rf"\b(?:prob(?:e|ing)|pok(?:e|ing)|prod(?:ding)?|touch(?:ing)?|measur(?:e|ing)|test(?:ing)?|short(?:ing)?|check(?:ing)?)\b[^?]*\b{_LOWER}\b",
            _metal,
        ),
        (
            r"(?<!what is a )(?<!what's a )\bsolder\s+(?:blobs?|whiskers?|slivers?|strands?|bridged?s?|balls?|splash)\b|\bblobs?\s+(?:of\s+solder|between|across|on)\b|\baccidentally\s+bridged\b"
            r"|\b(?:i|solder|have|got|are)\s+bridged\b(?!\s+(?:on\s+purpose))"
            r"|\b(?:bridged?|blob|whisker)\b[^?]*\bstill\b",
            _blob,
        ),
        (
            r"\b(?:probe|measure|test|touch|check)\b[^?]{0,25}\bbatter\w+\s+(?:connector|pins?|pads?|terminals?|plug|jack|socket)\b",
            _probe,
        ),
    )
)


def is_hazard(text: str) -> bool:
    return any(p.search(plain(text)) for p, _ in _SAID)


_BAD_IDEA = re.compile(
    r"\b(?:bad|terrible|stupid|dumb)\s+idea\b|\bis\s+(?:it|that|this)\s+(?:dangerous|risky|bad)\b", re.I
)


def hazard(look: Look) -> str:
    """The answer to a dangerous plan or a dangerous sign, or an empty string."""
    said = next((said for p, say in _SAID if p.search(look.asked.text) and (said := say(look))), "")
    if said.startswith(("No. ", "No, ")) and _BAD_IDEA.search(look.asked.text):  # "bad idea?" turns the answer round
        said = f"Yes, that is a bad idea. {capital(said[4:])}"
    return said


_WORRY = re.compile(
    rf"\b(?:{_BAD}|{_SICK}|fuses?|bridged?|short(?:ed|s)?|sparks?|crack\w*|burnt|broken|loose|corro\w+|damag\w+)\b",
    re.I,
)
_MAY_I = re.compile(
    r"\b(?:can|may|could|should)\s+i\b|\b(?:ok|okay|safe|fine|alright)\s+to\b|\bgonna\b|\bgoing\s+to\b|\b(?:is|that['’]?s|thats)\s+(?:that|it|this)?\s*(?:ok|okay|fine|safe|cool)\b",
    re.I,
)
_POWER_IT = re.compile(
    r"\b(?:power|plug|turn|switch|feed|run|charg\w+|use|using|leave|keep|connect|try)\b(?![^?]*\b(?:meter|probe|iron)\b)",
    re.I,
)


def caution(look: Look) -> str:
    """When something sounds wrong, they ask to go ahead, and no rule knows the case: check first, power later."""
    text = look.asked.text
    if CLEARED.search(text) or not (_WORRY.search(text) and _MAY_I.search(text) and _POWER_IT.search(text)):
        return ""
    cell = " Take the battery off as well." if _charger(look) else ""
    return (
        f"Do not power it until you have checked it.{cell} I do not know this exact case, so take the careful way. Look for "
        f"solder, metal or a burnt part where it should not be. {_ohms(look)} If that is fine, plug it in for a few seconds "
        "with your hand on the plug, and pull it at the first smell or heat."
    )


def cell_volts(look: Look, net: str, value: float) -> str:
    """A battery line with a cell on it reads what the cell reads, not what the charger ends at."""
    desk, ref = look.desk, _charger(look)
    if not ref or ref not in desk.regs or desk.regs[ref]["out"] != net or value > 4.25 or value < 0.5:
        return ""
    line, made = capital(desk.line(net)), cite(look.part(ref))
    if value >= 3.0:
        full = "full or nearly full" if value > 4.05 else "nearly empty" if value < 3.4 else "part full"
        return (
            f"No, that is normal with a battery connected. {line} then shows the cell itself, and {value:.2f} V is a lithium "
            f"cell that is {full}. {ref} brings it up to 4.2 V while it charges{made}. If you read this with no battery on it, "
            f"then it is low, and {ref} or its input is the place to look."
        )
    return (
        f"That is too low for a healthy lithium cell, which stays above 3.0 V. If a battery is connected, take it off and "
        f"do not force a charge into it, because a cell that was drained this far can be damaged. Then measure {desk.line(net)} "
        f"again without it: {ref} should bring it close to 4.2 V{made}."
    )


__all__ = ["caution", "cell_volts", "hazard", "is_hazard"]
