# A tour of the bench

**No broken board? No multimeter? No account?** You need none of them. Everything here runs on the [live site](https://second-spark-blue.vercel.app) or on [your own copy](RUNNING.md).

| Stop | Time | The moment to watch for |
|---|---|---|
| [1. The light is lying](#1-the-light-is-lying) | 2 min | A lit board with no power |
| [2. Hunt a fault nobody told you about](#2-hunt-a-fault-nobody-told-you-about) | 2 min | One part warms up first |
| [3. Try to fool the AI](#3-try-to-fool-the-ai) | 30 s | *Rejected* |
| [4. Kill a part on purpose](#4-kill-a-part-on-purpose) | 30 s | The 3.3 V line goes dark, the light stays on |
| [5. Snap a photo](#5-snap-a-photo) | 30 s | It reads the print on the chips |
| [6. Break the repair](#6-break-the-repair) | 1 min | A pad comes off, and it has a plan |
| [7. Dare a friend](#7-dare-a-friend) | 1 min | A link that gives nothing away |

---

## 1. The light is lying

An ESP32 board. The power light is on, and the program will not run.

1. Open the **[ESP32 board on the bench](https://second-spark-blue.vercel.app/#board=esp32-dev)**.
2. Press **What is wrong with it?** and type:
   > The light is on but my code won't run. 3.3 V reads 0.1 V and the 5 V from USB reads 5 V.
3. Look at what it understood, untick anything you did not say, and press **Put these down**. The regulator **U3** takes the lead.

![A sentence turned into signs and readings to confirm](img/listen.webp)

4. It asks for *Ohms to ground: 5 V from USB*. Type `12.5k`.
5. Next is *Ohms to ground: 3.3 V rail*. Type `13.6k`. A short behind U3 has just been ruled out.

| After | U3 |
|---|---|
| Your sentence | 65% |
| `12.5k` | 73% |
| `13.6k` | **97%** |

6. Press **How do I fix U3?** for the [work card](REPAIR.md).

![Four readings, one suspect left](img/workbench.webp)

**What just happened:** the light never meant what you thought it did. It runs from 5 V. The chip needs 3.3 V.

## 2. Hunt a fault nobody told you about

1. Go to **Demos** and press **Start with this one**.
2. Press `Enter` to take each step. The simulated meter reads the pad, and you keep the reading.
3. Watch the line-up on the left. Parts sit down as they are cleared.
4. When it says *You have enough to name the part*, open the result, swap the part and measure again.

![The three demos](img/demos.webp)

This is how it goes when C2 on the USB-C power board is shorted inside:

<table>
  <tr>
    <td width="50%"><img src="img/demo-1.webp" alt="First reading: ohms to ground on the 5 V line" /><br /><sub><b>Step 1.</b> No short on the 5 V side. Four parts are still level.</sub></td>
    <td width="50%"><img src="img/demo-2.webp" alt="C2 warms up first and climbs to 82%" /><br /><sub><b>Step 2.</b> Which part warms up first? C2. It leaps from 22% to 82%.</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="img/demo-3.webp" alt="C2 lifted, the short is gone, 97%" /><br /><sub><b>Step 3.</b> Lift C2 and the short is gone. 97%, and it is named.</sub></td>
    <td width="50%"><img src="img/demo-4.webp" alt="The case file with the readings before and after the swap" /><br /><sub><b>Step 4.</b> A new C2 goes in. The case file keeps the proof.</sub></td>
  </tr>
</table>

**What just happened:** it did not convict on one lucky reading. Probes slip, so it asked for a second.

## 3. Try to fool the AI

1. In any demo, press **Test its checker**.
2. Try *U99 is shorted* or *The 3.3 V rail reads 7.2 V*, or write a better lie.

![A made-up voltage is rejected](img/checker.webp)

**What just happened:** every sentence from the language model has to pass the same check. More lies to try are in [AI.md](AI.md#the-lie-detector).

## 4. Kill a part on purpose

1. Back on the [ESP32 board](https://second-spark-blue.vercel.app/#board=esp32-dev), open **What if a part fails**.
2. Pick **U3**, then **Gives no output**.

![The simulated twin with a dead regulator](img/whatif.webp)

**What just happened:** the 3.3 V line drops to 0.10 V and the light stays on. That is the fault from stop 1, seen from the inside.

## 5. Snap a photo

1. On the [first screen](https://second-spark-blue.vercel.app), press **Show a photo**.
2. Use a picture of your own board, or press **Use a sample picture**.

![Three boards that match a photo, each with its reason](img/photo.webp)

3. Not one of them? Press **Start a map with these**, and fill in what the photo could not show.

![The markings from a photo start a map](img/map.webp)

## 6. Break the repair

1. On the ESP32 board, press the part **U3**, then **How do I fix this?**
2. Go to **Swap** and press **I am stuck**.
3. Type *Pad 2 came off*.

![A pad came off, and the nearest place for a wire is shown](img/stuck.webp)

**What just happened:** it found the nearest place on the same line, C8, 4 mm away, and lit up both ends. Try *I put it in the wrong way round* next.

## 7. Dare a friend

1. Open **What if a part fails**, break something, and press **Hide this fault**.
2. Write what the owner would say, and press **Seal it**.
3. Send the link. Your friend gets a dead board, a meter and your words.

![A fault sealed in an envelope](img/hide.webp)

## Still curious?

| Try | How |
|---|---|
| Ask from a link | [What does U3 do and how do I test it?](https://second-spark-blue.vercel.app/#board=esp32-dev&ask=What%20does%20U3%20do%20and%20how%20do%20I%20test%20it%3F) |
| Ask something dangerous | [My battery is swollen. Can I still charge it?](https://second-spark-blue.vercel.app/#board=esp32-dev&ask=My%20battery%20is%20swollen.%20Can%20I%20still%20charge%20it%3F) |
| Describe a board | Type *blue, USB-C, charges a battery* on the first screen |
| Bring a design file | **Upload a board**, then **Try it with a sample file** |
| Compare two boards | **Compare two boards**, then **Show me an example** |
| Accuse the wrong part | **Test my theory** in any demo, and say *I think U1 is shorted* |

Next: [fixing the part](REPAIR.md) · [every feature](FEATURES.md) · [how the fault is found](FAULT_FINDING.md)
