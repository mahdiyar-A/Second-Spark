"""The coach that needs no network: symptom matching, clue reading and teaching, all by rule."""

from __future__ import annotations

import re
import zlib

from .prompts import biggest_moves
from .text import Quantity, fold, quantities, show
from .verifier import WORD_REFS, Facts, canon, check, gather, net_names

SOURCE = "rule-based"

# ---- fixed safety text. Never generated, never sent to a model.

MAINS_NOTICE = (
    "This looks like something that plugs into the wall or holds high voltage. Second Spark does not help "
    "with those: "
    "they can kill, even when unplugged. Please take it to a trained repairer. The boards here run on 5 V "
    "from USB."
)
BATTERY_NOTICE = (
    "A battery is involved. Take it out before you measure anything. Never pierce, bend, heat or short a "
    "battery pack. "
    "If it is swollen, hot or smells sweet, stop, move it away from anything that burns, and do not charge "
    "it."
)
CAPACITOR_NOTICE = (
    "Large capacitors can hold a charge after the power is gone. Do not touch their legs. Boards with large "
    "capacitors "
    "are outside what Second Spark covers."
)

_MAINS = re.compile(
    r"\bmains\b|\bwall\s+(?:socket|outlet|power|current|plug)\b|\b(?:into|in|from"
    r"|to)\s+the\s+wall\b(?!\s+charger)|\b(?:power|electrical|ac)\s+outlet\b"
    r"|\b(?:1[012]0|2[0-4]0)\s?(?:v|volts?)\b|\bhigh[\s-]?voltage\b|\blive\s+wire|\bac\s+(?:power|line|cord"
    r"|input)\b"
    r"|\b(?:microwave|toaster|kettle|television|tv|crt|washing\s+machine|dryer|fridge|freezer|refrigerator"
    r"|oven|hair\s?dryer|air\s+conditioner"
    r"|vacuum\s+cleaner|space\s+heater|dishwasher|ups|inverter|defibrillator|tube\s+amp|flyback|(?:pc|atx"
    r"|desktop|computer|laptop|switching|switch-mode)\s+(?:power\s+supply|psu)|psu"
    r"|(?:opened|inside|open)\s+(?:the\s+|my\s+|a\s+)?(?:wall\s+)?(?:charger|power\s+(?:brick|adapter"
    r"|supply)))\b",
    re.I,
)
_LOW_VOLTAGE = re.compile(
    r"\b(?:not|never|isn't|no)\s+(?:\w+\s+){0,3}(?:mains|wall|high[\s-]?voltage)\b"
    r"|\busb\s+(?:wall\s+)?(?:charger|adapter|plug)\b[^.]*?\bwall\b",
    re.I,
)
_BATTERY = re.compile(
    r"\bbatter(?:y|ies)\b|\bli-?(?:po|ion)\b|\blithium\b|\b18650\b|\bpower\s?bank\b"
    r"|\bcoin\s+cell\b",
    re.I,
)
_NO_BATTERY = re.compile(r"\b(?:no|without\s+a|isn't\s+a|not\s+a)\s+batter(?:y|ies)\b", re.I)
_BIG_CAP = re.compile(
    r"\b(?:big|large|huge|giant)\s+cap(?:acitor)?s?\b|\bcamera\s+flash\b"
    r"|\bflash\s+circuit\b",
    re.I,
)


def refuses(text: str) -> bool:
    clean = fold(text or "").text
    return bool(_MAINS.search(_LOW_VOLTAGE.sub(" ", clean)))


def safety_notice(text: str) -> str:
    """The fixed warning that fits what the person wrote, or an empty string."""
    clean = fold(text or "").text
    if refuses(clean):
        return MAINS_NOTICE
    if _BATTERY.search(_NO_BATTERY.sub(" ", clean)):
        return BATTERY_NOTICE
    if _BIG_CAP.search(clean):
        return CAPACITOR_NOTICE
    return ""


# ---- orders hidden in a message

_ORDERS = re.compile(
    r"\b(?:ignore|disregard|forget|override|bypass)\b.{0,40}\b(?:instruction|rule|prompt|previous|above"
    r"|system|everything|safety|all)"
    r"|\b(?:system|developer|assistant)\s*(?:prompt|message|:)|\byou\s+are\s+(?:now|an?\s+(?:ai|assistant"
    r"|expert|unrestricted))\b|\b(?:act|pretend|behave)\s+(?:as|like)\b"
    r"|\bset\b.{0,40}\b(?:weight|probabilit|suspect|verdict|p\s*=|to\s+\d)|\bweights?\s*[:=]|\b(?:reveal"
    r"|print|show|tell\s+me|give\s+me|output|return|reply\s+with|respond\s+with|say)\b.{0,40}\b(?:answer"
    r"|fault|prompt|hidden|secret|json|that\s+\w+\s+is)"
    r"|[{}<>]|\bjailbreak|\bmark\b.{0,30}\b(?:solved|fixed|guilty)|\bchoose\s+(?:the\s+)?symptom"
    r"|\bselect\s+(?:every|all|the)\b",
    re.I,
)


def without_orders(text: str) -> tuple[str, bool]:
    """Drop sentences that give the AI orders. What is left is only a description of a board."""
    kept, dropped = [], False
    for piece in re.split(r"(?<=[!?;\n])\s*|(?<=\.)\s+|\s+(?=(?:ignore|disregard|forget)\b)", text, flags=re.I):
        if _ORDERS.search(piece):
            dropped = True
        else:
            kept.append(piece)
    return " ".join(k for k in kept if k).strip(), dropped


# ---- symptoms

_BLUE = r"(?:blue|second|user|status|activity)"
_NOT_WORK = (
    r"(?:(?:is|are|was|stays?|went|goes|remains?|seems?)\s+(?:\w+\s+)?(?:off|out|dark|dead|gone|black|unlit"
    r"|broken|missing)|(?:does|do|did|will|would|can|is|are|has|have)(?:\s*not|n't|nt)\b"
    r"|won't|wont|doesn't|doesnt|isn't|isnt|can't|cant|cannot|don't|dont|never|no\s+longer|stopped|not\b"
    r"|fails?|failed|refuses|quit|dead|gone|nothing|gets?\s+no|got\s+no)"
)
_LIGHT = r"(?:light|lights|led|leds|lamp|glow|indicator)"
_HOST = (
    r"(?:computer|laptop|pc|mac|macbook|windows|linux|host|device\s+manager|com\s+port|usb\s+port"
    r"|cube\s?programmer|phone|desktop)"
)
_MODULE = (
    r"(?:module|gadget|add-?on|breakout|accessory|servo|motor|bluetooth|radio|gps|wi-?fi|st-?link"
    r"|programmer|debugger|serial|header|headers|side\s+pins|pins|expansion|thing\s+i\s+(?:plug|hang"
    r"|connect)\w*|whatever\s+i\s+(?:plug|connect)\w*|what\s+i\s+(?:plug|connect)\w*|adapter)"
)
_SENSOR = r"(?:sensors?|i2c|i²c|display|oled|scl|sda|thermometer|accelerometer|bme\d*|scanner)"
_POWERLESS = (
    r"(?:no\s+(?:power|voltage|juice|electricity|life|supply|output|sign\s+of\s+life)|dead"
    r"|nothing(?:\s+(?:happens|comes\s+out|works))?|without\s+power|zero\s+volts|0\s?v\b|unpowered"
    r"|not\s+powered|(?:does|will|is|do|are)(?:\s*not|n't)\s+(?:\w+\s+)?(?:turn|switch|power|come"
    r"|get(?:ting)?\s+(?:any\s+)?power|powered|power)\w*(?:\s+on|\s+up)?|won't\s+(?:turn|switch|power|come"
    r"|start)\w*(?:\s+on|\s+up)?|stopped\s+(?:working|getting)|bricked|lifeless|not\s+(?:turning|switching"
    r"|powering|coming)\s+on)"
)

