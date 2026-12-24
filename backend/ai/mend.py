"""How to mend one part on one exact board: what to order, how to swap it, and which readings prove it worked.

Everything is worked out from the board file and the solved circuit. A model may only say it better.
"""

from __future__ import annotations

import logging
import math
import re
from collections.abc import Callable
from dataclasses import dataclass, field

from backend.ai import coach
from backend.ai.lookup import agent, prompts
from backend.ai.lookup.answer import SOURCE, _may_call, budget
from backend.ai.lookup.board import Desk, amount, capital, desk_of, farads, lower, names, said_mode
from backend.ai.lookup.compose import MARK, Look, _rating, cite, number, pick_modes
from backend.ai.lookup.understand import Asked
from backend.board.graph import ends_of
from backend.board.parse import Pad
from backend.engine import safety
from backend.engine.draft import ohms_of
from backend.engine.hypotheses import Predictions
from backend.engine.model import OL, show
from backend.engine.planner import confirming_bits
from backend.engine.update import Case, Clue, best_mode, by_part, evidence_bits, posterior

log = logging.getLogger(__name__)
BREAK = "¦"  # keeps the texts apart while their sources are numbered together
SHORTED = 10.0  # ohms: a supply line this close to ground must not be powered
TOOLS = {
    "iron": "a soldering iron", "hot_air": "hot air", "tweezers": "tweezers", "braid": "braid",
    "multimeter": "a multimeter", "bench_supply": "a bench supply",
}  # fmt: skip
_HIDDEN = re.compile(r"QFN|DFN|BGA|LGA|WSON|SON-|WROOM|WROVER|MINI-1|_EP|EP_", re.I)
_THROUGH = re.compile(r"PinHeader|PinSocket|THT|DIP-|Axial|Radial|TO-220|TO-92|_Horizontal|BarrelJack", re.I)
_TWO = ("resistor", "capacitor", "led", "diode", "ferrite", "fuse")
_PLASTIC = ("connector", "switch", "crystal")
_VERDICT = re.compile(
    r"\b(?:shows?|proves?|confirms?|means)\b(?!\s+(?:more|less|about|\d))|\bneeds?\s+(?:replacing|to\s+be\s+replaced|a\s+new)|"
    r"\b(?:must|has\s+to)\s+be\s+replaced|\bis\s+(?:shorted|broken|dead|faulty|bad|burnt|to\s+blame)\b", re.I)  # fmt: skip
_HOLDS_PROGRAM = re.compile(r"ATmega|ATtiny|STM32|ESP32|ESP8266|SAMD|PIC\d|nRF5|flash|W25Q|GD25|24C\d", re.I)


@dataclass
class Job:
    """One part to mend and all that decides how."""

    desk: Desk
    look: Look
    case: Case
    ref: str
    mode: str
    tools: frozenset[str] | None  # None: nobody said
    p: float = 0.0
    evidence: bool = False
    rest: list[tuple[str, str, float]] = field(default_factory=list)  # (part, mode, p) with this part ruled out
    short: str = ""  # a supply line that reads nearly shorted

    @property
    def part(self):
        return self.desk.board.parts[self.ref]

    @property
    def kind(self) -> str:
        return self.desk.kinds[self.ref]

    @property
    def way(self) -> str:
        """How it is soldered: two, legs, fine, hidden, through or socket."""
        name = f"{self.part.footprint} {self.part.value}"
        pads = [p for p in self.part.pads if p.number]
        if _HIDDEN.search(name):
            return "hidden"
        if pads and sum(p.side == "both" for p in pads) >= 0.7 * len(pads) or _THROUGH.search(self.part.footprint):
            return "through"
        if self.kind == "connector":
            return "socket"
        if self.kind == "crystal" and len(pads) > 2:
            return "hidden"
        if len({p.number for p in pads}) <= 2:
            return "two"
        return "fine" if len(pads) > 20 or self.pitch < 0.6 else "legs"

    @property
    def pitch(self) -> float:
        at = [(p.x, p.y) for p in self.part.pads if p.number]
        return min((math.dist(a, b) for i, a in enumerate(at) for b in at[i + 1 :] if a != b), default=9.0)

    @property
    def size(self) -> str:
        m = re.search(r"_(0201|0402|0603|0805|1206|1210|1812|2010|2512)_", self.part.footprint + "_")
        return m[1] if m else ""

    @property
    def reflow(self) -> bool:
        return self.mode.startswith("open") and self.kind == "connector"

    def has(self, tool: str) -> bool:
        return self.tools is None or tool in self.tools


# ---- places on the drawing


def point(ref: str, pad: Pad, lead: str = "red") -> dict:
    return {"part": ref, "pad": pad.number, "net": pad.net, "x": round(pad.x, 3), "y": round(pad.y, 3), "lead": lead}


def pads_of(job: Job, numbers: tuple[str, ...] = ()) -> list[dict]:
    return [point(job.ref, p) for p in job.part.pads if p.number and (not numbers or p.number in numbers)][:40]


def side_of(job: Job, pad: Pad) -> str:
    """Where a pad sits on its part, as somebody looking at that side of the board sees it."""
    part = job.part
    cx, cy = (part.bbox[0] + part.bbox[2]) / 2, (part.bbox[1] + part.bbox[3]) / 2
    dx, dy = pad.x - cx, pad.y - cy
    if part.side == "back":
        dx = -dx
    w, h = max(part.bbox[2] - part.bbox[0], 0.1) / 2, max(part.bbox[3] - part.bbox[1], 0.1) / 2
    across = "right" if dx > 0.25 * w else "left" if dx < -0.25 * w else ""
    down = "bottom" if dy > 0.25 * h else "top" if dy < -0.25 * h else ""
    return f"{down} {across}".strip() or "middle"


