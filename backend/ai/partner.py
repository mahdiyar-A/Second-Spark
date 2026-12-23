"""The people around the bench: the owner you can question, the coach who tests your theory, and the case desk.

The engine and the simulated bench decide every fact. A model only chooses words or matches a sentence to a fixed
list, code checks what it wrote, and a written line is always ready. Nothing here raises, and nothing here is ever
handed the hidden fault.
"""

from __future__ import annotations

import json
import logging
import random
import re
import zlib
from collections.abc import Callable
from functools import wraps

import numpy as np

from backend.engine.hypotheses import OHM_SIGMA, Predictions, scale_ohms
from backend.engine.model import OL, Test, Value
from backend.engine.planner import expected_gain, plan, say
from backend.engine.update import Case, by_part, posterior

from . import offline, prompts
from .coach import get_router
from .router import Router
from .text import fold, quantities
from .verifier import check

log = logging.getLogger(__name__)
SOURCE = offline.SOURCE
MAX_TEXT = 300
Check = Callable[[str], list[str]]


def _never_raise(fallback: Callable[[], dict | None]):
    def wrap(f):
        @wraps(f)
        def safe(*args, **kwargs):
            try:
                return f(*args, **kwargs)
            except Exception:
                log.exception("partner.%s failed", f.__name__)
                return fallback()

        return safe

    return wrap


# ---- shared tools


def _clean(text: object) -> tuple[str, bool]:
    """The player's words without look-alike letters or orders to the AI, and whether there were any orders."""
    return offline.without_orders(" ".join(fold(str(text or "")[:MAX_TEXT]).text.split()))


def _pick(key: str, options: tuple[str, ...]) -> str:
    return options[zlib.crc32(key.encode()) % len(options)]


def _lower(text: str) -> str:
    return text[:1].lower() + text[1:] if text[1:2].islower() or text[1:2] == " " else text


def _to_do(label: str) -> str:
    """A test's label inside a sentence. Some labels are questions."""
    return f" with this question: {label}" if label.endswith("?") else f": {_lower(label)}."


def _speak(
    router: Router, messages: list[dict], checks: Check, purpose: str, case_id: str | None, until: float,
    max_words: int = 50,
) -> tuple[str | None, str, list[dict]]:
    """A model's sentence that passed every check within two tries, or None, plus what was blocked."""
    blocked: list[dict] = []
    for _ in range(2):
        reply = router.ask(messages, ("text",), case_id=case_id, purpose=purpose, until=until)
        if reply is None:
            break
        text = reply.data.get("text")
        text = " ".join(text.split()) if isinstance(text, str) else ""
        reasons = checks(text) if text else ["The AI sent nothing to read."]
        if not reasons and len(text.split()) > max_words:
            reasons = ["That was too long."]
        if not reasons:
            return text, reply.source, blocked
        blocked.append({"text": text[:600], "reasons": reasons[:4]})
        messages = prompts.retry(messages, text[:600], reasons[:4])
    return None, SOURCE, blocked


_DIGITS = re.compile(r"\d+(?:[.,]\d+)?")


def _new_numbers(text: str, facts: object) -> list[str]:
    """Bare numbers that are nowhere in the facts. The checker itself looks after numbers with a unit."""
    known = {float(n.replace(",", ".")) for n in _DIGITS.findall(json.dumps(facts, ensure_ascii=False))}
    odd = [n for n in _DIGITS.findall(text) if float(n.replace(",", ".")) not in known]
    return [f"The number {odd[0]} is not in the facts."] if odd else []


# ---- 1. the owner of the board

MOODS = (
    "You are cheerful and chatty.",
    "You are worried, because you need it tomorrow.",
    "You are a bit grumpy, but you mean well.",
    "You are calm and a little absent-minded.",
)

_TOPICS: dict[str, re.Pattern] = {
    name: re.compile(pattern, re.I)
    for name, pattern in {
        "one_way": r"\b(?:flip\w*|other\s+way|(?:one|either|which)\s+way|both\s+ways|upside[\s-]+down|revers\w+"
        r"|turn(?:ed|ing)?\s+(?:the\s+\w+\s+|it\s+)?(?:over|around|round)|orientation)\b",
        "hot": r"\b(?:hot|warm\w*|heat\w*|overheat\w*|burn\w*|burnt|smell\w*|smok\w*|cuts?\s+(?:out|off)"
        r"|cutting\s+(?:out|off)|shuts?\s+(?:off|down)|clicks?\s+off|too\s+much\s+power|cool|cold)\b",
        "blue": r"\bblue\b|\bblink\w*",
        "sensor": r"\b(?:sensors?|i2c|display|screen|oled|thermometer)\b",
        "usb": r"\b(?:computer|laptop|pc|mac|windows|usb\s+device|com\s+port|recogni[sz]\w*|detect\w*"
        r"|show(?:s|ing)?\s+up)\b",
        "program": r"\b(?:programs?|programme|firmware|code|sketch|software|app|script|boots?|booting)\b"
        r"|\b(?:does|do|will|is)\s+it\s+(?:run|start|boot|running|starting)\b",
        "module": r"\b(?:modules?|gadgets?|add-?ons?|accessor(?:y|ies)|headers?|side\s+pins|three\s+pins"
        r"|(?:what|anything|something|thing)\s+(?:you|that\s+you)\s+(?:plug|connect|hang)\w*)\b",
        "light": r"\b(?:lights?|lamp|leds?|glow\w*|lit|indicator)\b",
        "power": r"\b(?:power(?:s|ed)?(?:\s+(?:on|up))?|turns?\s+on|switch(?:es)?\s+on|come\s+on|dead|alive"
        r"|anything\s+happen\w*|does\s+(?:it|anything)\s+work)\b",
    }.items()
}
_NAMES_FOR = {"one_way": "the plug", "hot": "heat", "usb": "the computer"}
_SIDE_NOTE = re.compile(r"\b(?:when(?:ever)?|if|while|after|once|as\s+soon\s+as)\b[^,;?.!]*(?:[,;?.!]|$)", re.I)

# What the owner says. Yes means the symptom is there.
_LINES: dict[str, dict[bool, tuple[str, ...]]] = {
    "light": {
        True: (
            "No. The little light stays dark, whatever I do.",
            "The red light used to greet me. Now the light is off, all the time.",
            "Not a glimmer. The light never comes on.",
        ),
        False: (
            "Oh yes, the red light comes on like it always did.",
            "Yes, the light is on. That still cheers me up.",
            "The light works. It comes on as soon as I plug it in.",
        ),
    },
    "blue": {
        True: (
            "The blue light? It never blinks. I sat and waited for it.",
            "No, the blue light stays off. I miss it, to be honest.",
            "I keep staring at it, but the blue light never comes on.",
        ),
        False: (
            "Yes, the blue light works. It blinks away happily.",
            "The blue light is on and blinking, same as ever.",
            "Oh, the blue light blinks fine. My cat watches it.",
        ),
    },
    "program": {
        True: (
            "No, my program does not start. It just sits there.",
            "The program never runs any more. I tried it again this morning.",
            "I wait and wait, but the program won't start.",
        ),
        False: (
            "Yes, my program runs fine as far as I can tell.",
            "The program starts, same as it always did.",
            "Oh, the program works. It does its thing.",
        ),
    },
    "usb": {
        True: (
            "I plug it in and my computer doesn't notice it at all.",
            "No, the computer never sees it. Not even that little sound.",
            "My laptop acts as if nothing is there. The computer doesn't see it.",
        ),
        False: (
            "Yes, my computer sees it straight away.",
            "The computer finds it, and I get that little sound.",
            "My laptop sees it right away, like it always did.",
        ),
    },
    "sensor": {
        True: (
            "My sensor doesn't answer any more. I wiggled it and everything.",
            "No, the sensor is not found. It worked last week.",
            "The sensor has gone silent on me. The sensor doesn't work.",
        ),
        False: (
            "Yes, the sensor works. It answers like it always did.",
            "The sensor is fine as far as I can see.",
            "Oh, the sensor still works. I looked this morning.",
        ),
    },
    "module": {
        True: (
            "Whatever I plug into those pins gets no power. The module just sits there.",
            "No, the module gets no power. I tried two of them.",
            "The little module I hang on there stays dead. The module gets no power.",
        ),
        False: (
            "Yes, the module I plug in there works fine.",
            "My little module gets power and works, same as ever.",
            "The module on those pins works like it always did.",
        ),
    },
    "one_way": {
        True: (
            "Funny you ask. It only works with the plug one way up.",
            "Yes! If I turn the plug over it behaves differently. Only one way up works.",
            "It is picky. It only works one way round, and I have to flip the plug.",
        ),
        False: (
            "I tried turning the plug over. It makes no difference.",
            "It is the same either way up. I checked.",
            "I can flip the plug all I want, it stays the same.",
        ),
    },
    "hot": {
        True: (
            "Yes, it gets really warm. I pulled the plug when I noticed.",
            "It does get hot, and that made me a bit nervous.",
            "Now that you say it, yes. It gets warm quite quickly.",
        ),
        False: (
            "No, it never gets warm. I had it on my desk for a while.",
            "No, it stays cool. I had my hand near it.",
            "No smell and no heat. It stays cold.",
        ),
    },
}
_LINES["other"] = {
    True: ("Yes, I am afraid so. That is just what I see.", "Yes, it does exactly that."),
    False: ("No, I have not noticed anything like that.", "No, not that I have seen."),
}  # fmt: skip
_ASIDES = (
    "You are asking the wrong person. I just use the thing.",
    "Ha, I couldn't tell you. My nephew is the clever one in the family.",
    "I really don't know. I came to you so that I would not have to think about it.",
    "Hm, no idea. Ask me what it does or doesn't do, that I can tell you.",
)
_MISSING = (
    "I don't think mine has anything like that.",
    "Not on mine, as far as I know.",
    "Mine doesn't do that sort of thing, I believe.",
)
_BLAME_LINES = (
    "If I knew that, I would not need a detective! I can only tell you what I see.",
    "All those tiny bits look the same to me. You tell me!",
    "That is your job, isn't it? Ask me what it does, not why it does it.",
)
_AGAIN = ("Like I said: {0}", "Well, as I told you: {0}", "The same as before: {0}")

