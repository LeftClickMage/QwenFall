"""A request that no rule reads, said again by the small model as one command
that Tantis knows: "make the talking words show up" is "turn on captions".

The model writes no mouse or keyboard command here and sees no picture: it
picks a line from a list, in about half a second, and code checks it. Names,
times and topics have to be the user's own words. Nothing that closes, quits,
deletes or sends is on the list, so a wrong guess can do no harm. When the
model says "none", or the answer does not hold up, the request goes on as before.
"""

from __future__ import annotations

import asyncio
import re

from .types import Message

TIMEOUT_S = 6.0
MAX_WORDS = 22

# The command, and what it does in other words: with those a 4B model takes fewer of them for "resume the video".
KNOWN = {
    "pause the video": "", "resume the video": "it was paused", "mute the video": "", "unmute the video": "its sound is off and is to come back", "turn on captions": "subtitles",
    "turn off captions": "", "theater mode": "", "exit theater mode": "", "full screen": "the video fills the screen, or stops doing so",
    "next video": "", "restart the video": "from its beginning", "speed up the video": "it plays faster", "slow down the video": "it plays slower",
    "normal speed": "", "skip the ad": "", "volume up": "louder", "volume down": "less loud", "volume mute": "no sound at all",
    "scroll down": "lower on the page", "scroll up": "higher on the page", "scroll to the top": "", "scroll to the bottom": "",
    "next tab": "the one to the right", "previous tab": "the one to the left", "new tab": "", "reopen the last tab": "one that was closed",
    "go back": "to the page before", "go forward": "to the page after, once gone back", "reload": "load the page or site again",
    "zoom in": "everything bigger", "zoom out": "everything smaller", "find on this page": "a search in the page",
    "go to this YouTuber's channel": "", "summarize this video": "", "play the first video on this page": "",
}  # fmt: skip
FIXED = tuple(KNOWN)

# The request comes last, so that the model has the rest read already.
PROMPT = """Someone talks to the assistant on their computer. Say what they want again, as the ONE command from this list that means the same. In brackets is what it does; do not write that. Replace <...> with the user's own words.
{fixed}
volume <number>%
play it at <number>x (playback speed)
skip to <time> (of the video)
skip ahead <time> (in the video)
go back <time> (in the video)
skip to the part where <what happens>
open <app or website>
search YouTube for <words>
play <name>'s newest video
play the newest video on this channel
find a video on this channel that was posted at most <time> ago
find a video on this channel that was posted at least <time> ago

Write none when nothing on the list means the same, when it is a question, or when they want more than one thing. Never guess. Writing, sending, deleting, closing, buying, clicking a certain thing, liking, subscribing and settings are not on the list: none.
Speech recognition can have a word wrong: "been Safari" is open Safari.

"get those words off the bottom of the video" = turn off captions
"like this video" = none
"go up to 80 percent sound" = volume 80%
"what is the volume of a cube" = none
"turn on dark mode" = none
"gimme the page before this one" = go back
"get this tab out of here" = none
"hop over the next 20 seconds" = skip ahead 20 seconds
"I missed that, 15 seconds" = go back 15 seconds
"tell Anna I am late" = none
"put on something new from MrBeast" = play MrBeast's newest video
"do a little dance" = none
"{task}" ="""

_OPEN = [
    (re.compile(p, re.I), slot)
    for p, slot in (
        (r"volume (?P<s>\d{1,3})%?", "number"),
        (r"play it at (?P<s>\d(?:\.\d+)?)x", "number"),
        (r"skip to the part where (?P<s>.+)", "words"),
        (r"skip to (?P<s>.+)", "time"),
        (r"skip ahead (?P<s>.+)", "time"),
        (r"go back (?P<s>.+)", "time"),
        (r"open (?P<s>[^,;]+)", "name"),
        (r"search YouTube for (?P<s>.+)", "words"),
        (r"play (?P<s>.+?)'s newest video", "name"),
        (r"play the newest video on this channel(?P<s>)", "none"),
        (r"find a video on this channel that was posted at (?:most|least) (?P<s>.+) ago", "time"),
    )
]
_NUMBERS = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
_TENS = {w: 20 + 10 * i for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())}
_LOOSE = set("a an the of in on at to and he she they it is are his her their him them this that video part where when about".split())
_UNITS = re.compile(r"(?:second|minute|hour|day|week|month|year|sec|min|hr)s?")


