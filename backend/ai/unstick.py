"""Help in the middle of a repair: the pad came off, it will not budge, it still reads short."""

from __future__ import annotations

import logging
import math
import re
from typing import TYPE_CHECKING

from backend.ai import offline
from backend.ai.lookup import agent, outside
from backend.ai.lookup.answer import _may_call, budget
from backend.ai.lookup.board import capital, names
from backend.ai.lookup.compose import Look, cite
from backend.ai.lookup.understand import Asked, _nets
from backend.ai.text import fold
from backend.engine import safety

if TYPE_CHECKING:
    from backend.ai.mend import Job

log = logging.getLogger(__name__)
TROUBLES = (
    ("smoke", r"\b(?:smok\w*|burn(?:s|t|ed|ing)?\s*(?:smell|out|up)?|smell\w*|spark\w*|flame|fire|melt(?:ed|ing)\s+plastic|pop(?:ped)?)\b"),
    ("pad", r"\b(?:pad|trace|track|copper)\w*\b[^.]{0,40}\b(?:off|lift\w*|torn|tore|ripped|gone|missing|broke\w*|came|peel\w*|damaged)\b|\b(?:lifted|tore|ripped|broke|torn)\b[^.]{0,20}\b(?:pad|trace|track)"),
    ("turned", r"\b(?:wrong\s+way|backwards?|reversed?|upside\s+down|other\s+way\s+round|180|which\s+way|orientation|polarity|rotated)\b"),
    ("short", r"\b(?:still|again|yet)\b[^.]{0,40}\b(?:short\w*|zero|0\s*(?:ohms?|Ω)|low|beeps?)\b|\bshort\w*\s+(?:is\s+)?(?:still|not\s+gone|remains)"),
    ("bridge", r"\b(?:bridge\w*|blob|two\s+pins|pins?\s+(?:are\s+)?(?:joined|stuck\s+together|connected)|solder\s+between|too\s+much\s+solder)\b"),
    ("lost", r"\b(?:lost|flew|dropped|jumped|disappear\w*|(?:no|not|don't|dont|can't|cannot|cant)\b[^.]{0,25}\b(?:exact|spare|replacement|same|find\s+one|find\s+the\s+part|have\s+(?:one|the\s+part))|out\s+of\s+stock|different\s+value|cracked\s+the)\b"),
    ("iron", r"\b(?:only|just)\b[^.]{0,20}\biron\b|\b(?:no|don't\s+have|without|dont\s+have)\b[^.]{0,12}\bhot\s*air"),
    ("stays", r"\b(?:won'?t|will\s+not|can'?t|cannot|does\s*n[o']?t|not)\b[^.]{0,30}\b(?:come|get|move|budge|lift|melt|remove|slide|off|loose)\b|\bstuck\s+(?:on|down|fast)\b|\bsolder\s+(?:is\s+not|isn'?t|won'?t)\s+melt"),
    ("wets", r"\b(?:won'?t|will\s+not|does\s*n[o']?t|not)\b[^.]{0,20}\b(?:stick|flow|wet|take)\b|\bball(?:s|ing)?\s+up\b|\bcold\s+joint"),
    ("same", r"\b(?:still|no\s+change|nothing\s+changed|same\s+as\s+before|did\s*n'?o?t\s+(?:help|work)|not\s+working)\b"),
)  # fmt: skip


def trouble(text: str) -> str:
    said = text.replace("’", "'")
    return next((name for name, pattern in TROUBLES if re.search(pattern, said, re.I)), "")


def _nearest(job: Job, pad) -> tuple[str, object, float] | None:
    """The closest other pad on the same line that a wire can be soldered to."""
    board, best = job.desk.board, None
    for ref, part in board.parts.items():
        if ref == job.ref:
            continue
        for other in part.pads:
            if other.net != pad.net or not other.net or not other.number:
                continue
            far = math.dist((pad.x, pad.y), (other.x, other.y))
            crowd = 0 if job.desk.kinds[ref] != "chip" else 3  # a chip's leg is hard to solder a wire to
            away = 0 if part.side == job.part.side or other.side == "both" else 6
            if best is None or far + crowd + away < best[3]:
                best = (ref, other, far, far + crowd + away)
    return best[:3] if best else None