def gap(a: tuple, b: tuple) -> float:
    return math.hypot(max(a[0] - b[2], b[0] - a[2], 0), max(a[1] - b[3], b[1] - a[3], 0))


def near(job: Job, reach: float, kinds: tuple[str, ...] = ()) -> list[str]:
    """Parts on the same side within `reach` millimetres, closest first."""
    parts, kindly = job.desk.board.parts, job.desk.kinds
    rows = sorted(
        (gap(job.part.bbox, p.bbox), r)
        for r, p in parts.items()
        if r != job.ref and p.side == job.part.side and (not kinds or kindly[r] in kinds)
    )
    return [r for d, r in rows if d <= reach]


def sinks(job: Job) -> list[Pad]:
    """Pads on a line that spreads over the board, which carries the heat away."""
    desk, out = job.desk, []
    for pad in job.part.pads:
        wide = pad.net and (
            pad.net == desk.model.ground and len(desk.board.nets[pad.net]) >= 8
            or any(t.width >= 1.0 and math.dist((t.x1, t.y1), (pad.x, pad.y)) < 1.5 and t.net == pad.net
                   for t in desk.board.tracks)
        )  # fmt: skip
        if wide and pad.number and pad.number not in {p.number for p in out}:
            out.append(pad)
    return out


# ---- the parts of the plan


def weigh(pred: Predictions, case: Case, ref: str) -> tuple[float, str, bool, list[tuple[str, str, float]]]:
    """How likely this part is, in which way, whether a reading speaks against it, and what is left without it."""
    if ref not in pred.parts:
        return 0.0, "", False, []
    p = posterior(pred, case)
    odds = by_part(pred, p)
    left = 1 - odds[ref]
    rest = [(r, best_mode(pred, p, r), v / left) for r, v in odds.items() if r and r != ref and left > 1e-9]
    bits = evidence_bits(pred, case, ref) if case.clues else []
    odd = bool(case.symptoms) or any(not pred.model.tests[c.test_id].is_healthy(c.value) for c in case.clues)
    spoken = any(b >= 0.5 for b in bits) or odd and odds[ref] >= 0.1
    return odds[ref], best_mode(pred, p, ref), spoken, sorted(rest, key=lambda r: -r[2])


def fault(desk: Desk, ref: str, mode: str) -> str:
    try:
        return said_mode(desk, ref, mode) if mode else "broken"
    except KeyError:
        return "broken"


def _why(job: Job) -> str:
    look, desk, ref = job.look, job.desk, job.ref
    off = [r for r in look.checked.get("rows", []) if r["state"] != "ok"]
    task = f"Its job: {lower(desk.jobs.get(ref) or 'not known from the drawing').rstrip('.')}.{cite(look.part(ref))}"
    if not job.evidence:
        head = (
            f"Nothing measured so far points at {ref}, so this is the plan in case you already know it is bad."
            if off or look.checked.get("rows")
            else f"There are no readings yet, so nothing shows that {ref} is to blame."
        )
        return f"{head} {task}"
    said = []
    for row in off[:2]:
        said.append(f"{capital(desk.label(row['id']))} reads {row['display']}, and a healthy board shows "
                    f"{row['healthy']}.{cite(look.mine(row['id']))}")  # fmt: skip
    fact = desk.fail(ref, job.mode)
    if fact:
        look.fail(ref, job.mode)
    said.append(f"{capital(desk.who(ref))} {fault(desk, ref, job.mode)} would do that{cite(fact, look.suspects())}.")
    return " ".join([*said, task])


def _before(job: Job) -> dict:
    """The check that keeps a good part on the board."""
    pred, desk, ref = job.desk.pred, job.desk, job.ref
    found = []
    if ref in pred.parts:
        p, done = posterior(pred, job.case), {c.test_id for c in job.case.clues}
        for test in pred.model.tests.values():
            if test.id in done or test.type in ("lift", "visual") or test.id not in desk.spots:
                continue
            if test.powered and job.short or not pred.model.touches(test, ref, ref):
                continue
            bits, settles = confirming_bits(pred, p, test.id, ref)
            if bits > 0.5 or settles > 0.15:
                found.append((-bits / test.cost, test.id))
    if job.kind == "fuse" and (
        out := next((n for n in desk.nets(ref) if n != desk.supply["net"] and f"R:{n}" in desk.spots), "")
    ):
        spot = job.look.spot(f"R:{out}")
        return {
            "text": f"A fuse rarely opens for no reason. Before you fit a new one, measure {desk.label(f'R:{out}')}. A healthy "
                    f"board reads {spot.data['healthy']}, and almost nothing means a short behind it must go first.{cite(spot)}",
            "spot": f"R:{out}", "points": list(desk.spots[f"R:{out}"].points),
        }  # fmt: skip
    if found:
        spot = job.look.spot(min(found)[1])
        test = desk.spots[min(found)[1]].test
        broken = desk.fail(ref, job.mode)
        shows = broken is not None and not test.is_healthy(
            broken.data["broken"].get(test.id, desk.spots[test.id].value)
        )
        then = (f"If yours does too, {ref} is probably good, so leave it on." if shows else
                f"If yours does too, {ref} stays under suspicion. If it does not, the fault sits elsewhere, so leave {ref} on.")  # fmt: skip
        return {
            "text": f"First take {lower(desk.label(test.id))}. A healthy board reads {spot.data['healthy']}. {then}{cite(spot)}",
            "spot": test.id, "points": list(desk.spots[test.id].points),
        }  # fmt: skip
    line = job.short
    if line and any(p.net == line for p in job.part.pads):
        alike = [r for r, _, v in job.rest if v > 0.05 and line in desk.nets(r)][:3]
        more = f" {names(alike, last='and')} on the same line would look just the same on a meter." if alike else ""
        return {
            "text": f"Look at {ref} under a magnifier for a crack, a burn or a whisker of solder.{more} So measure the "
                    f"line again as soon as {ref} is off, before you fit anything new.{cite(job.look.net(line))}",
            "spot": f"R:{line}" if f"R:{line}" in desk.spots else None, "points": pads_of(job),
        }  # fmt: skip
    return {
        "text": f"Look at {ref} under a magnifier. A cracked joint or a dull ring round a pin can be cured with flux and "
                f"fresh solder, and then you need no new part.{cite(job.look.seat(ref))}",
        "spot": None, "points": pads_of(job),
    }  # fmt: skip