_BLAME = re.compile(
    r"\b(?:which|what|who)\b.{0,30}\b(?:parts?|components?|chips?|culprit|broken|broke|faulty|fault|cause[sd]?|fix"
    r"|replace)\b|\b(?:answer|culprit|root\s+cause|verdict|solution)\b|\bwhy\s+(?:is|does|did|has|doesn't|won't)\b"
    r"|\bis\s+(?:it|the\s+fault)\s+(?:in\s+)?the\s+\w+\b.{0,20}\b(?:broken|dead|faulty|shorted)\b",
    re.I,
)
_TECHNICAL = re.compile(
    r"\b(?:regulators?|capacitors?|caps?|resistors?|resistance|transistors?|diodes?|chips?|crystals?|ferrites?|fuses?"
    r"|components?|parts?|volts?|voltages?|ohms?|amps?|current|circuits?|short(?:s|ed|ing)?|solder\w*|joints?|rails?"
    r"|grounds?|multimeter|meter|microcontroller|processor|switch(?:es)?|connectors?|sockets?|faults?|faulty|pins?\s+\d"
    r"|broken\s+(?:chip|part|button)|button)\b|\d|Ω|%",
    re.I,
)
_STORY = re.compile(
    r"\b(?:drop(?:ped|s)?|fell|fall|spill\w*|water|wet|coffee|tea|juice|rain|lightning|storm|kicked|stepped|hammer"
    r"|crack\w*|because|caused?|since\s+(?:i|my|the)|my\s+(?:dog|cat|kid|son|daughter)\s+(?:chewed|bit|ate))\b",
    re.I,
)
_GENERIC = re.compile(
    r"\bwhat(?:'s|\s+is|\s+was|\s+seems|\s+exactly|\s+does|\s+did)?\b.{0,25}\b(?:wrong|problem|happen\w*|matter|trouble"
    r"|do|see|notice\w*)\b|\bwhat\s+(?:happened|brings\s+you)|\btell\s+me\s+(?:about|what|more)\b|\bdescribe\b",
    re.I,
)
_NOT = re.compile(
    r"\b(?:no|not|never|nothing|without|isn't|doesn't|won't|hardly|barely|dark|dead|gone|stopped)\b|n't\b", re.I
)
_WORKS = re.compile(
    r"\b(?:works?|working|runs?|starts?|comes?\s+on|is\s+on|lit|glows?|blinks?|blinking|sees|finds|notices|shows\s+up"
    r"|answers|fine|normal\w*|gets\s+power|same\s+as\s+ever|as\s+(?:it\s+)?always|okay|ok)\b",
    re.I,
)
_NOT_HOT = re.compile(
    r"\b(?:no|not|never|nothing|without|isn't|doesn't|didn't|hasn't|wasn't)\b[^.;!?]{0,30}?"
    r"\b(?:hot|warm|heat|smells?|smoke|burning)\b(?:\s+(?:and|or)\s+(?:no\s+)?(?:hot|warm|heat|smells?|smoke))?"
    r"|\b(?:stays?|stayed|is|feels?)\s+(?:\w+\s+)?(?:cool|cold)\b",
    re.I,
)
_IS_HOT = re.compile(
    r"\b(?:hot|warm|heats?\s+up|heat|smoke|smoking|burning|smells?|cuts?\s+(?:out|off)|clicks?\s+off)\b", re.I
)
_NO_FLIP = re.compile(
    r"\b(?:either\s+way|both\s+ways|no\s+difference|(?:is|stays?|does)\s+(?:exactly\s+)?the\s+same|same\s+thing"
    r"|doesn't\s+(?:matter|change|help)|does\s+not\s+(?:matter|change|help)|any\s+way)\b",
    re.I,
)
_YES_FLIP = re.compile(
    r"\b(?:only|differ\w*|one\s+way|picky|but\s+not\s+the\s+other|one\s+side|if\s+i\s+(?:flip|turn))\b", re.I
)


def _topic_of(symptom: dict) -> str:
    """Which everyday topic a symptom is about, or "" when this module has no words for it."""
    found = offline._symptom_concepts(symptom) & set(_LINES)
    order_ = ("one_way", "blue", "sensor", "usb", "program", "module", "light", "hot")
    return next((t for t in order_ if t in found), "")


def claim(text: str, topic: str) -> bool | None:
    """What a sentence says about a topic: the trouble is there, it is not, or it does not say."""
    text = fold(text).text
    if topic == "hot":
        left = _NOT_HOT.sub(" ", text)
        return True if _IS_HOT.search(left) else False if left != text else None
    if topic == "one_way":
        if _NO_FLIP.search(text):
            return None if re.search(r"\bonly\b", text, re.I) else False
        return True if _YES_FLIP.search(text) and _TOPICS["one_way"].search(text) else None
    if topic == "light":
        text = re.sub(r"\bblue\s+(?:\w+\s+)?lights?\b", " ", text, flags=re.I)
    if topic in offline.concepts(text):
        return True
    said = _TOPICS[topic].search(text) if topic in _TOPICS else None
    return False if said and _WORKS.search(text) and not _NOT.search(text) else None


def _plain_owner(text: str, board: dict) -> list[str]:
    """The owner knows nothing technical, so anything technical is either a leak or an invention."""
    clean = fold(text).text
    reasons = []
    refs = {str(p.get("ref", "")).upper() for p in board.get("parts") or []}
    words = set(re.findall(r"[A-Za-z]+\d+", clean.upper())) | {w for w in re.findall(r"\b[A-Z][A-Z0-9]+\b", clean)}
    if _TECHNICAL.search(clean) or quantities(clean) or words & (refs - {"USB"}):
        reasons.append("The owner cannot know parts, numbers or causes.")
    if _STORY.search(clean):
        reasons.append("The owner may not invent how it broke.")
    if not reasons:
        reasons = check(text, None, board).reasons
    return reasons


def _other_claims(text: str, board: dict, allowed: set[str]) -> list[str]:
    topics = {_topic_of(s) for s in board.get("symptoms") or []} - allowed - {""}
    if any(claim(text, t) is not None for t in topics):
        return ["The owner spoke about something that was not asked."]
    return []