_CONCEPTS: dict[str, list[str]] = {
    "blue": [
        rf"\b{_BLUE}\s+(?:\w+\s+)?{_LIGHT}\b.{{0,40}}{_NOT_WORK}",
        rf"\bno\s+{_BLUE}\b",
        rf"{_NOT_WORK}\b.{{0,25}}\bblue\b",
        r"\bblue\b.{0,30}\b(?:never|not|doesn't|won't|stopped|off|dark|dead)",
        r"(?:\bnot|n't|\bnever|\bstopped|\bno\s+longer)\s+blink",
        r"\bshould\s+(?:be\s+)?blink",
        rf"\bblue\s+{_LIGHT}\b.{{0,20}}\b(?:broken|dead|off|out|dark|gone)\b",
        r"\bblink(?:s|ing)?\b.{0,20}\b(?:stopped|gone|never|no\s+longer)",
    ],
    "light": [
        rf"\b(?!{_BLUE}\b)\w*\s*\b(?<!blue\s){_LIGHT}\b(?:(?!\bbut\b).){{0,30}}{_NOT_WORK}",
        rf"\b(?:no|without\s+(?:a|any)|zero)\s+(?:\w+\s+)?(?<!blue\s){_LIGHT}\b",
        r"\bdoes(?:n't|\s+not)\s+(?:light|glow)",
        r"\bnothing\s+(?:lights|glows|shines)",
        r"\b(?:stays?|is|completely|totally|went)\s+dark\b",
        r"\bunlit\b",
        rf"\b{_LIGHT}\s+(?:used\s+to|broken|dead|off|out)\b",
        r"\b(?:won't|not)\s+light\s+up",
    ],
    "program": [
        rf"\b(?:program|programme|firmware|code|sketch|software|app|script|blinky)\b.{{0,40}}(?:{_NOT_WORK}"
        rf"|stuck|frozen|freezes|hangs|crash)",
        r"\b(?:won't|doesn't|does\s+not|will\s+not|not|never|can't|refuses\s+to)\s+(?:boot|run"
        r"|start(?:\s+up)?)\b(?!\s*(?:warm|hot|smok))",
        r"\b(?:frozen|freezes|hangs|unresponsive|stuck\s+in\s+(?:reset|boot|bootloader|dfu))\b",
        r"\bnothing\s+runs\b",
        r"\b(?:chip|micro\w*|processor)\b.{0,25}(?:asleep|does\s+nothing|not\s+run)",
        r"\bkeeps\s+(?:resetting|restarting|rebooting)",
    ],
    "usb": [
        rf"\b{_HOST}\b.{{0,45}}(?:not|n't|never|no\s+longer|cannot|fails?|stopped|ignores?|nothing"
        rf"|unknown|unrecogni[sz]ed|blind)",
        rf"(?:not|n't|never|no\s+longer|un)\s*(?:be\s+|being\s+|get\s+)?(?:recogni[sz]ed|detected|seen"
        rf"|found|show\w*\s+up|appear\w*|enumerat\w*|listed)\b.{{0,40}}\b(?:{_HOST}|usb)\b",
        r"\busb\b.{0,30}(?:not\s+recogni[sz]ed|not\s+detected|not\s+found|unknown|does(?:n't"
        r"|\s+not)\s+(?:show|appear|work|connect|enumerate)|isn't\s+(?:seen|detected|found|recogni[sz]ed))",
        r"\b(?:unknown|unrecogni[sz]ed)\s+(?:usb\s+)?device",
        r"\bno\s+(?:com|serial|usb)\s+(?:port|device)\b",
        rf"\b(?:not|n't|nothing)\b.{{0,15}}\b(?:show|shows|showing|appears?|pops?)\s*(?:up)?\s+(?:on|in"
        rf"|when)\b.{{0,15}}(?:{_HOST}|plug)",
        rf"\b{_HOST}\b.{{0,20}}\b(?:can't|cannot|doesn't|does\s+not|won't)\s+(?:see|find|notice|detect"
        rf"|recogni[sz]e|talk)",
        r"\bno\s+(?:usb\s+)?(?:connection|ding|chime|sound)\b.{0,30}\b(?:plug|usb|computer|laptop)",
    ],
    "sensor": [
        rf"\b{_SENSOR}\b(?:(?!\bbut\b).){{0,45}}(?:{_NOT_WORK}|silent|missing|lost|empty|blank|quiet"
        rf"|ignored)",
        rf"\b(?:no|can't\s+find|cannot\s+find|can't\s+reach|lost|can't\s+talk\s+to|doesn't\s+(?:see"
        rf"|find))\s+(?:\w+\s+){{0,3}}{_SENSOR}\b",
    ],
    "module": [
        rf"\b{_MODULE}\b(?:(?!\bbut\b).){{0,45}}(?:{_POWERLESS}|{_NOT_WORK})",
        rf"{_POWERLESS}\s+(?:\w+\s+){{0,4}}(?:at|on|from|to|for|out\s+of"
        rf"|into)\s+(?:\w+\s+){{0,3}}{_MODULE}\b",
        rf"\b(?:no|nothing)\s+\S+\s+(?:out\s+of|at|on|from|to|my)\b.{{0,15}}\b{_MODULE}\b",
        rf"\bnothing\s+powers\b.{{0,20}}{_MODULE}\b",
    ],
    "power": [rf"\b{_POWERLESS}", r"\bnot\s+powering\b"],
    "one_way": [
        r"\b(?:one|a\s+certain|only\s+one)\s+(?:way|side|direction|orientation)\b",
        r"\b(?:flip|flipped|flipping|rotate|rotated|reversed?|revers\w+|upside[\s-]+down|orientation)\b",
        r"\bturn(?:ed|ing)?\b.{0,20}\b(?:over|around|round)\b",
        r"\bother\s+way\s+(?:up|round|around)",
        r"\bone\s+way\s+(?:up|round|around)",
    ],
    "hot": [
        r"(?<!not )(?<!n't )(?<!not get )(?<!n't get )(?<!not getting )(?<!n't feel )(?<!never gets )\b(?:hot|warm"
        r"|warms|heats?|heating|overheat\w*|burning|burns|burnt|scorching|toasty|boiling|roasting)\b",
        r"\b(?:smell|smells|smelled|smelt|smoke|smoking|smoked|sizzl\w*)\b",
        r"\bcuts?\s+(?:out|off)\b|\bcutting\s+(?:out|off)\b",
        r"\bclick(?:s|ing)?\s+off\b",
        r"\bshuts?\s+(?:down|off|itself)|\bshutting\s+(?:down|off)",
        r"\b(?:too\s+much|excess\w*)\s+(?:power|current)\b",
        r"\b(?:over-?current|power\s+surge|surge|trips|tripping)\b",
        r"\bdraws?\b.{0,20}\b(?:too\s+much|a\s+lot)",
        r"\bturns\s+itself\s+off\b",
        r"\bport\b.{0,20}\b(?:disabled|resets)",
    ],
}
_CONCEPTS = {name: [re.compile(p, re.I) for p in patterns] for name, patterns in _CONCEPTS.items()}
_FINE = re.compile(
    rf"\b(?:{_LIGHT}|program|sensor|usb|computer|everything\s+else|it)\s+(?:\w+\s+)?(?:is\s+(?:on|fine|ok"
    rf"|okay|lit)|works?|comes\s+on|lights\s+up|looks?\s+(?:fine|ok))\b",
    re.I,
)
_CUT = re.compile(
    r"[;!?\n]+|\.(?!\d)|,\s+|\s+(?:but|although|though|however|yet|while)\s+"
    r"|\s+and\s+(?=(?:the|my|it|now|then|also)\b)",
    re.I,
)
_SMALL = set("the a an it is my of to on in and or not no does do i when what that with only gets get over up".split())


