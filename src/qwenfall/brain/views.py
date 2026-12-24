""" "Press on a video with over 500,000 views": which of the videos on the
screen has that many.

21 December, 22:04: the 4B opened the first video it saw and looked for its
views afterwards, where theater mode had them below the screen. The page says
them under every title, as text: "580K" beside "10h ago" in the results,
"63 million views" on a channel's page, "692K views  3mo ago" under an open
video (read from Safari's engine that evening). So no model reads them.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .aim import _usable

_TIMES = {
    "": 1,
    "k": 1e3,
    "m": 1e6,
    "b": 1e9,
    "hundred": 100,
    "thousand": 1e3,
    "hundred thousand": 1e5,
    "million": 1e6,
    "billion": 1e9,
}
_WORDS = {
    "a": 1,
    "an": 1,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "half a": 0.5,
    "a half": 0.5,
}
_KS = r"hundred\s+thousand|hundred|thousand|million|billion|k|m|b"
_NUMBER = rf"(?:(?P<n>\d[\d,]*(?:\.\d+)?)\s*(?P<k>{_KS})?|(?P<w>half\s+a|{'|'.join(w for w in _WORDS if ' ' not in w)})\s+(?P<wk>{_KS}))"
_LEAST = r"over|more\s+than|above|at\s*least|upwards\s+of|greater\s+than|(?:a\s+)?minimum\s+of|north\s+of"
_MOST = r"under|less\s+than|fewer\s+than|below|at\s+most|no\s+more\s+than|up\s+to"
_ASKED = re.compile(
    rf"(?:,?\s*\b(?:(?:that|which)(?:\s+(?:has|have|got|gets)|'s\s+got)|with|having|of|has))?\s+(?:(?P<least>{_LEAST})|(?P<most>{_MOST})|(?P<near>around|about|roughly|nearly))?\s*"
    rf"\b{_NUMBER}\s*(?:\+|plus\b)?\s*(?P<or>or\s+(?:more|less|fewer)\s+)?views?\b(?P<or2>\s+or\s+(?:more|less|fewer))?",
    re.I,
)
_PICKS = re.compile(
    r"^(?:(?:(?:can|could|would|will)\s+you|please|now|just|go\s+ahead\s+and|uh|um|i\s+want(?:\s+you)?\s+to|okay|ok)[\s,]+)*"
    r"(?P<verb>press|click|tap|open|select|choose|pick|play|watch|put\s+on|start|find|show|get|pull\s+up|look\s+for|search\s+for|go\s+to)(?:\s+(?:on|me|us|up|out))*\s+"
    r"(?:(?:the\s+)?first|a|an|any|some|one|another|the)\s+(?P<some>\S.*?\s+)??(?:youtube\s+)?(?:video|vid|one)s?\b(?:\s+(?:about|of|on|by|from)\s+(?!(?:you\s?tube|this|the|my|here)\b)(?P<about>\S.*?))??"
    r"(?:\s+(?:here|(?:on|in|from)\s+(?:you\s?tube|(?:this|the|my)\s+(?:page|screen|list|results?|feed|home\s?page))))?(?:,?\s+(?:and|then|and\s+then)\s+(?:play|watch|open|start|click|press)(?:\s+on)?\s+(?:it|that|that\s+one))?$",
    re.I,
)
_ON_THE_PAGE = re.compile(r"press|click|tap|select|choose|pick", re.I)
_SHOWN = re.compile(r"^\W*(?P<n>\d[\d,]*(?:\.\d+)?|no)\s*(?P<k>k|m|b|thousand|million|billion)?\s+views?\b", re.I)
_BARE = re.compile(r"^(?P<n>\d[\d,]*(?:\.\d+)?)\s?(?P<k>[KMB])?$")
_AGE = re.compile(
    r"^\W*(?:streamed\s+)?\d+\s*(?:s|m|h|d|w|mo|y|seconds?|minutes?|hours?|days?|weeks?|months?|years?)\s+ago\W*$", re.I
)
_ASKS = re.compile(
    r"\bhow\s+(?:many|much)\s+(?:views\b|(?:people|times)\b.{0,30}\b(?:watched|viewed|seen)\b)|\b(?:view\s+count|number\s+of\s+views)\b",
    re.I,
)


@dataclass(frozen=True)
class Views:
    low: float
    high: float

    def fits(self, count: float) -> bool:
        return self.low <= count <= self.high


def _count(n: str, k: str | None) -> float:
    k = " ".join((k or "").lower().split())
    n = " ".join(n.lower().split())
    return (0 if n == "no" else _WORDS[n] if n in _WORDS else float(n.replace(",", ""))) * _TIMES[k]


def views_for(task: str) -> tuple[Views, str] | None:
    """How many views the video is to have, and what it is about: "" for any of
    those on the page. None when the request is another one, or more than that."""
    said = " ".join(task.replace("\u2019", "'").split()).strip(" .,!?")
    m = _ASKED.search(said)
    if m is None or len(said) > 200:
        return None
    n = _count(m["n"], m["k"]) if m["n"] else _count(m["w"], m["wk"])
    fewer = m["most"] or re.search(r"less|fewer", (m["or"] or "") + (m["or2"] or ""), re.I)
    want = Views(0, n) if fewer else Views(0.6 * n, 1.6 * n) if m["near"] else Views(n, float("inf"))
    rest = " ".join(f"{said[: m.start()]} {said[m.end() :]}".split()).strip(" .,!?")
    p = _PICKS.fullmatch(rest)
    if p is None:
        return None
    about = " ".join(f"{p['some'] or ''} {p['about'] or ''}".split())
    about = re.sub(r"^(?:random|good|nice|new|other|popular)(?:\s+|$)", "", about, flags=re.I)
    if len(about) > 60:
        return None
    return want, "" if _ON_THE_PAGE.match(p["verb"]) else about


def with_views(links: list[tuple[str, dict]], controls: list[dict], height: int) -> list[tuple[str, dict, float, str]]:
    """Of the videos on the screen (`Brain._watch_links`) those whose views are
    under the title: (title, link, views, as it is written)."""
    texts = [
        (" ".join(str(el.get("value") or el.get("title") or "").split()), el)
        for el in controls
        if el.get("role") == "AXStaticText" and _usable(el)
    ]
    ages = [el for text, el in texts if _AGE.match(text)]
    best: dict[int, tuple[int, float, str]] = {}
    for text, el in texts:
        m, middle = _SHOWN.match(text), el["y"] + el["h"] // 2
        if (
            m is None
            and (m := _BARE.match(text))
            and not any(abs(a["y"] + a["h"] // 2 - middle) <= 8 and 0 <= a["x"] - el["x"] - el["w"] <= 40 for a in ages)
        ):  # a number by itself: only right beside the age is it the views
            m = None
        if m is None:
            continue
        above = [
            (middle - (a["y"] + a["h"]), i) for i, (_, a) in enumerate(links)
            if a["y"] < middle and middle - (a["y"] + a["h"]) <= 0.09 * height and a["x"] - 30 <= el["x"] <= a["x"] + a["w"] + 30
        ]  # fmt: skip
        if above:
            gap, i = min(above)
            if i not in best or gap < best[i][0]:
                shown = m[0].strip(" \u2022\u00b7")
                best[i] = gap, _count(m["n"], m["k"]), shown if "view" in shown.lower() else f"{shown} views"
    return [(*links[i], count, shown) for i, (_, count, shown) in sorted(best.items())]


def with_ages(links: list[tuple[str, dict]], controls: list[dict], height: int) -> list[tuple[str, dict, str]]:
    """The same for the age: (title, link, "1 year ago"), from the top left to the bottom right."""
    best: dict[int, tuple[int, str]] = {}
    for el in controls:
        text = " ".join(str(el.get("value") or el.get("title") or "").split()).strip(" \u2022\u00b7")
        if el.get("role") != "AXStaticText" or not _usable(el) or not re.fullmatch(r"(?:Streamed )?\d+ ?[a-z]+ ago", text, re.I):
            continue
        middle = el["y"] + el["h"] // 2
        above = [
            (middle - (a["y"] + a["h"]), i) for i, (_, a) in enumerate(links)
            if a["y"] < middle and middle - (a["y"] + a["h"]) <= 0.09 * height and a["x"] - 30 <= el["x"] <= a["x"] + a["w"] + 30
        ]  # fmt: skip
        if above and ((i := min(above)[1]) not in best or min(above)[0] < best[i][0]):
            best[i] = min(above)[0], text
    rows = [(*links[i], age) for i, (_, age) in best.items()]
    return sorted(rows, key=lambda r: (round(r[1]["y"] / (0.05 * height)), r[1]["x"]))


def asks_views(task: str) -> bool:
    """ "How many views does this video have?", with a video open."""
    return (
        len(task) <= 120
        and bool(_ASKS.search(task))
        and not re.search(r"\b(?:channel|total|all|average|need|money|most|newest|latest|oldest|first|last|next|other|each|every)\b", task, re.I)
    )


def of_the_open_one(texts: list[str]) -> str:
    """The views of the video that is open, from the page's text: they come
    before those of the videos at the side."""
    for text in texts:
        if m := _SHOWN.match(" ".join(text.split())):
            return m[0].strip()
    return ""
