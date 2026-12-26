"""Skipping in a YouTube video: "skip to twenty-two minutes", "go back 30 seconds".

A small model cannot hit the right spot of a progress bar, and cannot work out
which keys to press. The keys are exact (tried on a real page, 19 December
2026): 0 goes to the start, l and j go 10 s on and back, the arrows 5 s. Adding
&t=1320s to the address fails the second time: YouTube keeps the first one.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from . import wordings
from .instant import _PLEASE_SUFFIX, _POLITE, says_speed

MAX_KEYS = 999  # about 2 h 45 min; commands.MAX_PRESSES

_ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
_VALUE = {w: i for i, w in enumerate(_ONES)} | {w: 20 + 10 * i for i, w in enumerate(_TENS)} | {"a": 1, "an": 1}
_WORD = rf"(?:(?:{'|'.join(_TENS)})(?:[\s-]+(?:{'|'.join(_ONES[1:10])}))?|{'|'.join(sorted(_ONES, key=len, reverse=True))}|an?)"
_N = rf"(?:\d{{1,4}}(?:\.\d+)?|{_WORD})"
_U = r"(?:hours?|hrs?|h|minutes?|mins?|m|seconds?|secs?|s)"
_PART = re.compile(
    rf"(?:(?P<half>half\s+an?)|(?P<n>{_N})(?P<and_half>\s+and\s+a\s+half)?)[\s-]*(?P<u>{_U})\b(?P<half_after>\s+and\s+a\s+half\b)?",
    re.I,
)
_TIME = rf"(?:\d{{1,2}}(?::\d{{2}}){{1,2}}|{_PART.pattern}(?:[\s,]+(?:and\s+)?{_N}(?:[\s-]*{_U})?\b)*)"
_TIME = re.sub(r"\?P<\w+>", "?:", _TIME)
_VERB = r"(?:skip|jump|go|seek|move|scrub|fast[\s-]?forward|rewind|(?:take|bring)\s+(?:me|it|us))"
_ON, _BACK = r"(?:ahead|forwards?|on|further)", r"(?:back(?:wards?)?)"
_VIDEO = r"(?:\s+(?:in(?:to)?|of|on|through)\s+(?:(?:the|this|that|my)\s+)?(?:youtube\s+)?(?:video|clip|youtube|movie|episode|podcast|stream|it))?"
_TO = re.compile(
    rf"{_VERB}(?:\s+(?:the\s+video|{_ON}|{_BACK}))?\s+(?:in)?to\s+(?:the\s+|about\s+|around\s+|minute\s+)*"
    rf"(?:(?P<t>{_TIME})|(?P<bare>{_N})|(?P<start>beginning|start)|(?P<mid>middle(?:\s+part)?|center|centre|half\s?way(?:\s+point)?))"
    rf"(?:[\s-]+(?:mark|point|in))?{_VIDEO}",
    re.I,
)
_INTO = re.compile(
    rf"(?:{_VERB}\s+(?P<t>{_TIME})\s+in(?:to)?(?:\s+(?:the|this|that)\s+(?:youtube\s+)?(?:video|clip|movie|episode|podcast))?)|skip\s+the\s+first\s+(?P<first>{_TIME}){_VIDEO}",
    re.I,
)
_BY = re.compile(
    rf"(?P<verb>{_VERB})(?:\s+the\s+video)?(?:\s+(?:(?P<on>{_ON})|(?P<back>{_BACK})))?\s+(?:by\s+|another\s+)?(?P<t>{_TIME})"
    rf"(?:\s+(?:(?P<on2>{_ON})|(?P<back2>{_BACK})))?{_VIDEO}",
    re.I,
)
# "Go to two thirty", "jump to 2 30": 2:30. Not "seven eleven", and no year ("twenty nineteen").
_TO_CLOCK = re.compile(
    rf"{_VERB}(?:\s+(?:{_ON}|{_BACK}))?\s+to\s+(?!(?:7|seven)\s+(?:11|eleven)\b|(?:19|20|nineteen|twenty)\s)(?P<m>\d{{1,2}}|{_WORD})\s+(?P<s>[1-5]\d|(?:{'|'.join(_TENS[:4])})(?:[\s-]+(?:{'|'.join(_ONES[1:10])}))?|{'|'.join(_ONES[10:])}){_VIDEO}",
    re.I,
)
# "Skip ahead 30", "rewind fifteen": seconds. Below ten it may be minutes, or pages.
_BY_BARE = re.compile(
    rf"(?:(?:(?:skip|jump|go|move)\s+(?:ahead|forwards?)|fast[\s-]?forward)\s+(?:by\s+)?(?P<on>{_N})|(?:(?:skip|jump|go|move)\s+back(?:wards?)?|rewind)\s+(?:by\s+)?(?P<back>{_N})){_VIDEO}",
    re.I,
)


@dataclass(frozen=True)
class Skip:
    seconds: int  # from the start, or from here when `by`
    by: bool = False
    middle: bool = False

    def words(self) -> str:
        if self.middle:
            return "Skipped to the middle"
        if self.by:
            return f"Skipped {'ahead' if self.seconds > 0 else 'back'} {clock(abs(self.seconds))}"
        return f"Skipped to {clock(self.seconds)}" if self.seconds else "Back at the start"

    def lines(self) -> list[str]:
        """The key presses for it; [] when that is further than QwenFall presses."""
        if self.middle:
            return ["press 5"]
        fives = max(round(abs(self.seconds) / 5), int(self.by))  # "back two seconds": five is the least there is
        tens, five = divmod(fives, 2)
        if tens > MAX_KEYS:
            return []
        far, near = ("j", "left") if self.seconds < 0 else ("l", "right")
        out = [] if self.by else ["press 0"]
        if tens:
            out.append(f"press {far}" + (f" x{tens}" if tens > 1 else ""))
        return out + ([f"press {near}"] if five else [])


def clock(s: int) -> str:
    h, rest = divmod(s, 3600)
    return f"{h}:{rest // 60:02}:{rest % 60:02}" if h else f"{rest // 60}:{rest % 60:02}"


def _number(text: str) -> float:
    if text[0].isdigit():
        return float(text)
    return float(sum(_VALUE[w] for w in re.split(r"[\s-]+", text.lower().strip())))


def seconds(text: str) -> int | None:
    """ "22:10", "an hour and five minutes", "two and a half minutes", "five minutes thirty"."""
    text = text.strip()
    if re.fullmatch(r"\d{1,2}(?::\d{2}){1,2}", text):
        total = 0
        for part in text.split(":"):
            total = total * 60 + int(part)
        return total
    total, end, unit = 0.0, 0, 0
    for m in _PART.finditer(text):
        unit = {"h": 3600, "m": 60, "s": 1}[m["u"][0].lower()]
        n = 0.5 if m["half"] else _number(m["n"]) + (0.5 if m["and_half"] or m["half_after"] else 0)
        total, end = total + n * unit, m.end()
    if not end:
        return None
    rest = re.sub(r"^[\s,]+(?:and\s+)?", "", text[end:])
    if rest and re.fullmatch(_N, rest, re.I) and unit > 1:
        total += _number(rest) * unit / 60  # "five minutes thirty"
    return round(total)


def _one(text: str) -> Skip | None:
    if m := _TO.fullmatch(text):
        if m["mid"]:
            return Skip(0, middle=True)
        if m["start"]:
            return Skip(0)
        if m["bare"] and _number(m["bare"]) >= 1000:
            return None  # "go back to 2019": a year
        s = seconds(m["t"]) if m["t"] else round(_number(m["bare"]) * 60)  # "skip to twenty-five": minutes
        return None if s is None else Skip(s)
    if m := _TO_CLOCK.fullmatch(text):
        return Skip(round(_number(m["m"]) * 60 + _number(m["s"])))
    if m := _BY_BARE.fullmatch(text):
        s = round(_number(m["on"] or m["back"]))
        return Skip(s if m["on"] else -s, by=True) if 10 <= s <= 90 else None
    if m := _INTO.fullmatch(text):
        s = seconds(m["t"] or m["first"])
        return None if s is None else Skip(s)
    if m := _BY.fullmatch(text):
        verb = m["verb"].lower()
        back = bool(m["back"] or m["back2"] or verb == "rewind")
        if not (back or m["on"] or m["on2"] or verb.startswith(("skip", "fast"))):
            return None  # "go five minutes"
        s = seconds(m["t"])
        return Skip(-s if back else s, by=True) if s else None
    return None


def skip_request(text: str) -> Skip | None:
    """The skip that is all `text` asks for, or None."""
    if not isinstance(text, str) or len(text) > 160:
        return None
    said = " ".join(text.replace("\u2019", "'").split())
    said = _PLEASE_SUFFIX.sub("", _POLITE.sub("", said).rstrip(" .,!?")).strip(" .,!?")
    if says_speed(text) or re.search(r"\bthe\s+(?:\d{2}|\d{4})s$", said):
        return None  # "let's play it at 1.5" went to 1:30; "go back to the 90s" is no 90 seconds (23 December)
    if found := _one(said):
        return found
    for other in wordings.skips(text):
        if found := _one(other):
            return found
    # "Skip to twenty five skip to twenty-two minutes.": the user corrected themselves.
    parts = [p.strip(" .,!?") for p in re.split(rf"(?=\b{_VERB}\b)", said, flags=re.I) if p.strip(" .,!?")]
    parts = [re.sub(r"[\s,.]+(?:no|uh|um|sorry|wait|i mean|actually|and)$", "", p, flags=re.I) for p in parts]
    if len(parts) > 1 and all(
        _one(p) or re.fullmatch(rf"{_VERB}(?:\s+(?:in)?to)?(?:\s+the)?", p, re.I) for p in parts[:-1]
    ):
        return _one(parts[-1])
    return None


AGAIN_S = 300.0  # the user watches a while before the next one
YES_S = 15.0
_ASKS_AGAIN = re.compile(
    r"(?:and\s+)?(?:(?:do|skip|go|play)\s+)?(?:(?:it|that|this|the same(?: thing)?|same)\s+)?(?:again|once more|one more time|one more|another(?: one)?|more)"
    r"(?:\s+(?:again|time))?|keep (?:going|skipping)|(?:do )?the same(?: thing)?|skip more", re.I,
)  # fmt: skip
_YES = re.compile(r"(?:yeah|yes|yep|yup)(?:[\s,.]+(?:yeah|yes|yep|yup|again))*", re.I)
_MORE_TIME = re.compile(
    rf"(?:and\s+)?(?:another\s+(?:(?P<t>{_TIME})|(?P<one>{_U}))|(?P<n>{_N})\s+more\s+(?P<u>{_U}))", re.I
)


def skip_again(text: str, last: tuple[float, Skip] | None, now: float) -> Skip | None:
    """The skip that "again", "another 30 seconds" or, right after one, "yeah"
    asks for. `last`: when the last thing done was a skip, and which."""
    if last is None or not 0 <= now - last[0] <= AGAIN_S or len(text) > 80:
        return None
    said = " ".join(text.replace("\u2019", "'").split())
    said = _PLEASE_SUFFIX.sub("", _POLITE.sub("", said).rstrip(" .,!?")).strip(" .,!?")
    said = re.sub(r"^(?:(?:yeah|yes|yep|ok|okay|uh|um)[\s,.]+)+(?=\S)", "", said, flags=re.I)
    if _ASKS_AGAIN.fullmatch(said) or last[1].by and now - last[0] <= YES_S and _YES.fullmatch(said):
        return last[1]
    if m := _MORE_TIME.fullmatch(said):
        s = seconds(m["t"] or (f"one {m['one']}" if m["one"] else f"{m['n']} {m['u']}"))
        return Skip(-s if last[1].by and last[1].seconds < 0 else s, by=True) if s else None
    return None


def skip_at_the_end(task: str) -> Skip | None:
    """The skip that a longer request ends with: "play his latest video and skip to five minutes"."""
    said = _PLEASE_SUFFIX.sub("", " ".join(task.replace("\u2019", "'").split()).rstrip(" .,!?")).strip(" .,!?")
    found = None
    for m in re.finditer(rf"(?:[\s,.]+(?:and|then)\b[\s,]*)+(?:please\s+)?(?={_VERB}\b)", said, re.I):
        found = _one(said[m.end() :]) or found
    return found


def skips_somewhere(task: str) -> bool:
    """A longer request that has a skip in it: "open his latest video and skip to five minutes"."""
    return re.search(rf"\b{_VERB}\s+(?:\S+\s+){{0,3}}?(?:{_TIME})", task, re.I) is not None


@dataclass
class Landing:
    """A skip on its way: checked against the video's own bar (`Brain._skip_checked`)."""

    goal: int  # seconds from the start
    base: int  # where the keys began
    asked: int  # what they do at normal speed
    end: str  # the line that closes the task
    length: int  # of the video: an ad has another
    since: float
    speed: float | None = None
    tries: int = 0
    seen: int = -1  # what the bar said before the last keys
    woke: bool = False  # the pointer was moved over the video since, as the bar had not changed
    up: bool = False  # the bar went out of sight, and the page back up to it


