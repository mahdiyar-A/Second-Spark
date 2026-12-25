<div align="center">

<img src="docs/img/icon.svg" width="112" height="112" alt="Second Spark logo: a numeral 2 drawn as a broken circuit trace, with a spark jumping the gap" />

# Second Spark

## The light is on. The board is dead. The light is lying.

**Second Spark finds the one part that killed your board, walks you through replacing it, and makes the meter prove it.**<br>
To hunt it down, all you need is a cheap multimeter.

[![CI](https://github.com/mahdiyar-A/Second-Spark/actions/workflows/ci.yml/badge.svg)](https://github.com/mahdiyar-A/Second-Spark/actions/workflows/ci.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)
![React 19](https://img.shields.io/badge/react-19-149ECA?logo=react&logoColor=white)
![Boards](https://img.shields.io/badge/board%20library-166-0e5a45)
![Tests](https://img.shields.io/badge/tests-1%2C972-2ea44f)
![Models](https://img.shields.io/badge/AI-free%20tier%20%26%20open%20weights-f6ae1c)
![License: MIT](https://img.shields.io/badge/license-MIT-14212a)

### [Open the live bench](https://second-spark-blue.vercel.app)

[Try these first](#eight-things-to-try-first) · [The problem](#a-few-cents-killed-it-the-whole-board-gets-binned) · [How it works](#dead-to-fixed-in-five-moves) · [The lie detector](#we-built-an-ai-then-we-built-a-lie-detector-for-it) · [Repair help](#it-does-not-leave-you-at-replace-u3) · [Features](#everything-it-can-do) · [Results](#it-finds-the-part) · [Run it](#run-it-yourself) · [Docs](#documentation)

<br />

<img src="docs/img/demo.gif" alt="A repair from start to finish: the suspects shrink from 27% to over 99% as readings come in, the regulator is named, swapped and measured again" width="100%" />

<sub>Five answers. One part. One reading that proves it. A simulated fault on a real ESP32 board design.</sub>

<br />

| 166 | 7,805 | 95.4% | 0.4% |
|:---:|:---:|:---:|:---:|
| real board designs, solved and ready | places it can send your probe | [right part named](#it-finds-the-part), in simulation | confident and wrong |

</div>

---

## Eight things to try first

<table>
  <tr>
    <td width="50%" valign="top"><img src="docs/img/show/photo.webp" alt="A photo of a board, the markings read from it, and three boards that match" /><br /><b>Snap a photo. It finds your board.</b><br />The AI reads the tiny print on the chips and pulls the boards that match. No match? The markings start a map of your board, and you fill in the rest.<br /><sub><a href="https://second-spark-blue.vercel.app">Try it</a>: <i>Show a photo</i>, then <i>Use a sample picture</i></sub></td>
    <td width="50%" valign="top"><img src="docs/img/show/say-it.webp" alt="One plain sentence turned into two signs and two readings, each with a tick box" /><br /><b>Say it like a human.</b><br />"The light is on but my code won't run." It turns that into signs and readings. You tick what is right.<br /><sub><a href="https://second-spark-blue.vercel.app/#board=esp32-dev">Try it</a>: <i>What is wrong with it?</i></sub></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><img src="docs/img/show/suspects.webp" alt="Three line-ups of suspects: the regulator goes from 27% to 98%" /><br /><b>Watch the suspects fall.</b><br />Every reading moves every part. The innocent sit down until one is left standing.<br /><sub><a href="https://second-spark-blue.vercel.app">Try it</a>: <i>Demos</i>, then keep pressing Enter</sub></td>
    <td width="50%" valign="top"><img src="docs/img/show/lie-detector.webp" alt="The claim that the 3.3 V rail reads 7.2 V is stamped Rejected" /><br /><b>We built an AI. Then a lie detector for it.</b><br />A made-up voltage, a part that is not there, a false accusation: rejected, with the reason.<br /><sub><a href="https://second-spark-blue.vercel.app">Try it</a>: open a demo, then <i>Test its checker</i></sub></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><img src="docs/img/show/kill-a-part.webp" alt="The regulator fails on a simulated twin and the 3.3 V rail goes dark while the light stays on" /><br /><b>Kill any part. See what goes dark.</b><br />Break it on a simulated twin and see every reading, line and light that changes.<br /><sub><a href="https://second-spark-blue.vercel.app/#board=esp32-dev">Try it</a>: <i>What if a part fails</i></sub></td>
    <td width="50%" valign="top"><img src="docs/img/show/against-healthy.webp" alt="0.10 V is marked too low against a healthy 3.13 V to 3.46 V" /><br /><b>It knows what healthy looks like.</b><br />Type your reading. It is held against a healthy board of the same design, for all 166 designs. Got a working twin? Compare the two directly.<br /><sub><a href="https://second-spark-blue.vercel.app/#board=esp32-dev">Try it</a>: type <code>0.1</code> into the meter</sub></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><img src="docs/img/show/lifted-pad.webp" alt="A pad came off, and the nearest place on the same line lights up" /><br /><b>Ripped a pad off? It has a plan.</b><br />Hit <i>I am stuck</i> and it finds the nearest place on the same line, 4 mm away, for a rescue wire.<br /><sub><a href="https://second-spark-blue.vercel.app/#board=esp32-dev">Try it</a>: press a part, then <i>How do I fix this?</i></sub></td>
    <td width="50%" valign="top"><img src="docs/img/show/dare.webp" alt="An envelope that seals a hidden fault for somebody else" /><br /><b>Break a board. Dare a friend to fix it.</b><br />Hide a fault, seal it, send the link. The link gives nothing away.<br /><sub><a href="https://second-spark-blue.vercel.app/#board=esp32-dev">Try it</a>: <i>What if a part fails</i>, then <i>Hide this fault</i></sub></td>
  </tr>
</table>

## A few cents killed it. The whole board gets binned.

One tiny part dies, and a good board goes in the bin with it. Not because it cannot be fixed. Because **nobody can tell you which part it was**.

- **62 million tonnes** of electronics were thrown away in 2022. Only **22.3%** was documented as properly recycled ([UN Global E-waste Monitor 2024](https://unitar.org/about/news-stories/press/global-e-waste-monitor-2024-electronic-waste-rising-five-times-faster-documented-e-waste-recycling)).
- At community repair events, with experienced volunteers at the table, **53%** of electronic products get fixed on the day ([Open Repair Alliance data, via PIRG](https://pirg.org/edfund/?p=14667)).

And look at what you have to fight it with:

| What you try | What you get |
|---|---|
| A forum | Somebody else's board, somebody else's fault, three days later |
| A chatbot | It has never seen your circuit. It invents a voltage and says it with a straight face |
| The schematic | How it is wired. Not where to measure, or what your reading means |
| Swapping parts until it works | A slow, expensive guess |
| **Second Spark** | **This pad. This reading. This part. Here is how to replace it** |

The full story is in [docs/PROBLEM.md](docs/PROBLEM.md).

## Dead to fixed in five moves

1. **Drop your board in.** Pick one of 166, upload the design file, show a photo, or just describe what you see.
2. **Say it like a human.** *"The light is on but my code won't run. 3.3 V reads 0.1 V."* It hears the signs and the readings. You tick what is right.
3. **Touch where it points.** The exact pad, the meter setting, and what a healthy board reads there. It goes for the test that tells you the most for the least effort.
4. **Watch the suspects fall.** Every reading moves every part. The innocent sit down. One is left standing.
5. **Fix it. Prove it.** What to order, how to swap it, and the reading that shows it worked: 0.10 V before, 3.29 V after.

<table>
  <tr>
    <td width="50%"><img src="docs/img/mend.webp" alt="A work card for replacing the regulator, with the part to order and the checks to do first" /><br /><sub><b>The work card.</b> What to check first, what to order, which way round it goes.</sub></td>
    <td width="50%"><img src="docs/img/casefile.webp" alt="A closed case file showing the readings before and after the swap" /><br /><sub><b>The case file.</b> 0.10 V before, 3.29 V after. That is the proof.</sub></td>
  </tr>
</table>

## It does not guess. It solves your circuit.

Second Spark reads the board's design file, builds the circuit in memory, and solves it. Then it breaks it, part by part, and solves it again.

So it knows what *this* pad on *this* board should read, and what it would read if *that* capacitor were shorted. When you type a number, it already knows who could have caused it.

## We built an AI. Then we built a lie detector for it.

The AI listens, explains and helps. **It never gets to accuse a part.** The circuit and your meter do that.

And every sentence it writes is interrogated before you see it. Wrong part? Made-up voltage? Accusation your readings do not support? **Rejected**, with the reason. Go on, try to sneak a lie past it:

<div align="center">
<img src="docs/img/checker.webp" alt="The claim that the 3.3 V rail reads 7.2 V is stamped Rejected, because no reading in this case has that voltage" width="820" />
</div>

- **Pull the plug on the AI and the repair goes on.** Every AI job except reading photos has a version that runs on rules alone.
- **It can say "not solved".** It names a part when the evidence is in, never to look clever.
- **Safety is never generated.** Swollen battery? Smoke? You get fixed words that no model may touch, before anything else.

## Your broken board, against a perfect one

A number on a meter means nothing until you know what it should be. Second Spark knows. Two ways:

| | You have | It compares with |
|---|---|---|
| **Against the design** | One broken board, and its design: one of the 166 in the library, or your own file | What a healthy board of that design reads at each spot, solved from its circuit |
| **Side by side** | A broken board and a working one. No file needed | The working board, spot by spot, in diode, ohms or volts |

<table>
  <tr>
    <td width="50%"><img src="docs/img/healthy.webp" alt="0.10 V on the 3.3 V rail is marked too low, because a healthy board reads 3.13 V to 3.46 V" /><br /><sub><b>Against the design.</b> You type 0.10 V. Healthy is 3.13 V to 3.46 V, so it is marked <i>Too low</i> and the suspects move.</sub></td>
    <td width="50%"><img src="docs/img/compare.webp" alt="Two boards measured at the same five spots, with a short found on one" /><br /><sub><b>Side by side.</b> Each spot is the same, shorted, open, missing, low or high, and it says where to go next.</sub></td>
  </tr>
</table>

### Every board has its secrets

Open a board and it tells you the traps before you fall into them, worked out from that board's own circuit:

> **ESP32 board:** The light D2 can fool you. It stays on when the regulator U3 gives nothing, so a lit board can still have no 3.3 V.
>
> **Uno-style board:** The small resistor R2 matters more than it looks. It tells a USB-C charger to switch on its 5 V. If it opens, all five supply lines go down with the plug that way up.
>
> **Adafruit Feather M0 Basic:** R3 is marked 100k, but on the board a healthy one reads 56.5 kΩ, because the meter also finds a way around it.

## It does not leave you at "replace U3"

Finding the part is half the job. This is the other half, written for your part, on your board, with the tools you own.

1. **Check first.** The one check that can still save a good part.
2. **Order the right one.** Value, package, rating, and what may stand in for it.
3. **Swap it.** It lights up pin 1, warns which pad soaks up the heat, and names the parts to keep your tip away from.
4. **Prove it.** The same readings again, before and after. Not fixed? It already knows who is next.

### Ripped a pad off? It has a plan for that.

Hit *I am stuck* on any step. Real answers, for the regulator U3 on the ESP32 board:

| You say | It answers |
|---|---|
| *Pad 2 came off* | That pad is on the 3.3 V rail. The nearest place on the same line is C8 pad 1, about 4 mm away. Run a thin insulated wire there |
| *It will not come off* | More heat, not more force. Pad 1 joins ground, which carries the heat off, so that is the end that holds |
| *I only have an iron* | An iron is enough for this one. U4 and R6 sit right beside it, so watch the tip |
| *I put it in the wrong way round* | If it already had power that way, do not turn it and use it again. Fit a new one, and measure ohms to ground before you plug in |
| *It still reads short* | Look for a bridge between its pads, then go on along the 3.3 V rail: U2 is next, then C8, C5 and C6 |

The facts come from the board file and the solved circuit. The AI puts them in plain words, helps when you are stuck, and goes through the same lie detector.

## Everything it can do

**Get your board on the bench**
- **166 real open designs, 4,532 parts, 7,805 places to put a probe.** Uno and Nano styles, ESP32, RP2040, STM32, Adafruit, SparkFun, Olimex and more.
- **Search by description.** *"the small blue one with USB-C that charges a battery"*.
- **Upload a design file:** KiCad, Eagle, EasyEDA, IPC-D-356 (Altium and others) or plain-text boardview.
- **Show it a photo.** It reads the tiny print on the chips, names the likely boards, and starts a map if none fits.
- **No file, no photo?** Write down the plug, regulators and chips you can see, and it becomes a map to measure against.

**Find the fault**
- **A drawn board, not a list.** Every part and pad is where it really is, with a loupe, both sides, and probes that point to the spot.
- **Suspects with odds** that update on every reading, and the evidence for and against each one.
- **The next best test**, with the reason it was picked. Or choose your own.
- **Test my theory.** Accuse a part, and it checks your claim against every reading.
- **Compare with a healthy design.** Each reading is marked fine, too low or too high for that exact spot.
- **Compare two boards.** One works, one does not? Read the same spots on both and see where they differ. No design file needed.
- **Notes for this board:** what to measure first, which light can fool you, which small part takes everything down with it.

**Ask and learn**
- **Ask anything about this board.** Answers carry numbered sources that light up the part they mean. Published questions on Electronics Stack Exchange can be searched too.
- **Kill a part on purpose.** *What if a part fails?* breaks it on a simulated twin and shows every reading, line and light that changes.
- **Break a board and dare a friend to fix it.** Hide a fault, send the link. The link gives nothing away.
- **Three demos** on real designs, if you have no broken board at hand.

**Fix it and keep the record**
- **Work cards** for your exact part and the tools you own: what to check first, what to order, which way round it goes.
- **I am stuck** on every step: a lifted pad, a part that will not move, a bridge, a lost part, still short.
- **Swap and retest**, with before and after side by side.
- **Versions.** Every step is saved, so you can go back and try another idea, or export one and open it elsewhere.
- **Sticky notes** on any part, and they come along in the report.
- **Correct the board** when your part value or healthy range differs from the design.
- **A printable report** of what was measured, what was found and what was ruled out.
- **Keyboard first**, works on phones, and has a hands-free mode that reads steps aloud and takes spoken readings.

<table>
  <tr>
    <td width="50%"><img src="docs/img/library.webp" alt="The drawer of 166 boards, sorted by kind and drawn to scale" /><br /><sub><b>The drawer.</b> 166 boards, drawn to scale from their own design files.</sub></td>
    <td width="50%"><img src="docs/img/check-power.webp" alt="An uploaded KiCad board with its power input and 3.3 V regulator marked" /><br /><sub><b>Upload.</b> Drop in the design file. It finds where the power comes in.</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/img/ask.webp" alt="An answer about the regulator with numbered sources" /><br /><sub><b>Ask.</b> The numbers come from this board's solved circuit, and each one has a source.</sub></td>
    <td width="50%"><img src="docs/img/theory.webp" alt="The theory that U1 is shorted is stamped Contradicted, with the readings that speak against it" /><br /><sub><b>Bet against it.</b> Say who you think did it, and see which readings disagree.</sub></td>
  </tr>
</table>

Every feature in detail: [docs/FEATURES.md](docs/FEATURES.md).

## It finds the part

We hid 700 random faults on 7 simulated boards, gave it a noisy meter with slipping probes, and let it hunt.

| | Second Spark | Same engine, tests in random order |
|---|---|---|
| **Named the right part** | **95.4%** | 35.9% |
| **Confident and wrong** | **0.4%** | 1.0% |
| **Readings needed** | **5.7** | 12.2 |

- **Triple the noise, still 87.9%.**
- **70 of the 700 were faults it had never been told about.** It could have bluffed. It refused to blame anyone, 70 out of 70 times.

<sub>All faults are simulated. 95.4% is of the 630 faults of kinds it knows, 0.4% is of all 700. Method, per-board numbers and every miss: <a href="docs/BENCHMARK.md">docs/BENCHMARK.md</a>.</sub>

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
