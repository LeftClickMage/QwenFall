""" "Find a MrBeast video that was posted at least one year ago".

Left to plan it, a 4B searched for the name and clicked the first video it saw
(19 December). So the way there is fixed: the creator's Videos page, then down
it until one fits. The model only says which page is open and reads the list
aloud; ages are compared here, because it cannot: asked for "at least one year
ago" it said none with "1 year ago" in front of it, and it read 33 of 33 right.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from io import BytesIO
from urllib.parse import quote_plus

from PIL import Image, ImageChops, ImageStat

from ..types import Frame
from ..wordings import by_name, casual, named_video, not_playing, their_video, trimmed, wants_play, without_reasons
from .look import _ask
from .views import Views, views_for

LIST_TIMEOUT_S = 20.0

# One question for both: 24 of 24 right on pages of nine channels (19 December), and no slower than the list alone.
# Asked for each video by itself it took twice as long and made more mistakes.
FITS_PROMPT = (
    'This page lists videos. Under each title is small grey text with its views and its age, such as "3w ago". '
    "Write one line for every video, from left to right and top to bottom: its title | its age | yes or no: going by "
    "its picture and its title, is it a {topic} video? Leave out ads (a box that says Sponsored or Ad) and Shorts (tall pictures under the word Shorts). Nothing else."
)
SPLIT_PROMPT = (
    'Someone asks for a YouTube video with the words "{name}". Split these words into the name of the YouTube channel '
    "or person, and the topic. Many channels have names of several words, such as Linus Tech Tips. Reply as: name | "
    "topic. Write none for a part that is not there."
)
HUNT_PROMPT = (
    'The user said: "{task}"\nThey spoke, so some words may be misheard. They want a YouTube video. Reply on one line as: '
    "channel | topic | which. channel: the YouTuber they name, or none. topic: what the video has to be about, or none. "
    "which: newest, oldest, most viewed or any. Use the words of the user."
)
TITLE_PROMPT = (
    "What is the title of the video that is open, as written below the large player? Reply with only the title."
)
KIND_PROMPT = (
    "Which page is this? Reply with one word. missing: it says that the page is not available. loading: grey boxes "
    "where the videos will be. videos: videos with their titles. channels: a list of channels. other: anything else."
)
LIST_PROMPT = (
    'This page lists videos. Under each title is small grey text with its views and its age, such as "3w ago" or '
    '"3 weeks ago". Write one line for every video, from left to right and top to bottom: its title | its age. '
    "Leave out ads (a box that says Sponsored or Ad) and Shorts (tall pictures in a row under the word Shorts). Nothing else."
)  # 20 December: an ad at the top of the results was read as a video, and opened; then a Short
HANDLE_PROMPT = (
    "This page lists YouTube channels. Under each channel name is its address, which starts with @. Reply with only "
    "the address of the first channel called {name}, such as @example."
)
CREATOR_PROMPT = (
    'Is "{name}" the name of a YouTube channel or of a person who makes videos, and not a topic? Reply yes or no.'
)
PLACE_PROMPT = 'Is "{name}" a place, such as a country, a city or a planet, and not a channel, a company or a person? Reply yes or no.'

DAYS = {"s": 1 / 86400, "mi": 1 / 1440, "h": 1 / 24, "d": 1.0, "w": 7.0, "mo": 365 / 12, "y": 365.0}
_LABEL = re.compile(
    r"(\d+)\s*(seconds?|secs?|s|minutes?|mins?|m|hours?|hrs?|h|days?|d|weeks?|wks?|w|months?|mos?|years?|yrs?|y)\s+ago\b",
    re.I,
)
_WORDS = "a an one two three four five six seven eight nine ten eleven twelve".split()
_NUMBER = {w: max(1, i - 1) for i, w in enumerate(_WORDS)}
_OLDEST = r"at\s*least|(?:a )?minimum(?: of)?|(?:from )?more than|over|older than|longer than|before"
_NEWEST = r"less than|under|newer than|younger than|at most|(?:from )?within|since|no (?:more|older) than|not older than"
# "Three months ago or later": no older than that. On 22 December it was read as exactly three months.
_OR_NEWER = r"(?:later|newer|sooner|younger|less|(?:more )?recent(?:ly)?|more recently|after)"
_AGE = re.compile(
    rf"(?:\b(?P<how>{_OLDEST}|{_NEWEST})\s+)?(?:(?P<last>(?:in |within |from |during )*the (?:last|past)|(?:from|in|within|during) (?:last|the past|this))\s+)?"
    rf"(?:\b(?P<n>\d{{1,3}}|{'|'.join(_WORDS)})\s+)?(?:or more )?\b(?P<unit>day|week|month|year)s?\b"
    rf"(?P<tail>\s+(?:(?:ago |old |back )?or {_OR_NEWER}(?: ago| old)?|or (?:more|older|longer)(?: ago| old)?|ago(?: or (?:more|older|earlier|before|longer))?|old(?:er)?(?: or (?:more|older))?|back))?",
    re.I,
)


def _unit(word: str) -> float:
    word = word.lower()
    return DAYS["mo" if word.startswith("mo") else "mi" if word.startswith("m") else word[0]]


@dataclass(frozen=True)
class Age:
    days: float
    how: str  # "min": that old or older; "max": no older; "is": that old; "new", "first", "top": the newest, oldest, most viewed

    def fits(self, label: str) -> bool:
        """`label` as YouTube writes it, rounded down: "1y ago", "11 months ago"."""
        m = _LABEL.search(label)
        if m is None:
            return False
        if self.how in ("new", "first", "top", "any"):
            # The first on a page in that order; old enough too, when that was asked (`Brain._next_screen`, far down).
            return self.how != "first" or int(m[1]) * _unit(m[2]) >= self.days - 0.01
        unit = _unit(m[2])
        low, e = int(m[1]) * unit, 0.01
        if self.how == "min":
            return low >= self.days - e
        if self.how == "max":
            return low <= self.days + e
        return low - e <= self.days < low + unit - e


def days_old(label: str) -> float:
    m = _LABEL.search(label)
    return int(m[1]) * _unit(m[2]) if m else 0.0


def _age(task: str) -> tuple[Age, re.Match] | None:
    for m in _AGE.finditer(task):
        how, tail = (m["how"] or "").lower(), (m["tail"] or "").lower()
        if not (m["last"] or m["n"] and (how or tail)):
            continue  # "7 days stranded": a title, not an age
        n = int(m["n"]) if (m["n"] or "").isdigit() else _NUMBER.get((m["n"] or "one").lower(), 1)
        if re.search(rf"\bor {_OR_NEWER}\b", tail):
            return Age(n * _unit(m["unit"]), "max"), m
        oldest = re.fullmatch(_OLDEST, how, re.I) or re.search(r"\bor\b|older", tail)
        kind = "min" if oldest else "max" if how or m["last"] else "is"
        return Age(n * _unit(m["unit"]), kind), m
    return None


_VERB = (
    r"(?:find|show|get|play|watch|put on|pull up|bring up|look up|look for|looking for|search for|open|want|see|give|start|launch|run|stream|load|load up|fire up|throw on)"
)
_STARTS = re.compile(r"\b(?:play|watch|put on)\b(?!list|ing)|^\W*(?:start|launch|run|stream|load(?: up)?|fire up|throw on|open(?: up)?)\b(?=.{0,60}\bvideo)(?!.*\b(?:find|look|show|scroll)\b)", re.I)
_NOT_OPENED = re.compile(r"\b(?:don'?t|do not|no need to|without) (?:open|play|start)", re.I)
_SMALL = r"(?:(?:a|an|the|some|any|one|of|another|random|old|older)\s+)*"
_NAMED_VIDEO = re.compile(
    rf".*\b{_VERB}\s+(?:(?:up|me|to see|to watch)\s+)*{_SMALL}(?P<name>\S.*?)\s+(?:youtube\s+)?(?:videos?|vids?)\b",
    re.I | re.S,
)
_VIDEO_BY = re.compile(
    r".*\b(?:videos?|vids?)\s+(?:by|from|of)\s+(?P<name>\S.*?)"
    r"(?:\s+(?:on youtube|that|which|posted|uploaded|published|made|released|from|he|she|they|was|were|is|and|to)\b.*)?[\s,.?!]*$",
    re.I | re.S,
)
_THEN_BY = re.compile(r"\s*(?:by|from|of)\s+(?P<name>\S.*?)(?=\s+(?:and|on|then|to)\b|[,?!]|\.(?:\s|$)|$)", re.I)
_LOOKED_UP = re.compile(
    r"\b(?:look up|search(?: up| for)?|go to|pull up)\s+(?!(?:his|her|their|the|this|that|you ?tube)\b)(?P<name>[^,.;]+?(?:\.\s[^,.;]+?)?)(?:'s (?:channel|page))?"
    r"(?=[,;]|\.?\s+(?:and|then|on)\b|\.\s)",
    re.I,
)
_NEW = re.compile(
    r"\b(?:(?:most recent|latest|newest|last)\b(?!\s+(?:night|time|one|(?:mon|tues|wednes|thurs|fri|satur|sun)day|weekend|spring|summer|autumn|fall|winter|christmas|january|february|march|april|may|june|july|august|september|october|november|december)\b)"
    # "Giovanni's new video", "the new MrBeast video"; not "a new tab", "New York"
    r"|new\b(?=\s+(?:youtube\s+)?(?:videos?|vids?)\b)"
    r"|(?<=\bthe )new\b(?!\s+(?:tab|window|page|note|york|jersey|zealand|orleans|england|year|years)\b)(?=(?:\s+[^\s,.;]+){1,4}\s+(?:videos?|vids?)\b))",
    re.I,
)
_FIRST = re.compile(
    r"\b(?:(?:very\s+)?first(?:[\s-]+ever)?|oldest|earliest)\b(?!\s+(?:\d+|two|three|four|five|few|couple|one|result|thing|minutes?|seconds?|hours?|half|part|bit)\b)"
    r"(?=(?:\s+[^\s,.;]+){0,5}\s+(?:videos?|vids?)\b)",
    re.I,
)
_TOP = re.compile(r"\bmost[\s-]+(?:popular|viewed|watched|famous)\b", re.I)
# "Press on the first video that pops up": the first in a list, not the first ever made.
_FIRST_IN_A_LIST = re.compile(
    r"\b(?:on|in|of|from)\s+(?:this|the|my|that)\s+(?:\w+\s+)?(?:page|screen|list|playlist|results?|feed|search|homepage)\b"
    r"|\b(?:that|which)\s+(?:pops?|comes?|shows?|appears?|you)\b|\b(?:you (?:see|find)|results?|click|press|tap|select)\b",
    re.I,
)
ORDERS = {"first": "Oldest", "top": "Popular"}  # the buttons above the videos of a creator
# "... video about Minecraft", "video of him playing Minecraft"
_ABOUT = re.compile(
    r"\b(?P<video>videos?|vids?),?\s+(?:(?:the|that) one )?(?:about|on|featuring|with|where (?:he|she|they)(?:'s|'re| is| are)? (?:plays?|playing)"
    r"|(?:of (?:him|her|them) )?playing)\s+(?!(?:(?:the )?you ?tube|his|her|their|my|your|this|that|it|him|them)\b"
    r"|(?:the )?(?:screen|page|channel|home ?page|internet|web|tv|computer|browser|orion|safari|chrome|zen|left|right)\b)"
    r"(?P<topic>\S.*?)(?=\s+(?:and|then|on|in|by|from|that|which|posted|for me|please)\b|[.,;?!]|\s*$)",
    re.I,
)
_NO_TOPIC_OF_A_CHANNEL = re.compile(
    r"(?:(?:the|a|an|very|best|good|newest|new|latest|last|first|oldest|whole|full|entire|long|short|other|next|main|actual|own|you ?tube|channel|real|one|of|most|recently|recent|viewed|watched|popular|videos?|vids?|he|she|they|did|made|has|uploaded|posted|none|any|\d+)\s*)+",
    re.I,
)
_SOMEONE = re.compile(
    r"(?:him|his|her|hers|them|their|theirs|it|its|this|that|these|those|me|my|mine|(?:this|that|the) (?:guy|person|channel|creator)(?:'s)?)",
    re.I,
)
_NOT_YOUTUBE = re.compile(
    r"\b(?:tik ?tok|instagram|twitch|vimeo|facebook|reddit|netflix|photos?|finder|folder|files?|messages|downloads|desktop|"
    r"i (?:took|recorded|filmed|made|sent|saved)|we (?:took|recorded|filmed|made))\b",
    re.I,
)


@dataclass
class Hunt:
    name: str  # the creator or the topic; "" for the page that is open
    age: Age
    plays: bool  # the user wants it played, not only found
    someones: bool = False  # "Mr Who's the Boss's", "by Ryan Trahan": a person or channel, whatever the model says
    stage: str = "start"  # start, page, channels, list, over
    sorted: bool = False  # newest first, as a creator's Videos page is
    known: bool = False  # surely a person or channel: any address the search gives counts
    looks: int = 0  # at a page that was not ready
    before: Frame | None = None  # the screen before the page was opened
    missing: bool = False  # the page said that it is not available, once
    searched: bool = False
    nearly: bool = False  # the only one that fits was in the last row, which may be cut off
    titles: tuple | None = None  # on the screen before; None: not read yet
    oldest: str = ""
    nth: int = 0  # "the first video on this page"
    topic: str = ""  # "Skeppy's latest Minecraft video": the video has to look like one
    handle: str = ""  # whose Videos page it opened
    ordered: bool = False  # the button of `order` was pressed
    inside: bool = False  # the channel was searched for the topic
    searched_at: int = 0  # ... after this many screens
    covered: str = ""  # ... and back to this age, every video was already looked at on the Videos page
    found: list = field(default_factory=list)  # (title, age, screen) there: the best match comes first, not the newest
    target: str = ""  # the newest of those
    wrong: int = 0  # another video than the one it clicked was open
    left: list = field(default_factory=list)  # titles whose click opened no video (an ad's page)
    here: bool = False  # "his newest video", with nobody named: of the channel that is open, or of the open video's
    views: Views | None = None  # how many it is to have; the page says so under each title (brain/views.py)
    by_page: bool = False  # the page's own text gave the titles and ages of the screen before
    seen_views: str = ""  # those of the one that was clicked, as the page writes them
    channel: bool = False  # "a MrBeast video": one of their channel's, not the first that a search has (`whose_video`)
    several: bool = False  # "show me MrBeast's videos": their page is what was asked for
    search: str = ""  # "... about squid game": what their channel is searched for
    by: str = ""  # their channel was not found: of the results, one that they made

    @property
    def order(self) -> str:
        """The button to press on the Videos page first; "" when the newest first is right."""
        return ORDERS.get(self.age.how, "")


def _clean_topic(topic: str) -> str:
    """ "the nothing product" -> "nothing product"; "" for "latest", "full", "him"."""
    topic = re.sub(
        r"^(?:(?:the|an?|any|some|his|her|their|one of (?:the|his|her|their))\s+)+(?=\S)",
        "",
        " ".join(topic.strip(" .,\"'").split()),
        flags=re.I,
    )
    if (
        _NO_TOPIC_OF_A_CHANNEL.fullmatch(topic)
        or _SOMEONE.fullmatch(topic)
        or len(topic) > 60
        or len(topic.split()) > 8
    ):
        return ""
    return topic


def _looked_up(task: str) -> re.Match | None:
    """Who is looked up; not "pull up a video on this channel"."""
    m = _LOOKED_UP.search(task)
    return None if m is None or re.match(r"(?:an?|the|any|some|one)\s+(?:\w+\s+)?(?:video|vid|clip|one)\b", m["name"], re.I) else m


_UMS = re.compile(r"\b(?:um+|uh+|uhm|er|erm)\b[\s,.]*|[\s,]+(?:please|thanks|thank you|for me)(?=[\s.,!?]*$)", re.I)
_BROWSER = (
    r"(?:(?i:google chrome|microsoft edge|zen browser|chrome|safari|firefox|zen|helium|orion|vivaldi|my browser|the browser)|Arc|Brave|Edge|Opera|Dia)"
)
_WHERE = re.compile(rf"\s+(?i:on|in|using|with)\s+{_BROWSER}(?=[\s.,!?]*(?:$|\b(?i:and|then)\b))")
_CHANNEL_CALLED = re.compile(r"\b(?i:(?:the|a)\s+(?:youtube\s+)?channel(?:\s+(?:called|named))?)\s+(?=@?[A-Z])(?!I\b)@?")


_LOOKUP = re.compile(r"\blook-?up(?=\s+(?!and\b|or\b|to\b|table)\S)", re.I)
_LOOK_IT_UP = re.compile(r"\blook\s+(?P<what>(?:an?|the|one|some|\S+'s|his|her|their)\s[^,.;?!]*?\b(?:videos?|vids?)\b[^,.;?!]*?)\s+up\b", re.I)
_PULLS_UP = re.compile(r"\b(?:look|pull|bring)\s+up\b(?!.*\b(?:find|show|list|see if|videos|vids)\b)", re.I | re.S)


def _look_up(task: str) -> str:
    """ "Look up a video by MrBeast" for "lookup a video by MrBeast" and "look a video by MrBeast up"."""
    return _LOOK_IT_UP.sub(r"look up \g<what>", _LOOKUP.sub("look up", task))


def hunt_for(task: str) -> Hunt | None:
    """What to look for, when the request is for a video of some age; else None."""
    task = _look_up(task)
    hunt = _which_hunt(task)
    # The owner, 28 December: a video that is looked up is pulled up, not only found on its page. "A video by MrBeast" is so already.
    if hunt is not None and not hunt.plays and (hunt.name or hunt.here) and _PULLS_UP.search(task) and not _NOT_OPENED.search(task) and only_plays(task):
        hunt.plays = True
    return hunt


def _which_hunt(task: str) -> Hunt | None:
    # Not part of a name: "from Marques Brownlee please", "of MrBeast on Zen", "of the channel Tom Scott".
    task = _CHANNEL_CALLED.sub("", _WHERE.sub("", _UMS.sub("", _UMS.sub("", " ".join(task.split())))))
    task = by_name(task)
    if not _looked_up(task) and (plain := their_video(task)):
        hunt = _hunt_for(plain)
        if hunt is not None and not hunt.name:
            if someone := _someone_named(task):
                hunt.name, hunt.someones = someone, True
            else:
                hunt.here = True
            return hunt
    return _hunt_for(task)


_NAMED_PERSON = re.compile(
    r"\b(?i:by|from|do you know|you know|(?:called|named)|i (?:really )?(?:love|like)|(?:big )?fan of)\s+(?i:the\s+(?:you\s?tuber|creator|streamer|channel)\s+)?(?P<by>(?:(?i:mr|mrs|ms|dr)\.?\s*)?[A-Z][\w&-]*(?:\s+(?!I\b)[A-Z\d][\w&-]*){0,3})(?!')"
    r"|\b(?P<own>(?:(?i:mr|mrs|ms|dr)\.?\s+)?[A-Z][\w&-]*(?:\s+[A-Z\d][\w&-]*){0,3})(?:'s|(?<=s)')\s+(?i:you\s?tube\s+)?(?i:channel|page|videos?|vids?)\b"
)


def _someone_named(task: str) -> str:
    """Whoever is named in a request about "his" videos: then it is not the channel on the screen that is meant."""
    for m in _NAMED_PERSON.finditer(task.replace("\u2019", "'")):
        name = " ".join((m["by"] or m["own"]).split())
        if not re.fullmatch(rf"(?i:you ?tube(?:rs?)?|creators?|streamers?|uploaders?|channels?|guy|man|woman|person|dude|this|that|the|his|her|their|my|here|there|now|today|yesterday|last .*)|{_BROWSER}", name):
            return name
    return ""


def _hunt_for(task: str) -> Hunt | None:
    task = named_video(" ".join(task.replace("\u2019", "'").split()))
    # Speech: "pull up Mr. Beast? New video."
    task = re.sub(
        r"[.,?!]+\s+(?=(?:most recent|latest|newest|new|first|oldest)\s+(?:videos?|vids?)\b)", " ", task, flags=re.I
    )
    if len(task) > 300 or _NOT_YOUTUBE.search(task) or not re.search(r"\b(?:videos?|vids?)\b", task, re.I):
        return None
    task = re.sub(
        r"\s+on you ?tube(?=\s+(?:by|from|of|about)\b)", "", task, flags=re.I
    )  # "the latest video on YouTube by MrBeast"
    found = _age(task)
    if found is not None:
        age, m = found
        before, after = task[: m.start()], task[m.end() :]
    elif m := _NEW.search(
        task
    ):  # "Find the most recent Mr. Beast video": the first of a search was clicked (19 December)
        age, before, after = Age(0, "new"), f"{task[: m.start()]} {task[m.end() :]}", ""
    elif (m := _TOP.search(task) or _FIRST.search(task)) and not _FIRST_IN_A_LIST.search(task):
        # "Find me Mr. Who's the Boss first video" ran out of turns (19 December).
        age, before, after = Age(0, "top" if m.re is _TOP else "first"), f"{task[: m.start()]} {task[m.end() :]}", ""
    else:
        return None
    name, someones, topic, his = "", False, "", False
    if m := _ABOUT.search(before):
        topic, before = m["topic"], f"{before[: m.end('video')]} {before[m.end() :]}"
    elif m := re.match(
        r"\s*(?:about|on)\s+(?!(?:(?:the )?you ?tube|his|her|their|my|this)\b)(?P<topic>\S.*?)(?=\s+(?:and|then|on|by|from)\b|[.,;?!]|\s*$)",
        after,
        re.I,
    ):
        topic, after = m["topic"], after[m.end() :]
    for hit in (_VIDEO_BY.match(before), _NAMED_VIDEO.match(before), _THEN_BY.match(after)):
        if hit is None:
            continue
        said = re.sub(r"^(?:youtube(?:'s)?|channel)\s+|\s+on youtube$", "", hit["name"], flags=re.I)
        said = re.sub(
            r"^\s*(?:that|this)\s+(?!(?:guy|person|channel|creator|one)\b)(?=\S)", "", said, flags=re.I
        )  # "that newest Linus Tech Tips video"
        # "Skeppy's latest Minecraft video" was looked up as the channel "SkeppysMinecraft" (19 December).
        # "Mr Who's the Boss" is all name.
        if m := re.fullmatch(
            r"(?P<who>.+(?:'s|s'))\s+(?!the\b)(?P<topic>\S.*)|(?P<his>his|her|their)\s+(?P<of>\S.*)", said.strip(), re.I
        ):
            said, topic, his = m["who"] or m["his"], topic or m["topic"] or m["of"], bool(m["his"])
        elif m := re.fullmatch(
            r"(?P<who>\S.*?)\s+(?:playing|about|where (?:he|she|they) plays?)\s+(?P<topic>\S.*)", said.strip(), re.I
        ):
            said, topic = m["who"], topic or m["topic"]  # "of Dream playing Minecraft", "by MrBeast about squid game"
        said = re.sub(r"(?<=\S)(?:\s+(?:the|a|an))+$", "", said.strip())  # "Mr. Beast the most popular video" (26 December)
        owned = re.search(r"(?:'s|s')$", said.strip(' ,"')) is not None
        said = re.sub(r"(?:'s|s')$", lambda s: "" if s[0] == "'s" else "s", said.strip(" ,\"'"))
        if (
            said
            and not re.fullmatch(_SMALL, said + " ", re.I)
            and not re.search(r"[,;:?]|\b(?:and|then)\b", said, re.I)
        ):
            name = said
            someones = owned or hit.re is not _NAMED_VIDEO and not re.search(r"\b(?:videos?|vids?)\s+of\b", task, re.I)
            if not topic and hit.re is not _NAMED_VIDEO and (m := _NAMED_VIDEO.match(before)):
                topic = m["name"]  # "the latest Minecraft video by Skeppy"
            break
    theirs = his or _SOMEONE.fullmatch(name) is not None
    topic = _clean_topic(topic)
    if theirs or name.lower() in ("youtube", "you tube"):
        name = ""
    # "Look up Skeppy and play the first video" is the first result; "... his first video" is not.
    if (
        not name and (theirs or age.how not in ORDERS) and (hit := _looked_up(before))
    ):  # "look up MrBeast, go to his channel and find a video ..."
        name = hit["name"].strip()
    if len(name) > 40 or len(name.split()) > 5:
        return None
    return Hunt(
        name,
        age,
        bool(_STARTS.search(re.sub(_ABOUT, "", task))) and not _NOT_OPENED.search(task),
        someones,
        topic=topic,
    )


_ASKS = r"(?:(?:can|could|would|will) you |please |now |just |go ahead and |uh |um |i want (?:you )?to |i'?d like (?:you )?to )*"
_NTH = {"first": 1, "1st": 1, "top": 1, "second": 2, "2nd": 2, "third": 3, "3rd": 3, "fourth": 4, "4th": 4, "fifth": 5, "5th": 5, "sixth": 6, "6th": 6}
_PICKS_NTH = re.compile(
    rf"{_ASKS}(?:start (?:playing )?|begin )?(?:play(?:ing)?|watch|open|click(?: on)?|press(?: on)?|tap(?: on)?|select|pick|choose|put on|start|launch|show|run|get|pull up|bring up) "
    rf"(?:me )?(?:the|that) (?:very )?(?P<nth>{'|'.join(_NTH)}) (?:youtube )?(?:video|vid|clip|one|result|thumbnail)(?: (?:here|there|(?:on|in|of) (?:this|the|my) (?:youtube )?(?:page|screen|list|feed|results?|homepage|home page)|on (?:youtube|here)"
    r"|(?:that|which) (?:pops|comes|shows) up|(?:that )?(?:you|i) (?:can )?see))?(?: and (?:then )?(?:play|watch|start) it)?",
    re.I,
)
_ON_YOUTUBE = r"(?: (?:on|from|in) (?:the )?you ?tube(?:\.com)?)"
_PICKS_SOME = re.compile(
    rf"{_ASKS}(?:(?:open|go (?:on|to|on to)|pull up)(?: up)? you ?tube(?:\.com)?[\s,.]+(?:and then |and |then )?{_ASKS})?"
    r"(?P<verb>play|find|watch|put on|show|get|pull up|look for|search for|look up)(?: me| us)?(?: up)? "
    rf"(?:(?:an?|some|any|one of|another) (?P<some>.+? )?(?:videos?|vids?)(?P<about> (?:about|of|on|with|by|from|where|for) (?!you ?tube).+?)??|(?:the )?(?P<title>.+?)(?: videos?)?(?={_ON_YOUTUBE}))"
    rf"(?P<yt>{_ON_YOUTUBE})?(?P<watch> (?:for me )?to watch)?(?P<yt2>{_ON_YOUTUBE})?(?:,? (?:and|then|and then) (?:play|watch|start|open|put on) (?:it|one|that))?(?: for me)?",
    re.I,
)
# More to do than to play it. "... and how it was created" is the topic (19 December).
_MORE_STEPS = (
    r"\b(?:and|then)\s+(?:(?:then|also|please|just)\s+)*(?:tell|summari[sz]e|like|comment|subscribe|skip|jump|go|pause|stop|turn|make|scroll|write|send|copy|put"
    r"|take|download|share|save|open|click|press|type|read|explain|give|show|find|look|search|play|watch|add|set|mute|close|quit|let)\b"
)
_NOT_A_VIDEO = re.compile(
    rf"^(?:my|this|that|these|those|his|her|their|it|them)\b|\b(?:songs?|music|playlist|album|channel|next|previous|same|again|how many|subscribe)\b|{_MORE_STEPS}",
    re.I,
)
_PLAYS = re.compile(r"\b(?:play(?:ing)?|watch|put on)\b", re.I)
_VIDEO_WORDS = re.compile(r"\b(?:videos?|vids?|you ?tube|clips?)\b", re.I)
_NO_TOPIC = set(
    "a an the some any one of me us for to on in up it this that is there video videos vid vids clip clips youtube play playing watch put find show open start can could you would will"
    " please i want need like see go get pull look search from about with and then now just uh um by or my your new good first second next last hey okay ok so com another something".split()
)
SEARCH_PROMPT = (
    "The user said: \"{task}\"\nWhich words should be typed into YouTube's search box to find that video? Use the user's own words, without "
    '"play", "video" and "YouTube". Reply with only the search words.'
)


def pick_for(task: str) -> Hunt | None:
    """ "Play the first video on this page", "find me a funny video to watch on
    YouTube": after the right click the 4B clicked on for 25 s (19 December)."""
    said = " ".join(_look_up(task.replace("\u2019", "'")).split()).strip(" .,!?")
    said = re.sub(r"\b(?:uh|um)[\s,]+|[\s,]+please$", "", said, flags=re.I)
    if len(said) > 160 or _NOT_YOUTUBE.search(said):
        return None
    if found := views_for(said):
        return Hunt(found[1], Age(0, "any"), True, views=found[0])
    if re.fullmatch(r"(?:play|watch|open|click(?: on)?|press(?: on)?|tap(?: on)?|select) the (?:video|one) (?:at|on) the (?:very )?top(?: of (?:the|this) (?:page|list|screen))?", trimmed(said), re.I):
        return Hunt("", Age(0, "any"), True, nth=1)
    if m := _PICKS_NTH.fullmatch(said) or _PICKS_NTH.fullmatch(trimmed(said)):
        return Hunt("", Age(0, "any"), True, nth=_NTH[m["nth"].lower()])
    m = _PICKS_SOME.fullmatch(said)
    if m is None:
        return None
    plays = (
        re.match(r"play|watch|put on", m["verb"], re.I)
        or m["watch"]
        or re.search(r"\b(?:play|watch|start|open|put on) (?:it|one|that)$", said, re.I)
    )
    name = " ".join(((m["title"] or "") + " " + (m["some"] or "") + (m["about"] or "")).split())
    name = re.sub(r"^(?:you ?tube )?(?:(?:about|of|on|with|by|from|for) )?", "", name, flags=re.I)
    if not plays or not name or len(name) > 60 or len(name.split()) > 10 or _NOT_A_VIDEO.search(name):
        return None
    return Hunt(name, Age(0, "any"), True)


