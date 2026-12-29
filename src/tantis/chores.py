"""Timers, reminders, the calendar, dark mode and ejecting a card: what people ask an assistant most (28 December). Read by rule, done
by brain/chore.py; no model. The whole request has to match, and what is not surely one of these goes on as before:
"set a timer on my phone", "dark mode on YouTube", "remind me when I get home".
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta

from . import at_once, closing
from .cards import CAMERA, CARD, DRIVE
from .wordings import without_ums

LONGEST_S = 24 * 3600


@dataclass(frozen=True)
class Chore:
    kind: str  # timer, left, cancel, remind, calendar, dark, eject; told: `value` is the answer (at_once.py)
    seconds: int = 0  # a timer's length; of cancel and left: the timer that is meant
    name: str = ""  # a timer's, what to be reminded of, or the words for the disk
    when: datetime | None = None  # a reminder's time
    value: str = ""  # calendar: today, tomorrow, next; dark: on, off, toggle; eject: card, drive, any, named
    all: bool = False  # cancel every timer, eject every disk
    sure: bool = True  # "remove the card" may be a payment card's: only with a card in (brain/chore.py)


_LEAD = re.compile(
    r"^\W*(?:(?:hey|hi|ok(?:ay)?|please|also|and|then|now|so|um+|uh+|yo|kindly)\b[\s,]*)*"
    r"(?:(?:(?:can|could|will|would)\s+(?:you|u)(?:\s+be\s+(?:able|so\s+kind\s+as)\s+to)?|would\s+it\s+be\s+possible\s+to)\s+|i\s+(?:want|need|would\s+like)\s+(?:you\s+)?to\s+|i'd\s+like\s+(?:you\s+)?to\s+)?"
    r"(?:(?:please|just|quickly|kindly)\s+)*(?:go\s+(?:ahead\s+and\s+)?)?",
    re.I,
)
_TAIL = re.compile(r"(?:[\s,.]+(?:please|thanks|thank\s+you|for\s+me|real\s+quick|quickly|right\s+now|now|dude|bro|already))*[\s.!?]*$", re.I)

_ONES = dict(zip("one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split(), range(1, 20)))
_TENS = dict(zip("twenty thirty forty fifty sixty seventy eighty ninety".split(), range(20, 100, 10)))
_WORD = rf"(?:(?:{'|'.join(_TENS)})(?:[\s-](?:{'|'.join(list(_ONES)[:9])}))?|{'|'.join(sorted(_ONES, key=len, reverse=True))})"
_NUM = rf"(?:\d+(?:\.\d+)?|{_WORD}|a\s+couple(?:\s+of)?|an?)"
_UNIT = r"(?:hours?|hrs?|minutes?|mins?|seconds?|secs?)"
_PART = rf"(?:half\s+an?\s+hour|(?:a\s+)?quarter\s+of\s+an\s+hour|{_NUM}(?:\s+and\s+a\s+half)?[\s-]*{_UNIT}(?:\s+and\s+a\s+half)?)"
_DUR = rf"{_PART}(?:(?:\s*,\s*|\s+and\s+|\s+){_PART})*"
_ONE_PART = re.compile(
    rf"(?P<half>half\s+an?\s+hour)|(?P<quarter>(?:a\s+)?quarter\s+of\s+an\s+hour)|(?P<n>{_NUM})(?P<more>\s+and\s+a\s+half)?[\s-]*(?P<u>{_UNIT})(?P<after>\s+and\s+a\s+half)?", re.I
)


def number(text: str) -> float:
    text = " ".join(text.lower().replace("-", " ").split())
    if text[:1].isdigit():
        return float(text)
    if text.startswith(("a couple", "an couple")):
        return 2
    if text in ("a", "an"):
        return 1
    return sum(_TENS.get(w, _ONES.get(w, 0)) for w in text.split())


def seconds(text: str) -> int:
    """ "an hour and a half", "1 minute 30 seconds"; 0 when it is no length of time that a timer takes."""
    if not re.fullmatch(_DUR, text, re.I):
        return 0
    total = 0.0
    for m in _ONE_PART.finditer(text):
        if m["half"] or m["quarter"]:
            total += 1800 if m["half"] else 900
            continue
        unit = 3600 if m["u"][0].lower() == "h" else 60 if m["u"][0].lower() == "m" else 1
        total += (number(m["n"]) + (0.5 if m["more"] or m["after"] else 0)) * unit
    return round(total) if 0 < total <= LONGEST_S else 0


_MAKE = r"(?:set(?:\s+up)?|start|put(?:\s+on)?|make|create|begin|run|add|give|gimme|do|initiate|launch|trigger|activate|keep)(?:\s+me)?(?:\s+(?:a|an|another|the|my))?"
_CLOCK_THING = r"(?:timer|count\s*-?\s*down)"
_NAME = r"(?:[^\W\d_][\w'-]*)(?:\s+[^\W\d_][\w'-]*){0,2}"


def _for(group: str) -> str:
    return rf"(?:\s+(?:for|to|called|named)\s+(?P<{group}>{_NAME}(?:\s+[^\W\d_][\w'-]*){{0,3}}))?"


_SET = [
    re.compile(rf"{_MAKE}\s+(?:(?P<n1>{_NAME})\s+)??{_CLOCK_THING}\s+(?:for\s+|of\s+)?(?P<d>{_DUR}){_for('n2')}", re.I),
    re.compile(rf"(?:{_MAKE}\s+)?(?P<d>{_DUR})[\s-]+(?:(?P<n1>{_NAME})\s+)??{_CLOCK_THING}{_for('n2')}", re.I),
    re.compile(rf"(?:new\s+)?{_CLOCK_THING}\s+(?:for\s+)?(?P<d>{_DUR}){_for('n2')}", re.I),
    re.compile(rf"count\s*-?\s*down\s+(?:from\s+)?(?P<d>{_DUR})", re.I),
    re.compile(rf"(?P<d>{_DUR})[\s-]+{_CLOCK_THING}\s+start", re.I),
    re.compile(rf"time\s+(?:me\s+(?:for\s+)?)?(?P<d>{_DUR})", re.I),
    re.compile(rf"(?P<wake>wake\s+me(?:\s+up)?)\s+in\s+(?P<d>{_DUR})", re.I),
]
# Timers of an app or a device are theirs: "a sleep timer on Spotify", "a timer on my phone".
_NOT_OURS = re.compile(r"\b(?:sleep|screen|self|shut\w*|youtube|video|spotify|music|camera|clock|phone|iphone|watch|window|tab|tv|app|website|page|game|and\s+then|and|then|in|on|at|every|not|don't)\b", re.I)
_SPARE = re.compile(r"^(?:(?:the|a|an|my|new|quick|another|second|little|short|kitchen)\b\s*)+", re.I)

_THE = r"(?:(?:the|my|that|this|a)\s+)?"
_WHICH = rf"(?:(?P<d>{_DUR})[\s-]+|(?P<n>{_NAME})\s+)??"
_STOP = r"(?:cancel|stop|delete|remove|clear|kill|end|turn\s+off|shut\s+off|get\s+rid\s+of|deactivate|terminate|nix)"
_CANCEL = re.compile(
    rf"{_STOP}\s+(?:(?P<all>(?:all|both|every)(?:\s+of)?\s+(?:(?:the|my|those)\s+)?)|{_THE}(?:active\s+|current\s+|running\s+)?){_WHICH}{_CLOCK_THING}(?P<s>s)?(?:\s+for\s+(?:(?P<d2>{_DUR})|(?P<n2>{_NAME})))?",
    re.I,
)
_OFF = re.compile(rf"(?:turn|shut|switch)\s+{_THE}{_WHICH}{_CLOCK_THING}(?P<s>s)?\s+off", re.I)
_ON_TIMER = rf"{_THE}(?:(?:{_DUR})[\s-]+|{_NAME}\s+)??{_CLOCK_THING}s?"
_TELL = re.compile(r"^(?:(?:tell|show)\s+me|let\s+me\s+know|check|inform\s+me(?:\s+of)?|update\s+me\s+on|say)\s+(?=how\b|the\s+(?:time|remaining)|time\b)", re.I)
_LEFT = re.compile(
    rf"(?:the\s+)?(?:amount\s+of\s+)?(?:time\s+(?:left|remaining)|remaining\s+time)(?:\s+on\s+{_THE}(?:active\s+|current\s+)?(?:timer|countdown))?"
    rf"|how\s+much\s+(?:more\s+)?time\s+(?:remains|i\s+have\s+left)(?:\s+on\s+{_THE}(?:active\s+|current\s+)?(?:timer|countdown))?"
    rf"|how\s+much\s+longer\s+(?:until|till|til|before)\s+{_THE}timer\s+(?:goes\s+off|rings|ends|is\s+(?:up|done))"
    rf"|how\s+much\s+longer\s+(?:does\s+)?{_THE}timer\s+has"
    rf"|"
    rf"how\s+(?:much\s+(?:more\s+)?time|long|much\s+longer)(?:\s+(?:is\s+(?:there\s+)?|do\s+(?:i|we)\s+have\s+)?(?:left|remaining|to\s+go))?(?:\s+(?:is\s+(?:left|there)\s+)?(?:on|in|of|for)\s+{_ON_TIMER})?"
    rf"|how\s+long\s+(?:until|till|before)\s+{_THE}(?:(?:{_DUR}|{_NAME})\s+)??timer(?:\s+(?:goes\s+off|rings|ends|is\s+(?:up|done)))?"
    rf"|(?:what(?:'s|\s+is)\s+(?:left\s+|remaining\s+)?on|check(?:\s+on)?|show(?:\s+me)?|list)\s+{_ON_TIMER}"
    rf"|(?:what\s+timers\s+(?:do\s+i\s+have|are\s+(?:running|set|on))|timer\s+status|when\s+(?:does|will)\s+{_THE}(?:{_NAME}\s+)??timer\s+(?:go\s+off|ring|end|be\s+(?:up|done)))",
    re.I,
)


def _timer(said: str) -> Chore | None:
    for rx in _SET:
        if not (m := rx.fullmatch(said)):
            continue
        groups = m.groupdict()
        if not (length := seconds(m["d"])):
            return None
        name = " ".join(x for x in (groups.get("n1"), groups.get("n2")) if x)
        name = "wake up" if groups.get("wake") else _SPARE.sub("", name)
        if name != "wake up" and _NOT_OURS.search(name):
            return None
        return Chore("timer", seconds=length, name=name)
    if m := _CANCEL.fullmatch(said) or _OFF.fullmatch(said):
        groups = m.groupdict()
        name = _SPARE.sub("", m["n"] or groups.get("n2") or "")
        if _NOT_OURS.search(name):
            return None
        return Chore("cancel", seconds=seconds(m["d"] or groups.get("d2") or ""), name=name, all=bool(groups.get("all") or m["s"]))
    if _LEFT.fullmatch(_TELL.sub("", said)):
        return Chore("left")
    return None


_DAYS = "monday tuesday wednesday thursday friday saturday sunday".split()
_HOUR = r"(?:\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)"
_MINUTE = r"(?:[0-5]\d|fifteen|thirty|forty[\s-]five|oh\s+five)"
_AMPM = r"(?:\s*(?:a\.?\s?m\.?|p\.?\s?m\.?))"
_CLOCK = rf"(?:noon|midnight|{_HOUR}(?:(?::|\.|\s+){_MINUTE})?(?:\s*o'?\s?clock)?{_AMPM}?)"
_DAY = rf"(?:today|tonight|tomorrow(?:\s+(?:morning|afternoon|evening|night))?|this\s+(?:morning|afternoon|evening)|(?:on\s+)?(?:{'|'.join(_DAYS)})(?:\s+(?:morning|afternoon|evening|night))?)"
_ABOUT = r"(?:(?:like|about|around)\s+)?"
_WHEN = rf"(?:in\s+{_ABOUT}(?:{_DUR}|{_NUM}\s+(?:days?|weeks?))(?:\s+from\s+now)?|at\s+{_CLOCK}|{_DAY})"
_REMIND = re.compile(r"(?:remind\s+me|don'?t\s+let\s+me\s+forget|(?:send|give)\s+me\s+a\s+reminder|i\s+need\s+a\s+reminder|(?P<other>(?:ping|alert|notify|nudge|prompt)\s+me)|(?:set|add|create|make)(?:\s+me)?\s+(?:a\s+)?(?:new\s+)?reminder)\b[\s,]*", re.I)
_FIRST = re.compile(rf"({_WHEN})(?![\w:'])[\s,]*", re.I)
_LAST = re.compile(rf"(?:^|[\s,]+)({_WHEN})$", re.I)
_TITLE = re.compile(r"(?:to|about|that\s+i\s+(?:need|have|should|got)\s+to|that\s+i\s+must|that)\s+(?P<x>\S.*)", re.I | re.S)
# A time or a condition that was not understood: better the model than a reminder at the wrong moment.
_UNSURE = re.compile(
    rf"\b(?:when(?:ever)?|if|every|each|daily|weekly|monthly|before|after|until|later|soon|next|sometime|some\s+point|little\s+(?:bit|while)|january|february|march|april|june|july|august|september|october|november|december"
    rf"|{'|'.join(_DAYS)}|tomorrow|tonight|weekend|o'?clock|noon|midnight)\b|\bat\s+{_HOUR}\b|\bin\s+{_NUM}\s*(?:{_UNIT}|days?|weeks?|months?)\b|\b\d{{1,2}}:\d\d\b|\b\d{{1,2}}{_AMPM}(?!\w)"
    r"|\b(?:between|around|sometime|first\s+thing|in\s+the\s+(?:morning|afternoon|evening)|at\s+(?:night|lunch(?:time)?|dinner(?:time)?))\b"
    rf"|\bat\s+(?:breakfast|brunch|bedtime|sunrise|sunset)\b|\bend\s+of\b|\bby\s+(?:the\s+)?(?:morning|afternoon|evening|night|weekend|eod|then)\b|\bby\s+{_HOUR}\b"
    r"|\bon\s+the\s+\d|\b\d{1,2}(?:st|nd|rd|th)\b|\bin\s+(?:an?\s+)?(?:bit|while|moment)\b",
    re.I,
)


def _hour(word: str) -> int:
    return int(word) if word.isdigit() else _ONES[word.lower()]


def due(whens: list[str], now: datetime) -> datetime | None:
    """The moment that "at 5", "tomorrow" or "in 20 minutes" means; None when the words do not settle one."""
    day = clock = part = None
    ahead = None
    for w in (" ".join(x.lower().split()) for x in whens):
        if m := re.fullmatch(rf"in {_ABOUT}({_DUR}|{_NUM} (?:days?|weeks?))(?: from now)?", w, re.I):
            if ahead is not None:
                return None
            if n := re.fullmatch(rf"({_NUM}) (day|week)s?", m[1], re.I):
                day_count = number(n[1]) * (7 if n[2] == "week" else 1)
                if day is not None or day_count != int(day_count):
                    return None
                day = now.date() + timedelta(days=int(day_count))
            elif length := seconds(m[1]):
                ahead = datetime.fromtimestamp(now.timestamp() + length)  # "in 2 hours" also across a change of the clocks
            else:
                return None
        elif m := re.fullmatch(rf"at ({_CLOCK})", w, re.I):
            if clock:
                return None
            clock = m[1]
        else:
            if day is not None or part:
                return None
            words = w.removeprefix("on ").split()
            if words[0] == "this":
                day, part = now.date(), words[1]
            elif words[0] == "tonight":
                day, part = now.date(), "night"
            else:
                part = words[1] if len(words) > 1 else None
                if words[0] in ("today", "tomorrow"):
                    day = now.date() + timedelta(days=words[0] == "tomorrow")
                else:
                    day = now.date() + timedelta(days=(_DAYS.index(words[0]) - now.weekday()) % 7 or 7)
    if ahead is not None:
        return ahead if day is None and clock is None and part is None else None

    def at(d, h, m=0):
        return now.replace(year=d.year, month=d.month, day=d.day, hour=h, minute=m, second=0, microsecond=0)

    if clock is None:
        if day is None and part is None:
            return None
        when = at(day or now.date(), {"morning": 9, "afternoon": 15, "evening": 18, "night": 20, None: 9}[part])
        return when if when > now else None
    if clock == "noon" or clock == "midnight":
        when = at(day or now.date(), 12 if clock == "noon" else 0)
        return when if when > now else when + timedelta(days=1)
    m = re.fullmatch(rf"({_HOUR})(?:(?::|\.|\s)({_MINUTE}))?(?:\s*o'?\s?clock)?({_AMPM})?", clock, re.I)
    hour = _hour(m[1])
    minute = {None: 0, "fifteen": 15, "thirty": 30, "forty five": 45, "forty-five": 45, "oh five": 5}.get(m[2], None)
    minute = int(m[2]) if minute is None else minute
    if hour > 23:
        return None
    half = m[3] and m[3].strip().lower()[0]
    if not half and part:
        half = "a" if part == "morning" else "p"
    if half:
        if not 1 <= hour <= 12:
            return None
        hours = [hour % 12 + (12 if half == "p" else 0)]
    elif hour > 12 or hour == 0:
        hours = [hour]
    elif hour == 12:
        hours = [12]
    else:  # "at 5" is the afternoon; from 7 on it is whichever comes next
        hours = [hour + 12] if hour <= 6 else [hour, hour + 12] if day in (None, now.date()) else [hour]
    on = day or now.date()
    # "Tonight at 1" and "tonight at 12" are after midnight: they were set for 1 PM and noon (28 December, review).
    if part == "night" and not (m[3] and m[3].strip()) and (hour == 12 or hour <= 4):
        if now.hour < 4 and at(on, hour % 12, minute) > now:
            return at(on, hour % 12, minute)  # said after midnight, before bed
        return at(on + timedelta(days=1), hour % 12, minute)
    for h in hours:
        if at(on, h, minute) > now:
            return at(on, h, minute)
    return at(on + timedelta(days=1), hours[0], minute) if day is None else None


def _reminder(said: str, now: datetime) -> Chore | None:
    if not (m := _REMIND.match(said)):
        return None
    rest, first, last = said[m.end() :], [], []
    while w := _FIRST.match(rest):
        first.append(w[1])
        rest = rest[w.end() :]
    while w := _LAST.search(rest):
        last.insert(0, w[1])
        rest = rest[: w.start()]
    if not (t := _TITLE.fullmatch(rest.strip(" ,"))):
        return None
    title = t["x"].strip(" ,.")
    if not title or len(title) > 200 or _UNSURE.search(title):
        return None
    when = None
    if (whens := first + last) and (when := due(whens, now)) is None:
        return None
    if m["other"] and when is None:
        return None  # "notify me about ..." may be a setting of some site
    return Chore("remind", name=title, when=when)


_ON_MAC = r"(?:\s+(?:on|for)\s+(?:my|the|this)\s+(?:mac(?:book)?|computer|laptop|system)|\s+system[\s-]*wide)?"
_MODE = r"(?P<m>dark|light)[\s-]+(?:mode|theme|appearance)"
_MACS = r"(?:(?:my|the|this)\s+)?(?:mac(?:book)?(?:'s)?|computer|laptop|system|display|appearance)(?:\s+(?:theme|appearance|mode))?"
_THING = rf"(?:{_MACS}|(?:(?:my|the)\s+)?(?:screen|mode)|it)"
_SWITCH = r"(?:switch|change|set|put|go)(?:\s+over)?"
_DARK = [
    ("on", re.compile(rf"(?:(?:turn|switch|put)\s+on|enable|activate|use|apply|trigger|let's\s+go\s+with)\s+(?:the\s+)?{_MODE}(?:\s+setting)?{_ON_MAC}", re.I)),
    ("on", re.compile(rf"{_SWITCH}(?:\s+{_THING})?\s+(?:to|into|in)\s+(?:the\s+)?{_MODE}{_ON_MAC}", re.I)),
    ("on", re.compile(rf"{_SWITCH}\s+{_MACS}\s+(?:to|into)\s+(?P<m>dark|light){_ON_MAC}", re.I)),
    ("on", re.compile(rf"(?:(?:turn|switch|toggle)\s+(?:the\s+)?)?{_MODE}\s+on{_ON_MAC}", re.I)),
    ("off", re.compile(rf"(?:(?:turn|switch)\s+off|disable|deactivate)\s+(?:the\s+)?{_MODE}{_ON_MAC}", re.I)),
    ("off", re.compile(rf"(?:(?:turn|switch|toggle)\s+(?:the\s+)?)?{_MODE}\s+off{_ON_MAC}", re.I)),
    ("toggle", re.compile(rf"toggle\s+(?:the\s+)?{_MODE}{_ON_MAC}", re.I)),
]


def _dark(said: str) -> Chore | None:
    for how, rx in _DARK:
        if m := rx.fullmatch(said):
            mode = next(v for k, v in m.groupdict().items() if k.startswith("m") and v).lower()
            if how == "toggle":
                return Chore("dark", value="toggle")
            return Chore("dark", value="on" if (mode == "dark") == (how == "on") else "off")
    return None


_DAY_OF = r"(?:(?:for\s+)?(?P<day>today|tomorrow|this\s+(?:morning|afternoon|evening)))"
_BOOK = r"(?:calendar|schedule|agenda)"
_EVENTS = r"(?:events?|meetings?|appointments?)"
_NEXT = r"(?P<next>next\s+(?:calendar\s+)?(?:event|meeting|appointment))"
_WHEN_DAY = r"(?:(?:for\s+)?(?P<{g}>today|tomorrow))"
_CALENDAR = re.compile(
    rf"what\s+am\s+i\s+(?:doing|up\s+to)\s+(?P<day11>today|tomorrow)"
    rf"|what(?:'s|s|\s+is)\s+the\s+(?P<next3>next\s+(?:event|meeting|appointment))\s+(?:i\s+(?:got|have)|on\s+my\s+{_BOOK})"
    rf"|what(?:'s|s|\s+is)\s+my\s+(?:day|{_BOOK})\s+(?:looking|look)\s+like(?:\s+{_WHEN_DAY.replace('{g}', 'day5')})?"
    rf"|what\s+does\s+(?:my\s+(?:day|{_BOOK})\s+look\s+like(?:\s+{_WHEN_DAY.replace('{g}', 'day6')})?|(?P<day7>today|tomorrow)\s+look\s+like)"
    rf"|(?:what(?:'s|s|\s+is)\s+(?:coming\s+up|next)\s+on\s+my\s+{_BOOK}(?P<next2>))"
    rf"|(?:(?:show|tell)(?:\s+me)?|list|read(?:\s+me)?)\s+(?:(?P<day8>today|tomorrow)'s\s+{_BOOK}|my\s+(?:{_EVENTS}|{_BOOK})\s+{_WHEN_DAY.replace('{g}', 'day9')})"
    rf"|(?:do\s+i\s+have\s+anything\s+(?:planned|going\s+on|scheduled)(?:\s+for)?|what\s+do\s+i\s+have\s+(?:going\s+on|planned|scheduled)(?:\s+for)?|got\s+anything\s+on\s+my\s+{_BOOK}(?:\s+for)?|any\s+{_EVENTS}(?:\s+on\s+my\s+{_BOOK})?|am\s+i\s+busy)\s+(?P<day10>today|tomorrow)"
    rf"|"
    rf"(?:what(?:'s|s|\s+is)|what\s+do\s+i\s+have|what\s+have\s+i\s+got|anything)\s+on\s+my\s+{_BOOK}(?:\s+{_DAY_OF})?"
    rf"|(?:what(?:'s|s|\s+is)|read(?:\s+me)?|check|tell\s+me)\s+my\s+{_BOOK}(?:\s+(?:like\s+)?{_DAY_OF.replace('<day>', '<day2>')})?"
    rf"|(?:what(?:'s|s|\s+is)|when(?:'s|s|\s+is)|tell\s+me)\s+my\s+{_NEXT}(?:\s+{_DAY_OF.replace('<day>', '<day3>')})?"
    rf"|(?:do\s+i\s+have\s+(?:any(?:thing)?|an?)(?:\s+{_EVENTS})?(?:\s+on\s+my\s+{_BOOK})?|what\s+{_EVENTS}\s+do\s+i\s+have)\s+{_DAY_OF.replace('<day>', '<day4>')}"
    rf"(?:\s+on\s+my\s+{_BOOK})?",
    re.I,
)


def _calendar(said: str) -> Chore | None:
    if not (m := _CALENDAR.fullmatch(said)):
        return None
    if m["next"] or m["next3"] or m["next2"] is not None:
        return Chore("calendar", value="next")
    day = next((v for k, v in m.groupdict().items() if k.startswith("day") and v), "today")
    return Chore("calendar", value="tomorrow" if day.lower() == "tomorrow" else "today")


# "Eject my SD card". 28 December, 23:44: no rule read it, and the small model looked for an icon of the card and clicked
# five times. A word for ejecting, a word for the disk, and in the rest nothing that asks for something else: people wrap
# it in many ways ("I'm gonna pull my SD card, get it ready"). Any word that is not known here leaves it to the others.
_EJECTS = r"(?:e-?ject(?:ing|ed|ion)?|un-?mount(?:ing|ed)?|dismount(?:ing|ed)?)"
_TAKES_OUT = (
    r"(?:remov(?:e|ing|al)|(?<=safely )removed|extract(?:ing|ion)?|withdraw(?:ing)?|pulled out|taken out|disconnect(?:ing|ed|ion)?|unplug(?:ging|ged)?|detach(?:ing|ed)?|releas(?:e|ing)|yank(?:ing)?(?: out)?|pull(?:ing)?(?: the plug on| out)?|pop(?:ping)?(?: out)?"
    r"|(?:tak|slid)(?:e|ing) out|(?:kick|spit|toss|get|grab)(?:t?ing)? out)"
)
_OUT_LATER = r"\b(?:tak(?:e|ing)|slid(?:e|ing)|kick(?:ing)?|spit(?:ting)?|toss(?:ing)?|get(?:ting)?|grab(?:bing)?|pop(?:ping)?|pull(?:ing)?|yank(?:ing)?)\b(?= .*\bout\b)"
_READY = r"\b(?:ready|prep|prepare|set up|safe|safely|all set)\b"
_CARD_WORD = rf"(?:{CARD}|cards?|sd(?! (?:slot|reader|port)))s?"
_DRIVE_WORD = rf"(?:{DRIVE}|(?:(?:usb|external|portable|removable|backup|hard|flash|thumb|storage) )*(?:drive|dis[ck]|ssd|hdd|storage device|storage|volume)|(?:thumb|flash|memory|usb) stick|usb)s?"
_DISK_WORD = re.compile(rf"\b(?:(?P<card>{_CARD_WORD})|(?P<drive>{_DRIVE_WORD}))\b", re.I)
_EVERY = re.compile(r"\b(?:all(?! (?:set|good|right|ready|done))|both|every|each|everything|any)\b")
_MY = r"(?:(?:my|the|this|that|our|your|a|an) )?"
_ALL_THERE = re.compile(r"\b(?:every|all)\b.*\b(?:devices?|media)\b|\b(?:everything|all of (?:them|it)|them all|all (?:the |my )?(?:\w+ ){0,2}(?:things|stuff))\b")
# "Remove everything from my SD card", "get that off the drive": what is on it, not the disk
_WHAT_IS_ON_IT = re.compile(rf"\b(?:everything|anything|all|it|that|this|them|these|those|stuff|things?|data)(?: (?:that's|that is|is|stored))? (?:from|off|on|in|inside)(?: of)? {_MY}(?:[\w'-]+ )?(?:{_CARD_WORD}|{_DRIVE_WORD})\b", re.I)
_NAMES_IT = re.compile(rf"\b{_EJECTS} (?:safely )?{_MY}(?P<name>(?:(?!(?:and|or|from|on|in|off|of|the|my|{_CARD_WORD}|{_DRIVE_WORD})\b)[\w'-]+ ){{1,3}}?)(?={_CARD_WORD}\b|{_DRIVE_WORD}\b)", re.I)
# Asked about, said not to, or for later; and what is done with what is on the disk.
_NOT_EJECTED = re.compile(
    r"\b(?:don't|dont|do not|not|never|won't|can't|cannot|couldn't|didn't|doesn't|isn't|without|unable|how|why|what|where|which|who|did|does|has|later|tonight|tomorrow|after|until|unless|once|before|instead"
    r"|files?|folders?|icons?|wallet|credit|debit|gift|sim|graphics|video|sound|network|cloud|shared|google|icloud)\b"
    r"|\bin (?:an?|\d+|\w+) (?:\w+ )?(?:seconds?|minutes?|hours?|while|bit|moment)\b|\bwhen(?! (?:it's|it is|i can|i'm able|it can|that's|my|the)\b)"
    r"|^(?:is|are|was|were|am i|(?:can|could|may|should|do|must) i|have you|do you know|if)\b"
)
_REST_OF_IT = closing._REST | set(
    "eject safe safely safety proper properly clean cleanly careful carefully ready prep prepare prepared preparing up all set out free clear sure know tell when if signal light green tryna trying ima imma bout about real rn pls plz thx ty u ya gimme lemme cuz"
    " assist assistance handle connection connections connected plugged attached mounted inserted currently every single both each any everything and or reader slot port ports physically camera cameras camera's pull pulling take taking grab grabbing remove removal"
    " removing off away data loss lose losing damage corrupt corruption leave process correctly right here's there's then so well next them these those are they one ones two anything left them're they're gently nicely quickly asap mind you'd we'd i'd it'd before"
    " secure securely virtually digitally removable atm hooked media device devices external things stuff thingy removed first heads"
    " pack packing head heading headed leaving done with finished perform shut run running unplug unplugging disconnect disconnecting pop popping yank yanking slide slot able using via hold dude yall y'all folks".split()
) - {"before", "stop", "open", "opened", "trash", "clutter", "clear"}  # fmt: skip
_HEARD_SO = re.compile(rf"(?:checked|inject|reject) (?:my |the )?(?P<card>{CARD})", re.I)
_EJECT_IT = re.compile(r"(?:safely )?(?:eject|unmount)(?: safely)? (?:it|that|this|that one|this one)")
_EJECT_NAMED = re.compile(r"(?:safely )?(?:eject|unmount) (?!.*\b(?:windows?|tabs?|apps?|pages?)\b)(?:the )?(?P<name>\w[\w .'-]{0,40}?)(?: safely)?", re.I)


def _eject(text: str, bare: str) -> Chore | None:
    """`bare` is `text` without its "can you" and "please"."""
    said = re.sub(r"[\s,;:!?.\u2026\u2013\u2014]+", " ", re.sub(r"\bs\.\s?d\.?(?=\W)", "SD", without_ums(text), flags=re.I)).strip()
    said = re.sub(r"\b(?:st|std|esd|sc|as d) (?=cards?\b)", "SD ", said, flags=re.I)  # heard for it
    bare = re.sub(r"[\s,;:!?]+", " ", bare).strip()
    if m := _HEARD_SO.fullmatch(bare):
        return Chore("eject", name=m["card"], value="card")
    if _EJECT_IT.fullmatch(bare.lower()):
        return Chore("eject", value="any")
    low = said.lower()
    if _NOT_EJECTED.search(low) or _WHAT_IS_ON_IT.search(low):
        return None
    strong = re.search(rf"\b{_EJECTS}\b", low)
    every = _EVERY.search(low) is not None
    rest, name = said, ""
    if strong and (m := _NAMES_IT.search(said)):  # "eject the FS5 card"
        name, rest = m["name"], said[: m.start("name")] + said[m.end("name") :]
        name = "" if all(w in _REST_OF_IT for w in name.lower().split()) else name
    if by := re.search(rf"\b{CAMERA}\b", said, re.I):
        name, rest = name or by[0] + " ", re.sub(rf"\b{CAMERA}(?:'s)?", " ", rest, flags=re.I)
    kinds = {k for m in _DISK_WORD.finditer(rest) for k in ("card", "drive") if m[k]}
    first = _DISK_WORD.search(rest)
    rest = _DISK_WORD.sub(" ", rest).lower()
    asks = strong or re.search(rf"\b{_TAKES_OUT}\b", low) or re.search(_OUT_LATER, low)
    rest = re.sub(rf"\b(?:{_EJECTS}|{_TAKES_OUT})\b|{_OUT_LATER}|{_READY}", " ", rest)
    known = all(w in _REST_OF_IT for w in rest.split())
    if first and asks and known:
        many = every or len(kinds) > 1 or re.search(r"(?:card|drive|dis[ck]|ssd|stick|volume|device)s\b", low) is not None
        plain = not strong and not name and re.fullmatch(r"cards?|drives?|dis[ck]s?|storage|volumes?|usbs?", first[0], re.I) is not None
        either = re.fullmatch(r"(?:removable )?(?:dis[ck]|volume|storage(?: device)?)|removable drive", first[0], re.I)  # a card is one too
        return Chore("eject", name=(name + first[0]).strip(), value="any" if len(kinds) > 1 or either else kinds.pop(), all=many, sure=not plain)
    if (strong or "safely" in low and asks) and known and not first and _ALL_THERE.search(low):
        return Chore("eject", value="any", all=True)
    if m := _EJECT_NAMED.fullmatch(bare):
        return Chore("eject", name=m["name"].strip(), value="named")  # only when a disk has that name (brain/chore.py)
    return None


def asked(text: str, now: datetime | None = None) -> Chore | None:
    said = " ".join(text.replace("\u2019", "'").split())
    if not 4 < len(said) <= 240:
        return None
    said = said[_LEAD.match(said).end() :]
    if chore := _reminder(re.sub(r"[\s.!?]+$|,?\s+(?:please|thanks|thank\s+you)[\s.!?]*$", "", said, flags=re.I), now or datetime.now()):
        return chore  # its own words keep "for me" and the like: they are what is to be remembered
    said = _TAIL.sub("", said)
    if chore := _timer(said) or _dark(said) or _calendar(said) or _eject(text.replace("\u2019", "'"), said):
        return chore
    return Chore("told", value=told) if (told := at_once.answer(text, now) or at_once.answer(without_ums(text), now)) else None
