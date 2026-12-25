# Every feature

**166 boards. 7,805 places to put a probe. One question: which part is it?**

| | |
|---|---|
| **[Get your board in](#getting-a-board-on-the-bench)** | The drawer, a description, a photo, five file formats, by hand, or two boards side by side |
| **[Measure it](#the-workbench)** | What every spot should read, your readings against it, and notes about this board |
| **[Find the fault](#finding-the-fault-step-by-step)** | The next best test, suspects with odds, your theory put to the test |
| **[Ask](#asking-questions)** | Answers about your exact board, with sources that light up |
| **[Fix it](#fixing-it)** | The work card, help when you are stuck, and proof that it worked |
| **[Keep it](#keeping-the-record)** | Versions, corrections, sticky notes, case file and report |
| **[Practise](#practising)** | Three demos, breaking a board on purpose, and daring a friend |

[Getting a board on the bench](#getting-a-board-on-the-bench) · [The workbench](#the-workbench) · [Finding the fault step by step](#finding-the-fault-step-by-step) · [Asking questions](#asking-questions) · [Fixing it](#fixing-it) · [Keeping the record](#keeping-the-record) · [Practising](#practising) · [The interface](#the-interface)

---

## Getting a board on the bench

### The drawer

166 real open designs, drawn to scale from their own design files and sorted by kind or maker. Seven have circuit facts checked by hand. The other 159 are worked out from the maker's file. Every board links to its source and licence.

![The drawer of 166 boards](img/library.webp)

### Find it by describing it

Type what you see: *"blue, USB-C, charges a battery"*. Boards that fit come forward, each with the reason it fits, and with what does not: *"USB-C socket; battery charger. It is black, not blue."*

![Boards that fit a description come forward](img/find.webp)

### Show it a photo

A vision model reads the name, chip markings, plug, colour and lights. Code then matches those against the library and explains each match. If none fits, what was read starts a map of the board for you to finish. A photo cannot show which pads are joined, so the app never claims to know the circuit from one.

![Three boards that match a photo, each with its reason](img/photo.webp)

![The markings from a photo start a map of the board](img/map.webp)

### Upload a design file

The format is recognised by what is in the file, not by its name.

| Format | Where it comes from |
|---|---|
| KiCad `.kicad_pcb` | The project folder |
| Eagle `.brd` | Next to the schematic, version 6 or later |
| EasyEDA `.json` | File, then Export |
| IPC-D-356 `.ipc` `.d356` | Altium and nearly every other board program can export it |
| Boardview `.brd` `.bvr` | Plain-text files from laptop repair |

It then shows a short plan to check: where power comes in, which line is ground, and what each regulator makes. You confirm it, and the healthy readings are solved from that.

![Bringing your own board](img/upload.webp)

![The power input and the regulator found in an uploaded KiCad file](img/check-power.webp)

### Write it down by hand

No file and nothing to photograph? Note the plug, the regulators, the chips and the lights. It becomes a simple map to measure against.

### Compare two boards

If you have a working one, it is the reference. Read the same spots on both, in diode, ohms or volts. The app marks each spot as the same, shorted, open, missing, low or high, allows for the normal difference between two boards, and says where to start.

![Comparing a good board with a bad one](img/compare.webp)

---

## The workbench

![The workbench with four readings and one suspect left](img/workbench.webp)

- **What every spot should read.** Press a pad, a line or a part to see its healthy range, how to measure it and why it reads that.
- **Say what is wrong in your own words.** *"The light is on but my code won't run. 3.3 V reads 0.1 V."* It is turned into signs and readings, each with a tick box. Slang, `3v3`, `4k7`, `400mV` and decimal commas are understood. Remarks about some other board are left out.
- **Type what your meter shows.** Each reading is held against a healthy board of the same design, marked fine, too low or too high at once, pinned to the pad, and weighed. This works for all 166 boards and for your own design file. The healthy values are solved from the circuit.
- **Suspects so far**, with odds that move on every reading.
- **Notes about this board**, described [below](#notes-about-this-board).
- **A loupe** for the small parts, both sides of the board, and *Show me up close* for the pad you need.
- **Parts and lines**, a searchable list that says in plain words what each one does.

![A reading held against a healthy ESP32 board](img/healthy.webp)

![The loupe over an RP2040 board](img/loupe.webp)

### Notes about this board

Three to five short notes are worked out from the circuit when you open a board. Each has a source you can press.

| Note | Real example |
|---|---|
| What to measure first | *ESP32 board:* ohms to ground from the 5 V from USB. Healthy is more than 1.50 kΩ, and almost nothing means a short |
| The part a lot hangs on | *Uno-style board:* if the small resistor R2 opens, all five supply lines go down with the plug that way up |
| A light that can fool you | *ESP32 board:* D2 stays on when the regulator U3 gives nothing |
| Protection it does without | *ESP32 board:* no fuse. A short in C1 would pull 1.5 A, and only the charger would limit it |
| What should feel warm | *Uno-style board:* nothing on its own. The regulator U4 heats up only when you draw power from it |
| A healthy reading that looks wrong | *Adafruit Feather M0 Basic:* R3 is marked 100k and reads 56.5 kΩ, because the meter also finds a way around it |

Once you have readings, the notes start with what those say and which one to take next.

![Notes about the ESP32 board](img/notes.webp)

---

## Finding the fault step by step

![A reading of 0.10 V raises the regulator to 80 percent](img/bench.webp)

- **The next best test** is picked for you, with the exact pads, the meter setting and what the answer would tell you.
- **Choose a different test** from the full list, sorted by how much each is expected to tell you.
- **It uses your senses too.** Which part warms up first, does turning the USB plug over change anything, is the light on. Often the fastest test needs no meter.
- **Suspects as a line-up.** Taller means more likely. Parts that have been cleared sit down. Open any of them to see the case for and against.
- **Test my theory.** Say what you think it is and hear which readings agree and which do not.
- **Test its checker.** Write something false and see it caught.
- **Question the owner.** In a practice case, ask the person who brought the board what happened. They know nothing technical, just like a real one.
- **The result** names a part only when the evidence is strong enough. You can swap, confirm, or disagree and carry on.

![The result, with the readings behind it and the parts ruled out](img/result.webp)

![A theory held against the readings](img/theory.webp)

![The case for and against one suspect](img/dossier.webp)

![Every other test, best first](img/tests.webp)

---

## Asking questions

![An answer with numbered sources](img/ask.webp)

Ask anything about the board in front of you: what a part does, how to test it, what happens if it fails, what can replace it, how power gets from the plug to a chip.

- Answers come from this board's drawing and solved circuit, with numbered sources.
- Press a source and the part or line lights up on the drawing.
- It shows what it looked up to answer.
- With *Also look on the web* on, it can cite published answers from Electronics Stack Exchange. Only part names and technical words are sent, never your sentence.
- Dangerous questions get fixed answers first: swollen batteries, smoke, bridged fuses.

![A question about a swollen battery gets fixed safety words](img/safety.webp)

---

## Fixing it

The full guide, with every step and real answers, is in **[REPAIR.md](REPAIR.md)**.

![The work card for a regulator](img/mend.webp)

The work card is made for your exact part:

- **Before:** why this part, what to check first (a cracked joint needs no new part), what to order and what may stand in for it, and which way round it goes.
- **Swap:** step by step for the tools you ticked, whether iron, hot air, tweezers, braid or bench supply.
- **I am stuck** on every step, described [below](#i-am-stuck).
- **Prove it:** the readings to take again, with before and after side by side.

If the swap did not help, that is evidence. The part drops down the list and the search goes on.

### I am stuck

Say what happened, or pick a common trouble. The answer is about your part on your board, and the pads it means light up.

| Trouble | What you get |
|---|---|
| A pad came off | Which line it was on, and the nearest other pad on that line to run a wire to, with the distance |
| It will not come off | Which end holds, because it joins ground, and how to get more heat into it |
| It still reads short | Which neighbours on that line to look at next, in order |
| It went in the wrong way round | Where pin 1 belongs, and whether the part can still be trusted |
| Two pins are bridged | How to clear it, and how to check that the pins are apart |
| Solder will not stick | What to clean, and what to heat first |
| The part is lost, or not to be had | The exact part, and what may stand in for it |
| Only an iron, no hot air | Whether an iron is enough for this part, and how |
| Smoke | Unplug it first. This answer is fixed text and never waits for a model |

![A pad came off, and the nearest place for a wire is shown](img/stuck.webp)

The facts come from the board file and the solved circuit. A model may answer in better words, and what it writes is checked first.

---

## Keeping the record

- **Versions.** Every reading, swap and correction is a saved step. Go back to any of them and try another branch without losing the first.
- **Corrections.** Change a value, a line name or a healthy range when your board differs from the design. Everything is solved again. Connections cannot be edited.
- **Case file.** What was measured, what each reading told you, and the before and after.
- **Printable report**, with numbered marks on the drawing, what was covered and what was not.
- **Closed cases** go into a drawer and can be opened again.
- **Sticky notes** on any part, listed in the report.
- **Export and import.** Save one version as a file and bring it in on another computer.

![Every reading is a saved step](img/versions.webp)

![The printable report](img/report.webp)

---

## Practising

### Three demos

![The three demos](img/demos.webp)

| Demo | Size | What it shows |
|---|---|---|
| USB-C power board | 8 parts, about 2 minutes | The whole way of working, on a board you can see at a glance |
| Uno-style board | 38 parts, about 5 minutes | How to follow the power, where one good reading clears many parts at once |
| ESP32 WiFi board | 29 parts, about 4 minutes | Why a light proves little |

The boards are real designs and the faults are simulated.

### What if a part fails?

![A dead regulator on the simulated twin](img/whatif.webp)

Pick a part and a way for it to fail. The twin is solved again, and you see every reading, line and light that changed, and what you would notice as its owner.

### Hide a fault for someone

Break a board, write the complaint, and send the link. The code in it gives nothing away.

![A fault sealed in an envelope](img/hide.webp)

---

## The interface

- Boards are drawn as SVG from the real geometry: copper, pads, sockets, chips, silkscreen, front and back.
- A loupe, zoom, and probes with cables that reach for the right pads.
- Full keyboard control: `Enter` for the next step, `/` to find a part, `L` for the loupe, `U` to undo, `1` to `9` for the suspects, `?` for help.
- Labelled controls and spoken status for screen readers.
- Works from phone width to wide screens.
- **Hands-free mode** reads each step aloud and takes spoken readings, using the browser's own speech support. It has been tested in code, not yet at a noisy bench.
- Optional sounds, off by default.
