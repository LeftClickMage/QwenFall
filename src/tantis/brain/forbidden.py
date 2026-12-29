"""What the user said not to do ("write a mail, but don't send it").

A small model writes the mail and then presses Send all the same. The user's
own words decide here, not the model, and also with confirmations turned off.
"""

from __future__ import annotations

import re

# What may be ruled out, and the words its button carries.
_BUTTONS = {
    "send": r"send|reply|forward",
    "submit": r"submit|send",
    "post": r"post|publish|share|tweet",
    "publish": r"publish|post",
    "share": r"share",
    "delete": r"delete|remove|trash|erase",
    "remove": r"remove|delete|trash",
    "buy": r"buy|purchase|order|pay|check ?out",
    "order": r"order|buy|purchase|pay|check ?out",
    "pay": r"pay|buy|purchase|order",
    "book": r"book|reserve|pay",
    "save": r"save",
    "close": r"close",
    "archive": r"archive",
}
_NOT = re.compile(
    r"\b(?:don['’]?t|do not|never|without|not to|but not|please not|not)\s+(?:(?:actually|yet|ever|even|press|click|hit|to)\s+)*"
    r"(" + "|".join(_BUTTONS) + r")(?:ing|ting)?\b",
    re.I,
)
_E_ING = re.compile(r"\bwithout\s+(shar|delet|remov|sav|clos|archiv)ing\b", re.I)
# "reject the cookies" rules out the button beside it.
_NO_COOKIES = re.compile(
    r"\b(?:no(?: thanks)?(?: to)?(?: the| any)? cookies?\b|(?:reject|refuse|decline|deny|(?:don['’]?t|do not|never|without) (?:accept|allow)(?:ing)?)\b(?:\W+\w+){0,3}?\W+cookies?\b)",
    re.I,
)
_ACCEPT = re.compile(
    r"\W*(?:accept|allow|agree|i agree|got it|ok(?:ay)?)\b(?!.*\b(?:necessary|essential|required|selected)\b)", re.I
)
# A label the model wrote says more than the button: "Send button of the new mail".
_REST = re.compile(r"\s+(?:button|icon|link|of|in|on|for|at)\b.*", re.I | re.S)
# "don't send it until I say so" is a no as well; "don't forget to send it" is not matched by _NOT.


def ruled_out(task: str) -> set[str]:
    """The things the user said not to do, as keys of `_BUTTONS`."""
    return {m[1].lower() for m in _NOT.finditer(task)} | {m[1].lower() + "e" for m in _E_ING.finditer(task)}


# A password is never typed for the user. 28 December, 18:13:50: "Go on.", and the model typed the word "password" into
# the password box of a real account and pressed Sign In.
_SECRET_BOX = re.compile(r"\W*(?:(?:enter|your|my|the|a|current|new|confirm|verify(?: new)?|re-?(?:enter|type))\s+)*pass(?:word|code|phrase)(?:\s+(?:field|box|input))?\W*(?:\(?required\)?\W*)?", re.I)
LEFT_TO_YOU = "I leave passwords to you. When you are in, say: go on."


def password_box(focus: dict | None, point: tuple[int, int] | None, name: str, controls: list[dict]) -> bool:
    """The letters would go into a password field. `focus`: what the client says has the keyboard; `point` and `name`:
    the last click. A password field is in no list of controls, so its label above the click tells of it."""
    if focus:
        role = str(focus.get("role") or "")
        if role == "AXSecureTextField" or role.startswith("AXText") and _SECRET_BOX.fullmatch(str(focus.get("title") or "")):
            return True
        if role.startswith("AXText") or role == "AXComboBox":
            return False  # the keyboard is in another box
    if name and _SECRET_BOX.fullmatch(name):
        return True
    if point is None:
        return False
    x, y = point
    for el in controls:
        if not all(isinstance(el.get(k), int) for k in ("x", "y", "w", "h")):
            continue
        said = str((el.get("value") if el.get("role") == "AXStaticText" else el.get("title") or el.get("label")) or "")
        if not _SECRET_BOX.fullmatch(said):
            continue
        if el.get("role") == "AXStaticText" and el["y"] - 8 <= y <= el["y"] + el["h"] + 45 and el["x"] - 30 <= x <= el["x"] + 500:
            return True
        if el.get("role") in ("AXTextField", "AXSecureTextField") and el["x"] <= x <= el["x"] + el["w"] and el["y"] <= y <= el["y"] + el["h"]:
            return True
    return False


def dictated(task: str, text: str) -> bool:
    """ "Type hunter2": the user's own words go where they say."""
    said = text.strip().lower()
    return len(said) >= 3 and said not in ("password", "your password", "yourpassword", "passcode") and said in task.lower() and re.search(r"\b(?:type|enter|put|write|input)\b", task, re.I) is not None


# Where Return only looks something up or goes to an address.
_LOOKS_UP = re.compile(r"\b(?:search|find|address|url|location|filter|go to|open quickly)\b", re.I)
_CHATS = re.compile(r"\b(?:messages|whatsapp|discord|slack|telegram|signal|messenger|teams|wechat|imessage)\b", re.I)


def return_sends(task: str, keys: set[str], focus: dict | None, app: str | None, browser: bool) -> str | None:
    """What Return alone would do although the user ruled it out: it sends a form from any of its one-line fields and boxes, and a
    message in a chat. 29 December: "fill out this form ... Don't send it", and Return in a tick box sent it."""
    what = next(iter(sorted(ruled_out(task) & {"send", "submit", "post", "publish", "buy", "order", "pay", "book"})), None)
    if what is None or not keys or not keys <= {"return", "enter", "space"}:
        return None
    role, name = (str((focus or {}).get(k) or "") for k in ("role", "title"))
    if role == "AXButton" and any(re.match(rf"\W*(?:{_BUTTONS[w]})\b", name, re.I) for w in ruled_out(task)):
        return what
    if keys == {"space"}:
        return None
    if _CHATS.search(app or ""):
        return None if role == "AXTextField" and _LOOKS_UP.search(name) else what
    if not browser or role in ("AXTextArea", "AXLink", "AXMenuItem", "AXPopUpButton") or _LOOKS_UP.search(name):
        return None  # a new line, or no field at all
    return what if role else None


def forbidden(task: str, names: list[str], keys: set[str] = frozenset()) -> str | None:
    """What the user ruled out that a click on a control with these names, or
    these keys pressed together, would do; None when it is fine."""
    names = [short for n in names if n and (short := _REST.sub("", n)) and len(short.split()) <= 4]
    if _NO_COOKIES.search(task) and any(_ACCEPT.match(n) for n in names):
        return "accept the cookies"
    for what in sorted(ruled_out(task)):
        # The button itself ("Send", "Send now"), not a title with the word in it.
        if any(re.match(rf"\W*(?:{_BUTTONS[what]})\b", n, re.I) for n in names):
            return what
        if what in ("send", "submit", "post") and keys >= {"cmd", "return"}:
            return what
    return None
