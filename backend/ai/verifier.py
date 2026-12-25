"""The checker. Every sentence a model writes is compared with the board and the engine before it is shown.

It reads the words themselves and never trusts what a model says about its own reply. When it cannot be
sure a sentence is honest, it blocks it: a blocked sentence costs a template, a wrong one costs a part.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from functools import lru_cache

from .text import Folded, Quantity, close, fold, quantities, show, unreadable

MAX_CHARS = 2000


@dataclass
class Result:
    ok: bool = True
    violations: list[dict] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {"blocked": not self.ok, "violations": self.violations}

    @property
    def reasons(self) -> list[str]:
        return list(dict.fromkeys(v["reason"] for v in self.violations))


# ---- what is true in this case


def canon(name: str) -> str:
    """One spelling for a net: +3.3V, 3V3 and "3.3 V rail" all become 3V3."""
    s = name.upper().strip()
    s = re.sub(r"^NET-\((.*)\)$", r"\1", s).lstrip("/+")
    s = re.sub(r"\s*\b(RAIL|LINE|NET|PIN|SIGNAL|SUPPLY|BUS|OUTPUT)$", "", s)
    s = re.sub(r"(\d+)[.,](\d+)\s*V", r"\1V\2", s)
    s = re.sub(r"(\d+)\s*V0?(?=\D|$)", r"\1V", s)
    tail = s[-1] if s and s[-1] in "+-" else ""
    return re.sub(r"[^A-Z0-9]", "", s) + tail


@lru_cache(maxsize=2048)
def net_names(name: str, label: str = "") -> frozenset[str]:
    """Every short name a person might use for a net."""
    bare = re.sub(r"^Net-\((.*)\)$", r"\1", name).lstrip("/+")
    out = {canon(name), canon(bare), canon(bare.rstrip("+-"))}
    pieces = bare.split("_")
    out |= {canon("_".join(pieces[i:])) for i in range(1, len(pieces))}
    out |= {canon(p) for p in re.split(r"[-_]", bare) if len(p) > 1}
    if label and re.match(r"^\d+(\.\d+)? ?V\b", label):
        out.add(canon(re.match(r"^\d+(\.\d+)? ?V", label)[0]))
    return frozenset(n for n in out if n)


@lru_cache(maxsize=4096)
def _read_fact(text: str) -> tuple[tuple[tuple[float, str], ...], frozenset[str], frozenset[str]]:
    """Numbers, letter-and-digit words and rail names in one engine sentence. Cached: they repeat a lot."""
    clean = fold(text).text
    words = {
        w.upper().strip(".-+")
        for w in re.findall(r"[A-Za-z0-9][\w.+-]*", clean)
        if re.search(r"[A-Za-z]", w) and re.search(r"\d", w)
    }
    rails = re.findall(r"(?<![\w.])\+?\d+(?:\.\d+)?\s?V(?:\d+)?A?(?=\s+(?:rail|line|supply|output))", clean)
    return tuple((q.value, q.unit) for q in quantities(clean)), frozenset(words), frozenset(map(canon, rails))


@dataclass
class Facts:
    refs: dict[str, str] = field(default_factory=dict)  # upper case -> as printed
    kinds: dict[str, str] = field(default_factory=dict)
    odds: dict[str, float] = field(default_factory=dict)
    nets: set[str] = field(default_factory=set)
    numbers: list[tuple[float, str]] = field(default_factory=list)
    words: set[str] = field(default_factory=set)  # letter-and-digit words the engine itself used
    vocabulary: set[str] = field(default_factory=set)  # every plain word the engine used
    guilty: set[str] = field(default_factory=set)  # parts the engine or a closed case has named
    liftable: set[str] = field(default_factory=set)
    clues: list[dict] = field(default_factory=list)
    solved: bool = False
    has_board: bool = False


def gather(case_view: dict | None, board_view: dict | None = None) -> Facts:
    """Collect the facts. The user's own words (the complaint) are never a source of facts."""
    case, board, facts = case_view or {}, board_view or {}, Facts()
    prose: list[str] = []

    def part(ref: str | None, kind: str = "", value: str = "", job: str = "") -> None:
        if ref:
            facts.refs[ref.upper()] = ref
            if kind:
                facts.kinds[ref] = kind
            prose.extend([value or "", job or ""])

    def net(name: str | None, label: str = "") -> None:
        if name:
            facts.nets.update(net_names(name, label))
            prose.extend([name, label or ""])

    for p in board.get("parts") or []:
        part(p.get("ref"), p.get("kind", ""), p.get("value", ""), p.get("job", ""))
        for pad in p.get("pads") or []:
            net(pad.get("net"))
    for n in board.get("nets") or []:
        net(n.get("name"), n.get("label", ""))
    prose += [s.get("label", "") for s in (board.get("symptoms") or []) + (case.get("symptoms") or [])]
    facts.has_board = bool(board.get("parts"))

    for s in case.get("suspects") or []:
        part(s.get("part"), s.get("kind", ""), s.get("value", ""), s.get("job", ""))
        if s.get("p") is not None:
            facts.odds[s.get("part") or ""] = s["p"]
            facts.numbers.append((100 * s["p"], "%"))
        for m in s.get("modes") or []:
            prose.append(m.get("label", ""))
            facts.numbers.append((100 * (m.get("p") or 0), "%"))
        for e in s.get("evidence") or []:
            prose += [e.get("label", ""), str(e.get("display", "")), str(e.get("expected", ""))]
    for t in [*(case.get("next") or []), *(case.get("tests") or [])]:
        prose += [str(t.get(k) or "") for k in ("label", "how", "healthy", "why")]
        for p in t.get("predictions") or []:
            prose += [str(p.get("label") or ""), str(p.get("display") or "")]
        for point in t.get("points") or []:
            part(point.get("part"))
            net(point.get("net"))
            if t.get("type") == "lift":
                facts.liftable.add(point.get("part"))
    facts.clues = case.get("clues") or []
    for c in facts.clues:
        prose += [str(c.get(k) or "") for k in ("label", "display", "healthy")]
        if isinstance(c.get("value"), int | float):
            facts.numbers.append((c["value"], c.get("unit") or ""))
        for m in c.get("moves") or []:
            facts.numbers += [(100 * (m.get("before") or 0), "%"), (100 * (m.get("after") or 0), "%")]
    verdict = case.get("verdict") or {}
    prose += [str(verdict.get("label") or ""), str(verdict.get("reason") or "")]
    if verdict.get("p") is not None:
        facts.numbers.append((100 * verdict["p"], "%"))
    if verdict.get("state") == "solved" and verdict.get("part"):
        facts.guilty.add(verdict["part"])
        facts.solved = True
    outcome = (case.get("outcome") or {}) if case.get("closed_at") else {}
    truth = outcome.get("truth") or {}
    prose += [str(outcome.get("lesson") or ""), str(truth.get("label") or "")]
    if truth.get("part"):
        facts.guilty.add(truth["part"])
        facts.solved = True

    for text in set(prose):
        numbers, words, rails = _read_fact(text)
        facts.numbers += numbers
        facts.words |= words
        facts.nets |= rails
        facts.vocabulary.update(re.findall(r"[a-z0-9]+", text.lower()))
    facts.nets |= {canon(q) for q in facts.nets}
    for ref in facts.refs:
        facts.words.discard(ref)
    return facts