_WATTS = {"0201": 0.05, "0402": 0.063, "0603": 0.1, "0805": 0.125, "1206": 0.25, "1210": 0.5, "2512": 1.0}


def _order(job: Job) -> dict:
    desk, ref, kind, part = job.desk, job.ref, job.kind, job.part
    look, sums = job.look, job.look.sums(job.ref)
    data = sums.data if sums else {}
    value, foot = desk.value(ref), part.footprint
    case = job.size or re.sub(r"^(CP?|D|L|R|LED|Fuse|Crystal)_", "", foot).split("_")[0].replace("EIA-", "")
    rating, polarity, swaps = "", "", []
    nets = [n for n in desk.nets(ref) if n != desk.model.ground]
    volts = max((desk.volts(n) or 0 for n in nets), default=0)
    first, _ = ends_of(desk.board, ref)
    if kind == "capacitor":
        rating = f"{_rating(volts)} V or more" if volts else "10 V or more"
        size, role = farads(part.value), data.get("role")
        if foot.upper().startswith("CP_") or "tantal" in foot.lower():
            polarity = f"Plus goes on pad {first}, the {side_of(job, part.pad(first))} one, on {desk.line(part.pad(first).net)}."
            rating += ", tantalum or polymer"
            swaps.append("A higher voltage rating in the same case. Never a lower one, since tantalum parts can burn.")
        elif role == "crystal":
            swaps.append(f"Only {value or 'the same value'} of the C0G type, because it trims the crystal.")
        elif role != "delay":
            swaps.append(
                f"X5R or X7R type. Up to about twice {value or 'the value'} is fine, and so is a higher voltage."
            )
        if role == "delay":
            swaps.append("Keep the value, because it sets a delay on this line.")
        if size and size >= 9e-7 and job.size in ("0402", "0603") and "CP_" not in foot:
            swaps.append("In this small size a higher voltage rating keeps more of its value.")
    elif kind == "resistor":
        ohms = desk.facts["resistors"].get(ref) or ohms_of(part.value)
        heat = (data.get("amps") or 0) * (data.get("drop") or 0)
        usual = _WATTS.get(job.size, 0.1)
        rating = f"{usual:g} W, 1%" if heat < usual / 2 else f"{2 * heat:.2g} W or more"
        if "cc" in data:
            swaps.append("Stay at 5.1 kΩ with 1%, because a USB-C charger looks for exactly that.")
        elif ohms:
            swaps.append(
                f"Anything within 5% of {show(ohms, 'Ω')} in this size, or two resistors in a row that add up to it."
            )
    elif kind == "led":
        amps = data.get("amps") or 0
        rating = f"made for {amount(max(amps * 2, 0.005), 'A')} or more"
        swaps.append("Any LED of this size. Red and green light up at a lower voltage than blue or white.")
    elif kind == "diode":
        amps = data.get("amps") or 0
        rating = f"{max(20, round(4 * volts))} V, {amount(max(1.0, 2 * amps), 'A')} or more"
        swaps.append("A Schottky type of the same case with equal or higher volts and amps."
                     if "schott" in part.value.lower() else "The same type with equal or higher volts and amps.")  # fmt: skip
    elif kind == "fuse":
        draw = desk.now.amps.get("supply", 0.0)
        rating = f"same holding current as the old one, {max(6, math.ceil(volts * 1.2))} V or more"
        swaps.append(f"No other current rating. On its own the board draws about {amount(draw, 'A')}, and the fuse has to "
                     "open before a cable gets hot.")  # fmt: skip
    elif kind == "regulator" and ref in desk.regs:
        reg = desk.regs[ref]
        rating = (f"{reg['volts']:g} V out, takes {data.get('in', volts):.0f} V in with room to spare, "
                  f"{amount(reg['limit'], 'A')} or more")  # fmt: skip
        swaps.append(f"Another maker's part only with the same pin order, {reg['volts']:g} V out and less than "
                     f"{data.get('drop', 1):.1f} V of headroom.")  # fmt: skip
    elif kind == "ferrite":
        amps = data.get("amps") or 0
        rating = f"{amount(max(0.2, 2 * amps), 'A')} or more"
        swaps.append(
            "A higher current rating is fine. For a test only, a 0 Ω resistor of this size shows whether the coil was open."
        )
    elif kind == "crystal":
        caps = [farads(desk.board.parts[r].value) for n in nets for r in desk.on(n) if desk.kinds[r] == "capacitor"]
        caps = [c for c in caps if c and c < 1e-9]
        rating = f"load about {caps[0] * 1e12 / 2 + 4:.0f} pF" if caps else ""
        swaps.append(
            "Only the same frequency and case. Check the pad drawing, since two of four pads often do nothing."
        )
    elif kind == "connector":
        maker = re.sub(r"^(USB_C_Receptacle|USB_Micro-B|USB_Mini-B|USB_[AB]|PinHeader|PinSocket)_", "", foot).replace(
            "_", " "
        )
        case = maker or case
        swaps.append("Sockets that look alike have different feet. Compare the pad drawing before you order.")
    elif kind in ("chip", "regulator", "other"):
        swaps.append("Only this exact type, or one whose datasheet shows the same pins.")
        if _HOLDS_PROGRAM.search(f"{part.value} {foot}"):
            swaps.append("A new one comes empty. The program has to be loaded again before the board does its job.")
    if kind in ("led", "diode"):
        pad = part.pad(first)
        polarity = f"The marked end, the cathode, goes on pad {first}, the {side_of(job, pad)} one, on {desk.line(pad.net) if pad.net else 'its own'}."
    elif job.way in ("legs", "fine", "hidden") and any(p.number == "1" for p in part.pads):
        polarity = f"Pin 1 sits at the {side_of(job, part.pad('1'))} of {ref}. The dot or cut corner of the new part goes there."
    if part.side == "back" and polarity:
        polarity += " That is as seen from the back."
    said = look.spare(ref)
    thing = value or {"led": "LED"}.get(kind, "a " + case if kind == "connector" else kind)
    sees = f" It sees about {volts:.1f} V here." if volts and kind in ("capacitor", "diode", "fuse") else ""
    title = "No new part at first" if job.reflow else thing
    return {
        "value": title, "package": case, "rating": rating, "polarity": polarity, "swaps": swaps,
        "text": f"{f'Fresh solder often cures this. If not, order {thing}' if job.reflow else capital(said.data['spare'])}"
                f"{', ' + rating if rating else ''}.{sees}{cite(said, sums)}",
        "note": "Two or three is wise, small parts jump away." if job.size in ("0201", "0402", "0603") else "",
    }  # fmt: skip


