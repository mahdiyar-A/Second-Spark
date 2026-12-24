"""What somebody is asking, and which parts and lines they mean. By rule, so it is quick and can be tested."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from backend.ai.text import fold, quantities
from backend.ai.verifier import canon, net_names
from backend.engine.draft import ohms_of
from backend.engine.model import OL

from .board import Desk, farads
from .slang import plain

_REF = re.compile(r"(?<![\w.])([A-Za-z]{1,4})[\s_#-]?(\d{1,3})(?![\w]|[.,]\d)")
_FOLLOW = re.compile(r"^\W*(?:and|ok(?:ay)?|so|then|what\s+about|how\s+about|same\s+(?:for|with))\b", re.I)
_POINTING = re.compile(
    r"\b(?:it|its|that|this|these|those|they|them|here|there)\b(?!\s+(?:board|circuit|possible|safe|normal|ok))", re.I
)

# Nouns for kinds of part, checked in order. The third item lists words that say little about which one is meant.
_NOUNS = (
    ("regulator", r"(?:voltage\s+)?regulators?|ldos?|vregs?"),
    ("crystal", r"crystals?|oscillators?|xtals?"),
    ("fuse", r"(?:poly)?fuses?|ptc"),
    ("ferrite", r"ferrites?|beads?|inductors?|coils?"),
    ("led", r"leds?|lights?|lamps?|indicators?"),
    ("switch", r"buttons?|switch(?:es)?"),
    ("connector", r"sockets?|connectors?|headers?|ports?|jacks?|plugs?|pin\s+rows?"),
    ("capacitor", r"cap(?:acitor)?s?"),
    ("resistor", r"resistors?|pull-?\s?(?:ups?|downs?)"),
    ("diode", r"diodes?"),
    (
        "chip",
        r"chips?|micro(?:controller|processor|chip)?s?|mcu|processor|cpu|modules?|ics?|flash(?:\s+memory)?|memory"
        r"|brain|usb\s+(?:bridge|serial)",
    ),
)
_NOUNS = tuple((kind, re.compile(rf"\b(?:{words})\b", re.I)) for kind, words in _NOUNS)
_WEAK = set(
    "the a an of to on in is and or what does do for my this that it with from at by one part parts work works mean "
    "should how why can chip chips light lights button resistor resistors capacitor capacitors socket connector "
    "regulator voltage power board happens if fails dies dead broken here there when".split()
)

KINDS = (
    (
        "feed",
        r"\b(?:power|run|feed|supply|connect|plug|apply|put|hook)\w*\b[^?]{0,40}\b(?:batter\w+|li-?po"
        r"|li-?ion|\d+(?:\.\d+)?"
        r"\s*(?:v|volts?)|18650|external|bench\s+supply|solar|charger|power\s*bank)\b"
        r"|\buse\b[^?]{0,12}\d\s*v(?:olts?)?\s+(?:on|to|into|for|at)\b",
    ),
    (
        "swap",
        r"\bbridg(?:e|ing)\b|\bbypass(?!\s+cap)\b|\bjumper\b[^?]*\bover\b|\binstead\s+of\b"
        r"|\bin\s+place\s+of\b|\bsubstitut\w*|\bequivalent|\balternative|\bdrop-?in\b"
        r"|\b(?:can|could|may|would|will|ok|okay)\b[^?]{0,30}\b(?:use|fit|put|swap|replace"
        r"|work)\b[^?]{0,60}\b(?:with|by|for|as|in)\b"
        r"|\bcan\s+i\s+(?:use|sub)\b|\b(?:swap|replace)\b[^?]*\bwith\b"
        r"|\b(?:what|which)\s+(?:part|one|resistor|capacitor|chip|regulator|value|led|spare)?\s*(?:can"
        r"|could|should|do|to)\b[^?]{0,20}\b(?:buy|order|replace)",
    ),
    (
        "fail",
        r"\bwhat\s+(?:happens|would\s+happen|will\s+happen|breaks|changes|if)\b"
        r"|\bif\b[^?]{0,50}\b(?:fails?|dies|died|shorts?|shorted"
        r"|breaks?|goes|blows?|missing|dead|open|burns?|falls?\s+off|remov\w+|stuck|cracks?|cracked|gone)\b|\bwithout\b"
        r"|\b(?:can|does|will)\s+(?:it|the\s+board)\s+(?:still\s+)?(?:work|run)\b|\beffect\s+of\b"
        r"|\bdo\s+i\s+need\b|\bis\s+[\w ]{1,24}\s+(?:needed|necessary)\b",
    ),
    (
        "next",
        r"\bwhy\s+(?:is|does|do|has|did|won'?t|isn'?t|doesn'?t|don'?t)\s+(?:the|my|this)\s+(?:board"
        r"|thing|circuit)\b(?![^?]*\b(?:need|use|have)\b)|\bkeeps?\s+(?:re)\w+ing\b|\b(?:what"
        r"|where)\b[^?]{0,30}\b(?:next|first|start|begin|now)\b|\bwhat(?:'s|\s+is)\s+(?:wrong|broken"
        r"|the\s+(?:problem|fault|cause))\b|\b(?:most\s+)?likely\b"
        r"|\bwhich\s+part\s+(?:is|has|failed|broke)\b|\bhelp\b|\bstuck\b(?!\s+(?:button|in|pressed))"
        r"|\bdiagnos\w+|\bfix\s+(?:it|this|my)\b|\bsuspects?\b"
        r"|\bwhat\s+(?:should|do|can)\s+i\s+(?:do|check|test|measure)\b|\bwon'?t\s+(?:turn|power|start"
        r"|boot)|\bnot\s+working\b|\bdoesn'?t\s+work\b|\bis\s+dead\b",
    ),
    (
        "test",
        r"\b(?:how|where|what|which|can)\b[^?]{0,40}\b(?:test|check|measure|probe|verify|tell\s+(?:if|whether))\b"
        r"|\bhow\s+(?:do|can|would)\s+i\s+know\b",
    ),
    (
        "replace",
        r"\b(?:how|can|should|do)\b[^?]{0,30}\b(?:replace|change|swap|desolder|unsolder|solder|resolder"
        r"|remove|take\s+off|reflow|fit)\b",
    ),
    (
        "compare",
        r"\b(?:difference|differ|compare|versus|vs\.?|same\s+as|same\s+thing)\b|\bwhy\s+(?:are\s+there\s+)?two\b",
    ),
    (
        "where",
        r"\bwhere(?:'s|\s+is|\s+are|\s+can\s+i\s+find|\s+do\s+i\s+find|\s+on\s+the\s+board)\b"
        r"|\blocat\w+\b|\bfind\b[^?]*\bon\s+the\s+board",
    ),
    (
        "path",
        r"\bwhere\s+does\b[^?]*\b(?:come|get)\b[^?]*\bfrom\b|\bwhat\s+(?:feeds|supplies|powers|makes"
        r"|drives)\b|\bhow\s+does\b[^?]*\b(?:get|reach)"
        r"\b|\btrace\b|\bpath\b|\bwhere\s+does\b[^?]*\bgo\b|\bcome\s+from\b",
    ),
    (
        "on",
        r"\b(?:what|which|who|show|list)\b[^?]{0,30}\b(?:else\b|on\b|share|connected\s+to|connects?\s+to"
        r"|joined\s+to|hangs?|touch|attached)"
        r"|\bwhat\s+(?:is|are|'s)\s+(?:\w+\s+){0,3}(?:connected|on)\b|\bconnected\s+to\s+what\b",
    ),
    ("heat", r"\b(?:hot|warm|heat|heats|temperature|cool|watts?|dissipat\w+|burns?\s+up)\b"),
    ("current", r"\b(?:current|amps?|milliamps?|ma|draws?|consum\w+|how\s+much\s+power|load)\b"),
    (
        "read",
        r"\bwhat\s+does\b[^?]*\bread\b|^ohms\b|\bohms\s+(?:across|between|to|from)\b|\b(?:should|healthy"
        r"|expect\w*|supposed|normal(?:ly)?|correct|right|good)\b[^?]{0,40}\b(?:read|see|voltage|volts?|be"
        r"|reading|value|ohms?|measure|get|resistance|have)\b"
        r"|\bwhat\s+(?:is|'s|are)?\s*(?:the\s+)?(?:voltage|volts|resistance|ohms|reading)\b"
        r"|\bhow\s+many\s+(?:volts|ohms)\b|\bwhat\s+voltage\b",
    ),
    ("safe", r"\b(?:safe|safely|dangerous|danger|shock|hurt|risk|risky|electrocut\w+|touch)\b"),
    (
        "count",
        r"\bhow\s+many\b|\blist\s+(?:all|the|every)\b|\bwhich\s+(?:parts|chips|capacitors|resistors"
        r"|connectors|lights)\s+are\b",
    ),
    (
        "maker",
        r"\b(?:who\s+(?:made|designed|makes|built)|licen[cs]e|open\s+source|source|designer|author"
        r"|schematic|gerber|where\s+did\s+this|made\s+by|"
        r"(?:can(?:'t|not)|not)\s+(?:the\s+bench\s+)?(?:see|know|find|tell)|limits?\s+of|trust"
        r"|sure\s+are\s+you|measured)\b",
    ),
    (
        "size",
        r"\b(?:footprint|package|size|marked|marking|part\s+number|datasheet|what\s+value|value\s+of|what\s+type)\b",
    ),
    ("why", r"\bwhy\b|\bhow\s+come\b|\bpurpose\b|\breason\b"),
    (
        "what",
        r"\bwhat(?:'s|\s+is|\s+are|\s+does|\s+do|s)\b|\btell\s+me\s+about\b|\bexplain\b|\bdescribe\b"
        r"|\bwhich\b|\bdoes\b|\bhow\s+does\b|\bdo\b",
    ),
)
KINDS = tuple((k, re.compile(p, re.I)) for k, p in KINDS)

MODES = (
    ("stuck", r"\bstuck\b|\bjammed\b|\bheld\s+down\b|\bpressed\b"),
    ("short", r"\bshort\w*\b"),
    ("wrong", r"\bwrong\s+(?:value|part|voltage)\b"),
    ("through", r"\b(?:lets?|passes|straight)\s+through\b"),
    (
        "open",
        r"\bopen\b|\bmissing\b|\bremov\w+\b|\bfalls?\s+off\b|\bcrack\w*\b|\bbroken\s+joint\b"
        r"|\btake\s+(?:it\s+)?off\b|\bwithout\b|\blift\w*\b"
        r"|\bneed(?:ed)?\b|\bnecessary\b",
    ),
    (
        "dead",
        r"\bdead\b|\bdies?\b|\bdied\b|\bfails?\b|\bfailed\b|\bblown?\b|\bblows\b|\bburn\w*\b|\bbreaks?\b"
        r"|\bgone\b|\bgoes\b",
    ),
)
MODES = tuple((k, re.compile(p, re.I)) for k, p in MODES)

# Words that may leave this server in a web search. Nothing else a person typed ever does.
TECHNICAL = {
    "dropout",
    "ldo",
    "ripple",
    "decoupling",
    "bypass",
    "ceramic",
    "tantalum",
    "electrolytic",
    "esr",
    "oscillation",
    "overheating",
    "hot",
    "heat",
    "short",
    "shorted",
    "brownout",
    "reset",
    "bootloader",
    "boot",
    "crystal",
    "load",
    "capacitor",
    "capacitors",
    "resistor",
    "regulator",
    "pullup",
    "pulldown",
    "divider",
    "schottky",
    "diode",
    "polyfuse",
    "fuse",
    "ferrite",
    "inductor",
    "usb",
    "cc",
    "enumeration",
    "dtr",
    "uart",
    "spi",
    "i2c",
    "flash",
    "qspi",
    "leakage",
    "thermal",
    "shutdown",
    "footprint",
    "substitute",
    "replacement",
    "equivalent",
    "pinout",
    "desolder",
    "reflow",
    "esd",
    "tvs",
    "latchup",
    "inrush",
    "backfeeding",
    "reverse",
    "polarity",
    "led",
    "current",
    "voltage",
    "power",
    "supply",
    "ground",
    "noise",
    "stability",
    "output",
    "input",
    "enable",
    "mosfet",
    "transistor",
    "multimeter",
    "continuity",
    "impedance",
    "termination",
    "battery",
    "charger",
    "lithium",
    "antenna",
    "wifi",
    "frequency",
    "clock",
    "drift",
}
_ALIKE = {
    "overheats": "overheating",
    "overheat": "overheating",
    "caps": "capacitors",
    "cap": "capacitor",
    "warm": "hot",
    "shorts": "short",
    "swap": "substitute",
    "instead": "substitute",
    "pull-up": "pullup",
    "pull-down": "pulldown",
    "resistors": "resistor",
    "diodes": "diode",
    "leds": "led",
    "oscillate": "oscillation",
    "oscillates": "oscillation",
    "fuses": "fuse",
    "volts": "voltage",
    "regulators": "regulator",
    "type-c": "usb",
    "usb-c": "usb",
}
_ABOUT_BOARDS = re.compile(
    r"\b(?:board|circuit|volt\w*|amps?|current|ohms?|resist\w*|capacit\w*|solder\w*|meter|multimeter"
    r"|probe\w*|short|rail|net|"
    r"trace|via|pin|pins|pad|pads|ground|chip|usb|power\w*|led|diode|fuse|crystal|regulator|repair"
    r"|fault|reading|signal|"
    r"component|parts?|pcb|firmware|program|reset|boot|connector|battery|wire|copper|flux|light|heat"
    r"|hot|warm|oscillo\w+|ol|continuity)\b",
    re.I,
)


@dataclass
class Asked:
    text: str
    kind: str
    parts: list[str] = field(default_factory=list)
    nets: list[str] = field(default_factory=list)
    unknown: list[str] = field(default_factory=list)  # names that are not on this board
    pins: list[tuple[str, str]] = field(default_factory=list)
    mode: str = ""
    value: str = ""  # a replacement value or name somebody proposes
    volts: float | None = None  # a supply somebody proposes
    readings: dict[str, float] = field(default_factory=dict)  # spot id to what they say it reads
    group: str = ""  # a kind of part meant as a whole: "the capacitors"
    off_topic: bool = False
    pointed: bool = False  # "it", "that chip"


def _refs(text: str, desk: Desk) -> tuple[list[str], list[str]]:
    known = {r.upper(): r for r in desk.board.parts}
    found, unknown = [], []
    for m in _REF.finditer(text):
        ref = (m[1] + m[2]).upper()
        if ref in known:
            found.append(known[ref])
        elif re.fullmatch(r"(?:R|C|L|D|U|Q|J|Y|F|FB|SW|IC|LED|TP|K|T)\d+", ref) and not re.search(r"\s", m[0]):
            if not _net_like(ref, desk):
                unknown.append(ref)
    for ref in desk.board.parts:  # boards that name parts USB, RST, I2C
        if not re.fullmatch(r"[A-Z]+\d+", ref) and re.search(
            rf"(?<!\w){re.escape(ref)}\s+(?:connector|button|header|socket|port|switch)\b", text, re.I
        ):
            found.append(ref)
    return list(dict.fromkeys(found)), list(dict.fromkeys(unknown))


def _net_like(word: str, desk: Desk) -> bool:
    return any(canon(word) == canon(n) for n in desk.board.nets)


def _by_value(text: str, desk: Desk) -> list[str]:
    """Parts named by what is printed on them: "the AMS1117", "5.1k resistors", "CH340"."""
    low, found = text.lower(), []
    words = set(re.findall(r"[a-z0-9.]{4,}", low))
    for ref, p in desk.board.parts.items():
        marked = re.sub(r"[_\s]", "", p.value.lower())
        if len(marked) >= 5 and re.search(r"[a-z]", marked) and re.search(r"\d", marked):
            if any(re.search(r"[a-z]", w) and re.search(r"\d{2}", w) and marked.startswith(w) for w in words):
                found.append(ref)
    if found:
        return [r for r in found if desk.kinds[r] != "connector"] or found
    kind = next((k for k, p in _NOUNS if k in ("resistor", "capacitor") and p.search(text)), "")
    for m in re.finditer(r"(?<![\w.])(\d+(?:\.\d+)?)\s?([kKMRΩunpµ]|ohm|uF|nF|pF|µF)(?:F|\b)?", text):
        size, cap = ohms_of(m[1] + m[2][0].replace("o", "R").replace("Ω", "R")), farads(m[1] + m[2][:1])
        for ref in desk.board.parts:
            k, value = desk.kinds[ref], desk.board.parts[ref].value
            if k == "resistor" and kind != "capacitor" and size and ohms_of(value) == size:
                found.append(ref)
            elif (
                k == "capacitor"
                and kind != "resistor"
                and cap
                and farads(value)
                and abs(farads(value) / cap - 1) < 0.01
            ):
                found.append(ref)
    return found


def _regulator_for(text: str, desk: Desk) -> list[str]:
    """ "The 3.3 V regulator" is the one that makes 3.3 V, whatever is printed on another."""
    m = re.search(r"(\d+(?:[.,]\d+)?)\s?V(?:olts?)?\s+(?:voltage\s+)?(?:regulator|ldo)\b", text, re.I)
    if not m:
        return []
    volts = float(m[1].replace(",", "."))
    return [r for r, x in desk.regs.items() if abs((desk.volts(x["out"]) or 0) - volts) < 0.06 * volts][:1]


def stems(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9]{2,}", text.lower())
    return {re.sub(r"(?:ing|ed|es|s)$", "", w)[:7] if len(w) > 3 else w for w in words if w not in _WEAK}


def _by_role(text: str, desk: Desk) -> tuple[list[str], str]:
    """Parts that fit "the regulator" or "the USB socket", or the kind when a whole group is meant."""
    for kind, pattern in _NOUNS:
        m = pattern.search(text)
        if not m:
            continue
        same = [r for r, k in desk.kinds.items() if k == kind]
        if not same:
            continue
        said = stems(text) | ({"usb"} if re.search(r"\busb\b", text, re.I) else set())
        plural = bool(re.search(r"s$", m[0], re.I)) and not re.search(r"bus$", m[0], re.I)
        if len(same) == 1:
            return same, ""
        score = {r: len(said & stems(f"{desk.jobs.get(r, '')} {desk.board.parts[r].value} {r}")) for r in same}
        if kind == "connector" and "usb" in said:
            score = {r: s + 3 * ("usb" in desk.board.parts[r].footprint.lower()) for r, s in score.items()}
        if kind == "chip" and re.search(r"\b(?:main|micro\w*|mcu|cpu|processor|brain|module)\b", text, re.I):
            score = {
                r: s + 3 * bool(re.search(r"main chip|runs (?:your|the) program", desk.jobs.get(r, "")))
                for r, s in score.items()
            }
        if kind == "led" and re.search(r"\b(?:power|on)\s+(?:led|light)", text, re.I):
            score = {r: s + 3 * ("power light" in desk.jobs.get(r, "")) for r, s in score.items()}
        if kind == "regulator" and not max(score.values()):
            score = {r: int(r in desk.regs) for r in same}
        top = max(score.values())
        if top:
            best = [r for r in same if score[r] == top]
            if len(best) <= 3 and not (plural and len(best) == 1 and top == 1):
                return best, ""
            return [], kind
        return ([], kind) if plural or len(same) > 3 else (same, "")
    return [], ""


def _nets(text: str, desk: Desk, refs: list[str]) -> tuple[list[str], list[tuple[int, int]]]:
    """Lines somebody named, and which pieces of the text did it."""
    ground = desk.model.ground
    hits: dict[str, float] = {}
    spans: list[tuple[int, int]] = []
    low = text.lower()

    def hit(net: str, score: float, span: tuple[int, int]) -> None:
        hits[net] = max(hits.get(net, 0), score)
        spans.append(span)

    for net in desk.board.nets:
        label = desk.model.net_label(net).split(",")[0].lower()
        if (
            len(label) > 4
            and re.search(r"[a-z]{3}", label)
            and (m := re.search(rf"(?<!\w){re.escape(label)}(?!\w)", low))
        ):
            hit(net, 5 + len(label) / 20, m.span())
    exact = {canon(n): n for n in desk.board.nets}
    exact |= {
        canon(re.sub(r"^Net-\((.*)\)$", r"\1", n).split("-")[-1]): n for n in desk.board.nets if n.startswith("Net-(")
    }
    bare = {}
    for n in desk.board.nets:
        for a in net_names(n, desk.model.net_label(n)):
            if len(a) > 2 and a not in ("LED", "USB", "LINE", "OUT", "PAD1", "PAD2", "SIDE"):
                bare.setdefault(a, []).append(n)
    ref_words = {r.upper() for r in desk.board.parts}
    for m in re.finditer(r"(?<![\w.])[+/]?(?:\d+(?:[.,]\d+)?\s?V\d*A?\b|[A-Za-z][\w]*(?:[+-](?=\W|$))?)", text, re.I):
        word = canon(m[0])
        if (
            len(word) < 2
            or word in ref_words
            or (
                word.isalpha()
                and m[0].islower()
                and word
                not in (
                    "VCC",
                    "VDD",
                    "GND",
                    "VBUS",
                    "VIN",
                    "EN",
                    "RESET",
                    "RST",
                    "SDA",
                    "SCL",
                    "MOSI",
                    "MISO",
                    "GROUND",
                )
            )
        ):
            continue
        if word in ("GND", "GROUND"):
            hit(ground, 1, m.span())
        elif word in exact:
            hit(exact[word], 4, m.span())
        elif word in bare:
            for n in bare[word]:
                hit(n, 3 if n in desk.power else 2.5, m.span())
    for q in quantities(text):  # "the 3.3 V rail", "5 volts line"
        if q.unit != "V":
            continue
        after = re.match(r"\s*(?:rail|line|net|supply|output|side|pin)\b", text[q.end :], re.I)
        weigh = re.search(r"\bdiffer|\bcompare|\bversus\b|\bvs\b", text, re.I)
        near = [n for n in desk.power if (v := desk.volts(n)) and abs(v - q.value) < 0.08 * q.value]
        if near and (after or weigh) and not set(near) & set(hits):
            named = [n for n in near if re.search(r"\brail\b", desk.line(n))] or near
            hit(max(named, key=lambda n: len(desk.board.nets[n])), 4 if weigh else 3, (q.start, q.end))
    if re.search(r"\breset\s+(?:line|pin|signal)\b", low) and not hits:
        for n in desk.board.nets:
            if re.search(r"nrst|/run$|/en$|reset", n, re.I):
                hit(n, 3, (0, 0))
                break
    if not hits:
        return [], spans
    top = max(hits.values())
    best = sorted((n for n in hits if hits[n] >= top - 0.6 or hits[n] >= 4), key=lambda n: -hits[n])
    if len(best) > 1 and top < 4:  # one short name that fits several lines: take the one that feeds the most
        words = stems(text)
        best = sorted(best, key=lambda n: (-len(words & stems(desk.model.net_label(n))), -len(desk.board.nets[n])))
        best = best[:1]
    return best[:3], spans


_READS = re.compile(
    r"(?:reads?|reading|measures?d?|measuring|shows?|showing|says|gives?|gives\s+me|get(?:ting|s)?|got|only"
    r"|just|at|is|was|=|drops?\s+to|down\s+to|sits\s+at)"
    r"\s*(?:only|just|about|around|like|at|me|a)?\s*$",
    re.I,
)
_WHICH = re.compile(
    r"^\W*(?:and\s+|so\s+)?(?:which|where|what|(?:should|does|do|can))\b(?!.*\b(?:my|mine|reads?|shows?|got|measures?d?)\b)"
    r"[^?]*\b(?:is|are|at|has|have|carries|gives?|gets?)\s+(?:the\s+)?\d",
    re.I,
)
_THERE = re.compile(
    r"\b(\d+(?:\.\d+)?)\s?v(?:olts?)?\b(?:\s+(?:rail|line|supply|input|side|from\s+usb))?\s+(?:is|are|looks?|seems?|reads?)\s+"
    r"(?:there|present|ok|okay|fine|good|right|correct|healthy|normal)\b(?!\s*\?)",
    re.I,
)
_CAP_AT = re.compile(
    r"\bregulator(?:'?s)?\s+(?P<a>output|input|out|in)\b|\b(?P<b>output|input)\s+(?:side\s+)?of\s+the\s+regulator\b",
    re.I,
)
_OPEN = re.compile(r"\bo\.?l\.?\b|\bopen\s+line\b|\bover\s?load\b|\binfinite\b", re.I)
_NOTHING = re.compile(
    r"\b(?:reads?|shows?|get|is|has|gives)\s+(?:0|zero|nothing|no\s+voltage|dead)\b(?![.,]?\d)"
    r"|\bno\s+(?:voltage|volts)\b",
    re.I,
)


def _reading(
    text: str, desk: Desk, parts: list[str], nets: list[str], pins: list[tuple[str, str]]
) -> tuple[str, float] | None:
    found = None
    if _WHICH.search(text):
        return None  # "which pin is 5 V?" asks for a place, it does not report a reading
    for q in quantities(text):
        if q.unit not in ("V", "Ω") or q.glued:
            continue
        place = re.match(
            r"\s*(?:rail|line|net|supply|output|side|pin|from|after|header|part|resistor|one)\b", text[q.end :], re.I
        )
        if not place and _READS.search(text[: q.start]):
            found = (q.value, q.unit)
    if found is None:
        bare = re.search(
            r"\b(?:reads?|says|shows?|get(?:ting)?|got|measures?|is\s+only)\s+(?:only\s+|just\s+"
            r"|about\s+)?(\d+(?:\.\d+)?)(?!\s?[\w%.])",
            text,
            re.I,
        )
        if bare and (nets or parts):
            found = (float(bare[1]), "V" if nets or pins else "Ω")
        elif (
            _OPEN.search(text)
            and (parts or nets)
            and re.search(r"\b(?:reads?|shows?|get|got|says|gives)\b", text, re.I)
        ):
            found = (OL, "Ω")
        elif _NOTHING.search(text) and (nets or pins):
            found = (0.0, "V")
    if found is None:
        return None
    value, unit = found
    ids = [f"V:{r}.{p}" for r, p in pins] if unit == "V" else []
    if unit == "Ω":
        ids += [f"{c}:{r}" for r in parts for c in ("R", "D", "C")]
    ids += [f"{'V' if unit == 'V' else 'R'}:{n}" for n in nets]
    if unit == "V":
        for r in parts:
            if r in desk.regs:
                side = "in" if re.search(r"\bin(?:put)?\b", text, re.I) else "out"
                ids.append(f"V:{desk.regs[r][side]}")
            elif desk.kinds[r] in ("capacitor", "chip"):
                ids += [f"V:{n}" for n in desk.nets(r) if n in desk.power][:1]
    spot = next((i for i in ids if i in desk.spots), None)
    return (spot, value) if spot else None


def _caps_at(desk: Desk, into: bool) -> list[str]:
    """The capacitors on one side of the regulator, the biggest first."""
    from .board import farads

    reg = next(iter(desk.regs.values()), None)
    if not reg:
        return []
    net = reg["in" if into else "out"]
    caps = [r for r in desk.on(net) if desk.kinds[r] == "capacitor" and desk.model.ground in desk.nets(r)]
    return sorted(caps, key=lambda r: -(farads(desk.board.parts[r].value) or 0))[:4]


def _pins(text: str, desk: Desk, parts: list[str]) -> list[tuple[str, str]]:
    found = []
    for m in re.finditer(r"\b(?:pin|pad)\s*#?\s*([A-Z]?\d{1,2})\b", text, re.I):
        for ref in parts:
            if any(p.number.upper() == m[1].upper() for p in desk.board.parts[ref].pads):
                found.append((ref, m[1].upper() if not m[1].isdigit() else m[1]))
    return found


_OFFER = (
    r"(?:an?\s+|the\s+|my\s+|some\s+)?(?P<v>[\w.µΩ-]*\d[\w.µΩ-]*(?:\s?(?:k|K|M|R|ohms?|Ω|uF|nF|pF|µF"
    r"|u|n|p|V|A|mA|MHz)\b)?)"
)
_NEW = (
    re.compile(_OFFER + r"[^?,.]{0,40}?\b(?:instead\s+of|in\s+place\s+of|rather\s+than|for|as\s+a|replace)\b", re.I),
    re.compile(r"\b(?:with|by|for)\s+" + _OFFER, re.I),
    re.compile(r"\b(?:use|fit|put|try|solder(?:\s+in)?)\s+" + _OFFER, re.I),
)


def _offer(text: str, desk: Desk, parts: list[str]) -> str:
    """The new value or part somebody wants to use."""
    skip = {p.upper() for p in desk.board.parts}
    turned = re.search(r"\b(?:replac|swap|chang)\w*\b.*\b(?:with|by|for)\b", text, re.I) and not re.search(
        r"\binstead\b", text, re.I
    )
    order = (_NEW[1], _NEW[0], _NEW[2]) if turned else _NEW
    here = [re.sub(r"[_\s]", "", p.value.lower()) for p in desk.board.parts.values()]
    for pattern in order:
        for m in pattern.finditer(text):
            word = m["v"].strip(" .?-")
            on_board = len(word) >= 5 and any(v.startswith(word.lower()) for v in here)
            if word.upper() not in skip and not re.fullmatch(r"\d", word) and not on_board:
                return word
    return ""


_GOT = (
    r"(?:only\s+)?(?:have|got|has|found)\s+(?:only\s+)?(?:an?\s+)?(?P<v>[\w.]*\d[\w.]*(?:\s?(?:ohms?|[kKMRunpµ]F?))?)"
)
_PLAIN = (
    # "got a 10k, can I stick it where the 2.2k goes"
    re.compile(_GOT + r"\b.*\bwhere\s+(?:the\s+)?(?P<at>.+?)\s+(?:goes|was|is|sits|belongs)\b.*", re.I),
    re.compile(
        r".*\b(?:stick|put|use|fit|solder)\s+(?:an?\s+|my\s+)?(?P<v>[\w.]*\d[\w.]*)\b.*\bwhere\s+(?:the\s+)?(?P<at>.+?)"
        r"\s+(?:goes|was|is|sits|belongs)\b.*",
        re.I,
    ),
    # "only have a 3.3k for R1, can I sub it", "I only got a 1k, can it replace R1 330"
    re.compile(_GOT + r"\b.*\b(?:replace|instead\s+of)\s+(?P<at>.+)", re.I),
    re.compile(_GOT + r"\s+(?:\w+\s+)?for\s+(?P<at>[A-Z]{1,4}\d{1,3})\b.*\b(?:sub|use|fit|work|ok|okay)\b.*", re.I),
)


def plainly(text: str, desk: Desk) -> str:
    """The same question in the order the rules read best."""
    said = re.sub(r"(?<![\d.])\.(\d)", r"0.\1", plain(text))  # ".4v"
    said = re.sub(r"\b(\d+\.\d)(?=\s+(?:rail|line|supply)\b)", r"\1 V", said)  # "the 3.3 rail"
    for pattern in _PLAIN:
        if m := pattern.search(said):
            at = m["at"].strip(" .?!")
            named = [w for w in re.findall(r"[A-Za-z]+\d*", at) if w.upper() in {r.upper() for r in desk.board.parts}]
            return f"Can I use a {m['v'].strip()} instead of {named[0] if named else 'the ' + at}?"
    if re.search(r"\bthe\s+input\b(?!\s+(?:of|pin|side|cap))", said, re.I) and re.search(
        r"\bread|\bvolt|\bmeasure", said, re.I
    ):
        said = re.sub(r"\bthe\s+input\b", desk.line(desk.supply["net"]), said, count=1, flags=re.I)
    if not re.search(r"\bregulator\b", said, re.I) and re.search(r"\d\s?v\b", said, re.I):
        line = next((r["out"] for r in desk.regs.values() if r["out"] in desk.power), None)
        if line and re.search(
            r"\b(?:measur\w+|reads?|reading|get(?:ting)?|got)\b[^?]*\d\s?v(?:olts?)?\s+out\b", said, re.I
        ):
            said = re.sub(r"\bout\b", f"on {desk.model.net_label(line).split(',')[0]}", said, count=1, flags=re.I)
    return said


def understand(text: str, desk: Desk, part: str | None, net: str | None, history: list[tuple[str, str]]) -> Asked:
    clean = plainly(" ".join(fold(text).text.split()), desk)
    kind = next((k for k, p in KINDS if p.search(clean)), "")
    if re.search(r"\bwhat(?:'s|\s+is|\s+does)\s+(?:the\s+)?\w+\s+(?:actually\s+)?do\b", clean, re.I):
        kind = "what"
    concept = bool(
        re.search(
            r"\bwhat(?:'s|\s+is|\s+are|\s+does)\s+(?:an?\s+|(?!the\b|this\b|that\b|my\b|it\b"
            r"|pin\b)(?=[A-Za-z-]+\s*(?:\?|$|mean)))",
            clean,
        )
    )
    if kind == "next" and _refs(clean, desk)[0] and dict(KINDS)["test"].search(clean):
        kind = "test"
    follow = bool(_FOLLOW.search(clean)) or len(clean.split()) <= 3
    parts, unknown = _refs(clean, desk)
    if not parts:  # a few parts have a name without a number, such as PWR
        parts = [
            r for r in desk.board.parts if r.isalpha() and len(r) > 2 and r.isupper() and re.search(rf"\b{r}\b", clean)
        ]
    nets, spans = _nets(clean, desk, parts)
    offer = _offer(clean, desk, parts) if kind in ("swap", "replace") else ""
    group = ""
    if (
        not parts
        and not unknown
        and re.search(r"\bcap(?:acitor)?s?\b|\d\s?[un]F\b", clean)
        and (m := _CAP_AT.search(clean))
    ):
        parts = _caps_at(desk, (m["a"] or m["b"]).lower().startswith("in"))
    if not parts and not unknown:
        rest = clean.replace(offer, " ") if offer else clean
        parts = _regulator_for(clean, desk) or _by_value(rest, desk)
        if not parts and not (nets and kind in ("on", "read", "path") and not re.search(r"\bregulator\b", clean, re.I)):
            parts, group = _by_role(clean, desk)
            # "the voltage on the reset line" names a line, not the reset button
            if nets and any(s <= m.start() < e for s, e in spans for _, p in _NOUNS for m in p.finditer(clean)):
                parts, group = ([], "") if len(parts) != 1 else (parts, group)
    if not unknown:
        for m in re.finditer(r"\b(?:GPIO|IO|P[A-F]|D|A)\s?\d{1,2}\b", clean):
            word = m[0].replace(" ", "").upper()
            if (
                not nets
                and word not in {p.upper() for p in desk.board.parts}
                and not _net_like(word, desk)
                and len(word) > 2
            ):
                unknown.append(word)
    pointed = False
    if concept and nets and not re.search(r"\bwhat(?:'s|\s+\w+)\s+an?\s", clean):
        concept = False
    if concept and kind in ("what", "why") and not _refs(clean, desk)[0]:
        return Asked(
            clean,
            "general",
            parts[:4],
            nets,
            off_topic=not (parts or group or _ABOUT_BOARDS.search(clean) or search_words(clean, [])),
            group=group,
        )
    if not parts and not nets and not group and not unknown and kind not in ("maker", "feed", "next", "count"):
        before = _from_history(history, desk) if follow or _POINTING.search(clean) else ([], [])
        if part in desk.board.parts and (part or net):
            parts, pointed = [part], True
        elif net in desk.board.nets:
            nets, pointed = [net], True
        elif any(before):
            (parts, nets), pointed = before, True
    if (
        follow
        and kind in ("", "what", "why")
        and history
        and (parts or nets)
        and not re.search(r"\bwhat\s+(?:is|does)\b", clean, re.I)
    ):
        kind = next((k for k, p in KINDS if p.search(history[-1][0])), kind)
        if kind == "swap" and not offer:
            kind = "what"
    pins = _pins(clean, desk, parts)
    said = Asked(clean, kind, parts[:12], nets, unknown, pins, group=group, value=offer, pointed=pointed)
    if kind == "on" and re.search(
        r"\bwhat(?:'s|\s+is|\s+are)?\s+(?:the\s+)?(?:volt\w*|resistance|ohms|reading)\b", clean, re.I
    ):
        said.kind = kind = "read"
    said.mode = next((k for k, p in MODES if p.search(clean)), "")
    for clause in re.split(r"[;?!]\s*|,\s+|\.\s+|\s+(?:and|but|while)\s+", clean):
        here = _refs(clause, desk)[0], _nets(clause, desk, [])[0]
        here = here if any(here) else (parts, nets)
        if one := _reading(clause, desk, here[0] or _by_role(clause, desk)[0], here[1], _pins(clause, desk, here[0])):
            said.readings[one[0]] = one[1]
    if not said.readings and (one := _reading(clean, desk, parts, nets, pins)):
        said.readings[one[0]] = one[1]
    if said.readings and not re.search(r"\b(?:what\s+if|would|could)\b", clean, re.I):
        for m in _THERE.finditer(clean):  # "but 5 V is there" is a good reading too
            at = [n for n in desk.power if (v := desk.volts(n)) and abs(v - float(m[1])) < 0.08 * v]
            at.sort(key=lambda n: (n != desk.supply["net"], -len(desk.board.nets[n])))
            if at and f"V:{at[0]}" in desk.spots:
                said.readings.setdefault(f"V:{at[0]}", round(desk.spots[f"V:{at[0]}"].value, 2))
    if said.readings and kind not in ("swap", "fail", "feed", "compare"):
        said.kind = "off"
    elif (
        kind in ("why", "what", "next", "")
        and re.search(
            r"\b(?:low|high|wrong|off|odd|missing|dark|dead|(?:not|n't|never|nt)\s+(?:\w+\s+)?(?:lit|on"
            r"|coming|come|light\w*|shin\w+|glow\w*|work\w*|blink\w*))\b",
            clean,
        )
        and (nets or parts)
        and (re.search(r"\b(?:why|my|reading)\b", clean, re.I) or any(desk.kinds[p] == "led" for p in parts))
    ):
        said.kind = "off"
    if kind == "feed":
        volts = [q.value for q in quantities(clean) if q.unit == "V"]
        said.volts = max(volts) if volts else None
        if said.volts and re.search(r"\b(?:should|what)\b[^?]{0,20}\b(?:read|be|see)\b", clean, re.I):
            said.kind = "read"
    technical = bool(_ABOUT_BOARDS.search(clean)) or bool(search_words(clean, []))
    said.off_topic = not (
        parts or nets or group or unknown or technical or kind in ("next", "maker", "safe", "count", "feed")
    )
    if not said.kind:
        said.kind = "what" if parts or nets or group else "general"
    if said.kind in ("what", "why", "heat", "current", "swap", "test", "read") and not (
        parts or nets or group or unknown
    ):
        said.kind = "general" if said.kind not in ("heat", "current") else said.kind
    return said


def _from_history(history: list[tuple[str, str]], desk: Desk) -> tuple[list[str], list[str]]:
    for q, a in reversed(history):
        parts = _refs(q, desk)[0] or _by_value(q, desk)
        nets = _nets(q, desk, [])[0]
        if not parts and not nets:
            parts = _by_role(q, desk)[0]
        if not parts and not nets:
            parts = _refs(a, desk)[0][:1]
        if parts or nets:
            return parts[:2], [] if parts else nets[:2]
    return [], []


def search_words(text: str, values: list[str]) -> list[str]:
    """The only words that may be sent to a public search: catalogue names of parts and terms of the trade."""
    named = []
    for v in values:
        m = re.match(r"[A-Za-z]{2,8}\d{2,6}[A-Za-z]{0,3}", v)
        if m and not re.search(r"receptacle|conn|pin", v, re.I):
            named.append(m[0])
    words = [_ALIKE.get(w, w) for w in re.findall(r"[a-z0-9][a-z0-9-]+", text.lower())]
    return list(dict.fromkeys([*named, *(w for w in words if w in TECHNICAL)]))
