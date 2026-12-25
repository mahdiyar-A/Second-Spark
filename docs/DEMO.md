# A five-minute tour

Everything here runs on the [live site](https://second-spark-blue.vercel.app) or on your own copy. No account and no broken board needed.

## 1. The light is lying (2 minutes)

An ESP32 board. The power light is on, and the program will not run.

1. Open the board: **[ESP32 board on the bench](https://second-spark-blue.vercel.app/#board=esp32-dev)**.
2. Press **What is wrong with it?** and type:
   > The light is on but my code won't run. 3.3 V reads 0.1 V and the 5 V from USB reads 5 V.
3. Look at what it understood, untick anything you did not say, and press **Put these down**. The regulator **U3** leads with about 65%.
4. It now asks for *Ohms to ground: 5 V from USB*. Type `12.5k`. U3 goes to about 73%.
5. Next is *Ohms to ground: 3.3 V rail*. Type `13.6k`. U3 goes to about 97%, because a short behind it has just been ruled out.
6. Press **How do I fix U3?** for the work card: what to check first, what to order, which way round it goes.

![Four readings, one suspect left](img/workbench.webp)

**What to notice:** the light never meant what you thought it did. It runs from 5 V.

## 2. A fault nobody told you about (2 minutes)

1. Go to **Demos** and press **Start with this one**.
2. Press `Enter` to take each step. The simulated meter reads the pad, and you keep the reading.
3. Watch the line-up on the left. Parts sit down as they are cleared.
4. When it says *You have enough to name the part*, open the result. Swap the part and measure again.

![The result](img/result.webp)

**What to notice:** it does not name a part on one lucky reading. Probes slip, so it asks for a second.

## 3. Try to fool it (30 seconds)

1. In any demo, press **Test its checker**.
2. Try *U99 is shorted* or *The 3.3 V rail reads 7.2 V*, or write your own.

![A made-up voltage is rejected](img/checker.webp)

**What to notice:** this is the same check that every sentence from the language model has to pass.

## 4. Break something yourself (30 seconds)

1. Back on the ESP32 board, open **What if a part fails**.
2. Pick **U3**, then **Gives no output**.

![The simulated twin with a dead regulator](img/whatif.webp)

**What to notice:** the 3.3 V line drops to 0.10 V and the light stays on.

## More to try

| Try | How |
|---|---|
| Ask a question straight from a link | [What does U3 do and how do I test it?](https://second-spark-blue.vercel.app/#board=esp32-dev&ask=What%20does%20U3%20do%20and%20how%20do%20I%20test%20it%3F) |
| Read a board from a picture | **Show a photo**, then **Use a sample picture** |
| Bring a design file | **Upload a board**, then **Try it with a sample file** |
| Compare two boards | **Compare two boards**, then **Show me an example** |
| Hide a fault for a friend | **What if a part fails**, break it, then **Hide this fault** |