def _asked_about(text: str, symptoms: list[dict]) -> tuple[list[str], bool]:
    """Ids of the symptoms a question is about, in order, and whether it is about something this board lacks."""
    by_topic = {t: s["id"] for s in reversed(symptoms) if (t := _topic_of(s))}
    if "sensor" not in by_topic and "module" in by_topic:
        by_topic["sensor"] = by_topic["module"]
    on = by_topic.get("light") or by_topic.get("module")
    if on:
        by_topic["power"] = on
    if _TOPICS["one_way"].search(text):  # "does it work if you turn the plug over" is about the plug
        return ([by_topic["one_way"]], False) if "one_way" in by_topic else ([], True)
    for version in (_SIDE_NOTE.sub(" ", text), text):  # "when you plug it in" is rarely the question itself
        spots = {t: m.start() for t, p in _TOPICS.items() if (m := p.search(version))}
        if "blue" in spots:
            spots.pop("light", None)
        if len(spots) > 1:
            spots.pop("power", None)
        found = [t for t in sorted(spots, key=spots.get) if t in by_topic]
        if found:
            return list(dict.fromkeys(by_topic[t] for t in found)), False
        if spots:
            return [], True
    lowered = text.lower()
    return [s["id"] for s in symptoms if len(str(s["label"])) > 3 and str(s["label"]).lower() in lowered][:1], False


@_never_raise(lambda: {"text": _ASIDES[0], "source": SOURCE, "symptom": None, "blocked": []})
def interview(question: str, view: dict, board: dict, seen: dict[str, bool], case_id: str | None = None) -> dict:
    """The owner answers one question. `seen` says, for each symptom, whether the simulated bench shows it."""
    def result(text: str, source: str = SOURCE, symptom: str | None = None, blocked: list | None = None) -> dict:
        return {"text": text, "source": source, "symptom": symptom, "blocked": blocked or []}

    if offline.refuses(str(question or "")[:MAX_TEXT]):
        return result(offline.MAINS_NOTICE)
    asked, had_orders = _clean(question)
    key = f"{view.get('number')}/{asked.lower()}/{len(view.get('clues') or [])}"
    mood = _pick(str(view.get("number")), MOODS)
    symptoms = [s for s in board.get("symptoms") or [] if s.get("id") in seen]
    ids, elsewhere = _asked_about(asked, symptoms)
    everyday = any(p.search(asked) for t, p in _TOPICS.items() if t != "power")
    technical = bool(_BLAME.search(asked) or _TECHNICAL.search(asked) and not everyday)
    if re.search(r"\b[A-Za-z]{1,3}\d{1,3}\b", re.sub(r"\bi2c\b", " ", asked, flags=re.I)):
        technical, ids = True, []  # "is U1 dead?" is not a question for them
    if not asked or had_orders and not ids:
        return result(_pick(key, _BLAME_LINES))
    if technical and (not ids or re.search(r"\b(?:which|what)\b.{0,20}\b(?:part|component|chip)s?\b", asked, re.I)):
        return result(_pick(key, _BLAME_LINES))
    reported = [s["id"] for s in view.get("symptoms") or []]
    complaint = str(view.get("complaint") or "")[:300]
    router = get_router()
    ask_model = router.available and not had_orders
    until = router.new_deadline()
    blocked: list[dict] = []
    if not ids and _GENERIC.search(asked) and not re.search(r"\belse\b", asked, re.I):
        if complaint:
            return result(_pick(key, _AGAIN).format(complaint), symptom=reported[0] if reported else None)
    if len(ids) != 1 and not elsewhere and ask_model and symptoms:
        reply = router.ask(prompts.match_question(asked, symptoms), ("symptom",), case_id, "interview match", until)
        chosen = reply.data.get("symptom") if reply else None
        if chosen in seen and (not ids or chosen in ids):
            ids = [chosen]
    if not ids and elsewhere:
        return result(_pick(key, _MISSING), blocked=blocked)
    if not ids:
        if ask_model:
            topics = {_topic_of(s) for s in symptoms} - {""}

            def dodge(text: str) -> list[str]:
                told = [t for t in topics if _TOPICS[t].search(fold(text).text)]
                return _plain_owner(text, board) or (["The owner may not give hints here."] if told else [])

            text, source, blocked = _speak(router, prompts.owner_aside(asked, mood), dodge, "aside", case_id, until, 40)
            if text:
                return result(text, source, None, blocked)
        return result(_pick(key, _ASIDES), blocked=blocked)

    symptom = next(s for s in symptoms if s["id"] == ids[0])
    happens, topic = bool(seen[symptom["id"]]), _topic_of(symptom)
    if ask_model and topic:

        def honest(text: str) -> list[str]:
            reasons = _plain_owner(text, board)
            if claim(text, topic) is not happens:
                reasons = [*reasons, f"Say clearly that this {'happens' if happens else 'does not happen'}."]
            return reasons or _other_claims(text, board, {topic})

        messages = prompts.owner(asked, complaint, symptom["label"], happens, mood)
        text, source, blocked = _speak(router, messages, honest, "interview", case_id, until, 40)
        if text:
            return result(text, source, symptom["id"], blocked)
    return result(_pick(key, _LINES[topic or "other"][happens]), symptom=symptom["id"], blocked=blocked)


# ---- 2. a theory in the player's own words

_MODE_WORDS = {
    "short": r"\bshort(?:s|ed|ing)?\b|\bleak\w*|\bshortcut\b",
    "through": r"\bthrough\b|\btoo\s+(?:much|high)\b|\bfull\s+(?:input|5|five|voltage)\b",
    "wrong": r"\bwrong\b|\bvalue\b|\bincorrect\b|\bmix(?:ed)?[\s-]?up\b|\bnot\s+the\s+right\b",
    "stuck": r"\bstuck\b|\bjam\w*|\bpressed\b|\bheld\s+down\b",
    "open": r"\bopen\b|\bcracked\b|\bloose\b|\bjoint\b|\bmissing\b|\bdisconnect\w*|\bsnapped\b|\bcold\s+solder\b"
    r"|\bbad\s+(?:joint|solder|connection)\b|\bno\s+(?:contact|connection)\b",
    "dead": r"\bdead\b|\bno\s+output\b|\b(?:gives|puts\s+out|outputs)\s+nothing\b|\bdied\b|\bblown\b|\bburn(?:t|ed)\b",
}
_MODE_WORDS = {k: re.compile(v, re.I) for k, v in _MODE_WORDS.items()}
_KIND_WORDS = (
    ("regulator", r"\b(?:voltage\s+)?regulator\b|\bldo\b"),
    ("chip", r"\bmain\s+chip\b|\bmicro\w*|\bprocessor\b|\bmcu\b|\bcpu\b|\bbrain\b|\bthe\s+chip\b"),
    ("crystal", r"\bcrystal\b|\boscillator\b"),
    ("ferrite", r"\bferrite\b|\bbead\b"),
    ("led", r"\bleds?\b|\blights?\b|\blamp\b"),
    ("switch", r"\bswitch\b|\bbutton\b"),
    ("connector", r"\bsocket\b|\bconnector\b|\bheaders?\b|\bplug\b|\busb\s+port\b|\bport\b"),
    ("capacitor", r"\bcapacitors?\b|\bcaps?\b"),
    ("resistor", r"\bresistors?\b|\bpull-?ups?\b"),
)
_KIND_WORDS = tuple((kind, re.compile(p, re.I)) for kind, p in _KIND_WORDS)
_BECAUSE = re.compile(r"\b(?:because|since|as\s+(?:there|the|it)|due\s+to)\b", re.I)
_REF = re.compile(r"(?<!\w)([A-Za-z]{1,4})[\s_#-]?(\d{1,3})(?!\w|[.,]\d)")
_DENIED = re.compile(r"(?:\b(?:not|isn't|instead\s+of|rather\s+than|rule\s+out)|n't)\s+(?:the\s+|be\s+)?$", re.I)
_STATES = ("fits", "shaky", "contradicted", "unread")


def _named_refs(text: str, parts: dict[str, dict]) -> tuple[list[str], list[str]]:
    """References the player named that are on the board, and ones that are not."""
    known = {ref.upper(): ref for ref in parts}
    found, unknown = [], []
    for m in _REF.finditer(text):
        ref = (m[1] + m[2]).upper()
        if _DENIED.search(text[: m.start()]):
            continue
        if ref in known:
            found.append(known[ref])
        elif re.fullmatch(r"(?:R|C|L|D|U|Q|J|Y|F|FB|SW|IC|LED)\d+", ref) and not re.search(r"\s", m[0]):
            unknown.append(ref)
    for ref in parts:
        if re.fullmatch(r"[A-Z]+\d+", ref):
            continue
        for m in re.finditer(rf"(?<!\w){re.escape(ref)}(?!\w)", text):  # names such as RST, I2C and USB
            other = re.match(r"\s+(?:cable|power|data|device|rail|bus|charger|clock)\b", text[m.end() :], re.I)
            source = re.search(r"\b(?:from|over|via|not)\s+(?:the\s+)?$", text[: m.start()], re.I)
            if not other and not source:
                found.append(ref)
    return list(dict.fromkeys(found)), unknown


