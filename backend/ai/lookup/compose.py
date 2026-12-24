"""The answer without a language model: look up what this question needs, then say it in a few plain sentences."""

from __future__ import annotations

import re
from collections import OrderedDict
from collections.abc import Callable

from backend.ai import partner
from backend.ai.text import quantities
from backend.board.graph import probe_point
from backend.engine import safety
from backend.engine.draft import ohms_of, volts_of
from backend.engine.model import OL, show
from backend.engine.spots import judge

from .board import WARM, Desk, Fact, amount, capital, farads, lower, names, plural, said_mode, watts
from .understand import Asked

MARK = re.compile(r"\s*⟦(.+?)⟧")
_TENS = ("no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve")


def count(n: int) -> str:
    return _TENS[n] if n < len(_TENS) else str(n)


class Look:
    """One question at the desk: what has been looked up so far, and in what order."""

    def __init__(self, desk: Desk, asked: Asked, readings: dict[str, float], checked: dict):
        self.desk, self.asked, self.readings, self.checked = desk, asked, readings, checked
        self.facts: OrderedDict[str, Fact] = OrderedDict()
        self.steps: list[str] = []
        self.alarm = False  # the answer is a fixed warning

    def add(self, fact: Fact | None, step: str = "") -> Fact | None:
        if fact is not None:
            self.facts.setdefault(fact.key, fact)
            if step and step not in self.steps:
                self.steps.append(step)
        return fact

    # ---- lookups, each with the line that tells the person what was done

    def part(self, ref: str) -> Fact:
        return self.add(
            self.desk.part(ref),
            f"Looked up {ref} and its {count(len(self.desk.nets(ref)))} lines"
            if len(self.desk.nets(ref)) != 1
            else f"Looked up {ref}",
        )

    def net(self, net: str) -> Fact:
        fact = self.desk.net(net)
        return self.add(fact, f"Listed the {len(fact.data['refs'])} parts on {self.desk.line(net)}")

    def spot(self, spot_id: str) -> Fact | None:
        return self.add(
            self.desk.spot(spot_id),
            f"Worked out {self.desk.label(spot_id)} on a healthy board" if spot_id in self.desk.spots else "",
        )

    def trace(self, net: str) -> Fact | None:
        fact = self.desk.trace(net)
        n = len(fact.data["steps"]) if fact else 0
        return self.add(
            fact, f"Traced {self.desk.line(net)} back to the power input through {count(n)} part{'' if n == 1 else 's'}"
        )

    def sums(self, ref: str) -> Fact | None:
        return self.add(self.desk.sums(ref), f"Worked out the numbers for {ref} from the solved circuit")

    def fail(self, ref: str, mode: str, size: float | None = None, label: str = "") -> Fact | None:
        return self.add(self.desk.fail(ref, mode, size), label or f"Simulated {ref} {said_mode(self.desk, ref, mode)}")

    def seat(self, ref: str) -> Fact:
        return self.add(self.desk.seat(ref), f"Found {ref} on the drawing")

    def spare(self, ref: str) -> Fact:
        return self.add(self.desk.spare(ref), f"Read the size and value of {ref} from the board file")

    def about(self) -> Fact:
        return self.add(self.desk.about(), "Read where this design comes from")

    def web(self, fact: Fact) -> Fact:
        return self.add(fact, "Searched Electronics Stack Exchange")

    def mine(self, spot_id: str) -> Fact | None:
        """One of the person's own readings, judged."""
        row = next((r for r in self.checked.get("rows", []) if r["id"] == spot_id), None)
        if row is None:
            return None
        spot = self.desk.spots[spot_id]
        state = {"ok": "fits a healthy board", "low": "is too low", "high": "is too high"}[row["state"]]
        say = (
            f"Your reading of {self.desk.label(spot_id)} is {row['display']}; healthy is {row['healthy']}. "
            f"It {state}. {row['note']}"
        )
        n = len(self.checked["rows"])
        return self.add(
            Fact(
                f"mine:{spot_id}",
                "reading",
                f"Your reading: {row['label']}",
                f"{row['display']}, healthy is {row['healthy']}",
                say,
                (spot.part,) if spot.part else (),
                (spot.net,) if spot.net else (),
                data=row,
            ),
            f"Held your {f'{count(n)} readings' if n > 1 else 'reading'} against a healthy board",
        )

    def suspects(self) -> Fact | None:
        found = [s for s in self.checked.get("suspects", []) if s["part"]]
        if not found:
            return None
        rows = "; ".join(f"{s['label']}: {100 * s['p']:.0f}% ({s['word']})" for s in found)
        lead = found[0]
        near = tuple(s["part"] for s in found)
        after = self.checked.get("next")
        say = f"Weighing the readings and symptoms: {rows}." + (
            f" Best next reading: {lower(after['label'])}." if after else ""
        )
        return self.add(
            Fact(
                "suspects",
                "simulation",
                "Suspects weighed",
                f"{lead['label']}: {100 * lead['p']:.0f}%",
                say,
                near,
                data={"found": found, "next": after},
            ),
            "Weighed the suspects against what you see",
        )


def place(desk: Desk, spot_id: str) -> str:
    """Where a reading was taken, after its value: "2.10 V on the 3.3 V rail"."""
    said = desk.label(spot_id)
    for a, b in (
        ("the voltage ", ""),
        ("ohms to ground from", "to ground from"),
        ("ohms ", ""),
        ("the diode check on", "in the diode check on"),
        ("the joint inside", "through the joint inside"),
    ):
        if said.startswith(a):
            return b + said[len(a) :]
    return "at " + said


def good(healthy: str) -> str:
    """A healthy range that more words can follow."""
    return healthy + "," if ", or " in healthy else healthy


def odds(found: list[dict]) -> list[str]:
    return [f"{s['label']} ({100 * s['p']:.0f}%)" for s in found]


def an(thing: str) -> str:
    first = thing[:1]
    vowel = first in "AEFHILMNORSX" if re.match(r"[A-Z][A-Z0-9]", thing) else first.lower() in "aeio"
    return f"{'an' if vowel else 'a'} {thing}"


def cite(*facts: Fact | None) -> str:
    return "".join(f" ⟦{f.key}⟧" for f in facts if f is not None)


def number(text: str, facts: dict[str, Fact]) -> tuple[str, list[dict]]:
    """Turn the marks into [1], [2] in order of use, and list what they stand for."""
    order: list[str] = []

    def mark(m: re.Match) -> str:
        if m[1] not in facts:
            return ""
        if m[1] not in order:
            order.append(m[1])
        return f" [{order.index(m[1]) + 1}]"

    text = MARK.sub(mark, text)
    text = re.sub(r"([.!?;,])((?: \[\d+\])+)", r"\2\1", text)  # the mark goes before the full stop
    return " ".join(text.split()), [cited(i, facts[k]) for i, k in enumerate(order, 1)]


def cited(n: int, f: Fact) -> dict:
    return {
        "n": n,
        "kind": f.kind,
        "label": f.label[:120],
        "detail": f.detail[:240],
        "url": f.url,
        "parts": list(f.parts),
        "nets": list(f.nets),
    }


# ---- pieces of sentences


def job(desk: Desk, ref: str) -> str:
    """U1 is the voltage regulator. It turns 5 V into 3.3 V."""
    text = desk.jobs.get(ref, "").strip()
    if not text:
        return f"{ref} is a {desk.kinds[ref]} the design file does not explain."
    lead = "is " if re.match(r"(?:The|A|An|Two|Three|Six)\b", text) else ""
    if m := re.match(r"With ([^,]+), (.+)", text):
        return f"With {m[1]}, {ref} {m[2].rstrip('.')}."
    return f"{ref} {lead}{lower(text).rstrip('.')}."


def move(desk: Desk, f: Fact) -> str:
    """The voltages that change in a simulation, as one clause."""
    d = f.data
    rails = d["rails"] or d["moved"][:2]
    gone = [m for m in rails if m[2] < 0.35 and m[1] > 0.6]
    low = [m for m in rails if m not in gone and m[2] < m[1]]
    if len(rails) > 2 and len(rails) == len(desk.power) and not any(m[2] > m[1] for m in rails):
        first = rails[0]
        gone, low, rails = [], [], []
        lead = [
            "every supply on the board falls to nothing"
            if first[2] < 0.35
            else f"every supply on the board collapses with {desk.line(first[0])} down to {first[2]:.2f} V"
        ]
    else:
        lead = []
    high = [m for m in rails if m[2] > m[1]]
    said = lead
    if len(gone) == 1:
        said.append(f"{desk.line(gone[0][0])} falls from {gone[0][1]:.2f} V to {gone[0][2]:.2f} V")
    elif gone:
        most = max(m[2] for m in gone)
        said.append(
            f"{names([desk.line(m[0]) for m in gone])} {'both' if len(gone) == 2 else 'all'} fall "
            f"to {'nothing' if most < 0.05 else f'{most:.2f} V or less'}"
        )
    if low:
        said.append(names([f"{desk.line(n)} drops to {b:.2f} V" for n, _, b in low[:3]]))
    if high:
        said.append(names([f"{desk.line(n)} climbs from {a:.2f} V to {b:.2f} V" for n, a, b in high[:3]]))
    said += [f"{h} pin {p} goes from {a:.2f} V to {b:.2f} V" for h, p, a, b in d["pins"][:2]]
    for ref, _, on in d["lights"][:2]:
        said.append(f"{desk.who(ref)} {'comes on' if on else 'goes dark'}")
    before, after = d["amps"]
    if after > 0.3 and after > 2 * before:
        top = after > 0.95 * desk.supply["limit"]
        said.append(
            f"the current from the supply jumps "
            f"to {amount(after, 'A')}{', about where a charger cuts out' if top else ''}"
        )
    if not said and (turned := next((t for t in d["odd"] if t.endswith("@flip")), None)):
        v = d["broken"][turned]
        said.append(
            f"nothing changes with the plug one way up, but turned "
            f"over {desk.line(turned[2:].removesuffix('@flip'))} drops to {v:.2f} V"
        )
    return names(said)


def notice(f: Fact) -> str:
    seen = [re.sub(r"\bI\b", "you", re.sub(r"\bmy\b", "your", lower(s))) for s in f.data["seen"]]
    return f"What you would notice: {'; '.join(seen[:3])}." if seen else ""


def telltale(desk: Desk, f: Fact, known: tuple[str, ...] = ()) -> str:
    """The unpowered reading that shows this fault best: on the part itself when there is one."""
    odd, tests = [t for t in f.data["odd"] if not t.startswith("V:") and t not in known], desk.model.tests
    if not odd:
        return ""
    ref = f.parts[0]
    best = next((t for t in odd if t.partition(":")[2] == ref), None) or next(
        (t for t in odd if t.startswith("R:")), odd[0]
    )
    return f"{desk.label(best)} would read {show(f.data['broken'][best], tests[best].unit)}"


def touch(desk: Desk, net: str) -> str:
    """The easiest pad on a line to rest a probe on."""
    try:
        ref, pad = probe_point(desk.board, net)
    except (KeyError, StopIteration, ValueError):
        return ""
    if desk.kinds[ref] == "chip":
        return ""
    return f"pad {pad.number} of {ref}" if len(desk.board.parts[ref].pads) > 1 else ref


def main_net(desk: Desk, ref: str) -> str | None:
    """The line this part matters most to: what a regulator makes, or the supply a part sits on."""
    if ref in desk.model.feeds and ref in desk.regs:
        return desk.regs[ref]["out"]
    if ref == desk.supply["part"]:
        return desk.supply["net"]
    nets = [n for n in desk.nets(ref) if n != desk.model.ground]
    live = [n for n in nets if n in desk.power]
    return (live or [n for n in nets if desk.volts(n)] or nets or [None])[0]


def pick_modes(desk: Desk, ref: str, wanted: str) -> list[str]:
    """How the person means "fails", in ways the circuit model knows."""
    have = desk.modes(ref)
    if not wanted:
        return have[:2]
    near = {
        "dead": ("dead", "open", "short"),
        "open": ("open", "dead"),
        "short": ("short",),
        "wrong": ("wrong",),
        "through": ("through",),
        "stuck": ("stuck",),
    }[wanted]
    for mode in near:
        for h in have:
            if h == mode or h.startswith(mode + "_"):
                return [h, *[x for x in have if x.startswith(mode + "_") and x != h][:1]]
    return []