# 26 December: "a Mr. Beast video that I haven't watched yet" searched those words and played "Inside the Mind of MrBeast".
# The owner: "a MrBeast video" is one by them; one about them is asked for with "about".
_LEAD = re.compile(
    rf"(?:{_ASKS}(?:open|go (?:on to|on|to)|pull up)(?: up)? you ?tube(?:\.com)?[\s,.]+(?:and then |and |then )?)?{_ASKS}"
    r"(?:(?:search ?(?:on )?you ?tube for|search(?: up| for)?|play(?: ?back)?|watch|put on|find|show|get|give|pull up|bring up|look up|look for|open(?: up)?|start|see"
    r"|stream|run|launch|load(?: up)?|grab|pick(?: out)?|select|choose|locate|retrieve|discover|seek(?: out)?|identify|display|queue(?: up)?|cue(?: up)?|throw on|pop on|turn on|fire up|track down|listen to|blast"
    r"|browse(?: for)?|scan for|hunt down|check out|fetch|hit(?= me with)|hook(?= me up with)|set(?= me up with)|(?:i )?need|(?:i )?want(?: to (?:watch|see))?|i(?: am|'m) in the mood for|i feel like(?: watching)?)"
    r"(?: me| us)?(?: up)?(?: with)? |(?=(?:a|an|one of) ))(?P<what>.+)",  # "a Ryan Trahan video please"
    re.I,
)
_ONE = r"(?:a|an|one|some|any|another)"
_THEIRS = re.compile(  # "one of MrBeast's videos", "MrBeast's Minecraft video"
    r"(?:(?P<of>(?:one|some|any) of )|(?!(?:a|an|some|any|the|one|another) ))(?P<x>\S.*?)(?<=\w)(?:'s|(?<=s)')"
    r"(?: (?P<topic>(?!the\b)\S.*?))? (?P<v>videos?|vids?)(?P<tail> (?:about|on) .+)?",
    re.I,
)
_BY = re.compile(
    rf"(?:(?:{_ONE}|(?:one|some|any) of (?:the|his|her|their)) )?(?:(?:new|random|good|another|different|fresh|fun|funny|cool|great|nice) )?(?P<v>videos?|vids?)(?: (?:made|uploaded|posted))? (?P<prep>by|from|of) (?P<x>.+?)(?P<tail> (?:about|on) .+)?",
    re.I,
)
_KIND_OF = re.compile(rf"(?:(?P<of>(?:one|some|any) of (?:his|her|their|those))|{_ONE}) (?P<x>.+?) (?P<v>videos?|vids?)(?P<tail> (?:about|on|by|from) .+)?", re.I)
_NO_ARTICLE = re.compile(r"(?:(?:new|fresh|random|good|another|some) )?(?P<x>(?:[A-Z]|mr)\S*(?: \S+){0,3}?) (?P<v>videos?|vids?)(?P<tail> (?:about|on|by|from) .+)?")  # "play MrBeast video", "see Mark Rober videos"
_BY_ANOTHER = re.compile(  # "a video about MrBeast by someone else"
    r"[\s,]+(?:but )?(?:(?:made |uploaded )?by (?:some(?:one|body) else|(?:some|an)?other (?:\w+)|a different \w+)|(?:that )?(?:some(?:one|body) else) (?:made|did|uploaded|created)|(?:that (?:is|was) )?not (?:made )?by (?:him|her|them)(?:self|selves)?|that (?:isn't|is not|wasn't) (?:his|hers|theirs|(?:by|from) \w+)|not one of (?:his|hers|theirs))\b.*$"
    r"|(?<=video)(?: made)? by (?:some(?:one|body) else|(?:some|an)?other \w+)(?= about )",
    re.I,
)
_ABOUT_THEM = re.compile(rf"(?:(?:{_ONE}|the) )?(?:[\w-]+ ){{0,2}}?(?P<v>videos?|vids?|documentary) (?:about|on|regarding|discussing|covering) (?P<x>(?!(?:the|a|an|how|what|why|my|this|that|it|him|her|them)\b)\S+(?: \S+){{0,2}})", re.I)
_PRAISE = re.compile(r"^(?:(?:good|random|cool|nice|great|interesting|fun|funny|entertaining|short|long|old|older|recent|different|other|quick|decent|really|very|youtube|you tube|new|fresh)\s+)+(?=\S)")
# Kinds of video, which nobody's channel is called: no question for the model.
_A_KIND = set(
    "funny good cool nice random short long fun interesting great new old youtube tube music cooking food cat cats dog dogs animal nature science history math travel"
    " gaming game workout exercise yoga news sports sport comedy kids kid children educational relaxing satisfying study tutorial review recipe trailer documentary"
    " reaction compilation vlog podcast asmr meditation howto explainer highlights interview lecture lesson speedrun walkthrough unboxing".split()
)
_NO_NAME = re.compile(
    r"\b(?:and|or|then|that|which|where|while|before|after|during|until|as|by|because|since|who(?!')|with|about|on|for|in|to|than|under|over|at|views?|minutes?|seconds?|hours?|ago|today|tonight|yesterday|week|month|year|morning"
    r"|my|your|his|her|their|this|these|those|it|them|him|me|channel|page|screen|list|playlist|subscriptions|history|songs?|music|video|videos)\b",
    re.I,
)
_HERE_ALREADY = re.compile(
    r"\b(?:this|that|the|my|their|his|her) (?:youtube )?(?:page|screen|list|channel|playlist|feed|home ?page|history|subscriptions|results|tab)\b|\bwatch later\b|\bon here\b", re.I
)