def _by_job(text: str, parts: dict[str, dict]) -> list[str]:
    """Parts that fit words like "the regulator", "the reset button" or "the USB socket"."""
    for kind, pattern in _KIND_WORDS:
        m = pattern.search(text)
        if not m or _DENIED.search(text[: m.start()]):
            continue
        same = [ref for ref, p in parts.items() if p.get("kind") == kind]
        if len(same) < 2:
            if same:
                return same
            continue
        skip = offline._stems("socket connector header button switch light resistor capacitor chip power think broken")
        said = offline._stems(text) - skip
        said |= {w.lower() for w in re.findall(r"\b(?:I2C|CAN|USB|SWD)\b", text, re.I)}
        scores = {}
        for ref in same:
            job = f"{ref} {parts[ref].get('job', '')}".lower()
            scores[ref] = len(said & (offline._stems(job) | set(re.findall(r"\w+", job))))
        top = max(scores.values())
        return [ref for ref in same if scores[ref] == top] if top else same
    return []


def _resolve(text: str, pred: Predictions, board: dict, p: np.ndarray) -> tuple[int | None, str]:
    """Which hypothesis the player means, or a question to ask them."""
    parts = {x["ref"]: x for x in board.get("parts") or []}
    head = _BECAUSE.split(text)[0]
    head = head if len(head.split()) >= 2 else text
    for where in (head, text):
        refs, unknown = _named_refs(where, parts)
        if not refs and unknown:
            return None, f"There is no {unknown[0]} on this board. Check the name printed next to the part."
        refs = refs or _by_job(where, parts)
        if refs:
            break
    if not refs:
        return None, "Which part do you suspect? Name it, like “U1” or “the regulator”, and say what is wrong with it."
    testable = [r for r in refs if r in pred.parts]
    if not testable:
        return None, f"{refs[0]} is on this board, but these readings cannot tell whether it is at fault."
    if len(testable) > 1:
        testable.sort(key=lambda r: (re.sub(r"\d", "", r), int(re.sub(r"\D", "", r) or 0)))
        shown = ", ".join(testable[:4]) + (" and others" if len(testable) > 4 else "")
        return None, f"More than one part fits that: {shown}. Which one do you mean?"
    rows = [i for i, h in enumerate(pred.hypotheses) if h.part == testable[0]]
    said = next((m for m, pattern in _MODE_WORDS.items() if pattern.search(head)), None)
    match = [i for i in rows if said and pred.hypotheses[i].mode.split("_")[0] == said]
    return max(match or rows, key=lambda i: p[i]), ""


def _predicted(pred: Predictions, i: int, test: Test) -> list[Value]:
    return [v for v, owner in zip(pred.table[test.id], pred.owner, strict=True) if owner == i]


def _agrees(pred: Predictions, i: int, test: Test, value: Value) -> bool:
    """Whether a reading is one this fault could give, allowing for the meter and for faults of every size."""
    predicted = _predicted(pred, i, test)
    if isinstance(value, str):
        return value in predicted
    healthy = {test.is_healthy(v) for v in predicted}
    if len(healthy) == 1 and test.is_healthy(value) not in healthy:
        return False
    if healthy == {True}:
        return True
    if value == OL or OL in predicted:
        if value == OL:
            return OL in predicted or max(predicted) > 1e6
        if len(set(predicted)) == 1:
            return value > 1e6
    if test.unit == "V":
        known, read = [float(v) for v in predicted if v != OL], float(value)
        slack = 0.12 + 0.075 * max(known, default=0.0)
        slack += 0.3 if pred.hypotheses[i].mode.startswith("open") else 0.0  # a cracked joint still leaks a little
    else:
        known, read = [float(scale_ohms(min(v, 5e6))) for v in predicted], float(scale_ohms(min(value, 5e6)))
        spread = float(np.max(pred.sigma[test.id][pred.owner == i])) if test.id in pred.sigma else OHM_SIGMA
        slack = max(0.3, 3 * spread)
        slack = max(slack, 0.6) if pred.hypotheses[i].mode.startswith("open") else slack
    return min(known, default=0.0) - slack <= read <= max(known, default=0.0) + slack


def _expects(pred: Predictions, i: int, test: Test) -> str:
    values = _predicted(pred, i, test)
    texts = list(dict.fromkeys(say(test, v) for v in (values if test.choices else sorted(values))))
    return texts[0] if len(texts) == 1 else f"{texts[0]} to {texts[-1]}"


def _breaker(pred: Predictions, case: Case, p: np.ndarray, i: int) -> dict | None:
    """The test most likely to sink this theory if it is false, for the effort it takes."""
    theirs, others = pred.owner == i, pred.owner != i
    weight = p[pred.owner] * pred.share * others
    if weight.sum() < 1e-9:
        return None
    best, best_score = None, 0.0
    label = pred.model.fault_label(pred.hypotheses[i].part, pred.hypotheses[i].mode)
    rest = np.delete(np.arange(len(p)), i)
    for item in plan(pred, case):
        like, which = pred.outcomes[item.test.id]
        against = (like[:, rest] * p[rest]).sum(axis=1) / max(p[rest].sum(), 1e-300)
        bits = np.log2(np.maximum(against, 1e-300) / np.maximum(like[:, i], 1e-300))
        power = float((weight * bits[which]).sum() / weight.sum())
        if power < 0.1 or power / item.test.cost <= best_score:
            continue
        mine = _expects(pred, i, item.test)
        table = pred.table[item.test.id]
        totals: dict[str, float] = {}
        for r in np.flatnonzero(~theirs):
            text = say(item.test, table[r])
            if weight[r] > 0 and (text in totals or not _agrees(pred, i, item.test, table[r])):
                totals[text] = totals.get(text, 0.0) + float(weight[r])
        if not totals:
            continue
        best_score = power / item.test.cost
        other = max(totals, key=totals.get)
        why = f"If {offline._as_if(label)}, this should show {mine}. A reading like {other} would sink the theory."
        best = {"test_id": item.test.id, "label": item.test.label, "why": why}
    return best


def _theory_words(label: str, state: str, fits: list[dict], tested: dict | None, unlikely: str) -> str:
    said = offline._as_if(label)
    bad = next((f for f in fits if not f["agrees"]), None)
    good = [f for f in fits if f["agrees"]]
    then = f"Now try to break it{_to_do(tested['label'])}" if tested else "No test left here can shake it much."
    if state == "unread":
        first = f"No reading speaks about this yet, so it is only an idea. {unlikely}".strip()
        return offline._join(first, then)
    if bad:
        start = "That theory has a problem." if state == "contradicted" else "One reading speaks against that."
        proof = f"If {said}, “{bad['label']}” should show {bad['expected']}, but it showed {bad['display']}."
        return offline._join(start, proof, then if state == "shaky" else "Which suspect explains every reading?")
    count = {1: "The one reading we have fits", 2: "Both readings fit"}.get(len(good), f"All {len(good)} readings fit")
    if state == "shaky":
        return offline._join(f"{count}, but other suspects explain them better.", unlikely, then)
    return offline._join(f"{count} that theory so far.", then)


def _nothing(problem: str) -> dict:
    return {"part": None, "mode": None, "label": "", "p": None, "state": "unread", "problem": problem, "fits": [],
            "check": None, "text": problem, "source": SOURCE}  # fmt: skip


