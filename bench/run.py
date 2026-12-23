"""Run the benchmark: python -m bench.run --split tune|heldout [--count N] [--json FILE]

All numbers are SIMULATED. The simulated boards drift, the meter is noisy, probes slip and fault sizes vary, but
they share the engine's circuit diagram, so real boards will do worse. The rough bench has three times the drift and
three times the slips, to show how quickly the results fall off.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import statistics
import sys
import time
from dataclasses import asdict, dataclass

from backend.ai.router import Router
from backend.engine.hypotheses import Predictions
from backend.engine.model import board_ids, load_model
from backend.engine.planner import run_alone
from backend.engine.update import by_part, posterior

from . import ai
from .inject import cases


@dataclass(frozen=True)
class Result:
    board: str
    seed: int
    fault: str
    listed: bool
    state: str
    named: str | None
    right: bool
    rank: int  # of the true part; 0 if it is not on the engine's list
    clues: int
    ms: float


def judge(pred, truth, state: str, named: str | None, ranked: list, clues: int, ms: float) -> Result:
    rank = ranked.index(truth.part) + 1 if truth.listed and truth.part in ranked else 0
    right = truth.listed and named == truth.part
    return Result(pred.model.id, truth.seed, truth.label, truth.listed, state, named, right, rank, clues, ms)


def play(pred: Predictions, split: str, count: int, at_random: bool = False, condition: str = "normal") -> list[Result]:
    found = []
    for truth, bench in cases(pred.model, split, count, condition):
        r = random.Random(truth.seed)
        order = (lambda _, plans, r=r: r.choice(plans).test.id) if at_random else None
        began = time.perf_counter()
        case, verdict = run_alone(pred, truth.symptoms, bench.read, order)
        took = (time.perf_counter() - began) * 1000
        parts = by_part(pred, posterior(pred, case))
        ranked = sorted((p for p in parts if p), key=lambda p: -parts[p])
        found.append(judge(pred, truth, verdict.state, verdict.part, ranked, len(case.clues), took))
    return found


def interval(hits: int, total: int) -> str:
    """A share with its 95% Wilson interval."""
    if not total:
        return "none"
    z, p = 1.96, hits / total
    middle = (p + z * z / (2 * total)) / (1 + z * z / total)
    half = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / (1 + z * z / total)
    return f"{p:.1%} ({max(middle - half, 0):.1%} to {min(middle + half, 1):.1%})"


def summary(results: list[Result]) -> dict[str, str]:
    known = [r for r in results if r.listed]
    odd = [r for r in results if not r.listed]
    solved = [r for r in results if r.state == "solved"]
    return {
        "cases": str(len(results)),
        "right part named": interval(sum(r.right for r in known), len(known)),
        "right part in top 1": interval(sum(r.rank == 1 for r in known), len(known)),
        "right part in top 3": interval(sum(1 <= r.rank <= 3 for r in known), len(known)),
        "confident and wrong": interval(sum(not r.right for r in solved), len(results)),
        "listed fault left not solved": interval(sum(r.state != "solved" for r in known), len(known)),
        "unlisted fault correctly not solved": interval(sum(r.state != "solved" for r in odd), len(odd)),
        "clues per case (mean)": f"{statistics.mean(r.clues for r in results):.1f}",
        "time per case (median)": f"{statistics.median(r.ms for r in results):.0f} ms",
    }


def table(columns: dict[str, dict[str, str]]) -> str:
    rows = [["", *columns]] + [[key, *(c[key] for c in columns.values())] for key in next(iter(columns.values()))]
    widths = [max(len(row[i]) for row in rows) for i in range(len(rows[0]))]
    return "\n".join("  ".join(cell.ljust(w) for cell, w in zip(row, widths, strict=True)).rstrip() for row in rows)


def compare_ai(preds: list[Predictions], split: str, count: int, router: Router) -> None:
    same = [r for p in preds for r in play(p, split, count)]
    helped = [r for p in preds for r in ai.from_words(p, split, count, judge, router)]
    calls = len(router.log)
    answers = [ai.chat_alone(p, split, count, judge, router) for p in preds]
    chat, silent = [r for found, _ in answers for r in found], sum(n for _, n in answers)
    print(f"\nLanguage model comparison, {len(same)} faults\n")
    columns = {"engine alone": same, "engine + live coach": helped}
    if chat:
        columns["chat model alone"] = chat
    print(table({name: summary(found) for name, found in columns.items()}))
    print(f"\nModel calls: {calls} for the coach, {len(router.log) - calls} for the chat model alone.")
    print(f"The chat model gave no usable answer in {silent} cases, which are left out of its column.")


def main() -> int:
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("--split", choices=("tune", "heldout"), default="tune")
    ask.add_argument("--count", type=int, default=100, help="cases per board")
    ask.add_argument("--json", help="write every result to this file")
    ask.add_argument("--max-wrong", type=float, help="fail if the share of confident wrong verdicts is above this")
    ask.add_argument("--ai", type=int, default=0, metavar="N", help="also compare live models on N cases per board")
    args = ask.parse_args()

    preds = [Predictions(load_model(b)) for b in board_ids()]
    engine = [r for p in preds for r in play(p, args.split, args.count)]
    chance = [r for p in preds for r in play(p, args.split, args.count, at_random=True)]

    words = [r for p in preds for r in ai.from_words(p, args.split, args.count, judge)]
    rough = [r for p in preds for r in play(p, args.split, args.count, condition="rough")]

    print(f"SIMULATED benchmark, {args.split} set, {len(engine)} injected faults\n")
    compared = {
        "engine alone": engine, "engine + rule-based coach": words,
        "random test order": chance, "engine, rough bench": rough,
    }  # fmt: skip
    print(table({name: summary(results) for name, results in compared.items()}))
    print("\nEngine alone, by board\n")
    print(table({p.model.id: summary([r for r in engine if r.board == p.model.id]) for p in preds}))
    failures = [r for r in engine if (not r.right if r.listed else r.state == "solved")]
    print(f"\nEvery case it did not get right ({len(failures)})")
    for r in failures:
        said = f"said {r.named}" if r.named else "not solved"
        print(f"  {r.board} seed {r.seed}: {r.fault} -> {said}, true part ranked {r.rank or 'n/a'}, {r.clues} clues")
    live = Router.from_env()
    if not live.available:
        print("\nLanguage model comparisons: not run, because no model key is set.")
    elif args.ai:
        compare_ai(preds, args.split, args.ai, live)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump({"split": args.split, "simulated": True, "results": [asdict(r) for r in engine]}, f, indent=1)

    wrong = sum(r.state == "solved" and not r.right for r in engine) / len(engine)
    if args.max_wrong is not None and wrong > args.max_wrong:
        print(f"\nFAILED: {wrong:.1%} confident wrong verdicts is above the limit of {args.max_wrong:.1%}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
