# Running it

[Quick start](#quick-start) · [Working on it](#working-on-it) · [Settings](#settings) · [Tests](#tests) · [Deploying](#deploying) · [Adding a board](#adding-a-board) · [When it does not start](#when-it-does-not-start)

---

**One server, one web page, no account and no key.** The solver, the suspects, the work cards and the checker all run on your own machine. A key only adds the parts where a model reads or writes words.

## Quick start

You need **Python 3.11+** and **Node 22**. No key is needed.

```bash
git clone https://github.com/mahdiyar-A/Second-Spark.git
cd Second-Spark
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e '.[dev]'
cd web && npm ci && npm run build && cd ..
uvicorn backend.api.routes:app --port 8000
```

Open <http://localhost:8000>. The server also serves the built web page.

![The first screen, with the drawer of boards](img/library.webp)

**First thing to try:** the [short tour](DEMO.md) works the same on your own copy.

### What a key adds

| | Without a key | With one free key |
|---|---|---|
| Healthy readings, suspects, next test, verdict | all of it | the same, no model involved |
| Work card and *I am stuck* | worked out from the board | also worded for you |
| Understanding a complaint | by rules | also unusual wording |
| Questions | the common ones | nearly anything about the board |
| Photo of a board | not available | reads the markings and finds the board |

## Working on it

Two terminals, both from the project folder:

```bash
uvicorn backend.api.routes:app --reload --port 8000
```

```bash
cd web && npm run dev              # http://localhost:5173, passes /api on to port 8000
```

## Settings

All settings are environment variables, and all are optional.

### Model keys

Set any one. With several, the router moves on when one is busy or fails.

| Variable | Service |
|---|---|
| `GROQ_API_KEY` | [Groq](https://console.groq.com/keys). A good first choice: free, quick, and it can read photos |
| `GEMINI_API_KEY` | Google Gemini |
| `OPENROUTER_API_KEY` | OpenRouter, free models only |
| `CEREBRAS_API_KEY`, `SAMBANOVA_API_KEY`, `NVIDIA_API_KEY` | More free tiers |
| `OLLAMA_BASE_URL` | Ollama on your own machine |
| `MISTRAL_API_KEY`, `HF_TOKEN`, `TOGETHER_API_KEY`, `FIREWORKS_API_KEY`, `DEEPINFRA_API_KEY` | Paid services, asked last |

### Model behaviour

| Variable | Default | What it does |
|---|---|---|
| `AI_PROVIDERS` | all with a key | The order to ask in, such as `groq,openrouter` |
| `GROQ_MODELS`, `OPENROUTER_MODELS`, … | built in | Choose the models of one service |
| `AI_MODE` | `live` | `off` for rules only. `record` and `replay` are for tests |
| `AI_DEADLINE` | `8` | Seconds for one model job, retries included |
| `AI_CALLS_PER_CASE` | `60` | Budget for one case |
| `SECOND_SPARK_AI_SECONDS` | `20` | Seconds for answering a question. Raise it for a slow local model |

`GET /api/ai` shows which services answer.

### The app

| Variable | Default | What it does |
|---|---|---|
| `SECOND_SPARK_DB` | `second_spark.db` | Where cases are kept |
| `SECOND_SPARK_SEAL_KEY` | not set | Encrypts each case into its own id, for hosts with no lasting disk |
| `SECOND_SPARK_OUTSIDE` | `on` | `off` never searches Electronics Stack Exchange |
| `STACKEXCHANGE_KEY` | not set | A higher daily limit for that search |

## Tests

```bash
ruff check .                                   # style
pytest -q                                      # 1,836 server tests, no network needed
cd web && npm run check                        # types, lint and 126 interface tests
WEB_URL=http://localhost:8000 npm run e2e      # 18 browser tests against a running server, needs Google Chrome
```

The benchmark has [its own page](BENCHMARK.md). CI runs all of it on every push, except the held-out set.

What the server tests cover:

| Area | Files |
|---|---|
| File readers, damaged and odd files included | `test_board`, `test_eagle`, `test_formats`, `test_reader_stress` |
| Solver, odds, planner and verdict | `test_circuit`, `test_model`, `test_engine`, `test_bench` |
| Every library board opens and solves | `test_library` |
| The checker and the router | `test_ai_verifier`, `test_ai_router`, `test_ai_offline`, `test_ai_data`, `test_health` |
| Answers to 153 real-sounding questions, slang included | `test_answer_quality`, `test_answer_wording` |
| Questions, complaints, photos and work cards | `test_lookup`, `test_lookup_model`, `test_photo_listen`, `test_partner`, `test_mend` |
| HTTP | `test_api`, `test_workshop` |

## Deploying

**Vercel.** The repository is ready to import. Set `SECOND_SPARK_SEAL_KEY` to a long random value, because there is no lasting disk, and add a model key if you have one. Every push to `main` then deploys.

**Anywhere else.** Build the web page, then run the `uvicorn` command. One process is enough. Keep `second_spark.db` on a disk that survives restarts, or set the seal key.

## Adding a board

Create `boards/<id>/` with four files, and it appears in the drawer:

| File | What it holds |
|---|---|
| `board.kicad_pcb` | The design |
| `expected.yaml` | Name, source, supply, regulators, line names and what each part is for |
| `faults.yaml` | Which parts can fail, how, and how likely |
| `LICENSE` | The designer's licence |

The easiest start is a copy of `boards/usbc-power`, which has only 8 parts.

## When it does not start

| You see | Do this |
|---|---|
| A page that only says *Not Found* | The web page is not built. Run `npm ci && npm run build` in `web/`, then start the server again |
| `No module named backend` | Run `uvicorn` from the project folder, with the virtual environment active |
| `Address already in use` | Another program has port 8000. Add `--port 8001` |
| Answers never sound like an AI | Open `/api/ai`. It lists each service and what it answered |
| *Reading a photo* is not possible | It needs a service that can see, such as Groq or Gemini |
| A local model is always cut off | Raise `AI_DEADLINE` and `SECOND_SPARK_AI_SECONDS` |

Next: [the API](API.md) · [the architecture](ARCHITECTURE.md)
