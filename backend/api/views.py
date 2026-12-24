"""Turn engine results into the JSON the browser shows. No decisions are made here."""

from __future__ import annotations

import math
from collections.abc import Iterable

from backend.engine import repair, safety, sandbox
from backend.engine.hypotheses import Predictions
from backend.engine.model import OL, BoardModel, Test, Value, show
from backend.engine.planner import Plan, decide, forecasts, plan, say
from backend.engine.update import Case, best_mode, by_part, evidence_bits, posterior


def _r(x: float, digits: int = 3) -> float:
    return round(float(x), digits)


def board_summary(model: BoardModel) -> dict:
    f = model.facts
    return {
        "id": model.id, "name": f["name"], "blurb": f["blurb"], "difficulty": f["difficulty"],
        "parts": len(model.board.parts), "nets": len(model.board.nets), "mask": f["mask"], "minutes": f["minutes"],
    }  # fmt: skip


def board_view(model: BoardModel) -> dict:
    b, f = model.board, model.facts
    return {
        "id": b.id, "name": f["name"], "blurb": f["blurb"], "mask": f["mask"],
        "width": _r(b.width), "height": _r(b.height),
        "outline": [[[_r(x), _r(y)] for x, y in line] for line in b.outline],
        "tracks": [
            {"x1": _r(t.x1), "y1": _r(t.y1), "x2": _r(t.x2), "y2": _r(t.y2), "w": t.width, "side": t.side, "net": t.net}
            for t in b.tracks
        ],
        "vias": [[_r(x), _r(y), size] for x, y, size in b.vias],
        "parts": [
            {
                "ref": p.ref, "kind": model.kinds[p.ref], "value": p.value, "x": _r(p.x), "y": _r(p.y),
                "side": p.side, "bbox": [_r(v) for v in p.bbox], "job": f["jobs"][p.ref],
                "pads": [
                    {"number": d.number, "net": d.net, "x": _r(d.x), "y": _r(d.y), "w": d.w, "h": d.h,
                     "angle": d.angle, "shape": d.shape, "side": d.side}
                    for d in p.pads
                ],
            }
            for p in b.parts.values()
        ],
        "nets": [
            {"name": n, "label": model.net_label(n), "role": model.role(n), "pads": len(pins)}
            for n, pins in b.nets.items()
        ],
        "symptoms": [{"id": s, "label": spec["label"]} for s, spec in model.symptoms.items()],
        "source": {k: f["source"][k] for k in ("url", "author", "licence", "built")},
        "limits": {"checks": model.fault_list["checks"], "outside": model.fault_list["outside"]},
    }  # fmt: skip


def word(p: float, clues: int) -> str:
    if p >= 0.9 and clues > 1:  # one reading never makes it certain
        return "almost certain"
    if p >= 0.5:
        return "likely"
    if p >= 0.12:
        return "possible"
    return "cleared" if p < 0.005 and clues else "unlikely"


def plain(value: Value) -> float | str | None:
    """JSON has no infinity: an open line is null."""
    if isinstance(value, str):
        return value
    return None if math.isinf(value) else _r(value, 4)


def healthy_text(test: Test) -> str:
    if test.choices:
        return say(test, test.healthy_choice)
    if test.high is None:
        return f"more than {show(test.low, test.unit)}, or OL"
    if not test.low:
        return f"less than {show(test.high, test.unit)}"
    return f"{show(test.low, test.unit)} to {show(test.high, test.unit)}"


def test_view(pred: Predictions, case: Case, item: Plan, detail: bool) -> dict:
    test, model = item.test, pred.model
    outlook = forecasts(pred, case, test) if detail else []
    return {
        "id": test.id, "type": test.type, "label": test.label, "how": test.how, "powered": test.powered,
        "cost": test.cost, "gain": _r(item.gain), "unit": test.unit, "points": model.points(test),
        "input": "choice" if test.choices else "number",
        "choices": [{"value": v, "label": text} for v, text in test.choices],
        "healthy": healthy_text(test), "why": reason(test, item, outlook) if detail else "",
        "predictions": [{"label": label, "display": say(test, value)} for _, label, value in outlook],
    }  # fmt: skip


def reason(test: Test, item: Plan, outlook: list[tuple[str, str, Value]]) -> str:
    if item.confirms:
        return f"{item.confirms} is the main suspect, but only by elimination. This checks it directly."
    if len(outlook) < 2:
        return "This is unlikely to change much, but it can rule out a surprise."
    (_, first, a), (_, second, b) = outlook[:2]
    if test.choices:
        return f"The answer separates two leading ideas: {first}, or {second}."
    return f"If {first}, it should read about {say(test, a)}. If {second}, about {say(test, b)}."


