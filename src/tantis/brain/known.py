"""A question of general knowledge that the model on this Mac is sure of: answered at once, from memory, in the bubble.

28 December, the owner: "how do I make a fire" is for the AI on this Mac, "can you look up how to make a fire" for the web.
With the planner in charge the first one opened a search in the browser, scrolled, and answered after 18 seconds. Nothing is
opened or pressed here. A way of doing something is written by the larger model where there is one, as the small one mixes up
the order of the steps. Both may still say LOOKUP, and an answer with a price, a phone number, a version or a model number, which
nobody should give from memory, is not given: then it is looked up after all."""

from __future__ import annotations

import contextlib
import copy
import re
import unicodedata
from collections.abc import Callable
from datetime import date
from difflib import SequenceMatcher

from . import from_memory, lookup
from .look import _ask

SMALL_S, LARGE_S = 12.0, 40.0
PROMPT = """Today is {today}. Someone asks: "{question}"

Answer from what you know, in the language that the question itself is written in, not one that it asks about. {shape} Write only the answer, without an introduction, without offers, and without a word about yourself. Leave out every detail that you are not certain of. If you do not know the answer for certain, or if it may have changed in the last years, reply only: LOOKUP"""
SHAPE_FACT = "One to three short sentences, the answer itself first."
# "How do you say thank you in Japanese": a word is wanted, not a way of doing it.
_SAYS = re.compile(r"\bhow (?:do|does|would|can|to)\b.{0,12}\b(?:say|spell|pronounce|write)\b", re.I)
SHAPE_HOW = 'One sentence that sums it up, then three to seven lines that begin with "- ", one step or point each, in the order they are done, with what matters for safety where it belongs. 60 to 150 words in all.'
# "Why is the sky blue" and "how does a vaccine work" want some sentences, not steps.
SHAPE_WHY = "Two to five sentences that explain it simply, the main reason first."
_WHY = re.compile(r"^\W*(?:why\b|how (?:does|do|did|is|are|was|were) (?!i\b|you\b|we\b|people\b)|explain\b|what (?:causes|happens|is the difference)\b|about\b|tell me about\b)", re.I)


def _plain(said: str) -> str:
    rows = [re.sub(r"\s+", " ", r.replace("**", "").replace("`", "")).strip(" #\t") for r in said.splitlines()]
    return from_memory.without_notes("\n".join(re.sub(r"^(?:[*•]|\d{1,2}[.)])\s+", "- ", r) for r in rows if r)).strip()


def checked(said: str, question: str) -> str:
    """The answer; "" when the model gave up, or says what nobody should say from memory."""
    if not said or re.search(r"\bLOOK ?UP\b", said):
        return ""
    answer = _plain(said)
    return answer if re.search(r"\w", answer) and not from_memory.unread(answer, question) else ""


def wants_large(question: str) -> bool:
    """A way of doing something: the larger model writes it."""
    return not _WHY.match(question) and not _SAYS.search(question) and lookup.is_how_to(question)