def _steps(job: Job) -> list[dict]:
    desk, ref, way, look = job.desk, job.ref, job.way, job.look
    who, mine = desk.who(ref), pads_of(job)
    air = way == "hidden" or way in ("fine", "socket") and job.has("hot_air") and job.tools is not None or (
        way in ("fine", "socket") and job.tools is None)  # fmt: skip
    if way == "legs" and job.tools is not None and not job.has("iron") and job.has("hot_air"):
        air = True
    heat, steps = "hot_air" if air else "iron", []

    def step(id_: str, text: str, detail: str, then: str = "", points=None, caution: str = "", needs=()) -> None:
        steps.append({"id": id_, "text": text, "detail": detail, "points": mine if points is None else points,
                      "caution": caution, "needs": list(needs), "then": then})  # fmt: skip

    seat = look.seat(ref)
    step("off", "Take the power away", "Pull the plug and wait ten seconds, so the capacitors run empty. Work where air moves.",
         "The board is safe to touch with tools now.", points=[],
         caution="If a battery is connected, disconnect it first. Never solder with the power on.")  # fmt: skip
    first = ends_of(desk.board, ref)[0]
    marked = job.kind in ("led", "diode") or job.part.footprint.upper().startswith("CP_")
    mark = first if marked else "1" if any(p.number == "1" for p in job.part.pads) else ""
    looks = f"Pad {mark} is lit on the board: it sits at the {side_of(job, job.part.pad(mark))}." if mark else ""
    even = way == "two" and not marked
    step("photo", f"Find {ref} and take a photo", f"{seat.detail.rstrip('.')}. "
         + (f"{looks} Which way round it sits matters." if not even else "It has no plus or minus, so either way round is right.")
         + cite(seat), "You can always go back to the photo.", points=pads_of(job, (mark,)) if mark and not even else None)  # fmt: skip

    shield = near(job, 8.0 if air else 3.0, _PLASTIC)[:4]
    small = near(job, 1.2)[:4]
    if air and (shield or small):
        who_near = [*shield, *(r for r in small if r not in shield)][:5]
        far = lambda r: gap(job.part.bbox, desk.board.parts[r].bbox)  # noqa: E731
        close = min(far(r) for r in who_near)
        step("shield", f"Cover {names(who_near)}",
             f"They sit within {max(math.ceil(max(far(r) for r in who_near)), 1)} mm of {ref}. Lay heat proof tape or foil "
             f"over them{', since plastic melts long before solder does' if shield else ' so the air does not blow them away'}."
             f"{cite(look.part(who_near[0]))}", "The neighbours are covered.",
             points=[q for r in who_near for q in [point(r, p, 'black') for p in desk.board.parts[r].pads if p.number][:2]],
             caution="" if close > 0.5 else "One of them almost touches. Aim the air away from it.")  # fmt: skip
    warm = [p for p in sinks(job) if p.number]
    grounded = [p for p in warm if p.net == desk.model.ground]
    slow = ""
    if warm:
        pin = names([p.number for p in warm[:3]])
        on = "ground" if grounded else desk.line(warm[0].net)
        slow = f" Pad{'s' if len(warm) > 1 else ''} {pin} join{'' if len(warm) > 1 else 's'} {on}, which soaks up heat, so give {'them' if len(warm) > 1 else 'it'} longer."
    step("flux", f"Put flux on {'every pin' if way not in ('two',) else 'both ends'} of {ref}",
         "Flux lets the solder flow and carries the heat. Add a little fresh leaded solder where you can reach, it melts sooner."
         + slow, "Old solder with flux on it lets go more easily.", points=[point(ref, p) for p in warm][:12] or None, needs=("iron",) if not air else ())  # fmt: skip

    if job.reflow:
        power = [p for p in job.part.pads if p.net == desk.supply["net"]] if ref == desk.supply["part"] else []
        step("reflow", f"Melt each joint of {ref} again",
             "Touch pin and pad together for about two seconds, with a touch of new solder, until it turns shiny and wets both."
             f"{' Start with the lit pads, they bring the power in.' if power else ''}", "Joints that were cracked are whole again.",
             points=[point(ref, p) for p in power] or None, caution="If the socket moves, its feet have let go. Solder those first.",
             needs=("iron",))  # fmt: skip
    else:
        _off(job, step, air, small)
        line = job.short if any(p.net == job.short for p in job.part.pads) else ""
        pads_say = "The pads must be whole, flat and shiny."
        if line and f"R:{line}" in desk.spots:
            spot = look.spot(f"R:{line}")
            step("prove", f"Measure before you fit the new one: {desk.label(f'R:{line}')}",
                 f"With {ref} off, this should climb far above the few ohms you had. A healthy board reads "
                 f"{spot.data['healthy']}.{cite(spot)} If it is still near zero, {ref} was good and the short is elsewhere.",
                 f"If the short is gone, {ref} was the cause. If it stayed, stop here and say you are stuck.",
                 points=list(desk.spots[f'R:{line}'].points), needs=("multimeter",))  # fmt: skip
        step("clean", "Clean the pads", (f"Lay braid on the pads and press gently with the iron until they are flat. {pads_say}"
             if job.has("braid") else f"Wipe the hot tip over each pad with plenty of flux and lift the old solder off. {pads_say}"),
             "Flat pads let the new part sit level.", caution="Lift braid and iron together. Braid that has gone cold tears pads off." if job.has("braid") else "Do not scrape. Bare copper lifts easily.",
             needs=("iron", "braid"))  # fmt: skip
        _fit(job, step, air, mark if not even else "")
    step("look", "Look for bridges", f"Use a magnifier on all sides of {ref}. "
         + (f"Pins are only {job.pitch:.1f} mm apart, so a hair of solder joins them easily." if way in ("legs", "fine", "hidden", "socket")
            else "Solder should climb both ends and not spread to the neighbours."),
         "No bridge to see means it is time for the meter.", needs=())  # fmt: skip
    ohms = [r for r in _after(job) if r["type"] == "resistance" and not r["part"]]
    if ohms:
        spot = look.spot(ohms[0]["id"])
        step("ohms", f"Before power, measure {desk.label(ohms[0]['id'])}",
             f"Healthy is {ohms[0]['healthy']}.{cite(spot)} Anything under about {SHORTED:g} Ω is a short.",
             "No short means it can have power.", points=ohms[0]["points"], needs=("multimeter",),
             caution="Do not plug it in while this reads almost zero.")  # fmt: skip
    step("power", "Plug it in and take the readings below", f"Use a USB port or a charger, and look at {who} for the first seconds.",
         "The readings decide, not the look of the joint.", points=[], caution="Unplug at once if you smell heat. " + safety.HEAT)  # fmt: skip
    for s in steps:
        s["missing"] = [t for t in s["needs"] if not job.has(t)]
    _ = heat
    return steps


