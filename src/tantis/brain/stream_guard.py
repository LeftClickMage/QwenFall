"""Run each streamed line once.

A planner's reply reaches the brain as text deltas, and the brain runs each
command line as soon as it is complete. Transports can hand over the same text
twice: a chunk delivered again, chunks out of order, a reconnect or a retried
turn that starts the reply over. Without a guard the parser would see
`click 10 20` twice and click twice.

Providers that can see repeats yield `providers.base.Delta`s (text plus its
offset in the reply and the attempt it belongs to). `StreamGuard` turns them
back into the reply's text, in order and once:

- a chunk the brain already has (same offset, same text) is dropped;
- a chunk that arrives ahead of a gap waits until the gap is filled;
- a new attempt passes on only the text beyond what already ran, after
  checking that it starts with that text. A new attempt that disagrees with
  lines that already ran is a different plan: the guard says so
  (`diverged`) and the turn stops, so the planner looks at the screen again
  instead of running half of two plans.

Plain `str` deltas carry no position and pass through unchanged: the model
may write the same line twice on purpose (scroll down, then scroll down).
"""

from __future__ import annotations

import re

from ..commands import Command, parse_line
from ..providers.base import Delta

MAX_PENDING = 256  # chunks waiting for a gap; beyond this the stream is broken


class StreamGuard:
    def __init__(self) -> None:
        self.text = ""  # what was passed on: the reply as the parser sees it
        self.attempt = 0
        self._got = ""  # this attempt's text, contiguous from offset 0
        self._pending: dict[int, str] = {}  # offset -> text, ahead of a gap
        self.repeats = 0  # chunks dropped as already seen
        self.reordered = 0  # chunks that waited for an earlier one
        self.restarts = 0  # attempts after the first
        self.diverged: str | None = None  # why the stream cannot be trusted

    @property
    def missing(self) -> int:
        """Chunks still waiting for a gap that was never filled."""
        return len(self._pending)

    def feed(self, chunk: str) -> str:
        """The new text to pass on ("" when the chunk adds nothing yet)."""
        if self.diverged is not None:
            return ""
        if not isinstance(chunk, Delta):
            self._got += chunk
            return self._emit()
        if chunk.attempt < self.attempt:
            self.repeats += 1  # a late chunk from an attempt that was replaced
            return ""
        if chunk.attempt > self.attempt:
            self.attempt = chunk.attempt
            self.restarts += 1
            self._got = ""
            self._pending.clear()
        o, s = chunk.offset, str(chunk)
        if o < 0:
            return self._stop("a chunk with a negative offset")
        end = o + len(s)
        have = len(self._got)
        if end <= have:
            if self._got[o:end] != s:
                return self._stop("the same part of the reply arrived with different text")
            self.repeats += 1
            return ""
        if o > have:
            if self._pending.get(o, s) != s:
                return self._stop("the same part of the reply arrived with different text")
            if o in self._pending:
                self.repeats += 1
                return ""
            if len(self._pending) >= MAX_PENDING:
                return self._stop("too many chunks out of order")
            self._pending[o] = s
            self.reordered += 1
            return ""
        if self._got[o:] != s[: have - o]:
            return self._stop("the same part of the reply arrived with different text")
        self._got += s[have - o :]
        self._drain()
        return self._emit()

    def _drain(self) -> None:
        while self._pending:
            have = len(self._got)
            ready = [o for o in self._pending if o <= have]
            if not ready:
                return
            for o in sorted(ready):
                s = self._pending.pop(o)
                if o + len(s) <= len(self._got):
                    if self._got[o : o + len(s)] != s:
                        self._stop("the same part of the reply arrived with different text")
                        return
                    continue
                if self._got[o:] != s[: len(self._got) - o]:
                    self._stop("the same part of the reply arrived with different text")
                    return
                self._got += s[len(self._got) - o :]

    def _emit(self) -> str:
        """The part of this attempt beyond what already ran, once this
        attempt agrees with everything that ran."""
        if self.diverged is not None:
            return ""
        n = len(self.text)
        if len(self._got) <= n:
            if self.text[: len(self._got)] != self._got:
                return self._stop("the model started its reply over with different lines")
            return ""
        if self._got[:n] != self.text:
            return self._stop("the model started its reply over with different lines")
        new = self._got[n:]
        self.text = self._got
        return new

    def _stop(self, why: str) -> str:
        self.diverged = why
        self._pending.clear()
        return ""


# A small model can write the same example line until its length limit: on a 9B
# that was two minutes for a finished answer. Nothing shorter than 200
# characters counts, and never a request that asks for repeats.
_LOOP = re.compile(r"(.{8,160}?)\1{3,}$", re.S)
LOOP_TAIL = 900
LOOP_CHARS = 200


SAME_LINES = 30  # arrows, Tab, scrolling: a long way is possible
SAME_DECISIVE = 3  # Return, Space, Command keys: each one sends, starts or deletes something
SAME_ROUNDS = 10  # several lines, over and over
LONGEST_ROUND = 8  # lines
_DECISIVE_KEYS = {"return", "space", "escape", "delete", "forwarddelete"}
_CHORDS = {"cmd", "control", "option", "rightcmd", "rightcontrol", "rightoption"}