def _bare(task: str) -> str:
    """The request without what says where or how: ums, "on YouTube", the browser, "to watch", "and play it"."""
    said = " ".join(task.replace("\u2019", "'").split())
    said = trimmed(_WHERE.sub("", _UMS.sub("", _UMS.sub("", said))))
    said = re.sub(_ON_YOUTUBE + r"\b", "", said, flags=re.I)
    said = re.sub(r"[\s,.]+(?:and |then |and then )(?:play|watch|start|open|put on) (?:it|one|that)$", "", said, flags=re.I)
    return trimmed(re.sub(r"\s+(?:(?:for me )?to watch|for me|please|playing|ready(?: for me)?)$", "", said, flags=re.I))


def _a_name(x: str) -> str:
    """`x` when it can be what a channel is called; else ""."""
    x = re.sub(r"^(?:(?:the )?(?:you ?tuber|creator|channel)(?: (?:called|named))? )", "", x.strip(" .,\"'"), flags=re.I)
    x = re.sub(r"(?:\s+(?:the|a|an))+$", "", x)
    if (
        not x or len(x) > 40 or len(x.split()) > 5 or x.isdigit() or _SOMEONE.fullmatch(x) or _NO_NAME.search(x)
        or re.search(r"[,;:?!]|\b\d+[- ]?(?:k|m|min|hour|second)\b", x, re.I)
        or re.match(r"(?:a|an|some|any|one|of|the(?! (?-i:[A-Z])))\b", x, re.I)
    ):  # fmt: skip
        return ""
    return x


