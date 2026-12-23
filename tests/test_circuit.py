"""Each expected number is worked out by hand in the comment beside it."""

import math

import pytest

from backend.engine.circuit import GND, Circuit, Led, Resistor, Source


def circuit(resistors=(), leds=(), sources=()):
    return Circuit(list(resistors), list(leds), list(sources))


FIVE = Source("USB", "in", 5.0, limit=1.5, ohms=0.1)
LDO = Source("REG", "out", 3.3, limit=1.0, vin="in", dropout=1.1, ohms=0.05)


def test_divider():
    c = circuit([Resistor("R1", "in", "mid", 1000), Resistor("R2", "mid", GND, 2000)], sources=[FIVE])
    assert c.solve().v("mid") == pytest.approx(3.333, abs=0.002)  # 5 * 2/3


def test_led_current():
    c = circuit([Resistor("R1", "in", "a", 1000)], [Led("D1", "a", GND, 1.9, 15)], [FIVE])
    assert c.solve().amps["D1"] == pytest.approx(0.003054, rel=0.01)  # (5 - 1.9) / 1015
    backwards = circuit([Resistor("R1", "in", "a", 1000)], [Led("D1", GND, "a", 1.9, 15)], [FIVE])
    assert backwards.solve().amps["D1"] == 0


def test_regulator_holds_its_output_and_takes_the_same_current_in():
    s = circuit([Resistor("LOAD", "out", GND, 33)], sources=[FIVE, LDO]).solve()
    assert s.v("out") == pytest.approx(3.295, abs=0.002)  # 3.3 - 0.1 A * 0.05
    assert s.amps["USB"] == pytest.approx(0.1, rel=0.01)  # 3.3 / 33, all of it through the regulator
    assert s.watts["REG"] == pytest.approx(0.17, abs=0.01)  # (4.99 - 3.295) * 0.1


def test_regulator_dropout():
    low = Source("USB", "in", 3.6, limit=1.5, ohms=0.1)
    s = circuit([Resistor("LOAD", "out", GND, 1000)], sources=[low, LDO]).solve()
    assert s.v("out") == pytest.approx(2.5, abs=0.01)  # 3.6 - 1.1


def test_short_after_the_regulator_hits_its_current_limit():
    s = circuit([Resistor("C1", "out", GND, 1.0)], sources=[FIVE, LDO]).solve()
    assert s.v("out") == pytest.approx(1.0, abs=0.01)  # 1 A limit * 1 ohm
    assert s.v("in") == pytest.approx(4.9, abs=0.01)  # 5 - 1 A * 0.1


def test_short_before_the_regulator_drags_the_supply_down():
    s = circuit(
        [Resistor("C1", "in", GND, 0.5), Resistor("LOAD", "out", GND, 100)], sources=[FIVE, LDO]
    ).solve()
    assert s.v("in") == pytest.approx(0.75, abs=0.01)  # 1.5 A limit * 0.5 ohm
    assert s.v("out") == pytest.approx(0, abs=0.01)


def test_ohmmeter():
    c = circuit(
        [Resistor("R1", "a", "b", 1000), Resistor("R2", "b", GND, 1000), Resistor("R3", "a", GND, 2000)],
        sources=[Source("REG", "a", 3.3, 1.0)],
    )
    meter = c.resistances()
    assert meter.between("a") == pytest.approx(1000, rel=1e-3)  # 2k beside 1k + 1k
    assert meter.between("a", "b") == pytest.approx(750, rel=1e-3)  # 1k beside 1k + 2k
    assert circuit([Resistor("R1", "a", "b", 10)]).resistances().between("a") == math.inf