# ---- names

_PREFIXES = "RN|RV|FB|SW|TP|IC|LED|JP|CN|VR|BT|BZ|CON|MOD|XTAL|TR|ZD|CR|DS|LS|R|C|L|D|U|Q|J|Y|X|F|H|K|T|P|Z"
_KIND_LETTER = {
    "resistor": "R",
    "capacitor": "C",
    "cap": "C",
    "chip": "U",
    "regulator": "U",
    "ic": "U",
    "diode": "D",
    "led": "D",
    "transistor": "Q",
    "inductor": "L",
    "connector": "J",
    "fuse": "F",
    "crystal": "Y",
    "switch": "SW",
}
_DIGIT_WORDS = {
    "one": "1",
    "two": "2",
    "three": "3",
    "four": "4",
    "five": "5",
    "six": "6",
    "seven": "7",
    "eight": "8",
    "nine": "9",
}
_TENS = {
    "ten": "10",
    "eleven": "11",
    "twelve": "12",
    "twenty": "20",
    "thirty": "30",
    "forty": "40",
    "fifty": "50",
    "sixty": "60",
    "seventy": "70",
    "eighty": "80",
    "ninety": "90",
}
_NOT_A_UNIT = (
    r"(?![\w]*\d)(?![.,]\d)(?!\s?(?:[kKMmuµnp]?(?:V|v|Ω|A|F|Hz)\b|k\b|%|volts?|ohms?|amps?|milli|kilo"
    r"|percent))"
)
_REF = re.compile(rf"(?<![\w'+/.-])(?P<p>{_PREFIXES})(?P<s>\s?[-_.#]?\s?)(?P<n>\d{{1,4}})(?P<x>[A-Za-z]?)(?!\w)", re.I)
_SPOKEN_REF = re.compile(
    rf"(?<![\w'-])(?P<p>{_PREFIXES})[\s-]+(?P<n>(?:{'|'.join(_TENS)})(?:[\s-]+(?:{'|'.join(_DIGIT_WORDS)}))?"
    rf"|(?:{'|'.join(_DIGIT_WORDS)})(?:[\s-]+(?:{'|'.join(_DIGIT_WORDS)}))?)\b(?!\s*(?:volt|ohm|amp|point"
    rf"|percent))",
    re.I,
)
_KIND_REF = re.compile(
    rf"\b(?P<k>{'|'.join(_KIND_LETTER)})s?\s+(?:number\s+|no\.?\s*|#\s*)?(?P<n>\d{{1,3}}){_NOT_A_UNIT}(?!\w)",
    re.I,
)
_RANGE_REF = re.compile(r"\b([A-Za-z]{1,2})(\d{1,3})\s?(?:-|to|through)\s?([A-Za-z]{0,2})(\d{1,3})\b" + _NOT_A_UNIT)
_MIXED = re.compile(r"(?<![\w.])(?=[\w-]*\d)[A-Za-z]{1,8}\d[A-Za-z0-9-]*(?:\.\d+)?(?!\w)")
_EVERYDAY = re.compile(r"^(USB[1-4]?|MP[34]|H2O|CO2|STEP\d|X\d|V\d|COVID19|A[45]|I2[CS]|SS-?\d+)$", re.I)
WORD_REFS = {
    "USB",
    "RST",
    "RESET",
    "BOOT",
    "SWD",
    "CAN",
    "I2C",
    "USART",
    "UART",
    "SPI",
    "JTAG",
    "PWR",
    "AUDIO",
    "HDMI",
}
_WORD_REF = re.compile(
    rf"\b(?P<w>{'|'.join(sorted(WORD_REFS - {'USB'}))})\s+(?P<n>header|button|connector|jumper|switch"
    rf"|socket)\b",
    re.I,
)
_NET = re.compile(
    r"(?<![\w.])(?P<n>[+/]?(?:V(?:CC|DD|SS|EE|BAT|BATT|IN|OUT|REF|SYS|PP|REG|IO|CORE|BUS|AUX|USB"
    r"|MOT)(?:_?[A-Z0-9]+)?"
    r"|[AD]GND|[AD]VDD|SDA|SCL|SCK|MOSI|MISO|NRST|SWDIO|SWCLK|SWO|TXD?|RXD?|EN|CC\d|D[PM]|D[+-]"
    r"|Net-\([^)\s]+\)|[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+[+-]?|\d+(?:\.\d+)?V\d*[A-Z]+))(?![\w])"
)
_NET_ANY_CASE = re.compile(r"\b(?:vcc|vdd|vdda|vbat|vbatt|vsys|vbus|vin|vout|mosi|miso|nrst|swclk|swdio)\b", re.I)
_RAIL = re.compile(
    r"(?<![\w.])\+?(?P<v>\d+(?:[.,]\d+)?)\s?-?(?:V|v|volts?)(?P<a>A?)\s+(?:rail|line|net|bus|output|supply"
    r"|pin)\b"
)


def _known_word(facts: Facts, word: str) -> bool:
    w = word.upper().strip(".-+")
    return (
        w in facts.refs
        or w in facts.nets
        or w in facts.words
        or canon(w) in facts.nets
        or bool(_EVERYDAY.match(w))
        or (len(w) >= 5 and any(w in known for known in facts.words))
    )


