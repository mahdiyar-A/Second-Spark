# Benchmark: 700 hidden faults, 7 boards

![95.4% against 35.9%, in 5.7 answers instead of 12.2](img/show/results.webp)

[What was run](#what-was-run) · [Results](#results) · [By board](#by-board) · [Every kind of miss](#every-kind-of-miss) · [Why the simulation is not too kind](#why-the-simulation-is-not-too-kind) · [Two sets of faults](#two-sets-of-faults) · [Run it](#run-it)

**All results here are simulated.** They measure how well the fault finder reasons, not how it does on a bench full of real boards, which has not been tested yet.

## What was run

| | |
|---|---|
| Command | `python -m bench.run --split heldout --count 100` |
| Date | 25 December 2026, on commit `2d15fc9` |
| Boards | The 7 with hand-checked circuit facts |
| Faults | 700, one hidden per case, 100 per board |
| Full output | [benchmark/heldout-2026-12-25.txt](benchmark/heldout-2026-12-25.txt) |

A tenth of the cases hide a fault the engine has no entry for. There, *not solved* is the right answer.

## Results

Ranges are 95% Wilson intervals.

| | Second Spark | With the rule-based coach reading the complaint | Tests in random order | Rough bench |
|---|---|---|---|---|
| Right part named | **95.4%** (93.5 to 96.8) | 93.5% (91.3 to 95.2) | 35.9% (32.2 to 39.7) | 87.9% (85.2 to 90.3) |
| Right part ranked first | **98.9%** | 98.6% | 74.8% | 94.8% |
| Right part in the top three | **99.5%** | 99.2% | 90.6% | 98.3% |
| Confident and wrong | **0.4%** (0.1 to 1.3) | 0.6% (0.2 to 1.5) | 1.0% (0.5 to 2.0) | 2.7% (1.7 to 4.2) |
| Listed fault left unsolved | 4.1% | 5.9% | 63.0% | 9.2% |
| Unlisted fault correctly left unsolved | **100%** (94.8 to 100) | 100% | 100% | 98.6% |
| Answers needed, on average | **5.7** | 6.1 | 12.2 | 6.2 |

**A case takes 6 thousandths of a second** at the median to work through on the test machine, not counting the time to measure.

- **Random order** keeps the same engine and only replaces the planner. The gap is what choosing the right test is worth.
- **Rough bench** has three times the part drift and three times the slipped probes.
- **The rule-based coach** starts from a complaint in words, not from ticked signs, so a little is lost in the reading.

## By board

| Board | Parts | Right part named | Confident and wrong | Answers needed |
|---|---|---|---|---|
| Nano-style board | 31 | 98.9% | 0 of 100 | 5.7 |
| Uno-style board | 38 | 94.4% | 0 of 100 | 6.3 |
| ESP32 board | 29 | 97.8% | 0 of 100 | 5.9 |
| RP2040 board, Pico style | 58 | 95.6% | 0 of 100 | 5.1 |
| STM32 bench controller | 33 | 88.9% | 1 of 100 | 6.3 |
| STM32 mini controller | 28 | 96.7% | 1 of 100 | 5.8 |
| USB-C power board | 8 | 95.6% | 1 of 100 | 4.4 |

## Every kind of miss

29 of the 630 listed faults were not named. This is what they were:

| Real fault | Missed | Wrongly named | What makes it hard |
|---|---|---|---|
| Resistor broken or missing | 11 | 1 | Many sit on signal lines where a meter sees little change |
| Broken joint on a connector pin | 7 | 0 | Every pin has to be tried one by one |
| Capacitor shorted inside | 5 | 2 | Looks like a dead regulator, or like its neighbours on the same line |
| Wrong part fitted | 4 | 0 | The value is off, but not always enough to stand out |
| Regulator with no output | 2 | 0 | On the smallest board, few readings can confirm it |

## The three it got wrong

| Board | Real fault | It said |
|---|---|---|
| STM32 bench controller | C3 shorted inside | U1, the regulator |
| STM32 mini controller | C6 shorted inside | U1, the regulator |
| USB-C power board | R2 broken or missing | R1, its twin on the other USB-C contact |

The first two are the classic hard case: a shorted capacitor on a regulator's output looks a lot like a dead regulator. The other 26 misses ended as *not solved*, and in 22 of them the right part was already first on the list. All are in the full output.

## Why the simulation is not too kind

If the test bench were a copy of the engine's own model, the score would mean little. So the bench differs from what the engine expects ([backend/engine/bench.py](../backend/engine/bench.py)):

- Part values, supplies and regulators drift. Leakage through chips varies widely.
- The meter has noise, and its leads add a little resistance.
- Sometimes a probe misses the pad and reads nothing.
- Faults come in sizes the engine does not list. A "short" can be 0.2 Ω or 9 Ω.
- A cracked joint sometimes still conducts a little.

What it still shares with the engine is the circuit diagram. Real boards also have damage, corrosion and mistakes that no diagram shows, so expect them to be harder.

## Two sets of faults

- **Tune** is for development. The 90% bar for naming a part was chosen on it, and CI runs it on every push and fails if more than 3% of verdicts are confident and wrong.
- **Held-out** is only for publishing. Nothing in the engine is changed in response to it.

## Run it

```bash
python -m bench.run --split tune               # while developing
python -m bench.run --split tune --count 20    # a quick look
python -m bench.run --split tune --ai 5        # also compare live models, needs a key
```

Next: [how the engine reasons](FAULT_FINDING.md) · [try to beat it](DEMO.md)
