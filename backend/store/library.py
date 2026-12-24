"""The board library: open designs, read from their makers' own files and kept with their licence.

`index.json` holds what the shelf shows. A board itself is only opened when somebody picks it.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict
from functools import lru_cache
from pathlib import Path

from pydantic import TypeAdapter

from backend.board.parse import Board
from backend.engine.draft import describe
from backend.engine.model import BoardModel

from .own import read_pack

PREFIX = "lib-"
LIBRARY = Path(__file__).resolve().parents[2] / "library"
_board = TypeAdapter(Board)


@lru_cache
def index() -> tuple[dict, ...]:
    path = LIBRARY / "index.json"
    return tuple(json.loads(path.read_text("utf-8"))) if path.exists() else ()


@lru_cache
def _ids() -> frozenset[str]:
    return frozenset(card["id"] for card in index())


def has(board_id: str) -> bool:
    return board_id in _ids()


@lru_cache(maxsize=24)
def open_board(board_id: str) -> BoardModel:
    """The caller checks `has` first, so an id never becomes a path by itself."""
    if not has(board_id):
        raise KeyError(board_id)
    return model_from(kept(board_id), board_id)


def kept(board_id: str) -> dict:
    """The file of a board that `has` knows."""
    return json.loads((LIBRARY / f"{board_id.removeprefix(PREFIX)}.json").read_text("utf-8"))


def model_from(file: dict, board_id: str) -> BoardModel:
    board, plan = read_pack(file)
    about = file["about"]
    facts, faults = describe(board, plan)
    facts |= {
        "name": about["name"], "blurb": about["blurb"], "mask": about["mask"],
        "source": {"url": about["url"], "author": about["maker"], "licence": about["licence"],
                   "built": "Healthy readings are worked out from the published design, not measured on a real one."},
    }  # fmt: skip
    board = _board.validate_python({**asdict(board), "id": board_id, "name": about["name"]})
    return BoardModel(board, facts, faults)


# What a plug, a chip or a light is called by somebody who has not read the drawing.
_PLUGS = (
    (r"usb[_-]?c(?![a-z])|type-?c", "USB-C socket"),
    (r"usb[_-]?(?:b[_-]?)?micro|micro[_-]?usb", "micro USB socket"),
    (r"usb[_-]?(?:b[_-]?)?mini|mini[_-]?usb", "mini USB socket"),
    (r"usb[_-]?a(?![a-z])", "USB-A plug"),
    (r"usb[_-]?b(?![a-z_-]*(?:micro|mini))", "USB-B socket"),
    (r"jst[_-]ph|bat(?:t|tery)?(?:conn|holder|_)|batteryholder|\bbat\b|\bbatt|lipo|18650|cr2032", "battery plug"),
    (r"jst[_-]sh[^ ]*1x04|qwiic|stemma|sm04b-srss|bm04b-srss", "Qwiic plug"),
    (r"barrel|dc[_-]?jack", "barrel jack"),
    (r"terminalblock|screw[_-]?term|phoenix", "screw terminals"),
    (r"micro[_-]?sd|sd[_-]?card|tf[_-]?card", "SD card slot"),
    (r"u\.?fl|ipex|coaxial|\bsma\b", "antenna plug"),
    (r"rj45|ethernet", "network socket"),
    (r"hdmi", "HDMI socket"),
    (r"audiojack|jack_3\.5|trrs", "headphone socket"),
)  # fmt: skip
_CHIPS = (
    (r"esp32|esp8266|esp-?12|nrf5|cyw43|rp2040.?w|wroom|wrover", "WiFi or Bluetooth"),
    (r"sx127|sx126|rfm9|lora", "LoRa radio"),
    (r"mcp7383|tp4056|ltc405|bq2[1-5]|ip5306|axp\d|sgm4", "battery charger"),
    (r"ws2812|neopixel|sk6812|apa102", "colour lights"),
    (r"drv8|tb6612|a4988|tmc2|l293|l298", "motor driver"),
    (r"bme\d|bmp\d|sht\d|aht\d|dht\d|hdc\d", "weather sensor"),
    (r"mpu-?\d|lsm\d|icm-?\d|bno0|lis\d|adxl|bmi\d", "motion sensor"),
    (r"ssd13|sh1106|oled|st77", "display"),
    (r"w25q|gd25|at25|mx25|is25", "flash memory"),
    (r"mcp2515|mcp2551|tja10|sn65hvd|\bcan\b", "CAN bus"),
    (r"max485|sp3485|rs-?485", "RS-485"),
)  # fmt: skip
_PLUGS, _CHIPS = (tuple((re.compile(p, re.I), word) for p, word in table) for table in (_PLUGS, _CHIPS))
_COLOURS = re.compile(r"\b(red|green|blue|yellow|orange|white|amber|pink)\b", re.I)


def words_of(model: BoardModel) -> list[str]:
    """What somebody might ask for: "USB-C socket", "battery charger", "ESP32-WROOM-32E", "2 buttons", "3.3 V"."""
    kinds, jobs, out = model.kinds, model.facts.get("jobs", {}), []
    parts = list(model.board.parts.values())
    for p in parts:
        kind, said = kinds[p.ref], f"{p.ref} {p.value} {p.footprint}"
        if kind == "connector":
            out += [word for pattern, word in _PLUGS if pattern.search(said)][:1]
            out += [word for pattern, word in _CHIPS if pattern.search(p.value)]
            wires = " ".join(pad.net or "" for pad in p.pads)
            if re.search(r"SDA", wires, re.I) and re.search(r"SCL", wires, re.I):
                out.append("I2C header")
        elif kind in ("chip", "regulator", "other") and re.search(r"[A-Za-z].*\d|\d.*[A-Za-z]", p.value):
            out += [p.value, *(word for pattern, word in _CHIPS if pattern.search(p.value))]
        elif kind == "led":
            colour = _COLOURS.search(f"{p.value} {jobs.get(p.ref, '')}")
            out.append(f"{colour[1].lower()} light" if colour else "light")
        elif kind in ("fuse", "crystal"):
            out.append(kind)
    if any("CC1" in n.upper() for n in model.board.nets) and "USB-C socket" not in out:
        out.append("USB-C socket")
    slides = [
        p for p in parts if kinds[p.ref] == "switch" and re.search(r"spdt|dpdt|slide|dip", p.value + p.footprint, re.I)
    ]
    buttons = sum(kinds[p.ref] == "switch" for p in parts) - len(slides)
    out += ["slide switch"] * bool(slides)
    if buttons:
        out.append("1 button" if buttons == 1 else f"{buttons} buttons")
    rails = {r["volts"] for r in model.facts["regulators"].values() if r.get("volts")}
    out += [f"{v:g} V" for v in sorted(rails)]
    return list(dict.fromkeys(w.strip()[:40] for w in out if w.strip()))[:60]
