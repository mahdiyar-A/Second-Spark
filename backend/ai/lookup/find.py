"""Find a board on the shelf from a plain description, and say which facts match."""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from dataclasses import dataclass, field

from backend.ai import coach, offline
from backend.ai.text import fold
from backend.ai.verifier import check_answer

from . import prompts
from .board import names

SOURCE = "looked up on the shelf"
MOST = 6
_BLURB = "\0"  # marks a fact that only the description mentions, which counts for less
FIND_TIME = 7.0

# What people say, and the words on a card that mean the same. The last item names it in a sentence.
_WISHES = (
    (r"usb[\s-]?c\b|type[\s-]?c\b", ("USB-C socket",), "a USB-C socket"),
    (r"micro[\s-]?usb|usb[\s-]?micro", ("micro USB socket",), "a micro USB socket"),
    (r"mini[\s-]?usb|usb[\s-]?mini", ("mini USB socket",), "a mini USB socket"),
    (r"usb[\s-]?a\b(?!\s+\w)", ("USB-A plug",), "a USB-A plug"),
    (r"arduino", ("ATmega", "Arduino"), "an Arduino-style chip"),
    (r"(?<!usb )(?<!usb-c )(?<!usb c )\b(?:re)?charg(?:er|ing|es?)\b", ("battery charger",), "a battery charger"),
    (r"batter(?:y|ies)|li-?po\b|\bjst\b|18650|portable", ("battery plug",), "a battery plug"),
    (r"qwiic|stemma", ("Qwiic plug",), "a Qwiic plug"),
    (r"barrel|dc\s+jack", ("barrel jack",), "a barrel jack"),
    (r"screw\s+term\w+", ("screw terminals",), "screw terminals"),
    (r"\bsd\b|memory\s+card", ("SD card slot",), "an SD card slot"),
    (r"antenna", ("antenna plug",), "an antenna plug"),
    (r"wi-?fi|bluetooth|\bble\b|wireless", ("WiFi or Bluetooth",), "WiFi or Bluetooth"),
    (r"\blora\b|long\s+range", ("LoRa radio",), "a LoRa radio"),
    (
        r"sensors?\b(?<!motion sensor)(?<!weather sensor)",
        ("sensor", "I2C header", "Qwiic plug"),
        "a sensor or a header for one",
    ),
    (r"motors?\b|stepper|robot", ("motor driver",), "a motor driver"),
    (r"temperature|humidity|weather", ("weather sensor",), "a weather sensor"),
    (r"motion|gyro\w*|acceleromet\w+|\bimu\b", ("motion sensor",), "a motion sensor"),
    (r"display|screen|oled", ("display",), "a display"),
    (r"neopixel|ws2812|rgb|colou?r(?:ful)?\s+(?:leds?|lights?)|addressable", ("colour lights",), "colour lights"),
    (r"\bcan\s+bus\b", ("CAN bus",), "a CAN bus chip"),
    (r"rs-?485", ("RS-485",), "RS-485"),
    (r"ethernet|network\s+(?:port|socket)", ("network socket",), "a network socket"),
    (r"flash\s+(?:chip|memory)", ("flash memory",), "a flash memory"),
    (r"\bfuse", ("fuse",), "a fuse"),
    (
        r"\b(?:laptop|phone|tablet|tv|television|console|printer|microwave|toaster|fridge)s?\b",
        ("\1",),
        "a laptop, phone or appliance",
    ),
    (r"slide\s+switch", ("slide switch",), "a slide switch"),
)
_WISHES = tuple((re.compile(p, re.I), means, said) for p, means, said in _WISHES)
_COLOUR = re.compile(r"\b(blue|green|black|red|white|yellow|purple)\b(?!\s+(?:\w+\s+)?(?:leds?|lights?|lamps?))", re.I)
_LIGHT = re.compile(r"\b(blue|green|red|white|yellow|orange|amber)\s+(?:\w+\s+)?(?:led|light|lamp)", re.I)
_BUTTONS = re.compile(r"(?:\b(one|two|three|four|\d)\s+)?\bbuttons?\b", re.I)
_SMALL = re.compile(r"\b(?:small\w*|tiny|tiniest|little|compact|mini(?!\s*usb)|thumb)\b", re.I)
_BIG = re.compile(r"\b(?:big|bigger|biggest|large\w*)\b", re.I)
_NO = re.compile(r"\b(?:no|without|not|isn't|doesn't\s+have|except)\s+(?:an?\s+|any\s+|the\s+)?$", re.I)
_VOLTS = re.compile(r"(?<![\w.])(\d+(?:[.,]\d+)?)\s?v(?:olts?)?\b|(?<![\w.])(\d)v(\d)\b", re.I)
_PLAIN = set(
    "a an and any are arduino's be big board boards buy can chip circuit computer do does find for "
    "from get give has have "
    "i in is it its kind like little looking make me my need of on one or pcb plug please show "
    "small socket some something "
    "that the thing this to tiny want what which with without you your use uses using run runs work working make made "
    "there no not blue green black red white yellow purple about good best new old light lights led button buttons usb "
    "development project port connector little portable very really just where who whose by would could should".split()
)


