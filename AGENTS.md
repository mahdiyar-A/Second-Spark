# Second Spark: rules for any coding agent (Claude Code, Codex, or a person)

Second Spark is a detective game played on a real circuit board. Parts are suspects, meter
readings are clues, and the diagnosis is the verdict. It teaches repair while the repair happens.

**The one rule: the AI suggests; measurements and code decide.** A part is never called faulty
without a reading that supports it.

## Layout

| Path | Owns |
|---|---|
| `backend/second_spark/sexpr.py`, `board.py` | Reading KiCad files into parts, pads and nets |
| `backend/second_spark/circuit.py` | The electrical model and DC solver |
| `backend/second_spark/faults.py`, `engine.py` | Fault hypotheses, evidence, planner, verdict |
| `backend/second_spark/coach.py`, `verifier.py`, `router.py`, `prompts/` | The only code that touches a language model |
| `backend/second_spark/caselog.py`, `api.py` | SQLite case files and HTTP |
| `frontend/src` | React interface |
| `boards/<id>/` | Board file, licence, and hand-written `profile.json` |
| `bench/` | Fault benchmark and published results |

## Rules

1. `engine.py`, `circuit.py`, `faults.py` and `board.py` never import `coach`, `router` or an HTTP client. A test enforces this.
2. AI text reaches the screen only through `verifier.check`. No exceptions, including error paths.
3. Safety text is a fixed string in `safety.py`. Never generate it.
4. Practice mode never sends the hidden fault to the browser before the case is closed.
5. Never tune on the held-out benchmark set. If you change the engine after reading held-out results, say so in `bench/RESULTS.md`.
6. Simulated numbers are labelled "simulated" wherever they appear, including the README and video.
7. No new dependency without a reason in the commit message. No copied code: everything here is original.
8. Every board has its source URL, commit, author and licence in `boards/<id>/SOURCE.md`.
9. No secrets in the repo. Model keys come from environment variables.

## Commands

```
cd backend && pip install -e '.[dev]' && pytest -q && ruff check .
cd frontend && npm ci && npm run check && npm run build
python -m bench.run --split tune      # use while developing
python -m bench.run --split heldout   # only to publish
```

## Definition of done, for every change

A stranger who opens the page with no account can still finish a practice case; a wrong or
missing model answer still cannot change a verdict; and the change has a test that fails without it.
