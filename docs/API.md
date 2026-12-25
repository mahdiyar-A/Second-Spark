# API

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

## Example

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