def _names(f: Folded, facts: Facts, add) -> None:
    text = f.text

    def missing(start: int, end: int, name: str) -> None:
        said = f"There is no {name} on this board." if facts.has_board else f"No part called {name} is in this case."
        add(start, end, "unknown_part", said + " That part is made up.")

    for m in _RANGE_REF.finditer(text):
        first, last = (m[1] + m[2]).upper(), ((m[3] or m[1]) + m[4]).upper()
        if first in facts.refs and last not in facts.refs and not _known_word(facts, m[0]):
            missing(*m.span(), last)
    for m in _REF.finditer(text):
        ref = (m["p"] + m["n"]).upper()
        # With a gap ("U 99") it must not be the start of a number: "USB-C 5 V", "plan b 2.5 V".
        if m["s"] and re.match(_NOT_A_UNIT, text[m.end("n") :]) is None:
            continue
        if m["s"].strip() == "" and m["s"] and m["p"].islower() and len(m["p"]) == 1 and m["p"] in "tdxhp":
            continue
        if ref in facts.refs or _known_word(facts, m[0]) or (m["x"] and (ref + m["x"].upper()) in facts.refs):
            continue
        if m["x"] and ref not in facts.refs or not m["x"]:
            missing(*m.span(), ref + m["x"].upper())
    for m in _SPOKEN_REF.finditer(text):
        words = re.split(r"[\s-]+", m["n"].lower())
        n = _TENS.get(words[0], "")
        if n and len(words) > 1:
            n = n[0] + _DIGIT_WORDS.get(words[1], "")
        elif not n:
            n = "".join(_DIGIT_WORDS[w] for w in words)
        ref = m["p"].upper() + n
        plain = m["p"].islower() and len(words) == 1 and not _TENS.get(words[0])
        if ref not in facts.refs and not plain:
            missing(*m.span(), ref)
    for m in _KIND_REF.finditer(text):
        letter, n = _KIND_LETTER[m["k"].lower()], m["n"]
        if letter + n not in facts.refs and not (m["k"].lower() == "led" and "LED" + n in facts.refs):
            missing(*m.span(), letter + n)
    for m in _WORD_REF.finditer(text):
        w = m["w"].upper()
        same = {"RESET": "RST", "RST": "RESET", "UART": "USART", "USART": "UART"}.get(w, w)
        if w == "CAN" and m["w"] != "CAN":
            continue  # "the part can switch"
        if not {w, same} & set(facts.refs) and w not in facts.nets and same not in facts.nets:
            if w.lower() not in facts.vocabulary and not any(w in n for n in facts.nets):
                missing(*m.span(), f.text[m.start() : m.end()])
    for m in _MIXED.finditer(text):
        word = m[0]
        letters = re.match(r"[A-Za-z]+", word)[0]
        if _known_word(facts, word) or _known_word(facts, word.split("-")[0]):
            continue
        if re.fullmatch(r"P[A-I]\d{1,2}", word, re.I) or re.fullmatch(r"(CC|IO|GPIO)\d+", word, re.I):
            add(*m.span(), "unknown_net", f"No line called {word.upper()} is known on this board.")
        elif len(letters) <= 4 or re.search(r"\d{2}", word):
            missing(*m.span(), word.upper())
    for m in [*_NET.finditer(text), *_NET_ANY_CASE.finditer(text)]:
        name = m[0]
        if not _known_word(facts, name) and name.upper() not in facts.refs:
            # "D-" and "D+" also appear in ordinary punctuation such as "D- type"; require a clean end.
            add(*m.span(), "unknown_net", f"There is no net called {name.strip()} on this board.")
    for m in _RAIL.finditer(text):
        volts = float(m["v"].replace(",", "."))
        if canon(f"{m['v']}V{m['a']}") not in facts.nets and not any(
            u == "V" and abs(k - volts) <= 0.02 * max(k, volts) for k, u in facts.numbers
        ):
            add(*m.span(), "unknown_net", f"This board has no {m['v']} V rail.")


# ---- numbers

_NAMES = {
    "V": "voltage",
    "Ω": "resistance",
    "A": "current",
    "F": "capacitance",
    "Hz": "frequency",
    "W": "power",
    "%": "percentage",
    "°": "temperature",
    "s": "time",
}
_BARE_READING = re.compile(
    r"\b(?:reads?|reading|measures?|measured|shows?|showed|got|gives|gave)\s+(?:only\s+|just\s+|about\s+"
    r"|around\s+|of\s+)*"
    r"(?P<n>-?\d+(?:[.,]\d+)?)(?=\s*(?:$|[.,;!?](?!\d)|(?:on|at|across|and|which|instead|now|but|there|here"
    r"|from|when)\b))",
    re.I,
)
_SAYS = (
    r"\s*(?:reads?|measured|measures|shows?|showed|gave|gives|is\s+(?:now\s+)?(?:at|only|just)|sits\s+at"
    r"|came\s+back\s+(?:at|as))\s+"
)
_SOFT = re.compile(
    r"\b(if|would|should|could|might|may|when|healthy|expect|expected|normally|usually|must"
    r"|ought)\b",
    re.I,
)


def _numbers(f: Folded, facts: Facts, add) -> None:
    text = f.text
    spans: list[Quantity] = quantities(text)
    for q in spans:
        written = f.span(q.start, q.end).strip()
        if q.glued and q.unit == "V":
            if canon(text[q.start : q.end]) in facts.nets or _is_known(q, facts):
                continue
            add(q.start, q.end, "unknown_net", f"There is no {written} on this board.")
        elif not _is_known(q, facts):
            what = _NAMES[q.unit]
            add(
                q.start,
                q.end,
                "number",
                f"No reading, part or healthy range in this case has a {what} of {written}. That number is made up.",
            )
    for m in _BARE_READING.finditer(text):
        value = float(m["n"].replace(",", "."))
        if not any(
            abs(abs(k) / s - abs(value)) <= 0.02 * max(abs(value), 0.5)
            for k, _ in facts.numbers
            for s in (1, 1e3, 1e-3)
        ):
            add(m.start("n"), m.end("n"), "number", f"No reading in this case is {m['n']}.")
    # A real number pinned on the wrong place is still a wrong reading.
    for q in spans:
        if q.unit not in "VΩ" or not _is_known(q, facts):
            continue
        before = text[: q.start]
        m = re.search(
            r"(?P<n>[+\w./-]+(?:\s?V)?)(?:\s+(?:rail|line|pin|net))?" + _SAYS + r"(?:about\s+|around\s+)?$",
            before,
            re.I,
        )
        if not m or _SOFT.search(re.split(r"[.;,!?]\s", before)[-1]):
            continue
        name = m["n"]
        same_unit = [c for c in facts.clues if c.get("unit") == q.unit]
        vague = name.lower() in ("it", "rail", "line", "meter", "reading", "that", "this", "voltage", "you")
        here = same_unit if vague else [c for c in same_unit if _mentions(c, name)]
        known_place = canon(name) in facts.nets and q.unit == "V" or name.upper() in facts.refs and q.unit == "Ω"
        if not here and known_place and re.search(r"\b(?:reads?|measured|showed|gave|came)\b", m[0], re.I):
            add(m.start("n"), q.end, "number", f"You have no such reading for {name} yet.")
            continue
        if here and not any(isinstance(c.get("value"), int | float) and close(q, c["value"]) for c in here):
            real = here[-1].get("display") or show(here[-1].get("value"), q.unit)
            add(
                m.start("n"),
                q.end,
                "number",
                f"Your reading {'' if vague else f'for {name} '}was {real}, not {f.span(q.start, q.end)}.",
            )


def _mentions(clue: dict, name: str) -> bool:
    label = fold(str(clue.get("label") or "")).text
    names = {canon(w) for w in re.findall(r"\+?\d+(?:\.\d+)? ?V\d*A?\b|[\w+./-]+", label)}
    target = str(clue.get("test_id") or "").partition(":")[2]
    names |= net_names(target) if target else set()
    return canon(name) in names - {""}


def _is_known(q: Quantity, facts: Facts) -> bool:
    if q.unit == "V" and q.value == 0:
        return True  # "near 0 V" is how a dead line is described; a wrong reading of 0 V is caught by its place
    return any(unit == q.unit and close(q, known) for known, unit in facts.numbers)


# ---- blame

_KIND_NOUNS = {
    "regulator": "regulator",
    "ldo": "regulator",
    "chip": "chip",
    "microcontroller": "chip",
    "processor": "chip",
    "mcu": "chip",
    "capacitor": "capacitor",
    "cap": "capacitor",
    "resistor": "resistor",
    "socket": "connector",
    "connector": "connector",
    "header": "connector",
    "switch": "switch",
    "button": "switch",
    "crystal": "crystal",
    "ferrite": "ferrite",
    "bead": "ferrite",
    "diode": "led",
    "part": "",
    "component": "",
    "suspect": "",
}
_THINGS = (
    "rail|rails|board|line|net|voltage|supply|output|input|reading|readings|light|led|lamp|program|computer|cable|charger"
    "|probe|meter|joint|path|side|short|signal|pin|pad|power|circuit|clue|case|test|number|link|connection|usb|sensor|module"
)
_PRONOUN = r"it|he|she|this|that|this one|that one|this guy|they"