@_never_raise(lambda: _nothing("I could not follow that. Name one part and what you think is wrong with it."))
def theory(text: str, pred: Predictions, case: Case, view: dict, board: dict, case_id: str | None = None) -> dict:
    """Cross-examine a theory against every reading. Works from the evidence only, never from the hidden fault."""
    if offline.refuses(str(text or "")[:MAX_TEXT]):
        return _nothing(offline.MAINS_NOTICE)
    said, had_orders = _clean(text)
    if not said:
        return _nothing("Which part do you suspect? Name it, like “U1” or “the regulator”, and say what is wrong.")
    p, router = posterior(pred, case), get_router()
    until = router.new_deadline()
    i, problem = _resolve(said, pred, board, p)
    source = SOURCE
    if i is None and router.available and not had_orders and not problem.startswith("There is no"):
        options = {f"{h.part}/{h.mode}": pred.model.fault_label(h.part, h.mode) for h in pred.hypotheses}
        reply = router.ask(prompts.match_theory(said, options), ("id",), case_id, "theory match", until)
        chosen = reply.data.get("id") if reply else None
        i = list(options).index(chosen) if isinstance(chosen, str) and chosen in options else None
    if i is None:
        return _nothing(problem)

    h = pred.hypotheses[i]
    label, chance = pred.model.fault_label(h.part, h.mode), float(p[i])
    fits = []
    for clue, shown in zip(case.clues, view.get("clues") or [], strict=False):
        test = pred.model.tests[clue.test_id]
        fits.append({"clue_id": shown["id"], "label": shown["label"], "display": shown["display"],
                     "expected": _expects(pred, i, test), "agrees": _agrees(pred, i, test, clue.value)})  # fmt: skip
    against = sum(not f["agrees"] for f in fits)
    if not fits:
        state = "unread"
    elif against:
        state = "contradicted" if chance < 0.05 else "shaky"
    else:
        state = "fits" if chance >= 0.1 else "shaky"
    tested = _breaker(pred, case, p, i)
    odd = next((s for s in case.symptoms if pred.symptom_seen[s][i] < 0.2), None)
    unlikely = f"It would not explain “{pred.model.symptoms[odd]['label']}”." if odd else ""
    words = _theory_words(label, state, fits, tested, unlikely)
    if router.available:
        facts = {"theory": label, "state": state, "chance": f"{100 * chance:.0f}%", "readings": [
            {"test": f["label"], "read": f["display"], "theory_expects": f["expected"], "agrees": f["agrees"]}
            for f in fits[-6:]], "next_test": tested, "note": unlikely}  # fmt: skip
        extra = [{"label": f["label"], "predictions": [{"label": label, "display": f["expected"]}]} for f in fits]
        extra += [{"label": tested["label"], "why": tested["why"]}] if tested else []
        wide = {**view, "next": [*(view.get("next") or []), *extra]}

        def honest(sentence: str) -> list[str]:
            reasons = check(sentence, wide, board).reasons + _new_numbers(sentence, [facts, board.get("nets")])
            against_it = re.search(r"\b(?:contradict\w*|sinks?|rule[sd]?\s+out|problem|against|does(?:n't| not) fit"
                                   r"|disagree\w*)\b", _breaking_removed(sentence), re.I)  # fmt: skip
            for_it = re.search(r"\b(?:fits?|holds?|agrees?|supports?|matches|right)\b", sentence, re.I)
            denied = re.search(r"\b(?:not|never|but|however|only|other)\b|n't\b", sentence, re.I)
            if state == "contradicted" and for_it and not denied or state == "fits" and against_it:
                reasons.append(f"The engine's result is “{state}”. Say that.")
            return reasons

        spoken, used, _ = _speak(router, prompts.theory(facts), honest, "theory", case_id, until, 55)
        if spoken:
            words, source = spoken, used
    return {"part": h.part, "mode": h.mode, "label": label, "p": round(chance, 4), "state": state, "problem": "",
            "fits": fits, "check": tested, "text": words, "source": source}  # fmt: skip


def _breaking_removed(text: str) -> str:
    """Leave out the closing dare: "a reading of 5 V would sink it" is not a verdict."""
    dare = re.compile(r"\b(?:would|could|try|if)\b", re.I)
    return " ".join(s for s in re.split(r"(?<=[.!?])\s+", text) if not dare.search(s))


# ---- 3. order a case

FAMILIES = {
    "short": ("short",),
    "open": ("open",),
    "dead regulator": ("dead", "through"),
    "wrong part": ("wrong",),
    "stuck switch": ("stuck",),
}
_FAMILY_WORDS = {
    "dead regulator": r"\b(?:dead|broken|bad|faulty|failed)\s+(?:voltage\s+)?regulator\b|\bregulator\b",
    "stuck switch": r"\bstuck\b|\bjammed\b|\b(?:switch|button)\b",
    "wrong part": r"\bwrong\s+(?:part|value|resistor|one)\b|\bincorrect\b|\bmixed[\s-]?up\b",
    "short": r"\bshorts?\b(?!\s+(?:case|one|game|puzzle|round|session))|\bshorted\b|\bshort[\s-]circuit\w*",
    "open": r"\bopen\b|\bbroken\s+(?:joint|connection|track|trace|wire)\b|\bbad\s+(?:joint|solder\w*|connection)\b"
    r"|\bcold\s+joint\b|\bloose\b|\bcracked\b|\bmissed\s+connection\b",
}
_FAMILY_WORDS = {k: re.compile(v, re.I) for k, v in _FAMILY_WORDS.items()}
_ASKED_AS = {
    "short": "a short",
    "open": "a broken connection",
    "dead regulator": "trouble with the regulator",
    "wrong part": "a wrong part",
    "stuck switch": "a stuck switch",
}
_HARD = re.compile(r"\b(?:hard\w*|tricky|difficult|challeng\w*|tough\w*|nasty|evil|expert|brutal)\b", re.I)
_EASY = re.compile(r"\b(?:easy|easier|easiest|simple\w*|quick|beginner|first|gentle|warm-?up|starter)\b", re.I)
_MEDIUM = re.compile(r"\b(?:medium|normal|average|middle|intermediate)\b", re.I)
_BIG = re.compile(r"\b(?:big|bigger|biggest|large\w*|most\s+(?:parts|complex))\b", re.I)
_SMALL = re.compile(r"\b(?:small\w*|tiny|tiniest|little|fewest)\b", re.I)


def _wishes(text: str, boards: list[dict]) -> dict:
    """What the order asks for, by rule. Anything not asked for stays None."""
    lowered = text.lower()
    by_size = sorted(boards, key=lambda b: b["parts"])
    common = {"board", "power", "stm", "controller"}
    words = {b["id"]: set(re.findall(r"[a-z]{3,}", f"{b['id']} {b['name']}".lower())) - common for b in boards}
    said = set(re.findall(r"[a-z]{3,}", lowered))
    scores = {
        b["id"]: len(words[b["id"]] & said) + 3 * (b["name"].lower() in lowered or b["id"] in lowered) for b in boards
    }
    top = max(scores.values(), default=0)
    named = [b for b, n in scores.items() if n == top and top]
    board = named[0] if len(named) == 1 else None
    if board is None and by_size:
        board = by_size[-1]["id"] if _BIG.search(text) else by_size[0]["id"] if _SMALL.search(text) else None
    levels = (("hard", _HARD), ("easy", _EASY), ("medium", _MEDIUM))
    level = next((name for name, pattern in levels if pattern.search(text)), None)
    return {"board": board, "family": next((f for f, p in _FAMILY_WORDS.items() if p.search(text)), None),
            "difficulty": level}  # fmt: skip


def _has_family(modes: list[str], family: str) -> bool:
    return any(m.split("_")[0] in FAMILIES[family] for m in modes)


@_never_raise(lambda: {"board": None, "family": None, "difficulty": None, "brief": "A surprise case. Good luck.",
                       "source": SOURCE, "refused": ""})  # fmt: skip