def _worded(task: str) -> list[str]:
    """The ways to read it: as it is, without what it is for ("so I can laugh"), without small talk before it."""
    out: list[str] = []
    for said in without_reasons(" ".join(_look_up(task.replace("\u2019", "'")).split()), whole=True):
        plain = said if re.match(r"like (?:an?|the|this|that|one|his|her|their)\b", said, re.I) else casual(said)  # "like a video": the button
        for one in (_bare(said), _bare(plain)):
            if one and one not in out:
                out.append(one)
    return out


def whose_video(task: str) -> Hunt | None:
    """The first way to read it that is a video of someone (`_whose`)."""
    return next(filter(None, (_whose(said, task) for said in _worded(task))), None)


def _whose(said: str, task: str) -> Hunt | None:
    """A video of someone, of no particular age: "a MrBeast video", "a video by MrBeast", "one of MrBeast's videos".
    `someones`: the words say that it is a person or channel; else that has to be asked (`is_creator`)."""
    if len(said) > 160 or _NOT_YOUTUBE.search(said) or _NOT_OPENED.search(task) or _HERE_ALREADY.search(said):
        return None
    m = _LEAD.fullmatch(said)
    if m is None or _age(said) or _NEW.search(said) or _TOP.search(said) or _FIRST.search(said):
        return None  # those of some age are `hunt_for`'s
    what = m["what"]
    name, topic, sure, several = "", "", False, False
    if m := _BY.fullmatch(what):
        name, tail = _a_name(m["x"]), m["tail"]
        if m["prep"].lower() == "of" and name == name.lower() and not name.startswith("mr"):
            return None  # "a video of cats"
        sure = m["prep"].lower() == "by"  # "from Japan" may be about a place: that is asked
        several = m["v"].lower().endswith("s") and not re.match(r"(?:one|any) of", what, re.I)
    elif m := _THEIRS.fullmatch(what):
        name, tail, topic = _a_name(m["x"]), m["tail"], m["topic"] or ""
        sure = name != name.lower()
        several = m["v"].lower().endswith("s") and not m["of"]
    elif (m := _KIND_OF.fullmatch(what)) and (m["of"] or not m["v"].lower().endswith("s")) or not re.match(r"search\b", said, re.I) and (m := _NO_ARTICLE.fullmatch(what)):  # "some sourdough videos": a search
        several = m["v"].lower().endswith("s") and not what.lower().startswith(("one of", "any of"))
        x, tail = _PRAISE.sub("", m["x"]), m["tail"]
        if tail and tail.split()[0].lower() in ("by", "from"):  # "a Minecraft video by Dream"
            name, topic, tail, sure = _a_name(tail.strip().split(" ", 1)[1]), x, "", True
        elif not (set(x.lower().split()) <= _A_KIND or x.lower().split()[-1] in _A_KIND):
            name = _a_name(x)
    else:
        return None
    if not name:
        return None
    if tail:
        topic = f"{topic} {tail.split(' ', 2)[-1]}"
    finds = re.search(r"\b(?:find|look(?:ing)? for|search(?! (?:on )?you ?tube))\b", task, re.I) and not _PLAYS.search(task)
    plays = bool(_PLAYS.search(task)) if several else not finds  # "show me MrBeast's videos": their page
    return Hunt(name, Age(0, "any"), plays, sure, topic=_clean_topic(topic), channel=True, several=several)


