"""Everyday words for the same thing, put into the words the rules know. A warning must not hang on somebody's slang."""

from __future__ import annotations

import re

_SPILLED = re.compile(r"\b(?:spill\w*|spilt|drink|orange|apple|fruit|sticky|poured|glass|got\s+wet)\b", re.I)
# "I cleared the bridge", "the short is gone", but not "I cleared it and it still beeps"
CLEARED = re.compile(
    r"\b(?:cleared|removed|cleaned|fixed|got\s+rid\s+of|wicked)\b[^?]*\b(?:bridged?|blobs?|whiskers?|short)\b(?![^?]*\bstill\b)"
    r"|\b(?:bridge|blob|whisker|short)\s+(?:is|was|has\s+been)\s+(?:now\s+)?(?:cleared|removed|fixed|gone)\b(?![^?]*\bstill\b)",
    re.I,
)
_JUICE = (
    (re.compile(r"\bno\s+juice\b", re.I), "no power"),
    (
        re.compile(r"\bjuic(?:e|ing)\s+(?:(?:it|this|that|her|him|them|the\s+\w+)\s+)?(?:back\s+)?up\b", re.I),
        "charge it",
    ),
    (re.compile(r"\bjuicing\b", re.I), "charging"),
    (re.compile(r"\busb\s+juice\b", re.I), "usb charge"),
    (re.compile(r"\b(?:some|more|get|gets|getting|gives?|any)\s+juice\b", re.I), "get power"),
    (re.compile(r"\bjuice\s+(?:it|this|that)\b", re.I), "charge it"),
)
_SAME = (
    (re.compile(r"\bno\s+(?:power|juice)\s+(?=(?:on|at)\s+(?:the\s+)?[+\w.]*\d)", re.I), "no voltage "),
    (re.compile(r"\btop(?:ping)?\s+(?:(?:it|this|that|the\s+\w+)\s+)?(?:up|off)\b", re.I), "charge it"),
    (
        re.compile(
            r"\b(?:chuck|shove|slap|whack|lob|sling|stick|bung|jam|pump|throw|zap)(?:ing)?\s+(?=(?:it\s+with\s+)?\d+(?:\.\d+)?\s?v)",
            re.I,
        ),
        "connect ",
    ),
    (re.compile(r"(?<=\dv) (?:at|in|up) (?=the\b|\w*V)", re.I), " to "),
    (re.compile(r"\b(do|does|did|is|was|are|wo|ca|could|would|should|have|has)nt\b", re.I), r"\1n't"),
)


def plain(text: str) -> str:
    for pattern, word in (() if _SPILLED.search(text) else _JUICE) + _SAME:
        text = pattern.sub(word, text)
    return text


__all__ = ["CLEARED", "plain"]