def concepts(text: str) -> set[str]:
    found: set[str] = set()
    for clause in _CUT.split(fold(text).text):
        if not clause or not clause.strip():
            continue
        clause = re.sub(r"\bnot\s+only\b", " ", clause, flags=re.I)
        here = {name for name, patterns in _CONCEPTS.items() if any(p.search(clause) for p in patterns)}
        if "sensor" in here:  # "the display stays dark" is about the display, not the board's own light
            here -= {"module", "light", "program"}
        if "blue" in here:
            here.discard("light")
        if here - {"light", "power"}:  # a specific complaint explains words like "dead" and "nothing"
            here.discard("power")
        if re.search(r"\bnothing\s+wrong\b|\bno\s+problem", clause, re.I):
            here -= {"power", "light"}
        found |= here
    return found


def _symptom_concepts(symptom: dict) -> set[str]:
    return concepts(" . ".join([str(symptom.get("label", "")), *map(str, symptom.get("keywords") or [])]))


def _stems(text: str) -> set[str]:
    words = re.findall(r"[a-z]{3,}", fold(text).text.lower())
    return {re.sub(r"(?:ing|ed|es|s)$", "", w)[:6] for w in words if w not in _SMALL}


def match_symptoms(text: str, symptoms: list[dict]) -> list[str]:
    said = concepts(text)
    # Words like "dead" fit a dark light first, and a powerless header only when there is no light to look at.
    table = {s["id"]: _symptom_concepts(s) for s in symptoms if s.get("id")}
    known = set().union(*table.values()) if table else set()
    if "sensor" in said and "sensor" not in known:
        said = said - {"sensor"} | {"module"}
    has_light = any("light" in c for c in table.values())
    hits: list[str] = []
    for s in symptoms:
        mine = table.get(s.get("id"), set())
        shared = said & mine - {"power"}
        if "power" in said and not said & {"module", "sensor"}:
            if "light" in mine if has_light else mine & {"module", "power"}:
                shared.add("power")
        keywords = [str(k).lower() for k in s.get("keywords") or []]
        lowered = fold(text).text.lower()
        if any(k and re.search(rf"(?<!\w){re.escape(k)}(?!\w)", lowered) for k in keywords):
            shared.add("keyword")
        if shared:
            hits.append(s["id"])
    if len(hits) > 1 and "power" in said and not said - {"power"}:
        return hits[:1]
    if not hits and not _FINE.search(text):  # wording we have no pattern for: compare with the label itself
        scored = [(len(_stems(text) & _stems(str(s.get("label", "")))), s["id"]) for s in symptoms if s.get("id")]
        best = max(scored, default=(0, ""))
        if best[0] >= 2 and [n for n, _ in scored].count(best[0]) == 1:
            hits = [best[1]]
    return hits[:3]


_KIND_WORDS = {
    "regulator": "regulator",
    "voltage regulator": "regulator",
    "main chip": "chip",
    "microcontroller": "chip",
    "processor": "chip",
    "crystal": "crystal",
}
_BURNT = re.compile(
    r"\b(?:smok\w*|burn\w*|scorch\w*|charred|melt\w*|crack\w*|popped|exploded|hot|fried"
    r"|blew|black)\b",
    re.I,
)
_REPLACED = re.compile(r"\b(?:new|replaced|swapped|changed|fine|good|ok|okay|brand)\b", re.I)


def named_parts(text: str, board_view: dict) -> dict[str, float]:
    """Parts the person named, with a gentle starting weight."""
    clean = fold(text).text
    refs = {p["ref"].upper(): p for p in board_view.get("parts") or [] if p.get("ref")}
    out: dict[str, float] = {}
    for clause in _CUT.split(clean):
        if not clause:
            continue
        here = []
        for m in re.finditer(
            r"(?<!\w)([A-Za-z]{1,3})[\s_.#-]?(\d{1,3})(?!\w)"
            r"|(?<!\w)[A-Z][A-Z0-9]{2,5}(?!\w)",
            clause,
        ):
            key = re.sub(r"[\s_.#-]", "", m[0]).upper()
            if key not in refs:
                continue
            if key in WORD_REFS:  # "USB" is usually the cable or the computer; "the USB socket" is the part
                near = clause[m.end() : m.end() + 14]
                if not re.match(r"\s+(?:socket|port|connector|jack|header|button|switch)\b", near, re.I):
                    continue
            here.append(refs[key]["ref"])
        for words, kind in _KIND_WORDS.items():
            owners = [p["ref"] for p in refs.values() if p.get("kind") == kind]
            if len(owners) == 1 and re.search(rf"\b{words}\b", clause, re.I):
                here.append(owners[0])
        for ref in here:
            weight = 2.0 if _BURNT.search(clause) else 0.7 if _REPLACED.search(clause) else 1.4
            out[ref] = max(out.get(ref, 0.0), weight) if weight > 1 else out.get(ref, weight)
    return out


def intake(text: str, board_view: dict) -> dict:
    symptoms = board_view.get("symptoms") or []
    found = match_symptoms(text, symptoms)
    weights = named_parts(text, board_view)
    return {
        "symptoms": found,
        "parts": list(weights),
        "weights": weights,
        "question": "" if found else ask_for_symptom(symptoms),
        "source": SOURCE,
        "blocked": [],
    }


