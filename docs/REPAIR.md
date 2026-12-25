# From "replace U3" to a working board

[The work card](#the-work-card) · [Check first](#1-check-first) · [Order the right one](#2-order-the-right-one) · [Swap it](#3-swap-it) · [Prove it](#4-prove-it) · [When a step goes wrong](#when-a-step-goes-wrong) · [Where the help comes from](#where-the-help-comes-from)

---

**Naming the part is half the job.** The other half is a hot iron, a part the size of a sesame seed, and a pad that just came off.

Second Spark stays for that half too. Everything on this page is about **your part, on your board, with your tools**, and all examples are real answers from the app.

![The three pages of the work card: check and order, swap, prove it](img/show/repair.webp)

## The work card

Press **How do I fix this?** on any part, or **How do I fix U3?** once a suspect leads. You get a card with three pages: *Before*, *Swap* and *Prove it*. It says how sure it is, from *not shown yet* to *almost certain*, and why.

## 1. Check first

The cheapest repair is the one you do not have to do. So the card starts with the one check that can still save a good part.

| Part | What it asks first |
|---|---|
| **Regulator U3**, ESP32 board | Take the voltage on the 3.3 V rail. A healthy board reads 3.13 V to 3.46 V. If yours does too, U3 is probably good, so leave it on |
| **Fuse F1**, Uno-style board | A fuse rarely opens for no reason. Measure ohms to ground behind it. Almost nothing means a short that must go first |
| **Power light D5**, Uno-style board | Take the diode check on D5. Healthy is 1.62 V to 4.32 V |
| **Almost certain already?** | Look at the joints under a magnifier. A cracked joint can be cured with flux and fresh solder, and then you need no new part |

## 2. Order the right one

Not "a 3.3 V regulator". The exact one, with what may stand in for it and what may not.

| Part | Order this | What may stand in |
|---|---|---|
| **U3**, ESP32 board | AMS1117-3.3, SOT-223-3, 900 mA or more | Another maker's part only with the same pin order, 3.3 V out and less than 1.7 V of headroom |
| **C2**, USB-C power board | 1 µF, 0603, 6.3 V or more | X5R or X7R. Up to about twice 1 µF is fine, and so is a higher voltage. *Buy two or three, small parts jump away* |
| **F1**, Uno-style board | Polyfuse, 1206, same holding current | No other current rating. The fuse has to open before a cable gets hot |
| **U2**, ESP32 board | ESP32-WROOM-32E | Only this exact type, or one with the same pins. *It comes empty, so load your program again* |

It also says **which way round it goes**: *"Pin 1 sits at the top left of U3. The dot or cut corner of the new part goes there."* For a part with no plus or minus, it says that too.

## 3. Swap it

Tick the tools on your desk: iron, hot air, tweezers, braid, meter, bench supply. The steps change to match.

![The swap page of the work card, with the pads lit up on the board](img/swap.webp)

These are the nine steps for U3 on the ESP32 board:

| Step | The detail that saves you |
|---|---|
| 1. Take the power away | Wait ten seconds, so the capacitors run empty |
| 2. Find U3 and take a photo | Pad 1 lights up on the drawing. It sits at the top left |
| 3. Put flux on every pin | Pad 1 joins ground, which soaks up heat, so give it longer |
| 4. Take U3 off | Flood the small legs with solder and heat both sides in turn. **U4 and R6 sit right beside it, so watch the tip** |
| 5. Clean the pads | Lift braid and iron together. Braid that has gone cold tears pads off |
| 6. Solder the new U3 | Fix two opposite corners, look again, then do the rows |
| 7. Look for bridges | The pins are only 2.3 mm apart |
| 8. Before power, measure ohms to ground | More than 1.50 kΩ is healthy. Under about 10 Ω is a short, so do not plug it in |
| 9. Plug it in and take the readings again | Unplug at once if you smell heat |

**The wrong tool? It tells you before you ruin the board.** Ask it to replace the ESP32 module with only an iron, and it answers: *"U2 has joints under its body, so an iron alone cannot take it off. A repair cafe or a phone shop with hot air can do it in minutes. You can still do the checks before and after yourself."*

## 4. Prove it

**It is not fixed because the light is on.** It is fixed when the bad reading comes back healthy.

![Taking the same readings again after the swap](img/prove.webp)

The card lists the readings to take again, in a safe order: ohms before power, then volts. Before and after stand side by side.

**Still wrong?** That is evidence too. The part you swapped drops down the list, and the card already knows who is next: *"With U3 ruled out, the ESP32 module U2 shorted inside fits best, at about 17%. After that, C5 or C6."*

## When a step goes wrong

Every step has an **I am stuck** button. Say what happened in your own words, or pick a common trouble. The pads it talks about light up on the board.

![Pad 2 came off: the nearest place on the same line is C8, 4 mm away, and both ends light up](img/stuck.webp)

| You say | It answers, for U3 on the ESP32 board |
|---|---|
| *Pad 2 came off* | A lost pad is not the end of the board. Pad 2 is on the 3.3 V rail. The nearest place on the same line is **C8 pad 1, about 4 mm away**. Run a thin insulated wire there, and check that it reads almost 0 Ω from end to end |
| *It will not come off* | More heat, not more force. **Pad 1 joins ground**, which carries the heat off, so that is the end that holds |
| *It still reads short* | Look between the pads of U3 first. If they are clean, go on along the 3.3 V rail: **U2 is next, then C8, C5 and C6** |
| *I put it in the wrong way round* | Pin 1 sits at the top left. If it already had power the wrong way round, do not turn it and use it again. Fit a new one |
| *Two pins are bridged* | Add flux, lay clean braid across the joined pins, press for two seconds, then lift both together. Pins on different lines should not beep |
| *Solder will not stick* | The pad or the tip is dirty or too cold. Clean both, add new flux, and heat pad and part together before the solder touches them |
| *I lost the part* | The exact part again, what may stand in for it, and that an old board of the same kind often has one to take over |
| *I only have an iron* | An iron is enough for this one. U4 and R6 sit right beside it, so watch the tip |
| *There was smoke* | Unplug it now. This answer is fixed text and never waits for a model |

Anything else goes to the same place as [questions about the board](FEATURES.md#asking-questions), with the step you are on as the subject.

## Where the help comes from

```mermaid
flowchart LR
    F["Board file<br/>pads, sizes, neighbours"] --> J["The job<br/>this part, this board"]
    C["Solved circuit<br/>healthy, and with the fault"] --> J
    T["Your tools"] --> J
    R["Your readings"] --> J
    J --> P["Work card"]
    S["I am stuck"] --> P
    P --> M["AI words it better"]
    M --> K{"Checker"}
    K -->|holds up| Y["You"]
    K -->|does not| W["The worked-out words"]
    W --> Y
```

Distances, neighbours and pad numbers are measured in the board file. Healthy values come from the solved circuit. The AI may put it in better words or help with an unusual trouble, and [every sentence is checked](AI.md#the-lie-detector) first. With no AI at all, the card still works.

In the code: [mend.py](../backend/ai/mend.py) builds the card, [unstick.py](../backend/ai/unstick.py) helps when you are stuck, and [repair.py](../backend/engine/repair.py) judges the result.

Next: [every feature](FEATURES.md) · [try a repair in the demo](DEMO.md)
