"""A few short notes worth knowing about one board, worked out from its circuit when somebody opens it."""

from __future__ import annotations

import re

from backend.ai import coach
from backend.engine.draft import ohms_of
from backend.engine.hypotheses import Predictions
from backend.engine.model import OL, show
from backend.engine.planner import plan
from backend.engine.update import Case, Clue

from . import prompts
from .agent import NUMBERED, Checker
from .answer import SOURCE, _may_call, budget
from .board import WARM, Desk, amount, capital, desk_of, names, watts
from .compose import Look, cite, count, number
from .understand import Asked

MOST = 5
NOTES_TIME = 6.0


def _is(look: Look, ref: str) -> str:
    """U3, the 3.3 V regulator."""
    return look.desk.who(ref)


def _yours(look: Look) -> list[str]:
    """What the readings so far say, and which one to take next."""
    rows, desk, said = look.checked.get("rows", []), look.desk, []
    off = [r for r in rows if r["state"] != "ok"]
    for r in off[:2]:
        fact = look.mine(r["id"])
        way = "lower" if r["state"] == "low" else "higher"
        said.append(
            f"{capital(desk.label(r['id']))} at {r['display']} is {way} than it should be. A healthy board "
            f"shows {r['healthy']}.{cite(fact)}"
        )
    if rows and not off:
        facts = [look.mine(r["id"]) for r in rows[:3]]
        lead = (
            f"Your {'reading fits' if len(rows) == 1 else f'{count(len(rows))} readings fit'} a healthy "
            f"board{cite(*facts)}."
        )
        said.append(lead + " If it still misbehaves, the fault is in a place these do not see.")
    fact = look.suspects()
    if off and fact:
        top = [f"{s['label']} ({100 * s['p']:.0f}%)" for s in fact.data["found"][:2]]
        said.append(f"What fits best so far is {names(top, last='or')}.{cite(fact)}")
    after = look.checked.get("next")
    if after and after["id"] in desk.spots:
        spot = look.spot(after["id"])
        said.append(
            f"The reading that would tell you most now is {desk.label(after['id'])}. Healthy "
            f"is {spot.data['healthy']}.{cite(spot)}"
        )
    return said


def _first(look: Look) -> str:
    """The two readings that split the suspects best before anything is known."""
    desk, pred = look.desk, look.desk.pred

    order = [(f"{k}:{n}") for k in "RV" for n in dict.fromkeys([desk.supply["net"], *desk.power])]
    order = [i for i in order if i in desk.spots]  # the order of the workbench: look for a short before any power
    if len(order) >= 2 and order[0].startswith("R:"):
        ohms, volts = look.spot(order[0]), look.spot(next((i for i in order if i.startswith("V:")), order[1]))
        return (f"Before you give it power, measure {desk.label(order[0])}. Healthy is {ohms.data['healthy']}, and almost "
                f"nothing means a short.{cite(ohms)} If that is fine, take {desk.label(volts.key.removeprefix('spot:'))} "
                f"next and look for {volts.data['healthy']}.{cite(volts)}")  # fmt: skip

    def pick(case: Case, used: str = "") -> str:
        for step in plan(pred, case):
            if step.test.id in desk.spots and step.test.type in ("voltage", "resistance") and step.test.id != used:
                return step.test.id
        return ""

    one = pick(Case((), ()))
    if not one:
        return ""
    two = pick(Case((), (Clue(one, desk.spots[one].value),)), one)
    a = look.spot(one)
    text = f"With no clues yet, start with {desk.label(one)}. Healthy is {a.data['healthy']}.{cite(a)}"
    if two:
        b = look.spot(two)
        text += f" If that is right, take {desk.label(two)} next and look for {b.data['healthy']}.{cite(b)}"
    return text


