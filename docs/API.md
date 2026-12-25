# API

[Boards](#boards) · [Library](#library) · [Your own board](#your-own-board) · [Cases](#cases) · [The coach](#the-coach) · [Hidden faults](#hidden-faults) · [Examples](#examples) · [Answers that are not 200](#answers-that-are-not-200)

---

**Everything the bench can do, your own code can do too.** Send a reading, get the suspects. Send a sentence, get the readings in it. Send a claim, find out if it is made up.

41 endpoints under `/api`, all JSON. There are no accounts. A case id is random or encrypted, so having it is what gives access to the case.

## Boards

| Method | Path | What it does |
|---|---|---|
| GET | `/boards` | The seven built-in boards |
| GET | `/boards/{board_id}` | One board: geometry, parts, lines and tests |
| GET | `/boards/{board_id}/spots` | What a healthy one reads, everywhere a probe fits |
| POST | `/boards/{board_id}/check` | Your readings against the healthy board, suspects included |
| POST | `/boards/{board_id}/listen` | A complaint in plain words, into signs and readings to confirm |
| POST | `/boards/{board_id}/ask` | A question about this board, answered with sources |
| POST | `/boards/{board_id}/notes` | Notes worth knowing before you start |
| POST | `/boards/{board_id}/mend` | The work card for one part |
| GET | `/boards/{board_id}/faults` | The ways this board can fail |
| POST | `/boards/{board_id}/break` | Break one part and see what changes |

## Library

| Method | Path | What it does |
|---|---|---|
| GET | `/library` | All 166 boards |
| POST | `/library/find` | Find a board from a description |
| POST | `/library/photo` | Find a board from a photo |

## Your own board

| Method | Path | What it does |
|---|---|---|
| POST | `/boards/read` | Read a design file and suggest how it is powered |
| POST | `/boards/sketch` | Make a board from what you can see on it |
| POST | `/boards/build` | Build it from the plan you checked |
| GET | `/boards/{board_id}/pack` | A copy of a board to correct |
| POST | `/boards/{board_id}/doubts` | Values worth a second look |
| POST | `/compare` | A good board against a bad one |

A board you bring gets an id that starts with `own-`. If the server has not met it, the answer is `428`. Send the request again with the header `x-own-board` and the board under `own_board` in the body.

## Cases

| Method | Path | What it does |
|---|---|---|
| POST | `/cases` | Open a case, as `practice` or `repair` |
| POST | `/cases/order` | Open a practice case from a request in words |
| GET | `/cases` | Recent cases |
| GET | `/cases/{case_id}` | One case: suspects, evidence, next test and verdict |
| POST | `/cases/{case_id}/safety` | Confirm the safety notice |
| POST | `/cases/{case_id}/measure` | What the simulated meter reads |
| POST | `/cases/{case_id}/clues` | Keep a reading |
| POST | `/cases/{case_id}/clues/parse` | Read a typed or spoken reading |
| DELETE | `/cases/{case_id}/clues/last` | Take the last reading back |
| POST | `/cases/{case_id}/verdict` | Accept the result, or close without one |
| POST | `/cases/{case_id}/fix` | Swap a part |
| POST | `/cases/{case_id}/retest` | Measure again after the swap |
| POST | `/cases/{case_id}/copy` | Copy a case, to try another idea |

## The coach

| Method | Path | What it does |
|---|---|---|
| POST | `/cases/{case_id}/coach` | Explain this moment |
| POST | `/cases/{case_id}/challenge` | Put a claim through the checker |
| POST | `/cases/{case_id}/ask` | Ask about this case |
| POST | `/cases/{case_id}/interview` | Question the board's owner, in a practice case |
| POST | `/cases/{case_id}/theory` | Test your own theory |
| GET | `/cases/{case_id}/debrief` | Look back on a closed case |
| GET | `/ai` | Which model services answer right now |

## Hidden faults

| Method | Path | What it does |
|---|---|---|
| POST | `/plants` | Hide a fault and get a code |
| POST | `/plants/{code}/open` | Open a fresh case from a code |

## Examples

All of these are real answers. Start the server first, as in [RUNNING.md](RUNNING.md). Long ones are shortened.

### Hold readings against a healthy board

```bash
curl -s localhost:8000/api/boards/esp32-dev/check \
  -H 'content-type: application/json' \
  -d '{"symptoms": [], "readings": [{"id": "V:+3.3V", "value": 0.1}, {"id": "V:VBUS", "value": 5.0}]}'
```

The answer holds a line for each reading, the leading suspects and the next test. Shortened here:

```json
{
  "rows": [
    {"id": "V:+3.3V", "label": "Voltage: 3.3 V rail", "state": "low", "display": "0.10 V", "healthy": "3.13 V to 3.46 V"},
    {"id": "V:VBUS", "label": "Voltage: 5 V from USB", "state": "ok", "display": "5.00 V", "healthy": "4.74 V to 5.23 V"}
  ],
  "headline": "1 of 2 readings is not what a healthy board shows.",
  "suspects": [{"part": "U3", "kind": "regulator", "value": "AMS1117-3.3", "p": 0.5834, "label": "U3 gives no output"}],
  "next": {"id": "S:hot", "label": "Does the supply cut out, or does anything smell or feel warm from a few centimetres away?"}
}
```

An open line on the ohms range is sent as `"value": null`.

### Turn a complaint into readings

```bash
curl -s localhost:8000/api/boards/esp32-dev/listen \
  -H 'content-type: application/json' \
  -d '{"text": "my esp wont boot, 3v3 rail is at 400mV"}'
```

```json
{
  "signs": [{"id": "no_run", "label": "The program does not run"}],
  "readings": [{"id": "V:+3.3V", "label": "Voltage: 3.3 V rail", "value": 0.4, "display": "0.40 V"}],
  "source": "worked out from the board"
}
```

### Ask about a part

```bash
curl -s localhost:8000/api/boards/esp32-dev/ask \
  -H 'content-type: application/json' \
  -d '{"question": "What does U3 do and how do I test it?"}'
```

```json
{
  "text": "U3 (AMS1117-3.3) is the voltage regulator. It turns 5 V into 3.3 V [1]. It takes in 4.99 V and gives out 3.29 V, and at about 115 mA it burns 0.19 W as heat [2]. If it dies, the 3.3 V rail falls from 3.29 V to 0.10 V [3].",
  "cites": [{"n": 3, "kind": "simulation", "label": "U3 giving no output", "detail": "The 3.3 V rail: 3.29 V to 0.10 V", "parts": ["U3"]}],
  "steps": ["Looked up U3 and its three lines", "Worked out the numbers for U3 from the solved circuit", "Simulated U3 giving no output"],
  "follow": ["What happens if U3 dies?", "How do I test U3?", "What should the 3.3 V rail read?"]
}
```

Every source names the parts and lines it is about. That is how the board lights up while you read. Send `readings` along, and the answer is about your board as it is now.

### Break a part

```bash
curl -s localhost:8000/api/boards/esp32-dev/break \
  -H 'content-type: application/json' \
  -d '{"part": "U3", "mode": "dead"}'
```

```json
{
  "label": "U3 gives no output",
  "symptoms": [
    {"id": "dark", "label": "The power light is off", "on": false},
    {"id": "no_run", "label": "The program does not run", "on": true}
  ],
  "readings": [{"test_id": "V:+3.3V", "label": "Voltage: 3.3 V rail", "healthy": "3.13 V to 3.46 V", "before": "3.29 V", "after": "0.10 V"}]
}
```

There it is, in one answer: the program does not run, and the light is still on.

### Find a board from a description

```bash
curl -s localhost:8000/api/library/find \
  -H 'content-type: application/json' \
  -d '{"text": "blue, USB-C, charges a battery"}'
```

```json
{
  "matches": [
    {"id": "lib-adafruit-micro-lipo-charger-usb-c", "why": "USB-C socket; battery charger; Adafruit Micro-Lipo Charger USB-C. It is black, not blue."},
    {"id": "usbc-power", "why": "USB-C socket; blue. No battery charger or battery plug in its file."}
  ]
}
```

### Catch a made-up part

Open a case with `POST /cases` and `{"board": "usbc-power", "mode": "practice"}`, then use its `id`:

```bash
curl -s localhost:8000/api/cases/$CASE/challenge \
  -H 'content-type: application/json' \
  -d '{"text": "U99 is shorted."}'
```

```json
{
  "blocked": true,
  "violations": [{"span": "U99", "rule": "unknown_part", "reason": "There is no U99 on this board. That part is made up."}]
}
```

## Answers that are not 200

Errors carry a `detail`. Those from the bench itself are sentences you can show to a person.

| Code | When | For example |
|---|---|---|
| `404` | A board, case or link does not exist | *"There is no board with that name."* |
| `409` | Right request, wrong moment | *"Swap a part first, then measure again."* |
| `422` | A value makes no sense, or the topic is refused | *"That reading is outside what this meter can show on this board. Check the unit."* |
| `428` | This server has not met your own board | Send it again with the board attached |
| `429` | Too many AI questions at once | *"Many people are asking at once."* |
| `503` | No service can read a photo right now | Everything else keeps working |

Next: [how it fits together](ARCHITECTURE.md) · [run it yourself](RUNNING.md)