def about_a_name(task: str) -> str:
    """The first way to read it that is a video about someone (`_about_whom`)."""
    return next(filter(None, (_about_whom(said, task) for said in _worded(_BY_ANOTHER.sub("", task)))), "")


def _about_whom(said: str, task: str) -> str:
    """Whom "a video about ..." names, when it looks like a name; "" for a topic, which is searched as ever. Speech
    writes "mrbeast" small too: "mr..." counts, and other small letters when they may be a name: whoever asks then lets the model say (`is_creator`)."""
    said = re.sub(r"[\s,]+(?:like[\s,]+)?(?:maybe[\s,]+)?a documentary(?: \w+| or something)?$", "", said, flags=re.I)
    if len(said) > 160 or _NOT_YOUTUBE.search(said) or _NOT_OPENED.search(task) or _HERE_ALREADY.search(said):
        return ""
    m = _LEAD.fullmatch(said)
    m = m and _ABOUT_THEM.fullmatch(m["what"])
    if not m or _age(said) or _NEW.search(said) or _TOP.search(said) or _FIRST.search(said) or views_for(said):
        return ""
    x = m["x"].strip(" .,")
    if re.search(r"\b(?:and|then|by|from|that|which)\b|[,;:?!]", x, re.I):
        return ""
    if x.lower().startswith("mr") or all(w[0].isupper() for w in x.split()):
        return x
    small = x.lower().split()
    return x if x == x.lower() and not _NO_NAME.search(x) and not set(small) & _A_KIND and re.fullmatch(r"[a-z .'-]+", x) else ""