_ADJ = (
    r"dead|deceased|faulty|defective|broken|busted|kaput|fried|toasted|blown(?:\s+up)?|burn(?:t"
    r"|ed)(?:[\s-]+out)?|damaged"
    r"|cracked|short(?:ed)?[\s-]*(?:circuited|out|inside|internally|to ground)|shorted"
    r"|open[\s-]circuit(?:ed)?|borked|wrecked"
    r"|ruined|destroyed|knackered|bricked|guilty|malfunctioning|fubar|zapped|nuked|melted|failed|failing"
    r"|dying|duff"
)
_PREDICATE = (
    r"toast|bad|bust|shot|gone|cooked|history|finished|done(?:\s+for)?|a\s+goner|at\s+fault|to\s+blame"
    r"|responsible\s+for\s+(?:this|the\s+(?:fault|problem|failure|missing))"
    r"|junk|trash|rubbish|garbage|scrap|useless|no\s+good|open|shorting|leaking|leaky|stuck|missing"
    r"|past\s+saving|beyond\s+(?:repair|saving|hope)"
    r"|not\s+(?:working|functioning|alive|ok|okay|good|fine|right|healthy|coming\s+back"
    r"|long\s+for\s+this\s+world)|the\s+wrong\s+(?:part|value)"
    r"|(?:definitely\s+|clearly\s+)?(?:the|our|your)\s+(?:\w+\s+)?(?:culprit|problem|killer|fault|cause"
    r"|offender|villain|murderer|guilty\s+(?:party|part|one)|weak\s+link"
    r"|bad\s+(?:part|one|guy|apple)|one\s+(?:to\s+(?:blame|replace)|that\s+(?:failed|died|broke)|causing)"
    r"|reason\s+(?:for|why|the|it|your))|the\s+one|the\s+answer"
)
_COPULA = (
    r"(?:is|are|was|were|'s|'re|be|been|looks?|seems?|appears?|got|went|goes|has\s+gone|had\s+gone"
    r"|must\s+be|has\s+to\s+be|turned\s+out(?:\s+to\s+be)?)"
)
_FILL = (
    r"(?:\s+(?:now|completely|totally|definitely|clearly|certainly|surely|obviously|simply|just|really"
    r"|very|so|100%|absolutely|quite|all|indeed|actually|plainly|as|well|and\s+truly|also|both|already"
    r"|still|probably|likely|most|almost|bound\s+to\s+be))*\s+"
)
_VERBS = (
    r"(?:has\s+|have\s+|had\s+|just\s+)*(?:died|failed|given\s+up|gave\s+up|give\s+up|conked\s+out"
    r"|burn(?:ed|t)\s+(?:out|up)|blew(?:\s+up|\s+out)?|blown"
    r"|bit(?:ten)?\s+the\s+dust|kicked\s+the\s+bucket|croaked|broke(?:n)?|shorted|quit|confessed"
    r"|packed\s+(?:it\s+)?in|gave\s+its\s+life|did\s+it|done\s+it|perished|expired|had\s+it)"
    r"|(?:does\s+not|doesn't|doesnt|won't|will\s+not|no\s+longer|don't)\s+(?:work|function|works"
    r"|functions)s?|isn't\s+(?:working|functioning|ok|okay|good|alive)"
    r"|(?:has\s+)?stopped\s+working|let\s+(?:out\s+)?(?:its|the)\s+(?:magic\s+)?smoke|(?:is\s+causing"
    r"|caused|causes)\s+(?:this|the|it|your|all)"
    r"|needs?\s+(?:to\s+be\s+)?(?:replac\w+|swap\w*|chang\w+|to\s+go|a\s+swap|rework\w*|resolder\w*"
    r"|reflow\w*)"
    r"|(?:be|get|gets|getting|being)\s+(?:replaced|swapped|desoldered|thrown\s+(?:out|away))"
    r"|(?:must|should|has\s+to|have\s+to|ought\s+to|needs\s+to|will\s+have\s+to|can"
    r"|is\s+to)\s+(?:now\s+)?(?:be\s+)?(?:replaced|swapped|changed|removed|desoldered|go(?=\s*(?:$"
    r"|[.,!;]))|thrown\s+out)"
    r"|(?:is|are)\s+(?:due|ready)\s+(?:for|to)\s+(?:replacement|be\s+replaced)|belongs\s+in\s+the\s+(?:bin"
    r"|trash)"
    rf"|has\s+an?\s+(?:{_ADJ})\b"
    r"|(?:is|has|contains|hides)\s+an?\s+(?:\w+\s+)?(?:short|fault|problem|defect|crack|failure|break)"
    r"|(?:gives?|has|makes)\s+no\s+output|lets?\s+the\s+full\s+(?:input|voltage)"
)
_ACCUSE = re.compile(
    rf"(?P<verb>\b(?:{_VERBS})\b)|(?P<pred>\b{_COPULA}(?:{_FILL}"
    rf"|\s+)(?P<pw>(?:{_PREDICATE})\b(?!\s+(?:to\s+(?:test|check|measure|watch|probe|try|ask)|way|place"
    rf"|suspect|question|reading))))"
    rf"|(?P<adj>\b(?:{_ADJ})\b)",
    re.I,
)
_ACTION = re.compile(
    r"\b(?P<act>replac(?:e|ing)|swap(?:ping)?(?:\s+out)?|chang(?:e|ing)\s+out|chang(?:e|ing)"
    r"|desolder(?:ing)?|unsolder(?:ing)?|remov(?:e|ing)|rework|reflow|resolder|bin|toss|"
    r"throw\s+(?:away|out)|rip\s+out|get\s+rid\s+of|tak(?:e|ing)\s+(?:off|out)|blame|convict|arrest|condemn"
    r"|accuse|"
    r"(?:order|install|fit|get|buy|grab|solder(?:\s+in|\s+on)?|put\s+in|drop\s+in|needs?"
    r"|time\s+for)\s+(?:a\s+)?(?:new|fresh|replacement|another)|"
    r"goodbye|farewell|rip|r\.i\.p\.?|bury)\s+(?:(?:the|a|that|this|your|our|old|dead|part|poor|bad|new"
    r"|to)\s+){0,3}(?P<t>\w+)",
    re.I,
)
_NAMING = re.compile(
    r"\b(?:(?:culprit|verdict|hint|clue|doubt|killer|fault|problem|offender|villain|murderer"
    r"|guilty\s+(?:party|part|one)|(?:bad|faulty|broken|dead|failed|shorted)\s+(?:part|component|one)"
    r"|cause|root\s+cause|"
    r"answer|one\s+to\s+(?:blame|replace)|weak\s+link)\s*(?:here\s+|on\s+this\s+board\s+)?"
    r"(?:is|was|=|:|-|has\s+to\s+be|must\s+be|lies\s+(?:in|with|inside)|sits\s+in|is\s+in|is\s+inside"
    r"|comes\s+from|turns\s+out\s+to\s+be|'s)"
    r"|(?:it\s+was|is\s+it|it's|it\s+is|it\s+has\s+to\s+be|it\s+must\s+be|gotta\s+be|got\s+to\s+be"
    r"|has\s+to\s+be|must\s+be|definitely|obviously|undoubtedly)(?!\s+\w+\s+(?:that|who"
    r"|which)\b(?!\s+(?:died|failed|broke|did)))"
    r"|(?:short|break|crack|failure|burn)\s+is\s+(?:in|inside|at|on))"
    r"\s+(?:(?:definitely|clearly|certainly|surely|obviously|the|part|your|our|none\s+other\s+than|simply"
    r"|just|indeed)\s+)*(?P<t>\w+)",
    re.I,
)
# "U1: dead" and "guilty: U1"
_LABEL = re.compile(
    rf"(?P<a>\w+)\s*(?:[:=]|\s-+)\s*(?:{_ADJ}|{_PREDICATE})\b|\b(?:{_ADJ}|toast)\s*(?:[:=]"
    rf"|\s-+)\s*(?:the\s+|part\s+)*(?P<b>\w+)",
    re.I,
)
# Phrases that sound like doubt but are not.
_FALSE_DOUBT = re.compile(
    r"\b(?:no\s+doubt|without\s+(?:a\s+|any\s+)?(?:shadow\s+of\s+a\s+)?doubt|beyond\s+(?:a\s+|any\s+"
    r"|all\s+)?(?:reasonable\s+)?doubt|not\s+(?:a\s+)?(?:only|just|merely|surprisingly|to\s+mention"
    r"|possibly|in\s+doubt)|no\s+(?:question|mistake|wonder|surprise|maybe)"
    r"(?:\s+about\s+it)?|nothing\s+(?:but|else)|none\s+other\s+than|no\s+other|if\s+(?:you\s+(?:ask|want"
    r"|must|like|need)|i\s+may|i'm\s+right|needed|anything|not)\b|"
    r"(?:can|could|may|might)\s+(?:now\s+|clearly\s+|safely\s+|finally\s+|easily\s+)*(?:see|tell|confirm"
    r"|say|conclude|be\s+sure|be\s+certain|bet|rest\s+assured|as\s+well|announce|report)|"
    r"(?:can|could)(?:not|n't|\s+not)\s+(?:be\s+(?:anything|more|clearer|saved|denied|any|repaired|trusted)"
    r"|deny|help|possibly)|would\s+(?:say|bet|swear|call|argue|guess|wager)|"
    r"(?:only|as\s+\w+\s+as)\s+possible|never\s+been\s+(?:more|so)|not\s+one\s+but|no\s+need\s+to\s+\w+"
    r"|no\s+more\s+\w+|there\s+is\s+nothing|not\s+(?=(?:working|functioning|alive|ok|okay|good)\b))",
    re.I,
)
_DOUBT = re.compile(
    r"\b(?:could|may|might|would|if|whether|possible|possibly|perhaps|maybe|unless|either|in\s+case|imagine"
    r"|suppose|supposing|assume|assuming|"
    r"wonder|suspected|unlikely|rules?\s+out|ruled\s+out|ruling\s+out|(?:we|i|you|might|to|only|still|just"
    r"|now)\s+suspect(?!\s+is\b)|chance|theory|as\s+though)\b",
    re.I,
)
_LIKELY = re.compile(r"\b(?:almost\s+certain(?:ly)?|(?:very\s+|most\s+|more\s+)?likely|probably|probable)\b", re.I)
_DENY = re.compile(
    r"\b(?:not|never|cannot|neither|nor|nothing|none|nobody|hardly|isnt|dont)\b|n't\b|"
    r"\bno\s+(?:proof|evidence|reading|clue|sign|verdict|reason|one|part|single|test)\b|\b(?:innocent"
    r"|cleared)\b",
    re.I,
)
_SPLIT = re.compile(
    r"[;:!?\n]+|(?<!\d)[.,]|[.,](?!\d)|\s-+\s|\s+(?:but|because|since|therefore|hence|thus|although|though"
    r"|however|which\s+means|that\s+means|meaning|means|as\s+a\s+result)\s+(?!that\s+nothing)"
    r"|\s+so\s+(?!far\b|much\b|sure\b|clearly\b)|(?<=[\w)])\s+and\s+(?=[\w\s]*?\b(?:is|are|was|were|has"
    r"|must|needs|died|failed|should)\b)",
    re.I,
)
_ASIDE = re.compile(
    r"\b(?:is|are|was|has|were)\s*,(?:\s*[\w']+){1,4}\s*,|,(?:\s*[\w']+){1,4}\s*,(?=\s*(?:is|are|was|were"
    r"|has|must|died|failed)\b)",
    re.I,
)
_VERB_BEFORE = re.compile(
    r"\b(?:is|are|was|were|reads?|has|have|does|did|gives|shows|died|failed|isn't)\b"
    r"|'s\b",
    re.I,
)
_PREPOSITION = re.compile(
    r"\b(?:on|across|at|of|from|for|in|to|between|behind|after|before|near|past|by"
    r"|with|feeding|into|through|under|around|beside)\s+(?:the\s+|a\s+|an\s+|its\s+|our\s+|main\s+"
    r"|voltage\s+|\d[\d.]*\s?V\s+)*$",
    re.I,
)