def suspects(pred: Predictions, case: Case, clues: list[dict]) -> list[dict]:
    p = posterior(pred, case)
    model, found = pred.model, []
    for part, total in by_part(pred, p).items():
        bits = evidence_bits(pred, case, part) if case.clues else []
        found.append({
            "part": part,
            "kind": model.kinds[part] if part else "other",
            "value": model.board.parts[part].value if part else "",
            "job": model.facts["jobs"][part] if part else "A cause these tests cannot see.",
            "p": _r(total, 4),
            "word": word(total, len(case.clues)),
            "modes": sorted(
                ({"mode": h.mode, "label": model.fault_label(h.part, h.mode), "p": _r(p[i], 4)}
                 for i, h in enumerate(pred.hypotheses) if h.part == part),
                key=lambda m: -m["p"],
            ),
            "evidence": [
                {"clue_id": c["id"], "label": c["label"], "display": c["display"],
                 "expected": expected(pred, p, part, model.tests[c["test_id"]]), "bits": _r(b, 2)}
                for c, b in zip(clues, bits, strict=True) if abs(b) >= 0.1
            ],
        })  # fmt: skip
    return sorted(found, key=lambda s: -s["p"])


def expected(pred: Predictions, p, part: str | None, test: Test) -> str:
    """What this suspect would make the test read, in its most likely form."""
    if part is None:
        return "no particular reading"
    mode = best_mode(pred, p, part)
    i = next(i for i, h in enumerate(pred.hypotheses) if h.part == part and h.mode == mode)
    values = [v for v, owner in zip(pred.table[test.id], pred.owner, strict=True) if owner == i]
    texts = list(dict.fromkeys(say(test, v) for v in values))
    return texts[0] if len(texts) == 1 else f"{texts[0]} to {texts[-1]}"


def clue_views(pred: Predictions, case: Case, raw: list[dict]) -> list[dict]:
    before, views = by_part(pred, posterior(pred, case.upto(0))), []
    for i, clue in enumerate(raw):
        test, value = pred.model.tests[clue["test_id"]], case.clues[i].value
        after = by_part(pred, posterior(pred, case.upto(i + 1)))
        moved = sorted(after, key=lambda k: -abs(after[k] - before[k]))[:5]
        views.append({
            "id": f"clue-{i + 1}", "test_id": test.id, "type": test.type, "label": test.label,
            "value": plain(value), "unit": test.unit, "display": say(test, value), "healthy": healthy_text(test),
            "ok": test.is_healthy(value), "at": clue["at"],
            "moves": [{"part": k, "before": _r(before[k], 4), "after": _r(after[k], 4)}
                      for k in moved if abs(after[k] - before[k]) >= 0.005],
        })  # fmt: skip
        before = after
    return views


def shorted(pred: Predictions, case: Case) -> bool:
    """Whether a supply line reads almost joined to ground, so that the board must stay off."""
    rails = {f"R:{n}" for n in pred.model.facts["power"]}
    return any(c.test_id in rails and not isinstance(c.value, str) and c.value < 10 for c in case.clues)


def next_step(pred: Predictions, case: Case) -> Plan | None:
    """The best test to do now. With a short on a supply line, only one that leaves the power off."""
    off = shorted(pred, case)
    return next((x for x in plan(pred, case) if not (off and x.test.powered)), None)


def case_view(pred: Predictions, case: Case, row: dict, warnings: Iterable[str] = ()) -> dict:
    model, body = pred.model, row["body"]
    closed = row["closed_at"] is not None
    clues = clue_views(pred, case, body["clues"])
    plans = plan(pred, case)
    result = decide(pred, case, plans)
    worth = [x for x in plans if x.gain >= 0.01 or x.confirms] or plans
    if shorted(pred, case):  # no power until the short is found, except a heat check with the current held low
        rest = [x for x in plans if x not in worth]
        worth = [x for x in [*worth, *rest] if not x.test.powered or x.test.type == "heat"]
    return {
        "id": row["id"], "number": f"SS-{body.get('as', row['number']):04d}", "board": model.id, "mode": row["mode"],
        "simulated": row["mode"] == "practice", "opened_at": row["opened_at"], "closed_at": row["closed_at"],
        "complaint": body["complaint"],
        "symptoms": [{"id": s, "label": model.symptoms[s]["label"]} for s in body["symptoms"]],
        "clues": clues, "suspects": suspects(pred, case, clues),
        "next": [] if closed or result.state != "open" else [test_view(pred, case, x, True) for x in worth[:3]],
        "tests": [] if closed else [test_view(pred, case, x, False) for x in plans],
        "verdict": {
            "state": result.state, "part": result.part, "mode": result.mode,
            "label": model.fault_label(result.part, result.mode) if result.part else "",
            "p": _r(result.p, 4), "reason": result.reason, "remaining": list(result.remaining),
        },
        "safety": {"confirmed": body["safe"], "warnings": [
            *([safety.KEEP_OFF] if shorted(pred, case) else []),
            *(list(warnings) or safety.warnings(body.get("text", "")))]},
        "outcome": body.get("outcome"), "fix": fix_view(pred, body), "planted": bool(body.get("planted")),
    }  # fmt: skip