def _words(text: str) -> list[str]:
    """Its words; numbers as digits, so that "five" is "5"."""
    out: list[str] = []
    for w in re.findall(r"[a-z]+|\d+", text.lower().replace("\u2019", "'").replace("'s", "")):
        if w in _NUMBERS:
            n = _NUMBERS.index(w)
            if out and out[-1].isdigit() and int(out[-1]) in _TENS.values() and 0 < n < 10:
                out[-1] = str(int(out[-1]) + n)
            else:
                out.append(str(n))
        else:
            out.append(str(_TENS[w]) if w in _TENS else w)
    return out


# These things are asked for in so many words, or not at all. A command that has none of them was made up.
_HAS_TO_SAY = {
    "volume": r"volume|sound|audio|loud|quiet|hear|noise|speaker|soft|mute|silen|crank|percent|%|\bup\b|\bdown\b",
    "captions": r"caption|subtitle|subs|\bcc\b|words|text|read|talking|letters",
    "theater": r"theat|cinema|wide",
    "tab": r"\btabs?\b|\bpage|closed",
    "speed": r"speed|pace|veloc|boost|hurry|rush|rapid|crawl|fast|slow|quick|\dx|\bx\b|rate|times|normal",
    "ad": r"\bads?\b|advert|commercial|sponsor|promo|interrupt|\bskip(?:ping)?(?:\s+(?:it|this|that|the\s+button))?\W*$",  # not "skip this song"
    "channel": r"channel|page|profile|youtuber|creator|guy|person|\bhis\b|\bher\b|\btheir\b|\bhe\b|\bshe\b|\bthey\b",
    "resume": r"play|resume|continu|carry|go on|keep|paus|watch|start|video|freez",
    "restart": r"start|begin|again|over|replay|rewind|first|top",
    "full screen": r"full|screen|big|fill|whole|max",
    "go back": r"back|prev|last|before|return|earlier|prior|undo|rewind|again|miss|repeat",
    "next video": r"video|vid\b|clip|skip|\bone\b|watch|play",
    "find on this page": r"search|page|look|word|something",
    "next tab": r"next|right|over|forward|switch|change|other|after",
    "previous tab": r"prev|left|back|last|before",
    "unmute": r"unmute|sound|audio|volume|hear|silen|mute|noise|quiet",
    "mute": r"mute|silen|quiet|\boff\b|shut|kill|cut|sound|hush|zero|nois",
    "zoom": r"zoom|big|small|large|clos|near|wide|shrink|scale|tiny|enlarg|size|expand|magnif",
    "summarize": r"summar|about|recap|gist|short|explain|happen|point|tell|sum|rundown|break",
}
_NTH_VIDEO = re.compile(r"\b(first|second|third|fourth|fifth|sixth)\s+(?:youtube\s+)?(?:video|vid|clip|one|thumbnail)\b", re.I)
_ACTS = re.compile(
    r"\b(?:send|text|tell|e-?mail|reply|message|delete|remove|trash|buy|order|pay|post|comment|like|subscribe|unsubscribe|follow|share|download|upload|save|write|type|print|call"
    r"|remind|alarm|timer|schedule|quit|log|sign|install|move|rename|copy|paste|settings?|brightness|bluetooth|wi-?fi|playlist|folder|files?|click|press|select|translate|draw|questions?|problems?|buttons?|links?|transcript)\b", re.I)  # fmt: skip
# 23 December: a small model reads "don't pause the video" as "pause the video", and leaves out "if an ad comes on".
_NOT_SO = re.compile(r"^\W*(?:(?:please|no|hey|and|so|but|just)[\s,]+)*(?:don'?t|do\s+not|never|stop\s+(?!playing|showing)[a-z]+ing)\b|\bi\s+(?:didn'?t|did\s+not|never)\s+(?:say|said|ask|asked|want|wanted|mean|meant)\b|\b(?:doesn'?t|does\s+not|isn'?t|won'?t)\s+work|\bis(?:n'?t|\s+not)?\s+(?:broken|working)\b", re.I)
_TURNS_OFF = ("turn off captions", "exit theater mode")
_LATER = re.compile(
    r"\b(?:if|unless|whenever|as\s+soon\s+as)\b(?!\s+(?:you\b|possible|(?:it|that)(?:'s|\s+is|\s+isn't)\s+(?:ok|okay|alright|all\s*right|possible|not\s+too|too)|it\s+would))"
    r"|\b(?:when|once|until|after)\s+(?:(?:the|an?|this|it|my)\s+)?(?:\w+\s+)?(?:comes?|ends?|starts?|stops?|finish(?:es)?|is\s+(?:over|done|finished))\b|\bin\s+(?:\S+\s+)?(?:\S+\s+)(?:minutes?|hours?)\W*$", re.I)