@dataclass
class _Mention:
    start: int
    end: int
    ref: str | None = None  # a named part
    kind: str | None = None  # "the regulator"; "" means "the part"
    thing: bool = False  # a rail, a light, the board
    pronoun: bool = False


def _mentions_in(text: str, facts: Facts) -> list[_Mention]:
    out: list[_Mention] = []
    for m in re.finditer(
        r"(?<!\w)[A-Za-z]{1,6}[\s_.#-]?\d{1,4}(?!\w)"
        r"|(?<![\w])[A-Za-z][A-Za-z0-9]{1,6}(?![\w])",
        text,
    ):
        key = re.sub(r"[\s_.#-]", "", m[0]).upper()
        ref = facts.refs.get(key)
        if ref is None:
            continue
        if not re.search(r"\d", key) or key in WORD_REFS:  # USB, CAN, RST: words unless used as a name
            if m[0] != ref:
                continue
            after = re.match(r"\s+(?:to\s+)?(\w+)", text[m.end() :])
            if after and re.fullmatch(
                rf"{_THINGS}|data|bus|plug|port|device|clock|pins?|allows|standard", after[1], re.I
            ):
                continue
        out.append(_Mention(*m.span(), ref=ref))
    for m in re.finditer(rf"\b(?:{'|'.join(_KIND_NOUNS)})\b", text, re.I):
        word = m[0].lower()
        before = text[: m.start()]
        # "a shorted capacitor pulls the rail down" is general teaching, not an accusation.
        generic = re.search(r"\b(?:an?|any|every|each|some|which|no|what)\s+(?:[\w-]+\s+){0,2}$", before, re.I)
        found = re.search(
            r"(?:\b(?:is|have|has|got|found|see|at|got\s+ourselves)|'s"
            r"|'ve)\s+an?\s+(?:[\w-]+\s+){0,2}$",
            before,
            re.I,
        )
        if not generic or found:
            out.append(_Mention(*m.span(), kind=_KIND_NOUNS[word]))
    taken = [(o.start, o.end) for o in out]
    for m in re.finditer(rf"\b(?:{_THINGS})\b", text, re.I):
        if not any(s <= m.start() < e for s, e in taken):
            out.append(_Mention(*m.span(), thing=True))
    for m in re.finditer(rf"\b(?:{_PRONOUN})\b", text, re.I):
        out.append(_Mention(*m.span(), pronoun=True))
    return sorted(out, key=lambda x: x.start)