def _weak(look: Look) -> str:
    """The part that takes the most supplies with it."""
    desk = look.desk
    route = {ref for n in desk.power for ref, _ in desk.path(n)} | {r for n in desk.power for r in desk.feeders(n)}
    small = [r for r in desk.facts.get("resistors", {}) if any(re.search(r"cc\d?", n, re.I) for n in desk.nets(r))]
    rows = []
    for ref in [*sorted(route), *small[:2]]:
        for mode in ("open", "dead"):
            if ref == desk.supply["part"] or mode not in desk.modes(ref):
                continue
            fact = desk.fail(ref, mode)
            lost = [n for n, was, now in fact.data["rails"] if now < 0.8 * was] if fact else []
            if lost:
                rows.append((len(lost), ref in route, ref, mode, lost))
    if not rows:
        return ""
    n, on_route, ref, mode, lost = max(rows, key=lambda r: (r[0], r[1]))
    fact = look.fail(ref, mode)
    many = (
        f"{'both' if n == 2 else f'all {count(n)}'} supply lines go down"
        if n == len(desk.power) and n > 1
        else (
            f"{desk.line(lost[0])} goes down"
            if n == 1
            else f"{count(n)} of the {count(len(desk.power))} supply lines go down"
        )
    )
    if on_route:
        how = "stops working" if mode == "dead" else "opens"
        return f"A lot hangs on {_is(look, ref)}. If it {how}, {many}.{cite(fact)}"
    return (
        f"The small resistor {ref} matters more than it looks. It tells a USB-C charger to switch on its 5 V. "
        f"If it opens, {many} with the plug that way up.{cite(fact)}"
    )


def _warm(look: Look) -> str:
    desk = look.desk
    rows = [(s.data["watts"], r) for r in desk.board.parts if (s := desk.sums(r)) and s.data.get("watts")]
    heat, ref = max(rows, default=(0, ""))
    if heat < 0.05:
        ref = next(iter(desk.regs), "")
        if not ref:
            return ""
        s = look.sums(ref)
        return (
            f"Nothing here should feel warm on its own. {capital(_is(look, ref))} heats up only when you "
            f"draw power from it, "
            f"{watts(0.1 * s.data['drop'])} for every 100 mA.{cite(s)}"
        )
    s = look.sums(ref)
    feel = "so a little warmth there is normal" if heat > WARM else "which you would hardly feel"
    why = (
        f" It drops {s.data['in']:.2f} V to {s.data['out']:.2f} V at {amount(s.data['amps'], 'A')}."
        if ref in desk.regs
        else ""
    )
    return f"The warmest part should be {_is(look, ref)}, at about {watts(heat)}, {feel}.{why}{cite(s)}"


def _lamp(look: Look) -> str:
    """A power light that says nothing about the supply that matters."""
    desk = look.desk
    for ref, reg in desk.regs.items():
        fact = desk.fail(ref, "dead")
        lights = [r for r in desk.board.parts if desk.kinds[r] == "led" and "power" in desk.jobs.get(r, "").lower()]
        if fact and lights and not fact.data["lights"] and reg["out"] in desk.power:
            return (
                f"The light {lights[0]} can fool you. It stays on when {_is(look, ref)} gives nothing, so a lit "
                f"board can still have no "
                f"{desk.volts(reg['out']):.1f} V.{cite(look.fail(ref, 'dead'), look.part(lights[0]))}"
            )
    return ""


def _odd(look: Look) -> str:
    """A healthy reading that looks wrong at first."""
    desk = look.desk
    for ref in desk.board.parts:
        spot = desk.spots.get(f"R:{ref}")
        marked = ohms_of(desk.board.parts[ref].value) if desk.kinds[ref] in ("ferrite", "resistor") else None
        if spot and marked and marked > 10 and spot.value < 1 and desk.kinds[ref] == "ferrite":
            return (
                f"{ref} is marked {desk.value(ref)}, yet a meter shows almost 0 Ω across it, and that is healthy. "
                f"The mark is what it does to fast ripples, not to a steady "
                f"current.{cite(look.part(ref), look.spot(f'R:{ref}'))}"
            )
        if spot and marked and spot.sure and spot.value < 0.9 * marked:
            return (
                f"{ref} is marked {desk.value(ref)}, but on the board a healthy one reads {show(spot.value, 'Ω')}, "
                f"because the meter also finds a way around it.{cite(look.spot(f'R:{ref}'))}"
            )
    for net, spot in ((s.net, s) for i, s in desk.spots.items() if i.startswith("R:") and s.net and not s.part):
        pull = next(
            (r for r in desk.on(net) if desk.kinds[r] == "resistor" and set(desk.nets(r)) & set(desk.power)), None
        )
        ohms = ohms_of(desk.board.parts[pull].value) if pull else None
        if ohms and spot.sure and spot.value != OL and net not in desk.power and spot.value > 1.15 * ohms:
            rail = next(n for n in desk.nets(pull) if n in desk.power)
            return (
                f"Ohms to ground from {desk.line(net)} should be about {show(spot.value, 'Ω')}, although "
                f"nothing of that size is there. "
                f"The meter goes through {pull} ({desk.value(pull)}) and then through everything "
                f"on {desk.line(rail)}.{cite(look.spot(f'R:{net}'))}"
            )
    return ""


