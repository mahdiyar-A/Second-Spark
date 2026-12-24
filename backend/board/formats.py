"""Take in any design file the bench can read. What it is, is decided by what is in it, not by its name."""

from __future__ import annotations

import re

from .parse import MAX_BYTES, Board, BoardError, Pad, Part, parse_board

KICAD, EAGLE, EASYEDA, IPC356, BOARDVIEW = "KiCad", "Eagle", "EasyEDA", "IPC-D-356", "Boardview"
WANTED = "Bring a KiCad, Eagle or EasyEDA board, an IPC-D-356 netlist, or a boardview file."


def sniff(text: str) -> str | None:
    head = text[:6000].lstrip("\ufeff \t\r\n")
    if re.match(r"\(\s*kicad_pcb\b", head):
        return KICAD
    if re.search(r"<eagle\b", head):
        return EAGLE
    if head.startswith("{") and re.search(r'"(head|shape|canvas|layers)"', text[:200_000]):
        return EASYEDA
    if "BVRAW_FORMAT_1" in head or ("str_length:" in text and "var_data:" in text):
        return BOARDVIEW
    if re.search(r"^3[0-9]7.{35}A\d\dX[+\- ]\d{6}Y", text, re.M):
        return IPC356
    return None


def read(sent: str | bytes, filename: str = "", board_id: str = "own", name: str = "") -> Board:
    text = sent.decode("utf-8", "replace") if isinstance(sent, bytes) else sent
    if len(text) > MAX_BYTES:
        raise BoardError("This file is larger than 10 MB. Export a smaller board and try again.")
    text = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    name = name or "Your board"
    kind = sniff(text)
    if kind is None:
        raise BoardError(_why_not(text, filename))
    try:
        if kind == KICAD:
            parse = parse_board
        elif kind == EAGLE:
            from .eagle import parse_eagle as parse
        elif kind == EASYEDA:
            from .easyeda import parse_easyeda as parse
        elif kind == IPC356:
            from .ipc356 import parse_ipc356 as parse
        else:
            from .boardview import parse_boardview as parse
        return parse(text, board_id, name)
    except BoardError:
        raise
    except (ValueError, KeyError, IndexError, TypeError, AttributeError, RecursionError, ImportError,
            ArithmeticError) as err:
        raise BoardError(f"This looks like a file from {kind}, but it is damaged or cut short.") from err


def _why_not(text: str, filename: str) -> str:
    end = filename.rpartition(".")[2].lower() if "." in filename else ""
    head = text[:3000].lstrip("\ufeff \t\r\n")
    if head.startswith("PK\x03\x04") or end in ("zip", "rar", "7z", "gz"):
        return f"That is a packed folder. Unpack it first. {WANTED}"
    if head.startswith("%PDF") or end == "pdf":
        return ("That is a PDF. It shows the circuit to people, but it does not hold the connections in a form that "
                "can be worked out. Use “I only have the board” instead.")  # fmt: skip
    if re.search(r"%FS[LT]A|^G04|%MO(MM|IN)\*%|^M48\b", head, re.M):
        return ("That is a Gerber or drill file for the factory. It holds the copper shapes, but not the names of the "
                f"parts. {WANTED}")  # fmt: skip
    if head.startswith("(kicad_sch") or end in ("kicad_sch", "sch", "schdoc"):
        return "That is the schematic, the drawing of the circuit. The board is in a separate file next to it."
    if end == "pcbdoc":
        return ("That is an Altium board. Altium can save it as IPC-D-356: choose File, Fabrication Outputs, Test "
                "Point Report, and tick IPC-D-356A. Then bring that file.")  # fmt: skip
    if head.startswith("#\xe2") or head.startswith("#\ufffd"):
        return ("This boardview file is scrambled. Open it in OpenBoardView or ask for a plain text version, one that "
                "starts with str_length.")  # fmt: skip
    return f"This does not look like a board design. {WANTED}"


# ---- files that name the parts but not their shapes

_BY_NAME = (
    (r"R[A-Z]?\d", "R_0", 2), (r"C[A-Z]?\d", "C_0", 2), (r"LED\d", "LED_", 2), (r"FB\d", "L_0", 2),
    (r"FU?S?\d", "Fuse", 2), (r"SW?\d|BTN\d|KEY\d", "SW_", 0),
    (r"J\d|P\d|CN\d|CON\d|USB\d|X\d|JP\d|H\d|BAT\d|VBUS", "Conn_", 0),
)  # fmt: skip


def shape_from(ref: str, pins: int) -> str:
    """What sort of part a reference such as R12 stands for. Every design program follows this custom."""
    for pattern, shape, most in _BY_NAME:
        if re.match(pattern, ref, re.I) and (not most or pins <= most):
            return shape
    return ""


def by_shape(pads: list[Pad]) -> str:
    return "back" if pads and all(p.side == "back" for p in pads) else "front"


def edge_around(parts: dict[str, Part], warnings: list[str], vias: list = ()) -> list[tuple[float, float]]:
    """A plain edge for files that have none, so that the board can be drawn as a board."""
    warnings.append("The edge of the board is not in this file. The one you see is drawn around the parts.")
    x1, y1 = (min([p.bbox[i] for p in parts.values()] + [v[i] for v in vias]) - 1.5 for i in (0, 1))
    x2, y2 = (max([p.bbox[i + 2] for p in parts.values()] + [v[i] for v in vias]) + 1.5 for i in (0, 1))
    return [(x1, y1), (x2, y1), (x2, y2), (x1, y2), (x1, y1)]


def number(text: str) -> float:
    return float(text or 0)
