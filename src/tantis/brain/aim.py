"""Correct a click that lands just beside the control that was meant.

A vision model finds the right control and then writes a point a few pixels, or
a row, beside it. What was meant is known by name: from the line, when the model
wrote one (`click 412 88 "Archive"`), else from the user's own words ("turn off
Bluetooth"). The click goes to the control with that name in the front app's
accessibility list, which the client reads when the click is about to run and
the model never sees. Nothing here knows which model wrote the line.

The prompt does not ask for names: told to add one, a small model stops after
each click instead of finishing, and then clicks the same switch again.
"""

from __future__ import annotations

import re

from ..elements import _int

NEAR = 0.1  # of the frame's long edge: how far a click moves to one of several controls with the name
FAR = 0.25  # the same for the only control with that name
TASK_NEAR = 0.06  # the same when the name comes from the task, which may be about another step
BESIDE = 0.01  # the same for a text field the click just missed
ROW = 0.01  # the same up or down, for a control that is known by most of its words
MOST = 0.6  # of the words the model wrote: what such a control has to carry
MIN_NAME = 3  # characters: a shorter name ("OK", "Go") is in too many tasks by chance
TEXT_ROLES = {"AXStaticText", "AXImage"}
LABELLED = {"AXCheckBox", "AXSwitch", "AXRadioButton", "AXTextField", "AXPopUpButton", "AXComboBox", "AXSlider"}
FIELD_ROLES = {"AXTextField", "AXTextArea", "AXSearchField", "AXComboBox"}
NAMES = ("title", "label", "placeholder", "help")
# Words a model adds that are not on the control ("Archive button").
_ABOUT = {"page", "result", "results", "website", "site", "webpage", "to", "of", "for", "on", "in", "from", "and", "with", "an", "by", "at", "first", "top", "s"}
KINDS = {"the", "a", "button", "link", "tab", "icon", "menu", "item", "checkbox", "switch", "toggle", "field", "box"}


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", text.casefold())


def _key(text: str) -> str:
    words = _words(text)
    return " ".join([w for w in words if w not in KINDS] or words)


def _named(el: dict, key: str) -> bool:
    names = [el.get(k) for k in NAMES]
    if el.get("role") in TEXT_ROLES:
        names.append(el.get("value"))  # text on screen, not what a user typed in a field
    return any(isinstance(n, str) and _key(n) == key for n in names)


def _in_task(el: dict, task: str) -> bool:
    """The control's whole name is in the task. `task`: its words, with a
    space before and after each."""
    names = [el.get(k) for k in NAMES] + ([el.get("value")] if el.get("role") in TEXT_ROLES else [])
    keys = (" ".join(_words(n)) for n in names if isinstance(n, str))
    return any(len(k) >= MIN_NAME and f" {k} " in task for k in keys)


def names_it(el: dict, name: str, task: str) -> bool:
    """This control carries the name the model wrote, or one the user said."""
    return (bool(name) and _named(el, _key(name))) or _in_task(el, f" {' '.join(_words(task))} ")


def _labelled(text: dict, elements: list[dict]) -> dict | None:
    """The switch, checkbox or field that this text is the label of: the one
    control with the same name in the same row. Clicking the words does nothing."""
    names = {_key(text[k]) for k in (*NAMES, "value") if isinstance(text.get(k), str)} - {""}
    mid = text["y"] + text["h"] // 2
    found = [
        el
        for el in elements
        if el.get("role") in LABELLED
        and el["y"] <= mid < el["y"] + el["h"]
        and any(isinstance(el.get(k), str) and _key(el[k]) in names for k in NAMES)
    ]
    return found[0] if len(found) == 1 else None


def _siblings(a: dict, b: dict) -> bool:
    """Two entries of one list or toolbar: the same kind, in one column or row."""
    return a.get("role") == b.get("role") and (
        (abs(a["x"] - b["x"]) <= 4 and abs(a["h"] - b["h"]) <= 4) or (a["y"] == b["y"] and a["h"] == b["h"])
    )


