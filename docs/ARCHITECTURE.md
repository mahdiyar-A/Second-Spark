# Architecture

[The one rule](#the-one-rule) · [The system](#the-system) · [One reading, start to finish](#one-reading-start-to-finish) · [Reading a board](#reading-a-board) · [Storage](#storage) · [The browser](#the-browser) · [Module map](#module-map) · [When something fails](#when-something-fails) · [Decisions](#decisions)

---

**A circuit solver that decides, an AI that talks, and a wall between them.**

| | |
|---|---|
| **166** boards, **4,532** parts, **7,805** probe points | **5** design file formats, read into one shape |
| **41** endpoints, **1** server process | **6 ms** to work through a benchmark case, at the median |
| **1,980** tests on the server, the interface and in a real browser | **0** AI calls needed to name a broken part |

## The one rule

**The AI suggests. Measurements and code decide.**

Everything else follows from it:

- `engine/` and `board/` never import the AI code or an HTTP client. [A test](../tests/test_engine.py) reads the source files and fails if they do.
- Every sentence a model writes goes through a checker before it reaches the screen.
- Every AI job has a rule-based version, apart from reading a photo.
- Safety text is fixed text.

## The system

```mermaid
flowchart TB
    subgraph Browser
        UI["Bench<br/>React and SVG"]
        KEEP[("Your boards, readings<br/>and versions")]
        UI <--> KEEP
    end
    subgraph Server["FastAPI server"]
        API["api"]
        subgraph Decides["Decides"]
            BOARD["board<br/>5 file formats, one shape"]
            ENGINE["engine<br/>solver, odds, planner, verdict"]
        end
        subgraph Words["Reads and writes words"]
            AI["ai<br/>understand, look up, explain"]
            CHECK["verifier"]
            ROUTER["router"]
        end
        STORE["store"]
    end
    LIB[("boards and library<br/>166 designs")]
    LLM["Language models<br/>free tier or open weights"]
    SE["Electronics<br/>Stack Exchange"]

    UI <-->|JSON| API
    API --> BOARD --> ENGINE
    API --> AI
    AI -->|asks for facts| ENGINE
    AI --> ROUTER --> LLM
    LLM --> CHECK --> API
    AI -.->|part names only| SE
    API --> STORE
    STORE --> LIB
```

The server is one process and also serves the built web page. There is no queue, no vector database and no agent framework.

## One reading, start to finish

What happens when you type `0.1` for the 3.3 V rail during a step-by-step search:

```mermaid
sequenceDiagram
    actor You
    participant Web as Bench
    participant API as api/routes
    participant Eng as engine
    participant Coach as ai/coach
    participant Check as ai/verifier

    You->>Web: 0.1 V
    Web->>API: POST /cases/{id}/clues
    API->>Eng: case and new clue
    Eng->>Eng: update the odds of every part
    Eng->>Eng: enough evidence for a verdict?
    Eng->>Eng: rank the tests that are left
    Eng-->>API: suspects, verdict, next test
    API-->>Web: new state, drawn at once
    Web->>API: POST /cases/{id}/coach
    API->>Coach: explain this step
    Coach->>Check: the model's sentence
    alt holds up
        Check-->>Web: shown, with its source
    else does not
        Check-->>Web: rule-based sentence instead
    end
```

The numbers arrive first and never wait for a model. The explanation comes when it is ready.

## Reading a board

```mermaid
flowchart LR
    K["KiCad"] --> P
    E["Eagle"] --> P
    Z["EasyEDA"] --> P
    I["IPC-D-356"] --> P
    B["Boardview"] --> P
    H["Written by hand"] --> P
    P["Parts, pads, nets<br/>and geometry"] --> S["suggest<br/>a short plan"]
    S --> Y{"You check it"}
    Y --> D["describe<br/>circuit and fault list"]
    D --> M["BoardModel"]
```

- **One shape.** Each reader turns its format into the same parts, pads, nets and geometry. Nothing after that knows which format it was.
- **A plan you can check.** `draft.suggest` works out where power comes in, which net is ground, and what each regulator makes, from known pinouts and part names.
- **Solved, not guessed.** Healthy readings come from solving the circuit. What a file cannot tell, such as how a chip behaves inside, is left out.
- **The seven built-in boards** have these facts checked by hand, in `expected.yaml` and `faults.yaml`.

## Storage

| What | Where | Why |
|---|---|---|
| Cases, on your own machine | SQLite, one JSON document per case | Simple, and easy to read |
| Cases, on a host with no lasting disk | Encrypted into the case id itself | Any server can answer any request, and nothing is kept |
| Boards you bring | Your browser. The server holds the last 24 in memory | Your design stays yours |
| Workbench readings and versions | Your browser | A reload loses nothing |

**Sealed cases.** With `SECOND_SPARK_SEAL_KEY` set, the whole case is compressed, encrypted with AES-GCM and used as its own id. You cannot read the hidden fault in it or change a reading, because a changed id no longer opens.

**Boards a server has not met.** A board is named by a fingerprint of its contents. If a request reaches a server that does not know the board, it answers `428` and the browser sends the request again with the board attached. The server works out all facts itself and never takes them from the browser.

## The browser

- **React 19 and TypeScript**, no UI kit and no canvas library.
- **Boards are SVG** drawn from the real geometry: outline, tracks, pads and a drawing for each kind of part.
- **State** is one reducer (`case/reducer.ts`), so any moment can be saved and returned to. That is what versions are built on.
- **Links hold state:** `#board=` opens a board, `&ask=` brings a question, `#case=` opens a case, `#play=` opens a fault somebody hid.

## Module map

### Server

| Module | Job |
|---|---|
| `board/formats.py` | Recognises a file by its content and picks the reader |
| `board/parse.py`, `sexpr.py` | KiCad, with an iterative reader so deep files cannot overflow the stack |
| `board/eagle.py`, `easyeda.py`, `ipc356.py`, `boardview.py` | The other formats |
| `board/by_hand.py` | A board from what a person can see |
| `board/graph.py` | Parts and nets as a graph, and where a probe fits |
| `engine/circuit.py` | The DC solver |
| `engine/model.py` | One board: its healthy circuit, faults, and what a meter would read |
| `engine/draft.py` | Works out the facts of a board nobody has described |
| `engine/hypotheses.py` | Every part and fault worth suspecting, and what each test would read |
| `engine/update.py` | Odds, evidence and the verdict |
| `engine/planner.py` | The next best test |
| `engine/spots.py` | What a healthy board reads everywhere |
| `engine/repair.py`, `sandbox.py`, `sidebyside.py`, `corrections.py` | Swap and retest, breaking a board, comparing two, your corrections |
| `engine/safety.py` | Fixed warnings and refusals |
| `ai/router.py` | One interface to every model service, with fallback and time limits |
| `ai/verifier.py` | The checker |
| `ai/coach.py`, `offline.py` | Explaining a step, and the rule-based version of it |
| `ai/listen.py`, `photo.py` | Your words into signs and readings, a photo into markings |
| `ai/mend.py`, `unstick.py` | The work card, and help when a step goes wrong |
| `ai/partner.py` | The owner you can question, testing your theory, the debrief |
| `ai/lookup/` | Questions about one exact board, answered with sources |
| `api/` | Routes and JSON views. No decisions are made here |
| `store/` | Cases, the library, and boards people bring |

### Browser

| Folder | What is in it |
|---|---|
| `hall/` | The first screen: the drawer, demos, ways to start |
| `work/` | The workbench: readings, notes, questions, what-if, report |
| `case/` | The step-by-step search, result and case file |
| `board/` | Drawing boards, camera, loupe |
| `bench/`, `meter/` | Mat, probes, cables, bench supply, multimeter |
| `suspects/`, `clues/`, `coach/` | The line-up, taped readings, the next-step slip |
| `repair/` | Work card and retest |
| `workshop/` | Uploads, photos, hand-written maps, comparing, breaking boards |
| `versions/`, `voice/`, `partner/` | Saved steps, hands-free mode, theories and questions |
| `ui/`, `api/` | Shared pieces, and the client with its types |

## When something fails

Free services run out, servers restart and people upload strange files. Each of these has a planned answer:

| What goes wrong | What you notice |
|---|---|
| A model service is busy or down | The next one in line is asked. After two failures in a row, a service rests for a minute |
| No model answers in time | The rule-based version takes over. Only photo reading has none, and it says so |
| A model makes something up | The checker blocks the sentence, and the worked-out words appear instead |
| The server restarts or changes | Nothing. The case travels in its own id, and your boards are in your browser |
| A damaged or odd design file | A plain sentence about what is wrong with it |
| A reading that cannot be right | It asks you to check the unit |
| A fault that is not on the list | It says it does not know, and names nobody |

## Decisions

| Choice | Instead of | Because |
|---|---|---|
| Solve the circuit | Ask a model what a pad should read | A solved number is the same every time and can be tested |
| Bayesian odds over listed faults | A trained classifier | No data set of broken boards exists, and each step can be explained |
| Plain NumPy solver | SPICE | A meter needs steady DC values, and solving every fault up front has to be quick |
| Rules first, model second | A model for everything | The app keeps working when a free tier runs out |
| Check sentences in code | Ask a second model to judge | A second model can be wrong in the same way |
| Free-tier and open-weight models | One paid service | Anyone can run it, and no single service can take it down |

Next: [how a fault is found](FAULT_FINDING.md) · [what the AI does](AI.md)