# ---- one answer for each sort of question


def _unknown(look: Look) -> str:
    desk, name = look.desk, look.asked.unknown[0]
    letters = re.match(r"[A-Z]+", name)[0]
    same = sorted(
        (r for r in desk.board.parts if re.fullmatch(rf"{letters}\d+", r)), key=lambda r: int(re.sub(r"\D", "", r))
    )
    fact = look.about()
    if letters in ("GPIO", "IO", "PA", "PB", "PC", "PD", "D", "A") and not same:
        like = [n.strip("/") for n in desk.board.nets if re.search(rf"^/?{letters}\d+$", n)]
        like.sort(key=lambda n: int(re.sub(r"\D", "", n)))
        return f"This board has no line called {name}.{cite(fact)} " + (
            f"It does have {names(like, 8)}." if like else ""
        )
    if not same:
        return f"There is no {name} on this board, and no other part whose name starts with {letters}.{cite(fact)}"
    listed = names(same) if len(same) < 5 else f"{same[0]} to {same[-1]}"
    return (
        f"There is no {name} on this board.{cite(fact)} The names that start with {letters} "
        f"are {listed}. Check the print next "
        "to the part, because small letters are easy to misread."
    )


def _own(look: Look, refs: list[str], nets: list[str]) -> str:
    """What the person already measured about these places, when it is off."""
    for row in look.checked.get("rows", []):
        spot = look.desk.spots[row["id"]]
        if row["state"] != "ok" and (spot.part in refs or spot.net in nets):
            return (
                f"You measured {row['display']} {place(look.desk, row['id'])}, and healthy "
                f"is {row['healthy']}.{cite(look.mine(row['id']))}"
            )
    return ""


def _what_part(look: Look, ref: str) -> str:
    desk = look.desk
    kind, fact = desk.kinds[ref], look.part(ref)
    pin = next((p for r, p in look.asked.pins if r == ref), None)
    asked_pin = re.search(rf"\bpin\s+(\w+)\s+(?:of|on)\s+{ref}\b|\b{ref}\s+pin\s+(\w+)", look.asked.text, re.I)
    if asked_pin and not pin:
        have = list(dict.fromkeys(p.number for p in desk.board.parts[ref].pads if p.number))
        return f"{ref} has no pin {asked_pin[1] or asked_pin[2]}. Its pins are named {names(have, 8)}.{cite(fact)}"
    if pin:
        net = desk.board.parts[ref].pad(pin).net
        if not net:
            return f"Pin {pin} of {ref} is not connected to anything on this board.{cite(fact)}"
        spot = look.spot(f"V:{ref}.{pin}") or look.spot(f"V:{net}")
        volts = f" A healthy board reads {spot.data['healthy']} there.{cite(spot)}" if spot else ""
        others = [desk.who(r) for r in desk.on(net) if r != ref]
        if net == desk.model.ground:
            return (
                f"Pin {pin} of {ref} is ground, the return path for everything.{cite(fact)} Rest your black "
                f"probe there."
            )
        return f"Pin {pin} of {ref} is {desk.line(net)}.{cite(fact)}{volts} The same line goes to {names(others, 4)}."
    said = [job(desk, ref) + cite(fact)]
    sums = look.sums(ref)
    if value := desk.value(ref):
        if kind in ("chip", "regulator"):
            said[0] = said[0].replace(f"{ref} ", f"{ref} ({value}) ", 1)
    if kind == "chip":
        live = [n for n in desk.nets(ref) if n in desk.power]
        if live:
            said.append(
                f"It runs from {names([desk.line(n) for n in live])}, so "
                f"check {'that' if len(live) == 1 else 'those'} before you doubt the chip.{cite(sums)}"
            )
    elif sums:
        said.append(_sum_words(desk, ref, sums) + cite(sums))
    elif kind == "connector":
        live = [n for n in desk.nets(ref) if n in desk.power]
        if live:
            said.append(
                f"It carries {names([f'{desk.line(n)} ({desk.volts(n) or 0:.2f} V)' for n in live])}, plus ground."
            )
    modes = desk.modes(ref)
    if modes and (f := look.fail(ref, modes[0])) and (f.data["moved"] or f.data["pins"]):
        verb = {"open": "comes loose or breaks", "short": "shorts inside", "dead": "dies", "stuck": "sticks"}
        word = "loses the joint on that pin" if modes[0].startswith("open_") else verb.get(modes[0], "fails")
        said.append(f"If it {word}, {move(desk, f)}.{cite(f)}")
    elif modes and f and f.data["seen"]:
        said.append(f"If it fails, no steady voltage changes, but {lower(f.data['seen'][0])}.{cite(f)}")
    return " ".join([*said, _own(look, [ref], [])]).strip()


def _sum_words(desk: Desk, ref: str, sums: Fact) -> str:
    """The sums, shorter than the full finding when the job has been told already."""
    d, kind = sums.data, desk.kinds[ref]
    if kind == "regulator":
        heat = (
            f"at about {amount(d['amps'], 'A')} it burns {watts(d['watts'])} as heat"
            if d["amps"] > 0.002
            else ("a bare board hardly loads it")
        )
        return f"It takes in {d['in']:.2f} V and gives out {d['out']:.2f} V, and {heat}."
    if d.get("role") in ("reserve", "fast"):
        others = d["others"]
        size = f"At {desk.value(ref)} it "
        work = "is a small store that covers sudden dips" if d["role"] == "reserve" else "answers the very fast dips"
        return (
            size
            + work
            + (f", together with {names(others, 5)}." if others else ", and it is the only one on that line.")
        )
    return sums.text


def _what_net(look: Look, net: str) -> str:
    desk, fact = look.desk, look.net(net)
    refs = fact.data["refs"]
    if net == desk.model.ground:
        return (
            f"Ground is the way back for every current, and {len(refs)} of the {len(desk.board.parts)} "
            f"parts join it.{cite(fact)} Every voltage "
            f"is measured against it, so the black probe goes there, for example on {touch(desk, net)}."
        )
    said, volts = [], desk.volts(net)
    way = look.trace(net) if net in desk.power or volts else None
    who = [
        desk.who(r)
        for r in sorted(
            refs,
            key=lambda r: (
                "chip",
                "regulator",
                "connector",
                "switch",
                "led",
                "resistor",
                "crystal",
                "diode",
                "ferrite",
                "fuse",
                "other",
                "capacitor",
            ).index(desk.kinds[r]),
        )
    ]
    if net in desk.power:
        maker = way.data["steps"][-1][0] if way else ""
        said.append(
            f"{capital(desk.line(net))} feeds {count(len(refs) - 1)} other parts "
            f"from {desk.who(maker)}.{cite(fact, way)}"
            if maker
            else f"{capital(desk.line(net))} joins {count(len(refs))} parts.{cite(fact)}"
        )
    else:
        said.append(f"{capital(desk.line(net))} joins {names(who, 6)}.{cite(fact)}")
        holds = [r for r in refs if desk.jobs.get(r) and desk.kinds[r] in ("resistor", "switch")]
        if holds:
            said.append(" ".join(job(desk, r) for r in holds[:2]))
    if net not in desk.power and (
        split := next((x for r in refs if (x := desk.sums(r)) and x.data.get("at") == net), None)
    ):
        look.add(split, f"Worked out the divider {names(split.data['divider'])}")
        said = [said[0], split.text + cite(split)]
    maker = desk.feeders(net)
    if maker and maker[0] not in desk.regs and net in desk.power:
        said.append(
            f"{capital(desk.who(maker[0]))} makes it inside itself from {desk.line(desk.model.feeds[maker[0]]['in'])}."
        )
    spot = look.spot(f"V:{net}")
    if spot:
        said.append(f"With power on it should read {spot.data['healthy']}.{cite(spot)}")
    elif net in desk.floating:
        said.append(
            "No part sets a steady voltage on it, so what a meter shows there depends on what drives it at that moment."
        )
    return " ".join([*said, _own(look, [], [net])]).strip()


def _what(look: Look) -> str:
    asked = look.asked
    if asked.group:
        return _group(look)
    if len(asked.parts) > 1:
        return _several(look)
    if asked.parts:
        return _what_part(look, asked.parts[0])
    if len(asked.nets) > 1:
        return " ".join(
            f"{capital(look.desk.line(n))} joins {names(look.desk.on(n), 6)}.{cite(look.net(n))}" for n in asked.nets
        )
    return _what_net(look, asked.nets[0])


def _several(look: Look) -> str:
    desk, refs = look.desk, look.asked.parts
    split = next(
        (
            s
            for r in refs
            if (s := desk.sums(r)) and "divider" in s.data and set(refs) & set(s.data["divider"]) >= set(refs[:2])
        ),
        None,
    )
    if split:
        look.add(split, f"Worked out the divider {names(split.data['divider'])}")
        d = split.data
        chip = next((desk.who(r) for r in desk.on(d["at"]) if desk.kinds[r] == "chip"), "whatever listens there")
        return (
            f"{names(d['divider'])} work as one: a voltage divider.{cite(split)} {split.text} That brings "
            f"the voltage down to a level "
            f"{chip} can read without harm."
        )
    same: dict[str, list[str]] = {}
    for r in refs:
        same.setdefault(desk.jobs.get(r, ""), []).append(r)
    said = []
    for text, group in list(same.items())[:4]:
        facts = [look.part(r) for r in group[:3]]
        said.append(
            (f"{names(group)} do the same thing: {lower(text)}" if len(group) > 1 else job(desk, group[0]))
            + cite(*facts)
        )
    return " ".join(said)


def _group(look: Look) -> str:
    """What "the capacitors" or "the resistors" are for, by what they do."""
    desk, kind = look.desk, look.asked.group
    refs = [r for r, k in desk.kinds.items() if k == kind]
    said = [f"This board has {count(len(refs))} {plural(kind) if len(refs) != 1 else kind}."]
    if kind == "capacitor":
        by: dict[str, list[str]] = {}
        for r in refs:
            a, b = desk.ends(r)
            net = a if b == desk.model.ground else b if a == desk.model.ground else ""
            by.setdefault(net if net in desk.power else "other", []).append(r)
        rows = sorted(((n, rs) for n, rs in by.items() if n != "other"), key=lambda x: -len(x[1]))
        said.append(
            "Most of them are small stores of charge that steady a supply line: "
            + "; ".join(f"{names(rs, 5)} on {desk.line(n)}{cite(look.net(n))}" for n, rs in rows[:4])
            + "."
            if rows
            else ""
        )
        for r in by.get("other", [])[:3]:
            said.append(job(desk, r) + cite(look.part(r)))
        shorts = [(n, len(rs)) for n, rs in rows if len(rs) > 1]
        if shorts:
            said.append(
                f"One of them shorted pulls its whole line down, and then all {count(shorts[0][1])} on that "
                f"line read the same."
            )
        return " ".join(s for s in said if s)
    same: dict[str, list[str]] = {}
    for r in refs:
        same.setdefault(desk.jobs.get(r, ""), []).append(r)
    for text, group in sorted(same.items(), key=lambda x: -len(x[1]))[:5]:
        fact = look.part(group[0])
        said.append((f"{names(group, 5)}: {lower(text)}" if len(group) > 1 else job(desk, group[0])) + cite(fact))
    left = len(same) - 5
    if left > 0:
        said.append(f"The other {count(left)} have jobs of their own, so ask about one by name.")
    return " ".join(said)


