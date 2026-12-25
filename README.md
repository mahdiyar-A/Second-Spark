<div align="center">

<img src="docs/img/icon.svg" width="112" height="112" alt="Second Spark logo: a numeral 2 drawn as a broken circuit trace, with a spark jumping the gap" />

# Second Spark

**Your board stopped working. Find the part that failed.**

Tell it what happened, touch your meter where it points, and watch the list of suspects shrink to one part.<br>
Then it shows you how to fix it, and which reading proves the fix worked.

[![CI](https://github.com/mahdiyar-A/Second-Spark/actions/workflows/ci.yml/badge.svg)](https://github.com/mahdiyar-A/Second-Spark/actions/workflows/ci.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)
![React 19](https://img.shields.io/badge/react-19-149ECA?logo=react&logoColor=white)
![Boards](https://img.shields.io/badge/board%20library-166-0e5a45)
![Tests](https://img.shields.io/badge/tests-1%2C972-2ea44f)
![Models](https://img.shields.io/badge/AI-free%20tier%20%26%20open%20weights-f6ae1c)
![License: MIT](https://img.shields.io/badge/license-MIT-14212a)

### [Open the live bench](https://second-spark-blue.vercel.app)

[The problem](#the-problem) · [How it works](#how-it-works) · [What makes it different](#what-makes-it-different) · [Features](#features) · [Results](#results) · [Run it](#run-it-yourself) · [Docs](#documentation)

<br />

<img src="docs/img/demo.gif" alt="A repair from start to finish: the suspects shrink from 27% to over 99% as readings come in, the regulator is named, swapped and measured again" width="100%" />

<sub>A fault from start to finish on an ESP32 board. Five answers, one part, and a reading that proves the repair.</sub>

</div>

---

## The problem

A board dies. The part that failed often costs a few cents. The board goes in the bin anyway, because **nobody can tell which part it was**.

Finding it is a skill most people never get to learn. You need to know where to put the probes, what a healthy board would read there, and what it means when yours reads something else. Without that, a multimeter is a box that shows numbers.

- The world threw away **62 million tonnes** of electronics in 2022, and only **22.3%** was documented as properly collected and recycled ([UN Global E-waste Monitor 2024](https://unitar.org/about/news-stories/press/global-e-waste-monitor-2024-electronic-waste-rising-five-times-faster-documented-e-waste-recycling)).
- At community repair events, where volunteers know what they are doing, **53%** of electronic products get fixed on the day ([Open Repair Alliance data, via PIRG](https://pirg.org/edfund/?p=14667)).

What people reach for today does not close the gap:

| What you try | Why it falls short |
|---|---|
| A search or a forum | Somebody else's board, somebody else's fault, and an answer three days later |
| A general chatbot | Has never seen your circuit. It makes up part numbers and voltages, and sounds just as sure when it is wrong |
| The schematic | Tells you how the board is wired, not where to measure or what your reading means |
| Swapping parts until it works | Slow, costs money, and each swap can break something else |

The longer version is in [docs/PROBLEM.md](docs/PROBLEM.md).

## How it works

**The AI listens and explains. The circuit and your meter decide.**

1. **Find your board.** Pick one of 166, upload its design file, show a photo, or write down what you can see.
2. **Say what happened.** *"The light is on but my code won't run. 3.3 V reads 0.1 V."* Your words become signs and readings, and you confirm each one.
3. **Measure where it points.** It shows the exact pad, the meter setting, and what a healthy board reads there. Each next test is the one expected to tell you the most for the least effort and risk.
4. **Watch the suspects shrink.** Every reading moves every part up or down. A part is named only when the readings support it, and if they do not, it says so.
5. **Fix it and prove it.** What to order, which way round it goes, how to swap it, and the readings to take again. A swap that did not help counts as evidence too.

<table>
  <tr>
    <td width="50%"><img src="docs/img/listen.webp" alt="A complaint in plain words turned into one sign and two readings to confirm" /><br /><sub><b>Say it in your own words.</b> Nothing counts until you tick it.</sub></td>
    <td width="50%"><img src="docs/img/bench.webp" alt="The 3.3 V rail reads 0.10 V and the regulator rises to 80%" /><br /><sub><b>One reading, one answer.</b> 0.10 V on the 3.3 V rail, and the regulator jumps to the front.</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/img/mend.webp" alt="A work card for replacing the regulator, with the part to order and the checks to do first" /><br /><sub><b>The work card.</b> What to check first, what to order, which way round it goes.</sub></td>
    <td width="50%"><img src="docs/img/casefile.webp" alt="A closed case file showing the readings before and after the swap" /><br /><sub><b>The case file.</b> 0.10 V before, 3.29 V after. That is the proof.</sub></td>
  </tr>
</table>

## What makes it different

**It solves your circuit instead of guessing about it.** Second Spark reads the board's design file, builds an electrical model of it, and solves it, healthy and with each likely fault. So it knows what *this* pad on *this* board should read, and what it would read if *that* capacitor were shorted.

**The AI is not allowed to decide.** A language model never names the faulty part. Its reading of your complaint can shift a suspect by a factor of two at most, and your measurements outweigh that quickly.

**Every AI sentence is checked before you see it.** Code compares part names, line names, numbers and accusations with the board and your readings. A sentence that does not match is thrown out, and the app says why. There is a button to try fooling it yourself:

<div align="center">
<img src="docs/img/checker.webp" alt="The claim that the 3.3 V rail reads 7.2 V is stamped Rejected, because no reading in this case has that voltage" width="820" />
</div>

**It works with no AI at all.** Every AI job has a rule-based version behind it. If no model answers, the repair goes on. Only reading a photo needs one.

**It knows when to stop.** One part of the probability is always kept for "something not on the list". When the tests cannot settle it, the answer is *not solved*, along with who is still in the running.

**Safety is never generated.** Warnings about batteries, burning smells and shorts are fixed text that comes first and that no model may reword. Mains-powered devices are refused.

## Features

**Get your board on the bench**
- **A library of 166 real open designs** with 4,532 parts and 7,805 places to put a probe. Uno and Nano styles, ESP32, RP2040, STM32, Adafruit, SparkFun, Olimex and more.
- **Search by description.** *"the small blue one with USB-C that charges a battery"*.
- **Upload a design file:** KiCad, Eagle, EasyEDA, IPC-D-356 (Altium and others) or plain-text boardview.
- **Show it a photo.** It reads the markings, names the likely boards, and starts a map if none fits.
- **No file, no photo?** Write down the plug, regulators and chips you can see, and it becomes a map to measure against.

**Find the fault**
- **A drawn board, not a list.** Every part and pad is where it really is, with a loupe, both sides, and probes that point to the spot.
- **Suspects with odds** that update on every reading, and the evidence for and against each one.
- **The next best test**, with the reason it was picked. Or choose your own.
- **Compare two boards.** One works, one does not? Read the same spots on both and see where they differ. No design file needed.

**Ask and learn**
- **Ask anything about this board.** Answers carry numbered sources that light up the part they mean. Published questions on Electronics Stack Exchange can be searched too.
- **What if a part fails?** Break any part on a simulated twin and see every reading, line and light that changes.
- **Hide a fault for a friend** and send them the link.
- **Three demos** on real designs, if you have no broken board at hand.

**Fix it and keep the record**
- **Work cards** for your exact part and the tools you own, with an *I am stuck* button on every step.
- **Swap and retest**, with before and after side by side.
- **Versions.** Every step is saved, so you can go back and try another idea.
- **Correct the board** when your part value or healthy range differs from the design.
- **A printable report** of what was measured, what was found and what was ruled out.
- **Keyboard first**, works on phones, and has a hands-free mode that reads steps aloud and takes spoken readings.

<table>
  <tr>
    <td width="50%"><img src="docs/img/library.webp" alt="The drawer of 166 boards, sorted by kind and drawn to scale" /><br /><sub><b>The drawer.</b> 166 boards, drawn to scale from their own design files.</sub></td>
    <td width="50%"><img src="docs/img/whatif.webp" alt="The regulator fails on a simulated twin: the 3.3 V rail collapses while the power light stays on" /><br /><sub><b>What if?</b> The regulator is dead and the power light is still on. That light runs from 5 V.</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/img/ask.webp" alt="An answer about the regulator with numbered sources" /><br /><sub><b>Ask.</b> The numbers come from this board's solved circuit, and each one has a source.</sub></td>
    <td width="50%"><img src="docs/img/compare.webp" alt="Two boards measured at the same five spots, with a short found on one" /><br /><sub><b>Compare.</b> A working board is the only reference you need.</sub></td>
  </tr>
</table>

Every feature in detail: [docs/FEATURES.md](docs/FEATURES.md).

## Results

700 random faults were hidden on 7 simulated boards: 630 it could name, and 70 it had never been told about. It had to work each one out by asking for readings, from a meter with noise, part tolerances and slipped probes.

| | Second Spark | Same engine, tests in random order |
|---|---|---|
| **Named the right part** | **95.4%** | 35.9% |
| **Confident and wrong** | **0.4%** | 1.0% |
| **Readings needed** | **5.7** | 12.2 |

With three times the noise and slips, it still names the right part 87.9% of the time. On all 70 faults it had never been told about, it correctly refused to name a part.

These faults are simulated, and healthy values are calculated from each design rather than measured. It has not been used on a real broken board yet. The method, the per-board numbers and every miss are in [docs/BENCHMARK.md](docs/BENCHMARK.md).

## Architecture at a glance

```mermaid
flowchart LR
    F["Design file, photo,<br/>or your own notes"] --> G["Board graph<br/>parts, pads, lines"]
    G --> C["Circuit solver<br/>healthy and faulty"]
    C --> E["Fault finder<br/>odds for every part"]
    M["Your meter"] -->|reading| E
    E -->|next best test| M
    E --> V{"Enough<br/>evidence?"}
    V -->|yes| R["Work card,<br/>swap, retest"]
    V -->|no| N["Not solved,<br/>who is left"]
    W["Your words"] --> L["Language model<br/>or fixed rules"]
    L -->|small hint| E
    E -->|facts| L
    L --> K["Checker"]
    K -->|only what holds up| S["Your screen"]
```

The engine never imports the AI code, and a test enforces it. Python and FastAPI on the server, with NumPy for the solver and no other maths or AI framework. React and hand-drawn SVG in the browser. Details in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Run it yourself

You need Python 3.11+ and Node 22. No key and no account.

```bash
git clone https://github.com/mahdiyar-A/Second-Spark.git
cd Second-Spark
pip install -e '.[dev]'
(cd web && npm ci && npm run build)
uvicorn backend.api.routes:app --port 8000
```

Open <http://localhost:8000>. To add a language model, set one free key, such as `GROQ_API_KEY`, before you start the server. Every option is in [docs/RUNNING.md](docs/RUNNING.md).

```bash
pytest -q                          # 1,828 server tests
(cd web && npm run check)          # types, lint and 126 interface tests
python -m bench.run --split tune   # the fault-finding benchmark
```

## Documentation

| Document | What is inside |
|---|---|
| [PROBLEM.md](docs/PROBLEM.md) | Why boards get thrown away, who this is for, and what it deliberately leaves out |
| [FEATURES.md](docs/FEATURES.md) | Every feature and how it behaves |
| [DEMO.md](docs/DEMO.md) | A guided five-minute tour of the live site, with what to type |
| [ARCHITECTURE.md](docs/ARCHITECTURE.md) | The system, a request from start to finish, storage, and the full module map |
| [FAULT_FINDING.md](docs/FAULT_FINDING.md) | The solver, the odds, how the next test is picked, and the rules for a verdict |
| [AI.md](docs/AI.md) | What the models do, what they may not do, how sentences are checked, and what leaves your machine |
| [BENCHMARK.md](docs/BENCHMARK.md) | Method, results per board, and the misses |
| [API.md](docs/API.md) | All 41 endpoints |
| [RUNNING.md](docs/RUNNING.md) | Setup, settings, keys, tests and deployment |
| [Board library](library/README.md) | All 166 boards with maker, source and licence |

## Project layout

```
backend/
  board/       Reads KiCad, Eagle, EasyEDA, IPC-D-356 and boardview files
  engine/      Circuit solver, fault odds, next test, verdict, repair. No AI in here
  ai/          Model router, checker, rule-based fallbacks, photo and plain-language reading
    lookup/    Answers questions about one exact board, with sources
  api/         HTTP routes
  store/       Cases, the board library, and boards people bring
web/           The bench: React, hand-drawn SVG boards, no UI kit
boards/        7 boards with hand-checked circuit facts and fault lists
library/       159 more open designs, each with its source and licence
bench/         The fault-finding benchmark
tests/         Server tests
docs/          Everything in the table above
```

## License

The code is [MIT](LICENSE). The board designs belong to their makers and keep their own open licences, listed in [boards/](boards/README.md) and [library/](library/README.md). That includes the drawings of them in the screenshots.
