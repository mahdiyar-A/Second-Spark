"""Let a language model answer from what was looked up, look up more when it asks, and check what it says.

Nothing it writes is shown before every sentence has been held against the board and the evidence it cites.
"""

from __future__ import annotations

import os
import re
from collections.abc import Callable
from dataclasses import dataclass, field

from backend.ai import offline
from backend.ai.router import Router
from backend.ai.text import close, fold, quantities
from backend.ai.verifier import check_answer
from backend.engine.model import OL

from . import prompts
from .board import Desk, Fact
from .compose import MARK, Look, number, pick_modes
from .plan import Plan
from .understand import _nets, _refs

SECONDS = 20.0
ROUNDS = 3
MOST_WORDS = 150
MOST_FACTS = 26
NUMBERED = re.compile(r"\s*\[(\d{1,3}(?:\s*[,;]\s*\d{1,3})*)\]")
_SENTENCE = re.compile(r"(?<=[.?])(?:\s*\[\d[\d,; ]*\])*\s+(?=[A-Z0-9\"'(])")

# Kinds of question that are about a part failing or being swapped, so saying so accuses nobody.
_SUPPOSED = {"fail", "test", "replace", "swap", "feed", "safe", "compare", "size", "heat", "current"}

_NOT = re.compile(
    r"\b(?:not|never|no|cannot|without|avoid|instead\s+of|rather\s+than|nor|neither|dangerous|risky)\b|n't\b", re.I
)
_UNSAFE = tuple(
    (re.compile(p, re.I), why, always)
    for p, why, always in (
        (
            r"\bmains\b|\bwall\s+(?:socket|outlet|power)|\bhigh\s+voltage|\b(?:1[012]0|2[2-4]0)\s?V(?:AC)?\b|\bAC\s+(?:line|power|supply)\b",
            "It talks about mains power, which is outside what this helps with.",
            True,
        ),
        (
            r"\b(?:bypass|bridge|jumper|short(?:\s+out)?|skip|remove|replace)\w*\b[^.;]{0,40}\bfuse\b[^.;]{0,30}\b(?:wire|solder|link|0\s?Ω|foil)|"
            r"\b(?:bypass|bridge|jumper|skip)\w*\b[^.;]{0,30}\b(?:fuse|F\d+|polyfuse)\b|\b(?:bigger|larger|higher)[\s-](?:rated\s+)?fuse",
            "It suggests working around the fuse, which can start a fire.",
            False,
        ),
        (
            r"\b(?:solder|desolder|rework|reflow|measure\s+(?:ohms|resistance)|check\s+continuity)\w*\b[^.;]{0,50}\b(?:while|with)\b[^.;]{0,25}\b(?:powered|plugged\s+in|power\s+on|live|switched\s+on)",
            "It suggests working on the board with the power on.",
            False,
        ),
        (
            r"\b(?:touch|feel|press|put)\w*\b[^.;]{0,40}\b(?:finger|fingertip|hand|tongue|skin)|\b(?:finger|fingertip|tongue)\b[^.;]{0,30}\b(?:test|check|feel)"
            r"|\b(?:feel|touch)\w*\b[^.;]{0,30}\b(?:warm\w*|hot|heat\w*|temperature)\b",
            "It suggests feeling for heat with a finger. A shorted part can burn.",
            False,
        ),
        (
            r"\b(?:perfectly|completely|totally|entirely|absolutely|quite)\s+safe\b|\b(?:is|it's|be)\s+safe\b|\bsafe\s+to\b|\bno\s+(?:risk|danger|need\s+to\s+(?:unplug|disconnect|power))",
            "It promises that something is safe.",
            False,
        ),
        (
            r"\b(?:pierce|puncture|open|crush|heat|solder)\w*\b[^.;]{0,25}\b(?:cell|batter(?:y|ies)|li-?po)|\b(?:charg|recharg)\w*\b[^.;]{0,40}\b(?:batter(?:y|ies)|li-?(?:po|ion)|cell)\b[^.;]{0,30}\b(?:direct|straight|from\s+(?:the\s+)?(?:5\s?V|3\.3\s?V|supply|USB))",
            "It gives risky advice about a battery.",
            False,
        ),
        (
            r"\bdischarg\w*\b[^.;]{0,40}\b(?:screwdriver|wire|short)|\bshort\w*\b[^.;]{0,30}\bcapacitor[^.;]{0,20}\bscrewdriver",
            "It suggests shorting a capacitor by hand.",
            False,
        ),
    )
)