def _why(look: Look) -> str:
    asked, desk = look.asked, look.desk
    if asked.parts and len(asked.parts) == 1 and not asked.group:
        ref = asked.parts[0]
        sums = look.sums(ref)
        first = job(desk, ref) + cite(look.part(ref))
        body = f"{sums.text}{cite(sums)}" if sums and desk.kinds[ref] != "chip" else ""
        mode = (pick_modes(desk, ref, "open") or desk.modes(ref) or [""])[0]
        f = look.fail(ref, mode) if mode else None
        end = ""
        if f and (m := move(desk, f)):
            end = (
                f"Take it away and {m}.{cite(f)}"
                if mode.startswith(("open", "dead"))
                else f"If it shorts, {m}.{cite(f)}"
            )
        elif f and f.data["seen"]:
            end = f"Take it away and the voltages stay, but {lower(f.data['seen'][0])}.{cite(f)}"
        elif desk.kinds[ref] == "capacitor":
            end = (
                "Without it the meter would show the same steady voltage. The trouble would be quick dips that "
                "a meter is too slow to see."
            )
        return " ".join(s for s in (first, body, end, _own(look, [ref], [])) if s)
    if asked.nets and not asked.parts:
        net = asked.nets[0]
        text = _what_net(look, net)
        stuck = next((r for r, s in desk.facts.get("switches", {}).items() if s["pin"] == net), None)
        pull = next(
            (r for r in desk.on(net) if r in desk.facts["resistors"] and set(desk.ends(r)) & set(desk.power)), None
        )
        ref, mode = (pull, "open") if pull else (stuck, "stuck")
        if ref and (f := look.fail(ref, mode)) and f.data["seen"]:
            text += f" Lose it, for example with {f.data['how']}, and {lower(f.data['seen'][0])}.{cite(f)}"
        return text
    return _what(look)


def _read(look: Look) -> str:
    desk, asked = look.desk, look.asked
    ohms = bool(re.search(r"\bohms?\b|\bresistance\b|\bΩ|\bshort\b|\bpower\s+off\b", asked.text, re.I))
    ids: list[str] = [f"V:{r}.{p}" for r, p in asked.pins if f"V:{r}.{p}" in desk.spots]
    ids += [f"V:{n}" for r, p in asked.pins if not ids and (n := desk.board.parts[r].pad(p).net)]
    ids += [f"{'R' if ohms else 'V'}:{n}" for n in asked.nets]
    refs = asked.parts if not ids else []
    for ref in refs[:3]:
        own = [i for c in "RDC" if (i := f"{c}:{ref}") in desk.spots]
        if own and not re.search(r"\bvolt", asked.text, re.I) or (own and ohms):
            ids += own
        elif ref in desk.regs:
            ids += [f"V:{desk.regs[ref]['in']}", f"V:{desk.regs[ref]['out']}"]
        elif (net := main_net(desk, ref)) is not None:
            ids += [
                f"{'R' if ohms else 'V'}:{n}" for n in ([n for n in desk.nets(ref) if n in desk.power] or [net])[:3]
            ]
    ids = list(dict.fromkeys(ids))[:4]
    said = []
    for i in ids:
        spot = look.spot(i)
        if spot is None:
            net = i[2:]
            if net == desk.model.ground:
                said.append("Ground reads 0 V by definition, because every voltage is measured against it.")
                continue
            off = look.spot(f"R:{net}")
            who = [desk.who(r) for r in desk.on(net) if desk.kinds[r] in ("chip", "connector", "switch", "other")]
            cc = net in (desk.supply.get("cc"), desk.supply.get("cc_flipped"))
            why = (
                "the charger sets it, not the board"
                if cc
                else f"{names(who, 3, 'or')} decides"
                if who
                else "nothing on the board holds it"
            )
            said.append(
                f"{capital(desk.line(net))} has no fixed healthy voltage: {why}.{cite(look.net(net))}"
                + (
                    f" What you can check is with the power off: {good(off.data['healthy'])} to ground.{cite(off)}"
                    if off
                    else ""
                )
            )
            continue
        s, data = desk.spots[i], spot.data
        t = s.test
        if t.type == "voltage":
            line = (
                f"{capital(desk.label(i).removeprefix('the voltage on ').removeprefix('the voltage at '))} "
                f"should read {data['healthy']}, and this circuit works out at {show(s.value, 'V')}.{cite(spot)}"
            )
        else:
            line = f"{capital(desk.label(i))} should read {data['healthy']}.{cite(spot)}"
        said.append(line)
        if not s.sure and t.type == "voltage":
            said.append("A chip can also drive this line, so it may move while a program runs.")
        elif len(ids) == 1 and not t.why.startswith("Worked out"):
            said.append(t.why.rstrip(".") + ".")
        if len(ids) == 1:
            net = s.net or ""
            place = touch(desk, net) if net in desk.board.nets and "." not in i else ""
            if t.type == "voltage":
                said.append(
                    f"Black probe on ground, red probe on {place or i[2:].replace('.', ' pin ')}, board powered."
                )
            else:
                said.append(t.how)
            if t.type == "voltage" and net in desk.power and (way := look.trace(net)) and len(way.data["steps"]) > 1:
                maker, before = way.data["steps"][-1][0], way.data["steps"][-2][1]
                said.append(
                    f"If it does not, look at {desk.line(before)} next, because {desk.who(maker)} makes this one "
                    f"from it.{cite(way)}"
                )
    mine = _own(look, asked.parts, asked.nets)
    return " ".join([*said, mine]).strip()


def _off(look: Look) -> str:
    """Why a reading, or a light, is not what it should be."""
    desk, asked = look.desk, look.asked
    ids = [i for i in asked.readings if i in desk.spots] or [
        r["id"]
        for r in look.checked.get("rows", [])
        if r["state"] != "ok" and (desk.spots[r["id"]].net in asked.nets or desk.spots[r["id"]].part in asked.parts)
    ]
    if not ids:
        light = next((r for r in asked.parts if desk.kinds[r] == "led"), None)
        if light:
            return _dark(look, light)
        return (
            _next(look)
            if look.checked.get("suspects")
            else _read(look) + " Take that reading, type it in, and the cause can be narrowed down."
        )
    said, bad = [], []
    for i in ids[:3]:
        mine, row = look.mine(i), None
        row = mine.data
        if row["state"] == "ok":
            said.append(f"{row['display']} {place(desk, i)} is healthy: it should be {row['healthy']}.{cite(mine)}")
        else:
            bad.append(i)
            said.append(
                f"{row['display']} {place(desk, i)} is too {row['state']}: a healthy board "
                f"reads {row['healthy']}.{cite(mine)}"
            )
    if not bad:
        net = desk.spots[ids[0]].net
        lost = [r for r, _ in desk.path(net or "") if desk.kinds[r] == "diode"]
        if ids[0].startswith("V:") and lost and (cost := look.sums(lost[-1])):
            return (
                f"{' '.join(said)} It sits below {desk.supply['volts']:g} V because {desk.who(lost[-1])} "
                f"takes {cost.data['drop']:.2f} V on the way in.{cite(cost)} Nothing is wrong there."
            )
        return (
            " ".join(said)
            + " So this spot does not explain a fault. Look further along the same line, or at the part that "
            "still misbehaves."
        )
    i = bad[0]
    value, spot = look.readings[i], desk.spots[i]
    # What feeds this line, and whether that is known to be fine.
    if i.startswith("V:") and spot.net and (way := look.trace(spot.net)) and len(way.data["steps"]) > 1:
        maker, before = way.data["steps"][-1][0], way.data["steps"][-2][1]
        up = look.readings.get(f"V:{before}")
        if up is not None and f"V:{before}" in desk.spots:
            fine = judge(desk.spots[f"V:{before}"], up) == "ok"
            said.append(
                f"{capital(desk.line(before))} going into {desk.who(maker)} "
                + (
                    f"is fine at {show(up, 'V')}, so the trouble starts at {maker} or after it.{cite(way)}"
                    if fine
                    else f"is off as well at {show(up, 'V')}, so look there first.{cite(way)}"
                )
            )
        elif value < 0.3 * max(spot.value, 0.1) or value < spot.value:
            verb = "makes it from" if maker in desk.model.feeds else "brings it in from"
            said.append(
                f"{capital(desk.who(maker))} {verb} {desk.line(before)}, so measure that one too: it tells you "
                f"whether the fault is before or after {maker}.{cite(way)}"
            )
            here = [(p, m) for p, m, _ in desk.causes(i, value) if p in desk.on(spot.net)][:4]
            if here:
                left = names([f"{p} {said_mode(desk, p, m)}" for p, m in here], last="or")
                said.append(f"If that one is fine, what is left is on this line: {left}.{cite(look.net(spot.net))}")
    sus = look.suspects()
    if sus:
        top = [s for s in sus.data["found"] if s["p"] >= 0.12][:3]
        if top and top[0]["p"] >= 0.75:
            said.append(
                f"One idea fits far better than the rest: {top[0]['label']}, at {100 * top[0]['p']:.0f}%.{cite(sus)}"
            )
        elif top:
            said.append(f"What fits best so far: {names(odds(top), last='or')}.{cite(sus)}")
        if top:
            s0 = top[0]
            mode = next(
                (h.mode for h in desk.pred.hypotheses if desk.model.fault_label(h.part, h.mode) == s0["label"]), ""
            )
            f = look.fail(s0["part"], mode) if mode else None
            tell = telltale(desk, f, tuple(look.readings)) if f else ""
            if tell and top[0]["p"] < 0.9:
                said.append(f"If it is {s0['part']}, {tell}.{cite(f)}")
        if (after := sus.data["next"]) and after["id"] not in look.readings:
            said.append(f"Next, {after_words(desk, after)}")
    elif not spot.listed:
        near = [desk.who(r) for r in desk.on(spot.net)] if spot.net else []
        said.append(
            look.mine(i).data["note"]
            + (f" The parts on it are {names(near, 6)}.{cite(look.net(spot.net))}" if near else "")
        )
    if i.startswith("R:") and spot.net and value < 20:
        said.append("Leave the power off until that is found.")
    return " ".join(said)


def after_words(desk: Desk, after: dict) -> str:
    """The next test as a sentence. Some are readings and some are questions to answer by looking."""
    if after["id"] in desk.spots:
        return f"measure {desk.label(after['id'])}."
    label = after["label"]
    return f"look at this: {label}" if label.endswith("?") else f"{lower(label)}."


def _dark(look: Look, ref: str) -> str:
    desk, sums = look.desk, look.sums(ref)
    if sums and not sums.data["lit"]:
        d = sums.data
        return (
            f"{ref} being dark may be normal. {sums.text}{cite(sums)} So first load a program that "
            f"switches {desk.line(d['drive'])} on. "
            f"If it still stays dark, measure that line and check {d['series']}."
        )
    anode = desk.ends(ref)[1]
    way = look.trace(anode)
    said = []
    if sums:
        said.append(
            f"{capital(desk.who(ref))} should be lit whenever the board has power: {lower(sums.text)}{cite(sums)}"
        )
    if way:
        chain = [f"{desk.line(n)} missing" for _, n in way.data["steps"][:-1]][-1:] + [
            f"{sums.data['series']} open" if sums and sums.data["series"] else "",
            f"{ref} open or fitted the wrong way round",
        ]
        said.append(f"So a dark light means one of these: {names([c for c in chain if c], last='or')}.{cite(way)}")
        supply = way.data["steps"][-2][1] if len(way.data["steps"]) > 1 else anode
        spot = look.spot(f"V:{supply}")
        if spot:
            said.append(
                f"Measure {desk.line(supply)} first; {spot.data['healthy']} there leaves only the light and its "
                f"resistor.{cite(spot)}"
            )
    sus = look.suspects()
    if sus and look.readings:
        said.append(f"With your readings, the best fit is {sus.data['found'][0]['label']}.{cite(sus)}")
    return " ".join(said) or _what_part(look, ref)