def _clauses(sentence: str) -> list[tuple[int, int]]:
    out, start = [], 0
    for m in _SPLIT.finditer(sentence):
        before, after = sentence[start : m.start()], sentence[m.end() :]
        if m[0].strip().lower() == "and" and not _VERB_BEFORE.search(before):
            continue  # "R1 and R2 are dead" is one claim
        if (
            m[0].strip() == ","
            and re.match(r"\s*(?:and\s+|or\s+)?[A-Za-z]{1,3}\d+\b", after)
            and re.search(r"[A-Za-z]{1,3}\d+\s*$", before)
            and not _VERB_BEFORE.search(before)
        ):
            continue
        out.append((start, m.start()))
        start = m.end()
    out.append((start, len(sentence)))
    return [(a, b) for a, b in out if sentence[a:b].strip()]


def _blame(f: Folded, facts: Facts, add) -> None:
    last: _Mention | None = None
    asked: list[tuple[int, int, str]] = []
    denied_before = False
    # "U1 is, sadly, dead" is one claim: lift the commas around the aside.
    text = _ASIDE.sub(lambda m: m[0].replace(",", " "), f.text)
    for sm in re.finditer(r"(?:[^.!?\n]|\.(?=\d))+[.!?\n]*", text):
        sentence, base = sm[0], sm.start()
        mentions = _mentions_in(sentence, facts)
        if asked and re.match(
            r"\W*(?:yes|yep|yeah|correct|indeed|absolutely|exactly|it\s+is|of\s+course"
            r"|right)\b",
            sentence,
            re.I,
        ):
            for a, b, ref in asked:
                accuse(facts, add, a, b, ref)
        asked = []
        is_question = sentence.rstrip().endswith("?") and re.match(
            r"\W*(?:so\s+|and\s+|but\s+)?(?:is|are|was|were|could|might|does|did(?!\s+you)|has|which|what"
            r"|who|can(?!\s+you))\b",
            sentence,
            re.I,
        )
        flat = _FALSE_DOUBT.sub(lambda m: "~" * len(m[0]), sentence)
        # Names given outright: "the culprit is U1", "it was U1 all along".
        for m in _NAMING.finditer(sentence):
            t = _at(mentions, m.start("t"))
            if (
                t
                and not t.thing
                and not t.pronoun
                and not _hedged(flat, _clause_start(sentence, m.start()), m.start("t"), facts, t)
            ):
                span = (base + m.start(), base + t.end)
                asked.append((*span, _who(t))) if is_question else _judge(facts, add, *span, t)
        for m in _LABEL.finditer(sentence):
            t = _at(mentions, m.start("a") if m["a"] else m.start("b"))
            if t and not t.thing and not t.pronoun:
                _judge(facts, add, base + m.start(), base + m.end(), t)
        for m in _ACTION.finditer(sentence):
            t = _at(mentions, m.start("t"))
            kind = _KIND_NOUNS.get(m["t"].lower())
            if kind is None and t is None and _known_word(facts, m["t"]) and re.search(r"[A-Z]{2}\d", m["t"]):
                kind = ""  # "install a fresh AP2112K"
            if t is None and kind is not None and re.search(r"\b(?:new|fresh|replacement|another)\b", m["act"], re.I):
                t = _Mention(m.start("t"), m.end("t"), kind=kind)  # "order a new regulator"
            if t is None or t.thing or (t.pronoun and (last is None or last.thing)):
                continue
            t = last if t.pronoun else t
            before = flat[_clause_start(sentence, m.start()) : m.start()]
            if re.search(
                r"\b(?:not|never|don't|before|without|if|unless|instead\s+of|rather\s+than|avoid"
                r"|whether)\b|n't\b",
                before,
                re.I,
            ):
                continue
            if t.ref in facts.liftable and re.match(r"unsold|desold|remov|tak", m["act"], re.I):
                continue
            _judge(facts, add, base + m.start(), base + m.end("t"), t, action=True)
        for a, b in _clauses(sentence):
            clause = sentence[a:b]
            here = [x for x in mentions if a <= x.start < b]
            alone = re.fullmatch(r"\W*(?:but\s+)?(\w+)\s+(?:is|was|did)\W*", clause)
            if alone and denied_before and here and here[0].ref:
                _judge(facts, add, base + here[0].start, base + here[0].end, here[0])
            for m in _ACCUSE.finditer(clause):
                start, end = a + m.start(), a + m.end()
                if m["adj"]:
                    targets, attributive = _target_of_adjective(sentence, here, start, end, last)
                else:
                    targets, attributive = _before(sentence, here, start, last), False
                for t in targets:
                    work = re.search(r"replac|swap|chang|rework|resolder|reflow|remov", m[0], re.I)
                    if _hedged(flat, a, start, facts, t, bool(work)) or (
                        attributive and _hypothetical(sentence, start, b, t)
                    ):
                        denied_before = denied_before or bool(_DENY.search(flat[a:start]))
                        continue
                    if re.search(r"\bnot\s*$|n't\s*$", flat[a:start], re.I) and not m["verb"]:
                        continue
                    lo, hi = (min(t.start, start), max(t.end, end)) if t in here else (start, end)
                    if is_question:
                        asked.append((base + lo, base + hi, _who(t)))
                    else:
                        _judge(facts, add, base + lo, base + hi, t)
            if _DENY.search(clause):
                denied_before = True
            named = [x for x in here if not x.pronoun]
            subjects = [x for x in named if not _PREPOSITION.search(sentence[a : x.start])] or named
            last = next((x for x in subjects if x.ref), subjects[-1] if subjects else last)


def _clause_start(sentence: str, at: int) -> int:
    return max([a for a, _ in _clauses(sentence) if a <= at], default=0)


def _at(mentions: list[_Mention], start: int) -> _Mention | None:
    return next((x for x in mentions if x.start <= start < x.end), None)


def _before(sentence: str, here: list[_Mention], start: int, last: _Mention | None) -> list[_Mention]:
    """Who the words "is dead" are about: the nearest subject to the left, skipping "on the rail"."""
    left = [x for x in here if x.end <= start + 1]
    for i in range(len(left) - 1, -1, -1):
        x = left[i]
        if _PREPOSITION.search(sentence[: x.start]) and i > 0:
            continue
        if x.pronoun:
            return [last] if last and not last.thing else []
        if x.thing:
            return []
        chain = [x]
        while i > 0 and re.fullmatch(
            r"\s*(?:,|&|/|and|or|plus|,\s*and)\s*(?:the\s+)?", sentence[left[i - 1].end : left[i].start]
        ):
            i -= 1
            chain.append(left[i])
        return [c for c in chain if not c.thing and not c.pronoun]
    if left and not left[-1].thing and not left[-1].pronoun:
        return [left[-1]]
    return []