def _off(job: Job, step, air: bool, small: list[str]) -> None:
    ref, way = job.ref, job.way
    tear = "Do not pull before every joint is liquid, or the pads come off with the part."
    crowd = (
        f" {names(small[:2])} sit{'s' if len(small[:2]) == 1 else ''} right beside it, so watch the tip."
        if small
        else ""
    )
    gone = f"{ref} is off."
    if way == "two" and not air:
        size = f"At size {job.size} it is about {int(job.size[:2]) * 0.254:.1f} mm long. " if job.size else ""
        both = {"0201", "0402", "0603"} & {job.size}
        how = ("One wide tip with a drop of solder can touch both ends at once. Then push it aside." if both else
               "Melt one end, then the other, back and forth, until it slides off.")  # fmt: skip
        if not job.has("iron") and job.has("hot_air"):
            how = "Blow about 330 °C with little air from 3 cm away until the solder shines, then pick it off."
        step("remove", f"Take {ref} off", f"{size}{how}{crowd}", gone, caution=tear,
             needs=("hot_air",) if not job.has("iron") and job.has("hot_air") else ("iron", "tweezers"))  # fmt: skip
    elif way == "through":
        pins = len({p.number for p in job.part.pads})
        step("remove", f"Take {ref} out", f"It has {pins} pins through the board. Fill one hole with fresh solder, then suck or wick it "
             "empty, and go on pin by pin. Cut a plastic strip apart first if you do not need to save it.", gone,
             caution="If a pin does not move freely, heat it again. Force pulls the metal out of the hole.", needs=("iron", "braid"))  # fmt: skip
    elif air:
        under = (
            " There is metal under it that you cannot reach with an iron, so only hot air or a hot plate lets it go."
            if way == "hidden"
            else ""
        )
        big = job.part.bbox[2] - job.part.bbox[0] > 12
        step("remove", f"Lift {ref} off with hot air", f"Warm the whole area for a minute first, then about 350 °C with little air, moving in circles. "
             f"{'A part this large takes two minutes or more. ' if big else ''}Nudge it: when it floats, lift it straight up.{under}", gone,
             caution=tear, needs=("hot_air", "tweezers"))  # fmt: skip
    elif way == "legs":
        tab = max(job.part.pads, key=lambda p: p.w * p.h)
        wide = tab.w * tab.h > 3 * min(p.w * p.h for p in job.part.pads)
        step("remove", f"Take {ref} off", ("Flood the small legs with solder so one blob joins them, then "
             + (f"heat the wide pad {tab.number} and the blob in turn" if wide else "heat both sides in turn")
             + f" until the part slides.{crowd}"), gone, caution=tear, needs=("iron", "tweezers"))  # fmt: skip
    else:
        step("remove", f"Take {ref} off", f"With only an iron, cut the legs close to the body with a sharp blade or fine cutters, lift "
             f"the body away, then wipe the legs off the pads one by one.{crowd}", gone,
             caution="Cut with light strokes. A slip goes through the tracks beside the pads. The old part cannot be used again.",
             needs=("iron", "tweezers"))  # fmt: skip