_BAR = re.compile(r"(\d+)(?:\.\d+)? of (\d+)(?:\.\d+)?")


def seek_bar(controls: list[dict] | None) -> dict | None:
    """The bar of YouTube's player."""
    return next((el for el in controls or [] if el.get("role") == "AXSlider" and _BAR.fullmatch(str(el.get("value") or ""))), None)


def video_at(controls: list[dict] | None) -> tuple[int, int] | None:
    """Where YouTube's video is and how long it is, in seconds, as its own bar says ("119 of 634")."""
    bar = seek_bar(controls)
    m = _BAR.fullmatch(str(bar["value"])) if bar else None
    return (int(m[1]), int(m[2])) if m else None


def first_keys(lines: list[str], base: int, length: int) -> list[str]:
    """`lines` without the presses that could pass the end of the video, should it play at double speed
    (`keys_left` does those): the next video would open."""
    out = []
    for line in lines:
        if m := re.fullmatch(r"press l(?: x(\d+))?", line):
            n = min(int(m[1] or 1), max(1, (length - 10 - base) // 20))
            out.append("press l" + (f" x{n}" if n > 1 else ""))
            if n < int(m[1] or 1):
                return out
        else:
            out.append(line)
    return out


def pressed(lines: list[str]) -> int:
    """The seconds those keys go at normal speed."""
    total = 0
    for line in lines:
        if m := re.fullmatch(r"press (l|j|left|right)(?: x(\d+))?", line):
            total += {"l": 10, "j": -10, "right": 5, "left": -5}[m[1]] * int(m[2] or 1)
    return total


def key_speed(moved: float, asked: int) -> float | None:
    """How far the keys go: YouTube multiplies them by the speed of the video (23 December: 30 seconds were 60
    at double speed, and "4:05" was 8:11). None when that is no speed of YouTube's."""
    speed = round(moved / asked * 4) / 4 if asked else 0
    return speed if 0.25 <= speed <= 4 else None


def keys_left(off: float, speed: float) -> list[str]:
    """The presses for the seconds still missing, at that speed; [] when no key brings it nearer."""
    fives = round(abs(off) / (5 * speed))
    tens, five = divmod(fives, 2)
    if tens > MAX_KEYS:
        return []
    far, near = ("j", "left") if off < 0 else ("l", "right")
    return [f"press {far}" + (f" x{tens}" if tens > 1 else "")] * bool(tens) + [f"press {near}"] * five


_LINE = re.compile(r'\s*skip\s+(?:to\s+)?"?(?P<sign>[+-])?\s*(?P<t>[^"]+?)"?\s*', re.I)


def skip_lines(line: str) -> list[str] | None:
    """What a model's line `skip 5:00`, `skip +30` or `skip -30` stands for; None when it is no such line."""
    m = _LINE.fullmatch(line)
    if m is None:
        return None
    s = int(m["t"]) if m["t"].isdigit() and m["sign"] else seconds(m["t"])
    if s is None:
        return None
    return Skip(-s if m["sign"] == "-" else s, by=bool(m["sign"])).lines() or None