def aim_by_task(
    task: str, x: int, y: int, elements: list[dict], width: int, height: int
) -> tuple[int, int, dict] | None:
    """The same as `aim` for a line without a name. A click on some other
    control stays: it may be a step on the way (File, then Save). Only the next
    row of the same list gives way to the row the user named."""
    said = f" {' '.join(_words(task))} "
    usable = [el for el in elements if isinstance(el, dict) and _usable(el)]
    under = [el for el in usable if _away(el, x, y) == 0]
    on = min(under, key=lambda el: el["w"] * el["h"]) if under else None
    if on is not None and on.get("role") in TEXT_ROLES and (control := _labelled(on, usable)):
        return control["x"] + control["w"] // 2, control["y"] + control["h"] // 2, control
    if on is not None and _in_task(on, said):
        return x, y, on
    named = [el for el in usable if _in_task(el, said)]
    named = [el for el in named if el.get("layer")] or named
    near = sorted(
        ((_away(el, x, y), el.get("role") in TEXT_ROLES, i) for i, el in enumerate(named)), key=lambda h: h[:2]
    )
    if not near or near[0][0] > TASK_NEAR * max(width, height):
        if on is not None:
            return x, y, on
        # Just outside a text field, where a click does nothing.
        fields = [(_away(el, x, y), i) for i, el in enumerate(usable) if el.get("role") in FIELD_ROLES]
        if not fields or min(fields)[0] > BESIDE * max(width, height):
            return None
        el = usable[min(fields)[1]]
        return el["x"] + el["w"] // 2, el["y"] + el["h"] // 2, el
    el = named[near[0][2]]
    if on is not None and not _siblings(on, el):
        return x, y, on
    cx, cy = el["x"] + el["w"] // 2, el["y"] + el["h"] // 2
    return (cx, cy, el) if 0 <= cx < width and 0 <= cy < height else None


def _usable(el: dict) -> bool:
    if el.get("enabled") is False or any(_int(el.get(k)) is None for k in ("x", "y", "w", "h")):
        return False
    return el["w"] > 0 and el["h"] > 0


def covers(el: dict, x: int, y: int) -> bool:
    return _usable(el) and _away(el, x, y) == 0


def _away(el: dict, x: int, y: int) -> float:
    """Distance from a point to the element's edge; 0 inside it."""
    dx = max(el["x"] - x, 0, x - (el["x"] + el["w"] - 1))
    dy = max(el["y"] - y, 0, y - (el["y"] + el["h"] - 1))
    return (dx * dx + dy * dy) ** 0.5


def aim_in_row(name: str, x: int, y: int, elements: list[dict], width: int, height: int) -> tuple[int, int, dict] | None:
    """A click on nothing, right beside a control that has most of the words of `name`: onto that control. 29 December: "link to
    B&H Photo's ARRI Optical Cleaning Cloth page" was clicked in the right row of Google's results, 25 px after the end of the
    title. The click model finds the row, and along a long title its point wanders. Only this row counts, so another link with
    the same words somewhere else on the page is never taken."""
    words = {w for w in _words(name) if w not in KINDS and w not in _ABOUT and (len(w) > 1 or w.isdigit())}
    usable = [el for el in elements if isinstance(el, dict) and _usable(el) and el.get("role") not in TEXT_ROLES and el.get("role") not in FIELD_ROLES]
    if not words or len(words) == 1 and len(next(iter(words))) < 4 or any(_away(el, x, y) == 0 for el in usable):
        return None
    long, found, best = max(width, height), [], 0.0
    for i, el in enumerate(usable):
        dy = max(el["y"] - y, 0, y - (el["y"] + el["h"] - 1))
        has = set(_words(" ".join(str(el[k]) for k in NAMES if isinstance(el.get(k), str))))
        share = len(words & has) / len(words)
        best = max(best, share)
        # "Lecture 3" is not Lecture 4, however many of its words are the same.
        if share >= MOST and not {w for w in words if w.isdigit()} - has and dy <= ROW * long and _away(el, x, y) <= FAR * long:
            found.append((-share, _away(el, x, y), i))
    if not found or -min(found)[0] < best:
        return None  # another one fits better: this row was not meant (Filmtools' cloth, for the one of B&H Photo)
    el = usable[min(found)[2]]
    # Across to the middle, in the line that was meant: a result's link holds the site above the title and a gap between them.
    cx = el["x"] + el["w"] // 2
    cy = y if el["y"] + 2 <= y <= el["y"] + el["h"] - 3 else el["y"] + el["h"] // 2
    return (cx, cy, el) if 0 <= cx < width and 0 <= cy < height else None


def aim(name: str, x: int, y: int, elements: list[dict], width: int, height: int) -> tuple[int, int, dict] | None:
    """Where a click at X Y on `name` should go, and the element it lands on.
    None when no control with that name is near: the model's point stands."""
    key = _key(name)
    if not key:
        return None
    named = [el for el in elements if isinstance(el, dict) and _usable(el) and _named(el, key)]
    # What sits in an open menu or dialog is on top of a control behind it.
    named = [el for el in named if el.get("layer")] or named
    # A control, rather than the text drawn on it or beside it.
    named = [el for el in named if el.get("role") not in TEXT_ROLES] or named
    if not named:
        return None
    away, _, el = min(((_away(el, x, y), i, el) for i, el in enumerate(named)), key=lambda h: h[:2])
    if away == 0:
        return x, y, el
    if away > (FAR if len(named) == 1 else NEAR) * max(width, height):
        return None
    cx, cy = el["x"] + el["w"] // 2, el["y"] + el["h"] // 2
    return (cx, cy, el) if 0 <= cx < width and 0 <= cy < height else None