def made_by(name: str, link: dict, controls: list[dict]) -> bool:
    """The result is one of theirs: its link says "... by MrBeast 100M views ...", or their name stands under it."""

    def plain(text) -> str:
        return re.sub(r"[^a-z0-9]", "", str(text or "").casefold())

    want = plain(name)
    if not want:
        return False
    named = str(link.get("title") or link.get("value") or link.get("label") or "")
    if re.search(r"\bby\s+" + r"[\W_]*".join(want) + r"(?![a-z0-9])", named, re.I):
        return True
    return any(
        plain(el.get("title") or el.get("value")) == want and 0 < el["y"] - link["y"] < 4 * link["h"] and abs(el["x"] - link["x"]) < link["w"] // 2
        for el in controls
    )


def wants_some_video(task: str) -> bool:
    """A video to play that `pick_for` could not read, with nothing else to do: then only its search words are asked for."""
    said = " ".join(task.replace("\u2019", "'").split())
    said = re.sub(
        rf"^{_ASKS}(?:open|go (?:on|to|on to)|pull up)(?: up)? you ?tube(?:\.com)?[\s,.]+(?:and |then )*(?=\w)",
        "youtube: ",
        said,
        flags=re.I,
    )
    return (
        len(said) <= 220
        and not (not_playing(task) or wants_play(task))
        and bool(_PLAYS.search(said) and _VIDEO_WORDS.search(said))
        and not (
            _NOT_YOUTUBE.search(said)
            or re.search(
                _MORE_STEPS,
                re.sub(r"\b(?:and|then|and then) (?:play|watch|put on|open) (?:it|one|that)\b", "", said, flags=re.I),
                re.I,
            )
        )
        and not re.search(
            r"\b(?:songs?|music|playlist|this video|next|previous|skip|pause|stop|don't|do not|how (?:do|can|to)|why|page|screen|results?|minutes?|seconds?)\b",
            said,
            re.I,
        )
        and any(w not in _NO_TOPIC for w in re.findall(r"[^\W_]+", said.lower()))
    )


