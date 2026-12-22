"""What the user reads is the answer, not the way there.

19 December: an explanation went "Wait, let me re-calculate ... Let me re-read
the options", another ended in `", done "answered`, and a third told the user
that "the task is to write every X Y on the 0-1000 grid"."""

from __future__ import annotations

import re

from .look import _ask

# The end of a reply that ran on into the next command line.
_COMMANDS_AFTER = re.compile(
    r"""["”“]?\s*[,;.]?\s*(?:and\s+(?:then\s+)?)?\bdone\s+["“”](?:[^"“”\n]{0,60}["“”]?)?\s*$|["”]\s*\n\s*(?:done|note|say|click|press)\b.*$""",
    re.S,
)
_BEFORE = re.compile(r"""^\s*(?:answer|say)\s+["“]""")
# About the instructions, or about the user: not for the user.
_INSTRUCTIONS = re.compile(
    r"0\s*(?:-|–|to)\s*1000|\bX\s+Y\b|\bgrid\b.*\bcoordinates?\b|\bwrite every\b|\bthe (?:task|instructions?|prompt|system prompt) (?:is|are|says?|asks?|requires?|wants?)\b"
    r"|\b(?:the|this) user(?:'s)? (?:wants?|asks?|asked|is asking|said|says|requests?|requested|needs?|is looking|just|interrupted|request|task)\b"
    r"|\b(?:the|your|user's) (?:provided )?commands?\b(?: (?:you )?provided)?\b.{0,40}\b(?:match|incorrect|ignored?|correct commands?)\b|\bprovide the correct commands?\b"
    r"|\bthe (?:current |previous )?screenshot (?:shows|is)\b|\bI (?:need|have) to (?:write|output|reply with|respond with) (?:the |an? |only )*(?:answer|command|line|note)",
    re.I,
)
# Second thoughts.
_THINKS = re.compile(
    r"\b(?:wait\b(?=[,.!:—-]| let| no\b| that| the\b| I\b| is\b)|hold on\b|hmm+\b|let me (?:re-?\s?\w+|double[- ]check|check (?:again|that|this|the|my)|try (?:again|another)|think|see|look (?:again|at)|start over|verify|correct|reconsider|recalculate|reread)"
    r"|let'?s (?:re-?(?:check|read|calculate|evaluate|examine|do|think|consider|compute)|double[- ]check|try (?:again|another)|look again|see if|verify)"
    r"|(?:oops|actually),|I (?:made|must have made) (?:a|an) (?:mistake|error)|that(?:'s| is)(?: not| n't|n't) (?:right|correct|one of|among|an option)|(?:this|that) (?:doesn't|does not) match"
    r"|re-?reading|re-?calculating|re-?checking|scratch that|no, (?:that|the)|maybe I|perhaps I|is there a (?:mistake|typo)|did I\b)",
    re.I,
)
CLEAN_PROMPT = """Below is a draft answer with second thoughts in it (wrong starts, "wait", "let me re-read"). Write it again for the user as a clean solution: only the correct steps in order and the final result, as the draft ends up with it. Keep the maths notation and the numbers. Leave out every doubt, wrong start and correction, and do not mention the draft. Do not solve it anew. Reply with only the clean solution.

The question: {task}

The draft:
{draft}"""


def thinks_aloud(text: str) -> bool:
    return bool(_THINKS.search(text))


def without_commands(text: str) -> str:
    """Without the command words that ran into it, and without sentences about the instructions."""
    text = _BEFORE.sub("", _COMMANDS_AFTER.sub("", text)).strip()
    return _without(text, _INSTRUCTIONS)


def _without(text: str, what: re.Pattern) -> str:
    """The lines and sentences that `what` is not in."""
    if not what.search(text):
        return text
    lines = []
    for line in text.split("\n"):
        kept = " ".join(s for s in re.split(r"(?<=[.!?])\s+", line) if not what.search(s))
        if kept.strip() or not line.strip():
            lines.append(kept)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def _results(text: str) -> set[str]:
    return set(re.findall(r"\d+(?:\.\d+)?", text))


# A sentence ends at . ! or ? before a space and a capital, a digit or a quote.
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(“])")
SHORT_SENTENCES = 3  # an answer this long stays as it is
SHORT_CHARS = 450
BULLETS = 4
# What the user asked to be long, or worked out step by step.
_LONG_WANTED = re.compile(
    r"\b(?:essays?|story|stories|poems?|letters?|e-?mails?|paragraphs?|in detail|detailed|step[- ]by[- ]step|steps|solve|solution|prove|derive|calculate"
    r"|code|program|script|functions?|lists?|summar(?:y|ies|i[sz]e)|explain everything|everything about|\d+\s+words)\b",
    re.I,
)


def _key(text: str) -> str:
    return " ".join(re.findall(r"[^\W_]+", text.lower()))


def tidy(text: str, before: str = "", short: bool = True) -> str:
    """No sentence twice, and not the last answer again; with `short`, a long
    answer as one sentence and a few points. 20 December: asked about the answer
    it had just given, the 4B wrote that answer again and then the same five
    sentences twice over, 1900 characters in one block."""
    if "```" in text or "\n" in text.strip():  # laid out already: only lines that come again go
        seen, out = set(), []
        for line in text.split("\n"):
            k = _key(line)
            if len(k) > 20 and k in seen:
                continue
            seen.add(k)
            out.append(line)
        return "\n".join(out)
    parts = [p.strip() for p in _SENTENCE_END.split(text.strip()) if p.strip()]
    old = {_key(p) for p in _SENTENCE_END.split(before)} if before else set()
    start = 0
    while start < len(parts) - 1 and _key(parts[start]) in old:
        start += 1  # the answer this one follows up on
    seen, kept = set(), []
    for p in parts[start:]:
        if (k := _key(p)) not in seen:
            seen.add(k)
            kept.append(p)
    if not kept:
        return text
    if not short or len(kept) <= SHORT_SENTENCES and sum(map(len, kept)) <= SHORT_CHARS:
        return " ".join(kept)
    return kept[0] + "".join(f"\n- {p}" for p in kept[1 : 1 + BULLETS])


def short_answer(task: str) -> bool:
    """A question whose answer should be short: not an essay, code or steps."""
    return not _LONG_WANTED.search(task)


async def clean(provider, text: str, task: str) -> str:
    """`text` as the user should read it. A draft with second thoughts is
    written again by the model; when that loses the result, the sentences with
    the doubts are taken out instead. Never empty for a text that was not."""
    plain = without_commands(text)
    if not plain or len(plain) < 400 and not thinks_aloud(plain):
        return plain
    if not thinks_aloud(plain):
        return plain
    said = await _ask(
        provider,
        CLEAN_PROMPT.format(task=" ".join(task.split())[:600], draft=plain[-6000:]),
        None,
        1200,
        40.0,
        lines=True,
    )
    said = without_commands(
        re.sub(r"^(?:here(?:'s| is)[^\n:]*:|\**clean solution:?\**)\s*", "", said.strip(), flags=re.I)
    )
    last = plain[-200:]
    if len(said) >= 20 and not thinks_aloud(said) and (not _results(last) or _results(last) & _results(said)):
        return said
    cut = _without(plain, _THINKS)
    return cut if len(cut) >= 20 else plain