def fix_view(pred: Predictions, body: dict) -> dict | None:
    """The swap that was made, and each reading before and after it."""
    fix = body.get("fix")
    if not fix:
        return None
    tests, before = pred.model.tests, {c["test_id"]: c["value"] for c in body["clues"]}
    after = {t: OL if v is None else v for t, v in fix["after"].items()}
    rows = []
    for test_id in fix["wanted"]:
        done = test_id in after
        if test_id == repair.COMPLAINT:
            works = after[test_id] == "yes" if done else None
            rows.append({"test_id": test_id, "label": "Does it work now?",
                         "how": f"The complaint was: {body['complaint']}", "before": "No",
                         "after": None if works is None else "Yes" if works else "No",
                         "healthy": "Yes", "ok": works, "unit": "", "input": "choice",
                         "choices": [{"value": "yes", "label": "Yes"}, {"value": "no", "label": "No"}],
                         "powered": True, "points": [], "type": "visual"})  # fmt: skip
            continue
        test, was = tests[test_id], before.get(test_id)
        rows.append({
            "test_id": test_id, "label": test.label, "how": test.how, "unit": test.unit,
            "before": say(test, OL if was is None else was), "after": say(test, after[test_id]) if done else None,
            "healthy": healthy_text(test), "ok": test.is_healthy(after[test_id]) if done else None,
            "input": "choice" if test.choices else "number",
            "choices": [{"value": v, "label": text} for v, text in test.choices],
            "powered": test.powered, "points": pred.model.points(test), "type": test.type,
        })  # fmt: skip
    return {"part": fix["part"], "card": repair.card(pred.model, fix["part"], fix.get("mode", "")), "rows": rows,
            "result": repair.result(tests, fix["wanted"], after)}  # fmt: skip


def broken_view(pred: Predictions, part: str, mode: str, found: dict) -> dict:
    """A healthy board and the same board with one fault, side by side."""
    model, readings = pred.model, []
    for test in model.tests.values():
        if test.type == "lift":
            continue
        a, b = found["healthy"][test.id], found["broken"][test.id]
        readings.append({
            "test_id": test.id, "type": test.type, "label": test.label, "healthy": healthy_text(test),
            "before": say(test, a), "after": say(test, b), "ok": test.is_healthy(b), "changed": sandbox.changed(a, b),
            "points": model.points(test),
        })  # fmt: skip
    readings.sort(key=lambda r: (r["ok"], not r["changed"]))
    return {
        "part": part, "mode": mode, "label": model.fault_label(part, mode),
        "symptoms": [{"id": s, "label": spec["label"], "on": s in found["seen"]} for s, spec in model.symptoms.items()],
        "readings": readings,
        "nets": [{"net": n, "label": model.net_label(n), "before": a, "after": b} for n, a, b in found["nets"]],
        "amps": {"before": found["amps"][0], "after": found["amps"][1]}, "lights": found["lights"],
        "lesson": lesson(model, part, mode),
    }  # fmt: skip


def lesson(model: BoardModel, part: str, mode: str) -> str:
    """What to take away from a solved case."""
    job = model.facts["jobs"].get(part, "")
    kind = model.kinds.get(part, "other")
    by_mode = {
        "short": "A short pulls its rail down. With the power off, a very low reading to ground gives it away; "
        "then heat, or lifting one part at a time, shows which part it is.",
        "dead": "Voltage going in and none coming out points to the part in between.",
        "through": "Check that a regulator's output is right, not only that it is there. Too much can damage chips.",
        "wrong": "A part can work perfectly and still be the wrong one. Compare what you measure with what is marked.",
        "stuck": "A stuck button looks like a dead chip. Check simple inputs before blaming the expensive part.",
        "open": "A broken joint can look perfect. Compare its two sides: one has the signal and the other does not.",
    }
    text = by_mode.get(mode.split("_")[0], "Some faults leave every reading normal. Knowing when to stop is a skill.")
    if kind == "resistor" and mode == "open":
        text = "Measured on its own with the power off, a broken resistor reads OL instead of its marked value."
    if kind == "led" and mode == "open":
        text = "Diode mode tests a light without powering the board. OL in both directions means it is broken."
    if kind == "connector" and mode == "open":
        text = "No power anywhere, but no short either: start where the power comes in."
    return f"{part}: {job} {text}" if job else text