_OTHER_THINGS = (
    r"delete|like|comment|subscribe|skip|pause|stop|download|share|send|text|message|upload|edit|record|film|close|quit|copy|summari[sz]e|tell|explain"
    r"|mute|scroll|write|type|note|remind|songs?|music|playlist|next|previous|again|how (?:many|long|do|can|to|much)|why|who (?:is|are|was)|don't|do not|not"
)  # fmt: skip
_OTHER_WISH = re.compile(rf"\b(?:{_OTHER_THINGS}|(?:this|that|the) (?:video|page|screen|tab|window))\b", re.I)
_QUESTION = re.compile(r"^\W*(?:what|when|where|who|which|is|are|was|were|did|does|do|has|have you)\b", re.I)
_GETS = re.compile(rf"\b{_VERB}\b|\b(?:fire up|start|load|(?:pull|bring|put) (?:it|that|one) (?:up|on))\b", re.I)


def asks_for_a_video(task: str) -> bool:
    """One YouTube video and nothing else, however it is worded: then the model only says whose and about what."""
    said = " ".join(task.replace("\u2019", "'").split())
    return (
        len(said) <= 220 and re.search(r"\b(?:videos?|vids?|you ?tube)\b", said, re.I) is not None
        and not (_NOT_YOUTUBE.search(said) or _OTHER_WISH.search(said) or _FIRST_IN_A_LIST.search(said))
        and (_QUESTION.match(said) is None or _GETS.search(said) is not None)
    )  # fmt: skip


_OPENS_ONE = re.compile(
    rf"{_ASKS}(?:open|click|press|tap|select|pick|choose|play|watch|start|launch|run|put|pull|bring|load|show|get)(?:\s+(?:up|on|me|one\s+of))*(?P<which>(?:\s+(?!(?:of|on|in|to|for|from|below|above|under|beside|next|comments?|description|transcript|links?|buttons?|parts?|settings|channel|menu)\b)\S+){{0,14}}?)\s+(?:videos?|vids?|clips?)\b(?P<rest>.*)", re.I
)  # fmt: skip


def opens_one_video(task: str) -> bool:
    """ "Open the Nora Films video on my screen": done as soon as a video is open. Nothing else is asked for."""
    said = " ".join(task.replace("\u2019", "'").split()).strip(" .,!?")
    m = _OPENS_ONE.fullmatch(said)
    return (
        m is not None and len(said) <= 160 and only_plays(said) and not (not_playing(said) or wants_play(said))
        and not (_NOT_YOUTUBE.search(said) or re.search(rf"\b(?:{_OTHER_THINGS}|full ?screen|theat(?:er|re)|speed|captions?|subtitles|from the (?:start|beginning)|at \d)\b", said, re.I))
    )  # fmt: skip


async def read_hunt(provider, task: str) -> Hunt | None:
    """The video that is asked for, in a wording that `hunt_for` cannot read. The model
    only names the creator and the topic, and both have to be words of the user: on
    19 December it clicked through a chat window for 59 s instead."""
    parts = [x.strip(" \"'.") for x in (await _ask(provider, HUNT_PROMPT.format(task=task), None, 40)).split("|")]
    if len(parts) != 3:
        return None
    name, topic, which = (re.sub(r"^(?:channel|topic|which)\s*:\s*", "", x, flags=re.I) for x in parts)
    heard = re.findall(r"[^\W_]+", task.lower())

    def said(text: str) -> str:
        words = re.findall(r"[^\W_]+", text.lower())
        return text if words and text.lower() != "none" and all(w in heard for w in words) else ""

    name, topic = re.sub(r"'s$", "", said(name)), _clean_topic(said(topic))
    if topic.lower() == name.lower():
        topic = ""
    if not name or _SOMEONE.fullmatch(name) or len(name.split()) > 5:
        return None  # `words_to_search` finds one about a topic
    if re.search(rf"\b(?:about|on|regarding)\s+(?:the\s+)?{re.escape(name)}\b", task, re.I):
        return None  # "a video about MrBeast" is not one of his (26 December)
    if found := _age(task):
        age = found[0]
    else:
        how = (
            "first"
            if re.search(r"old|first|earli", which, re.I)
            else "top"
            if re.search(r"view|popular|watch", which, re.I)
            else "new"
        )
        age = Age(0, how)
    finds = re.search(r"\b(?:find|look(?:ing)? for|search)\b", task, re.I) and not _PLAYS.search(
        task
    )  # shown, not started
    return Hunt(name, age, not finds, topic=topic)


async def words_to_search(provider, task: str) -> str:
    """The search words, when they are the user's own; "" otherwise."""
    said = (await _ask(provider, SEARCH_PROMPT.format(task=task), None, 40)).strip(" \"'.")
    words, heard = (re.findall(r"[^\W_]+", t.lower()) for t in (said, task))
    return said if words and len(said) <= 100 and sum(w in heard for w in words) >= 0.7 * len(words) else ""


def best_title(name: str, titles: list[str]) -> int:
    """Which of the results is the one that was named; the first when none clearly is."""

    def words(text: str) -> set[str]:
        return {
            w
            for w in re.findall(r"[^\W_]+", text.lower())
            if w not in ("the", "a", "an", "of", "video", "and", "or", "to")
        }

    want = words(name)
    share = [len(want & words(t)) / max(1, len(want)) for t in titles]
    top = max(share, default=0)
    return share.index(top) if len(want) > 1 and top >= 0.6 else 0


def hunts_someone(task: str) -> bool:
    """A creator's newest, first or most viewed video: more than one search."""
    hunt = hunt_for(task)
    if hunt is None and (theirs := whose_video(task)) is not None and theirs.someones and not theirs.several:
        return True  # "search YouTube for one of MrBeast's videos": the results are not it
    return (
        hunt is not None
        and bool(hunt.name)
        and (
            hunt.someones or hunt.name != hunt.name.lower() and not re.search(r"\d", hunt.name)  # "iPhone 18"
        )
    )


def only_plays(task: str) -> bool:
    """Nothing is asked for after the video plays: "find his latest video and then uh play it"."""
    task = re.sub(
        rf"^\W*{_ASKS}(?:open|go (?:on|to|on to)|pull up|launch)(?: up)?(?: an?)? you ?tube(?:\.com)?[\s,.]+(?:and |then )*(?=\w)",
        "", " ".join(task.split()), flags=re.I,
    )  # fmt: skip
    # "Look up Skeppy and play his latest Minecraft video": the way there, done by `hunt_for`.
    task = re.sub(
        rf"^\W*{_ASKS}(?:look up|search(?: up| for)?|go to|pull up)\s[^,.;]{{1,50}}?[\s,]+(?:and |then )+(?=(?:play|watch|find|put on|show)\b)",
        "",
        task,
        flags=re.I,
    )
    rest = re.sub(
        r"[\s,.]*\b(?:and|then)\b[\s,]*(?:then\s+)?(?:(?:uh|um|just|please)[\s,]+)*(?:play|watch|open|start|put on)\s+(?:it|that|that one)"
        r"(?:\s+(?:for me|please|now))*[\s.!?]*$", "", task, flags=re.I,
    )  # fmt: skip
    return re.search(r"\b(?:and|then|after)\b|[;,]", rest, re.I) is None


def videos_page(handle: str) -> str:
    return f"https://www.youtube.com/@{handle}/videos"