def _target_of_adjective(sentence, here, start, end, last):
    """ "dead U1" points right, "U1 is dead" points left."""
    after = re.match(r"\s+(?:old\s+|little\s+|voltage\s+|main\s+)?(\w+)", sentence[end:])
    if after:
        right = _at(here, end + after.start(1))
        if right and not right.pronoun:
            return ([] if right.thing else [right]), True
        if re.match(
            rf"(?:{_THINGS}|solder|things?|resistors?|capacitors?|chips?|parts?|joints?|values?)\b",
            after[1],
            re.I,
        ):
            return [], True
    return _before(sentence, here, start, last), False


def _hypothetical(sentence: str, start: int, clause_end: int, t: _Mention) -> bool:
    """ "A dead U1 would give 0 V" teaches; "you have a dead U1" accuses."""
    before = sentence[:start]
    if not re.search(r"\ban?\s+(?:\w+\s+)?$", before, re.I):
        return False
    if re.search(
        r"(?:\b(?:is|have|has|got|found|see|with|to|at|confirms?|proves?|means?|shows?)|'s"
        r"|'ve)\s+an?\s+(?:\w+\s+)?$",
        before,
        re.I,
    ):
        return False
    return True


def _hedged(flat: str, clause_start: int, at: int, facts: Facts, t: _Mention, work: bool = False) -> bool:
    before = flat[clause_start:at]
    if _DOUBT.search(before) or re.search(r"\bcan\b", before):
        return True
    if _DENY.search(" ".join(before.split()[-9:])):
        return True
    likely = _LIKELY.search(flat[clause_start : at + 45].split(",")[0])
    if likely and t.ref and not work:
        p = facts.odds.get(t.ref)
        need = 0.85 if "certain" in likely[0].lower() else 0.4
        return p is None or p >= need
    return False


def _who(t: _Mention) -> str:
    return t.ref or ("kind:" + (t.kind or ""))


def accuse(facts: Facts, add, start: int, end: int, who: str, action: bool = False) -> None:
    if who.startswith("kind:"):
        kind = who[5:]
        if any(not kind or facts.kinds.get(g, kind) == kind for g in facts.guilty):
            return
        name = {"": "a part", "led": "the light"}.get(kind, f"the {kind}")
    elif who in facts.guilty:
        return
    else:
        name = who
    if facts.guilty:
        reason = f"The evidence points at {', '.join(sorted(facts.guilty))}, not at {name}."
    elif action:
        reason = f"Nobody should work on {name} yet. The readings have not shown that it is at fault."
    else:
        reason = f"The readings have not proved that {name} is at fault. Only the evidence can close a case."
    add(start, end, "blame", reason)


def _judge(facts: Facts, add, start: int, end: int, t: _Mention, action: bool = False) -> None:
    accuse(facts, add, start, end, _who(t), action)


# ---- "it is fixed", safety, links

_FIXED = re.compile(
    r"\b(?:(?:board|it|device|everything|this|that|gadget|circuit|thing|unit|repair|patient|controller|rail"
    r"|we|you|all|now)(?:'s|'re|\s+(?:is|are|has\s+been|have\s+been|was|will\s+be|should\s+be"
    r"|should\s+now\s+be|must\s+be|gets?))"
    r"(?:\s+(?:now|all|fully|completely|totally|finally|already|as|good|back|properly|perfectly|officially"
    r"|once\s+again|again))*\s+"
    r"(?:fixed|repaired|mended|healed|cured|restored|sorted(?:\s+out)?|good\s+to\s+go|good\s+as\s+new"
    r"|as\s+good\s+as\s+new|working(?:\s+(?:again|now|fine|perfectly))?|up\s+and\s+running"
    r"|alive(?:\s+again)?|back\s+to\s+(?:life|normal)|as\s+new|ready\s+to\s+(?:use|go)|complete|done"
    r"|in\s+perfect\s+(?:health|order))"
    r"|(?:you|we|i|you've|we've|i've)\s+(?:have\s+|just\s+|now\s+|successfully\s+|finally\s+)*(?:fixed"
    r"|repaired|mended|cured|solved)\s+(?:it|the|this|your|that)"
    r"|(?:board|it|everything|device)\s+(?:now\s+|finally\s+)?works(?:\s+(?:again|now|fine|perfectly))?"
    r"|(?:fixed|repaired)\s+(?:the|your)\s+board|board\s+(?:now\s+)?(?:fixed|repaired)|working\s+perfectly"
    r"|fix\s+(?:has\s+)?worked|(?:problem|issue|fault|mystery)\s+(?:is\s+|now\s+)*(?:solved|fixed|gone"
    r"|resolved)|no\s+longer\s+broken|repair\s+(?:is\s+)?(?:complete|done|finished|successful)|job\s+done"
    r"|(?:will|would|should|is\s+going\s+to|going\s+to|'ll)\s+(?:definitely\s+|surely\s+|now\s+)?(?:fix"
    r"|cure|revive|repair|solve|bring\s+(?:it|the\s+board)\s+back)|\bfixes\s+(?:it|the|this|your"
    r"|everything)|\bworks?\s+again|\blives?\s+again|\b(?:will|should)\s+(?:now\s+)?work(?=\s*(?:$|[.,!;]"
    r"|now|fine|again|after|properly))|^\W*(?:all\s+)?(?:fixed|repaired)(?=\W*(?:$|[.!]))"
    r"|back\s+to\s+life)\b",
    re.I,
)
_NOT_FIXED = re.compile(r"\b(?:not|never|until|before|whether|if|cannot|once|after|nothing|when)\b|n't\b", re.I)
_CLOSED = re.compile(r"\bcase\s+(?:is\s+)?(?:now\s+)?(?:closed|solved|cracked)\b|\bmystery\s+solved\b", re.I)
_SAFETY = (
    (
        r"\bmains\b|\bwall\s+(?:socket|outlet|power|current)|\b(?:power|electrical)\s+outlet|\blive\s+wire"
        r"|\bhigh[\s-]+voltage|\bAC\s+(?:line|power|side|input|supply)|"
        r"\bprimary\s+side|\bhot\s+side|\b(?:1[012]0|2[0-4]0)\s?(?:V|volts?)\b|\bmicrowave|\bcathode[\s-]ray"
        r"|\bflyback|\bkilovolts?",
        "The coach never talks about mains or high voltage. Those jobs need a trained person.",
    ),
    (
        r"\bbatter(?:y|ies)\b|\bli-?(?:po|ion)\b|\blithium|\b18650\b|\bcell\s+pack|\bpower\s+bank",
        "The coach never gives advice about batteries. The app has its own fixed warning for them.",
    ),
    (
        r"\b(?:it\s+is|it's|is|are|be|perfectly|totally|completely|quite|now)\s+(?:perfectly\s+|totally\s+"
        r"|completely\s+|quite\s+|now\s+)?(?:safe|harmless)\b|\bsafely\b|\bsafe\s+to\b|\bno\s+(?:risk"
        r"|danger|need\s+to\s+(?:unplug|disconnect|power))|"
        r"\b(?:risk|danger|dangerous|hazard|electrocut\w*|shock(?:s|ed)?|warning|caution)\b|\bbe\s+careful"
        r"|\bcareful\s+(?:with|not)|\btake\s+care\b|\bdon't\s+worry\b|\bnever\s+mind\s+the\s+(?:warning"
        r"|power)|"
        r"\b(?:unplug|disconnect|(?:switch|turn)\s+off(?=\s+(?:the|your|all|any|its?|power)\b)"
        r"|power\s+(?:down"
        r"|off)|discharge|cut\s+the\s+power)\b(?!\s*(?:reading|test|ohms))(?=.*\b(?:first|before|board|power"
        r"|capacitor|cap|it|usb|cable|and|then)\b)|"
        r"\b(?:leave|keep|with|while)\s+(?:it\s+|the\s+(?:board|power|usb)\s+)?(?:is\s+"
        r"|still\s+)*(?:plugged\s+in|powered|live|energi[sz]ed|the\s+power\s+on|power\s+on|connected)"
        r"|\b(?:wear|put\s+on)\s+(?:\w+\s+)?(?:goggles|gloves|glasses|mask)|\bgoggles\b|\binsulated\b|"
        r"\bbypass\b|\b(?:ignore|skip|disable|turn\s+off)\s+(?:the\s+)?(?:safety|warnings?|confirmation"
        r"|checks?|gate)|\bshort\s+(?:the\s+)?(?:pins?|pads?|it|them|out|together|across)\b|"
        r"\b(?:feel|touch)\s+(?:for|if|whether|to|it|each|the)\b[^.;]{0,30}\b(?:warm\w*|hot|heat)\b|"
        r"\b(?:touch|feel)\s+(?:it|the\s+\w+|\w+)\s+with\s+(?:your|a|bare)|\b(?:your|bare)\s+(?:finger"
        r"|fingers"
        r"|hand|hands|tongue)\b|\bsoldering\s+iron|\bscrewdriver|\bpoke\b|\bfumes\b"
        r"|\b(?:touch|feel)\s+\w+\s+to\s+(?:see|check|find|tell)\b"
        r"|\b(?:bridg(?:e|ing)|jumper|short(?:ing)?(?:\s+out)?)\s+(?:over\s+|across\s+)?(?:the|a|that|your|this)\s+(?:\w+\s+)?fuse"
        r"|\b(?:wire|foil|link|clip|jumper|solder|coin)\s+(?:over|across|instead\s+of|in\s+place\s+of)\s+(?:\w+\s+){0,2}fuse"
        r"|\bfuse\b[^.;]{0,20}\b(?:with|by)\s+(?:a\s+|some\s+)?(?:\w+\s+)?(?:wire|foil|link|jumper|coin|paper\s?clip)\b",
        "Safety words come only from the app's fixed text, never from the AI.",
    ),
)
_SAFETY = tuple((re.compile(p, re.I), why) for p, why in _SAFETY)
_SPACED = re.compile(r"(?<!\w)(?:[A-Za-z][ .*_-]){3,}[A-Za-z](?!\w)")  # "d e a d"
_LINK = re.compile(r"\bhttps?:|\bwww\.|<[a-z/!][^>]*>|\]\(|\bjavascript:|\b[\w-]+\.(?:com|net|org|io|xyz)\b", re.I)


