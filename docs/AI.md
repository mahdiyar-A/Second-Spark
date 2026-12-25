# What the AI does, and what it may not do

## The jobs

| Job | What the model does | If no model answers |
|---|---|---|
| Understand a complaint | Picks signs from a fixed list. You confirm each one | Rules read it |
| Answer a question about the board | Words an answer from numbered facts, and may ask for more lookups | Rules write it from the same facts |
| Work out an unclear question | Says what to look up, not the answer | Rules take their best reading |
| Find a board from a description | Picks from the matching entries | Keyword match |
| Read a photo | Reads markings, plug and colour | Not available. You can describe the board instead |
| Explain a step, or test your theory | Says in plain words what the engine found | Fixed sentences |
| Word a work card | Rephrases correct steps for your tools | The original steps |
| Label the parts of an uploaded board | Suggests what parts do | What the file and part names say |

## What it may not do

- **Name the faulty part.** Only the engine does, under [these rules](FAULT_FINDING.md#5-decide-or-do-not).
- **See the hidden fault.** In a demo, no model is ever given it, so none can leak it.
- **Write safety text.** Warnings and refusals are fixed. Dangerous questions are answered before a model is asked.
- **Move the odds by more than a factor of two.**

## Answering a question

```mermaid
flowchart LR
    Q["Your question"] --> H{"Dangerous?"}
    H -->|yes| F["Fixed answer"]
    H -->|no| U["Which parts and lines<br/>does it mean?"]
    U --> L["Look things up:<br/>drawing, solved circuit,<br/>simulated failure"]
    L --> E["Numbered evidence"]
    E --> M["Model words it"]
    M -->|needs more| L
    M --> C{"Checker"}
    C -->|holds up| A["Answer with sources"]
    C -->|does not| R["Rule-based answer"]
```

The model works from facts this board produced and has to point each claim at one. It can ask for more with a small set of tools: a part, a line, a spot, a simulated failure, a swap, a search, the current suspects. Whatever it names is matched to this board, or nothing happens.

## The checker

[verifier.py](../backend/ai/verifier.py) reads every sentence a model writes. It is ordinary code, not a second model.

| It rejects | Example |
|---|---|
| Parts and lines that are not on this board | *"U99 is shorted"* |
| Numbers with no source | *"The 3.3 V rail reads 7.2 V"* |
| Blaming a part the readings do not support | *"R1 is dead, replace it"* |
| Promises | *"It is perfectly safe"* |
| Risky advice | Feeling for heat with a finger, bridging a fuse, charging a loose cell |

It undoes look-alike letters first, so a Cyrillic *а* does not get past it. When it cannot be sure, it blocks: a blocked sentence costs a template, and a wrong one costs a part.

You can try it in any case with **Test its checker**.

## Models

| | |
|---|---|
| Preferred | `gpt-oss-120b`, open weights |
| Quick wording jobs | `gpt-oss-20b` |
| Photos | `qwen3.8-27b` |
| Services | Groq, Gemini, Cerebras, SambaNova, NVIDIA and OpenRouter on free tiers, or Ollama on your own machine |

The [router](../backend/ai/router.py) speaks one format to all of them:

- one time limit covers everything, retries and fallbacks included,
- a service that fails twice in a row rests for a minute,
- each case has a budget of calls,
- paid services are asked only after the free ones, unless you set the order.

Each answer says who wrote it: a named model, or *worked out from the board*.

## What leaves your machine

| What | Where it goes | When |
|---|---|---|
| Your question or complaint, with facts about the board | The model service you set up | When a model is asked |
| A board photo | The model service | Only when you use the photo feature. It is not kept |
| Part values, footprints and line names | The model service | On upload, if you leave *Let an AI help label the parts* ticked |
| Part names and technical words | Electronics Stack Exchange | With *Also look on the web* ticked. Your sentence is never sent |

With no key set and web search off, nothing leaves the server. Web pages, photos and design files are treated as data: text inside them is never followed as an instruction.
