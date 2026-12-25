# How a fault is found

No language model is involved in anything on this page.

## 1. Solve the healthy board

The board becomes a DC circuit of resistors, LEDs, supplies and regulators, and is solved by nodal analysis ([circuit.py](../backend/engine/circuit.py)).

Supplies, regulators and LEDs are piecewise linear. A regulator can be regulating, short of input, at its current limit, or off. The solver assumes a state for each, solves the linear circuit, checks that every state still holds, and repeats until nothing changes.

For ohms, the same circuit is solved with the power off. The meter is part of the circuit too: it has 10 MΩ of its own, which is why a floating pad reads about 0 V.

## 2. Solve every fault

Each part has the ways it can realistically fail:

| Fault | Means | Sizes tried |
|---|---|---|
| Short | Shorted inside | 0.25 to 6 Ω |
| Open | Broken, missing or a bad joint | No path, or 200 kΩ |
| Dead | A regulator with no output | 0 V and 0.3 V |
| Through | A regulator passing its full input | 0.3 Ω |
| Wrong | The wrong part is fitted | 0.1× to 10×, or another voltage |

The board is solved again for each fault at each size. The result is a table of what every test would read if each fault were the real one. The seven built-in boards have 208 listed faults and 312 tests between them.

## 3. Weigh each reading

Every fault starts with a prior, because regulators die more often than resistors. Then for each reading, Bayes' rule:

```
odds after  =  odds before  ×  how likely this reading is if that fault were real
```

"How likely" allows for a real bench:

- readings spread around the predicted value by meter error and part tolerance,
- 3% of the time a reading is simply a slip,
- 2% of the time the probe touched nothing.

So **no single reading ever rules a part in or out completely**.

**5% is always kept for "something else".** Its prediction is that most tests look healthy but anything can happen. If the listed faults keep explaining things badly, this one grows and stops the engine from naming the least bad guess.

**What the AI may add.** Its reading of a complaint can multiply a part's starting odds by at most 2, or divide by at most 2. After that only readings count.

## 4. Pick the next test

For every test not yet done, the planner works out how much it is expected to reduce the doubt about *which part* it is, in bits, and divides by its cost in time and risk. Looking costs less than probing, and probing less than lifting a part. The best ratio goes first ([planner.py](../backend/engine/planner.py)).

When one suspect is clearly ahead, the goal changes: test that part directly, rather than collect more evidence around it.

Compared with taking tests in random order, this cuts the number of answers needed from 12.2 to 5.7 and raises the share solved from 35.9% to 95.4%. See [BENCHMARK.md](BENCHMARK.md).

## 5. Decide, or do not

A part is named only when **all** of these hold:

| Rule | Why |
|---|---|
| Its odds are at least 90% | The bar was raised from 80% on the tuning set, for fewer wrong verdicts |
| "Something else" is below 10% | The list has to explain what was seen |
| A reading taken on that part counts against it | Being the last one left is not enough |
| At least two measurements | One slip of the probe must never convict a part |

If no useful test is left, or after 14 answers, the case ends as **not solved**, with the parts still in the running.

## 6. Prove it

After a swap, the bad reading is taken again along with the complaint itself. If it is healthy, the case closes. If not, that part drops to a fraction of its odds, because a new part could still be badly fitted, and the search goes on.

## Limits

- **Healthy values are calculated**, not measured on a real board. Leakage through chips makes some ohms readings uncertain, and those spots are marked.
- **One fault at a time.** Two at once may end as *not solved*.
- **Steady DC only.** No timing, signals or software.
- **Library boards** have facts worked out from the file. The seven in `boards/` were checked by hand.
