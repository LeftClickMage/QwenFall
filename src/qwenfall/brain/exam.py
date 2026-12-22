"""Questions on a page, one after the other: "solve every problem, press
submit, and go to the next one".

Left to plan this, a 4B submitted twice where Next had taken the place of
Submit, skipped question 2 that way, and went to the front page (19 December).
So code goes through the questions, and the models only answer small things:
the solver which choice is right, the planner what is on the screen now.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field, replace
from io import BytesIO

from PIL import Image, ImageChops, ImageFilter

from ..types import Frame
from .look import _ask

_NUMBERS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
_Q = r"(?:problems?|questions?|exercises?|ones?|pages?)"
_SOLVES = r"\b(?:solv\w*|do|doing|answer\w*|complete|finish|work (?:through|on|out)|go(?:ing)? through)\b"
_ALL = re.compile(
    rf"\b(?:every|each|all)\b(?:\s+(?:of|the|these|those|single|my|other|remaining)){{0,4}}\s+{_Q}\b|\bthe (?:whole|entire|rest of the) (?:exam|quiz|test|homework|set)\b"
    r"|\b(?:until|till) (?:you(?:'re| are)|it(?:'s| is)|they(?:'re| are)|the (?:exam|quiz|test) is) (?:all )?(?:done|finished|complete|over|through)\b|\bgo through (?:this|the|my) (?:\w+ )?(?:exam|quiz|test)\b"
    # 21 December, 12:13 and 12:15: "keep going until you complete the exam" did 2, "don't stop. Just loop it." did 1.
    r"|\b(?:until|till|to) (?:you |we |it )?(?:complete|finish|end|get through|reach the end of|are done with|'re done with) (?:the |this |my |all (?:the )?)?(?:exam|quiz|test|set|homework|assignment|worksheet|questions|problems)\b"
    r"|\b(?:keep (?:going|doing|solving|answering|on going)|don'?t stop|do not stop|never stop|without stopping|non-?stop|loop (?:it|this|that|them|through)|on (?:a )?loop|in a loop"
    r"|continue (?:until|till|to the end|on to the end)|(?:to|until|till) the (?:end|last (?:one|question|problem)))\b",
    re.I,
)
_SOME = re.compile(
    rf"\b(?:the )?(?:(?:next|first|following|these|those)\s+)?(\d+|{'|'.join(_NUMBERS)})\s+(?:more |of (?:the|these) )?{_Q}\b",
    re.I,
)
_NEXT = re.compile(
    rf"\b(?:then|and|after)\b.{{0,60}}\b(?:next|following|second|2nd|other)\s+(?:{_Q}|1)\b|\bthe next (?:one|problem|question) too\b",
    re.I,
)
_SUBMIT = re.compile(r"\b(?:submit\w*|turn (?:it|them) in|check (?:it|the answer|my answer|your answer|if))\b", re.I)
_PICKS = re.compile(r"\b(?:click|select|choose|pick|press|tap|mark|enter|put)\b", re.I)


# 20 December: "Look at the problem, turn it into text, and put it into Gemini on the right side.
# Then select the answer Gemini gives on the left." The 4B typed it into the exam page, twice.
CHATS = {
    "gemini": "Gemini",
    "chatgpt": "ChatGPT",
    "chat gpt": "ChatGPT",
    "claude": "Claude",
    "copilot": "Copilot",
    "perplexity": "Perplexity",
    "grok": "Grok",
    "deepseek": "DeepSeek",
}
# 21 December, 16:09: "put it into the AI chatbot I have on the right of my screen" named none.
# Without its field on the screen, the solver works the question out after all.
SOME_CHAT = "AI chat"
CHATS |= dict.fromkeys(
    ["gemin", "gemeni", "geminy"], "Gemini"
)  # 21 December, 22:01: "using Gemin on the right" was solved without it
CHATS |= dict.fromkeys(
    ["ai chatbot", "ai chat bot", "ai chat", "chatbot", "chat bot", "ai assistant", "chat window", "chat", "ai"],
    SOME_CHAT,
)
_CHAT_NAMES = "|".join(sorted(CHATS, key=len, reverse=True))
_RELAY = re.compile(
    # "put it into Gemini", "paste the question in ChatGPT"
    r"\b(?:put|paste|type|copy|send|give|enter|ask|feed|plug)\b.{0,80}?\b(?:in|into|to|on|in to|onto|with)\s+(?:the\s+)?(?P<chat>"
    + _CHAT_NAMES
    + r")\b"
    # "ask Gemini", "ask a Gemini" (22:21, as speech heard it), "use Gemini", "check with Gemini", "have Gemini solve it"
    r"|\b(?:ask|asking|use|using|via|through|check with|have|let|get .{0,30}?\bfrom|from|according to)\s+(?:a\s+|an\s+|the\s+)?(?P<asked>"
    + _CHAT_NAMES
    + r")\b"
    # "solve question 5 with Gemini"
    r"|\b(?:solve|do|answer|finish|complete|work out)\b.{0,60}?\bwith\s+(?P<using>"
    + "|".join(k for k, v in CHATS.items() if v != SOME_CHAT)
    + r")\b"
    # "give Gemini the question", "show Gemini", "tell Gemini" (21 December, 15:51: solved without it)
    r"|\b(?:give|send|show|tell|pass|hand|paste|type)\s+(?:it\s+|them\s+)?(?:to\s+)?(?:a\s+|the\s+)?(?P<given>"
    + _CHAT_NAMES
    + r")\b"
    # "Gemini's answer", "what Gemini says", "the answer Gemini gives"
    r"|\b(?P<says>"
    + _CHAT_NAMES
    + r")(?:'s\s+answer|\s+(?:says|said|gives|gave|thinks|picks|chooses|answers|for (?:an?|the) answer))\b",
    re.I | re.S,
)


_SOLVE_ANSWER = re.compile(r"\b(solve|work out|figure out|do) ((?:the|this|that|my) )?answer(s?)\b", re.I)


def _meant(task: str) -> str:
    """ "Solve the answer on my left side of my screen" (21 December, 21:40): the question there."""
    return _SOLVE_ANSWER.sub(r"\1 \2question\3", task)


def relay_to(task: str) -> str:
    """The AI chat on the screen that is to answer the question: "Gemini", or ""."""
    task = _meant(task)
    if re.search(
        rf"\b(?:don'?t|do not|without|never|no)\s+(?:use\s+|using\s+|ask\s+|asking\s+|any\s+)?(?:an?\s+|the\s+)?(?:{_CHAT_NAMES})\b",
        task,
        re.I,
    ):
        return ""  # "don't use AI", "without ChatGPT"
    m = _RELAY.search(task)
    return (
        CHATS[(m["chat"] or m["asked"] or m["using"] or m["given"] or m["says"]).lower()]
        if m
        and re.search(
            r"\b(?:questions?|problems?|exercises?|exams?|quiz(?:zes)?|tests?|homework|worksheets?|solve (?:this|it|that))\b",
            task,
            re.I,
        )
        else ""
    )


_SENDS = re.compile(
    r"\b(?:press|hit|click|tap)\s+(?:on\s+)?(?:the\s+)?(?:enter|return|send)\b", re.I
)  # to the chat, not on the page
_PICKS_IT = re.compile(r"\b(?:select|pick|choose|click|press|mark)\b", re.I)
_THIS_ONE = re.compile(
    r"\b(?:this|that|current) (?:\w+ ){0,2}?(?:problem|question|exercise|one)\b|\b(?:problem|question|exercise)\s*(?:number\s*)?#?\d+\b|\bsolve (?:this|it|that)\b"
    r"|\b(?:solve|do|answer|put|paste|copy|type|give|show|send)\b.{0,40}?\bthe (?:\w+ )?(?:problem|question|exercise)\b",
    re.I,
)


def tells(task: str) -> bool:
    """ "Solve this problem using Gemini": the question goes to the chat, and
    the user gets its answer in the bubble; nothing on the page is clicked
    (the owner, 21 December). With "select the answer", "submit" or more than
    one question it is an exam to work through."""
    said = _SENDS.sub(" ", _meant(task))
    return bool(
        relay_to(task) and _THIS_ONE.search(said) and not re.search(r"\b(?:essay|email|youtube|video|reddit)\b", said, re.I)
        and not any(rx.search(said) for rx in (_PICKS_IT, _SUBMIT, _ALL, _SOME, _NEXT))
    )  # fmt: skip


_PICKS_ANSWER = re.compile(
    r"\b(?:select|pick|choose|click|tap|press|mark)\b(?: on)?\b.{0,30}?\b(?:answer|choice|option|letter|one|it)\b", re.I
)
_NOT_PICK = re.compile(
    r"\b(?:don'?t|do not|without|never|no need to)\s+(?:\w+\s+)?(?:select|pick|choos|click|tap|press|mark)\w*|\b(?:should|would|do|can|could|must) i\b",
    re.I,
)


def picks_one(task: str) -> bool:
    """ "Solve this question on my screen and pick the answer": one question,
    its choice selected, nothing sent in. 21 December, 21:07 and 21:08: it was
    neither an exam nor one to answer in words, and gpt-oss, alone with a
    description of the whole screen, "can't find the question to solve"."""
    task = _meant(task)
    return bool(
        (_THIS_ONE.search(task) or _ON_SCREEN.search(task)) and _PICKS_ANSWER.search(task)
        and not _NOT_PICK.search(task) and not _WRITTEN_OUT.search(task)
    )  # fmt: skip


def exam_request(task: str) -> tuple[float, bool] | None:
    """(how many questions, whether to submit them) for a request to work
    through questions on the page; None for anything else, one question
    included, unless a chat is to answer it (`tells`)."""
    task = _meant(task)
    if tells(task):
        return 1, False
    if relay_to(task) and _PICKS_IT.search(_SENDS.sub(" ", task)):
        submits = bool(_SUBMIT.search(task)) and not re.search(
            r"\b(?:do not|don'?t|without|never)\s+(?:\w+\s+)?submit", task, re.I
        )
        many = _ALL.search(task) or re.search(
            r"\b(?:go|press|click|then)\s+(?:to\s+)?(?:the\s+)?next\b|\bnext (?:one|question|problem)\b", task, re.I
        )
        return (math.inf if many else 1), submits
    if not re.search(_SOLVES, task, re.I) or re.search(
        r"\b(?:essay|email|note|youtube|video|google|reddit)\b", task, re.I
    ):
        return None
    if not re.search(r"\b(?:problems?|questions?|exercises?|exams?|quiz(?:zes)?|tests?)\b", task, re.I):
        return None
    submits = bool(_SUBMIT.search(task)) and not re.search(
        r"\b(?:do not|don'?t|without|never)\s+(?:\w+\s+)?submit", task, re.I
    )
    if _ALL.search(task):
        return math.inf, submits
    if m := _SOME.search(task):
        n = _NUMBERS.get(m[1].lower()) or (int(m[1]) if m[1].isdigit() else 0)
        if 1 < n <= 100:
            # "This problem, then the next three" are four.
            first = re.search(r"\b(?:this|the|that) (?:one|problem|question|exercise)\b", task[: m.start()], re.I)
            return n + bool(first and re.search(r"\bnext\b", m[0], re.I)), submits
    if _NEXT.search(task):
        return 2, submits
    if submits and _PICKS.search(task) or submits and re.search(r"\band (?:then )?submit", task, re.I):
        return 1, True
    return (1, False) if picks_one(task) else None


@dataclass
class Exam:
    count: float
    submits: bool
    stage: str = "read"
    number: int | None = None  # of the question that is open
    shots: list[Frame] = field(default_factory=list)  # the question, when it is longer than the screen
    letter: str = ""
    text: str = ""  # of the choice
    why: str = ""  # the solution in short
    tries: int = 0
    scrolled: int = 0
    lost: int = 0
    before: Frame | None = None
    clicked: tuple[Frame, int, int] | None = None  # the screen when a choice was clicked, and where
    at: tuple[int, int] | None = None  # the last choice clicked: it is in the exam's window
    submit_at: tuple[int, int] | None = None  # where Submit was clicked: in the exam's window too
    done: list[tuple[int | None, str, str, str, str]] = field(
        default_factory=list
    )  # number, letter, text, how it went, why
    via: str = ""  # the AI chat on the screen that answers, not the solver ("Gemini")
    asked: str = ""  # the question as typed into it
    waited: float = 0.0  # when it was sent
    asks: int = 0  # times the same question went to the chat again: it gave no answer
    resend: bool = False  # the next relay types `asked` again, without copying the page
    figure: bool = False  # the question has graphs or pictures: the chat gets screenshots of it
    pictures: int = 0  # of the open question, pasted into the chat
    pasted: tuple[Frame, tuple[int, int], int] | None = (
        None  # the screen before the last paste, the chat's field, the controls around it
    )
    repasted: bool = False  # the last picture was pasted a second time
    field: tuple[int, int] | None = None  # where the chat's text field was last
    seen: Frame | None = None  # the screen before the last scroll: the same after it, the page ends there
    hunts: int = 0  # scrolls to bring the choice onto the screen
    ways: int = 0  # scrolls to find the way to the next question
    tell: bool = False  # the user only wants to know the chat's answer: nothing on the page is clicked
    copied: str = ""  # the question as it was read, with its choices
    fills: bool = False  # this page fills the circle of the selected choice

    def next_question(self, number: int | None) -> None:
        self.number, self.shots, self.stage, self.letter = number, [], "read", ""
        self.tries = self.scrolled = self.lost = self.asks = self.pictures = self.hunts = self.ways = 0
        self.resend, self.figure, self.seen, self.clicked = False, False, None, None
        self.pasted, self.repasted = None, False


SOLVE_PROMPT = """The screenshot{s} show{v} a question with answer choices (the user is practising). Solve it. Read every number and sign exactly as printed. Work it out step by step and check the result against the choices.
If a choice or a part of the question is cut off at the bottom of the screen so that you cannot answer, reply only: MORE
Otherwise end your reply with exactly these three lines:
WHY: <the solution in one to three short sentences, no second thoughts>
CHOICE: <the letter of the right choice; if the choices have no letters, count them: A for the first>
TEXT: <that choice, as it is printed>"""


async def solve_choice(provider, shots: list[Frame], seconds: float, tokens: int) -> tuple[str, str, str] | None:
    """(letter, its text, the solution in short); ("MORE", "", "") when part of it is off the screen; None without an answer."""
    import asyncio
    import copy

    from ..types import Message

    many = len(shots) > 1
    prompt = SOLVE_PROMPT.format(s="s" if many else "", v="" if many else "s")
    if many:
        prompt += "\nThe screenshots are the same page, further down each time."
    said = ""
    model = copy.copy(provider)
    try:
        async with asyncio.timeout(seconds):
            if getattr(model, "describes", False):
                # It reads no pictures: the 4B writes the question out (brain/described.py).
                from .described import TEXT_SOLVE_PROMPT

                text = await model.text_of(shots)
                if not text:
                    return None
                prompt, shots = TEXT_SOLVE_PROMPT.format(text=text), []
            async for chunk in model.stream([Message("user", prompt)], images=shots, max_tokens=tokens):
                said += chunk
    except TimeoutError:
        pass
    except Exception:
        return None
    return read_choice(said)


def read_choice(said: str) -> tuple[str, str, str] | None:
    plain = said.replace("*", "")
    picked = re.findall(r"^\s*CHOICE:\s*\(?([A-Ja-j])\b", plain, re.M)
    if not picked:
        return ("MORE", "", "") if re.search(r"^\s*MORE\b", plain, re.M) else None
    text = re.findall(r"^\s*TEXT:\s*(.+)$", plain, re.M)
    why = re.findall(r"^\s*WHY:\s*(.+?)(?=^\s*CHOICE:)", plain, re.M | re.S)
    shown = re.sub(r"^\(?[A-Ja-j][).:]\s+", "", text[-1].strip()) if text else ""
    return picked[-1].upper(), shown[:120], " ".join(why[-1].split())[:500] if why else ""


NUMBER_PROMPT = """Look at the screenshot. Is one question of an exam, quiz or homework open, with its text to read? If so, what number does its heading have (such as "Question 4")? Not the list at the side. Reply with only the number; reply 0 if a question without a number is open; reply none if no question is open."""
PICKED_PROMPT = """The screenshot shows a question with answer choices. Which choice is selected now: its circle or box is filled in, or it is highlighted? Reply with only its letter (A for the first choice), or none if no choice is selected."""
AFTER_PROMPT = """An answer to the question on this page was just sent in. What does the page show now? Reply with one word.
dialog: a window in front of the page asks the user something
right: it says the answer is correct (the chosen answer is green)
wrong: it says the answer is incorrect (the chosen answer is red, or another one is marked as the right one)
sent: it was sent in, but the page does not say whether it is right
open: nothing was sent in, the Submit button is still there"""
DIALOG_PROMPT = """A window in front of the page asks the user something. What does it ask, in one short sentence? Then its buttons. Reply like this: <what it asks> | <button>, <button>"""
BUTTON_PROMPT = """Is there a button on this screenshot that {what}? Not the list at the side and no link. Reply with only the words on it, or describe it in a few words if it has only a picture on it (such as: the round arrow at the top right). Reply none if it is not on the screenshot."""

# One question is sent in, never the whole exam.
SUBMITS = re.compile(
    r"\W*(?:submit(?: (?:my |your |this )?(?:answer|question|response))?|check(?: (?:my |your |this )?answer| it)?|confirm(?: answer)?|grade(?: it)?)\W*",
    re.I,
)
AGAIN = re.compile(r"\W*(?:retry|try again|reset|redo)\W*", re.I)  # Boilerexams after Submit: Retry, Next
GOES_ON = re.compile(
    r"\W*(?:next(?: (?:question|problem|exercise|page))?|go to (?:the )?next(?: \w+)?|continue)\W*", re.I
)
A_QUESTION = re.compile(r"\W*(?:question|problem|exercise|q)\s*#?(\d{1,3})\b(?!\s*(?:of|/|points?))", re.I)
# Not a question: it ends the whole exam, or leaves it.
ENDS_ALL = re.compile(r"\b(?:all|finish|end|exam|quiz|test|attempt|everything|exit|quit|leave|home)\b", re.I)


async def question_number(provider, frame: Frame) -> int | None:
    """The number of the open question; 0 when it has none, None when no question is open."""
    said = (await _ask(provider, NUMBER_PROMPT, frame, 8)).lower()
    m = re.search(r"\d+", said)
    return int(m[0]) if m and "none" not in said else None


def a_sentence(name: str, letter: str) -> bool:
    """A control named "A spherical balloon is inflating ..." is the question,
    not choice A: "A" and "I" are words too. 21 December, Boilerexams: the
    question text was clicked for A twice, and nothing was selected."""
    m = re.match(rf"\W*{letter}\s+(.*)", name, re.S)
    if not m:
        return False  # "A." or "(A)": a label
    words = m[1].split()
    return len(words) >= 10 or (len(words) >= 4 and m[1].rstrip().endswith("?"))


def last_choice(texts: list[str], letters: re.Pattern) -> str:
    """The last of the choices A, B, C ... that a page has, from all of its
    text, also below the screen; "" when it names no such row."""
    last = ""
    for text in texts:
        m = letters.match(" ".join(text.split()))
        if m and m[1] == (chr(ord(last) + 1) if last else "A") and not a_sentence(text, m[1]):
            last = m[1]
    return last if last > "A" else ""


def filled(frame: Frame, spot: tuple[int, int]) -> bool | None:
    """Whether the circle with a choice's letter at `spot` has a colour of its
    own, unlike the box around it: the choice is selected. The 4B, asked which
    one is, said A for a page with none selected, and A with B selected (21
    December, 21:41). None when it cannot be told."""
    x, y = spot
    r = max(6, round(frame.width * 0.008))  # the circle's own radius on Boilerexams is 0.013 of the screen's width
    try:
        with Image.open(BytesIO(frame.jpeg)) as im:
            k, im = im.width / frame.width, im.convert("RGB")
            if not (r < x < frame.width - 4 * r and r < y < frame.height - r):
                return None

            def colour(x0, x1):
                part = im.crop((round(x0 * k), round((y - r) * k), round(x1 * k), round((y + r) * k)))
                return [sorted(band.getdata())[part.width * part.height // 2] for band in part.split()]

            inside, beside = colour(x - r, x + r), colour(x + 2 * r + 2, x + 3 * r)
    except (OSError, ValueError, IndexError):
        return None
    return max(abs(a - b) for a, b in zip(inside, beside)) >= 40


def changed_near(a: Frame, b: Frame, y: int, share: float = 0.06, sides: tuple[int, int] | None = None) -> bool:
    """Whether the band of the screen around height `y` looks different: a
    choice that is selected fills its circle or colours its box. Clicking the
    question text changes nothing there. The whole screen made small, as
    same_picture does, misses one circle. `sides`: only from there to there
    across; the chat beside the exam changes by itself."""
    left, right = sides or (0, a.width)
    if (a.width, a.height) != (b.width, b.height):
        return True
    top, bottom = max(0, y - round(a.height * share)), min(a.height, y + round(a.height * share))
    if bottom <= top:
        return True
    try:
        bands = []
        for f in (a, b):
            with Image.open(BytesIO(f.jpeg)) as im:
                k = im.height / f.height  # the picture may be smaller than the frame's size
                band = im.convert("L").crop(
                    (round(left * k), round(top * k), round(right * k), max(round(top * k) + 1, round(bottom * k)))
                )
                bands.append(band.resize((max(8, round(256 * (right - left) / a.width)), 24)))
    except OSError:
        return True  # not known: as if it changed, and the model looks
    differ = ImageChops.difference(*bands).point(lambda v: 255 if v > 40 else 0)
    return sum(differ.histogram()[255:]) >= 8


def cut(frame: Frame, area: tuple[int, int, int, int]) -> Frame | None:
    """That part of the screen as a frame of its own: what a model is to look
    at when a chat is beside the exam. None when it cannot be cut."""
    x, y, w, h = area
    try:
        with Image.open(BytesIO(frame.jpeg)) as im:
            k, buf = im.width / frame.width, BytesIO()  # the picture may be smaller than the frame's size
            im.convert("RGB").crop((round(x * k), round(y * k), round((x + w) * k), round((y + h) * k))).save(
                buf, "JPEG", quality=92
            )
    except (OSError, ValueError, SystemError):
        return None
    return replace(frame, jpeg=buf.getvalue(), width=w, height=h)


def moved(a: Frame, b: Frame, area: tuple[int, int, int, int] | None = None) -> bool:
    """Whether a scroll moved the page in `area`: any line of text at another
    place. On a dark page with little on it, same_picture sees no difference."""
    if (a.width, a.height) != (b.width, b.height):
        return True
    x, y, w, h = area or (0, 0, a.width, a.height)
    try:
        small = []
        for f in (a, b):
            with Image.open(BytesIO(f.jpeg)) as im:
                k = im.width / f.width
                small.append(
                    im.convert("L")
                    .crop((round(x * k), round(y * k), round((x + w) * k), round((y + h) * k)))
                    .resize((256, 256))
                )
    except (OSError, ValueError):
        return True
    differ = ImageChops.difference(*small).point(lambda v: 255 if v > 30 else 0)
    return differ.histogram()[255] >= 150


def shows_more(a: Frame, b: Frame, area: tuple[int, int, int, int]) -> bool:
    """Whether something the size of a small picture is new in `area`: the
    chat shows a pasted screenshot at its text field. A text cursor or a line
    around the field is not enough."""
    if (a.width, a.height) != (b.width, b.height):
        return True
    x, y, w, h = area
    try:
        parts = []
        for f in (a, b):
            with Image.open(BytesIO(f.jpeg)) as im:
                k = im.width / f.width
                parts.append(
                    im.convert("L")
                    .crop((round(x * k), round(y * k), round((x + w) * k), round((y + h) * k)))
                    .resize((max(1, w // 4), max(1, h // 4)), Image.Resampling.BOX)
                )
    except (OSError, ValueError):
        return True  # not known
    differ = ImageChops.difference(*parts).point(lambda v: 255 if v > 12 else 0)
    return differ.filter(ImageFilter.MinFilter(3)).histogram()[255] >= 6  # 3 x 3 of them side by side: no thin line


async def picked(provider, frame: Frame) -> str:
    said = await _ask(provider, PICKED_PROMPT, frame, 6)
    m = re.match(r"\W*([A-J])\b(?!\w)", said)
    return m[1] if m else ""


async def after_submit(provider, frame: Frame) -> str:
    said = (await _ask(provider, AFTER_PROMPT, frame, 6)).lower()
    return next((w for w in ("dialog", "right", "wrong", "sent", "open") if w in said), "open")


async def what_it_asks(provider, frame: Frame) -> tuple[str, str]:
    asks, _, buttons = (await _ask(provider, DIALOG_PROMPT, frame, 80)).partition("|")
    return asks.strip(' ."')[:160], buttons.strip(' ."')[:120]


async def button(provider, frame: Frame, what: str) -> str:
    said = (await _ask(provider, BUTTON_PROMPT.format(what=what), frame, 24)).strip("\"'`“”. ")
    return "" if not said or said.lower().startswith("none") else said[:80]


WORDS_PROMPT = """This is a small part of a web page. Which words are on the button in the middle of it? Reply with only those words, or none if there is no button in the middle."""


async def button_there(provider, frame: Frame, spot: tuple[int, int], names: re.Pattern) -> bool:
    """Whether a button named so is where the model pointed. 21 December,
    question 5: with Submit still far below, the 4B named it all the same, and
    a spot in the chat's window was clicked for it."""
    w, h = min(frame.width, 260), min(frame.height, 90)
    x, y = min(max(0, spot[0] - w // 2), frame.width - w), min(max(0, spot[1] - h // 2), frame.height - h)
    part = cut(frame, (x, y, w, h))
    if part is None:
        return True  # not known
    said = await _ask(provider, WORDS_PROMPT, part, 12)
    return not said or bool(names.fullmatch(said))


def plain_maths(text: str) -> str:
    """Without the LaTeX that gpt-oss writes now and then: \\(\\cos x = k\\)."""
    text = re.sub(
        r"\\d?frac\{([^{}]*)\}\{([^{}]*)\}",
        r"(\1)/(\2)",
        re.sub(r"\\[()\[\]]|\$\$?(?=\S)|(?<=\S)\$", "", text) if "\\" in text else text,
    )
    text = re.sub(r"\\(?:text|mathrm|mathbf|vec)\{([^{}]*)\}", r"\1", re.sub(r"\\sqrt\{([^{}]*)\}", r"sqrt(\1)", text))
    text = re.sub(r"\\(?:cdot|times)\s*", "* ", re.sub(r"\\[,;!]|\\(?:left|right)(?![a-z])", "", text))
    return " ".join(re.sub(r"\\([A-Za-z]+)", r"\1", text).split())


def report(exam: Exam, end: str = "") -> str:
    """What the user reads at the end: every question with its answer."""
    rows = []
    for i, (number, letter, text, went, why) in enumerate(exam.done, 1):
        mark = {"right": " Correct.", "wrong": " The page marked it wrong."}.get(went, "")
        text = re.sub(rf"^{letter}\b[).:]?\s*", "", plain_maths(text)).rstrip(". ")
        if re.search(r"\b(?:as )?(?:described|written|shown) above\b", text, re.I):
            text = ""  # a graph: the solver had it as words
        rows.append(
            f"Question {number or i}: {letter}{f', {text}' if text else ''}.{mark}"
            + (f"\n{plain_maths(why)}" if why else "")
        )
    return "\n\n".join([*rows, *([end] if end else [])])


COPY_PROMPT = """The screenshot shows a question with answer choices. Copy the question and every answer choice, exactly as printed. If there is an AI chat beside it, copy nothing from the chat. Write maths in plain text: fractions as (top)/(bottom), powers as x^3, square roots as sqrt(x), limits as lim x->inf. Read every sign and power exactly. For a choice that is a graph or a picture, write [picture]. Reply in one line like this, and nothing else:
<the question> A) <choice> B) <choice> C) <choice> ..."""
# 21 December, 13:53: the first letter on the screen was clicked while Gemini still wrote; now the
# reply must have stopped (steps._exam_wait). 16:30, the owner: a worked solution on the screen takes
# a minute; only the answer.
ASK_LINE = " Which choice is correct? Reply with only this line and nothing else: Final answer: <letter>"
FIGURE_LINE = " The screenshot shows the question with its figure."
NO_TEXT = "Solve the question on the exam page."  # it could not be copied: only the screenshots


def figure_line(pictures: int) -> str:
    if pictures < 2:
        return FIGURE_LINE
    return f" The {pictures} screenshots show the question with all its choices, one part of the page after the other."


_FINAL = re.compile(r"\bfinal answer\s*(?:is\s*)?[:\-]?\s*\**\s*\(?([A-J])\b\)?", re.I)
# Gemini's button while it writes ("Stop response"); ChatGPT's and Claude's too.
CHAT_BUSY = re.compile(r"\W*stop(?: (?:response|responding|generating|answering|streaming))?\W*", re.I)
# The question shows something to look at: Gemini gets a screenshot of the page with it.
SHOWS = re.compile(
    r"\b(?:graphs?|graphed|figures?|pictures?|diagrams?|plots?|plotted|sketch(?:ed)?|drawn|images?|shown|shaded|table|contour maps?|illustrat\w+|depict\w*)\b",
    re.I,
)
# 21 December, 19:46: "Choose the correct contour map (level curves of f): A) B) C) D) E)" went to
# Gemini as text. A choice without words is a picture (or is cut off): that needs no list of words.
_LABEL = re.compile(r"(?<![\w(])\(?([A-J])\)")
_ANSWER = re.compile(
    r"\b(?:answer|correct (?:answer|choice|option)(?: is)?|the answer is)\s*(?:is\s*)?[:\-]?\s*\**\(?([A-J])\b\)?", re.I
)


def _wordless(text: str) -> list[tuple[int, int]]:
    """Where the choices without words are: "A)" and then "B)", or
    "A) [picture]". Only labels in their order: the "I." of a choice
    "A) I. does not exist, II. 0" is no label."""
    labels, want = [], "A"
    for m in _LABEL.finditer(text):
        if m[1] == want:
            labels.append(m)
            want = chr(ord(want) + 1)
    ends = [m.start() for m in labels[1:]] + [len(text)]
    return [
        (m.start(), end)
        for m, end in zip(labels, ends)
        if re.fullmatch(r"\s*(?:\[[^\]]*\]?)?[\s.,;]*", text[m.end() : end])
    ]


def needs_picture(text: str) -> bool:
    """The question cannot be answered from its words alone."""
    return bool(SHOWS.search(text) or "[picture" in text.lower() or _wordless(text))


def only_words(text: str) -> str:
    """Without the choices that have no words: they are in the screenshots."""
    for start, end in reversed(_wordless(text)):
        text = text[:start] + text[end:]
    return " ".join(text.split())


async def copy_question(provider, frame: Frame, seconds: float = 120.0) -> str:
    said = " ".join((await _ask(provider, COPY_PROMPT, frame, 500, seconds)).split()).strip("\"'` ")
    said = re.sub(r"^<\s*((?:question|problem|exercise|q)\s*#?\d{1,3})\s*>\s*", r"\1: ", said, flags=re.I).lstrip(
        "<> "
    )  # the form of the reply has <the question>  # "<Question 1>" from the form of the reply
    said = clean_copy(said)
    return "" if len(said) < 12 or not re.search(r"\bA[).:]", said) or said.lower().startswith("none") else said[:1500]


_ON_SCREEN = re.compile(
    r"\b(?:problem|question|exercise)s?\b.{0,40}?\b(?:on|at|in) (?:the |my )?(?:(?:left|right|top|bottom)(?:[- ]hand)?(?: side)?|screen|page|window|tab|display)\b",
    re.I,
)
_WRITTEN_OUT = re.compile(r"[=+^∫√]|\d\s*[*/x-]\s*\d|:\s*\S+(?:\s+\S+){3,}|\bintegral of\b|\bderivative of\b", re.I)


def on_screen(task: str) -> bool:
    """ "Solve the question on the left side of my screen": one problem to
    read there and to answer in words, not one that the request itself has."""
    task = _meant(task)
    return bool(
        (_ON_SCREEN.search(task) or _THIS_ONE.search(task)) and re.search(r"\b(?:solve|answer|do|work out|figure out|what)\b", task, re.I)
        and not relay_to(task) and not _WRITTEN_OUT.search(task)
        and not any(rx.search(task) for rx in (_PICKS_IT, _SUBMIT, _ALL, _SOME, _NEXT))
    )  # fmt: skip


SHOWN_PROMPT = """Below is a problem written out as text from the user's screen (the user is practising); a figure is described in words. The user said: "{task}"
Solve the problem. Work it out step by step and check the result, against the choices if there are any.
Only if the text stops in the middle of the problem, or a lettered choice is plainly missing (the screen was cut off), reply only: MORE
A figure is described by eye, so its values may be a little off: if no choice fits exactly, pick the one that fits best.

{text}

Otherwise reply with exactly these two lines, maths in plain text without LaTeX:
ANSWER: <the answer; with choices, the letter of the right one and what it says>
WHY: <the solution in one to three short sentences; every step, if the user asked for steps or an explanation>"""


async def solve_shown(solver, shots: list[Frame], task: str, seconds: float = 240.0, tokens: int = 6000) -> str:
    """What to show the user for the problem on the screen, solved by a model
    that reads no pictures (brain/described.py): "MORE" when part of it is
    off the screen, "" without an answer."""
    import asyncio

    from ..types import Message
    from .described import PROBLEM_PROMPT

    said = ""
    try:
        async with asyncio.timeout(seconds):
            text = await solver.text_of(shots, PROBLEM_PROMPT)
            if not text:
                return ""
            prompt = SHOWN_PROMPT.format(task=" ".join(task.replace('"', "'").split())[:500], text=text)
            async for chunk in solver.stream([Message("user", prompt)], max_tokens=tokens):
                said += chunk
    except Exception:  # also out of time: what it wrote may do
        pass
    plain = said.replace("**", "")
    found = re.findall(r"^\s*ANSWER:\s*(.+?)\s*(?=^\s*WHY:|\Z)", plain, re.M | re.S)
    if not found:
        return "MORE" if re.search(r"^\s*MORE\b", plain, re.M) else ""
    why = re.findall(r"^\s*WHY:\s*(.+)", plain, re.M | re.S)
    return " ".join(found[-1].split())[:300] + (f"\n{why[-1].strip()[:1500]}" if why else "")


COPY_PROBLEM_PROMPT = """The user said: "{task}"
Copy the problem or question on this screenshot that they mean, with its answer choices if it has any, exactly as printed. If there is an AI chat beside it, copy nothing from the chat. Write maths in plain text: fractions as (top)/(bottom), powers as x^3, square roots as sqrt(x), limits as lim x->inf. Read every sign and power exactly. For a choice that is a graph or a picture, write [picture]. Reply in one line with only the problem, and its choices like this: A) <choice> B) <choice> ... If there is no problem on it, reply none."""


async def copy_problem(provider, frame: Frame, task: str, seconds: float = 120.0) -> str:
    """As copy_question, for one problem that may have no choices."""
    prompt = COPY_PROBLEM_PROMPT.format(task=" ".join(task.replace('"', "'").split())[:300])
    said = clean_copy(" ".join((await _ask(provider, prompt, frame, 500, seconds)).split()).strip("\"'` "))
    return "" if len(said) < 5 or said.lower().startswith("none") else said[:1500]


def has_choices(text: str) -> bool:
    return bool(re.search(r"(?<![\w(])A\)", text))


def tell_line(task: str, choices: bool) -> str:
    """What to ask the chat for when its answer goes into the bubble."""
    form = (
        "Final answer: <the letter of the right choice>"
        if choices
        else "Final answer: <the answer, in plain text without LaTeX>"
    )
    if re.search(
        r"\b(?:explain\w*|explanation|steps?|step-by-step|show (?:the |your |its )?work|how|why)\b", task, re.I
    ):
        return f" Solve it and explain it in short. End your reply with this line: {form}"
    return f" Solve it. Reply with only this line and nothing else: {form}"


_FINAL_LINE = re.compile(r"\bfinal answer\s*(?:is\s*)?[:\-]?[\s*]*", re.I)
_NOT_ANSWER = re.compile(
    r"\b(?:gemini|chatgpt|claude|copilot|grok|deepseek|perplexity)\b|can make mistakes|^\s*(?:share|copy|sources?|you said)\b",
    re.I,
)


def told(texts: list[str], asked: str) -> str:
    """What the chat's last "Final answer:" line says, from its window's text.
    A formula may be texts of its own after it: "Final answer: x =", "3"."""
    key = " ".join(asked.split())[:40]
    start = max((i for i, t in enumerate(texts) if key and key in " ".join(t.split())), default=-1)
    after = texts[start + 1 :]
    for i in range(len(after) - 1, -1, -1):
        found = list(_FINAL_LINE.finditer(after[i]))
        if not found:
            continue
        said = after[i][found[-1].end() :].strip()
        for more in after[i + 1 : i + 12]:
            if said and not re.search(r"[=+\-*/(,^<>≤≥≈]$", said) or _NOT_ANSWER.search(more):
                break
            said = f"{said} {more.strip()}".strip()
        said = " ".join(said.replace("**", "").split()).strip("`$ ")
        return "" if said.startswith("<the ") else said[:200]
    return ""


def shown_answer(e: Exam) -> str:
    """The bubble: "Gemini's answer: B) 14"."""
    said = e.letter
    if has_choices(e.copied) and (m := re.match(r"\(?([A-J])\b\)?", said)):
        said = m[1]
        body = re.search(rf"(?<![\w(]){said}\)\s*(.+?)(?=\s+{chr(ord(said) + 1)}\)|$)", e.copied)
        if body and "[picture" not in body[1].lower():
            said += f") {body[1].strip()}"
    return f"{e.via}'s answer: {said}"


def clean_copy(said: str) -> str:
    """What is left of the reply's form: "the question> ...", "</the question>",
    "Question 2 Spring 2017 Exam 1> ..." and "... is> A) ..." (21 December)."""
    said = re.sub(r"<\s*/?\s*the question\s*>", " ", said, flags=re.I)
    said = re.sub(r"^\s*the question\s*>\s*", "", said, flags=re.I)
    said = re.sub(r"^((?:question|problem|exercise)\b[^<>:=\-]{0,60}?)\s*>\s*", r"\1: ", said, flags=re.I)
    said = re.sub(
        r"([^\s\-=<>])>(\s+\(?A[).:])", r"\1\2", said
    )  # glued to the word before choice A: not "x > 0", not "->"
    if "<" not in re.split(r"\s\(?[A-J][).:]\s", said)[-1]:
        said = re.sub(r"(?<=[^\s\-=])>\s*$", "", said)  # the form's last ">", not the end of a vector <1, 2>
    return " ".join(said.split())


def chat_reply(texts: list[str], asked: str) -> str:
    """The chat window's text after the question typed into it."""
    key = " ".join(asked.split())[:40]
    start = max((i for i, t in enumerate(texts) if key and key in " ".join(t.split())), default=-1)
    return " ".join(texts[start + 1 :] if start >= 0 else texts)


def chat_answer(texts: list[str], asked: str, final: bool = False) -> str:
    """The letter the chat gave, from the window's text after the question
    typed into it: its last "Final answer"; else, unless `final`, its last
    "Answer: C" or "the answer is C" (a chat that kept no form)."""
    after = chat_reply(texts, asked)
    found = [m[1].upper() for m in _FINAL.finditer(after)]
    if not found and not final:
        found = [m[1].upper() for m in _ANSWER.finditer(after) if m[0] not in asked]
    return found[-1] if found else ""


ANSWER_PROMPT = """The screenshot shows an AI chat that was asked a question with answer choices. Has it finished its reply, ending with a line "Final answer: <letter>"? If so, reply with only that letter. Reply none if it is still writing or thinking, or gave no final answer."""


TOLD_PROMPT = """The screenshot shows an AI chat that was asked to solve a problem. Has it finished its reply, with a line "Final answer: ..."? If so, reply with only what its last such line says after the colon. Reply none if it is still writing or thinking, or gave no final answer."""


async def told_in_picture(provider, frame: Frame) -> str:
    said = (await _ask(provider, TOLD_PROMPT, frame, 80)).strip(" \"'*`")
    said = _FINAL_LINE.sub("", said, count=1)
    return "" if not said or said.lower().startswith("none") or "<the " in said else said[:200]


async def answer_in_picture(provider, frame: Frame) -> str:
    said = (await _ask(provider, ANSWER_PROMPT, frame, 6)).strip(" .\"'*()")
    return said.upper() if re.fullmatch(r"[A-Ja-j]", said) else ""