def _next(look: Look) -> str:
    desk, sus = look.desk, look.suspects()
    off = [r for r in look.checked.get("rows", []) if r["state"] != "ok"]
    entry = desk.supply["net"]
    if not sus:
        first, after = look.spot(f"V:{entry}"), look.checked.get("next")
        said = (
            [
                f"Start where the power comes in. {capital(desk.line(entry))} should "
                f"read {first.data['healthy']}.{cite(first)}"
            ]
            if first
            else []
        )
        rail = next((r["out"] for r in desk.regs.values()), None)
        if rail and (s := look.spot(f"V:{rail}")):
            way = look.trace(rail)
            said.append(
                f"Then measure {desk.line(rail)}: {s.data['healthy']}.{cite(s, way)} Good input and no output "
                f"points at {names([r for r, _ in way.data['steps'][1:]], last='or')}, or a short on that line."
            )
        said.append("Type in what you read, and the suspects can be weighed.")
        return " ".join(said)
    found, said = sus.data["found"], []
    top, rows = found[0], look.checked.get("rows", [])
    if rows and not off:
        shown = names([f"{r['display']} {place(desk, r['id'])}{cite(look.mine(r['id']))}" for r in rows[:3]])
        said.append(f"{shown} {'is' if len(rows) == 1 else 'are'} what a healthy board shows.")
        after = sus.data["next"]
        if after:
            spot = look.spot(after["id"]) if after["id"] in desk.spots else None
            healthy = f" A healthy board gives {spot.data['healthy']}." if spot else ""
            said.append(f"If something still misbehaves, {after_words(desk, after)}{healthy}{cite(spot)}")
        return " ".join(said)
    if off:
        row = off[0]
        said.append(
            f"{row['display']} {place(desk, row['id'])} stands out: healthy "
            f"is {row['healthy']}.{cite(look.mine(row['id']))}"
        )
    if top["p"] >= 0.6:
        said.append(f"That points at {top['part']} most: {top['label']} fits at {100 * top['p']:.0f}%.{cite(sus)}")
    else:
        said.append(f"Nothing is settled yet. The best fits are {names(odds(found[:3]), last='and')}.{cite(sus)}")
    after = sus.data["next"]
    if after:
        spot = look.spot(after["id"]) if after["id"] in desk.spots else None
        healthy = f" A healthy board gives {spot.data['healthy']}." if spot else ""
        said.append(f"Next, {after_words(desk, after)}{healthy}{cite(spot)}")
    return " ".join(said)


def _fail_words(look: Look, ref: str, mode: str, first: bool) -> str:
    desk, f = look.desk, look.fail(ref, mode)
    if f is None:
        return ""
    start = {
        "open": f"With {ref} missing or its joint broken",
        "short": f"If {ref} shorts inside",
        "dead": f"If {ref} stops giving any output",
        "stuck": f"If {ref} sticks",
        "wrong": f"With the wrong part in {ref}'s place",
        "through": f"If {ref} lets its input straight through",
    }.get(mode, f"With a broken joint at {ref} pin {mode[5:]}")
    if m := move(desk, f):
        text = f"{start}, {m}.{cite(f)}"
        held = f.data["held"]
        if first and held and len(held) <= 2 and f.data["rails"]:
            text += f" {capital(names([desk.line(n) for n in held]))} stay{'s' if len(held) == 1 else ''} up."
    else:
        text = f"{start}, no steady voltage on the board changes.{cite(f)}"
    if first:
        text = f"{text} {notice(f)}"
        if tell := telltale(desk, f):
            text += f" To confirm it with the power off, {tell}."
        elif mode == "dead":
            text += f" The sign to look for is good voltage going into {ref} and none coming out."
    return text.strip()


def _fail(look: Look) -> str:
    desk, asked = look.desk, look.asked
    if not asked.parts:
        if asked.nets:  # "what if the 3.3 V rail is shorted"
            net = asked.nets[0]
            caps = [r for r in desk.on(net) if "short" in desk.modes(r) and desk.kinds[r] != "resistor"]
            if caps and (f := look.fail(caps[0], "short")):
                return (
                    f"A short on {desk.line(net)} acts the same whichever part causes it. With {caps[0]} shorted as "
                    f"the example, {move(desk, f)}.{cite(f)} "
                    f"{notice(f)} {names(caps, 6)} could each be the one, so warmth or lifting parts one by one is "
                    f"what tells them apart.{cite(look.net(net))}"
                )
            return _what_net(look, net)
        return _next(look)
    ref = asked.parts[0]
    modes = pick_modes(desk, ref, asked.mode)
    said = [_fail_words(look, ref, m, i == 0) for i, m in enumerate(modes[:2])]
    if re.search(r"\bneed|\bnecessary|\bwithout\b", asked.text, re.I) and said and said[0]:
        said = [job(desk, ref) + cite(look.part(ref)), said[0]]
        return " ".join(said)
    if asked.mode and len(said) > 1 and not modes[0].startswith("open_"):
        said = said[:1]
    kind = desk.kinds[ref]
    if kind == "capacitor" and asked.mode in ("open", "dead", ""):
        sums = look.sums(ref)
        role, others = (sums.data.get("role"), sums.data.get("others") or []) if sums else ("", [])
        if role == "crystal":
            said.append(
                f"If it only loses contact, the crystal may start late, drift or not start.{cite(sums)} No "
                f"voltmeter reading shows that."
            )
        else:
            share = f" {names(others, 5)} on the same line would cover for it to a degree." if others else ""
            gone = "is missing or has lost its capacity instead" if said else "comes off or loses its capacity"
            loose = (
                f"If {ref} {gone}, "
                f"every steady voltage stays the same and only fast dips get worse, so a meter cannot see "
                f"it.{cite(sums)}{share}"
            )
            said.append(loose)
    elif not said or not any(said):
        fact = look.part(ref)
        cannot = f"The circuit model cannot break {ref} that way, so this comes from its job and not from a simulation."
        why = {
            "crystal": "A chip that waits for its crystal does nothing at all without it, while every supply still "
            "reads normal.",
            "chip": "A chip that dies without shorting leaves the supply lines normal and simply stops doing its work.",
            "connector": "Whatever is plugged in there loses its signal, and the rest of the board carries on.",
        }.get(kind, "")
        if kind == "diode" and (sums := look.sums(ref)) and asked.mode == "short":
            why = (
                f"Shorted, it is a plain wire: power still gets "
                f"through{f', {d:.2f} V higher than now' if (d := sums.data.get('drop')) else ''}, but it no "
                f"longer stops current going back.{cite(sums)}"
            )
        elif kind == "led" and asked.mode == "short":
            why = (
                "Shorted, it goes dark, and the resistor in front of it keeps the current small, so nothing "
                "else suffers."
            )
        elif kind == "chip":
            why += f" So the power side would look healthy while the work of {ref} is missing."
        said = [f"{job(desk, ref)}{cite(fact)}", why, cannot]
    elif kind == "chip":
        said.append("A chip can also die without any short. Then the supplies read normal and it just stops working.")
    if ref in desk.model.feeds and ref not in desk.regs:
        said.append(f"It also makes {desk.line(desk.model.feeds[ref]['out'])}, so that is worth a reading.")
    return " ".join(s for s in said if s)


def _on(look: Look) -> str:
    desk, asked = look.desk, look.asked
    nets = asked.nets or [n for r in asked.parts[:1] for n in desk.nets(r)]
    if not nets:
        return _count(look)
    if asked.parts and not asked.nets:
        ref = asked.parts[0]
        busy = [n for n in nets if n != desk.model.ground]
        if len(busy) > 1:
            fact, rows = look.part(ref), []
            show_first = sorted(busy, key=lambda n: (n not in desk.power, len(desk.board.nets[n]) < 2))
            shared: dict[str, list[str]] = {}
            for n in show_first:
                if others := [
                    r for r in desk.on(n) if r != ref and not desk.board.parts[r].value.startswith(("~", "TestPoint"))
                ]:
                    shared.setdefault(names(others, 5), []).append(n)
            for others, lines in list(shared.items())[:5]:
                said_lines = names([desk.line(n) for n in lines], 3)
                rows.append(f"{said_lines} to {others}")
            left = sum(map(len, list(shared.values())[5:]))
            tail = f" {capital(count(left))} more lines go elsewhere." if left else ""
            grounded = " It is on ground too." if desk.model.ground in nets else ""
            return (
                f"{capital(desk.who(ref))} sits on {count(len(busy))} lines besides "
                f"ground: {'; '.join(rows)}.{cite(fact)}{tail}"
                if grounded
                else (f"{capital(desk.who(ref))} joins {'; '.join(rows)}.{cite(fact)}{tail}")
            )
        nets = busy or nets
    net = nets[0]
    fact = look.net(net)
    kinds, refs = fact.data["kinds"], fact.data["refs"]
    other = [r for r in refs if r not in asked.parts]
    order = sorted(kinds.items(), key=lambda kv: (kv[0] == "capacitor", len(kv[1])))
    rows = [f"{desk.who(v[0])}" if len(v) == 1 else f"{count(len(v))} {plural(k)} ({names(v, 6)})" for k, v in order]
    said = [f"{count(len(refs)).capitalize()} parts share {desk.line(net)}: {names(rows)}.{cite(fact)}"]
    if asked.parts and asked.parts[0] in refs:
        said[0] = (
            f"Besides {asked.parts[0]}, {desk.line(net)} goes to {names([desk.who(r) for r in other], 7)}.{cite(fact)}"
        )
    if net in desk.power:
        shorts = [r for r in refs if "short" in desk.modes(r)]
        if len(shorts) > 1 and (f := look.fail(shorts[0], "short")):
            now = next((b for n, _, b in f.data["moved"] if n == net), None)
            if now is not None:
                said.append(
                    f"They stand or fall together: one of them shorted would pull the line "
                    f"from {desk.volts(net):.2f} V to about {now:.2f} V.{cite(f)}"
                )
    elif spot := look.spot(f"V:{net}"):
        said.append(f"A healthy board reads {spot.data['healthy']} there.{cite(spot)}")
    return " ".join(said)


def _path(look: Look) -> str:
    desk, asked = look.desk, look.asked
    net = asked.nets[0] if asked.nets else None
    ref = asked.parts[0] if asked.parts and not net else None
    down = bool(re.search(r"\bwhere\s+does\b[^?]*\bgo\b", asked.text, re.I))
    if ref:
        net = desk.regs[ref]["in"] if ref in desk.regs else main_net(desk, ref)
    if net is None:
        rails = [r["out"] for r in desk.regs.values()] or desk.power[-1:]
        net = rails[0]
    if down:
        return _on(look) if net not in desk.power else _what_net(look, net)
    way = look.trace(net)
    if way is None:
        fact = look.net(net)
        who = [desk.who(r) for r in desk.on(net) if desk.kinds[r] in ("chip", "connector", "switch")]
        return (
            f"No supply reaches {desk.line(net)} on this board.{cite(fact)} It is a signal "
            f"between {names(who, 5) or names(desk.on(net), 5)}, and one of them has to drive it."
        )
    steps = way.data["steps"]
    lead = f"{capital(desk.who(ref))} is fed from {desk.line(net)}. " if ref and ref != steps[0][0] else ""
    if len(steps) == 1:
        return (
            f"{lead}{capital(desk.line(net))} comes straight from {desk.who(steps[0][0])}.{cite(way)} "
            f"Nothing stands between them, so a missing voltage there means the plug, the cable or that "
            f"socket."
        )
    said = [f"{lead}Power comes in at {desk.who(steps[0][0])}"]
    for r, n in steps[1:]:
        v = desk.volts(n)
        verb = {"fuse": "passes", "diode": "goes through", "ferrite": "goes through", "resistor": "goes through"}.get(
            desk.kinds[r], "goes into"
        )
        does = {"diode": "leaves", "regulator": "makes", "chip": "makes"}.get(desk.kinds[r])
        said.append(f"{verb} {desk.who(r)}" + (f", which {does} {v:.2f} V" if does and v else ""))
    text = (
        f"{names(said).replace(' and ', ', then ', 1) if len(said) == 2 else ', then '.join(said)}. "
        f"That is {desk.line(net)}.{cite(way)}"
    )
    if cc := desk.supply.get("cc"):
        pull = next((r for r in desk.on(cc) if r in desk.facts["resistors"]), None)
        text += (
            f" The charger only sends anything once it sees {pull}, which tells it that something is "
            f"plugged in.{cite(look.sums(pull))}"
            if pull
            else ""
        )
    text += " To find a break, measure in that order and stop at the first spot that is missing."
    return text