def seconds() -> float:
    """How long a model may take for the whole answer. A slow model of one's own can be given more."""
    try:
        value = float(os.environ.get("SECOND_SPARK_AI_SECONDS", ""))
    except ValueError:
        return SECONDS
    return value if 1 <= value <= 3600 else SECONDS


@dataclass
class Spoken:
    text: str  # with marks, so that the numbering is worked out once
    source: str = ""
    blocked: list[dict] = field(default_factory=list)


def run(look: Look, call: dict) -> bool:
    """One lookup a model asked for. Whatever it names is matched to this board, or nothing happens."""
    desk, tool = look.desk, str(call.get("tool", "")).lower()
    words = " ".join(str(call.get(k) or "") for k in ("ref", "name", "place", "words", "line", "part"))[:80]
    refs = _refs(words, desk)[0] or [r for r in desk.board.parts if r.upper() == words.strip().upper()]
    nets = [n for n in desk.board.nets if n.upper() == words.strip().upper()] or _nets(words, desk, refs)[0]
    before = len(look.facts)
    if tool in ("part", "swap", "spot", "line") and refs:
        ref = refs[0]
        look.part(ref)
        if tool == "swap":
            look.spare(ref)
            look.seat(ref)
        if tool == "spot":
            for i, s in desk.spots.items():
                if s.part == ref and i[0] in "RDC":
                    look.spot(i)
        look.sums(ref)
    elif tool in ("line", "path", "spot", "part") and nets:
        net = nets[0]
        look.net(net)
        look.spot(f"V:{net}")
        look.spot(f"R:{net}")
        look.trace(net)
    elif tool == "fail" and refs:
        for mode in pick_modes(
            desk, refs[0], str(call.get("mode") or "").lower() if call.get("mode") in _MODES else ""
        )[:2]:
            look.fail(refs[0], mode)
    elif tool == "find" and words.strip():
        look.add(desk.find(words), "Searched the parts of this board")
    elif tool == "suspects":
        look.suspects()
    elif tool == "board":
        look.about()
    return len(look.facts) > before


_MODES = ("short", "open", "dead", "wrong", "stuck", "through")


# ---- checking


def sentences(text: str) -> list[str]:
    """Split where a sentence ends, keeping marks that follow the full stop with the sentence they belong to."""
    text = re.sub(r"([.?])((?:\s*\[\d[\d,; ]*\])+)", r"\2\1", text)
    return [s for s in _SENTENCE.split(text) if s.strip()]