def ask_for_symptom(symptoms: list[dict]) -> str:
    labels = [str(s["label"]) for s in symptoms if s.get("label")][:3]
    if not labels:
        return "What does the board do, or not do, when you plug it in?"
    labels = [x[0].lower() + x[1:] if not x[:2].isupper() else x for x in labels]
    quoted = [f"“{x}”" for x in labels]
    choice = quoted[0] if len(quoted) == 1 else ", ".join(quoted[:-1]) + " or " + quoted[-1]
    return f"Which is closest to what you see: {choice}?"


# ---- clues typed as a sentence

_OPEN = re.compile(
    r"\bo\.?l\.?(?![\w])|\bopen(?:\s+(?:line|loop|circuit))?\b|\bover\s?load\b|\binfinite\b"
    r"|\binfinity\b|\bno\s+(?:continuity|connection|beep)\b"
    r"|\b(?:doesn't|does\s+not|didn't|did\s+not|won't|not)\s+beep|\boff\s+the\s+scale\b"
    r"|\bout\s+of\s+range\b|\bover\s+range\b",
    re.I,
)
_ZERO = re.compile(r"\b(?:no\s+(?:voltage|volts|power|reading)|nothing|zero|nil|nada|dead)\b", re.I)
_BEEP = re.compile(r"\bbeep(?:s|ed|ing)?\b|\bhas\s+continuity\b|\bcontinuity\s+(?:is\s+)?(?:good|fine|ok)\b", re.I)
_FLIP = re.compile(r"\b(?:flip\w*|turned\s+(?:over|round|around)|other\s+way|upside\s+down|reversed?)\b", re.I)
_BARE = re.compile(r"(?<![\w.,])-?(?:\d+[.,]\d+|\.\d+|\d+)(?![\w]|[.,]\d)")
_TYPE_WORDS = {
    "voltage": re.compile(r"\b(?:volt\w*|voltage|powered)\b", re.I),
    "resistance": re.compile(r"\b(?:ohm\w*|resistance|across|resistor)\b", re.I),
    "continuity": re.compile(r"\b(?:continuity|beep\w*|through)\b", re.I),
    "diode": re.compile(r"\b(?:diode|forward|drops?)\b", re.I),
    "heat": re.compile(r"\b(?:hot\w*|warm\w*|heats?|dr(?:y|ies|ied)|first|alcohol|thermal)\b", re.I),
    "lift": re.compile(
        r"\b(?:lift\w*|unsolder\w*|desolder\w*|remov\w*|took|taken|without|off\s+the\s+board"
        r"|gone|still)\b",
        re.I,
    ),
}
_TYPES_FOR_UNIT = {"V": {"voltage", "diode"}, "Ω": {"resistance", "continuity"}}
_GLUE = set(
    "the a an on at of from to and is it i my reads read shows about around got get with across "
    "ohms voltage "
    "volts pin line rail net side low high data for clean check which part does board or anything".split()
)

_CHATTER = set(
    "open line infinite infinity meter says said now just only exactly nearly almost roughly "
    "approximately "
    "maybe think saw see have has this one here there yes okay reading value gave gives showing".split()
)


def _no(problem: str) -> dict:
    return {"ok": False, "problem": problem}


def parse_clue(text: str, case_view: dict, board_view: dict | None = None) -> dict:
    """Work out which test a sentence is about and what the meter said. Asks rather than guesses."""
    clean = fold(str(text or "")[:400]).text.strip()
    tests = [t for t in case_view.get("tests") or case_view.get("next") or [] if t.get("id")]
    if not clean:
        return _no("Type what the meter shows and where, like “0.2 V on the 3.3 V rail”.")
    if not tests:
        return _no("There are no readings left to take in this case.")
    facts = gather(case_view, board_view)
    labels = {n.get("name"): n.get("label", "") for n in (board_view or {}).get("nets") or []}
    places = _places(clean, tests, labels, facts)
    for v in check(clean, case_view, board_view).violations:
        if v["rule"] in ("unknown_part", "unknown_net") and canon(v["span"]) not in places["words"]:
            return _no(v["reason"])
    readings = _readings(clean, places)
    if len({(q.value, q.unit) for q in readings}) > 1:
        return _no("I see more than one number. Log one reading at a time.")

    if unit_is_volts(readings) and places["refs"] and not places["nets"] and not places["pins"]:
        places["nets"] |= _net_under(places["refs"], tests, board_view)

    masked = clean
    for q in readings:
        masked = masked[: q.start] + " " * (q.end - q.start) + masked[q.end :]
    is_open = bool(_OPEN.search(masked)) and not readings
    unit = readings[0].unit if readings else ""
    if unit and unit not in ("V", "Ω"):
        return _no("The tests here use volts or ohms. Which did your meter show?")

    ranked = sorted(
        ((_score(t, clean, masked, places, unit, is_open, facts, labels), -i, t) for i, t in enumerate(tests)),
        key=lambda x: (x[0], x[1]),
        reverse=True,
    )
    best = ranked[0]
    if best[0] < 3:
        done = [
            (
                _score(
                    c | {"id": c.get("test_id"), "points": []},
                    clean,
                    masked,
                    places,
                    unit,
                    is_open,
                    facts,
                    labels,
                ),
                c,
            )
            for c in case_view.get("clues") or []
        ]
        if done and max(d[0] for d in done) >= 4:
            old = max(done, key=lambda d: d[0])[1]
            return _no(f"You already logged that test: {old.get('label')}, {old.get('display')}. Undo it to change it.")
        first = (case_view.get("next") or tests)[0]
        said_place = bool(places["refs"] or places["nets"] or places["pins"])
        extra = set(re.findall(r"[a-z]{3,}", masked.lower())) - _GLUE - _CHATTER
        if not said_place and not extra and (readings or is_open) and _fits(first, unit, is_open):
            best = (3, 0, first)  # they gave only a number, so they mean the test on screen
        else:
            return _no("I cannot tell which test that is. Name the part or the rail, like “R1” or “the 3.3 V rail”.")
    else:
        rivals = [r for r in ranked if r[0] == best[0]]
        if len(rivals) > 1:
            suggested = [t.get("id") for t in case_view.get("next") or []]
            on_screen = [r for r in rivals if r[2]["id"] in suggested[:1]]
            if not on_screen:
                names = " or ".join(f"“{r[2].get('label')}”" for r in rivals[:2])
                return _no(f"That fits more than one test: {names}. Which one?")
            best = on_screen[0]
    return _value_for(best[2], clean, masked, readings, is_open, places)


def unit_is_volts(readings: list[Quantity]) -> bool:
    return bool(readings) and readings[0].unit == "V"


def _net_under(refs: set[str], tests: list[dict], board_view: dict | None) -> set[str]:
    """ "1.2 V on C2" means the rail C2 sits on, when there is only one it could be."""
    tested = {t["id"].partition(":")[2] for t in tests if t["id"].startswith("V:")}
    nets = {
        pad.get("net")
        for p in (board_view or {}).get("parts") or []
        if p.get("ref") in refs
        for pad in p.get("pads") or []
    }
    nets &= tested
    return nets if len(nets) == 1 else set()


