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
