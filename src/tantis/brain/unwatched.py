""" "Find me a YouTube video about the Fly Cam Vista 2 and Fly Cam Zest Pro that I have not watched yet."

25 December: "not" at the end hid what kind of request it is, so the model got it, opened YouTube and typed without a click.
The wish is taken off here, the rest is an ordinary search, and results that were watched are passed over: those with
YouTube's red bar at the foot of the picture (accessibility does not tell of it) and those that Tantis played itself.
"""

from __future__ import annotations

import re
from io import BytesIO

from PIL import Image

from ..types import Frame
from ..wordings import trimmed

_NEVER = r"(?:have\s*n['o]?t|haven't|have\s+not|have\s+never|haven't\s+ever|did\s*n['o]?t|didn't|did\s+not|never|hadn't|had\s+not)"
_SEEN = r"(?:watch(?:ed)?|see|seen|saw|view(?:ed)?|play(?:ed)?|click(?:ed)?\s+on|open(?:ed)?|been\s+through|encountered|come\s+upon|(?:come|came)\s+across|looked\s+at|finished|checked\s+out|experienced|caught)"
_TAIL = r"(?:\s+(?:it|them|that\s+one))?(?:\s+(?:yet|before|already|so\s+far|until\s+now|ever|on\s+(?:here|you\s?tube)|in\s+the\s+past))*"
_WISH = re.compile(
    rf"[\s,.;]*(?:\b(?:and|but)[\s,]+)?(?:(?:like|um|uh)[\s,]+)*(?:\b(?:make\s+sure|ensure)\s+(?:that\s+)?)?(?:\b(?:it'?s|it\s+is|it\s+should\s+be|it\s+has\s+to\s+be|must\s+be|find|only|just)\s+)*(?:\b(?:one|ones|something|a\s+video|some)\s+)?"
    rf"(?:\b(?:that|which|what)\s+)?\b(?:(?:i|we)(?:'ve|\s+have)?\s+(?:still\s+|just\s+|also\s+)?(?:{_NEVER}|(?:have\s+)?not|(?:have\s+)?yet\s+to)(?:\s+(?:already|yet|ever|even|actually))*\s+{_SEEN}{_TAIL}"
    rf"|(?:i|we)(?:'ve|\s+have)?\s+missed|(?:remains?|is|are)\s+(?:still\s+)?un(?:watched|seen|viewed)(?:\s+(?:by|to|for)\s+me)?{_TAIL}"
    rf"|(?:(?:is|are|was|that's|it's)\s+)new\s+to\s+(?:me|my\s+(?:watch\s+)?history)|not\s+(?:in|on|part\s+of)\s+my\s+(?:watch\s+|viewing\s+)?history|(?:has|have)\s*(?:n't|\s+not)\s+been\s+(?:watched|seen|viewed|played)(?:\s+by\s+me)?{_TAIL}"
    rf"|(?:(?:is|are)\s+)?not\s+(?:one\s+)?(?:that\s+)?(?:i(?:'ve|\s+have)?\s+)?(?:already\s+|previously\s+)?(?:watched|seen|viewed|played)(?:\s+by\s+me)?{_TAIL})(?=[\s.,!?]|$)", re.I)  # fmt: skip