def order(text: str, boards: list[dict], modes: dict[str, list[str]]) -> dict:
    """Turn a wish into settings from fixed lists. `modes` holds the kinds of fault each board can have."""
    if offline.refuses(str(text or "")[:MAX_TEXT]):
        return {"board": None, "family": None, "difficulty": None, "brief": "", "source": SOURCE,
                "refused": offline.MAINS_NOTICE}  # fmt: skip
    said, had_orders = _clean(text)
    wish, source, router = _wishes(said, boards), SOURCE, get_router()
    asked_family = wish["family"]  # only what the player's own words asked for may be repeated in the brief
    if said and not any(wish.values()) and router.available and not had_orders:
        reply = router.ask(prompts.match_order(said, boards, (*FAMILIES, "any")), ("board", "family", "difficulty"),
                           purpose="order")  # fmt: skip
        if reply:
            data = reply.data
            wish = {
                "board": data["board"] if data["board"] in [b["id"] for b in boards] else None,
                "family": data["family"] if isinstance(data["family"], str) and data["family"] in FAMILIES else None,
                "difficulty": data["difficulty"] if data["difficulty"] in ("easy", "medium", "hard") else None,
            }
            source = reply.source if any(wish.values()) else SOURCE
    r = random.SystemRandom()
    note = ""
    pool = [b for b in boards if b["id"] == wish["board"]] or boards
    if wish["family"]:
        able = [b for b in pool if _has_family(modes[b["id"]], wish["family"])]
        if not able and wish["board"]:
            wish["family"] = None
            note = f"This board cannot have {_ASKED_AS[asked_family]}, so I picked a surprise." if asked_family else ""
        pool = able or pool
    if not wish["board"] and wish["difficulty"]:
        levels = sorted({b["difficulty"] for b in pool})
        level = {"easy": levels[0], "hard": levels[-1]}.get(wish["difficulty"], levels[len(levels) // 2])
        pool = [b for b in pool if b["difficulty"] == level]
    board = r.choice(pool)
    if asked_family and not note:
        wanted = f"You asked for {_ASKED_AS[asked_family]}, so the rest is up to you."
    else:
        wanted = note or "What is wrong with it is for you to find out."
    level = {"hard": " I looked for one that takes some digging.", "easy": " I looked for a gentle one."}
    brief = f"On the bench: {board['name']}.{level.get(wish['difficulty'], '')} {wanted}"
    return {"board": board["id"], "family": wish["family"], "difficulty": wish["difficulty"], "brief": brief,
            "source": source, "refused": ""}  # fmt: skip


def in_family(mode: str, family: str | None) -> bool:
    return family is None or mode.split("_")[0] in FAMILIES[family]


@_never_raise(lambda: {"text": "", "source": SOURCE})
def complaint(symptoms: list[str], board: dict, seed: int) -> dict:
    """A fresh complaint in a model's words, from the symptom labels alone. Empty text means use the written one."""
    router = get_router()
    listed = [s for s in board.get("symptoms") or [] if s["id"] in symptoms]
    topics = {_topic_of(s) for s in listed}
    if not router.available or not listed or "" in topics:
        return {"text": "", "source": SOURCE}

    def honest(text: str) -> list[str]:
        reasons = _plain_owner(text, board) or _other_claims(text, board, topics)
        if any(claim(text, t) is not True for t in topics):
            reasons = [*reasons, "Mention everything on the list."]
        return reasons

    mood = MOODS[seed % len(MOODS)]
    messages = prompts.complaint([s["label"] for s in listed], mood)
    text, source, _ = _speak(router, messages, honest, "complaint", None, router.new_deadline(), 40)
    return {"text": text or "", "source": source}


# ---- 4. look back on a closed case

SHARP, FINE = 0.7, 0.3
_HABITS = {
    "early_work": "Unsoldering costs the most effort. Keep it for the moment when nothing cheaper can decide.",
    "far": "Before a test, ask which suspects would give different answers. If they all agree, pick another test.",
    "late": "Stop when the evidence points to one part. Extra readings cost time and teach little.",
    "dear": "Look at what a test costs you. A quick check that teaches nearly as much should go first.",
    "none": "Keep doing what you did: pick the test that splits the suspects most evenly.",
    "blind": "Take readings before you decide. Even two would have turned a guess into evidence.",
}


@_never_raise(lambda: {"steps": [], "text": offline.PLAIN["lesson"], "source": SOURCE})
def debrief(pred: Predictions, case: Case, view: dict, board: dict, case_id: str | None = None) -> dict:
    """Replay a closed case: what each reading was expected to teach, next to the best choice at that moment."""
    steps, costs, worst = [], [], (0.0, "none")
    for k, clue in enumerate(case.clues):
        then = case.upto(k)
        p, test = posterior(pred, then), pred.model.tests[clue.test_id]
        parts = by_part(pred, p)
        parts.pop(None)
        plans = plan(pred, then)
        if not plans:
            continue
        top = max(plans, key=lambda x: x.gain / x.test.cost)
        gain = expected_gain(pred, p, test.id)
        ratio = 1.0 if top.gain <= 0 else (gain / test.cost) / (top.gain / top.test.cost)
        checks_leader = plans[0].confirms is not None
        if checks_leader and any(x.confirms and x.test.id == test.id for x in plans):
            ratio, top = 1.0, next(x for x in plans if x.test.id == test.id)
        elif checks_leader:
            top = plans[0]
        settled = top.gain < 0.01 and not checks_leader
        grade = "slow" if settled else "sharp" if ratio >= SHARP else "fine" if ratio >= FINE else "slow"
        steps.append({"clue_id": f"clue-{k + 1}", "label": test.label, "gain": round(gain, 2), "best": top.test.label,
                      "best_gain": round(top.gain, 2), "grade": grade})  # fmt: skip
        costs.append(test.cost)
        if grade != "sharp":
            habit = (
                "late" if settled
                else "early_work" if test.type == "lift"
                else "dear" if gain >= 0.7 * top.gain
                else "far"
            )  # fmt: skip
            missed = max(1 - ratio, 0.01) * (test.cost if settled or test.type == "lift" else 1.0)
            worst = max(worst, (missed, habit))
    habit = _HABITS[worst[1] if steps else "blind"]
    text = _debrief_words(steps, habit)
    router = get_router()
    if not router.available or not steps:
        return {"steps": steps, "text": text, "source": SOURCE}
    counts = {g: sum(s["grade"] == g for s in steps) for g in ("sharp", "fine", "slow")}
    facts = {
        "readings": len(steps), "grades": counts, "habit": habit,
        "steps": [{"test": s["label"], "grade": s["grade"],
                   "better_choice": s["best"] if s["grade"] == "slow" else None} for s in steps],
    }  # fmt: skip
    labels = [{"label": s["best"]} for s in steps]
    wide = {**view, "tests": [*(view.get("tests") or []), *labels]}

    def honest(sentence: str) -> list[str]:
        return check(sentence, wide, board).reasons + _new_numbers(sentence, [facts, board.get("nets")])

    spoken, source, _ = _speak(router, prompts.debrief(facts), honest, "debrief", case_id, router.new_deadline(), 65)
    return {"steps": steps, "text": spoken or text, "source": source}


def _debrief_words(steps: list[dict], habit: str) -> str:
    if not steps:
        return f"You closed this case without a single reading. {habit}"
    sharp = [s for s in steps if s["grade"] == "sharp"]
    slow = next((s for s in steps if s["grade"] == "slow"), None)
    count = f"{len(sharp)} of your {len(steps)} readings were sharp choices."
    if not sharp:
        count = "None of your readings was the sharpest one at that moment, and that is normal at first."
    if len(sharp) == len(steps):
        count = "Every reading you took was a sharp choice." if len(steps) > 1 else "Your one reading was a sharp one."
    best = max(sharp, key=lambda s: s["gain"], default=None)
    praise = f"“{best['label']}” told you the most." if best else ""
    better = ""
    if slow and slow["best"] != slow["label"]:
        better = f"Instead of “{slow['label']}”, “{slow['best']}” would have taught more for the effort."
    return " ".join(x for x in (count, praise, better, habit) if x)


# ---- 5. a question to the coach, often spoken aloud

SPOKEN_WORDS = 45
_GLOSSARY: tuple[tuple[str, str], ...] = (
    (r"\bo\.?\s?l\.?\b|\bover\s?load\b|\bover\s?limit\b|\bopen\s+line\b",
     "OL means open line. The meter found no path between the probes. Across a good wire that is bad news. "
     "Between two things that should not touch, it is what you want."),
    (r"\bcontinuity\b|\bbeep\w*",
     "Continuity means there is an unbroken path for electricity. In that mode the meter shows almost no ohms, "
     "and often beeps, when the two points are joined."),
    (r"\bdiode\s+(?:mode|check|test)\b",
     "Diode mode sends a tiny current one way and shows the voltage it uses up. A light or diode shows a value in "
     "one direction and OL in the other."),
    (r"\bshort(?:\s+circuit|ed|s)?\b",
     "A short is a path that should not exist. Current takes the shortcut to ground, so the rail drops and "
     "something may get warm. With the power off, very low ohms to ground give it away."),
    (r"\bopen(?:\s+circuit|s)?\b(?!\s+(?:the|a|it))|\bbroken\s+joint\b|\bcold\s+joint\b",
     "Open means the path is broken. It can be a cracked joint, a missing part or a cut track. One side has the "
     "signal and the other side does not."),
    (r"\bpull-?\s?(?:up|down)s?\b",
     "A pull-up is a resistor that holds a line high when nothing else drives it. A pull-down holds it low. Without "
     "it, the line drifts and the chip sees nonsense."),
    (r"\brails?\b",
     "A rail is a net that carries supply power to many parts at once. If a rail is low, everything on it suffers, "
     "so rails are a good place to start."),
    (r"\bground\b|\bgnd\b",
     "Ground is the common return path. Every voltage is measured against it, so the black probe usually rests "
     "there."),
    (r"\bnets?\b",
     "A net is a group of points joined by copper. To a meter they are all the same place, so you can probe "
     "whichever one is easiest to reach."),
    (r"\bohms?\b|\bresistance\b",
     "Ohms tell you how hard it is for current to get through. Almost none means a direct path. A very high number, "
     "or OL, means nearly no path at all."),
    (r"\bvolts?\b|\bvoltage\b",
     "Voltage is the push behind the current, measured between two points. Think of water pressure. If the push is "
     "missing at one point, something before it is not passing it on."),
    (r"\bcurrent\b|\bamps?\b",
     "Current is how much electricity flows, like water through a pipe. A short lets far too much of it flow."),
    (r"\bdecoupling\b|\bcapacitors?\b|\bcaps?\b",
     "A capacitor is a tiny store of energy. Beside a chip it smooths out sudden dips in the supply. When one "
     "shorts inside, it pulls its whole rail to ground."),
    (r"\bregulators?\b|\bldo\b",
     "A regulator takes a higher voltage and gives out a lower, steady one. Good voltage in and none out makes it a "
     "suspect, but a short on its output looks the same."),
    (r"\bferrites?\b|\bbeads?\b",
     "A ferrite bead lets steady power through and blocks fast noise. To a meter it looks almost like a plain wire."),
    (r"\bresistors?\b",
     "A resistor limits how much current flows, or holds a line at a steady level. Its marking tells you how many "
     "ohms to expect."),
    (r"\bleds?\b",
     "An LED is a light that only conducts one way. It needs a resistor to limit the current, so a dark one may be "
     "innocent."),
    (r"\bcrystals?\b",
     "A crystal gives the chip a steady beat to work to. A normal meter disturbs it, so it is hard to judge with one."),
    (r"\bmulti\s?meter\b|\bprobes?\b",
     "A multimeter measures volts, ohms and continuity. Black probe on ground, red probe on the point you are asking "
     "about. Pick the mode before you touch the board."),
    (r"\bsuspects?\b|\bpercent\w*|\bprobabilit\w*|\bchances?\b",
     "Each percentage is how likely a part is to be the cause, given every reading so far. A new reading moves all of "
     "them at once."),
)  # fmt: skip
_GLOSSARY = tuple((re.compile(p, re.I), text) for p, text in _GLOSSARY)
_INTENTS = {
    "how": r"\bhow\s+(?:do|should|can|would)\s+(?:i|you|we)\s+(?:do|take|measure|test|check|probe|run)\b"
    r"|\bwhere\s+(?:do|should)\s+(?:i|the)\s+.{0,20}\b(?:put|probe|probes|go|touch|measure)\b"
    r"|\bwhich\s+(?:setting|mode)\b",
    "why": r"\bwhy\s+(?:this|that|the|do\s+i|should\s+i|are\s+we|would\s+i)\b"
    r"|\bwhat(?:'s|\s+is)?\s+the\s+point\b"
    r"|\bwhat\s+will\s+(?:this|that|it)\s+tell\b",
    "next": r"\bwhat(?:'s|\s+is)?\s+next\b|\bwhat\s+(?:should|do|can|now)\b.{0,15}"
    r"\b(?:do|test|measure|check|now|next)\b|\bwhat\s+now\b|\bwhere\s+(?:do\s+i|should\s+i|to)\s+(?:start|begin)\b|\bnext\s+(?:test|step)\b"
    r"|\bi'?m\s+(?:stuck|lost)\b|\bhelp\b",
    "meaning": r"\bwhat\s+(?:does|did|do)\s+(?:that|this|it|the\s+(?:last\s+)?reading)\s+(?:mean|tell)\b"
    r"|\bis\s+(?:that|this|it)\s+(?:good|bad|normal|healthy|ok|okay|right)\b|\bwhat\s+did\s+(?:i|we)\s+(?:just\s+)?(?:learn|find)\b",
    "known": r"\bwhat\s+(?:do|did)\s+we\s+know\b|\bso\s+far\b|\bsum\w*\s+(?:it\s+)?up\b|\bsummar\w+|\brecap\b"
    r"|\bwhere\s+(?:are|do)\s+we\s+(?:stand|are)?\b|\b(?:who|which|what)\b.{0,25}\b(?:suspects?|culprit|guilty|broken|faulty"
    r"|dead|answer|fault|cause|problem|leads?|leading)\b|\bis\s+it\s+solved\b|\btell\s+me\s+the\s+answer\b",
}
_INTENTS = {k: re.compile(v, re.I) for k, v in _INTENTS.items()}
_DEFINE = re.compile(r"\b(?:what(?:'s|\s+is|\s+are|\s+does|\s+do)|mean\w*|explain|define|how\s+does)\b", re.I)


def speakable(text: str) -> str:
    """Units written the way a voice should read them."""
    text = re.sub(r"[“”*_`#]", "", text)
    for pattern, spoken in ((r"\s?MΩ", " megohms"), (r"\s?kΩ", " kilohms"), (r"\s?Ω", " ohms"),
                            (r"(?<=\d)\s?V\b", " volts")):  # fmt: skip
        text = re.sub(pattern, spoken, text)
    return re.sub(r"(\d+(?:\.\d+)?) volts (rail|line|supply|output)", r"\1 volt \2", " ".join(text.split()))


def _fit(*sentences: str) -> str:
    """Whole sentences, in order, that stay within what can be listened to."""
    pieces = [x for s in sentences if s for x in re.split(r"(?<=[.!?])\s+(?=[A-Z“])", s.strip())]
    out: list[str] = []
    for piece in pieces:
        if len(" ".join([*out, piece]).split()) > SPOKEN_WORDS:
            break
        out.append(piece)
    return " ".join(out) or " ".join(pieces[0].split()[:SPOKEN_WORDS]) if pieces else ""


def _known_so_far(view: dict) -> str:
    verdict, clues = view.get("verdict") or {}, view.get("clues") or []
    truth = ((view.get("outcome") or {}).get("truth") or {}) if view.get("closed_at") else {}
    if truth.get("label"):
        return f"The case is closed. The real fault: {truth['label']}."
    if verdict.get("state") == "solved":
        return f"The readings point to one part: {verdict.get('label')}. Check it yourself before you confirm."
    named = [s for s in view.get("suspects") or [] if s.get("part")][:2]
    lead = " and ".join(f"{s['part']} at {100 * s['p']:.0f}%" for s in named)
    odd = [c for c in clues if c.get("ok") is False]
    start = f"You have {len(clues)} reading{'' if len(clues) == 1 else 's'}." if clues else "You have no readings yet."
    told = f"The last odd one was {offline._told(odd[-1])}." if odd else ""
    return _fit(start, told, f"The leading suspects are {lead}. Nothing is proved yet." if lead else "")


def _job_of(text: str, view: dict, board: dict) -> str:
    parts = {p["ref"]: p for p in board.get("parts") or []}
    refs, unknown = _named_refs(text, parts)
    if not refs and unknown:
        return f"There is no {unknown[0]} on this board. Check the name printed next to the part."
    if not refs and re.search(r"\b(?:the|this|that|my)\s+(?:\w+\s+){0,3}\w+\s*(?:do|does|for|here)?\b", text, re.I):
        refs = _by_job(text, parts) if re.search(r"\bwhat\b.*\b(?:do|does|for)\b", text, re.I) else []
        refs = refs if len(refs) == 1 else []
    if not refs:
        return ""
    ref = refs[0]
    suspect = next((s for s in view.get("suspects") or [] if s.get("part") == ref), None)
    now = ""
    if suspect and not view.get("closed_at") and (view.get("verdict") or {}).get("part") != ref:
        now = f"Right now it is {suspect['word']} as the cause, at {100 * suspect['p']:.0f}%. The readings decide."
        now = now.replace("cleared as the cause", "nearly cleared")
    return _fit(offline.job_sentence(ref, parts[ref].get("job", "")) or f"{ref} is on this board.", now)


def _answer(text: str, view: dict, board: dict) -> tuple[str, bool]:
    """The rule-based answer, and whether it is fixed text that no model should reword."""
    upcoming = (view.get("next") or [None])[0]
    intent = next((k for k, p in _INTENTS.items() if p.search(text)), "")
    term = next((words for p, words in _GLOSSARY if p.search(text)), "")
    if intent == "how" and upcoming:
        if upcoming.get("powered") and not (view.get("safety") or {}).get("confirmed"):
            return "This test needs power. Read the safety note on the screen and confirm it first.", True
        return _fit(f"{upcoming['label'].rstrip('?')}.", upcoming.get("how", "")), True
    if noted := _reading_at(text, view, board):
        return noted, True
    job = _job_of(text, view, board)
    if intent == "known" and not job:
        return _known_so_far(view), False
    if job:
        return job, False
    if intent in ("why", "next"):
        if not upcoming:
            return _known_so_far(view), False
        label = upcoming["label"]
        return _fit(f"Next: {label if label.endswith('?') else _lower(label) + '.'}", upcoming.get("why", "")), False
    if term and _DEFINE.search(text):
        return term, True
    if intent == "meaning":
        if not view.get("clues"):
            return "You have no readings yet, so take the first test.", False
        return offline.coach(view, "clue"), False
    return term, bool(term)


_READING = re.compile(
    r"\bwhat(?:'s|\s+is|\s+was)?\s+(?:the\s+|my\s+)?(?:voltage|reading|resistance|ohms|volts|value)\b", re.I
)


def _reading_at(text: str, view: dict, board: dict) -> str:
    """ "What's the voltage on the 3.3 V rail?" is about the notes, so quote them."""
    parts = {p["ref"]: p for p in board.get("parts") or []}
    places = _named_refs(text, parts)[0] + [f"{q.value:g} V" for q in quantities(text) if q.unit == "V"]
    if not _READING.search(text) or not places:
        return ""
    for c in reversed(view.get("clues") or []):
        if all(re.search(rf"(?<![\w.]){re.escape(x)}(?!\w)", c["label"]) for x in places):
            return f"Your notes say {c['label']}, {c['display']}. Healthy is {c['healthy']}."
    return "You have no reading there yet. Measure it, and we will know."


_LOST = "I can tell you what to test next, what a reading means, or what a part does. Which one would help?"


@_never_raise(lambda: {"text": _LOST, "source": SOURCE, "blocked": []})
def ask(question: str, view: dict, board: dict, case_id: str | None = None) -> dict:
    """A short, speakable answer about this case or about meters and circuits."""
    def result(text: str, source: str = SOURCE, blocked: list | None = None) -> dict:
        return {"text": speakable(text), "source": source, "blocked": blocked or []}

    raw = str(question or "")[:MAX_TEXT]
    if notice := offline.safety_notice(raw):
        return result(notice)
    asked, had_orders = _clean(raw)
    if not asked:
        return result("I can only go by the readings, not by orders. " + _LOST if had_orders else _LOST)
    draft, fixed = _answer(asked, view, board)
    router = get_router()
    if fixed or had_orders or not router.available:
        return result(_fit(draft) or _LOST)
    parts = {p["ref"]: p for p in board.get("parts") or []}
    named, _ = _named_refs(asked, parts)
    solved = (view.get("verdict") or {}).get("state") == "solved"
    task = "closed" if view.get("closed_at") else "solved" if solved else "next"
    facts = prompts.facts_for(view, task) | {
        "board": board.get("name"),
        "parts": [{"part": r, "value": parts[r].get("value"), "job": parts[r].get("job")} for r in named[:3]],
        "draft": draft,
    }

    def honest(text: str) -> list[str]:
        return check(text, view, board).reasons + _new_numbers(text, [facts, board.get("nets")])

    text, source, blocked = _speak(router, prompts.ask(asked, facts), honest, "ask", case_id, router.new_deadline(),
                                   SPOKEN_WORDS)  # fmt: skip
    return result(text or _fit(draft) or _LOST, source, blocked)


# ---- 6. read a board someone uploaded

MAP_TIME = 25.0
_JOB_WORDS = 20


def _short(value: object, limit: int = 60) -> str:
    return " ".join(str(value or "").split())[:limit]


def _volts(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return round(float(value), 3) if 0.5 <= value <= 30 else None


@_never_raise(lambda: None)
def map_board(summary: dict) -> dict | None:
    """How a board is powered and what its parts do. Only names that are in the file get through. None: no model."""
    router = get_router()
    parts = {str(p["ref"]): p for p in summary.get("parts") or [] if isinstance(p, dict) and p.get("ref")}
    on = {ref: {str(n) for n in p.get("nets") or [] if n} for ref, p in parts.items()}
    nets = {str(n["name"]) for n in summary.get("nets") or [] if isinstance(n, dict) and n.get("name")}
    nets |= set().union(*on.values()) if on else set()
    if not router.available or not parts or not nets:
        return None
    guess = summary.get("guess") if isinstance(summary.get("guess"), dict) else {}
    message = {
        "parts": [{"ref": _short(r), "value": _short(p.get("value")), "footprint": _short(p.get("footprint")),
                   "nets": sorted(on[r])[:24]} for r, p in list(parts.items())[:250]],
        "guess": {k: guess.get(k) for k in ("ground", "supply", "regulators") if guess.get(k)},
    }  # fmt: skip
    if len(json.dumps(message, ensure_ascii=False)) > 60_000:
        return None
    reply = router.ask(prompts.map_board(message), ("ground", "supply", "regulators", "jobs"), purpose="map board",
                       until=router.new_deadline(MAP_TIME), size="large")  # fmt: skip
    if reply is None:
        return None
    data = reply.data

    ground = next((g for g in (data.get("ground"), guess.get("ground")) if isinstance(g, str) and g in nets), None)

    def supply_of(raw: object) -> dict | None:
        if not isinstance(raw, dict) or not isinstance(raw.get("part"), str) or not isinstance(raw.get("net"), str):
            return None
        volts = _volts(raw.get("volts"))
        if raw["net"] not in on.get(raw["part"], ()) or raw["net"] == ground or volts is None:
            return None
        return {"part": raw["part"], "net": raw["net"], "volts": volts}

    supply = supply_of(data.get("supply")) or supply_of(guess.get("supply"))
    if ground is None or supply is None:
        return None
    regulators, taken = [], set()
    listed = data.get("regulators") if isinstance(data.get("regulators"), list) else []
    for raw in listed[:20]:
        if not isinstance(raw, dict) or not all(isinstance(raw.get(k), str) for k in ("ref", "in", "out")):
            continue
        ref, a, b, volts = raw["ref"], raw["in"], raw["out"], _volts(raw.get("volts"))
        if ref in taken or volts is None or a == b or ground in (a, b) or not {a, b} <= on.get(ref, set()):
            continue
        taken.add(ref)
        regulators.append({"ref": ref, "in": a, "out": b, "volts": volts})

    rails = [supply["volts"], *(r["volts"] for r in regulators)]
    facts = {"id": "", "parts": [{"ref": r, "value": _short(p.get("value")), "pads": []} for r, p in parts.items()],
             "nets": [{"name": n, "label": ""} for n in nets]
             + [{"name": "", "label": f"{v:g} V rail"} for v in rails]}  # fmt: skip
    # The volts are data the engine will use, so a job may repeat them.
    known = {"clues": [{"label": f"{v:g} V rail", "display": f"{v:g} V"} for v in rails]}
    jobs, raw_jobs = {}, data.get("jobs") if isinstance(data.get("jobs"), dict) else {}
    for ref, job in list(raw_jobs.items())[:250]:
        if ref not in parts or not isinstance(job, str):
            continue
        job = _short(job, 160).rstrip(".")
        if job and len(job.split()) <= _JOB_WORDS and check(job + ".", known, facts).ok:
            jobs[ref] = job[0].upper() + job[1:] + "."
    return {"ground": ground, "supply": supply, "regulators": regulators, "jobs": jobs, "source": reply.source}
