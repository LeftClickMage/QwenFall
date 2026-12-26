"""Small looks at a screenshot, so that a small model does not have to remember
what was on it: has the page loaded, whose conversation is open, what do they
ask for, and what does the page say to that."""

from __future__ import annotations

import asyncio
import copy
import re
from io import BytesIO

from PIL import Image

from ..types import Frame, Message

BLANK = 0.995  # this share of the page in one colour: nothing is on it yet
LOAD_WAIT_S = 6.0  # a slow page: longer, and the model looks at what there is
WHO_TIMEOUT_S = 8.0
WHO_PROMPT = (
    "This is a chat app. Whose conversation is open? Its name is in the bar at the top of the messages, and it is the "
    "highlighted one in the list on the left. Reply with only that name."
)

COPY_PROMPT = """The user said: "{task}"
Which text on this screenshot do they mean? They spoke, so their words are only close to it. Reply with only that text, copied letter by letter from the screenshot, with every number, _ and - in it. If it is not there, reply none."""


FIND_PROMPT = """The user said: "{task}"
Is what they want to find visible on this screenshot? Read the words under each item. If one fits, reply with only its title, copied from the screenshot. If none fits, reply none."""


VIDEO_PROMPT = """Do not write commands now. Answer one question about the screenshot: is it a YouTube page with one large video player (a video that is open, not a list of videos to choose from)? Reply with only one word. no: there is no large player, or it is a YouTube Short (a tall, narrow player). ad: the player shows an advertisement now (it says "Sponsored", "Skip" or "Visit advertiser" on it). yes: the player shows the video itself."""


async def youtube_video(provider, frame: Frame, system: str) -> str:
    """Whether a YouTube video is open: "yes", "no" or "ad". `system`: the instructions that were read
    with the picture already (brain/ahead.py), so that the answer takes 0.1 s."""
    said = ""
    provider = copy.copy(provider)  # its clocks stay its own
    try:
        async with asyncio.timeout(WHO_TIMEOUT_S):
            messages = [Message("system", system), Message("user", VIDEO_PROMPT)]
            async for chunk in provider.stream(messages, images=[frame], max_tokens=8):
                said += chunk
    except Exception:
        return "no"
    return next((w for w in ("yes", "ad", "no") if re.search(rf"\b{w}\b", said.lower())), "no")