# Things of the Mac or of an app, not of the page or its video
_NOT_THE_PAGE = re.compile(r"\b(?:mic|microphone|notifications?|autoplay|record(?:ing)?|lock|shut\s*down|(?:restart|speed\s+up|slow\s+down)\s+(?:my|the|this)\s+(?:computer|mac|macbook|laptop|app|quiz|exam|game|chat|download))\b|^\W*(?:never\s?mind|cancel)\W*$", re.I)
_NOT_THE_SOUND = re.compile(r"\b(?:font|text|price|heat|temperature|thermostat|lights?|brightness|zoom|size|opacity|contrast|offer|invitation)\b", re.I)
# "By 20 percent" is no level, and "play it 2 times" no speed
_BY_SO_MUCH = re.compile(r"\bby\s+(?:\d|[a-z]+(?:ty|teen|ten|five)\b|half\b)", re.I)
_SO_OFTEN = re.compile(r"(?<!at )(?<!to )(?<![.\d])\b(?:\d|one|two|three)\s+times\b(?!\s+(?:the\s+)?(?:speed|normal|faster|as|quicker))", re.I)
_TWO_THINGS = re.compile(r"\b(?:and|then)\b(?!\s+(?:a\s+half|play\s+it|make\s+it))", re.I)
_QUESTION = re.compile(r"^\W*(?:what|who|whose|why|how|which|is|are|was|were|does|do|did|has|have|should)\b|\b(?:how\s+(?:to|do|does|can|would|you)|(?:through|with|by|in|on)\s+(?:what|which)|know\s+(?:how|if|what))\b|^\W*in\s+\w+\s+mode\s+(?:is|does)\b", re.I)


_NO_ACT = re.compile(r"\b(?:would|'d)\s+like\b|\bthe\s+text\b(?!\s+(?:to|from))", re.I)  # "I would like it to be quiet"
# An address that they give, for a field: "use sam.example.com for the website", "my linkedin is ...". Not one to open.
_GIVES_IT = re.compile(r"^\W*(?:my|the|our)\b.*\bis\b|\b(?:use|put|write|enter|type|add)\b.*\b(?:for|as|in|under)\b", re.I)


def may_reword(text: str) -> bool:
    """Short, one thing, and nothing that is certainly another kind of request: then the model is asked."""
    said = " ".join(text.split())
    return (
        0 < len(said.split()) <= MAX_WORDS
        and len(said) <= 160
        and '"' not in said
        and "\n" not in text.strip()
        and not (_ACTS.search(_NO_ACT.sub("", said)) or _NOT_THE_PAGE.search(said) or _TWO_THINGS.search(said) or _QUESTION.search(said))
    )


def read_by_a_rule(text: str, lists: bool = True, lookups: bool = True) -> bool:
    """The code steps of the brain, or its own small questions, take it from here. `lookups=False`: "search for X" alone is none."""
    from .about_page import page_about
    from .brain.answers import is_chat, wants_lookup
    from .brain.exam import exam_request
    from .brain.page_asks import asked as of_this_page
    from .brain.pages import asks_for_their_channel, named_channel
    from .brain.prompt import page_is_here, scrolls_to_find, words_on_page, working_on_screen
    from .brain.sources import wants_several
    from .brain.unwatched import without_the_wish
    from .brain.video_asks import video_ask
    from .brain.videos import asks_for_a_video, hunt_for, pick_for, wants_some_video, whose_video
    from .doc_orders import list_restated
    from .product_asks import list_ask, product_ask
    from .report_asks import report_ask
    from .research_asks import asks

    text = without_the_wish(text) or text
    looked_up = lookups and wants_lookup(text) and (lists or not list_restated(text))  # "Look up the ... and put them in Word" is a list
    hunt = hunt_for(text)
    return bool(
        hunt is not None and (hunt.name or hunt.here or page_is_here(text))
        or pick_for(text) or video_ask(text) or asks_for_their_channel(text) or named_channel(text)
        or asks_for_a_video(text) or wants_some_video(text) or whose_video(text)
        or exam_request(text) or working_on_screen(text) or is_chat(text) or looked_up
        or scrolls_to_find(text) or words_on_page(text) or wants_several(text) or asks(text) is not None
        or of_this_page(text) is not None or page_about(text) or product_ask(text) is not None or lists and list_ask(text) is not None or report_ask(text) is not None
    )  # fmt: skip