def _test(look: Look) -> str:
    desk, asked = look.desk, look.asked
    if not asked.parts:
        return _read(look) if asked.nets else _next(look)
    ref = asked.parts[0]
    kind, said = desk.kinds[ref], []
    if ref in desk.regs:
        reg = desk.regs[ref]
        a, b = look.spot(f"V:{reg['in']}"), look.spot(f"V:{reg['out']}")
        said.append(
            f"Test {ref} with the power on, input first. {capital(desk.line(reg['in']))} should "
            f"read {a.data['healthy']}{cite(a)} and {desk.line(reg['out'])} {b.data['healthy']}.{cite(b)}"
        )
        ohms = look.spot(f"R:{reg['out']}")
        said.append(
            f"Good input with no output is not proof yet, because a short on the output looks the same. "
            f"Unplug the board and measure ohms from the output to ground: {good(ohms.data['healthy'])} "
            f"clears the line, and then {ref} is the likely one.{cite(ohms)}"
        )
        return " ".join(said)
    if kind == "capacitor":
        a, b = desk.ends(ref)
        net = a if b == desk.model.ground else b
        ohms = look.spot(f"R:{net}")
        others = [r for r in desk.on(net) if "short" in desk.modes(r) and r != ref]
        if ohms and desk.model.ground in (a, b):
            said.append(
                f"With the board unplugged, measure ohms across {ref}, which is the same as {desk.line(net)} to "
                f"ground. {capital(good(ohms.data['healthy']))} means it is not shorted.{cite(ohms)}"
            )
        if others:
            said.append(
                f"If it does read close to zero, {names(others, 5)} on that line could be the cause just as "
                f"well, so lift {ref} and measure again.{cite(look.net(net))}"
            )
        said.append(
            "Whether it still has its full capacity cannot be told while it is soldered in. That needs a "
            "capacitance meter with the part off the board."
        )
        return " ".join(said)
    own = next((i for c in ("R", "D", "C") if (i := f"{c}:{ref}") in desk.spots), None)
    if own:
        spot, t = look.spot(own), desk.spots[own].test
        said.append(f"{t.how} {capital(good(spot.data['healthy']))} is healthy.{cite(spot)}")
        if kind in ("resistor", "fuse", "ferrite"):
            said.append(f"OL means {ref} or one of its joints is open.")
            if (ohms := desk.facts["resistors"].get(ref)) and desk.spots[own].value < 0.93 * ohms:
                said.append(
                    f"It is marked {show(ohms, 'Ω')} but reads less in place, because other parts give the current "
                    f"a second way round."
                )
        elif kind in ("led", "diode"):
            said.append(
                "Turn the probes round and it should read OL. A value near zero both ways means it is shorted, "
                "OL both ways means it is open."
            )
        elif kind == "connector":
            v = look.spot(f"V:{desk.supply['net']}")
            said.append(
                f"With the plug in, {desk.line(desk.supply['net'])} should then read {v.data['healthy']}.{cite(v)}"
            )
        return " ".join(said)
    if kind == "chip":
        live = [n for n in desk.nets(ref) if n in desk.power][:3]
        rows = [(n, look.spot(f"V:{n}")) for n in live]
        said.append(
            f"A meter cannot test {desk.who(ref)} itself, only what it needs. "
            + (
                "Check its supply: "
                + names([f"{desk.line(n)} at {s.data['healthy']}{cite(s)}" for n, s in rows if s])
                + "."
                if rows
                else ""
            )
        )
        ohms = look.spot(f"R:{live[0]}") if live else None
        if ohms:
            said.append(
                f"Then, unplugged, {desk.line(live[0])} to ground: {ohms.data['healthy']}.{cite(ohms)} If both "
                f"are right and everything around it works, what is left is the program or the chip."
            )
        return " ".join(said)
    if kind == "crystal":
        nets = [n for n in desk.nets(ref) if n != desk.model.ground][:2]
        spots_ = [s for n in nets if (s := look.spot(f"R:{n}"))]
        said.append(
            f"{job(desk, ref)}{cite(look.part(ref))} An ordinary meter loads a crystal so much that it can "
            f"stop it, so only an oscilloscope with a light probe shows whether it runs."
        )
        if spots_:
            said.append(
                f"What your meter can do, unplugged, is check that neither side is "
                f"shorted: {good(spots_[0].data['healthy'])} to ground on both.{cite(*spots_)}"
            )
        return " ".join(said)
    if kind == "switch":
        pin = desk.facts.get("switches", {}).get(ref, {}).get("pin")
        spot = look.spot(f"R:{pin}") if pin else None
        volts = look.spot(f"V:{pin}") if pin else None
        said.append(
            f"Unplug the board and put the probes on the two sides of {ref}. Pressed, it should read almost "
            f"0 Ω; let go, it should not."
            + (f" Released, {desk.line(pin)} reads {good(spot.data['healthy'])} to ground.{cite(spot)}" if spot else "")
        )
        if volts:
            said.append(f"Powered and not pressed, that line should sit at {volts.data['healthy']}.{cite(volts)}")
        return " ".join(said)
    if kind == "connector":
        rows = [(n, look.spot(f"V:{n}")) for n in desk.nets(ref) if n in desk.power][:3]
        said.append(
            f"Put the black probe on ground and touch the pins of {ref} itself, not the board next to them: "
            + names([f"{desk.line(n)} should give {s.data['healthy']}{cite(s)}" for n, s in rows if s])
            + "."
        )
        said.append("Right on the board but wrong on the pin means a cracked joint, and fresh solder often cures that.")
        return " ".join(said) if rows else _what_part(look, ref)
    return (
        f"{job(desk, ref)}{cite(look.part(ref))} The bench has no reading that tests {ref} directly, so "
        f"check the lines it sits on: {names([desk.line(n) for n in desk.nets(ref)], 4)}."
    )


def _replace(look: Look) -> str:
    desk, asked = look.desk, look.asked
    if not asked.parts:
        return _next(look)
    ref = asked.parts[0]
    spare = look.spare(ref)
    d, kind = spare.data, desk.kinds[ref]
    said = [f"Order {an(d['spare'])}.{cite(spare)}"]
    if d["action"].startswith("Reflow"):
        said = [d["spare"] + cite(spare)]
    steps = [s for s in d["steps"] if not s.startswith("Look for solder")]
    said.append(steps[0])
    core = {"regulator": 5, "chip": 5, "crystal": 5}.get(kind, 4)
    said += steps[1:core]
    turn = [s for s in steps if re.search(r"cathode|pin 1 on the mark|striped end", s) and s not in said]
    said += turn[:1]
    said.append(d["caution"])
    net = main_net(desk, ref)
    if net and (ohms := look.spot(f"R:{net}")) and net in desk.power:
        said.append(
            f"Before you plug it in again, {desk.line(net)} to ground should read {ohms.data['healthy']}.{cite(ohms)}"
        )
    if look.checked.get("suspects") and all(s["part"] != ref for s in look.checked["suspects"][:2]):
        s = look.suspects()
        said.insert(0, f"Your readings do not point at {ref} yet; {s.data['found'][0]['part']} fits better.{cite(s)}")
    return " ".join(said)


def _where(look: Look) -> str:
    asked, desk = look.asked, look.desk
    if asked.parts:
        said = []
        for ref in asked.parts[:3]:
            seat = look.seat(ref)
            value = (
                f" It is a {desk.value(ref)} {desk.kinds[ref]}."
                if desk.value(ref) and desk.kinds[ref] in ("resistor", "capacitor")
                else ""
            )
            said.append(f"{capital(desk.who(ref))}{seat.text.removeprefix(ref)}{cite(seat)}{value}")
        return " ".join(said) + " It is lit on the drawing."
    if asked.nets:
        net = asked.nets[0]
        fact, place = look.net(net), touch(desk, net)
        return (
            f"{capital(desk.line(net))} runs between {names(desk.on(net), 8)}.{cite(fact)} The easiest "
            f"place to touch it is {place or 'a pin of one of those'}, and the whole line is lit on the "
            f"drawing."
        )
    return _what(look) if asked.group else _next(look)


def _compare(look: Look) -> str:
    desk, asked = look.desk, look.asked
    refs = asked.parts
    if asked.group:
        refs = [r for r, k in desk.kinds.items() if k == asked.group][:4]
    if len(refs) == 1 and not asked.nets:
        refs += [r for r, k in desk.kinds.items() if k == desk.kinds[refs[0]] and r != refs[0]][:1]
    if len(refs) >= 2:
        same = len({desk.board.parts[r].value for r in refs}) == 1
        said = [" ".join(job(desk, r) + cite(look.part(r)) for r in refs[:3])]
        if same and desk.kinds[refs[0]] in ("resistor", "capacitor", "diode"):
            what = f"{desk.value(refs[0])} {plural(desk.kinds[refs[0]])}".strip()
            said.insert(0, f"{names(refs[:4])} are {'both' if len(refs) == 2 else 'all'} {what}, doing different jobs.")
        sums = [look.sums(r) for r in refs[:2]]
        if all(sums) and desk.kinds[refs[0]] in ("diode", "regulator", "led"):
            said.append(" ".join(f"{s.text}{cite(s)}" for s in sums))
        for r in [r for r in refs[:3] if desk.kinds[r] == "regulator" and r not in desk.regs][:1]:
            said.append(f"When the board runs from {desk.who(desk.supply['part'])}, {r} has nothing to do.")
        fails = [(r, f) for r in refs[:2] if desk.modes(r) and (f := look.fail(r, desk.modes(r)[0]))]
        if len(fails) == 2 and desk.kinds[refs[0]] != "led" and not all(sums):
            (r1, f1), (r2, f2) = fails
            m1, m2 = move(desk, f1), move(desk, f2)
            if m1 != m2:
                said.append(
                    f"Lose {r1} and {m1 or 'no steady voltage changes'}{cite(f1)}; lose {r2} "
                    f"and {m2 or 'no steady voltage changes'}.{cite(f2)}"
                )
        return " ".join(said)
    if len(asked.nets) >= 2:
        a, b = asked.nets[:2]
        rows = [
            f"{capital(desk.line(n))} "
            f"is {f'{v:.2f} V' if (v := desk.volts(n)) is not None else 'not held at a voltage'} and "
            f"joins {count(len(desk.on(n)))} parts.{cite(look.net(n))}"
            for n in (a, b)
        ]
        both = sorted(set(desk.on(a)) & set(desk.on(b)))
        return " ".join(rows) + (
            f" {names(both, 5)} {'sits' if len(both) == 1 else 'sit'} on both, so that is where one becomes the other."
            if both
            else ""
        )
    return _what(look)


def _heat(look: Look) -> str:
    desk, asked = look.desk, look.asked
    if not asked.parts:
        return _warmest(look)
    refs = asked.parts
    ref = max(refs, key=lambda r: (desk.sums(r).data.get("watts") or 0) if desk.sums(r) else 0) if refs else None
    if ref is None:
        return _current(look)
    sums = look.sums(ref)
    if sums is None:
        return (
            f"{job(desk, ref)}{cite(look.part(ref))} The bench has no current figure for it, so its heat "
            f"cannot be worked out. On a healthy board it should not feel warm."
        )
    d = sums.data
    if ref in desk.regs:
        heat = d["watts"]
        said = [
            f"{ref} turns {d['in']:.2f} V into {d['out']:.2f} V and burns the {d['drop']:.2f} V in between as heat."
        ]
        if d["amps"] > 0.002:
            said.append(
                f"At the {amount(d['amps'], 'A')} this board draws that is {watts(heat)}{cite(sums)}, "
                + ("so it runs a little warm, and that is normal." if heat > WARM else "which you would hardly notice.")
            )
        else:
            said.append(
                f"A bare board draws almost nothing, so it should stay cool; every 100 mA you take from it "
                f"adds {watts(0.1 * d['drop'])}.{cite(sums)}"
            )
        caps = [r for r in desk.on(desk.regs[ref]["out"]) if "short" in desk.modes(r) and r != ref]
        if caps and (f := look.fail(caps[0], "short")):
            worst = d["in"] * d["limit"]
            said.append(
                f"Really hot means too much current: with a short on its output, {caps[0]} for example, it runs "
                f"at its {amount(d['limit'], 'A')} limit and has to lose up to about {worst:.1f} W.{cite(f)}"
            )
        ohms = look.spot(f"R:{desk.regs[ref]['out']}")
        said.append(
            f"To tell which, unplug it and measure {desk.line(desk.regs[ref]['out'])} to "
            f"ground: {good(ohms.data['healthy'])} means no short.{cite(ohms)} {safety.HEAT.split('.')[0]}."
        )
        return " ".join(said)
    w = d.get("watts") or (d.get("amps", 0) * (d.get("drop") or 0))
    end = (
        "That is far too little to feel, so if it gets warm, something is wrong around it."
        if w < WARM
        else "A little warmth is normal there."
    )
    return f"{sums.text}{cite(sums)} {end} {safety.HEAT.split('.')[0]}."


