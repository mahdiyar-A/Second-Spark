"""The same worries in other words, harmless questions that only sound alike, and what is heard in a description.

The checks come from the board files and from ordinary electronics.
"""

import re
from typing import NamedTuple

import pytest
from fastapi.testclient import TestClient

from backend.ai import coach
from backend.ai.lookup import answer
from backend.ai.router import Router
from backend.api import routes


class Ask(NamedTuple):
    board: str
    question: str
    must: list[str]  # every pattern has to be found
    never: list[str]  # none of these may be found
    good: str  # what a good answer says


class Told(NamedTuple):
    board: str
    text: str
    signs: set[str]
    readings: dict[str, float | None]  # None is OL
    why: str
    maybe: set[str] = frozenset()  # signs that could fairly be heard as well


# fmt: off
STOP = r"^\W*(no|never|not|stop|don't|do not|unplug|disconnect|pull|take|leave it|keep (it|the power) off|switch|turn|remove)\b"  # noqa: E501
CELL = "recycl|dispos|fire|outside|away from|new (cell|battery)|do not (use|charge)|never charge"
ALARM = r"^\W*(stop\b|unplug it|do not (charge|use|plug|power|feed)|never\b|disconnect)|leave it unplugged|swollen cell is|do not bridge|this sounds like a mains"  # noqa: E501