def guessed_handle(name: str) -> str:
    """ "Mark Rober" -> "MarkRober": right for 12 of 16 known channels, and a page that says so for the others."""
    return re.sub(r"[^A-Za-z0-9_-]", "", name) if name.isascii() else ""


def like_the_name(handle: str, name: str) -> bool:
    """@Mrwhosetheboss for "Mr Who's the Boss": spoken names are spelled their own way."""
    a, b = (re.sub(r"[^a-z0-9]", "", s.lower()) for s in (handle, name))
    return bool(a and b) and SequenceMatcher(None, a, b).ratio() >= 0.8


def channel_search(name: str) -> str:
    return f"https://www.youtube.com/results?search_query={quote_plus(name)}&sp=EgIQAg%253D%253D"


def topic_search(name: str) -> str:
    return f"https://www.youtube.com/results?search_query={quote_plus(name)}"


def _gray(f: Frame, size: tuple[int, int], area=None) -> Image.Image:
    """The picture, or the part of it in `area`, small and without colour."""
    with Image.open(BytesIO(f.jpeg)) as im:
        gray, k = im.convert("L"), im.width / f.width
    if area is not None:
        x, y, w, h = area
        gray = gray.crop((max(0, round(x * k)), max(0, round(y * k)), min(gray.width, round((x + w) * k)), min(gray.height, round((y + h) * k))))
    return gray.resize(size)


def same_picture(a: Frame | None, b: Frame | None, area=None) -> bool:
    """The page before may still be there after `open`: its videos are not the ones.
    `area`: compared only there. 23 December: in a window of a fifth of the screen, a page that had been scrolled
    passed for the one before, and a question was answered without its last two choices."""
    if a is None or b is None or (a.width, a.height) != (b.width, b.height):
        return False
    try:
        small = [_gray(f, (64, 40), area) for f in (a, b)]
    except (OSError, ValueError):
        return False
    return ImageStat.Stat(ImageChops.difference(*small)).mean[0] < 3


def same_page(a: Frame | None, b: Frame | None, area=None) -> bool:
    """The same, for pages of text: white with a few lines, two of them differ
    little on the whole (20 December: an article that had opened passed for
    the results before it). So the points that changed are counted: 3.5% of
    them there, 0.6% for the ring around a link that was pressed."""
    if not same_picture(a, b, area):
        return False
    try:
        small = [_gray(f, (256, 160), area) for f in (a, b)]
    except (OSError, ValueError):
        return False
    counts = ImageChops.difference(*small).histogram()
    return sum(counts[24:]) < 0.02 * sum(counts)


def channel_videos_about(handle: str, topic: str) -> str:
    return f"https://www.youtube.com/@{handle}/search?query={quote_plus(topic)}"


def same_title(a: str, b: str) -> bool:
    """Read twice by a small model: a few letters may differ, or the end may be cut off."""
    x, y = (re.findall(r"[^\W_]+", t.lower()) for t in (a, b))
    if not x or not y:
        return True  # it could not be read: no reason to go back
    m, n = ({w for w in words if any(c.isdigit() for c in w)} for words in (x, y))
    if m and n and not (m <= n or n <= m):
        return False  # "Nothing Phone (3)" is not "Nothing Phone (2)"
    few, many = sorted((x, y), key=len)
    shared = sum(w in many for w in few) / len(few)
    return shared >= 0.6 or SequenceMatcher(None, " ".join(x), " ".join(y)).ratio() >= 0.8


def in_title(topic: str, title: str) -> int:
    """How many words of the topic the title has."""
    return len(set(re.findall(r"[^\W_]+", topic.lower())) & set(re.findall(r"[^\W_]+", title.lower())))


async def open_title(provider, frame: Frame) -> str:
    """The title of the video that is open, as the model reads it."""
    return (await _ask(provider, TITLE_PROMPT, frame, 60)).strip(" \"'`“”")[:160]


async def name_and_topic(provider, name: str) -> tuple[str, str]:
    """ "Skeppy Minecraft" -> ("Skeppy", "Minecraft"). The model adds words nobody said
    ("YouTube video"), so only a first or last part of the words themselves counts."""
    words = name.split()
    said = (await _ask(provider, SPLIT_PROMPT.format(name=name), None, 30)).rpartition("|")[2]
    topic = [w.lower() for w in re.findall(r"[^\s\"]+", said.rstrip("."))]
    n, low = len(topic), [w.lower() for w in words]
    if not 0 < n < len(words) or topic[0] in ("the", "a", "an", "of", "and"):
        return name, ""
    if low[-n:] == topic and not re.search(r"\b(?:the|of|and|a)$", " ".join(words[:-n]), re.I):
        return re.sub(r"'s$", "", " ".join(words[:-n])), " ".join(words[-n:])
    if low[:n] == topic:
        return " ".join(words[n:]), " ".join(words[:n])
    return name, ""


async def is_creator(provider, name: str) -> bool:
    said = (await _ask(provider, CREATOR_PROMPT.format(name=name), None, 5)).lower()
    return said.startswith("yes") or not said and name != name.lower()


async def is_place(provider, name: str) -> bool:
    """ "A video from Japan" is of the place, "a video from Veritasium" is theirs."""
    return (await _ask(provider, PLACE_PROMPT.format(name=name), None, 5)).lower().startswith("yes")


async def page_kind(provider, frame: Frame) -> str:
    """missing, loading, videos, channels or other. Asked to list the videos of
    a page without any, the model makes one up."""
    said = (await _ask(provider, KIND_PROMPT, frame, 6)).lower()
    return next((k for k in ("missing", "loading", "videos", "channels") if k in said), "other")


async def first_handle(provider, frame: Frame, name: str) -> str:
    m = re.search(r"@([A-Za-z0-9._-]{2,})", await _ask(provider, HANDLE_PROMPT.format(name=name), frame, 40))
    return m[1] if m else ""


async def videos_on(provider, frame: Frame, newest_first: bool, topic: str = "") -> list[tuple]:
    """(title, age) of the videos on the screen. Where the newest come first, one
    that is newer than those before it was cut off, and its age made up. With a
    `topic`, whether each one is about that too, going by its picture: "I Trapped
    100 CURSED SKINS" is a Minecraft video, and no word in it says so."""
    prompt = FITS_PROMPT.format(topic=topic) if topic else LIST_PROMPT
    said = await _ask(provider, prompt, frame, 500, LIST_TIMEOUT_S, lines=True)
    out: list[tuple] = []
    for line in said.splitlines():
        fits = re.search(r"(?:\||\bago)\W*\b(yes|no)\W*$", line, re.I) if topic else None
        if fits:
            line = line[: fits.start(1)].rstrip(" |")
        title, bar, rest = line.rpartition("|")
        m = _LABEL.search(rest)
        if not bar and (
            m := re.fullmatch(rf"(?P<title>.*?\S)[\s\-\u2022\u00b7]+(?P<age>{_LABEL.pattern})\W*", line.strip(), re.I)
        ):
            # Some pages it writes without the bars: "Why the Internet is Dying. 9d ago no".
            title, bar, m = m["title"], "|", _LABEL.search(m["age"])
        if not (bar and m and title.strip()):
            continue
        if newest_first and out and days_old(m[0]) < days_old(out[-1][1]) - 0.01:
            break
        row = (title.strip(' |-"')[:120], m[0])
        out.append((*row, bool(fits) and fits[1].lower() == "yes") if topic else row)
    return out