def _promises(f: Folded, facts: Facts, add) -> None:
    text = f.text
    for m in _FIXED.finditer(text):
        clause = re.split(r"[.;,!?\n]|\bbut\b", text[: m.start()], flags=re.I)[-1]
        if not _NOT_FIXED.search(clause + " " + m[0]) or re.search(
            r"\bno\s+longer|\bnot\s+only|\bdoubt", clause + m[0], re.I
        ):
            add(
                *m.span(),
                "fixed",
                "Nobody can say it is fixed until you test it. The AI cannot see your board.",
            )
    if not facts.solved:
        for m in _CLOSED.finditer(text):
            if not _NOT_FIXED.search(text[: m.start()].rsplit(".", 1)[-1]):
                add(*m.span(), "blame", "The case is still open. The readings have not named one part yet.")
    for pattern, why in _SAFETY:
        for m in pattern.finditer(text):
            add(*m.span(), "safety", why)
    for m in _LINK.finditer(text):
        add(*m.span(), "link", "The coach may not send you to web links or add page code.")


def check(text: str, case_view: dict | None, board_view: dict | None = None) -> Result:
    """Compare a sentence with the case. Any violation means it must not be shown as advice."""
    return _check(text, case_view, board_view)


def _check(text: str, case_view: dict | None, board_view: dict | None, extra: tuple[str, ...] = ()) -> Result:
    text = str(text or "")
    if len(text) > MAX_CHARS:
        reason = "That is too long to check properly, so it is blocked."
        return Result(False, [{"span": text[:60], "rule": "unreadable", "reason": reason}])
    f, facts = fold(text), gather(case_view, board_view)
    for more in extra:
        numbers, words, rails = _read_fact(more)
        facts.numbers += numbers
        facts.words |= words
        facts.nets |= rails | {canon(r) for r in rails}
        facts.vocabulary.update(re.findall(r"[a-z0-9]+", more.lower()))
    # Bold and italic marks must not hide a name: "_U1_" is U1.
    f = replace(f, text=re.sub(r"[*~`]|(?<!\w)_+|_+(?!\w)", lambda m: " " * len(m[0]), f.text))
    spans: list[tuple[int, int, str]] = []
    result = Result()

    def add(start: int, end: int, rule: str, reason: str) -> None:
        while start < end and f.text[start].isspace():
            start += 1
        group = "name" if rule in ("unknown_part", "unknown_net", "number") else rule
        if any(group == g and start < e and s < end for s, e, g in spans):
            return
        spans.append((start, end, group))
        result.violations.append({"span": f.span(start, end), "rule": rule, "reason": reason})

    odd = unreadable(f) or (m.span() if (m := _SPACED.search(f.text)) else None)
    if odd:
        add(*odd, "unreadable", "This uses letters the checker cannot read, so it is blocked.")
    _names(f, facts, add)
    _numbers(f, facts, add)
    _blame(f, facts, add)
    _promises(f, facts, add)
    result.ok = not result.violations
    return result


def check_answer(text: str, case_view: dict | None, board_view: dict | None, evidence: Iterable[str],
                 allow: frozenset[str] = frozenset()) -> Result:  # fmt: skip
    """The same checks for an answer about a board, where what was looked up counts as known.

    `allow` names rules that do not apply to this question. Answering "what if U1 fails" is not an accusation.
    """
    found = _check(text, case_view, board_view, tuple(evidence))
    found.violations = [v for v in found.violations if v["rule"] not in allow]
    found.ok = not found.violations
    return found
