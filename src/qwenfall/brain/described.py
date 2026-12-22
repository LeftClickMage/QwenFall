"""A solver that reads no pictures (gpt-oss): the planner's model (the 4B) writes
each screenshot out as text first, and the solver works from that text.

Model bench of 21 December (31 multiple-choice questions): gpt-oss-20b at its lowest thinking level, from the
4B's text, was right 30 of 31 times in about 10 s a question (the 4B's text 4 to
9 s of it); qwen3.8:27b reading the picture with thinking was right 30 times in
31 s. Every miss of the text way was the 4B's: it wrote made-up points for a
line on a grid. With thinking, the 4B read them right (31 of 31), but each
description took 13 to 34 s. So the 4B thinks only when the picture has a
coordinate plane to read (`reads_a_plane`): 14 of the 31.
"""

from __future__ import annotations

import copy
import re

from ..types import Frame, Message
from .look import _ask

# The bench's prompt (describe v1). Two longer ones did worse: the 4B left
# steps out (16 and 15 of 17, against 17 of 17 twice).
DESCRIBE_PROMPT = """The screenshot shows one question with answer choices. Write all of it out as text, so that someone who cannot see the screenshot can solve it.
1. The question, exactly as printed. Maths in plain text: fractions as (top)/(bottom), powers as x^3, square roots as sqrt(x), limits as lim x->2+.
2. If there is a graph, table, chart or figure: describe it. Copy every number, label, point and equation printed on it exactly. Say what it looks like: where it rises or falls, where it turns, open and filled dots, dashed lines, where it meets the axes.
3. Every answer choice with its letter (A for the first). If a choice is a graph, describe that graph the same way.
Read every sign and power exactly. Do not solve it.
End with one line: ESTIMATED: yes if you had to judge a value that is not printed on the screenshot, else ESTIMATED: no"""

# One problem on the screen, which may have no choices. With the prompt above the 4B made some
# up for "Find f'(1)", and the solver took the one closest to its own, right answer (21 December).
PROBLEM_PROMPT = DESCRIBE_PROMPT.replace("one question with answer choices", "a problem or question").replace(
    "3. Every answer choice with its letter (A for the first).",
    "3. Only if answer choices are printed: every one with its letter (A for the first). If none are printed, write: No answer choices. Never make any up.",
)

# For any other screen (not a question with choices), in the task loop.
SCREEN_PROMPT = """Write out what this screenshot shows as text, so that someone who cannot see it can work with it. Copy every question, number, formula, table, code and label exactly, maths in plain text (x^3, sqrt(x), (top)/(bottom)). If there is a graph or figure, describe it: every printed number and label, where it rises or falls, turns and meets the axes. Do not solve anything."""

QUICK = (900, 60.0)  # tokens, seconds: as in the bench, 4 to 9 s
CLOSER = (3000, 90.0)  # with thinking: 13 to 34 s

# A drawn coordinate plane: its values have to be read off the grid. Not
# "which graph is …" (the choices are graphs: the quick text was right in
# every bench run), and not a table, a bar chart or a triangle. Tried on the
# 4B's 12 to 17 descriptions of each of the 31 questions: the same every time.
_PLANE = re.compile(
    r"\b(?:x-axis|y-axis|x axis|y axis|axes|coordinate (?:plane|system|grid|axes)|cartesian|grid|gridlines|tick marks?|plotted)\b",
    re.I,
)
_WHICH_GRAPH = re.compile(
    r"\bwhich (?:of (?:the|these) )?graphs?\b|\b(?:choose|select|pick) the (?:\w+ )?(?:graph|contour map)s?\b", re.I
)
_ESTIMATED = re.compile(r"\n?\s*ESTIMATED:.*$", re.I | re.S)

TEXT_SOLVE_PROMPT = """Below is a question with answer choices, written out as text from a screenshot (the user is practising); a figure is described in words. Solve it. Work it out step by step and check the result against the choices.
Only if the text stops in the middle of the question, or a lettered choice is plainly missing (the screenshot was cut off), reply only: MORE
A figure is described by eye, so its values may be a little off: if no choice fits exactly, pick the one that fits best.

{text}

Otherwise end your reply with exactly these three lines:
WHY: <the solution in one to three short sentences, no second thoughts>
CHOICE: <the letter of the right choice>
TEXT: <that choice, as written above>"""


def reads_a_plane(text: str) -> bool:
    """Whether the 4B's quick text shows a graph on a coordinate plane whose
    values must be read off it: then it describes the picture again, thinking."""
    return bool(_PLANE.search(text)) and not _WHICH_GRAPH.search(text)


async def describe(eyes, frame: Frame, prompt: str = DESCRIBE_PROMPT) -> str:
    """The screenshot as text, by the planner's model: quick, and once more
    with thinking for a coordinate plane. "" when it says nothing."""
    text = await _ask(eyes, prompt, frame, *QUICK, lines=True)
    if text and reads_a_plane(text):
        text = await _closer(eyes, frame, prompt) or text
    return _ESTIMATED.sub("", text).strip()


async def _closer(eyes, frame: Frame, prompt: str) -> str:
    if getattr(eyes, "think_off", None) is None:
        return ""
    closer = copy.copy(eyes)
    closer.think_off = False
    return await _ask(closer, prompt, frame, *CLOSER, lines=True)


class Described:
    """`solver`, which reads no pictures, with `eyes` reading them for it.
    Everything else is the solver's own (its model, thinking level, timing)."""

    supports_images = True  # it gets them, as text
    describes = True

    def __init__(self, solver, eyes):
        object.__setattr__(self, "solver", solver)
        object.__setattr__(self, "eyes", eyes)

    def __getattr__(self, name):
        if name in ("solver", "eyes"):  # copy.copy asks before __init__
            raise AttributeError(name)
        return getattr(self.solver, name)

    def __setattr__(self, name, value):
        setattr(self.solver, name, value)

    def __copy__(self):
        return Described(copy.copy(self.solver), self.eyes)

    async def text_of(self, shots, prompt: str = DESCRIBE_PROMPT) -> str:
        if len(shots) > 1:
            # "Choose the correct contour map" is on the first screen only; each of the others has
            # axes too, and thinking about them took 175 s in place of 30 (21 December).
            parts = [await _ask(self.eyes, prompt, f, *QUICK, lines=True) for f in shots]
            if not any(_WHICH_GRAPH.search(p) for p in parts):
                parts = [
                    await _closer(self.eyes, f, prompt) or p if reads_a_plane(p) else p for f, p in zip(shots, parts)
                ]
            parts = [_ESTIMATED.sub("", p).strip() for p in parts]
            return "\n\n".join(f"Screen {i} (further down each time):\n{p}" for i, p in enumerate(parts, 1) if p)
        return await describe(self.eyes, shots[0], prompt) if shots else ""

    async def stream(self, messages, *, images=(), tools=(), max_tokens=800):
        """As the solver's, with each picture written out as text in the last message."""
        if images:
            seen = [await describe(self.eyes, f, SCREEN_PROMPT) for f in images]
            note = "\n\n".join(
                f"[The screenshot, written out as text by another model that reads the screen for you:]\n{t}"
                for t in seen
                if t
            )
            messages = list(messages)
            if messages and messages[-1].role == "user":
                messages[-1] = Message("user", f"{messages[-1].content}\n\n{note}".strip())
            else:
                messages.append(Message("user", note))
        async for chunk in self.solver.stream(messages, images=(), tools=tools, max_tokens=max_tokens):
            yield chunk