# ------------------------------------------------------------------ how sure it is
# 28 December: asked "are you sure", the 4B said yes to eleven of ninety facts that it then had wrong ("the 23rd president was
# Franklin Pierce", "the deepest lake is Lake Itasca"). Asked for the bare answer, Ollama also tells how likely the model held
# each piece of it: 98% for George Washington, 13% for the 23rd president. Below SURE, or when the sentence says something else,
# it is looked up. Two of 34 wrong answers to 330 questions passed; asked five times over, as before, the same two did, for 0.7 s.
# This takes 0.2 s, before anything is written.
AGAIN = 'Question: "{question}"\nReply with only the answer itself: a name, a number or a few words. No sentence.'
SURE = 0.6
TIMES, AGAIN_S = 5, 6.0  # a server that does not tell how likely is asked again, with some chance in it
_ONE_ANSWER = re.compile(
    r"^\W*(?:(?:so|hey|ok(?:ay)?|and|please|tell me|do you know|can you tell me)[, ]+)*(?:who(?:'s|se)?|when|where|which|whom|in (?:what|which)|(?:what|how) (?:many|much|far|tall|old|long|big|high|deep|heavy|fast|large|hot|cold)"
    r"|what(?:'s| is| are| was| were) (?:the|[\w ]+'s)|what (?!(?:is|are|was|were|does|do|did|happens|causes|makes)\b)\w+)\b",
    re.I,
)
_IN_WORDS = re.compile(r"\b(?:difference|meaning|(?<!boiling )(?<!melting )(?<!freezing )point|purpose|idea|reason|definition|theor(?:y|em)|law|process|function|role|best|way)\b|\bwhat (?:kind|sort|type)s? of\b", re.I)
_NUMBERS = {w: str(n) for n, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve".split())}
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
_UNITS = (1.0, 0.3048, 1 / 0.3048, 1.609, 1 / 1.609, 2.2046, 1 / 2.2046)  # feet, miles and pounds against metres, kilometres and kilograms
_SMALL_WORDS = frozenset("the a an of in on at and or to is was are were it by for from with about approximately around city river lake mount mountain state king queen sir dr saint st ii iii iv".split())


def one_answer(question: str) -> bool:
    """Whether a name, a number or a date is the whole answer, so that two answers can be held against each other."""
    return bool(_ONE_ANSWER.match(question)) and not _IN_WORDS.search(question)


def _bare(said: str) -> str:
    said = unicodedata.normalize("NFKD", re.split(r"</think>|\s\(", said.strip())[0])
    said = "".join(c for c in said if not unicodedata.combining(c)).replace("₂", "2").lower()
    return re.sub(r"\b(?:" + "|".join(_NUMBERS) + r")\b", lambda m: _NUMBERS[m[0]], said)


def agrees(short: str, full: str, question: str) -> bool:
    """Whether the bare answer is the one that the sentence gives."""
    short, full, asked = _bare(short), _bare(full), _bare(question)
    numbers = [float(n.replace(",", "")) for n in _NUMBER.findall(short)]
    if numbers:
        theirs = [float(n.replace(",", "")) for n in _NUMBER.findall(full)]
        n = numbers[0]
        loose = 0.0 if re.search(r"\b(?:year|when|date|how many)\b", asked) and n == int(n) else 0.02
        units = _UNITS if re.search(r"\bhow (?:tall|high|deep|long|far|fast|big|wide|heavy)\b", asked) else (1.0,)
        return any(abs(n * u - t) <= loose * abs(t) for u in units for t in theirs)
    words = [w for w in re.findall(r"[^\W\d_]+", short) if w not in _SMALL_WORDS]
    new = [w for w in words if w not in asked.split()] or words
    if not new:
        return False
    theirs = re.findall(r"[^\W\d_]+", full)
    if len(new) > 1 and "".join(new[-2:]) in "".join(theirs):  # "Qin Shihuang" and "Qin Shi Huang"
        return True
    return any(w == t or len(w) > 4 and SequenceMatcher(None, w, t).ratio() >= 0.8 for w in new[-1:] for t in theirs)


async def bare(provider, question: str) -> tuple[str, float | None]:
    """(the answer in a word or two, how likely its least likely piece was). None: this server does not tell."""
    once = copy.copy(provider)
    once.chances = []
    said = await _ask(once, AGAIN.format(question=question.replace('"', "'")), None, 24, AGAIN_S)
    return said, min(once.chances, default=None)


async def wavers(provider, question: str, full: str, short: str = "") -> bool:
    """True when `short`, or the model asked again, says something else than `full`."""
    if short and not agrees(short, full, question):
        return True
    again = copy.copy(provider)
    again.temperature = 1.0
    for _ in range(TIMES - 1):
        said = await _ask(again, AGAIN.format(question=question.replace('"', "'")), None, 24, AGAIN_S)
        if said and not agrees(said, full, question):
            return True
    return False


def checks_itself(question: str) -> bool:
    """`answer` finds out by itself whether the model knows this: nobody has to ask it before."""
    return one_answer(question) and not _WHY.match(question) and not wants_large(question)


async def answer(provider, question: str, today: date | None = None, writer: Callable | None = None) -> str:
    today = today or date.today()
    why = bool(_WHY.match(question))
    how_to = wants_large(question)
    prompt = PROMPT.format(today=f"{today:%A}, {today.day} {today:%B %Y}", question=question.replace('"', "'"), shape=SHAPE_WHY if why else SHAPE_HOW if how_to else SHAPE_FACT)
    if how_to and writer is not None:
        with contextlib.suppress(Exception):  # not downloaded, no memory: the small one answers
            if (careful := await writer()) is not None and (said := await _ask(careful, prompt, None, 1200, LARGE_S, lines=True)):
                return checked(said, question)  # "" as well: what the large one does not know, the small one does not either
    checks = checks_itself(question)
    short, sure = await bare(provider, question) if checks else ("", None)
    if sure is not None and sure < SURE:
        return ""
    said = checked(await _ask(provider, prompt, None, 420 if how_to or why else 160, SMALL_S, lines=True), question)
    if said and checks and (not agrees(short, said, question) if sure is not None else await wavers(provider, question, said, short)):
        return ""
    return said


# ------------------------------------------------------------------ without the internet
# 28 December, the owner: "if there is no wifi, skip all lookup features and just use local AI".
OFFLINE = "There is no internet, so this is from memory and I could not check it."
UNSURE = "I am not sure of this, and there is no internet to check it."
ONLY_ONLINE = "There is no internet connection, and I can't answer that without one."
OFFLINE_PROMPT = """Today is {today}. Someone asks: "{question}"

There is no internet, so nothing can be looked up. Answer from what you know, in the language that the question itself is written in, not one that it asks about. {shape} Write only the answer, without an introduction, without offers, and without a word about yourself. Leave out every detail that you are not certain of. If you have no idea of the answer, reply only: LOOKUP"""
SHAPE_STEPS = "Reply with only the steps of the most usual way on a Mac, in the order they are done, one per line, numbered 1. 2. 3., each a short order of at most 18 words that begins with a verb and names the key, button or menu to use. At most 8 lines."
# Of this day or hour: nobody has it in memory, and a small model would make it up.
_OF_TODAY = re.compile(
    r"\b(?:weather|forecast|temperature (?:outside|today|tonight|tomorrow|in|right now)|(?:going to|gonna|will it|is it) (?:rain|snow|be)\w*|(?:rain|snow)(?:ing)? (?:today|tonight|tomorrow)|air quality|pollen|sunset|sunrise"
    r"|how (?:hot|cold|warm|windy|humid) (?:is|will)|is it (?:sunny|cloudy|windy|raining|snowing|cold|hot|warm|freezing|humid)"
    r"|news|headlines?|scores?|standings|polls?|traffic|flight status|in theaters|exchange rate|what time (?:do|does|is|are) .{2,60}\b(?:open|close|start|end)s?|stock price|bitcoin|prices?|costs?|on sale|(?:opening|closing|store|business) hours|hours (?:of|for)|open (?:now|late)|(?:is|are) .{2,50}\b(?:open|closed)"
    r"|time (?:is it )?in|today|tonight|tomorrow|yesterday|right now|this (?:week|weekend|month|year|season)|last (?:night|week|month)|latest|newest|most recent|happening)\b|\bis .{2,40}\bdown$",
    re.I,
)


def only_online(question: str) -> bool:
    return bool(_OF_TODAY.search(question))


async def offline_answer(provider, question: str, today: date | None = None, writer: Callable | None = None, steps: bool = False) -> str:
    """What the models here know of it, told also when they are not sure: whoever shows it says so (OFFLINE). "" for nothing."""
    today = today or date.today()
    why = bool(_WHY.match(question))
    long = steps or not why and (wants_large(question) or not one_answer(question))
    shape = SHAPE_STEPS if steps else SHAPE_WHY if why else SHAPE_HOW if wants_large(question) else SHAPE_WHY if long else SHAPE_FACT
    prompt = OFFLINE_PROMPT.format(today=f"{today:%A}, {today.day} {today:%B %Y}", question=question.replace('"', "'"), shape=shape)
    if long and writer is not None:
        with contextlib.suppress(Exception):
            if (careful := await writer()) is not None and (said := checked(await _ask(careful, prompt, None, 1200, LARGE_S, lines=True), question)):
                return said
    return checked(await _ask(provider, prompt, None, 420 if long or why else 160, SMALL_S, lines=True), question)


async def note_for(provider, question: str, said: str) -> str:
    """What is said under an answer that nobody could check: a fact that the model only guesses is called one."""
    if checks_itself(question):
        short, sure = await bare(provider, question)
        if sure is not None and sure < SURE or short and not agrees(short, said, question):
            return UNSURE
    return OFFLINE