def _pad(job: Job, text: str) -> tuple[str, list[dict]]:
    from backend.ai.mend import point, side_of

    desk, part = job.desk, job.part
    numbers = {p.number for p in part.pads if p.number}
    named = [
        m[1].upper()
        for m in re.finditer(r"\b(?:pad|pin|leg)\s*#?\s*([A-Z]?\d{1,2})\b", text, re.I)
        if m[1].upper() in numbers
    ]
    if not named and (nets := _nets(text, desk, [])[0]):
        named = [p.number for p in part.pads if p.net in nets and p.number][:1]
    if not named:  # "the middle leg", "the pad at the top left"
        where = {w.lower() for w in re.findall(r"\b(?:left|right|top|bottom|middle)\b", text, re.I)}
        spots = {p.number: set(side_of(job, p).split()) for p in part.pads if p.number}
        named = [
            n
            for n, at in spots.items()
            if where and where - {"middle"} <= at and ("middle" not in where or len(at) == 1)
        ][:2]
    pads = [next(p for p in part.pads if p.number == n) for n in dict.fromkeys(named)]
    if not pads:
        first = {}
        for p in part.pads:
            if p.number and p.net:
                first.setdefault(p.net, p)
        pads = list(first.values())[:2]
    lines, points = [], []
    for pad in pads[:2]:
        if not pad.net or len(desk.board.nets.get(pad.net, ())) < 2:
            lines.append(
                f"Pad {pad.number} of {job.ref} goes nowhere on this board, so you can do without it.{cite(job.look.part(job.ref))}"
            )
            points.append(point(job.ref, pad))
            continue
        there = _nearest(job, pad)
        if there is None:
            continue
        ref, other, far = there
        lines.append(f"Pad {pad.number} of {job.ref} is on {desk.line(pad.net)}. The nearest place on the same line is {ref} pad {other.number}, "
                     f"about {max(round(far), 1)} mm away.{cite(job.look.net(pad.net))}")  # fmt: skip
        points += [point(job.ref, pad), point(ref, other, "black")]
    which = "" if named else " Say which pad it was, and only that one is shown."
    return (f"A lost pad is not the end of the board. {' '.join(lines)} Glue {job.ref} down if it is loose, then run a thin insulated wire from its "
            f"end to that place.{which} Check with the meter that the wire reads almost 0 Ω from end to end."), points  # fmt: skip


def _short(job: Job, again: dict[str, float], text: str) -> tuple[str, list[dict]]:
    """Which neighbour on the line comes next."""
    from backend.ai.mend import SHORTED, point

    desk = job.desk
    low = [n for n in desk.power if again.get(f"R:{n}", 1e9) < SHORTED]
    said = [n for n in _nets(text, desk, [])[0] if n != desk.model.ground]
    own = [n for n in desk.nets(job.ref) if n in desk.power]
    net = next(iter([*low, *said, *([job.short] if job.short else []), *own]), None) or desk.power[0]
    odds = {r: v for r, m, v in job.rest if m == "short" and net in desk.nets(r)}
    others = [r for r in desk.on(net) if r != job.ref and "short" in desk.modes(r)]
    others.sort(
        key=lambda r: (
            -round(odds.get(r, 0), 2),
            math.dist((desk.board.parts[r].x, desk.board.parts[r].y), (job.part.x, job.part.y)),
        )
    )
    look = job.look.net(net)
    if not others:
        return (
            f"Look for a bridge first: {desk.line(net)} next to ground around {job.ref}.{cite(look)} Keep the power off."
        ), []
    rest = f", then {names(others[1:4])}" if others[1:] else ""
    chance = (
        f" It fits at about {100 * odds[others[0]]:.0f}% now that {job.ref} is ruled out."
        if odds.get(others[0], 0) > 0.05
        else ""
    )
    how = (" To find it without lifting parts, set a bench supply to 1 V and at most 0.5 A on that line, and see which part warms up with a "
           "thermal camera or a drop of alcohol that dries first." if job.tools and "bench_supply" in job.tools else
           " Without a way to see heat, lift one end at a time and measure after each.")  # fmt: skip
    return (f"Then {job.ref} was not the only cause, or a bridge is left behind. Keep the power off. First look between the pads of {job.ref}. If they are "
            f"clean, go on along {desk.line(net)}: {others[0]} is next{rest}.{chance}{cite(look, job.look.part(others[0]))}{how}"), [
                point(r, p) for r in others[:4] for p in desk.board.parts[r].pads if p.net == net][:8]  # fmt: skip