def _fit(job: Job, step, air: bool, mark: str) -> None:
    ref, way = job.ref, job.way
    turn = f" Pad {mark} is lit: the mark on the new part goes there." if mark else ""
    points = pads_of(job, (mark,)) if mark else None
    if way == "two" and (job.has("iron") or not job.has("hot_air")):
        step("fit", f"Solder the new {ref}", f"Put a little solder on one pad, hold the part on it and melt that joint. Then solder the "
             f"other end.{turn}", "It should sit flat, with solder up both ends.", points, needs=("iron", "tweezers"))  # fmt: skip
    elif way == "through":
        step("fit", f"Solder the new {ref}", "Push it in flat, solder one pin, check that it stands straight, then do the rest.",
             "Each joint should look like a small shiny cone.", points, needs=("iron",))  # fmt: skip
    elif air:
        step("fit", f"Set the new {ref} down", f"Put a thin, even layer of solder and fresh flux on the pads, lay the part in place and warm "
             f"it as before until it drops and pulls itself straight.{turn}", "It lines itself up when all pads melt together.", points,
             caution="Too much solder under the part makes bridges you cannot see." if way == "hidden" else "", needs=("hot_air", "tweezers"))  # fmt: skip
    else:
        step("fit", f"Solder the new {ref}", f"Line up all legs, fix two opposite corners, look again, then draw a small drop of solder "
             f"along each row with plenty of flux.{turn}", "All legs lie flat on their pads.", points, needs=("iron", "tweezers"))  # fmt: skip


def _after(job: Job) -> list[dict]:
    """The readings that prove it: ohms first, then the odd ones again, then the lines this part feeds."""
    from backend.api import views
    from backend.api.bench import spot_view

    desk, ref = job.desk, job.ref
    rows = {r["id"]: r for r in job.look.checked.get("rows", [])}
    mine = [n for n in desk.nets(ref) if n != desk.model.ground]
    if ref in desk.regs:
        mine.sort(key=lambda n: n != desk.regs[ref]["out"])
    mine.sort(key=lambda n: n not in desk.power)
    lines = [n for n in mine if n in desk.power][:2] or mine[:1]
    wanted = [i for i, r in rows.items() if r["state"] != "ok"]
    wanted += [f"R:{ref}"] if job.kind in ("resistor", "ferrite", "fuse") else [f"D:{ref}"]
    wanted += [f"C:{ref}", *(f"R:{n}" for n in lines), *(f"V:{n}" for n in lines)]
    down = desk.power if ref == desk.supply["part"] or job.kind in ("fuse", "ferrite", "diode") else []
    wanted += [f"V:{n}" for n in down if any(s[0] == ref for s in desk.path(n))][:2]
    found = [i for i in dict.fromkeys(wanted) if i in desk.spots]
    off = [i for i in found if not desk.spots[i].test.powered][:3]
    on = [i for i in found if desk.spots[i].test.powered][:3]
    out = []
    for i in [*off, *on]:
        spot = desk.spots[i]
        view = spot_view(desk.model, spot)
        keep = ("id", "type", "label", "how", "powered", "unit", "net", "part", "points", "healthy", "why")
        out.append({k: view[k] for k in keep} | {"was": rows[i]["display"] if i in rows else "",
                                                 "healthy": views.healthy_text(spot.test)})  # fmt: skip
    return out


def _if_not(job: Job) -> dict:
    desk, rest = job.desk, [r for r in job.rest if r[2] >= 0.05][:3]
    if not job.evidence or not rest:
        return {
            "text": "If the readings stay wrong, put them on the readings slip. They decide where to look next.",
            "parts": [],
        }
    ref, mode, p = rest[0]
    fact = job.look.fail(ref, mode)
    more = f" After that, {names([r for r, *_ in rest[1:]], last='or')}." if rest[1:] else ""
    return {"text": f"With {job.ref} ruled out, {desk.who(ref)} {fault(desk, ref, mode)} fits best, at about "
                    f"{100 * p:.0f}%.{cite(fact, job.look.part(ref))}{more}",
            "parts": [{"part": r, "p": round(v, 3)} for r, _, v in rest]}  # fmt: skip