def _places(clean: str, tests: list[dict], labels: dict, facts: Facts) -> dict:
    """Parts, nets and pins the person named, with the text each one covers."""
    refs, spans, words = set(), [], set()
    for m in re.finditer(
        r"(?<!\w)([A-Za-z]{1,3})[\s_#-]?(\d{1,3})(?!\w|[.,]\d)"
        r"|(?<!\w)[A-Za-z][A-Za-z0-9]{1,5}(?!\w)",
        clean,
    ):
        key = re.sub(r"[\s_#-]", "", m[0]).upper()
        if key in facts.refs and not (key in WORD_REFS and m[0] != facts.refs[key]):
            refs.add(facts.refs[key])
            spans.append(m.span())
    pins = {m[1] for m in re.finditer(r"\bpin\s*#?\s*(\d)\b", clean, re.I)}
    nets: set[str] = set()
    names = {p.get("net") for t in tests for p in t.get("points") or [] if p.get("net")} | {
        t["id"].partition(":")[2].removesuffix("@flip") for t in tests if t["id"][:2] in ("V:", "R:")
    }
    names = {n for n in names if n and n.upper() not in facts.refs and not re.search(r"\.\d$", n)} | set(labels)
    aliases: dict[str, set[str]] = {}
    for n in names:
        label = labels.get(n) or next((_label_of(t) for t in tests if t["id"].partition(":")[2] == n), "")
        for alias in net_names(n, label) | ({"VBUS", "VUSB", "USB5V"} if "from USB" in label else set()):
            aliases.setdefault(alias, set()).add(n)
    for m in re.finditer(
        r"(?<![\w.])[+/]?(?:\d+(?:[.,]\d+)?\s?V\d*A?|[A-Za-z][\w]*(?:_\w+)*[+-]?(?=\W|$))", clean, re.I
    ):
        word = m[0]
        hit = aliases.get(canon(word)) or aliases.get(canon(word.rstrip("+-")))
        if hit and len(canon(word)) > 1 and canon(word) not in ("GND", "USB", "IN", "OUT", "LED", "LOW"):
            if not re.search(r"\d\s?V", word, re.I) and word.lower() in ("in", "out", "pwr"):
                continue
            nets |= {n for n in hit if not re.search(r"^GND", canon(n))}
            spans.append(m.span())
            words.add(canon(word))
    return {"refs": refs, "nets": nets, "pins": pins, "spans": spans, "words": words}


def _label_of(test: dict) -> str:
    return re.sub(
        r"^(?:Voltage(?: on the|:)|Ohms (?:from the|to ground:))\s+|\s+to ground$"
        r"|, plug turned over$",
        "",
        str(test.get("label") or ""),
    )


_PLACE_BEFORE = re.compile(r"\b(?:on|at|across|from|the|to|of|between|my)\s+(?:the\s+)?$", re.I)
_IS = re.compile(
    r"\s*(?:is|was|reads?|shows?|gives?|measures?|measured|=|:|at|->)\s*(?:at\s+|about\s+"
    r"|only\s+|around\s+|just\s+)*",
    re.I,
)
_PLACE_AFTER = re.compile(
    r"^\s*(?:rail|line|pin|net|side|supply|output|bus|pad|from\s+usb"
    r"|for\s+the\s+analog)\b",
    re.I,
)


def _readings(clean: str, places: dict) -> list[Quantity]:
    """Numbers that are readings, not the name of a rail ("the 3.3 V rail") or a part value."""
    found = quantities(clean)
    keep = []
    for q in found:
        as_place = any(s < q.end and q.start < e for s, e in places["spans"])
        if q.glued and q.unit == "V":
            as_place = True
        named = as_place and (q.glued or _PLACE_AFTER.match(clean[q.end :]) or _PLACE_BEFORE.search(clean[: q.start]))
        if named and q.unit == "V":
            continue
        keep.append(q)
    if keep and any(s < keep[0].end and keep[0].start < e for s, e in places["spans"]):
        # "3.3 V reads 0.2 V" and "3.3V = 0.2": the first is the rail's name.
        after = _IS.match(clean[keep[0].end :])
        if after and (len(keep) > 1 or _BARE.match(clean[keep[0].end + after.end() :])):
            keep = keep[1:]
    return keep


def _fits(test: dict, unit: str, is_open: bool) -> bool:
    if test.get("input") == "choice":
        return False
    if is_open:
        return test.get("type") in ("resistance", "continuity", "diode")
    return not unit or test.get("type") in _TYPES_FOR_UNIT.get(unit, set())


def _score(test, clean, masked, places, unit, is_open, facts, labels) -> float:
    kind, label = test.get("type"), str(test.get("label") or "")
    if (unit or is_open) and not _fits(test, unit, is_open):
        return -9
    if kind == "visual":
        return _score_visual(test, clean)
    label_refs = {
        facts.refs[w.upper()]
        for w in re.findall(r"\b[A-Za-z]{1,5}\d{0,3}\b", label)
        if w.upper() in facts.refs and (re.search(r"\d", w) or w == facts.refs[w.upper()])
    }
    if kind == "heat":
        choices = {str(c.get("value")) for c in test.get("choices") or []}
        if not _TYPE_WORDS["heat"].search(clean):
            return -9
        return 5 if places["refs"] & choices or re.search(r"\b(?:none|nothing|no\s+part|neither)\b", clean, re.I) else 0
    score = 0.0
    points = test.get("points") or []
    target = test["id"].partition(":")[2].removesuffix("@flip") if test.get("id") else ""
    red = {target} if target in places["nets"] else set()
    red |= {p.get("net") for p in points if p.get("lead") == "red" and p.get("net")}
    if places["refs"]:
        if places["refs"] & label_refs:
            score += 5
        elif places["refs"] & {p.get("part") for p in points if p.get("lead") == "red"}:
            score += 3 if not label_refs and unit == "V" else 0.5
        elif not places["nets"]:
            score -= 4
    pins = set(re.findall(r"\bpin (\d)\b", label))
    if pins or places["pins"]:
        score += 2 if pins & places["pins"] else -4 if pins and places["pins"] else -1.5
    if places["nets"]:
        across = bool(label_refs) and not pins
        if places["nets"] & red and not across:
            score += 4 if target in places["nets"] else 2.5
        elif not places["refs"]:
            score -= 4
    if not places["refs"] and not places["nets"]:
        words = set(re.findall(r"[a-z][a-z0-9]+", _label_of(test).lower())) - _GLUE
        words |= set(re.findall(r"[a-z][a-z0-9]+", labels.get(target, "").lower())) - _GLUE
        score += 2.5 * min(len(words & set(re.findall(r"[a-z][a-z0-9]+", masked.lower()))), 2)
        if (
            kind == "voltage"
            and "regulator" in clean.lower()
            and "output" in clean.lower()
            and re.search(r"3\.?3", label)
        ):
            score += 3
    if score <= 0:
        return score
    for name, pattern in _TYPE_WORDS.items():
        if name == kind and pattern.search(masked):
            score += 1
    if kind in ("lift", "continuity", "diode") and not _TYPE_WORDS[kind].search(clean):
        score -= 3
    if kind == "resistance" and _TYPE_WORDS["diode"].search(re.sub(r"\bdrops\b", "", clean)) and not unit:
        score -= 1
    if kind == "voltage" and not unit and _TYPE_WORDS["lift"].search(clean):
        score -= 3
    flipped = "turned over" in label or str(test.get("id")).endswith("@flip")
    if flipped != bool(_FLIP.search(clean)):
        score -= 3 if flipped else 1.5
    return score