def checked(text: str, said: str) -> str:
    """What the model wrote, when it is a command of the list that `text` bears out; else ""."""
    line = next((x for x in said.strip().splitlines() if x.strip()), "").strip(" \"'`.-=").replace("\u2019", "'")
    line = re.sub(r"\s*\([^)]*\)$|(?<=\d)\s*percent$", "", line)  # with what was in the brackets
    if not line or line.lower() == "none":
        return ""
    heard = _words(text)
    low = line.lower()
    # 22 December: "hit up the third video" came back as "next video", "hit Google for ..." as a YouTube search,
    # "replay the last 10 seconds" as "restart the video".
    if (m := _NTH_VIDEO.search(text)) and m[1].lower() not in low:
        return f"play the {m[1].lower()} video on this page" if "video" in low else ""
    if "google" in text.lower() and "tube" not in text.lower() and (m := re.fullmatch(r"search YouTube for (.+)", line, re.I)):
        line, low = f"search YouTube for {m[1]}", low
        return "" if checked(re.sub(r"\bgoogle\b", "youtube", text, flags=re.I), line) != line else f"search Google for {m[1]}"
    said_so = text.replace("\u2019", "'")
    if _NOT_SO.search(said_so) and (low not in _TURNS_OFF or re.search(r"\b(?:off|hide|remove|exit|leave|close)\b", said_so, re.I)):
        return ""
    if not low.startswith("skip to the part") and _LATER.search(said_so) or low.startswith("volume") and _NOT_THE_SOUND.search(said_so):
        return ""
    if re.match(r"volume \d", low) and _BY_SO_MUCH.search(said_so) or low.startswith("play it at") and _SO_OFTEN.search(said_so):
        return ""
    # "The page before this one": no number (23 December: the prompt's own example did not pass)
    counted = _words(re.sub(r"\b(this|that|the|next|last|previous|other|another|new|right|left|which)\s+one\b", r"\1", text, flags=re.I))
    if any(w.isdigit() and w not in _words(line) for w in counted):
        return ""
    for word, needs in _HAS_TO_SAY.items():
        if re.search(rf"\b{word}\b", low) and not re.search(needs, text, re.I):
            return ""
    if fixed := next((f for f in FIXED if f.lower() == low), ""):
        return fixed
    for rx, slot in _OPEN:
        if (m := rx.fullmatch(line)) is None:
            continue
        own = [w for w in _words(m["s"]) if w not in _LOOSE]
        if slot == "none":
            return line
        if not own or "<" in line:
            return ""
        if slot == "time":
            near = {w.rstrip("s") for w in heard}
            good = all(w.rstrip("s") in near or _UNITS.fullmatch(w) and any(x.isdigit() for x in own) for w in own) and any(w.isdigit() for w in own)
        elif slot == "words":
            stems = {w[:4] for w in heard}
            good = all(w[:4] in stems for w in own)
        elif slot == "number":
            good = own[0] in heard
        else:
            joined = "".join(heard)
            good = "".join(own) in joined and not _GIVES_IT.search(text)
        return line if good else ""
    return ""


async def reword(provider, text: str) -> str:
    """The known command that `text` means, or ""."""
    said = ""
    prompt = PROMPT.format(task=" ".join(text.split()), fixed="\n".join(f"{c} ({how})" if how else c for c, how in KNOWN.items()))
    try:
        async with asyncio.timeout(TIMEOUT_S):
            async for chunk in provider.stream([Message("user", prompt)], max_tokens=40):
                said += chunk
    except Exception:
        return ""
    return checked(text, said)
