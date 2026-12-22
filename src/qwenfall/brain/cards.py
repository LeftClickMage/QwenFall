"""Cards and rows with several things to press.

A course on boilerexams.com is a card. With the pointer on it, it turns into
four links, "Study by Topic", "Study by Exam", "Start Timed Exam" and
"Resources", and a round pin button lies over the middle, which is where a
click on "the card" goes (19 December: it was pinned, not opened). Shops,
video lists and mail do the same with a heart, a star or three dots. A click
never lands on one of those unless it was asked for: it goes to the control
beside it that the user means.
"""

from __future__ import annotations

import re

from .aim import TEXT_ROLES, _away, _usable, covers
from .look import _ask

SEAM = 24  # px: half of such an icon
SMALL = 64  # px of the picture: an icon button
BESIDE = 0.09  # of the frame's long edge: how far the controls of one card are from the click
PRESSED = {"AXLink", "AXButton", "AXMenuItem", "AXRadioButton", "AXCheckBox", "AXTab", "AXCell"}
# What an icon on a card does, besides opening it.
_EXTRA = re.compile(
    r"^\W*(?:(?:un)?pin(?:ned)?|(?:un)?star(?:red)?|(?:add|remove|save)\b.*\b(?:favou?rites?|wish ?list|playlist|watch ?later|list|queue)|favou?rite|bookmark|save|like|dislike|heart|share"
    r"|more(?: actions| options)?|options|action menu|menu|watch later|add to queue|copy(?: link)?|flag|report|hide|dismiss|remove|delete|strike ?through|cross out|eliminate)\b",
    re.I,
)
_COMMON = set(
    "the a an to of in on for and or by my me it this that page open click press button link card go with find please can you".split()
)


def name_of(el: dict) -> str:
    return " ".join(
        next(
            (el[k] for k in ("title", "label", "help", "value") if isinstance(el.get(k), str) and el[k].strip()), ""
        ).split()
    )


def stems(text: str) -> set[str]:
    words = (w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in _COMMON)
    return {w[:-1] if len(w) > 3 and w.endswith("s") else w for w in words}


def covered(el: dict, x: int, y: int, controls: list[dict], height: int) -> bool:
    """Scrolled behind a bar at the top of the page: there the click would go
    to what the bar has (19 December, a test: the logo, and so the front page)."""
    if y < 0.13 * height:
        return True
    return any(
        o is not el and covers(o, x, y) and o.get("role") not in TEXT_ROLES
        and not (o["x"] <= el["x"] and o["y"] <= el["y"] and o["x"] + o["w"] >= el["x"] + el["w"] and o["y"] + o["h"] >= el["y"] + el["h"])
        and not (el["x"] <= o["x"] and el["y"] <= o["y"] and el["x"] + el["w"] >= o["x"] + o["w"] and el["y"] + el["h"] >= o["y"] + o["h"])
        for o in controls
    )  # fmt: skip


def same_words(a: str, b: str) -> bool:
    return stems(a) == stems(b)


def extra(el: dict, said: str) -> bool:
    """An icon that does something beside what a click on the whole means, and
    that nobody asked for. `said`: the task and the name in the line."""
    name = name_of(el)
    if el.get("role") in ("AXCheckBox", "AXRadioButton", "AXSwitch") or el.get("role") in TEXT_ROLES:
        return False
    if not name:
        return el.get("role") == "AXButton" and el["w"] <= SMALL and el["h"] <= SMALL
    if not (m := _EXTRA.match(name)) or el["w"] > 3 * SMALL or el["h"] > 2 * SMALL:
        return False
    asked = stems(said)
    return not (stems(m[0]) & asked)


def beside(x: int, y: int, controls: list[dict], said: str, width: int, height: int) -> list[dict]:
    """The controls of the card under x y, the nearest first, without the extras."""
    far = BESIDE * max(width, height)
    near = [
        el
        for el in controls
        if _usable(el) and el.get("role") in PRESSED and name_of(el) and not extra(el, said) and _away(el, x, y) <= far
        and el["w"] * el["h"] < 0.5 * width * height and 0 <= el["x"] + el["w"] // 2 < width and 0 <= el["y"] + el["h"] // 2 < height
    ]  # fmt: skip
    return sorted(near, key=lambda el: _away(el, x, y))[:8]


def best_named(choices: list[dict], said: str) -> list[dict]:
    """Those with the most words of what was asked for; all of them when none has any."""
    want = stems(said)
    score = [len(stems(name_of(el)) & want) for el in choices]
    most = max(score, default=0)
    best = [el for el, n in zip(choices, score) if n == most]
    if _STARTS.search(said):
        return best
    # "Go to the exams" is to see them: "Study by Exam", not "Start Timed Exam".
    return [el for el in best if not _STARTS.match(name_of(el))] or best


def between(x: int, y: int, controls: list[dict], said: str) -> bool:
    """On the seam where several controls meet. What lies over it, such as the
    pin of a card, may be missing in the app's list, because it has no name."""
    near = [
        el
        for el in controls
        if _usable(el) and el.get("role") in PRESSED and name_of(el) and not extra(el, said) and _away(el, x, y) <= SEAM
    ]
    if len({name_of(el) for el in near}) < 2:
        return False

    def edge(el):
        return min(x - el["x"], el["x"] + el["w"] - x, y - el["y"], el["y"] + el["h"] - y) <= SEAM

    # One inside another (a title in a row) is no seam.
    return all(edge(el) for el in near) and not any(
        a is not b
        and a["x"] <= b["x"]
        and a["y"] <= b["y"]
        and a["x"] + a["w"] >= b["x"] + b["w"]
        and a["y"] + a["h"] >= b["y"] + b["h"]
        for a in near
        for b in near
    )


_STARTS = re.compile(r"\b(?:start|begin|take|launch|buy|create|new|add|book|order|subscribe|join)\b", re.I)
SEEN = """The user of a computer said: "{task}"
The mouse pointer is on "{name}" now. Does that item show several things to press (such as: Study by Exam, Resources, a pin)? Then reply with only the words on the one the user means. If it is one plain button, link or picture, reply none."""


async def seen(provider, frame, name: str, task: str) -> str:
    """The same for an app that does not list its controls: what the item shows under the pointer."""
    said = (await _ask(provider, SEEN.format(task=" ".join(task.split())[:300], name=name), frame, 16)).strip(
        "\"'`“”. "
    )
    return "" if not said or said.lower().startswith("none") else said[:60]


WHICH = """The user of a computer said: "{task}"
The next step was to click "{name}". On that spot there are several things to press:
{rows}
Which one does the user mean? Reply with only its number."""


async def choose(provider, choices: list[dict], name: str, task: str) -> dict | None:
    """The control that a click on the card means: by its words, else the model says which."""
    if not choices:
        return None
    left = best_named(choices, f"{name} {task}")
    if len({name_of(el) for el in left}) == 1:
        return left[0]
    rows = "\n".join(f"{i}. {name_of(el)[:80]}" for i, el in enumerate(left, 1))
    said = await _ask(provider, WHICH.format(task=" ".join(task.split())[:300], name=name or "it", rows=rows), None, 6)
    m = re.search(r"\d+", said)
    return left[int(m[0]) - 1] if m and 1 <= int(m[0]) <= len(left) else left[0]


def on_something(x: int, y: int, controls: list[dict]) -> bool:
    """The app knows a control at this spot (its words alone are none)."""
    return any(covers(el, x, y) and el.get("role") not in TEXT_ROLES for el in controls)
