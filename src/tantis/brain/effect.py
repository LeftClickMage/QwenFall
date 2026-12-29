"""What a click did, from the pictures before and after it.

The picture around the click is compared closely, the rest of the screen
roughly. Something that was moving before the click and still moves after it (a
video, an advert, a spinner) says nothing about the click. Something that moved
before it and is still now does not count as moving: that was an app opening.

An app that says what is selected needs no guess: see `selected_at`."""

from __future__ import annotations

import re
from functools import lru_cache
from io import BytesIO

from PIL import Image, ImageChops

from ..own_name import OWN_NAME
from ..types import Frame
from .aim import NAMES, TEXT_ROLES, covers

BLOCK = 16  # px of the frame
NEAR_X, NEAR_Y = 120, 32  # px around the click that are compared closely
ELSEWHERE = 2  # changed blocks that count further away: one can be a clock or a caret
DIFFERENT = 16  # of 255: less is noise of the picture's compression


def _gray(f: Frame) -> Image.Image:
    return _decoded(f.jpeg, f.width, f.height)


# The same frames are compared again and again (before and after a click, at every new picture and for the next click):
# each decode costs a few milliseconds on the event loop. Read only: nothing draws into these.
@lru_cache(maxsize=16)
def _decoded(jpeg: bytes, width: int, height: int) -> Image.Image:
    with Image.open(BytesIO(jpeg)) as im:
        im.draft("L", (width // 2, height // 2))  # decodes at half size, several times faster
        return im.convert("L").resize((max(1, width // 2), max(1, height // 2)))


def _blocks(a: Image.Image, b: Image.Image) -> set[tuple[int, int]]:
    """The blocks, as (column, row), in which the two pictures differ."""
    w, h = max(1, a.width * 2 // BLOCK), max(1, a.height * 2 // BLOCK)
    diff = ImageChops.difference(a, b).point(lambda v: 255 if v > DIFFERENT else 0)
    cells = diff.resize((w, h), Image.Resampling.BOX).tobytes()
    return {(i % w, i // w) for i, v in enumerate(cells) if v >= 6}  # 2 of a block's 64 points


def _moving(frames: list[Image.Image]) -> set[tuple[int, int]]:
    """Every block that differs between neighbours, and those around it."""
    found = set().union(*(_blocks(a, b) for a, b in zip(frames, frames[1:])))
    return {(c + i, r + j) for c, r in found for i in range(-2, 3) for j in range(-2, 3)}


def changed(before: list[Frame], after: list[Frame], x: int, y: int) -> bool | None:
    """Whether the click at X Y did something. None: the pictures cannot tell."""
    if not before or not after:
        return None
    if len({(f.width, f.height) for f in (*before, *after)}) > 1:
        return True
    try:
        old, new = [_gray(f) for f in before], [_gray(f) for f in after]
    except (OSError, ValueError):
        return None
    found = _blocks(old[-1], new[-1])
    if found and len(old) > 1 and len(new) > 1:
        found -= _moving(old) & _moving(new)
    near = {
        (c, r)
        for c, r in found
        if abs((c + 0.5) * BLOCK - x) <= NEAR_X + BLOCK / 2 and abs((r + 0.5) * BLOCK - y) <= NEAR_Y + BLOCK / 2
    }
    return bool(near) or len(found) >= ELSEWHERE


def selected_at(elements: list[dict] | None, x: int, y: int) -> dict | None:
    """The control under X Y when the app says it is the selected one."""
    on = [el for el in elements or [] if isinstance(el, dict) and covers(el, x, y)]
    on = [el for el in on if el.get("selected") is True]
    named = [el for el in on if name_of(el)]
    return min(named or on, key=lambda el: el["w"] * el["h"]) if on else None


def name_of(el: dict) -> str:
    """What the user calls this control."""
    keys = (*NAMES, "value") if el.get("role") in TEXT_ROLES else NAMES
    return next((el[k].strip() for k in keys if isinstance(el.get(k), str) and el[k].strip()), "")


_ASKS_SELECT = re.compile(
    rf"^(?:(?:hey|ok|okay|please|can you|could you|would you|{OWN_NAME}|now|just)[\s,]+)*"
    r"(?:click(?: on)?|press|tap(?: on)?|open(?: up)?|select|choose|pick|go (?:in)?to|go back to|switch to|show(?: me)?)\s+",
    re.I,
)
_FILLER = set("the my a an in on of inside app folder tab row item page section sidebar list please for me now".split())


def only_selects(task: str, name: str, app: str = "") -> bool:
    """The whole task is to open or select this one thing: "open the Calc 3
    folder in Notes". False with any word that could ask for more."""
    m = _ASKS_SELECT.match(task.strip())
    words, want = re.findall(r"\w+", task[m.end() :].casefold()) if m else [], re.findall(r"\w+", name.casefold())
    n = len(want)
    at = next((i for i in range(len(words) - n + 1) if words[i : i + n] == want), None) if n else None
    if at is None:
        return False
    rest = words[:at] + words[at + n :]
    return not set(rest) - _FILLER - set(re.findall(r"\w+", app.casefold()))