_WORD = re.compile(r"\b(?:unwatched|unseen|unviewed|unplayed|not[\s-]yet[\s-]watched|never[\s-]before[\s-](?:seen|watched)|new[\s-]to[\s-]me)\s+(?=(?:\S+\s+){0,6}?(?:videos?|vids?)\b)", re.I)
_AGAIN = re.compile(r"[\s,]+(?:but\s+|and\s+)?(?:make\s+sure\s+it's\s+)?(?:not\s+(?:a\s+)?(?:duplicate|repeat|rerun)(?:\s+of\s+(?:what|one|something|anything)(?:\s+(?:that\s+)?i(?:'ve|\s+have)?\s+(?:already\s+)?(?:watched|seen))?)?)(?=[\s.,!?]*$)", re.I)
_SKIPS = re.compile(r"[\s,.;]+(?:but|and)[\s,]+(?:(?:like|um|uh|please)[\s,]+)*(?:skip|leave\s+out|exclude|ignore|avoid|not|no)\s+(?:the\s+|any\s+)?(?:ones?|videos?|those|anything|something)\s+(?:that\s+)?i(?:'ve|\s+have)?\s+(?:already\s+|previously\s+)?(?:seen|watched)(?:\s+(?:already|before))?(?=[\s.,!?]*$)", re.I)
_NEW_TO_ME = re.compile(r"[\s,]+(?:new\s+to\s+me|unwatched)(?=[\s.,!?]*$)", re.I)
_ASKS_FOR = re.compile(r"\b(?:find|show|get|give|play|watch|see|open|start|put\s+on|pull\s+up|bring\s+up|look\s+up|look(?:ing)?\s+for|search(?:\s+(?:up|for))?|want|need|stream|pick|grab|with|for)(?:\s+(?:me|us))?(?:\s+up)?$", re.I)
_TOPIC = re.compile(r"\s+(?:about|on(?!\s+(?:the\s+)?you\s?tube)|by|from|of|with|where|regarding)\s+\w", re.I)
_IT = re.compile(r"\b(?:one|ones|something|a\s+video|some)\b", re.I)
_VIDEO = re.compile(r"\b(?:videos?|vids?|you\s?tube)\b", re.I)


def without_the_wish(task: str) -> str:
    """The request for a video without "that I have not watched yet"; "" when that is not asked for."""
    from .videos import asks_for_a_video, hunt_for, pick_for, wants_some_video, whose_video  # noqa: PLC0415 (videos is heavy, this is asked early)

    said = " ".join(task.replace("\u2019", "'").split())
    if len(said) > 300 or not _VIDEO.search(said):
        return ""
    plain = said
    for wish in (_SKIPS, _AGAIN, _WISH, _WORD, _NEW_TO_ME):
        if not (m := wish.search(plain)):
            continue
        # "Find a video I haven't watched about X": the pattern takes a "find" before the wish too ("find one I haven't seen").
        first = re.match(r"\W*find\b", m[0], re.I) if not plain[: m.start()].strip(" .,") else None
        at = m.start() + (first.end() if first else 0)
        if plain[:at].strip(" .,"):  # "I haven't watched a nature video today" says something else
            before, after = plain[:at], plain[m.end() :]
            # "Find me a video I haven't watched about X": that "a video" is what is asked for, not a second mention of it.
            if _ASKS_FOR.search(before) and _IT.search(m[0]) and _TOPIC.match(after):
                before += " a video"
            plain = before + after
    if plain == said:
        return ""
    plain = re.sub(r"\s+([.,!?])", r"\1", " ".join(plain.split())).strip(" ,;")
    plain = re.sub(r"^be\s+able\s+to\s+", "", trimmed(plain), flags=re.I)  # "could you find": "you find" is said of a list, too
    plain = plain[:1].upper() + plain[1:]
    plain = re.sub(r"\b(a|an)\s+(?=you\s?tube|video|vid)", "a ", plain, flags=re.I)
    return plain if asks_for_a_video(plain) or hunt_for(plain) or pick_for(plain) or wants_some_video(plain) or whose_video(plain) else ""


def _plain(title: str) -> str:
    return re.sub(r"[^\w]+", "", title.casefold())


def was_played(title: str, played: list[str]) -> bool:
    """`played`: "Flycam Zest Pro ... | Review (329K views)", with what was said of it behind the title."""
    t = _plain(title)
    return bool(t) and any(p == t or len(t) >= 12 and p.startswith(t) for p in map(_plain, played))


def _red(p) -> bool:
    """YouTube's bar: red, and pink towards its end."""
    return p[0] > 175 and p[1] < 100 and p[2] < 180 and p[0] - p[1] > 110


def _page(points: list[tuple]) -> tuple | None:
    """The one gray, black or white of `points`; None when they are of a picture."""
    mean = tuple(sum(p[i] for p in points) / len(points) for i in range(3))
    even = all(abs(p[i] - mean[i]) < 42 for p in points for i in range(3))
    return mean if even and max(mean) - min(mean) < 26 else None


def picture(frame: Frame) -> Image.Image | None:
    try:
        return Image.open(BytesIO(frame.jpeg)).convert("RGB")
    except Exception:
        return None


