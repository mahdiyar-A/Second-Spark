"""What a part is for when nobody wrote it down: read from the name on the part and the lines it sits on."""

from __future__ import annotations

import re

from backend.engine.model import BoardModel

_NOTHING = re.compile(
    r"^(?:A chip|A button or a switch|A connector for other things|A part[^.]*|A light|A crystal|A fuse)\.?$", re.I
)
_CHIPS = tuple(
    (re.compile(p, re.I), job)
    for p, job in (
        (r"devkit|arduino[_ ](?:uno|nano|mega)", "The rows of pins where wires and other boards plug in."),
        (r"esp32|esp8266|esp-?12|wroom|wrover", "The main module. It runs your program and handles the wireless link."),
        (r"nrf5\d|cyw43|cc26", "The radio chip. It handles the wireless link."),
        (
            r"rp20\d\d|rp23\d\d|atmega|attiny|at?sam[de]\d|stm32|gd32|ch32|pic1\d|pic32|mk\d\dd|msp430|imxrt"
            r"|k210|efm32",
            "The main chip. It runs your program.",
        ),
        (
            r"cp210\d|ch34\d|ch910|ft23\d|ft2232|pl2303|mcp2221",
            "The USB chip. It lets the computer talk to the main chip.",
        ),
        (r"w25q|gd25|at25|mx25|is25|sst26|w25x", "The flash memory. It keeps the program when power is off."),
        (r"24lc|24c\d|at24|eeprom", "A small memory that keeps settings when power is off."),
        (r"aps\d{4}|psram|is66|ly68", "Extra working memory for the main chip."),
        (
            r"mcp7383|tp405\d|ltc405|bq2[1-5]\d|ip5306|axp\d|sgm4\d|mcp7387",
            "The battery charger. It fills a lithium cell from USB power.",
        ),
        (r"max1704|lc7092|bq27", "The battery gauge. It tells the main chip how full the cell is."),
        (r"dw01|fs8205|ap9101", "The battery guard. It cuts the cell off when it is too empty or shorted."),
        (
            r"prtr5v|usblc6|sp05|tpd\d|srv05|rclamp|esd",
            "Protection. It catches static sparks on the plug before they reach a chip.",
        ),
        (r"ws28\d\d|sk68\d\d|apa102|neopixel", "A colour light with its own tiny chip inside."),
        (r"drv8|tb6612|a4988|tmc2|l29[38]", "The motor driver. It switches the current that a motor needs."),
        (r"sx12[67]|rfm9|llcc68", "The LoRa radio."),
        (r"bme\d|bmp\d|sht\d|aht\d|dht\d|hdc\d|htu\d|si70", "A sensor for the air around it, such as temperature."),
        (r"mpu-?\d|lsm\d|icm-?\d|bno0|lis\d|adxl|bmi\d|qmi\d|mma8", "A motion sensor."),
        (r"max3421|usb2514|fe1\.1|gl85", "The USB hub or host chip."),
        (r"mcp2515|mcp2551|tja10|sn65hvd", "The CAN bus chip."),
        (r"max485|sp3485|sn75176|thvd", "The RS-485 chip, for long cables."),
        (r"txb01|txs01|74lvc|74hc|74ahc|bss138|sn74", "A logic chip that passes or shifts signals."),
        (r"^CR\d{4}|coin", "A coin cell. It keeps a clock or a memory alive while the main power is off."),
        (r"ts3usb|fsusb|sgm72", "A data switch. It sends the serial or USB lines one way or the other."),
        (r"ds3231|pcf85|rv-?\d{4}|mcp794", "The clock chip. It keeps the time."),
    )
)
_BUTTONS = (
    (
        re.compile(r"boot|gpio0$|io0$|qspi_ss|usb_boot", re.I),
        "The boot button. Hold it while the board restarts to load new code.",
    ),
    (re.compile(r"n?re?se?t|run$|\{?en\}?$|chip_pu", re.I), "The reset button. Press it to restart your program."),
)


def _own(net: str) -> bool:
    """A name somebody chose for a line, and not one KiCad made up."""
    return bool(net) and not re.match(r"^(?:Net-\(|unconnected)", net)


def _resistor(model: BoardModel, nets: list[str]) -> str:
    """The three things a lone resistor usually does: set a light, hold a line, or speak to a USB-C charger."""
    facts, power = model.facts, set(model.facts["power"])
    lights = [
        r
        for r, k in model.kinds.items()
        if k == "led" and {p.net for p in model.board.parts[r].pads} & set(nets) - power
    ]
    if lights:
        return f"Sets the current through the light {lights[0]}."
    cc = {facts["supply"].get("cc"), facts["supply"].get("cc_flipped")} - {None}
    if len(nets) == 1 and nets[0] in cc:
        way = "one way up" if nets[0] == facts["supply"].get("cc") else "the other way up"
        return f"Tells a USB-C charger to switch on its 5 V, when the plug is {way}."
    held = [n for n in nets if n not in power]
    if len(held) == 1 and _own(held[0]):
        return (
            f"Holds the {model.net_label(held[0]).split(',')[0]} line {'high' if len(nets) == 2 else 'low'} "
            f"until something drives it."
        )
    return ""


def job_of(model: BoardModel, ref: str) -> str:
    written = model.facts.get("jobs", {}).get(ref, "").strip()
    plain = model.kinds[ref] == "resistor" and re.match(r"Joins .+ to ", written)
    if written and not plain and not _NOTHING.match(written):
        return written
    part, kind = model.board.parts[ref], model.kinds[ref]
    nets = [n for n in dict.fromkeys(p.net for p in part.pads) if n and n != model.ground]
    if kind in ("chip", "other") or part.value.upper().startswith("ESP") or re.match(r"(?:U|IC|Q)\d", ref):
        if known := next((job for p, job in _CHIPS if p.search(part.value)), ""):
            return known
        named = [model.net_label(n).split(",")[0] for n in nets if _own(n)][:4]
        if kind == "chip" and named:
            return (
                f"A chip marked {part.value}. The drawing does not say what it does, but it joins {', '.join(named)}."
            )
    if kind == "resistor" and len(nets) in (1, 2):
        return _resistor(model, nets) or written
    if kind == "switch":
        short = [n.split("/")[-1].strip("~{}") for n in nets]
        if known := next((job for p, job in _BUTTONS if any(p.search(n) for n in short)), ""):
            return known
        if named := [model.net_label(n).split(",")[0] for n in nets if _own(n)][:2]:
            return f"A button or a switch on {' and '.join(named)}."
    if kind == "connector":
        named = [model.net_label(n).split(",")[0] for n in nets if _own(n)]
        if named:
            more = f" and {len(named) - 5} more" if len(named) > 5 else ""
            return f"A connector that brings out {', '.join(named[:5])}{more}."
    return written