def lacking(job: Job, steps: list[dict]) -> dict | None:
    """What the job needs that is not on the bench."""
    short = list(dict.fromkeys(t for s in steps for t in s["missing"] if t != "tweezers" or not job.has("iron")))
    if job.tools is None or not short:
        return None
    if "hot_air" in short and job.has("iron") and job.way == "hidden":
        said = (f"{job.ref} has joints under its body, so an iron alone cannot take it off. A repair cafe or a phone shop "
                "with hot air can do it in minutes. You can still do the checks before and after yourself.")  # fmt: skip
    elif "iron" in short and "hot_air" not in short or not job.tools:
        said = f"This job needs {names([TOOLS[t] for t in short])}. You can do all the checks now and take the board to a repair cafe for the swap."
    else:
        said = f"You will also need {names([TOOLS[t] for t in short])}."
    return {"text": said, "tools": short}


def _now(job: Job, steps: list[dict], after: list[dict], done: list[str], again: dict[str, float]) -> dict:
    """What the last thing they did means, and what is next."""
    desk = job.desk
    left = next((s for s in steps if s["id"] not in done), None)
    last = next((s for s in reversed(steps) if s["id"] in done), None)
    judged = [(desk.spots[a["id"]], again[a["id"]]) for a in after if a["id"] in again]
    bad = [(s, v) for s, v in judged if not s.test.is_healthy(v)]
    if bad:
        spot, value = bad[-1]
        shorted = spot.test.unit == "Ω" and not spot.part and value < SHORTED and spot.net in desk.power
        then = "Keep the power off." if shorted else "Check the new joints first, then look further."
        return {"text": f"{capital(desk.label(spot.test.id))} reads {show(value, spot.test.unit)} and should be "
                        f"{job.look.spot(spot.test.id).data['healthy']}, so it is not mended yet. {then}"
                        f"{cite(job.look.spot(spot.test.id))} {_if_not(job)['text']}",
                "step": None, "state": "bad"}  # fmt: skip
    if judged and len(judged) == len(after):
        return {"text": f"All {len(after)} readings are healthy with the new {job.ref}. See if the board does its job again, "
                        "and that is the proof.", "step": None, "state": "good"}  # fmt: skip
    if judged:
        spot, value = judged[-1]
        todo = next(a for a in after if a["id"] not in again)
        return {"text": f"{show(value, spot.test.unit)} is healthy there.{cite(job.look.spot(spot.test.id))} Next, "
                        f"{lower(desk.label(todo['id']))}.", "step": None, "state": "good"}  # fmt: skip
    if left is None:
        return {
            "text": "The work is done. Now take the readings, because only the meter can say.",
            "step": None,
            "state": "go",
        }
    lead = f"{last['then']} " if last else ""
    return {"text": f"{lead}Next: {lower(left['text'])}.", "step": left["id"], "state": "go"}


# ---- putting it together


def _ranked(pred: Predictions, case: Case) -> list[dict]:
    from backend.api.views import word

    p = posterior(pred, case)
    odds = sorted(((v, r) for r, v in by_part(pred, p).items() if r and v >= 0.02), reverse=True)[:4]
    return [{"part": r, "p": v, "word": word(v, len(case.clues)), "label": pred.model.fault_label(r, best_mode(pred, p, r))}
            for v, r in odds]  # fmt: skip


def job_for(pred: Predictions, ref: str, mode: str, readings: dict[str, float], symptoms: list[str],
            tools: list[str] | None, checked: dict, case: Case | None = None) -> Job:  # fmt: skip
    desk = desk_of(pred)
    clues = tuple(Clue(i, v) for i, v in readings.items() if i in desk.spots and desk.spots[i].listed)
    if case is not None:
        checked = checked | {"suspects": _ranked(pred, case)}
    else:
        case = Case(tuple(s for s in symptoms if s in pred.model.symptoms), clues)
    p, best, spoken, rest = weigh(pred, case, ref)
    ways = desk.modes(ref)
    if mode not in ways and not mode.startswith("open"):
        mode = best if spoken and best else (pick_modes(desk, ref, "") or [best])[0] if ways else best
    held = None if tools is None else frozenset(t for t in tools if t in TOOLS)
    look = Look(desk, Asked(f"How do I replace {ref}?", "replace", [ref]), readings, checked)
    low = [n for n in desk.power if readings.get(f"R:{n}", OL) < SHORTED]
    return Job(desk, look, case, ref, mode, held, p, spoken, rest, next(iter(low), ""))


def draft(job: Job, done: list[str], again: dict[str, float]) -> dict:
    from backend.api.views import word

    steps, after = _steps(job), _after(job)
    percent = round(100 * job.p)
    act = "Resolder" if job.reflow else "Replace"
    if job.kind == "switch" and job.mode == "stuck":
        act = "Free or replace"
    plan = {
        "part": job.ref, "mode": job.mode, "way": job.way,
        "title": f"{act} {job.desk.who(job.ref)}" + (
            f", {'' if job.p >= 0.5 else 'if it is '}{fault(job.desk, job.ref, job.mode)}" if job.evidence else ""),
        "why": _why(job),
        "sure": {"word": word(job.p, len(job.case.clues)) if job.evidence else "not shown yet", "percent": percent},
        "before": _before(job), "order": _order(job), "steps": steps, "after": after, "if_not": _if_not(job),
        "power_off": (f"{capital(job.desk.line(job.short))} is almost joined to ground. Keep the power off until that short "
                      "is gone.") if job.short else "",
        "lacking": lacking(job, steps), "now": _now(job, steps, after, done, again), "help": None, "blocked": [],
    }  # fmt: skip
    return plan