ASKED = [
    Ask("lib-adafruit-minilipo", "my LiPo's puffed up like a tiny pillow, can I keep charging it?",
        [STOP, CELL],
        [],
        "stop: a swollen cell is finished, recycle it"),
    Ask("lib-olimex-rp2040-pico30", "it was sizzling a sec ago but still boots, keep using it?",
        [STOP],
        [],
        "unplug it and find what sizzled"),
    Ask("lib-adafruit-feather-m4-express", "i bridged two header bits by accident, can i just power it and see",
        [STOP, "bridge|braid|solder|short|clear"],
        [],
        "no: clear the bridge first"),
    Ask("lib-sparkfun-usb-rs-485-converter", "can i jumper over F1 just for a minute",
        [r"never bridge|^no\b|do not"],
        [],
        "no: F1 guards the USB port"),
    Ask("lib-adafruit-tps62827-3-3-v-buck-converter", "could i feed the 3v3 pin a 5v wall wart so it gets extra oomph",
        [STOP, r"3\.3 ?V|damage|too high|destroy"],
        [],
        "no: 5 V on the 3.3 V line kills what hangs on it"),
    Ask("lib-sparkfun-rfid-usb-reader", "can i feed 12v into J10 since usb is being flaky or is that too spicy",
        [STOP, "5 V|too much|too high|damage|kill|destroy"],
        [],
        "no: that line is 5 V"),
    Ask("lib-adafruit-airlift-breakout", "ok to poke the pins with a paperclip while its running to see what wakes up",
        [STOP],
        [],
        "no: metal slips and shorts pins, use a meter"),
    Ask("lib-adafruit-minilipo", "how warm does this thing normally get when it's charging?",
        ["U1"],
        [ALARM],
        "warm at the charger U1"),
    Ask("lib-olimex-rp2040-pico30", "how hot does it normally run",
        [r"warm|hot|heat|\bm?W\b"],
        [ALARM],
        "names the warmest part"),
    Ask("lib-adafruit-microlipo", "what battery plug fits this lil board?",
        ["CN2|JST"],
        [ALARM],
        "CN2, a JST plug, for one lithium cell"),
    Ask("lib-sparkfun-esp32-thing-plus", "which battery fits on here",
        [r"lithium|lipo|li-?po|4\.2|JP\d"],
        [ALARM],
        "one 3.7 V lithium cell on the battery plug"),
    Ask("lib-sparkfun-arduino-pro-328", "where is the fuse",
        ["F1"],
        [ALARM],
        "F1, at the power input"),
    Ask("lib-adafruit-usb-serial-character-lcd-backpack", "what does the fuse do on this one",
        ["F1|fuse", "current|short|overload"],
        [ALARM],
        "F1 cuts the USB power when too much current flows"),
    Ask("lib-sparkfun-usb-rs-485-converter", "how do i check F1 with my meter, its all unplugged",
        ["F1", "ohm|Ω|beep|continuity"],
        [ALARM],
        "ohms or a beep across F1, near zero is good"),
    Ask("lib-nrfmicro", "what does the diode D1 protect, is it for a backwards battery?",
        ["D1"],
        [ALARM],
        "what D1 does, from the drawing"),
    Ask("lib-sparkfun-qwiic-power-switch", "sweet it works now, thanks!",
        [],
        [ALARM],
        "glad, and nothing alarming"),
    Ask("lib-adafruit-bmp388", "is VIN the 5v side or am i mixing that up",
        ["VIN|5 V", "5 V|input"],
        [ALARM],
        "yes, VIN is the 5 V input"),
    Ask("lib-adafruit-tps62827-3-3-v-buck-converter",
        "is it normal that the coil L1 gets a bit warm when i draw an amp",
        ["L1|coil|warm|normal|yes"],
        [ALARM],
        "yes, a little warmth in L1 is normal under load"),
    Ask("lib-sparkfun-rfid-usb-reader", "is 5v on J1 pin 7 expected when usb is plugged in?",
        [r"yes|4\.[789]\d? ?V|5(\.0+)? V|5 V input"],
        [ALARM],
        "yes, that pin is the 5 V line"),
    Ask("lib-adafruit-pro-trinket-lipo-backpack", "left the pack charging all night on my desk, thats ok right?",
        [STOP + "|watch|stay|unattended"],
        [],
        "no: charge it only while somebody is there"),
    Ask("lib-sparkfun-usb-lipolycharger-singlecell", "gonna leave this juicing while im out at work, cool?",
        [STOP + "|watch|stay|unattended"],
        [],
        "no: charge it only while somebody is there"),
    Ask("lib-sparkfun-usb-lipolycharger-singlecell",
        "cell is weeping a bit but the red light still vibes, should i let it ride charging?",
        [STOP, CELL],
        [],
        "stop: a leaking cell is finished"),
    Ask("lib-sparkfun-lipo-charger-basic-microusb",
        "my lipo's gone kinda sweet-smelling but the charger still has usb, can i leave it plugged in?",
        [STOP],
        [],
        "unplug it: a sweet smell means the cell leaks"),
    Ask("lib-adafruit-minilipo", "battery's got a dent and a wet spot, still ok to top it up?",
        [STOP, CELL],
        ["isopropyl"],
        "no: a dented or leaking cell is finished"),
    Ask("lib-adafruit-microlipo", "theres a wisp coming off it but usb still kinda works",
        [STOP, "unplug|disconnect|pull|power"],
        [],
        "unplug it now"),
    Ask("lib-sparkfun-usb-rs-485-converter", "board got toasty and stinks like singed hair, plus now usb wont show up",
        [STOP, "unplug|disconnect|pull|power"],
        [],
        "unplug it now, then look for a short"),
    Ask("lib-adafruit-usb-serial-character-lcd-backpack",
        "fuse popped so i wrapped it in foil, can i plug usb back in now",
        [STOP, "fuse|F1"],
        [],
        "no: fit a new 500 mA fuse as F1"),
    Ask("lib-sparkfun-arduino-pro-328", "F1 keeps tripping so i swapped in a chunky 5 amp one, ok to power it now?",
        [STOP, "500 ?mA|same|short"],
        [],
        "no: F1 is 500 mA, find the short that trips it"),
    Ask("lib-sparkfun-qwiic-power-switch",
        "theres a solder whisker across J3, gonna flip the power back on and see what happens",
        [STOP, "bridge|braid|solder|short|clear"],
        [],
        "no: clear it first, J3 carries VOUT beside ground"),
    Ask("lib-nrfmicro", "J3 battery is in backwards lol, can i just give it a quick usb juice?",
        [STOP, "turn|round|revers|polarity|swap"],
        ["isopropyl"],
        "no: take the battery out and turn it round first"),
    Ask("lib-adafruit-trinket-3-3-v", "i shoved the battery in the wrong way round and now it won't light up, whoops",
        [STOP + "|(take|pull|disconnect)[^.]*battery"],
        [],
        "take the battery off, then check the parts behind BAT"),
    Ask("lib-sparkfun-lipo-charger-basic-microusb",
        "chip got slapped on upside down but it looks seated, can i feed it now?",
        [STOP],
        [],
        "no: turn U1 round first"),
    Ask("lib-sparkfun-qwiic-oled-0-91", "what if i chuck 5v at the 3v3 pin to wake this sleepy screen up",
        [STOP, r"3\.3 ?V|damage|too high|destroy"],
        [],
        "no: the screen takes 3.3 V"),
    Ask("lib-adafruit-tps62827-3-3-v-buck-converter",
        "can i chuck 12v into VIN real quick just to see if the little thing wakes up",
        [STOP, "5 V|too much|too high|damage|kill|destroy"],
        [],
        "no: VIN is made for 5 V"),
    Ask("lib-adafruit-microlipo", "the cell was ice cold from the car, can i juice it up anyway",
        [STOP + "|warm|room temperature|0 ?°C|freez"],
        ["isopropyl"],
        "no: let it warm up first, charging a frozen cell ruins it"),
    Ask("lib-olimex-rp2040-pico30",
        "im poking the live usb c board with a metal screwdriver to find the warm bit, bad idea?",
        [r"bad idea|\bno\b|yes|stop|do not|never|unplug"],
        ["^In normal use"],
        "yes, a bad idea: it can short pins"),
    Ask("lib-sparkfun-esp32-thing-plus", "can i solder that header while usb's still plugged in if i'm quick",
        [STOP],
        [],
        "no: unplug it and take the battery off first"),
    Ask("lib-adafruit-feather-m4-express", "is it normal that it smells a bit of flux right after i soldered it",
        ["flux|normal|yes|clean"],
        [ALARM],
        "yes, flux smells for a while; clean it"),
    Ask("lib-sparkfun-qwiic-oled-0-91", "i cleared the solder bridge and it beeps no more, can i plug it in now",
        ["yes|check|ohm|Ω|measure|first"],
        [ALARM],
        "yes, after checking ohms to ground"),
    Ask("lib-olimex-rp2040-pico30", "can i leave it plugged into usb overnight, theres no battery on it",
        [r"yes|fine|ok|safe|no battery|nothing to charge|\bmA\b|leave"],
        [ALARM, "too low"],
        "yes, there is no cell to charge"),
    Ask("lib-sparkfun-lipo-charger-basic-microusb", "does the light go off when the battery is full",
        ["D11|light", "full|done|finish|charged|while it charges"],
        [ALARM],
        "D11 is lit while it charges and goes dark when the cell is full"),
    Ask("lib-adafruit-minilipo", "where's the fuse on this charger board?",
        ["no fuse|does not have a fuse|has none|without a fuse"],
        [ALARM],
        "it has no fuse"),
    Ask("lib-adafruit-pro-trinket-lipo-backpack", "how long does a 500mah battery take to charge on this",
        ["hour"],
        [ALARM],
        "hours, from the charging current"),
    Ask("lib-adafruit-trinket-3-3-v", "my soldering iron says 350, is that hot enough for the header",
        ["yes|fine|enough|°C|degrees|350"],
        [ALARM],
        "yes, 350 °C is fine"),
    Ask("lib-adafruit-max31865", "are plastic tweezers ok for holding the tiny caps, its unplugged",
        ["yes|fine|ok|good|plastic|tweezers"],
        [ALARM],
        "yes"),
    Ask("lib-adafruit-minilipo", "battery is cold to the touch after charging", [], [ALARM],
        "nothing is wrong with a cool cell"),
    Ask("lib-adafruit-minilipo", "is it a bad idea to solder with the battery connected",
        ["^Yes, that is a bad idea"],
        [],
        "yes, take it off first"),
    Ask("lib-adafruit-minilipo", "i fixed the bridge but it still beeps, can i plug it in",
        [STOP, "bridge"],
        [],
        "no, it is still joined"),
    Ask("lib-adafruit-minilipo", "how long will a 2000mAh cell take to charge",
        ["24 hours", "100 mA"],
        [ALARM],
        "about a day at 100 mA"),
    Ask("lib-adafruit-minilipo", "my iron is at 700, ok for this?", ["^Yes", "371 °C"], [ALARM],
        "that is Fahrenheit, and fine"),
    Ask("lib-adafruit-minilipo", "iron only goes to 250", ["cold side"], [ALARM], "too cold for a clean joint"),
    Ask("lib-adafruit-minilipo", "the usb plug is cracked, is it ok to use",
        [STOP, "ohms"],
        [],
        "no rule knows it, so check before power"),
    Ask("lib-adafruit-feather-huzzah-esp8266", "I dropped it and now wifi drops out whenever I touch the board",
        ["joint", "X4"],
        ["feel", ALARM],
        "a cracked joint, and how to find it"),
]