def _rules(job: Job, plan: dict, text: str, again: dict[str, float]) -> tuple[str, str, list[dict]]:
    """(kind of trouble, the help, pads to light up)."""
    from backend.ai.mend import pads_of

    ref, way, what, order = job.ref, job.way, trouble(text), plan["order"]
    mine = pads_of(job)
    grounded = next((p for p in job.part.pads if p.net == job.desk.model.ground and p.number), None)
    if what == "smoke":
        return what, (f"Unplug it now and leave it alone for a few minutes. {safety.HEAT} Then look for the mark, because the part that smoked is the best clue you "
                      f"have. Before any more power, measure ohms from each supply line to ground. {_first_ohms(job)} If {ref} is the one that smoked, check that it "
                      f"sits the right way round.{' ' + order['polarity'] if order['polarity'] else ''}"), mine  # fmt: skip
    if what == "pad":
        return what, *_pad(job, text)
    if what == "short":
        return what, *_short(job, again, text)
    if what == "turned":
        if way == "two" and not order["polarity"]:
            return what, f"{ref} has no plus or minus, so either way round is right.{cite(job.look.part(ref))}", mine
        return what, (f"{order['polarity'] or 'Compare it with the photo you took.'}{cite(job.look.part(ref))} If it already had power the wrong way round, do not "
                      "turn it and use it again: fit a new one, since the inside may be damaged. Then measure ohms to ground before you plug in."), mine  # fmt: skip
    if what == "bridge":
        return what, (f"Add flux, lay clean braid across the joined pins of {ref} and press with the iron for two seconds, then lift both together. If there is no braid, "
                      f"wipe the clean hot tip away from the pins.{' Joints under the part need a short reheat with flux and hot air.' if way == 'hidden' else ''} "
                      f"Afterwards measure between the two pins. {_apart(job)}"), mine  # fmt: skip
    if what == "iron":
        if way == "hidden":
            return what, (f"{ref} has metal under its body, so an iron alone cannot free it. Do not try to pry it.{cite(job.look.part(ref))} Do the checks before the swap "
                          "yourself, then ask a repair cafe or a phone shop to lift it with hot air."), mine  # fmt: skip
        step = next((s for s in _iron_only(job) if s["id"] == "remove"), None)
        return what, f"An iron is enough for this one. {step['detail'] if step else ''}", mine
    if what == "stays":
        sink = (
            f" Pad {grounded.number} joins ground, which carries the heat off, so that is the end that holds.{cite(job.look.net(grounded.net))}"
            if grounded
            else ""
        )
        return what, (f"More heat, not more force.{sink} Melt fresh leaded solder and flux into every joint of {ref}, use the widest tip that fits, and stay on it a few seconds "
                      f"longer. Warming the whole board to about 100 °C from below helps most.{' With an iron only, the metal under it will not let go.' if way == 'hidden' else ''}"), (
                          [p for p in mine if grounded and p["pad"] == grounded.number] or mine)  # fmt: skip
    if what == "lost":
        swaps = " ".join(order["swaps"][:2])
        return (
            what,
            (f"{order['text']} What may stand in: {swaps} An old board of the same kind often has one to take over."),
            mine,
        )
    if what == "wets":
        return what, (f"The pad or the tip is dirty or too cold. Clean the tip, scrub the pads of {ref} with flux and a drop of alcohol, add new flux, and heat pad and part together "
                      "before the solder touches them."), mine  # fmt: skip
    if what == "same":
        return (
            what,
            f"{plan['if_not']['text']} Before that, check the new joints of {ref} once more with the meter.",
            mine,
        )
    return "", "", mine