def _warmest(look: Look) -> str:
    desk = look.desk
    rows = [(s.data["watts"], r) for r in desk.board.parts if (s := desk.sums(r)) and s.data.get("watts")]
    rows = sorted(rows, reverse=True)[:3]
    if not rows or rows[0][0] < 0.02:
        ref = next(iter(desk.regs), None)
        if ref is None:
            return f"Nothing on this board should get warm by the figures the bench has.{cite(look.about())}"
        s = look.sums(ref)
        return (
            f"On its own, nothing should feel warm. {capital(desk.who(ref))} is the one that heats up when "
            f"you draw power from it: "
            f"{watts(0.1 * s.data['drop'])} for every 100 mA.{cite(s)} Anything else that gets hot is a "
            f"sign of a short. {safety.HEAT.split('.')[0]}."
        )
    said = names([f"{desk.who(r)} at about {watts(w)}{cite(look.sums(r))}" for w, r in rows])
    return (
        f"In normal use the warmest should be {said}. A part that is not on that list and gets hot is "
        f"suspicious. {safety.HEAT.split('.')[0]}."
    )


def _current(look: Look) -> str:
    desk, asked = look.desk, look.asked
    made = next((r for r, x in desk.regs.items() if x["out"] in asked.nets), None)
    if made and re.search(r"\btake|\bdraw\s+from|\bpull|\bsupply|\bspare|\bgive|\bdeliver|\bmax", asked.text, re.I):
        s = look.sums(made)
        d = s.data
        left, heat = max(d["limit"] - d["amps"], 0), d["drop"] * 0.1
        return (
            f"Up to roughly {amount(left, 'A')} on paper: {desk.who(made)} can pass "
            f"about {amount(d['limit'], 'A')} and the board itself takes {amount(d['amps'], 'A')} of "
            f"it.{cite(s)} "
            f"Heat is the nearer limit. Every 100 mA you take adds {watts(heat)} to {made}, so for more "
            f"than a few hundred milliamps use a separate supply."
        )
    ref = asked.parts[0] if asked.parts else None
    if ref and ref != desk.supply["part"] and (sums := look.sums(ref)):
        tail = " That is a figure for a healthy board, worked out and not measured."
        if ref in desk.regs:
            d = sums.data
            tail = (
                f" So you have roughly {amount(max(d['limit'] - d['amps'], 0), 'A')} left for things you plug "
                f"in, if heat allows it."
            )
        return f"{sums.text}{cite(sums)}{tail}"
    main = look.sums(desk.supply["part"])
    d = main.data
    said = []
    if d["amps"] < 0.001:
        said.append(f"On its own this board draws next to nothing, because no chip on it uses power.{cite(main)}")
    else:
        said.append(
            f"The whole board draws about {amount(d['amps'], 'A')} at {desk.supply['volts']:g} V with "
            f"nothing else plugged in, so {watts(d['amps'] * desk.supply['volts'])}.{cite(main)}"
        )
        loads = [r for r in dict.fromkeys(x["part"] for x in desk.facts.get("loads", []))]
        big = max(loads, key=lambda r: desk.sums(r).data.get("watts") or 0, default=None)
        if big and (s := look.sums(big)):
            said.append(
                f"Most of that goes to {desk.who(big)}.{cite(s)} These are typical figures, and what the "
                f"program does moves them a lot."
            )
    for r in list(desk.regs)[:1]:
        s = look.sums(r)
        said.append(
            f"What you add is limited by {desk.who(r)}: about {amount(s.data['limit'], 'A')} in all, "
            f"with {s.data['drop']:.2f} W of heat for every 1 A.{cite(s)}"
        )
    return " ".join(said)


def spare_of(spare: Fact) -> str:
    return an(spare.data["spare"].replace(", package Crystal", ""))


def _swap(look: Look) -> str:
    from .handy import link, set_by

    desk, asked = look.desk, look.asked
    if not asked.parts:
        return _what(look) if asked.nets or asked.group else _general(look)
    ref, offer = asked.parts[0], asked.value
    kind, spare = desk.kinds[ref], look.spare(ref)
    if re.search(r"\bbridg|\bbypass|\bjumper|\bwire\b", asked.text, re.I) and kind != "fuse":
        mode = next((m for m in ("through", "short") if m in desk.modes(ref)), "")
        told = _fail_words(look, ref, mode, True) if mode else f"{job(desk, ref)}{cite(look.part(ref))}"
        return f"Do not bridge {ref}. A bridge acts like a short inside it. {told}"
    value, text = desk.value(ref), asked.text
    if kind == "resistor" and re.match(r"0+(?:\.0+)?\s?(?:R|Ω|ohms?)?$", desk.board.parts[ref].value.strip(), re.I):
        if (new := ohms_of(offer.replace(" ", "")) if offer else None) and new > 1:
            return link(look, ref, new)
    if kind == "resistor" and (old := desk.facts["resistors"].get(ref) or ohms_of(desk.board.parts[ref].value)):
        new = ohms_of(offer.replace(" ", "")) if offer else None
        if not new:
            return (
                f"{capital(spare_of(spare))} is what sits there, and any resistor of that value and size will "
                f"do.{cite(spare)} {_why_value(look, ref)}"
            )
        f = (
            look.fail(ref, "wrong", new / old, f"Simulated {show(new, 'Ω')} in place of {ref}")
            if ref in desk.facts["resistors"]
            else None
        )
        many = (
            f" The same goes for {names(asked.parts[1:4])}."
            if len(asked.parts) > 1
            and desk.jobs.get(asked.parts[1], "")[:8] == desk.jobs.get(ref, "")[:8]
            or len(asked.parts) == 2
            else ""
        )
        if abs(new / old - 1) < 0.011:
            return f"Yes. {show(new, 'Ω')} is the value {ref} already has.{cite(spare)}"
        cc = desk.sums(ref)
        if cc and "cc" in cc.data:
            look.sums(ref)
            low, high = 4100, 6300
            good = low <= new <= high
            near = "it is inside the range a USB-C charger accepts" if good else "a USB-C charger would not accept it"
            head = (
                f"{'Yes' if good else 'No'}, {show(new, 'Ω')} {'should work' if good else 'will not work'} "
                f"for {ref}, because {near}.{cite(cc)}"
            )
            tail = (
                f" Worked through with it fitted, {move(desk, f)}.{cite(f)}"
                if f and move(desk, f)
                else f" With it fitted, every line on the board stays where it was.{cite(f)}"
            )
            return (
                head
                + tail
                + (many if good else "")
                + (" Fit 5.1 kΩ when you can, since that is what the USB-C standard asks for." if good else "")
            )
        if said := set_by(look, ref, new, old):
            return said
        if f is None:
            return (
                f"The circuit model does not include {ref}, so the effect cannot be worked "
                f"out.{cite(look.part(ref))} Keep to {show(old, 'Ω')} if you can."
            )
        sums = look.sums(ref)
        led = next(
            (r for n in desk.nets(ref) if n != desk.model.ground for r in desk.on(n) if desk.kinds[r] == "led"), None
        )
        if led and sums and sums.data.get("amps"):
            amps = sums.data["amps"] * old / new
            bright = "dimmer" if new > old else "brighter"
            verdict = "Yes, it will light" if amps > 2e-4 and amps < 0.012 else "Better not"
            return (
                f"{verdict}. {ref} sets the current through {desk.who(led)}: "
                f"about {amount(sums.data['amps'], 'A')} now, and roughly {amount(amps, 'A')} "
                f"with {show(new, 'Ω')}, so {bright}.{cite(sums)} Nothing else on the board depends on it."
            )
        if led and new >= old:
            return (
                f"Yes. {ref} only sets the current through {desk.who(led)}{cite(look.part(ref))}, so with {show(new, 'Ω')} "
                f"in place of {show(old, 'Ω')} the light is dimmer. Nothing else on the board depends on it.{cite(f)}"
            )
        moved = move(desk, f)
        if moved:
            return (
                f"Not without a change you would see. With {show(new, 'Ω')} in place "
                f"of {ref}, {moved}.{cite(f)} {notice(f)} Keep to {show(old, 'Ω')}."
            )
        ratio = max(new / old, old / new)
        verdict = "Yes, that is close enough" if ratio < 1.35 else "It would probably work, but it is not the same"
        return (
            f"{verdict}. With {show(new, 'Ω')} in place of the {show(old, 'Ω')} in {ref}, no steady voltage "
            f"on the board moves.{cite(f)} {job(desk, ref)}{cite(look.part(ref))}"
            + ("" if ratio < 1.35 else " Fast signals may still behave differently, and the bench cannot see those.")
        )
    if kind == "capacitor":
        old, new, sums = farads(desk.board.parts[ref].value), farads(offer) if offer else None, look.sums(ref)
        role, net = sums.data.get("role"), sums.data.get("net")
        volts = (desk.volts(net) or 0) if net else 0
        rating = (
            f" Pick one rated for at least {_rating(volts)} V, about twice the {volts:.1f} V it sees." if volts else ""
        )
        if not new or not old:
            return (
                f"{capital(spare_of(spare))} is what the design asks for.{cite(spare)} {sums.text}{cite(sums)}{rating}"
            )
        if abs(new / old - 1) < 0.011:
            return f"Yes. {amount(new, 'F')} is the value {ref} already has.{cite(spare)}{rating}"
        ratio = new / old
        if role == "crystal":
            return (
                f"No. {ref} loads the crystal, and its value trims the beat, so {amount(new, 'F')} instead "
                f"of {amount(old, 'F')} can make it drift or not start.{cite(sums)} Keep the value and use the "
                f"C0G type."
            )
        if role == "delay":
            d = sums.data
            return (
                f"It would run, but the timing changes. {sums.text}{cite(sums)} A different value here makes "
                f"that pause longer or shorter in proportion."
            )
        if ratio > 1:
            much = (
                f" At {ratio:.0f} times the size it also draws a bigger gulp of current when you plug in, so do "
                f"not go further."
                if ratio > 9
                else ""
            )
            return (
                f"Yes, {amount(new, 'F')} in place of {amount(old, 'F')} is fine for {ref}. It "
                f"holds {desk.line(net) if net else 'the line'} steady, and more capacity only does that "
                f"better.{cite(sums)}{rating}{much}"
            )
        others = sums.data.get("others") or []
        help_ = (
            f" {names(others, 4)} on the same line help{'s' if len(others) == 1 else ''}, but do not count on that."
            if others
            else ""
        )
        reg = next((r for r in desk.regs if net in (desk.regs[r]["out"], desk.regs[r]["in"])), None)
        risk = (
            f" {reg} needs enough capacitance next to it, and too little can make its output wobble."
            if reg and role == "reserve"
            else ""
        )
        return (
            f"I would not. {amount(new, 'F')} is {'about half' if ratio > 0.4 else 'a small part'} of "
            f"the {amount(old, 'F')} that {ref} should have, so dips "
            f"on {desk.line(net) if net else 'its line'} get deeper.{cite(sums)}{risk}{help_} A meter would "
            f"show the same steady voltage either way."
        )
    if kind == "regulator" and ref in desk.regs:
        reg, sums = desk.regs[ref], look.sums(ref)
        d = sums.data
        part = desk.board.parts[ref]
        if offer and re.search(r"[A-Za-z]{2}", offer):
            known, mine = desk.pinout(offer), desk.pinout(part.value)
            volts = volts_of(offer) or volts_of(re.sub(r".*" + re.escape(offer), offer, text, flags=re.I))
            said = []
            if volts and abs(volts - reg["volts"]) > 0.05:
                return (
                    f"No. {offer} gives {volts:g} V and {ref} has to make {reg['volts']:g} V "
                    f"for {desk.line(reg['out'])}.{cite(sums)}"
                )
            if not known:
                return (
                    f"I do not know the pins of {offer}, so check three things in its datasheet. It must "
                    f"give {reg['volts']:g} V, its pins must match those of the {desk.value(ref)}, and it must manage "
                    f"with {d['drop']:.2f} V between input and output.{cite(sums, spare)}"
                )
            if mine and (known[0], known[1]) != (mine[0], mine[1]):
                said.append(
                    f"Not on the same pads. The {desk.value(ref) or 'part'} there has its input on pin {mine[0]} "
                    f"and output on pin {mine[1]}, while a part of the {offer} family uses pin {known[0]} and "
                    f"pin {known[1]}.{cite(spare)}"
                )
                fits = known[2] < d["drop"]
                said.append(
                    f"Electrically it {'could do' if fits else 'would struggle with'} the job: it needs "
                    f"about {known[2]:g} V of headroom and has {d['drop']:.2f} V.{cite(sums)} You would need short "
                    f"wires and care to make it fit."
                )
                return " ".join(said)
            fits = known[2] < d["drop"] - 0.05
            mine_case, new_case = _case(part.value), _case(offer)
            if mine_case and new_case and mine_case != new_case:
                return (
                    f"Not straight on the pads. {ref} is a small {mine_case} part and the {offer} family usually "
                    f"comes in {new_case}, so the pads do not line up.{cite(spare)} "
                    f"Electrically it {'would do' if fits else 'would struggle'}: it needs about {known[2]:g} V of "
                    f"headroom and has {d['drop']:.2f} V.{cite(sums)}"
                )
            pins = "The input and output pins match" if mine else "Check that its pins match"
            said.append(
                f"{'Yes, it should do' if fits and mine else 'It would struggle' if not fits else 'Possibly'}. {pins}, "
                f"it needs about {known[2]:g} V of headroom and has {d['drop']:.2f} V.{cite(sums)}"
            )
            said.append(
                f"It can pass about {amount(known[3], 'A')}, against {amount(reg['limit'], 'A')} for the "
                f"original. Make sure you buy the {reg['volts']:g} V version in the same package.{cite(spare)}"
            )
            return " ".join(said)
        named = next((w for w in re.findall(r"[A-Za-z]{2,}\d{3,}[\w.-]*", text) if len(w) >= 5), "")
        if named and re.sub(r"[_\s]", "", part.value).upper().startswith(named.upper()):
            return (
                f"Yes, that is the part this board was drawn with. Buy the {reg['volts']:g} V version, since the same "
                f"name is sold for other voltages, as {spare_of(spare)}.{cite(spare)} Match the dot or the wide tab to "
                "the old one before you solder."
            )
        return (
            f"The straight replacement is {spare_of(spare)}.{cite(spare)} Another one works if it "
            f"gives {reg['volts']:g} V, has the same pin order, needs less than {d['drop']:.2f} V of "
            f"headroom and can pass the current you want.{cite(sums)}"
        )
    if kind == "fuse":
        return (
            f"Only with a fuse of the same rating and size: {spare_of(spare)}.{cite(spare)} Never bridge it "
            f"with wire or fit a bigger one. It is what stops the board and the cable from overheating when "
            f"something shorts."
        )
    if kind == "crystal":
        same = offer and re.sub(r"[^\d.]", "", offer) == re.sub(r"[^\d.]", "", value)
        if offer and not same:
            return (
                f"No. {ref} is {value}, and the program and the USB timing count on that beat, so {offer} would "
                f"make everything run at the wrong speed or not at all.{cite(look.part(ref))} "
                f"Use {spare_of(spare)}.{cite(spare)}"
            )
        return (
            f"Use the same frequency in the same "
            f"case: {spare_of(spare)}.{cite(spare)} {job(desk, ref)}{cite(look.part(ref))}"
        )
    if kind in ("led", "diode"):
        sums = look.sums(ref)
        what = (
            "Any colour of the same size works, though the brightness will differ"
            if kind == "led"
            else f"Use the same type: {spare_of(spare)}"
        )
        return (
            f"{what}.{cite(spare)} {sums.text + cite(sums) if sums else ''} Mind the "
            f"direction: {'the marked end is the cathode' if kind == 'led' else 'the stripe marks the cathode'}."
        )
    if desk.kinds[ref] == "regulator":
        return (
            f"The straight swap is {spare_of(spare)}.{cite(spare)} Another make must give the same voltage "
            f"in the same package with the same pin order. Compare the two data sheets before you order."
        )
    why = "The pads are shaped for it."
    if kind == "chip":
        why = "A chip with another name has other pins, and the program is made for this one."
    return f"For {desk.who(ref)} only the same part will do: {spare_of(spare)}.{cite(spare)} {why}"


