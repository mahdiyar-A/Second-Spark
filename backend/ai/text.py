"""Reading text safely: undo look-alike letters, and find every number that carries a unit."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

# Letters from other alphabets that look like Latin ones. Ω and µ are real units, so they stay.
_LOOKALIKES = dict(
    zip(
        "АВЕЅІЈКМНОРСТУХԜаеѕіјорсухԁԛԝһѵгп" + "ΑΒΕΖΗΙΚΜΝΟΡΤΥΧαινορτυχ" + "ƖǀıɡⲟՕօՍս",
        "ABESIJKMHOPCTYXWaesijopcyxdqwhvrn" + "ABEZHIKMNOPTYXaivoptux" + "IligoOoUu",
        strict=True,
    )
)
_LOOKALIKES |= {"μ": "µ", "½": ".5", "¼": ".25", "¾": ".75", "⁄": "/", "∞": " infinite "}
_LOOKALIKES |= dict.fromkeys("‘’ʼ′`´", "'") | dict.fromkeys("“”″«»", '"')
_LOOKALIKES |= dict.fromkeys("‐‑‒–—―−﹣", "-") | dict.fromkeys("․‧·∙", ".")


@dataclass(frozen=True)
class Folded:
    """Plain text, plus where each of its characters came from in the original."""

    text: str
    original: str
    at: tuple[int, ...]

    def span(self, start: int, end: int) -> str:
        if start >= end or not self.at:
            return ""
        return self.original[self.at[start] : self.at[min(end, len(self.at)) - 1] + 1]


def fold(original: str) -> Folded:
    out: list[str] = []
    at: list[int] = []
    for i, raw in enumerate(original):
        for ch in _LOOKALIKES.get(raw) or unicodedata.normalize("NFKD", raw):
            category = unicodedata.category(ch)
            if category in ("Cf", "Mn", "Me") or (category == "Cc" and ch not in "\n\t"):
                continue  # zero-width characters, accents and control codes
            for piece in _LOOKALIKES.get(ch, ch):
                out.append(" " if piece.isspace() and piece != "\n" else piece)
                at.append(i)
    return Folded("".join(out), original, tuple(at))


def unreadable(f: Folded) -> tuple[int, int] | None:
    """The first stretch of letters that are still not plain English after folding."""
    m = re.search(r"[^\W\d_a-zA-ZΩµ]+", f.text)
    return m.span() if m else None


# ---- numbers


@dataclass(frozen=True)
class Quantity:
    start: int
    end: int
    value: float
    unit: str  # V, Ω, A, F, Hz, W, %, °, s
    decimals: int = 0  # digits after the point as written
    step: float = 1.0  # size of one written unit in base units (0.001 for mV)
    glued: bool = False  # written like 3V3, which is usually a net name


_UNITS = {"zero": 0, "oh": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
          "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13,
          "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
          "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80,
          "ninety": 90}  # fmt: skip
_WORD = "|".join(sorted([*_UNITS, "hundred", "thousand", "million", "point", "half"], key=len, reverse=True))
NUMBER_WORDS = rf"(?:(?:minus\s+)?(?:a\s+)?(?:{_WORD})(?:[\s-]+(?:and\s+a\s+|and\s+)?(?:{_WORD}))*)"

_PREFIX = {"k": 1e3, "K": 1e3, "kilo": 1e3, "M": 1e6, "meg": 1e6, "mega": 1e6, "m": 1e-3, "milli": 1e-3,
           "u": 1e-6, "µ": 1e-6, "micro": 1e-6, "n": 1e-9, "nano": 1e-9, "p": 1e-12, "pico": 1e-12}  # fmt: skip
_NUM = r"(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+[.,]\d+|\.\d+|\d+)"
_LONG = (
    r"(?P<pre>kilo|mega|meg|milli|micro|nano|pico|[kKMmuµnp])?[\s-]?"
    r"(?:(?P<V>volts?|[Vv])|(?P<O>[Oo]hms?|OHMS?|Ω)|(?P<A>amp(?:ere)?s?|A)|(?P<F>farads?|F)"
    r"|(?P<Hz>hertz|[Hh][Zz])|(?P<W>watts?|W))"
)
_OTHER = (
    r"(?P<pct>%|percent|per\s+cent)|(?P<deg>°\s?[CF]?|degrees?(?:\s+(?:celsius|fahrenheit|[CF]))?)"
    r"|(?P<sec>seconds?|secs?|minutes?|mins?|hours?)|(?P<bare>k|K|M|meg|kilo|R|n|u|µ|p)"
)
_DIGITS = re.compile(
    rf"(?<![\w.])(?P<sign>[-+]\s?)?(?P<num>{_NUM})(?:\s*(?P<mul>hundred|thousand|million))?"
    rf"[\s-]?(?:{_LONG}|{_OTHER})(?![A-Za-z0-9Ω])"
)
_POINT = re.compile(
    rf"(?<![\w.])(?P<sign>[-+])?(?P<a>\d+)\s+point\s+(?P<b>\d+)[\s-]?(?:{_LONG}"
    rf"|{_OTHER})(?![A-Za-z0-9])"
)
_SPOKEN = re.compile(rf"\b(?P<num>{NUMBER_WORDS})[\s-]+(?:an?\s+)?(?:{_LONG}|{_OTHER})(?![A-Za-z0-9])", re.I)
_GLUED = re.compile(r"(?<![\w.])\+?(?P<a>\d{1,3})(?P<u>[kKMRrVvnuµp])(?P<b>\d{1,2})(?![A-Za-z0-9])")
_UNIT_FIRST = re.compile(
    rf"\b(?P<u>volts|voltage|ohms|resistance)\s*(?:is|was|=|:|of|reads|reading|at)?\s*(?:about\s+|around\s+)?"
    rf"(?P<num>{_NUM})(?![\w.,]*\d)(?!\s*(?:[kKMmµu]?(?:V|v|Ω|A)\b|k|K|M|R|%|volt|ohm|milli|kilo|mega"
    rf"|percent))",
    re.I,
)
_LOWER_END = re.compile(rf"(?<![\w.])(?P<num>{_NUM})\s*(?:-|to|and|or)\s*$")


def number(text: str) -> float:
    if re.fullmatch(r"\d{1,3}(,\d{3})+(\.\d+)?", text):
        return float(text.replace(",", ""))
    return float(text.replace(",", "."))


def words_to_number(text: str) -> float | None:
    words = [w for w in re.split(r"[\s-]+", text.lower().strip()) if w not in ("and", "a", "")]
    sign = 1
    if words and words[0] == "minus":
        sign, words = -1, words[1:]
    if not words:
        return None
    total, current, digits = 0.0, 0.0, None
    for w in words:
        if w == "point":
            if digits is not None:
                return None
            digits = ""
        elif digits is not None:
            if w not in _UNITS:
                return None
            digits += str(_UNITS[w])
        elif w == "half":
            current += 0.5
        elif w == "hundred":
            current = (current or 1) * 100
        elif w in ("thousand", "million"):
            total, current = total + (current or 1) * (1e3 if w == "thousand" else 1e6), 0.0
        else:
            current += _UNITS[w]
    return sign * (total + current + (float("0." + digits) if digits else 0.0))


def _unit(m: re.Match) -> tuple[str, float]:
    g = m.groupdict()
    scale = _PREFIX.get(g["pre"] or "", _PREFIX.get((g["pre"] or "").lower(), 1.0))
    for name, unit in (("V", "V"), ("O", "Ω"), ("A", "A"), ("F", "F"), ("Hz", "Hz"), ("W", "W")):
        if g[name]:
            # Nobody measures megavolts here: "MV" is a slip for mV.
            return unit, 1e-3 if scale == 1e6 and unit in "VAW" else scale
    if g["pct"]:
        return "%", 1.0
    if g["deg"]:
        return "°", 1.0
    if g["sec"]:
        return "s", {"m": 60.0, "h": 3600.0}.get(g["sec"][0].lower(), 1.0)
    bare = g["bare"]
    if bare == "R":
        return "Ω", 1.0
    scale = _PREFIX.get(bare) or _PREFIX[bare.lower()]
    return ("Ω" if scale >= 1e3 else "F"), scale


def quantities(text: str) -> list[Quantity]:
    """Every number with a unit in folded text, in base units, in order of appearance."""
    found: list[Quantity] = []

    def add(q: Quantity) -> None:
        if not any(q.start < o.end and o.start < q.end for o in found):
            found.append(q)

    for m in _GLUED.finditer(text):
        letter = m["u"]
        value = float(f"{m['a']}.{m['b']}")
        if letter in "Vv":
            add(Quantity(*m.span(), value, "V", len(m["b"]), glued=True))
        else:
            scale = 1.0 if letter in "Rr" else _PREFIX[letter]
            add(Quantity(*m.span(), value * scale, "Ω" if scale >= 1 else "F", len(m["b"]), scale, True))
    for m in _POINT.finditer(text):
        unit, scale = _unit(m)
        value = float(f"{m['a']}.{m['b']}") * (-1 if m["sign"] == "-" else 1)
        add(Quantity(*m.span(), value * scale, unit, len(m["b"]), scale))
    for m in _DIGITS.finditer(text):
        g = m.groupdict()
        glue = text[m.end("num") : m.end()]
        if (g["bare"] in ("R", "n", "u", "µ", "p", "M") or g["A"] == "A") and glue[:1] == " " and g["bare"]:
            continue
        unit, scale = _unit(m)
        scale *= {"hundred": 100.0, "thousand": 1e3, "million": 1e6}.get(g["mul"] or "", 1.0)
        value, decimals = number(m["num"]), len(re.split(r"[.,]", m["num"])[-1]) if "." in m["num"] else 0
        minus = (g["sign"] or "").strip() == "-"
        add(Quantity(m.start("num") if not minus else m.start(), m.end(), (-1 if minus else 1) * value * scale,
                     unit, decimals, scale))  # fmt: skip
        low = _LOWER_END.search(text[: m.start()])
        if low:  # "3.2 to 3.4 V": the first number borrows the unit
            add(Quantity(low.start("num"), low.end("num"), number(low["num"]) * scale, unit,
                         len(low["num"].partition(".")[2]), scale))  # fmt: skip
    for m in _SPOKEN.finditer(text):
        value = words_to_number(m["num"])
        # "one second" and "a half" are everyday words, not claims.
        if value is not None and not m.groupdict()["sec"] and not (m["bare"] and m["bare"] not in ("k", "kilo", "meg")):
            unit, scale = _unit(m)
            decimals = (
                len(re.split(r"\bpoint\b", m["num"], flags=re.I)[-1].split()) if "point" in m["num"].lower() else 0
            )
            add(Quantity(*m.span(), value * scale, unit, decimals, scale))
    for m in _UNIT_FIRST.finditer(text):
        unit = "V" if m["u"].lower().startswith("v") else "Ω"
        add(Quantity(m.start("num"), m.end("num"), number(m["num"]), unit, len(m["num"].partition(".")[2])))
    return sorted(found, key=lambda q: q.start)


def close(stated: Quantity, known: float) -> bool:
    """Same number, allowing for rounding: 0.21 may be written 0.2, but 3.3 may not become 3."""
    a, b = abs(stated.value), abs(known)
    if stated.unit == "V" and b < 0.02 and a < 0.02:
        return True
    if stated.unit == "%":
        return abs(a - b) <= 1.0
    if abs(a - b) <= 0.02 * max(a, b):
        return True
    if stated.unit in "VΩ" and a and abs(a - b) <= 0.1 * b:
        return abs(round(b / stated.step, stated.decimals) * stated.step - a) < 1e-9 * max(a, 1) and stated.decimals > 0
    return False


def show(value: float | str | None, unit: str) -> str:
    """The way a meter would show it."""
    if value is None:
        return "OL (open line)"
    if isinstance(value, str):
        return value
    if unit == "V":
        return f"{value:.2f} V"
    for limit, scale, suffix, digits in ((1e6, 1e6, "MΩ", 2), (1e4, 1e3, "kΩ", 1), (1e3, 1e3, "kΩ", 2)):
        if value >= limit * 0.9995:
            return f"{value / scale:.{digits}f} {suffix}"
    return f"{value:.1f} Ω" if value < 100 else f"{value:.0f} Ω"