def _bar(px, size, left: int, right: int, top: int, foot: int, starts: tuple[int, int]) -> bool:
    """A thin red line from the left edge of a picture, with only the page itself under it and left of it."""
    w, h = size
    left, right, top, foot = max(0, left), min(w, right), max(0, top), min(h, foot)
    rows: dict[int, tuple[int, int]] = {}
    for y in range(top, foot):
        x = left
        while x < right:
            if not _red(px[x, y]):
                x += 1
                continue
            a = x
            while x < right and _red(px[x, y]):
                x += 1
            if x - a >= 4 and starts[0] <= a <= starts[1]:
                rows[y] = (a, x)
                break
    y = top
    while y < foot:
        if y not in rows:
            y += 1
            continue
        y0 = y
        while y in rows:
            y += 1
        a, b = min(rows[i][0] for i in range(y0, y)), max(rows[i][1] for i in range(y0, y))
        if not 2 <= y - y0 <= 10 or y + 4 >= h:
            continue
        # The next picture begins 8 points under it, 5 pixels in a small screenshot; a compressed one bleeds a pixel or two.
        under = _page([px[x, y + d] for x in range(a + 2, b - 1, max(1, (b - a) // 24)) for d in (2, 3)])
        beside = _page([px[max(0, a - d), i] for d in (11, 13) for i in range(y0, y)])
        if under and beside and max(abs(u - v) for u, v in zip(under, beside, strict=True)) < 24:
            return True
    return False


def still_empty(frame: Frame, links: list[tuple[str, dict]]) -> set[int]:
    """Those of a list that have nothing but the page beside the title, where their picture is to come."""
    out: set[int] = set()
    if (img := picture(frame)) is None:
        return out
    px, (w, h) = img.load(), img.size
    sx, sy = w / frame.width, h / frame.height
    for i, (_, el) in enumerate(links):
        x, y = round(el["x"] * sx), round(el["y"] * sy)
        if x < 0.25 * w or y + 0.12 * h >= h or any(o is not el and abs(o["y"] - el["y"]) < 0.02 * frame.height for _, o in links):
            continue  # a grid, or below the screen
        spots = [px[x - round(a * w), y + round(b * h)] for a in (0.04, 0.08, 0.12, 0.16, 0.2) for b in (0.02, 0.05, 0.08, 0.11)]
        if _page(spots) and all(max(p[k] for p in spots) - min(p[k] for p in spots) <= 6 for k in range(3)):
            out.add(i)
    return out


def told_apart(frame: Frame, links: list[tuple[str, dict]]) -> dict[int, bool | None]:
    """For each of `links` (title, its rectangle): True with the red bar, False without, None when the foot of its picture is
    not on the screen. In a list the picture is left of the title, in a grid above it."""
    img = picture(frame)
    if img is None:
        return {}
    px, (w, h), out = img.load(), img.size, {}
    sx, sy = w / frame.width, h / frame.height
    tops = sorted(el["y"] for _, el in links)
    steps = [b - a for a, b in zip(tops, tops[1:], strict=False) if b - a > 0.08 * frame.height]
    usual = min(steps, default=round(0.3 * frame.height))
    for i, (_, el) in enumerate(links):
        x, y = round(el["x"] * sx), round(el["y"] * sy)
        if any(o is not el and abs(o["y"] - el["y"]) < 0.02 * frame.height and abs(o["x"] - el["x"]) > 0.08 * frame.width for _, o in links):
            out[i] = _bar(px, (w, h), x - round(0.06 * w), x + round(0.35 * w), y - round(0.05 * h), y - 1, (x - round(0.06 * w), x + round(0.015 * w)))
            continue
        below = min((t for t in tops if t > el["y"] + 0.08 * frame.height), default=None)
        foot = round((below if below is not None else el["y"] + usual * 1.04) * sy)
        there = _bar(px, (w, h), x - round(0.42 * w), x - 3, y + round(0.04 * h), foot, (x - round(0.42 * w), x - round(0.05 * w)))
        # A page of one column has the picture above the title, too.
        there = there or _bar(px, (w, h), x - round(0.06 * w), x + round(0.5 * w), y - round(0.05 * h), y - 1, (x - round(0.06 * w), x + round(0.015 * w)))
        out[i] = True if there else None if foot > h - 4 else False
    return out