_CASES = (
    (r"1117", "SOT-223"),
    (r"XC6206|MCP170|ME6206|662K", "SOT-23"),
    (r"HT7[1357]", "SOT-89"),
    (r"78\d\d", "TO-220"),
    (r"AP2112|LP2985|MIC52|RT9\d{3}|SPX3819|TLV70|ME6211|AP212", "SOT-23-5"),
)


def _case(name: str) -> str:
    return next((case for p, case in _CASES if re.search(p, name, re.I)), "")


def _rating(volts: float) -> str:
    return next((f"{v:g}" for v in (6.3, 10, 16, 25, 50) if v >= 1.8 * volts), "50")


def _why_value(look: Look, ref: str) -> str:
    sums = look.sums(ref)
    return f"{sums.text}{cite(sums)}" if sums else job(look.desk, ref)


def _feed(look: Look) -> str:
    desk, asked = look.desk, look.asked
    volts, entry = asked.volts, desk.supply["net"]
    battery = bool(re.search(r"batter|li-?po|li-?ion|lithium|18650", asked.text, re.I))
    if volts is None and battery:
        volts = 3.7
    net = asked.nets[0] if asked.nets else (main_net(desk, asked.parts[0]) if asked.parts else entry) or entry
    if not asked.nets and volts and any(abs(volts - (desk.volts(n) or 0)) < 0.25 for n in desk.power):
        net = min(desk.power, key=lambda n: abs(volts - (desk.volts(n) or 0)))
    healthy, spot = desk.volts(net), look.spot(f"V:{net}")
    said = []
    if volts is None:
        s = look.spot(f"V:{entry}")
        said.append(
            f"This board is made to take {desk.supply['volts']:g} V at {desk.who(desk.supply['part'])}, "
            f"and {desk.line(entry)} should then read {s.data['healthy']}.{cite(s)}"
        )
    elif healthy:
        need = max([r["volts"] + r["dropout"] for r in desk.regs.values() if r["in"] == net], default=0)
        reg = next((r for r in desk.regs if desk.regs[r]["in"] == net), None)
        users = [r for r in desk.on(net) if desk.kinds[r] == "chip"]
        if volts > healthy * 1.12:
            hot = (
                f" {capital(names([desk.who(r) for r in users], 3))} sit{'s' if len(users) == 1 else ''} "
                f"straight on that line and could be damaged."
                if users
                else ""
            )
            said.append(
                f"No, not there. {capital(desk.line(net))} is meant to be {spot.data['healthy']}, and {volts:g} "
                f"V is well above it.{cite(spot)}{hot}"
            )
            if reg and not users:
                said.append(
                    f"{desk.regs[reg]['volts']:g} V would still come out of {reg} if its input rating "
                    f"allows {volts:g} V, but it would burn {volts - desk.regs[reg]['volts']:.1f} V times the current "
                    f"as heat.{cite(look.sums(reg))}"
                )
        elif volts < healthy * 0.88 and not reg:
            said.append(
                f"Too low for that spot. {capital(desk.line(net))} should be {spot.data['healthy']}, "
                f"and {volts:g} V leaves everything after it short.{cite(spot)}"
            )
        elif reg and volts < need:
            said.append(
                f"Not reliably. {capital(desk.who(reg))} needs about {need:.1f} V in to give a "
                f"steady {desk.regs[reg]['volts']:g} V, and {volts:g} V is below that.{cite(look.sums(reg))}"
            )
        elif reg:
            slack = volts - need
            lead = (
                f"Only while the cell stays above about {need:.1f} V"
                if battery and volts == 3.7
                else f"It can work, with {slack:.1f} V to spare"
            )
            said.append(
                f"{lead}: {desk.who(reg)} needs about {need:.1f} V in for a steady {desk.regs[reg]['volts']:g} "
                f"V.{cite(look.sums(reg))}"
                + (
                    " A charger's switch-on resistors play no part when you feed the line directly."
                    if net == entry and "cc" in desk.supply
                    else ""
                )
            )
        else:
            fed = desk.feeders(net)
            back = f" Do not have {desk.who(fed[0])} and an outside supply on it at the same time." if fed else ""
            said.append(f"{volts:g} V fits {desk.line(net)}, which should be {spot.data['healthy']}.{cite(spot)}{back}")
    else:
        fact = look.net(net)
        who = [r for r in desk.on(net) if desk.kinds[r] in ("diode", "regulator", "chip")]
        said.append(
            f"The bench only solved this board running from {desk.who(desk.supply['part'])}, so it has no "
            f"healthy figure for {desk.line(net)}.{cite(fact)}"
        )
        said += [f"{job(desk, r)}{cite(look.part(r))}" for r in who[:2]]
        after = next(
            (
                r
                for w in who
                if desk.kinds[w] == "diode"
                for n in desk.nets(w)
                if n != net
                for r in desk.on(n)
                if desk.kinds[r] == "regulator"
            ),
            None,
        )
        if after:
            pins = desk.pinout(desk.board.parts[after].value)
            out = volts_of(desk.board.parts[after].value)
            if pins and out and volts:
                enough = volts - 0.3 >= out + pins[2]
                said.append(
                    f"That leads to {after}, {an(desk.value(after))}. It needs about {out + pins[2] + 0.3:.1f} V at "
                    f"this pin to give {out:g} V, so {volts:g} V "
                    f"is {'enough' if enough else 'too little'}.{cite(look.part(after))}"
                    + (f" The rest turns to heat: {volts - 0.3 - out:.1f} V times the current." if enough else "")
                )
    if battery:
        if volts == 3.7 and re.search(r"li-?po|li-?ion|lithium|18650", asked.text, re.I):
            said.append(
                "A lithium cell runs from about 4.2 V full to 3.0 V empty, so judge it by the low end. It also "
                "needs its own charger and protection, and this board has neither unless the drawing shows one."
            )
        said.append(safety.BATTERY)
    return " ".join(said)


def _safe(look: Look) -> str:
    desk = look.desk
    fact = look.about()
    said = [
        f"This board runs from {desk.supply['volts']:g} V, which is too low to give you a "
        f"shock.{cite(fact)} What can hurt you is heat, and what can hurt the board is a probe that "
        f"slips."
    ]
    short = [
        r
        for r in look.checked.get("rows", [])
        if r["id"].startswith("R:") and r["id"][2:] in desk.power and r["state"] == "low"
    ]
    if short:
        said.append(
            f"But you measured {short[0]['display']} {place(desk, short[0]['id'])}, so do not power it "
            f"until that short is found.{cite(look.mine(short[0]['id']))}"
        )
    said += [safety.CAPACITORS, safety.HEAT]
    return " ".join(said)


def _count(look: Look) -> str:
    desk, asked = look.desk, look.asked
    kind = asked.group or (desk.kinds[asked.parts[0]] if asked.parts else "")
    about = look.about()
    if kind:
        refs = [r for r, k in desk.kinds.items() if k == kind]
        rows = [f"{r}{f' ({v})' if (v := desk.value(r)) else ''}" for r in refs]
        return (
            f"{capital(count(len(refs)))} {plural(kind) if len(refs) != 1 else kind}: {names(rows, 14)}.{cite(about)}"
        )
    if asked.nets:
        return _on(look)
    kinds = sorted(about.data["kinds"].items(), key=lambda kv: -kv[1])
    rows = [f"{count(n)} {plural(k) if n > 1 else k}" for k, n in kinds]
    return f"{len(desk.board.parts)} parts on {len(desk.board.nets)} lines: {names(rows)}.{cite(about)}"


def _size(look: Look) -> str:
    desk, asked = look.desk, look.asked
    if not asked.parts:
        return _what(look)
    said = []
    for ref in asked.parts[:3]:
        spare = look.spare(ref)
        said.append(f"{ref} is {spare_of(spare)}.{cite(spare)}")
    footprint = desk.board.parts[asked.parts[0]].footprint
    said.append(f"In the board file its footprint is called {footprint.replace('_', ' ')}.")
    return " ".join([*said, job(desk, asked.parts[0]) + cite(look.part(asked.parts[0]))])