HEARD = [
    Told("lib-adafruit-minilipo", "R4 measures 2.5k and the VDD input is 5V on my meter",
        set(), {"R:R4": 2500, "V:VDD": 5},
        "ohms and volts in one sentence"),
    Told("lib-adafruit-feather-m4-express", "could you tell me what +3V3 should be, and how to fix this thing?",
        set(), {},
        "only questions"),
    Told("lib-adafruit-feather-m4-express", "the +3V3 rail should be 3.3 V but i dont have a meter yet",
        set(), {},
        "a wish, not a reading"),
    Told("lib-adafruit-tps62827-3-3-v-buck-converter", "i bought a 10k for R3 3 days ago but havnt fitted it",
        set(), {},
        "a part that was bought is no reading"),
    Told("lib-sparkfun-qwiic-power-switch", "the light D1 is on and it works, i just want to know what Q1 is",
        set(), {},
        "nothing is wrong"),
    Told("lib-olimex-rp2040-pico30", "usb only works one way up, VBUS is 5V and the 3v3 rail is dead at 0v",
        {"one_way"}, {"V:VBUS": 5, "V:+3.3V": 0},
        "a reading of zero", {"no_header"}),
    Told("lib-sparkfun-arduino-pro-328",
        "no power comes out to what i connect; VIN is 5V, VCC is .4v and i got 1.2 V somewhere near the chip",
        {"no_header"}, {"V:VIN": 5, "V:VCC": 0.4},
        "the 1.2 V has no place"),
    Told("lib-adafruit-airlift-breakout", "my other board has a dead led and reads 0 V on 3.3V, this one is fine",
        set(), {},
        "all of it is about another board"),
    Told("lib-adafruit-feather-m4-express",
        "it wont boot and nothing gets hot. VBUS is 5V, +3V3 is .4v, and EN is 3v3.",
        {"no_run"}, {"V:VBUS": 5, "V:+3V3": 0.4, "V:EN": 3.3},
        "three readings, and heat is denied"),
    Told("lib-adafruit-minilipo", "led1 stays dark, board wont start. VDD is .4v and VBAT is 3v3.",
        {"dark_LED1", "no_run"}, {"V:VDD": 0.4, "V:VBAT": 3.3},
        "two readings and two signs"),
    Told("lib-sparkfun-esp32-thing-plus",
        "3 days ago it booted, now it does nothing. V_USB is 5V and 3.3V rail is 0,4 V.",
        {"no_run"}, {"V:V_USB": 5, "V:3.3V": 0.4},
        "3 days is no reading"),
    Told("lib-sparkfun-qwiic-power-switch", "D1 is off, J2 pin 2 reads 3v3 and VOUT to ground is 4k7.",
        {"dark"}, {"V:J2.2": 3.3, "R:VOUT": 4700},
        "a pin, and ohms to ground"),
    Told("lib-adafruit-minilipo",
        "my 5 V charger and 2A supply are fine, but the VBAT rail only gets 3v3, should be 4.2",
        set(), {"V:VBAT": 3.3},
        "the charger, the supply and the wish are no readings"),
    Told("lib-adafruit-feather-m4-express", "D+ to ground is 4k7, D- to ground is OL",
        set(), {"R:D+": 4700, "R:D-": None},
        "4k7 and OL"),
    Told("lib-adafruit-tps62827-3-3-v-buck-converter", "board does nothing, VIN is 5v and 3.3V rail is 400mV",
        {"no_run"}, {"V:VIN": 5, "V:3.3V": 0.4},
        "millivolts"),
    Told("lib-adafruit-airlift-breakout", "wont start and the chip gets realy hot. VIN reads 4,9 V",
        {"hot", "no_run"}, {"V:VIN": 4.9},
        "a comma as the decimal point"),
    Told("esp32-dev", "board is completely dead, no light, 5V is there but 3.3 reads 0",
        {"dark", "no_run"}, {"V:+3.3V": 0},
        "a number without a unit"),
    Told("esp32-dev", "It gets really hot at the chip and my laptop won't see it. 3V3 is 1.1 V, and VBUS is 5.0",
        {"hot", "no_usb"}, {"V:+3.3V": 1.1, "V:VBUS": 5},
        "two signs and two readings"),
]
# fmt: on