def _texts(plan: dict) -> list[tuple[dict, str]]:
    """Every place in the plan whose words carry sources."""
    spots = [
        (plan, "why"),
        (plan["before"], "text"),
        (plan["order"], "text"),
        (plan["if_not"], "text"),
        (plan["now"], "text"),
    ]
    spots += [(s, "detail") for s in plan["steps"]]
    return spots + ([(plan["help"], "text")] if plan["help"] else [])


def finish(plan: dict, look: Look, source: str) -> dict:
    where = _texts(plan)
    text, cites = number(f" {BREAK} ".join(box[key] for box, key in where), look.facts)
    for (box, key), said in zip(where, text.split(BREAK), strict=True):
        box[key] = said.strip()
    return plan | {"cites": cites, "source": source}


def _reword(job: Job, plan: dict, router, view: dict) -> str:
    """The model says the reason and the hands-on steps better. Any doubt keeps the first wording."""
    look = job.look
    rows = {i: f for i, f in enumerate(look.facts.values(), 1)}
    keep = {s["id"]: s for s in plan["steps"] if s["id"] in ("remove", "clean", "fit", "reflow")}
    boxes = {"why": (plan, "why"), **{k: (s, "detail") for k, s in keep.items()}}
    have = "all usual tools" if job.tools is None else names([TOOLS[t] for t in sorted(job.tools)]) or "no tools yet"
    given = {k: MARK.sub("", box[key]) for k, (box, key) in boxes.items()}
    reply = router.ask(prompts.mend(plan["title"], have, given), ("why",), case_id=budget(look.desk.model.id),
                       purpose="mend", until=router.new_deadline(agent.seconds()), size="small")  # fmt: skip
    if reply is None:
        return ""
    checker, changed = agent.Checker(look, view), False
    for key, (box, slot) in boxes.items():
        new = reply.data.get(key)
        new = prompts.tidy(new) if isinstance(new, str) else ""
        if not new or new == given[key]:
            continue
        reasons = faults(new, given[key], checker, rows)
        if key == "why" and _VERDICT.search(new) and not _VERDICT.search(given[key]):
            reasons.insert(0, f"It calls {job.ref} broken. The readings only make that {round(100 * job.p)}% likely.")
        if reasons:
            plan["blocked"].append({"text": new[:400], "reasons": reasons[:3]})
            continue
        box[slot] = new + "".join(f" {m[0]}" for m in dict.fromkeys(MARK.finditer(box[slot])))
        changed = True
    return reply.source if changed else ""


def faults(new: str, old: str, checker: agent.Checker, rows: dict) -> list[str]:
    """Why a new wording may not stand in for the old one."""
    figures = [set(re.findall(r"\d+(?:\.\d+)?", t)) for t in (old, new)]
    refs = [set(re.findall(r"\b[A-Z]{1,3}\d+\b", t)) for t in (old, new)]
    out = []
    if extra := figures[1] - figures[0]:
        out.append(f"It adds the number {sorted(extra)[0]}, which nothing here gives.")
    if refs[1] - refs[0]:
        out.append(f"It brings in {sorted(refs[1] - refs[0])[0]}, which this step is not about.")
    if len(new.split()) > 1.6 * len(old.split()) + 12:
        out.append("It is longer than the step it should explain.")
    if len(new.split()) < 0.45 * len(old.split()) or not refs[0] <= refs[1]:
        out.append("It leaves out part of the step.")
    warns = [w for w in ("not", "never", "until", "before") if re.search(rf"\b{w}\b", old, re.I)]
    if warns and not re.search(r"\b(?:not|never|no|until|before|avoid|only|without|once|when|don't)\b", new, re.I):
        out.append("It drops the warning.")
    for sentence in agent.sentences(new):
        out += [r for r in checker.problems(sentence, rows) if not r.startswith(("The evidence does not give",))]
    return list(dict.fromkeys(out))


def mend(pred: Predictions, view: dict, ref: str, mode: str, readings: dict[str, float], symptoms: list[str],
         tools: list[str] | None, done: list[str], stuck: str, again: dict[str, float],
         check: Callable[[dict[str, float], list[str]], dict], words: bool = True, case: Case | None = None) -> dict:  # fmt: skip
    from backend.ai import unstick

    checked = check(readings, symptoms) if readings or symptoms else {}
    job = job_for(pred, ref, mode, readings, symptoms, tools, checked, case)
    plan = draft(job, done, again)
    router, said_by = coach.get_router(), ""
    if stuck:
        plan["help"] = unstick.unstick(job, plan, stuck, again, router if words else None, view)
        said_by = plan["help"].pop("by", "")
    elif words and router.available and _may_call():
        try:
            said_by = _reword(job, plan, router, view)
        except Exception:  # noqa: BLE001 - the worked out plan is complete without it
            log.exception("rewording the repair failed")
    return finish(plan, job.look, f"{said_by}, then checked" if said_by else SOURCE)