def blank_page(frame: Frame, area=None) -> bool:
    """A browser window that has not drawn its page: one colour where the page
    goes. The top fifth (tabs, address bar) and the edges do not count.
    `area`: the window, when it takes up only a part of the screen."""
    try:
        with Image.open(BytesIO(frame.jpeg)) as im:
            im.draft("L", (frame.width // 4, frame.height // 4))
            gray = im.convert("L")
            if area is not None:
                k = gray.width / frame.width
                gray = gray.crop(tuple(round(v * k) for v in (area[0], area[1], area[0] + area[2], area[1] + area[3])))
            w, h = gray.size
            part = gray.crop((w // 6, h // 5, w - w // 6, h - h // 8))
    except Exception:
        return False
    counts = part.histogram()
    top = max(range(256), key=counts.__getitem__)
    return sum(counts[max(0, top - 3) : top + 4]) >= BLANK * sum(counts)


async def _ask(
    provider, prompt: str, frame: Frame | list[Frame] | None, max_tokens: int, timeout_s: float = WHO_TIMEOUT_S, lines: bool = False
) -> str:
    said = ""
    provider = copy.copy(provider)  # its clocks stay its own
    try:
        async with asyncio.timeout(timeout_s):
            images = frame if isinstance(frame, list) else [frame] if frame else []
            async for chunk in provider.stream([Message("user", prompt)], images=images, max_tokens=max_tokens):
                said += chunk
    except Exception:
        return ""
    return said.strip() if lines else " ".join(said.split())


async def open_chat(provider, frame: Frame) -> str:
    """The name of the conversation that is open, as the model reads it; "" without an answer."""
    return (await _ask(provider, WHO_PROMPT, frame, 24))[:80]


WANT_PROMPT = """This is the user's conversation with {who}. The grey messages on the left are from {who}. What does the last grey message ask for? Reply with only the words to search for on Google to answer it, with every detail in it (how many, what, which place). If nothing has to be looked up for it, reply none."""
REPLY_PROMPT = """{asks}
Write the message that gives the answer, with what this web page shows: one or two friendly sentences with the real names and numbers from the page, and nothing that is not on it. If they asked for a number of things, such as three, give exactly that many. Reply with only the message. If the page does not show the answer, reply none."""


_NOT_THERE = re.compile(
    r"\b(?:does(?:n't| not)|do(?:n't| not)|did(?:n't| not)|is(?:n't| not)|are(?:n't| not)|cannot|can't|could(?:n't| not)|no)\s+(?:\w+\s+){0,2}?"
    r"(?:show|say|mention|contain|have|give|include|list|explain|answer|provide|find|see|visible|shown|mentioned|found|there|information|answer|details?)\b"
    r"|\bnot (?:on|in) (?:the|this) (?:page|screenshot|screen)\b|\bno (?:information|answer|mention)\b",
    re.I,
)


_OF_THE_PAGE = re.compile(
    r"\b(?:page|screenshot|screen|search results?|results|website|site|article|video|text)\b", re.I
)  # not "it does not have a fixed value"


def _or_nothing(said: str, limit: int) -> str:
    said = said.strip("\"'`“” ")
    return "" if said.lower().rstrip(".") in ("", "none") else said[:limit]


_ASKS = re.compile(r"\?|^\W*(?:(?:hey|hi|hello|yo|ok(?:ay)?|so|please)\W+)*(?:can|could|would|will|what|where|which|who|how|when|give|send|tell|find|recommend|suggest|any)\b|\b(?:i need|looking for|let me know)\b", re.I)


def last_message(controls: list[dict] | None) -> str:
    """What they wrote last, word for word, from the list of Messages itself: all of it since the user's own last message,
    else the last one that asks something. 26 December: read from the picture, an older message further up was answered, about a whole state
    instead of a town. Theirs stand on the left, the user's own on the right. "" when it cannot be told."""
    said = [c for c in controls or [] if c.get("id") == "CKBalloonTextView" and str(c.get("value") or "").strip()]
    field = next((c for c in controls or [] if c.get("id") == "messageBodyField"), None)
    if not said or field is None:
        return ""
    left, right = field["x"], field["x"] + field["w"]
    rows = [(c["x"] - left < right - c["x"] - c["w"], " ".join(str(c["value"]).split())) for c in sorted(said, key=lambda c: c["y"])]
    own = [i for i, (them, _) in enumerate(rows) if not them]
    sent = {rows[i][1] for i in own}  # in a conversation with oneself every message comes back on the left
    theirs = [i for i, (them, text) in enumerate(rows) if them and text not in sent]
    new = [i for i in theirs if not own or i > own[-1]]
    asking = [i for i in theirs if _ASKS.search(rows[i][1])]
    if asking and asking[-1] not in new:
        new = asking[-1:]
    return "\n".join(rows[i][1] for i in (new or theirs[-1:])[-3:])


CUT = 120  # so much of a value the app sends
_WANT_TEXT = """{who} wrote this message to the user:
"{message}"
What does it ask for? Reply with only the words to search for on Google to answer it, with every detail in it, word for word (how many, what, which town). If nothing has to be looked up for it, reply none."""
_LEADS_IN = re.compile(r"^(?:(?:hey|hi|hello|yo|ok(?:ay)?|so|please|btw)\b[\s,!]*|(?:can|could|would|will)\s+you\s+(?:please\s+)?(?:(?:give|tell|send|find|show|get)\s+me\s+)?|(?:do\s+you\s+know|what\s+are|what's|give\s+me|tell\s+me|find\s+me|send\s+me)\s+)+", re.I)
_DETAIL = re.compile(r"\b(?:\d[\d:.,]*|[A-Z][\w'\u2019.&-]+)")
_TOWN = re.compile(r"\b(?:in|near|around)\s+(?!(?:the|a|an|my|your|our|this|that|it|here|there|town|total|general|case|order)\b)(?P<town>[^\W\d_][\w'\u2019-]*(?:\s+(?-i:[A-Z])[\w'\u2019-]+){0,3})(?P<after>\s*,?\s*[A-Za-z.]*)", re.I)


def _all_of_it(want: str, message: str) -> str:
    """`want`, when it has every number and name of the message; else the message itself, without its "can you give me"."""
    first = re.match(r"\W*(\w+)", message)
    needs = {d.group().strip(".,:").lower() for d in _DETAIL.finditer(message) if first is None or d.start() != first.start(1)} - {"i", "i'm", "i\u2019m"}
    if want and all(n in want.lower() for n in needs):
        return want
    asks = [s for s in re.split(r"(?<=[?!.])\s+|\n", message) if s.strip()]
    asked = next((s for s in reversed(asks) if "?" in s), " ".join(asks))
    return re.sub(r"^the\s+", "", _LEADS_IN.sub("", asked), flags=re.I).strip(" ?.!")[:150] if want else ""


async def with_state(provider, want: str, state: str) -> str:
    """ "places to eat in Lakewood" is "... in Lakewood, OH" for a user who lives in Ohio, if there is such a town. A
    state or country that was named stays, and so does a place that everybody knows elsewhere (Paris)."""
    from ..details import STATES

    short = next((k for k, v in STATES.items() if state and state.strip().lower().replace("_", " ") in (k, v.replace("_", " "))), "")
    m = _TOWN.search(want)
    if not short or m is None:
        return want
    town, full = m["town"].strip(), STATES[short].replace("_", " ").title()
    low = want.lower()
    if town.lower() in {v.replace("_", " ") for v in STATES.values()} or any(re.search(rf"\b{v.replace('_', ' ')}\b", low) for v in STATES.values()):
        return want
    if re.fullmatch(r"\s*,?\s*[A-Z]{2}\.?", m["after"]) or re.match(r"\s*,", m["after"]):
        return want
    said = await _ask(provider, f"Is there a town or city called {town} in {full}? Reply only yes or no.", None, 4)
    named = town if town != town.lower() else town.title()
    return f"{want[: m.start('town')]}{named}, {short.upper()}{want[m.end('town') :]}" if said.lower().startswith("yes") else want


async def what_they_want(provider, frame: Frame, who: str, message: str = "", state: str = "") -> str:
    """What the person's last message asks to have looked up, as search words; "" for nothing. `message`: its words, when
    the app lists them; `state`: where the user lives."""
    if not message:
        return _or_nothing(await _ask(provider, WANT_PROMPT.format(who=who), frame, 40), 150)
    cut = any(len(line) >= CUT for line in message.split("\n"))  # the rest of it is in the picture
    want = _or_nothing(await _ask(provider, _WANT_TEXT.format(who=who, message=message), frame if cut else None, 40), 150)
    return await with_state(provider, _all_of_it(want, message), state) if want else ""


def names_the_town(said: str, want: str) -> str:
    """The reply speaks of the place that was asked about: "in Ohio" becomes "in Lakewood, OH"."""
    from ..details import STATES

    m = re.search(r"\bin (?P<town>[^,]+), (?P<state>[A-Z]{2})\b", want)
    full = STATES.get(m["state"].lower(), "").replace("_", " ") if m else ""
    if not full or re.search(rf"\bin {re.escape(m['town'])}\b(?!\s+[A-Z][a-z])", said, re.I):
        return said
    return re.sub(rf"\bin {full}\b", f"in {m['town']}, {m['state']}", said, count=1, flags=re.I)


async def reply_from_page(provider, frame: Frame, who: str, want: str, task: str) -> str:
    """The message with the facts, written while the page that has them is on
    the screen. Afterwards a 4B makes them up (18 December: three restaurants
    that do not exist)."""
    asks = f'{who} asked the user: "{want}"' if want else f'The user said: "{" ".join(task.split())[:400]}"'
    return names_the_town(_or_nothing(await _ask(provider, REPLY_PROMPT.format(asks=asks), frame, 160), 600), want)


ANSWER_PROMPT = """The user asked: "{task}"{before}
Answer from this web page, in one to three sentences. Use only the names and numbers that are on the page, letter by letter; the search words at the top are only a guess, so never take a name or a number from there. When the request points at something said before ("those classes") that you cannot see, answer it for the ones the page names. Reply with only the answer. If the page does not show it, reply none."""


POPUP_PROMPT = """Do not write commands now. Answer one question about the screenshot: is a pop-up over the page now? That is a box or bar laid on top of the page, or a sign-up that fills the whole screen, which asks to sign up, subscribe, accept cookies, allow notifications, log in, chat, or shows an ad. A box that is part of the article itself, such as a price card or a sign-up form between paragraphs, is not one. Reply yes or no."""


async def covered_by_popup(provider, frame: Frame) -> bool:
    return bool(re.match(r"\W*yes\b", await _ask(provider, POPUP_PROMPT, frame, 4), re.I))


async def answer_from_page(provider, frame: Frame, task: str, before: str = "") -> str:
    """The answer to a look-up, written from the page alone. With the whole
    task in view a 4B gave the course numbers of its own search words."""
    before = f"\nEarlier in the conversation: {before[-600:]}" if before else ""
    said = await _ask(provider, ANSWER_PROMPT.format(task=" ".join(task.split())[:400], before=before), frame, 200)
    said = _or_nothing(said, 900)
    # 20 December: "The page does not show what ambient occlusion is." was taken for the answer, and the research ended.
    return "" if len(said) < 220 and _NOT_THERE.search(said) and _OF_THE_PAGE.search(said) else said


async def find_on_page(provider, frame: Frame, task: str) -> str:
    """The title of what the user is scrolling for, when it is on the screen;
    "" when it is not. Asked to plan, a 4B scrolls on past it."""
    said = (await _ask(provider, FIND_PROMPT.format(task=" ".join(task.split())[:400]), frame, 60)).strip("\"'`“” ")
    return "" if not said or said.lower().startswith("none") else said[:160]


async def text_to_copy(provider, frame: Frame, task: str) -> str:
    """The text on the screen that the user wants copied, letter by letter: in
    the middle of a task a 4B writes down the user's spoken version of it."""
    said = (await _ask(provider, COPY_PROMPT.format(task=" ".join(task.split())[:400]), frame, 120)).strip("\"'`“” ")
    return "" if not said or said.lower().rstrip(".") == "none" else said[:400]