def _maker(look: Look) -> str:
    desk, about, src = look.desk, look.about(), look.desk.facts["source"]
    limits = desk.model.fault_list["outside"]
    if re.search(r"\b(?:see|know|tell|limits?|trust|sure|measured)\b", look.asked.text, re.I):
        return (
            f"The healthy readings are worked out from the design file, not measured on a real "
            f"board.{cite(about)} {src['built']} "
            f"What the bench cannot see: {'; '.join(lower(x) for x in limits)}."
        )
    who = (
        "It is your own board, read from the file you gave."
        if src["author"] == "you"
        else f"{desk.facts['name']} was designed by {src['author']} and shared under the {src['licence']} licence."
    )
    built = "Its healthy readings are worked out from the drawing." if src["author"] == "you" else src["built"]
    return f"{who}{cite(about)} {built}"


# ---- general questions, tied to this board

_HERE: tuple[tuple[str, Callable[[Desk], list[str]]], ...] = (
    (
        r"pull-?\s?(?:up|down)",
        lambda d: [
            r
            for r in d.facts["resistors"]
            if (e := set(d.ends(r))) & {d.model.ground, *d.power}
            and not e <= {d.model.ground, *d.power}
            and not any(d.kinds[x] == "led" for n in e if n != d.model.ground and n not in d.power for x in d.on(n))
            and d.divider(r) is None
        ],
    ),
    (r"divider", lambda d: next((s[2]["divider"] for r in d.facts["resistors"] if (s := d.divider(r))), [])),
    (r"dropout|headroom|ldo|regulator", lambda d: list(d.regs)),
    (
        r"decoupl|bypass\s+cap|capacitor|\bcaps?\b",
        lambda d: [r for n in d.power for r in d.on(n) if d.kinds[r] == "capacitor"],
    ),
    (
        r"\bcc\b|usb-?c|power\s+delivery",
        lambda d: [r for r in d.facts["resistors"] if (s := d.sums(r)) and "cc" in s.data],
    ),
    (r"schottky|diode", lambda d: sorted(d.facts.get("diodes", {}), key=lambda r: -d.now.amps.get(r, 0))),
    (r"\bleds?\b", lambda d: [r for r, k in d.kinds.items() if k == "led"]),
    (r"fuse", lambda d: [r for r, k in d.kinds.items() if k == "fuse"]),
    (r"ferrite|bead|inductor", lambda d: [r for r, k in d.kinds.items() if k == "ferrite"]),
    (r"crystal|oscillator", lambda d: [r for r, k in d.kinds.items() if k == "crystal"]),
    (r"resistor", lambda d: list(d.facts["resistors"])),
    (r"\brails?\b|\bnets?\b", lambda d: []),
)


_TERMS = (
    (
        r"schottky|\bdiodes?\b(?!\s+(?:mode|check))",
        "A diode lets current through one way only and takes a little voltage as its price. A Schottky "
        "takes less than an ordinary one.",
    ),
    (
        r"divider",
        "A voltage divider is two or more resistors in a row. The point between them sits at a fixed "
        "share of the full voltage.",
    ),
    (
        r"fuse",
        "A fuse opens when too much current flows, so a short cannot cook the board or the cable. Some "
        "kinds close again when they cool.",
    ),
    (
        r"\bcc\b|usb-?c",
        "A USB-C charger keeps its 5 V off until a resistor on one of the two CC lines tells it that "
        "something is plugged in.",
    ),
)


def _general(look: Look) -> str:
    desk, text = look.desk, look.asked.text
    term = next((words for p, words in _TERMS if re.search(p, text, re.I)), "") or next(
        (words for p, words in partner._GLOSSARY if p.search(text)), ""
    )
    said = [term] if term else []
    refs = next((find(desk) for p, find in _HERE if re.search(p, text, re.I)), [])
    if re.search(r"dropout|headroom", text, re.I) and desk.regs:
        ref = next(iter(desk.regs))
        s = look.sums(ref)
        d = s.data
        return (
            f"Dropout is the least extra voltage a regulator needs at its input to hold its output steady. "
            f"Here {ref} needs about {d['dropout']:g} V and has {d['drop']:.2f} V, "
            f"so {'it has room to spare' if d['spare'] > 0.4 else 'there is not much to spare'}: a sagging "
            f"input shows up as a sagging {desk.volts(desk.regs[ref]['out']):.1f} V.{cite(s)}"
        )
    if refs:
        ref = refs[0]
        sums = look.sums(ref)
        also = (
            f" {names(refs[1:], 4)} {'does' if len(refs) == 2 else 'do'} the same sort of work."
            if len(refs) > 1
            else ""
        )
        example = (
            sums.text + cite(sums) if sums and desk.kinds[ref] != "capacitor" else job(desk, ref) + cite(look.part(ref))
        )
        said.append(f"{example if example.startswith('On ') else 'On this board: ' + example}{also}")
    elif re.search(r"\bshort", text, re.I) and (s := look.spot(f"R:{desk.power[-1]}")):
        said.append(
            f"On this board, {desk.line(desk.power[-1])} to ground should read {s.data['healthy']} with the "
            f"power off, so a few ohms there would be a short.{cite(s)}"
        )
    elif re.search(r"\bol\b|open", text, re.I) and term:
        far = next((i for i, x in desk.spots.items() if i.startswith("R:") and x.value == OL and x.sure), None)
        if far and (s := look.spot(far)):
            said.append(f"On this board, {desk.label(far)} is a place where a healthy board can read OL.{cite(s)}")
    elif re.search(r"\bground|\bgnd", text, re.I) and term:
        g = look.net(desk.model.ground)
        said.append(f"Here {len(g.data['refs'])} of {len(desk.board.parts)} parts join ground.{cite(g)}")
    elif re.search(r"\brail|\bnets?\b|\bvolt", text, re.I) and term:
        lines = names([f"{desk.line(n)} ({desk.volts(n) or 0:.2f} V)" for n in desk.power])
        said.append(f"This board has {count(len(desk.power))}: {lines}.{cite(*[look.net(n) for n in desk.power[:2]])}")
    if not said:
        about = look.about()
        found = look.add(desk.find(look.asked.text), "Searched the parts of this board")
        if found and len(found.parts) <= 4:
            return " ".join(job(desk, r) + cite(found) for r in found.parts[:3])
        return (
            f"Nothing on this board answers that directly.{cite(about)} What can be worked out here is what "
            f"any part does, what any spot should read, and what changes when a part fails. "
            "Name a part or a line and ask again."
        )
    return " ".join(said)


_BY_KIND: dict[str, Callable[[Look], str]] = {
    "what": _what,
    "why": _why,
    "read": _read,
    "off": _off,
    "fail": _fail,
    "on": _on,
    "path": _path,
    "test": _test,
    "replace": _replace,
    "where": _where,
    "compare": _compare,
    "heat": _heat,
    "current": _current,
    "swap": _swap,
    "feed": _feed,
    "safe": _safe,
    "count": _count,
    "maker": _maker,
    "size": _size,
    "next": _next,
    "general": _general,
}
OFF_TOPIC = "That is not something this board can answer. Ask about one of its parts, a line, a reading or a fault."


def _which_pin(look: Look) -> str:
    """Which pins of a part carry the line that was asked for."""
    desk, asked, ref = look.desk, look.asked, look.asked.parts[0]
    own = desk.nets(ref)
    nets = [n for n in asked.nets if n in own]
    if not nets:
        volts = [q.value for q in quantities(asked.text) if q.unit == "V"]
        nets = [n for n in own for v in volts[:1] if (has := desk.volts(n)) and abs(has - v) < 0.08 * v][:1]
    if not nets:
        return ""
    pins = list(dict.fromkeys(p.number for p in desk.board.parts[ref].pads if p.net == nets[0] and p.number))
    spot = look.spot(f"V:{nets[0]}")
    reads = f" A healthy board reads {spot.data['healthy']} there.{cite(spot)}" if spot else ""
    both = " They are joined on the board, so any of them will do." if len(pins) > 1 else ""
    return (f"{capital(desk.line(nets[0]))} is on {'pins' if len(pins) > 1 else 'pin'} {names(pins)} "
            f"of {ref}.{cite(look.part(ref), look.net(nets[0]))}{both}{reads}")  # fmt: skip


def compose(look: Look) -> str:
    asked = look.asked
    if asked.unknown and not asked.parts and not asked.nets:
        return _unknown(look)
    needs = (
        asked.parts
        or asked.nets
        or asked.group
        or asked.kind
        in (
            "off",
            "fail",
            "test",
            "replace",
            "where",
            "path",
            "heat",
            "current",
            "swap",
            "feed",
            "safe",
            "count",
            "maker",
            "next",
            "general",
        )
    )
    if asked.parts and re.search(
        r"\b(?:common|often|usual|typical|likely)\w*\b[^?]*\b(?:fault|fail|problem|issue|break|die)", asked.text, re.I
    ):
        return (
            f"The drawing cannot say how often {asked.parts[0]} fails, only what would follow if it did. {_fail(look)}"
        )
    if asked.parts and re.search(r"\b(?:which|what)\s+(?:pins?|pads?|legs?)\b", asked.text, re.I) and (said := _which_pin(look)):
        return said
    return (_BY_KIND[asked.kind] if needs else _general)(look)


def follow(look: Look) -> list[str]:
    """Three questions that make sense next, about the same parts and never the one just asked."""
    desk, asked = look.desk, look.asked
    used = [r for f in look.facts.values() if f.kind != "board" for r in f.parts if r in desk.board.parts]
    refs = list(dict.fromkeys([*asked.parts, *used]))
    nets = list(dict.fromkeys([*asked.nets, *[n for f in look.facts.values() for n in f.nets if n in desk.board.nets]]))
    ref = refs[0] if refs else next(iter(desk.regs), desk.supply["part"])
    net = next((n for n in nets if n in desk.power), nets[0] if nets else desk.power[-1])
    out: list[tuple[str, str]] = []
    if look.checked.get("rows"):
        out.append(("next", "What should I measure next?"))
    top = next((s["part"] for s in look.checked.get("suspects", []) if s["part"]), None)
    if top and top != ref:
        out.append(("test", f"How do I test {top}?"))
    if desk.modes(ref):
        verb = {"short": "shorts", "stuck": "sticks", "dead": "dies"}.get(desk.modes(ref)[0].split("_")[0], "breaks")
        out.append(("fail", f"What happens if {ref} {verb}?"))
    if desk.kinds[ref] not in ("other", "connector"):
        out.append(("test", f"How do I test {ref}?"))
    out.append(
        (
            "read",
            f"What should {desk.line(net)} read?" if net != desk.model.ground else "Where can I put the black probe?",
        )
    )
    if desk.kinds[ref] in ("resistor", "capacitor", "regulator", "diode"):
        out.append(("swap", f"What can I use instead of {ref}?"))
    if net in desk.power and net != desk.supply["net"]:
        out.append(("path", f"Where does {desk.line(net)} come from?"))
    other = next((r for r in refs if r != ref and desk.jobs.get(r)), None)
    if other:
        out.append(("what", f"What does {other} do?"))
    out += [
        ("on", f"What else is on {desk.line(net)}?"),
        ("heat", "Which part should run warm?"),
        ("next", "What should I measure first?"),
    ]
    asked_words = re.sub(r"\W", "", asked.text.lower())
    kinds, picked = {asked.kind}, []
    for kind, q in out:
        if kind not in kinds and re.sub(r"\W", "", q.lower()) != asked_words:
            kinds.add(kind)
            picked.append(q)
    return picked[:3]


def gather(look: Look) -> None:
    """More evidence for a model than the rules needed: the places named, what feeds them and what they do."""
    desk, asked = look.desk, look.asked
    for ref in asked.parts[:3]:
        look.add(desk.part(ref)), look.add(desk.sums(ref))
    for net in asked.nets[:2]:
        look.add(desk.net(net)), look.add(desk.trace(net)), look.add(desk.spot(f"V:{net}"))
    if asked.kind in ("general", "maker", "count") or len(look.facts) < 2:
        look.add(desk.about())
    for row in look.checked.get("rows", [])[:6]:
        look.mine(row["id"])
    if look.checked.get("suspects"):
        look.suspects()


__all__ = ["OL", "Look", "cite", "cited", "compose", "follow", "gather", "number"]