def _first_ohms(job: Job) -> str:
    spot = next((job.look.spot(f"R:{n}") for n in job.desk.power if f"R:{n}" in job.desk.spots), None)
    return (
        f"On {job.desk.line(spot.nets[0])} a healthy board reads {spot.data['healthy']}.{cite(spot)}"
        if spot and spot.nets
        else ""
    )


def _apart(job: Job) -> str:
    return (
        "Pins on different lines should not beep."
        if job.kind != "fuse"
        else "A good fuse beeps from end to end, so check to ground instead."
    )


def _iron_only(job: Job) -> list[dict]:
    from dataclasses import replace

    from backend.ai import mend

    return mend._steps(replace(job, tools=frozenset({"iron", "tweezers", "braid", "multimeter"})))


def unstick(job: Job, plan: dict, stuck: str, again: dict[str, float], router, view: dict) -> dict:
    """{text, kind, points}. The rules answer the common troubles; a model may answer better, and is checked."""
    text = " ".join(fold(stuck).text.split())
    if offline.refuses(text) or safety.refuse(offline._LOW_VOLTAGE.sub(" ", text)):
        return {"text": safety.MAINS_REFUSAL, "kind": "refused", "points": []}
    text = offline.without_orders(text)[0] or text
    kind, said, points = _rules(job, plan, text, again)
    if not said:
        said = _asked(job, plan, text)
    out = {"text": said, "kind": kind or "other", "points": points}
    if kind == "smoke" or router is None or not router.available or not _may_call():
        return out  # when it smokes, nobody waits for a model
    look = Look(job.desk, Asked(text, "replace", [job.ref]), job.look.readings, job.look.checked)
    look.facts.update(job.look.facts)
    now = plan["now"].get("step")
    step = next((s for s in plan["steps"] if s["id"] == now), None)
    look.asked.text = f"I am replacing {job.ref}{', at the step: ' + step['text'] if step else ''}. {text}"
    try:
        spoken = agent.speak(look, router, view, [], said, budget(job.desk.model.id), lambda: [])
    except Exception:  # noqa: BLE001 - the rules have already answered
        log.exception("help from a model failed")
        return out
    if spoken:
        plan["blocked"] += spoken.blocked
        if spoken.text:
            job.look.facts.update(look.facts)
            if "power off" in said.lower() and "power" not in spoken.text.lower():
                spoken.text += " Keep the power off."
            out |= {"text": spoken.text, "by": spoken.source}
    return out


def _asked(job: Job, plan: dict, text: str) -> str:
    """Anything else goes to the same place as questions, with the step at hand as the subject."""
    from backend.ai.lookup.compose import compose
    from backend.ai.lookup.understand import understand

    asked = understand(text, job.desk, job.ref, None, [])
    step = next((s for s in plan["steps"] if s["id"] == plan["now"].get("step")), None)
    here = (
        f"You are at: {step['text'][:1].lower()}{step['text'][1:]}. {step['detail']}" if step else plan["now"]["text"]
    )
    if asked.off_topic or asked.kind in ("general", "replace") or asked.kind == "what" and asked.pointed:
        web = outside.get_outside().collect(
            outside.get_outside().begin([job.kind, "solder", *re.findall(r"[a-z]{5,}", text.lower())[:3]]), 0.6
        )
        page = (
            f" Others have asked something close to this.{cite(job.look.web(outside.as_fact(web[0])))}" if web else ""
        )
        return f"{here}{' ' + step['caution'] if step and step['caution'] else ''}{page} If that does not cover it, say what you see: a loose pad, a bridge, a reading."
    look = Look(job.desk, asked, job.look.readings, job.look.checked)
    said = compose(look)
    job.look.facts.update(look.facts)
    return capital(said)