@dataclass
class _Hit:
    card: dict
    weight: float = 0.0
    why: list[str] = field(default_factory=list)
    lacks: list[str] = field(default_factory=list)


def _words(card: dict) -> list[str]:
    return [str(w) for w in card.get("words") or []]


def _text(card: dict) -> str:
    return " ".join([card["name"], card["maker"], card["kind"], card["chip"], card["blurb"], *_words(card)]).lower()


def _size(card: dict) -> str:
    return f"{card['width']:g} by {card['height']:g} mm"


def _nice(word: str) -> str:
    return f"{word}, the chip of an Arduino" if word.startswith("ATmega") else word


def search(text: str, cards: list[dict]) -> tuple[list[_Hit], list[str]]:
    """The cards that match, best first, and the wishes that no board on the shelf meets."""
    clean, hits = (
        re.sub(r"\b(?:blue|black) pill\b", "STM32F103", " ".join(fold(text).text.split()), flags=re.I),
        [_Hit(c) for c in cards],
    )
    missing: list[str] = []
    strong = 0

    def wish(says: Callable[[dict], str], said: str, start: int, weight: float = 3.0, soft: bool = False) -> None:
        nonlocal strong
        against, found = bool(_NO.search(clean[:start])), 0
        for h in hits:
            fact = says(h.card)
            if fact and against:
                h.weight -= 50
            elif fact:
                h.weight += weight / 3 if fact.endswith(_BLURB) else weight
                fact = fact.removesuffix(_BLURB)
                h.why.append(fact)
                found += 1
            elif not against and not soft:
                h.lacks.append(said)
        strong += not against and not soft
        if not found and not against:
            missing.append(said)

    used: list[tuple[int, int]] = []
    for pattern, means, said in _WISHES:
        if m := pattern.search(clean):
            used.append(m.span())
            wish(
                lambda c, means=means, pattern=pattern: next(
                    (w for w in _words(c) if any(x in w for x in means)), c["name"] if pattern.search(c["name"]) else ""
                ),
                said,
                m.start(),
            )
    if m := _BUTTONS.search(clean):
        n = {"one": "1", "two": "2", "three": "3", "four": "4"}.get((m[1] or "").lower(), m[1] or "")
        used.append(m.span())
        wish(
            lambda c: next((w for w in _words(c) if re.fullmatch(rf"{n or '[0-9]+'} buttons?", w)), ""),
            f"{n} button{'' if n == '1' else 's'}" if n else "a button",
            m.start(),
        )
    if m := _LIGHT.search(clean):
        used.append(m.span())
        wish(
            lambda c: next((w for w in _words(c) if w == f"{m[1].lower()} light"), ""),
            f"a {m[1].lower()} light",
            m.start(),
        )
    if m := _COLOUR.search(clean):
        colour = m[1].lower()
        wish(lambda c: colour if c["mask"].lower() == colour else "", colour, m.start(), 2.0)
    for m in _VOLTS.finditer(clean):
        volts = float((m[1] or f"{m[2]}.{m[3]}").replace(",", "."))
        used.append(m.span())
        wish(
            lambda c, v=volts: f"makes {v:g} V" if v in c["rails"] else f"takes {v:g} V" if v == c["volts"] else "",
            f"{volts:g} V",
            m.start(),
            2.0,
        )
    for m in re.finditer(r"[a-z0-9][a-z0-9+.-]*[a-z0-9]", clean.lower()):
        word = m[0]
        if (
            word in _PLAIN
            or any(a < m.end() and m.start() < b for a, b in used)
            or _SMALL.fullmatch(word)
            or _BIG.fullmatch(word)
        ):
            continue
        stem = re.sub(r"(?:ing|s)$", "", word) if len(word) > 5 else word
        near = re.compile(rf"(?<![a-z0-9]){re.escape(stem)}" + ("" if len(stem) > 3 else r"(?![a-z])"))
        has = [bool(near.search(_text(c))) for c in cards]
        if not any(has):
            if re.search(r"\d", word):  # a chip or a model name that nobody here has
                strong += 1
                missing.append(clean[m.start() : m.end()])
                for h in hits:
                    h.lacks.append(missing[-1])
            continue
        rare = 1.0 + math.log(len(cards) / sum(has))
        chip = bool(re.search(r"\d", word))  # somebody who names a chip wants that chip
        wish(
            lambda c, near=near: _named(c, near),
            clean[m.start() : m.end()],
            m.start(),
            8.0 if chip else rare,
            soft=not chip,
        )
        strong += 1
    order = sorted(cards, key=lambda c: c["width"] * c["height"])
    middle = order[len(order) // 2]["width"] * order[len(order) // 2]["height"] if order else 0
    said_words = set(re.findall(r"[a-z0-9]+", clean.lower())) - {"board", "a", "the", "my", "an"}
    for h in hits:  # the name somebody uses for a board says more than any fact about it
        own = set(re.findall(r"[a-z0-9]+", h.card["name"].lower()))
        if h.why and (shared := said_words & own):
            h.weight += 1.5 * len(shared) + 2.0 * len(shared) / len(own) + (0.5 if h.card["checked"] == "hand" else 0)
    if (small := _SMALL.search(clean)) or _BIG.search(clean):
        for h in hits:
            area = h.card["width"] * h.card["height"]
            if area <= middle if small else area >= middle:
                rank = order.index(h.card) / max(len(order) - 1, 1)
                h.weight += 1.0 + (1 - rank if small else rank)
                h.why.append(_size(h.card))
        if not strong:
            strong = 1
    best = max((h.weight for h in hits), default=0)
    kept = [h for h in hits if h.weight > 0 and h.why and h.weight >= 0.45 * best] if strong else []
    kept = [h for h in kept if not h.lacks] or kept
    return sorted(kept, key=lambda h: (-h.weight, h.card["name"]))[:MOST], list(dict.fromkeys(missing))


def _named(card: dict, near: re.Pattern) -> str:
    """The fact on the card that holds this word, in as few words as possible."""
    for value in (card["chip"], *_words(card)):
        if value and near.search(value.lower()):
            return value
    for key in ("name", "kind", "maker"):
        if near.search(card[key].lower()):
            return {"maker": f"made by {card[key]}"}.get(key, card[key])
    if near.search(card["blurb"].lower()):
        return (
            next((s for s in re.split(r"(?<=\.)\s+", card["blurb"]) if near.search(s.lower())), card["blurb"]).rstrip(
                "."
            )
            + _BLURB
        )
    return ""


def _why(hit: _Hit) -> str:
    facts = list(dict.fromkeys(_nice(w) for w in hit.why))
    facts = [f for f in facts if not any(f != g and f.lower() in g.lower() for g in facts)]
    line = facts[0]
    for f in facts[1:4]:  # a whole sentence from the description stands on its own
        line += f". {f}" if len(f.split()) > 5 else f"; {f}"
    line = line[:1].upper() + line[1:]
    lacks = list(dict.fromkeys(hit.lacks))
    things = [re.sub("^an? ", "", x) for x in lacks if not _COLOUR.fullmatch(x)]
    if things:
        line += f". No {names(things[:2], last='or')} in its file"
    if colour := next((x for x in lacks if _COLOUR.fullmatch(x)), ""):
        line += f". It is {hit.card['mask']}, not {colour}"
    return line + "."


def _say(hits: list[_Hit], missing: list[str], count: int) -> str:
    if not hits:
        lead = (
            f"None of the {count} boards here has {names(missing[:3], last='or')}."
            if missing
            else f"Nothing in that matches a fact about the {count} boards here."
        )
        return f"{lead} Try the name of a chip, the sort of USB socket, a colour or a voltage."
    full = [h for h in hits if not h.lacks]
    if missing and (colour := next((x for x in missing if _COLOUR.fullmatch(x)), "")):
        missing = [f"the colour {colour}" if x == colour else x for x in missing]
    if missing:
        return (
            f"No board here has {names(missing[:3], last='or')}, as far as the files show. "
            f"{hits[0].card['name']} comes closest to the rest."
        )
    if not full:
        return f"No single board has all of that. {hits[0].card['name']} comes closest."
    if len(full) == 1:
        return f"One board fits: {full[0].card['name']}."
    if full[0].weight - full[1].weight < 0.05:
        return f"{len(full)} boards fit equally well."
    return f"{len(full)} boards fit. {full[0].card['name']} fits best."


def find(text: str, cards: list[dict], case_id: str | None = None) -> dict:
    hits, missing = search(text, cards)
    found = {
        "matches": [{"id": h.card["id"], "why": _why(h)} for h in hits],
        "text": _say(hits, missing, len(cards)),
        "source": SOURCE,
    }
    router = coach.get_router()
    clean, orders = offline.without_orders(fold(text).text)
    if not router.available or orders or not clean or offline.refuses(clean):
        return found
    pool = [h.card for h in hits] or cards[:100]
    reply = router.ask(
        prompts.shelf(clean, [_line(c) for c in pool]),
        ("ids", "text"),
        case_id=case_id,
        purpose="find",
        until=router.new_deadline(FIND_TIME),
    )
    if reply is None:
        return found
    known = {c["id"]: c for c in pool}
    ids = reply.data.get("ids")
    ids = [i for i in dict.fromkeys(map(str, ids if isinstance(ids, list) else [])) if i in known][:MOST]
    said = reply.data.get("text")
    said = prompts.tidy(said) if isinstance(said, str) else ""
    if not ids and hits:
        return found
    if hits:  # the facts decide what matches, the model only sets the order
        rows = {m["id"]: m for m in found["matches"]}
        found["matches"] = [rows[i] for i in ids] + [m for i, m in rows.items() if i not in ids]
    else:
        found["matches"] = [{"id": i, "why": known[i]["blurb"]} for i in ids]
    if (
        said
        and len(said.split()) <= 45
        and _honest(said, [_line(known[i]) for i in ids] + missing + [f"{len(cards)} boards"])
    ):
        found |= {"text": said, "source": f"{reply.source}, then checked"}
    elif ids and not hits:
        found["text"] = "No fact matches word for word. These come closest in what they are for."
    return found


def _honest(text: str, facts: list[str]) -> bool:
    known = " ".join(facts).lower()
    chips = [w.lower() for w in re.findall(r"\b(?=\w*\d)(?=\w*[A-Za-z])[\w-]{3,}\b", text)]
    return all(c in known for c in chips) and check_answer(text, None, None, facts, frozenset({"unknown_part"})).ok


def _line(card: dict) -> str:
    rails = ", ".join(f"{v:g} V" for v in card["rails"])
    return (
        f"{card['id']} | {card['name']} by {card['maker']} | {card['chip'] or card['kind']} "
        f"| {card['mask']}, {_size(card)} | "
        f"takes {card['volts']:g} V{f', makes {rails}' if rails else ''} "
        f"| {', '.join(_words(card)[:14])} | {card['blurb'][:160]}"
    )