def _missing(look: Look) -> str:
    """Protection this board does without."""
    desk = look.desk
    kinds = set(desk.kinds.values())
    into = desk.supply["net"]
    guard = [
        r
        for r in desk.facts.get("diodes") or {}
        if into in desk.nets(r) or any(r == s[0] for n in desk.power for s in desk.path(n))
    ]
    fact = look.about()
    if "fuse" not in kinds:
        cap = next((r for r in desk.on(into) if desk.kinds[r] == "capacitor" and "short" in desk.modes(r)), None)
        f = look.fail(cap, "short") if cap else None
        more = (
            f" A short in {cap} would pull {amount(f.data['amps'][1], 'A')}, and only the charger would limit it."
            if f
            else ""
        )
        return f"There is no fuse on this board.{more}{cite(f or fact)}"
    if not guard:
        return (
            f"Nothing on this board guards against power connected the wrong way round, so check plus and "
            f"minus before you feed a pin.{cite(fact)}"
        )
    return ""


def notes_for(pred: Predictions, board_view: dict, checked: dict, readings: dict[str, float]) -> dict:
    """Three to five notes. With readings, what those readings say comes first."""
    desk: Desk = desk_of(pred)

    def fresh() -> Look:
        return Look(desk, Asked("", "general"), readings, checked)

    look = fresh()
    texts = _yours(look) if checked.get("rows") else []
    makers = (_weak, _warm, _missing, _odd, _lamp) if texts else (_first, _weak, _lamp, _missing, _warm, _odd)
    for make in makers:
        if len(texts) >= (4 if checked.get("rows") else MOST):
            break
        if text := make(look):
            texts.append(text)
    notes, source = [number(t, look.facts) for t in texts[:MOST]], SOURCE
    router = coach.get_router()
    if router.available and notes and _may_call():
        better, said_by = _reword(router, notes, look, board_view)
        if said_by:
            notes, source = better, f"{said_by}, then checked"
    return {"notes": [{"text": t, "cites": c} for t, c in notes], "source": source}


def _reword(router, notes: list, look: Look, board_view: dict) -> tuple[list, str]:
    """A model may say a note better. It may not say anything else: any doubt keeps the first wording."""
    reply = router.ask(
        prompts.notes([t for t, _ in notes]),
        ("notes",),
        case_id=budget(look.desk.model.id),
        purpose="notes",
        until=router.new_deadline(NOTES_TIME),
    )
    said = reply.data.get("notes") if reply else None
    if not isinstance(said, list) or len(said) != len(notes):
        return notes, ""
    checker, out, changed = Checker(look, board_view), [], False
    for (text, cites), new in zip(notes, said, strict=True):
        new = prompts.tidy(new) if isinstance(new, str) else ""
        marks = [re.findall(r"\d+", m[1]) for m in NUMBERED.finditer(new)]
        same = sorted(n for m in marks for n in m) == sorted(str(c["n"]) for c in cites)
        figures = [sorted(re.findall(r"\d+(?:\.\d+)?", NUMBERED.sub("", t))) for t in (text, new)]
        refs = [set(re.findall(r"\b[A-Z]{1,4}\d+\b", t)) for t in (text, new)]
        by_label = {f.label[:120]: f for f in look.facts.values()}
        rows = {c["n"]: by_label[c["label"]] for c in cites if c["label"] in by_label}
        if (
            same
            and figures[0] == figures[1]
            and refs[0] == refs[1]
            and len(new.split()) <= 60
            and not checker.problems(new, rows)
        ):
            out.append((new, cites))
            changed = True
        else:
            out.append((text, cites))
    return out, reply.source if changed else ""