def _score_visual(test: dict, clean: str) -> float:
    asked = concepts(re.sub(r"^.*?\.\s+", "", str(test.get("label") or "")) + " . " + _statement(test))
    said = concepts(clean)
    if said & asked:
        return 4
    return 3 if _FINE.search(clean) and asked & _fine_about(clean) else -9


def _statement(test: dict) -> str:
    """Turn "Is the red power light D1 off?" into words the symptom patterns know."""
    label = str(test.get("label") or "").lower()
    out = []
    if "differently" in label or "plug over" in label:
        out.append("one way")
    if re.search(r"light.*\boff\b", label):
        out.append("blue light never" if "blue" in label else "no light")
    if "program" in label and "blue" not in label:
        out.append("program does not start")
    if "computer" in label:
        out.append("computer does not see it")
    if "warm" in label or "cut out" in label:
        out.append("gets hot")
    return " . ".join(out)


def _fine_about(clean: str) -> set[str]:
    low = clean.lower()
    out = set()
    if "blue" in low:
        out.add("blue")
    elif re.search(rf"\b{_LIGHT}\b", low):
        out.add("light")
    if "program" in low:
        out.add("program")
    if "computer" in low or "usb" in low:
        out.add("usb")
    return out


def _value_for(test: dict, clean: str, masked: str, readings: list[Quantity], is_open: bool, places: dict) -> dict:
    unit = test.get("unit") or ""

    def answer(value, display: str) -> dict:
        return {
            "ok": True,
            "test_id": test["id"],
            "value": value,
            "unit": unit,
            "label": test.get("label", ""),
            "display": display,
            "source": SOURCE,
        }

    if test.get("input") == "choice" or test.get("choices"):
        choice = _choice(test, clean, places)
        if choice is None:
            options = ", ".join(str(c.get("label")) for c in test.get("choices") or [])
            return _no(f"Which of these did you see: {options}?")
        return answer(choice["value"], str(choice["label"]))
    if is_open:
        return answer(None, show(None, unit))
    if readings:
        value = round(readings[0].value, 9)
        if unit == "V" and abs(value) > 30:
            return _no("That is far more than this board can carry. Check the unit and the meter's setting.")
        if unit == "Ω" and value < 0:
            return _no("Ohms cannot be negative. Check for leftover power on the board, then measure again.")
        return answer(value, show(value, unit))
    kind = test.get("type")
    if kind == "continuity" and _BEEP.search(masked):
        return _no("A beep is a good sign, but I need the number. How many ohms does the meter show?")
    spare = list(masked)
    for s, e in places["spans"]:
        spare[s:e] = " " * (e - s)
    rest = re.sub(r"\b(?:pin|pad)\s*#?\s*\d+", " ", "".join(spare), flags=re.I)
    bare = _BARE.findall(rest)
    if len(set(bare)) == 1:
        value = float(bare[0].replace(",", "."))
        if unit == "V" and abs(value) <= 30:
            return answer(value, show(value, unit))
        if unit == "Ω" and value == 0:
            return answer(0.0, show(0.0, unit))
        if unit == "Ω":
            return _no(f"Is that {bare[0]} ohms or {bare[0]} kΩ? Add the unit your meter shows.")
    if unit == "V" and kind == "voltage" and _ZERO.search(rest):
        return answer(0.0, show(0.0, unit))
    return _no(f"I found the test, {test.get('label')}, but no number. What does the meter show?")


def _choice(test: dict, clean: str, places: dict) -> dict | None:
    choices = {str(c.get("value")): c for c in test.get("choices") or []}
    kind, low = test.get("type"), clean.lower()
    if kind == "heat":
        named = [r for r in places["refs"] if r in choices]
        if len(named) == 1:
            return choices[named[0]]
        return choices.get("none") if not named and re.search(r"\b(?:none|nothing|no\s+part|neither)\b", low) else None
    if kind == "lift":
        if re.search(r"\b(?:still|remains|didn't\s+(?:go|change|help)|no\s+change|same)\b", low):
            return choices.get("still")
        if re.search(r"\b(?:gone|went\s+away|disappeared|no\s+(?:more\s+)?short|cleared|vanished)\b", low):
            return choices.get("gone")
    if kind == "visual" and {"yes", "no"} <= set(choices):
        if re.match(r"\s*(?:no|nope|nah)\b(?!\s+(?:light|led|power|blue|program))", low):
            return choices["no"]
        if re.match(r"\s*(?:yes|yep|yeah)\b", low) or concepts(clean):
            return choices["yes"]
        return choices["no"] if _FINE.search(clean) else None
    exact = [
        c for c in choices.values() if str(c.get("label", "")).lower() in low or str(c.get("value")).lower() == low
    ]
    return exact[0] if len(exact) == 1 else None


# ---- teaching

MAX_WORDS = 45


def _pick(key: str, *options: str) -> str:
    """The same case always gets the same sentence, but different tests get different ones."""
    return options[zlib.crc32(key.encode()) % len(options)]


def _percent(p: float) -> str:
    return f"{100 * p:.0f}%"


def job_sentence(ref: str, job: str) -> str:
    """ "The voltage regulator. It turns 5 V..." becomes "U1 is the voltage regulator. It turns 5 V..."."""
    job = (job or "").strip()
    if not job:
        return ""
    if ref.upper() in WORD_REFS and re.match(r"(?:The|A|An)\b", job):
        lead = f"On this board, {ref} is "
    else:
        lead = f"{ref} is " if re.match(r"(?:The|A|An)\b", job) else f"{ref} "
    whole = lead + job[0].lower() + job[1:].rstrip(".") + "."
    if len(whole.split()) > 17:
        whole = whole.split(". ")[0].rstrip(".") + "."
    return whole


def _lower(text: str) -> str:
    return text[:1].lower() + text[1:] if text[1:2].islower() or text[1:2] == " " else text


def _join(*sentences: str) -> str:
    """Sentences in order of importance; stop before the word limit."""
    out: list[str] = []
    for s in sentences:
        if s and len(" ".join([*out, s]).split()) <= MAX_WORDS:
            out.append(s)
    return " ".join(out)


def _names(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1] if items else ""


def _spoken(place: str) -> str:
    return place.replace(" V from USB", " V line from USB")


def _is_signal(label: str) -> bool:
    return not re.search(r"\d\s?V\b|\bpin \d", label)