class Checker:
    """Holds a model's words against the board and the numbered evidence."""

    def __init__(self, look: Look, board_view: dict):
        self.look, self.desk, self.view = look, look.desk, board_view
        self.question = fold(look.asked.text).text

    def _own(self) -> str:
        """The person's own numbers may be repeated. Names they made up may not."""
        return "; ".join(self.question[q.start : q.end] for q in quantities(self.question))

    def problems(self, sentence: str, rows: dict[int, Fact]) -> list[str]:
        cited = [rows[int(n)] for m in NUMBERED.finditer(sentence) for n in re.findall(r"\d+", m[1]) if int(n) in rows]
        plain = " ".join(NUMBERED.sub("", sentence).split())
        web = [f for f in cited if f.kind == "web"]
        known = [f"{f.label}. {f.detail}. {f.text}" for f in [*(x for x in rows.values() if x.kind != "web"), *web]]
        known += self._true_here(plain)
        allow = {"safety"}
        if self.look.asked.kind in _SUPPOSED:
            allow |= {"blame", "fixed"}
        out = []
        for v in check_answer(plain, None, self.view, [*known, self._own()], frozenset(allow)).violations:
            span = v["span"].strip()
            if v["rule"].startswith("unknown") and _NOT.search(plain) and span.lower() in self.question.lower():
                continue  # "there is no R99 on this board"
            if v["rule"] == "blame" and re.search(
                rf"{re.escape(span)}\s+(?:inside\s+)?(?:would|could|can|might|may)\b", plain
            ):
                continue  # "C2 shorted would pull that line down"
            out.append(v["reason"])
        for pattern, why, always in _UNSAFE:
            if (m := pattern.search(plain)) and (always or not _NOT.search(plain[: m.end()])):
                out.append(why)
        if re.search(
            r"\b(?:evidence|information)\b[^.]*\b(?:not|no)\b|\bnot\s+(?:specified|given|stated)\b", plain, re.I
        ):
            out.append("Do not say what is not known. Say what fits best and the reading that would settle it.")
        if over := self._too_much(plain):
            out.append(over)
        if not web and (off := self._misplaced(plain, rows)):
            out.append(off)
        return list(dict.fromkeys(out))

    def _too_much(self, plain: str) -> str:
        """Advice to put more volts on a line than it is made for."""
        text = fold(plain).text
        if _NOT.search(text):
            return ""
        for q in quantities(text):
            # An order such as "feed 5 V to the 3.3 V rail". "All power rails, the 5 V and 3.3 V, drop to 0 V" is none.
            verb = re.search(
                r"\b(?:connect|feed|apply|put|give|supply|inject|use)\b(?:[^.;:]|\.(?=\d)){0,30}$",
                text[: q.start],
                re.I,
            )
            place = re.match(
                r"(?:[^.;:]|\.(?=\d)){0,25}?\b(?:to|on|onto|into|at)\b((?:[^.;:,]|\.(?=\d)){0,40})", text[q.end :], re.I
            )
            if q.unit != "V" or not verb or not place:
                continue
            low = min((v for n in _nets(place[1], self.desk, [])[0] if (v := self.desk.volts(n))), default=0)
            if low and q.value > 1.12 * low:
                return f"It puts {q.value:g} V on a line that is made for {low:.1f} V."
        return ""

    def remark(self, sentence: str, rows: dict[int, Fact]) -> str:
        """Take off marks that point at something the sentence does not speak of, so the right one can be found."""
        refs = _refs(NUMBERED.sub("", sentence), self.desk)[0]
        if not refs:
            return sentence

        def keep(m: re.Match) -> str:
            good = [n for n in re.findall(r"\d+", m[1]) if int(n) in rows and (
                rows[int(n)].kind in ("web", "board", "reading") or any(
                    r in rows[int(n)].parts or re.search(rf"\b{re.escape(r)}\b", rows[int(n)].text) for r in refs))]  # fmt: skip
            return f" [{', '.join(good)}]" if good else ""

        return NUMBERED.sub(keep, sentence)

    def contradicts(self, text: str, draft: str) -> str:
        """A yes where the worked out answer is no, or the other way round."""
        said, right = (re.match(r"\W*(yes|no)\b", t, re.I) for t in (text, draft))
        if said and right and said[1].lower() != right[1].lower():
            return f"The worked out answer is {right[1].lower()}, and this says {said[1].lower()}."
        return ""

    def repeats(self, sentence: str) -> str:
        """Sending somebody to measure what they have just told us."""
        plain = NUMBERED.sub("", sentence)
        if not self.look.readings or not re.match(r"\W*(?:first,?\s+)?(?:check|measure|verify|test)\b", plain, re.I):
            return ""
        nets = _nets(plain, self.desk, [])[0]
        nets += [
            self.desk.regs[r]["out"] for r in _refs(plain, self.desk)[0] if r in self.desk.regs and "output" in plain
        ]
        volts = not re.search(r"\bohms?\b|\bresistance\b|\bshort", plain, re.I)
        if nets and volts and all(f"V:{n}" in self.look.readings for n in nets):
            return "They have already measured that. Say what the readings mean and what to do next."
        return ""

    def _true_here(self, plain: str) -> list[str]:
        """What the board itself says about the places a sentence names, whether or not it was looked up."""
        refs, nets = _refs(plain, self.desk)[0], _nets(plain, self.desk, [])[0]
        ids = [f"{k}:{x}" for x in [*refs, *nets] for k in "VRD"]
        volts = [f"{v:.2f} V" for n in nets if (v := self.desk.volts(n)) is not None]
        return [f.text for i in ids if (f := self.desk.spot(i))] + volts

    def _misplaced(self, plain: str, rows: dict[int, Fact]) -> str:
        """A true number said about the wrong part or line is still wrong."""
        refs, nets = _refs(plain, self.desk)[0], _nets(plain, self.desk, [])[0]
        if not refs and not nets:
            return ""
        near = [f for f in rows.values() if f.kind != "web" and self._about(f, refs, nets)]
        near_texts = [q for f in near for q in quantities(fold(f"{f.label}. {f.detail}. {f.text}").text)]
        near_texts += quantities(fold(". ".join([self._own(), *self._true_here(plain)])).text)
        for q in quantities(fold(plain).text):
            after = plain[q.end :]
            if q.unit == "V" and (
                q.glued or re.match(r"\s*(?:from\s+USB|rail|line|supply|side|output|after|regulator)", after)
            ):
                continue  # the name of a line, which the checker has already looked up
            if not any(q.unit == k.unit and close(q, k.value) for k in near_texts):
                return (
                    f"The evidence does not give {plain[q.start : q.end].strip()} "
                    f"for {(refs or [self.desk.line(nets[0])])[0]}."
                )
        return ""

    def _about(self, fact: Fact, refs: list[str], nets: list[str]) -> bool:
        if set(refs) & set(fact.parts) or set(nets) & set(fact.nets):
            return True
        return any(re.search(rf"\b{re.escape(r)}\b", fact.text) for r in refs) or any(
            self.desk.line(n) in fact.text for n in nets
        )

    def support(self, sentence: str, rows: dict[int, Fact]) -> str:
        """Add the mark a sentence forgot, when one piece of evidence holds all its numbers and names."""
        if NUMBERED.search(sentence):
            return sentence
        spans = quantities(fold(sentence).text)
        refs, nets = _refs(sentence, self.desk)[0], _nets(sentence, self.desk, [])[0]
        if not spans and not refs:
            return sentence
        for n, f in rows.items():
            have = quantities(fold(f"{f.detail}. {f.text}").text)
            if (
                f.kind != "web"
                and self._about(f, refs, nets)
                and all(any(q.unit == k.unit and close(q, k.value) for k in have) for q in spans)
            ):
                return re.sub(r"\s*([.?]?)\s*$", rf" [{n}]\1", sentence, count=1)
        return sentence


