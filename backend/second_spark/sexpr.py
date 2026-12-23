"""Minimal S-expression reader for KiCad files. Iterative, so deep files cannot blow the stack."""

from __future__ import annotations

import re
from typing import Iterator, Union

Node = Union[str, list]

_TOKEN = re.compile(r'\s*(?:(\()|(\))|"((?:[^"\\]|\\.)*)"|([^\s()"]+))', re.DOTALL)
_ESCAPE = re.compile(r"\\(.)", re.DOTALL)
_ESCAPES = {"n": "\n", "t": "\t", "r": "\r"}


class SexprError(ValueError):
    """The text is not a single well-formed S-expression."""


def parse(text: str) -> list:
    stack: list[list] = []
    root: list | None = None
    pos, end = 0, len(text.rstrip())
    while pos < end:
        match = _TOKEN.match(text, pos)
        if match is None:
            raise SexprError(f"unexpected character at offset {pos}")
        pos = match.end()
        opened, closed, quoted, bare = match.groups()
        if root is not None:
            raise SexprError(f"content after the end of the expression at offset {pos}")
        if opened:
            stack.append([])
        elif closed:
            if not stack:
                raise SexprError(f"unbalanced ')' at offset {pos}")
            done = stack.pop()
            if stack:
                stack[-1].append(done)
            else:
                root = done
        else:
            if not stack:
                raise SexprError("expected '(' at the start of the file")
            if quoted is not None:
                bare = _ESCAPE.sub(lambda m: _ESCAPES.get(m.group(1), m.group(1)), quoted)
            stack[-1].append(bare)
    if stack or root is None:
        raise SexprError("file ended before the expression was closed")
    return root


def children(node: list, tag: str) -> Iterator[list]:
    for item in node:
        if isinstance(item, list) and item and item[0] == tag:
            yield item


def child(node: list, tag: str) -> list | None:
    return next(children(node, tag), None)


def value(node: list, tag: str, default: str = "") -> str:
    """The first atom of a child, e.g. value(fp, "layer") for (layer "F.Cu")."""
    found = child(node, tag)
    if found is None or len(found) < 2 or isinstance(found[1], list):
        return default
    return found[1]