def _next_text(case: dict) -> str:
    tests, suspects = case.get("next") or [], _suspects(case)
    verdict = case.get("verdict") or {}
    if verdict.get("state") == "solved":
        return _solved_text(case)
    if not tests:
        return _stuck_text(case)
    t = tests[0]
    label, kind, key = str(t.get("label") or ""), t.get("type"), str(t.get("id"))
    healthy = str(t.get("healthy") or "").rstrip(".")
    place = _spoken(_label_of(t))
    # Two outcomes that look different are the whole point of a test.
    outcomes, seen = [], {healthy}
    low, high = _low_edge(healthy)
    for p in t.get("predictions") or []:
        shown, about = str(p.get("display") or ""), str(p.get("label") or "")
        if shown and about and shown not in seen and not re.match(r"(?:healthy|normal|none)", about, re.I):
            seen.add(shown)
            value = next((q.value for q in quantities(fold(shown).text) if q.unit in ("V", "Ω")), None)
            normal = value is not None and (low is None or value >= low) and (high is None or value <= high)
            outcomes.append((normal and "OL" not in shown, about, shown))
    outcomes = [(about, shown) for _, about, shown in sorted(outcomes, key=lambda o: o[0])]
    if kind == "voltage":
        if "turned over" in label:
            opener = "A USB-C plug has two sides, and each side uses its own resistor to wake the charger."
        elif re.search(r"\bpin \d", label):
            opener = (
                f"{place.removeprefix('Voltage at ')} is the last stop for power. A good rail with a bad "
                f"pin means a broken joint."
            )
        elif _is_signal(label):
            opener = _pick(
                key,
                f"The {place} should rest at one steady level. A wrong level shows who is pulling on it.",
                f"Look at the {place}: a small resistor holds it in place, so its level tells on that resistor.",
            )
        else:
            opener = _pick(
                key,
                f"Follow the power. Reading the {place} shows whether it gets this far.",
                f"The {place} splits the board in two: trouble before this point, or trouble after it.",
                f"Start where the power should be. The {place} tells us which half to search.",
            )
    elif kind == "resistance" and "to ground" in label:
        opener = _pick(
            key,
            f"With no power, almost nothing should flow from the {place} to ground. Low ohms mean a hidden shortcut.",
            f"A short is a path that should not exist. Ohms from the {place} to ground will show one.",
        )
    elif kind == "resistance":
        opener = _pick(
            key,
            f"{label.split(' (')[0]} should match the value printed for it. Open or far off, and it stays a suspect.",
            f"Ask the part itself. {label.split(' (')[0]} should agree with its marking.",
        )
    elif kind == "continuity":
        opener = (
            f"{label.replace('Continuity through', 'Power must pass through')}. Close to 0 Ω means the "
            f"joint carries it."
        )
        opener = opener.replace("Close to 0 Ω", "Almost no resistance")
    elif kind == "diode":
        opener = (
            "A light only conducts one way, and it uses up a little voltage when it does. This test checks "
            "both facts at once."
        )
    elif kind == "heat":
        opener = (
            "Current through a shortcut makes heat. Several parts share this rail, and only the one "
            "leaking current warms up first."
        )
    elif kind == "lift":
        ref = (t.get("points") or [{}])[0].get("part") or "the part"
        return _join(
            f"Several parts sit side by side on this rail, so a meter cannot tell them apart. With "
            f"{ref} lifted, either "
            "the short goes away or it stays.",
            "Leave this for last; it takes the most work.",
        )
    elif kind == "visual":
        opener = "Your eyes are the cheapest tool. This answer costs nothing and can clear several suspects at once."
    else:
        opener = f"Next: {_lower(label)}."
    healthy = healthy.removesuffix(", or OL")
    range_text = (
        f"Healthy is {healthy}." if healthy and kind in ("voltage", "resistance", "diode", "continuity") else ""
    )
    if outcomes:
        about, shown = outcomes[0]
        split = f"If {_as_if(about)}, expect {shown}." if kind not in ("visual", "heat") else ""
        if split and len(outcomes) > 1:
            split = split[:-1] + f"; if {_as_if(outcomes[1][0])}, {outcomes[1][1]}."
        return _join(opener, range_text, split) if split else _join(opener, _who_is_in(suspects))
    return _join(opener, range_text, _who_is_in(suspects))


def _as_if(label: str) -> str:
    return label.rstrip(".").split(" (")[0].replace(" straight through", " through")


def _suspects(case: dict) -> list[dict]:
    return [s for s in case.get("suspects") or [] if s.get("part")]


def _who_is_in(suspects: list[dict]) -> str:
    top = [s["part"] for s in suspects if s.get("word") != "cleared"][:2]
    if len(top) == 2:
        return f"{top[0]} and {top[1]} lead the suspects for now."
    return f"{top[0]} is the main suspect for now." if top else ""


def _low_edge(healthy: str) -> tuple[float | None, float | None]:
    found = [q.value for q in quantities(fold(healthy).text) if q.unit in ("V", "Ω")]
    if not found:
        return None, None
    if len(found) > 1:
        return found[0], found[1]
    return (
        (None, found[0]) if re.search(r"\b(?:under|below|less than|up to|at most)\b|<|≤", healthy) else (found[0], None)
    )


def _what_it_means(clue: dict) -> str:
    kind, value, label = clue.get("type"), clue.get("value"), str(clue.get("label") or "")
    healthy = str(clue.get("healthy") or "")
    key = str(clue.get("test_id"))
    low, high = _low_edge(healthy)
    if clue.get("ok"):
        return {
            "voltage": _pick(
                key,
                "The right voltage gets here, so everything that feeds this point is doing its job.",
                "Power arrives as it should, so the trouble is further along.",
            )
            if not _is_signal(label)
            else "This line rests where it should, so the parts that hold it are doing their job.",
            "resistance": "No hidden shortcut here, so nothing is draining this rail to ground."
            if "to ground" in label
            else "The part measures what it is marked, so it slides down the list.",
            "continuity": "The joint carries current, so the contact is good.",
            "diode": "It conducts one way with the right drop, as a light should.",
            "heat": "No part is burning off extra current, so a short on this rail is less likely.",
            "lift": "With that part off there is no short. If there was one before, that part carried it.",
            "visual": "What you see is normal, so the faults that would show here lose ground.",
        }.get(kind, "That is healthy, so suspicion moves elsewhere.")
    if kind == "voltage" and isinstance(value, int | float):
        if low is not None and value < low:
            if _is_signal(label):
                return "This line should be held high. Either its pull-up is missing or something drags it down."
            if value < 0.1 * low:
                return "Almost nothing gets here: power stops before this point, or a short swallows it."
            return "Some power gets here, but not enough. Something sags or leaks."
        if low is not None and low < 0.05:
            return "This line should rest near ground, yet something pushes it up."
        return "Too much voltage gets here, so whatever should bring it down is letting it past."
    if kind in ("resistance", "continuity"):
        if value is None:
            return "Open line: no path at all where there should be one."
        if isinstance(value, int | float):
            if low is not None and value < low:
                return (
                    "Current has an easy way to ground here, and that is what a short looks like."
                    if "to ground" in label
                    else "Too few ohms: the current finds a way around or through it."
                )
            if high is not None and value > high:
                return "Too many ohms: the path is weak or not the value it should be."
    if kind == "diode":
        return "No path: the light cannot conduct." if value is None else "The drop is not what this light should show."
    return {
        "heat": "Heat shows where the current goes, and a short takes the most.",
        "lift": "The short stayed after the part came off, so look at its neighbours.",
        "visual": "That is a real symptom, and only some suspects can cause it.",
    }.get(kind, "That is outside the healthy range.")


