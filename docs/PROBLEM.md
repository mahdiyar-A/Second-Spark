# The problem

## A dead board is a diagnosis problem

When a small circuit board stops working, the repair itself is usually short. Heat, lift, clean, solder. The part is often a regulator, a capacitor or a connector joint, and often costs less than the postage.

What stops people is the step before that: **which part?**

To answer it by hand you have to:

1. Read a schematic, if there is one.
2. Work out what every supply line should carry on a healthy board.
3. Decide where to put the probes, and with the power on or off.
4. Know what the number means. Is 0.1 V on the 3.3 V line a dead regulator, a short behind it, or a probe that missed the pad?
5. Choose the next measurement based on that, and keep all of it in your head.

People who repair for a living do this without thinking. Everyone else buys a new board.

## The scale

- **62 million tonnes** of electronic waste in 2022, up 82% since 2010, with only **22.3%** documented as properly collected and recycled. Small IT and telecom equipment makes up 4.6 million tonnes of it. The report names limited repair options as one of the reasons the gap keeps growing. ([UN Global E-waste Monitor 2024](https://unitar.org/about/news-stories/press/global-e-waste-monitor-2024-electronic-waste-rising-five-times-faster-documented-e-waste-recycling))
- At community repair events, **53%** of electronic products are fixed on the day. Of those that could not be fixed, 12% failed because repair information was missing. ([Open Repair Alliance data, via PIRG](https://pirg.org/edfund/?p=14667))

## A real example: the light is lying

An ESP32 board will not run its program. The power light is on, so the power must be fine.

It is not. On that board the light runs from the 5 V side, and the chip runs from 3.3 V. The regulator between them has died. The light proves only that the USB cable works.

A person who does not know this checks the code, the cable and the computer, and then buys another board. One reading on the right pad settles it: 0.10 V where a healthy board has 3.13 to 3.46 V. Knowing *which* pad, and what the number means, is the whole problem.

You can work through this exact fault in [DEMO.md](DEMO.md).

## Why the usual help falls short

**Search and forums** answer about a different board. The voltages, the part names and the layout do not match, and you have to translate.

**General chatbots** answer in seconds and sound certain. They have not seen your circuit, so they fill the gap with plausible part numbers and voltages. In a repair, a confident wrong answer costs a good part.

**Schematics** describe the design. They do not say where to start, what a reading means, or which measurement would tell you the most.

**Repair shops** rarely take a small board, because an hour of skilled time costs more than the board.

## Who this is for

- **Students and makers** with a development board, a sensor or a charger that died on the desk.
- **Repair café volunteers** who see a different board every ten minutes.
- **School and university labs** with a drawer of boards labelled "broken?".
- **Anyone learning electronics** who wants to know why, and not only which part to swap.

## What we set out to do

| Principle | What it means here |
|---|---|
| Measurements decide | No part is named without a reading that counts against it |
| Your exact board | Every number comes from this design, not from boards in general |
| Always one next step | One pad, one meter setting, one expected value |
| "I do not know" is an answer | An unsettled case ends as *not solved*, with the list of who is left |
| Teach while fixing | Every step says why it was chosen and what it ruled out |
| Prove the repair | A repair is finished when the bad reading comes back healthy |

## What it leaves out on purpose

- **Mains-powered devices.** The inside can kill you even when it is unplugged, so it refuses and says why.
- **Software faults.** It finds dead parts and bad joints. It does not debug your program.
- **What happens inside a chip.** It can tell that a chip is shorting a supply line, but not which gate failed.
- **High-speed and radio signals.** Everything here is found with an ordinary multimeter.