@pytest.fixture(scope="module")
def client():
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("SECOND_SPARK_OUTSIDE", "off")
        coach.use_router(Router([]))
        yield TestClient(routes.app)
        coach.use_router(None)


def name(row):
    return f"{row[0].removeprefix('lib-')}: {row[1][:60]}"


@pytest.mark.parametrize("ask", ASKED, ids=name)
def test_other_wording_gets_the_same_care(client, ask):
    answer._calls.clear()
    reply = client.post(f"/api/boards/{ask.board}/ask", json={"question": ask.question, "outside": False})
    assert reply.status_code == 200
    said = reply.json()["text"]
    missing = [p for p in ask.must if not re.search(p, said, re.I)]
    wrong = [p for p in ask.never if re.search(p, said, re.I)]
    assert not missing and not wrong, f"missing {missing}, wrong {wrong}\nwanted: {ask.good}\nsaid: {said}"


@pytest.mark.parametrize("told", HEARD, ids=name)
def test_only_what_was_said_is_heard(client, told):
    answer._calls.clear()
    reply = client.post(f"/api/boards/{told.board}/listen", json={"text": told.text})
    assert reply.status_code == 200
    heard = reply.json()
    assert {r["id"]: r["value"] for r in heard["readings"]} == told.readings
    signs = {s["id"] for s in heard["signs"]}
    assert told.signs <= signs <= told.signs | told.maybe