_ONES = "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
_VALUES = {w: n for n, w in enumerate(_ONES, 1)} | {w: 10 * n for n, w in enumerate(_TENS, 2)}
_SPOKEN = (
    rf"(?:(?:an?|{'|'.join(_ONES[:9])})\s+)?(?:hundred|dozen)|(?:{'|'.join(_TENS)})(?:[\s-](?:{'|'.join(_ONES[:9])}))?"
    rf"|{'|'.join(sorted(_ONES, key=len, reverse=True))}"
)
_NUMBER = rf"(?<![\w.,:/$\u20ac\u00a3#-])(\d{{1,3}}(?!\d|[.,:/]\d)|(?:{_SPOKEN})\b)"
_ITEMS = (
    r"(?:times|copies|(?:line|row|column|cell|tab|window|note|document|doc|file|folder|e-?mail|mail|message|item|photo|picture|image|video|song|track"
    r"|slide|page|step|change|edit|space|return|enter|character|letter|checkbox|level|click|paragraph|bullet|event|reminder|card|flashcard|app)s"
    r"|(?:box|notch|press)es)"
)
# How many of something, not just any number: "question 200", "$500" and "all 50 questions" allow no more.
_HOW_MANY = re.compile(
    rf"{_NUMBER}(?:\s*x\b|(?:\s+(?!(?:in|on|of|at|the|from|to|with|for|and|or|by|into|my|your|then)\b)[a-z]+){{0,2}}?\s+{_ITEMS}\b)"
    rf"|\b(?:last|next|first|these|those|all)\s+{_NUMBER}(?=\s*[.!?]*$)"
    rf"|\b(?:delete|remove|erase|backspace|select|cut)\b[^.;]*?{_NUMBER}\s+words\b",
    re.I,
)


def _value(said: str) -> int:
    if said.isdigit():
        return int(said)
    words = re.split(r"[\s-]+", said.lower())
    if words[-1] in ("hundred", "dozen"):
        return _VALUES.get(words[0], 1) * (100 if words[-1] == "hundred" else 12)
    return sum(_VALUES[w] for w in words)


def times_asked(task: str) -> int:
    """The largest number of things or times in the request; 0 without one."""
    return max((_value(g) for m in _HOW_MANY.finditer(task) for g in m.groups() if g), default=0)


def _decisive(cmd: Command, in_text: bool) -> bool:
    if cmd.verb in ("press", "hold"):
        keys = set(cmd.args["keys"] if cmd.verb == "press" else [cmd.args["key"]])
        if in_text and keys <= {"delete", "forwarddelete"}:
            return False  # letter by letter
        return bool(keys & (_DECISIVE_KEYS | _CHORDS))
    return cmd.verb in ("open", "el_press") or cmd.verb in ("type", "el_type") and "\n" in cmd.args["text"]


def _allowed(cmd: Command, asked: int, in_text: bool) -> int:
    return max(SAME_DECISIVE if _decisive(cmd, in_text) else SAME_LINES, asked)


def same_lines_allowed(line: str, task: str, in_text: bool = False) -> int:
    """How often one line may stand in a row in a reply. 23 December: on "do this for every single question" the 4B
    wrote "press return" 463 times, and all of them were pressed. Only a number of things or times in the request
    allows more. `in_text`: the cursor is in a text field."""
    cmd = parse_line(line)
    return _allowed(cmd, times_asked(task), in_text) if isinstance(cmd, Command) else SAME_LINES


class SameLines:
    """The acting lines of one reply, to notice when they only go round: one line, several in turn, or clicks that
    differ only by their place. Pauses and notes in between are left out by the caller."""

    def __init__(self, task: str, same_clicks: bool = True):
        """`same_clicks`: False where the loop skips a click that is written again by itself (`Brain._clicks_again`)."""
        self.asked, self.same_clicks = times_asked(task), same_clicks
        self._lines: list[tuple[str, str]] = []  # as written, and without the place of a click
        self._limits: list[int] = []
        self._runs = ([0] * (LONGEST_ROUND + 1), [0] * (LONGEST_ROUND + 1))

    def too_often(self, cmd: Command, in_text: bool = False) -> int:
        """Which time this is that it comes round, when that is one too many; else 0."""
        shape = line = cmd.raw
        if cmd.verb in ("click", "double"):
            shape = " ".join([cmd.verb, *(f"{k}={v}" for k, v in cmd.args.items() if k not in ("x", "y"))])
        self._lines = [*self._lines[-LONGEST_ROUND:], (line, shape)]
        self._limits = [*self._limits[-LONGEST_ROUND:], _allowed(cmd, self.asked, in_text)]
        rounds, over = max(SAME_ROUNDS, self.asked), 0
        for placeless, runs in enumerate(self._runs):
            seen = [pair[placeless] for pair in self._lines]
            for k in range(1, LONGEST_ROUND + 1):
                runs[k] = runs[k] + 1 if len(seen) > k and seen[-1] == seen[-1 - k] else 0
                part = set(seen[-k:])
                if not runs[k] or k > 1 and len(part) == 1:
                    continue
                if k == 1:
                    if shape != line and self._runs[0][1] and not self.same_clicks:
                        continue
                    most = self._limits[-1]
                elif placeless or part == {"press tab", "press space"}:  # box after box
                    most = rounds
                else:
                    most = min(rounds, *self._limits[-k:])
                if runs[k] + k > most * k:
                    over = max(over, runs[k] // k + 1)
        return over


def looping(text: str) -> int:
    """How many characters at the end of `text` only repeat what stands before them, else 0."""
    m = _LOOP.search(text[-LOOP_TAIL:])
    if m is None or len(m[0]) < LOOP_CHARS or not re.search(r"\w", m[1]):
        return 0
    return len(m[0]) - len(m[1])