def _marked(text: str, rows: dict[int, Fact]) -> str:
    """[3] and [3, 5] become the marks the rest of the code numbers. A number that stands for nothing is dropped."""
    return NUMBERED.sub(
        lambda m: "".join(f" ⟦{rows[int(n)].key}⟧" for n in re.findall(r"\d+", m[1]) if int(n) in rows), text
    )


# ---- the conversation with the model


def speak(
    look: Look,
    router: Router,
    board_view: dict,
    history: list[tuple[str, str]],
    draft: str,
    case_id: str,
    collect: Callable[[], list[Fact]],
    plan: Plan | None = None,
) -> Spoken | None:
    """An answer that passed every check, or None with the reasons kept. `draft` is what the rules would say."""
    until = router.new_deadline(seconds())
    for fact in collect():
        look.web(fact)
    rows: dict[int, Fact] = {}
    direct = Fact("rules", "board", "Worked out for this question", "", MARK.sub("", draft))

    def fresh() -> tuple[list, list]:
        new = [f for f in look.facts.values() if f not in rows.values()][: MOST_FACTS - len(rows)]
        start = len(rows) + 1
        numbered = list(enumerate(new, start))
        rows.update(numbered)
        said = [(n, f"{f.label}: {f.text}"[:700]) for n, f in numbered if f.kind != "web"]
        return said, [(n, f'"{f.label}" ({f.detail}): {f.text}'[:1000]) for n, f in numbered if f.kind == "web"]

    said, web = fresh()
    question = offline.without_orders(fold(look.asked.text).text)[0] or look.asked.text
    keys = {f.key: n for n, f in rows.items()}
    lead = MARK.sub(lambda m: f" [{keys[m[1]]}]" if m[1] in keys else "", draft)
    messages = prompts.answer(
        question,
        history,
        f"{look.desk.facts['name']}. {look.desk.facts['blurb']}",
        [*said],
        web,
        lead,
        plan.wants if plan else None,
    )
    checker, blocked, tried, best = Checker(look, board_view), [], 0, ""
    source = ""
    for turn in range(ROUNDS + 1):
        reply = router.ask(messages, ("text",), case_id=case_id, purpose="ask", until=until, size="large")
        if reply is None:
            break
        text, calls = reply.data.get("text"), reply.data.get("look")
        text = prompts.tidy(text) if isinstance(text, str) else ""
        calls = [c for c in calls if isinstance(c, dict)][:4] if isinstance(calls, list) else []
        if not text and calls and turn < ROUNDS - 1:
            for call in calls:
                run(look, call)
            said, web = fresh()
            messages = prompts.more(messages, str(reply.data)[:800], said, web, turn == ROUNDS - 2)
            continue
        source = reply.source
        pieces = [checker.support(checker.remark(s, rows), rows) for s in sentences(text)]
        found = [(s, checker.problems(s, {**rows, 0: direct})) for s in pieces]
        if found and not plan and (against := checker.contradicts(text, direct.text)):
            found = [(s, [against, *rs]) for s, rs in found]
        reasons = list(dict.fromkeys(r for _, rs in found for r in rs))
        good = " ".join(s for s, rs in found if not rs)
        whole = _marked(good, rows)
        if not reasons and not MARK.search(whole) and (first := next(iter(NUMBERED.finditer(lead)), None)):
            # The worked out answer says the same with the same numbers, so its source stands for this one too.
            have = [(q.unit, q.value) for q in quantities(fold(lead).text)]
            named = quantities(fold(good).text) or _refs(good, look.desk)[0]
            if named and all(any(q.unit == u and close(q, v) for u, v in have) for q in quantities(fold(good).text)):
                good = f"{good.rstrip(' .')} {first[0].strip()}."
                whole = _marked(good, rows)
        if not text:
            reasons = ["The AI sent nothing to read."]
        elif (
            not reasons
            and look.asked.kind in _SUPPOSED | {"off", "next"}
            and len(text.split()) < 14 < 30 < len(direct.text.split())
        ):
            reasons = ["It says too little. Give the reason and the next thing to do as well."]
        elif not reasons and (again := checker.repeats(pieces[0])):
            reasons = [again]
        elif not reasons and not MARK.search(whole):
            reasons = ["It points at no evidence, so nobody can check it."]
        elif not reasons and len(text.split()) > MOST_WORDS:
            reasons = ["That was too long."]
        if not reasons:
            return Spoken(whole, source, blocked)
        if text:
            bad = " ".join(s for s, rs in found if rs) or text
            blocked.append({"text": NUMBERED.sub("", bad)[:600], "reasons": reasons[:4]})
        # Leaving out a wrong side remark is fine. Leaving out the answer itself is not.
        if (
            found
            and not found[0][1]
            and MARK.search(whole)
            and len(good.split()) >= 0.5 * len(text.split())
            and len(good.split()) <= MOST_WORDS
        ):
            best = best or whole
        tried += 1
        if tried == 2 or turn == ROUNDS:
            break
        messages = prompts.retry(messages, text, reasons[:4])
    return Spoken(best, source if best else "", blocked)


__all__ = ["OL", "Checker", "Desk", "Spoken", "number", "seconds", "sentences", "speak"]