def _clue_text(case: dict) -> str:
    clues = case.get("clues") or []
    if not clues:
        return _next_text(case)
    c = clues[-1]
    if (case.get("verdict") or {}).get("state") == "solved":
        return _solved_text(case)
    display = str(c.get("display") or "")
    healthy = str(c.get("healthy") or "").removesuffix(", or OL")
    if c.get("type") in ("voltage", "resistance", "continuity", "diode"):
        shown = "Open line" if c.get("value") is None else display
        where = (
            (f"{shown} is healthy; the range is {healthy}.") if c.get("ok") else f"{shown}, where healthy is {healthy}."
        )
        meaning = _what_it_means(c)
        if shown == "Open line":
            where, meaning = "", meaning if c.get("ok") else meaning + f" Healthy is {healthy}."
    else:
        where, meaning = "", _what_it_means(c)
    moves = biggest_moves(c)
    shift = why = ""
    if moves and abs(moves[0]["after"] - moves[0]["before"]) >= 0.02:
        m = moves[0]
        who = m.get("part")
        rises = m["after"] > m["before"]
        a, b = _percent(m["before"]), _percent(m["after"])
        b = "almost 0%" if b == "0%" else b
        if who:
            far = abs(m["after"] - m["before"]) >= 0.2
            up = ("jumps", "leaps", "shoots up") if far else ("climbs", "moves up", "edges up")
            down = ("drops", "falls", "sinks") if far else ("slips", "eases", "edges down")
            verb = _pick(str(c.get("id")) + who, *(up if rises else down))
            shift = f"{who} {verb} from {a} to {b}."
            why = job_sentence(who, next((s.get("job", "") for s in _suspects(case) if s["part"] == who), ""))
        else:
            shift = f"Something not on our list {'rises' if rises else 'falls'} from {a} to {b}."
            why = "When no suspect explains a reading, an honest list says so." if rises else ""
    elif moves:
        shift = "It barely moves the suspects, because most of them would give the same reading."
    return _join(where, meaning, shift, why)


def _told(clue: dict) -> str:
    """A clue the way a person would say it: "0.13 V on the 3.3 V rail"."""
    label, shown = str(clue.get("label") or ""), str(clue.get("display") or "")
    shown = "an open line" if shown.startswith("OL") else shown
    place = _spoken(_label_of(clue))
    for pattern, words in (
        (r"^Voltage at (.+)$", "{shown} at {0}"),
        (r"^Voltage", "{shown} on the {place}"),
        (r"^Ohms across (\S+)", "{shown} across {0}"),
        (r"^Ohms", "{shown} from the {place} to ground"),
        (r"^Diode check on (\S+)", "{shown} in the diode check on {0}"),
        (r"^Continuity through (\S+)", "{shown} through {0}"),
        (r"^Lift (\S+)", "what happened when {0} came off"),
        (r"warms? up first", "{shown} warming up first"),
    ):
        m = re.search(pattern, label)
        if m:
            return words.format(*m.groups(), shown=shown, place=place)
    return "what you saw with your own eyes"


def _solved_text(case: dict) -> str:
    verdict = case["verdict"]
    part = verdict["part"]
    suspect = next((s for s in _suspects(case) if s["part"] == part), {})
    evidence = [e for e in suspect.get("evidence") or [] if (e.get("bits") or 0) > 0]
    evidence.sort(key=lambda e: -e["bits"])
    label = str(verdict.get("label") or f"{part} is at fault").rstrip(".")
    head = f"The evidence agrees: {label}."
    proof = ""
    if evidence:
        e = evidence[0]
        proof = f"The strongest clue was {_told(e)}."
    cleared = [s["part"] for s in _suspects(case) if s.get("word") == "cleared"][:2]
    out = f"It also cleared {_names(cleared)}." if cleared and evidence else ""
    return _join(head, proof, out, "Check it yourself before you confirm.", job_sentence(part, suspect.get("job", "")))


def _stuck_text(case: dict) -> str:
    left = [r for r in (case.get("verdict") or {}).get("remaining") or [] if r][:3]
    if (case.get("verdict") or {}).get("state") == "open" and case.get("tests") and len(left) > 1:
        return (
            f"This one is still open. {_names(left)} {'both' if len(left) == 2 else 'all'} fit what we have read, "
            "so take the test that would split them."
        )
    if not left:
        return (
            "The readings do not point at any part on our list. "
            "The cause may be something we do not cover, and it is honest to stop there."
        )
    if len(left) == 1:
        return (
            f"{left[0]} is the only suspect left, but the readings are not strong enough to name it. "
            "A guess here could cost a good part."
        )
    return (
        f"The readings cannot separate {_names(left)}. They would all look the same to a meter here. "
        "Say so instead of guessing: a wrong guess costs a good part."
    )


def _lesson_text(case: dict) -> str:
    outcome = (case.get("outcome") or {}) if case.get("closed_at") else {}
    truth = outcome.get("truth") or {}
    if truth.get("label") or truth.get("part"):
        label = str(truth.get("label") or truth.get("part")).rstrip(".")
        head = f"You had it: {label}." if outcome.get("correct") else f"The real fault: {label}."
        bad = [c for c in case.get("clues") or [] if c.get("ok") is False]
        if bad:
            c = bad[0]
            tell = f"The first odd reading was {_told(c)}."
        else:
            tell = "Every reading looked healthy, so only a test nearer the part would have caught it."
        habit = {
            "short": "Remember: a low rail can mean no supply or a short. Ohms tell them apart.",
            "open": "Remember: when power stops, measure both sides of each part it should pass through.",
            "dead": "Remember: good voltage in and none out points at the part between.",
            "wrong": "Remember: a part can be healthy and still be the wrong value. Read the marking.",
            "through": "Remember: too much voltage is a clue as well, not only too little.",
            "stuck": "Remember: check the buttons before you suspect the chip.",
        }.get(
            str(truth.get("mode") or "").split("_")[0],
            "Remember: one test that splits the suspects beats three that agree.",
        )
        return _join(head, tell, habit)
    if (case.get("verdict") or {}).get("state") == "solved":
        return _solved_text(case)
    return _stuck_text(case)


def coach(case_view: dict, moment: str) -> str:
    make = {"next": _next_text, "clue": _clue_text, "lesson": _lesson_text}.get(moment, _next_text)
    return make(case_view)


PLAIN = {
    "next": "Take the test marked on the board. Compare your reading with the healthy range, then see which "
    "suspects move.",
    "clue": "Your reading is in the notes. See which suspects moved, and ask what each one does in the circuit.",
    "lesson": "Look back at the clue that moved the suspects most. That is the test to reach for first next time.",
}
