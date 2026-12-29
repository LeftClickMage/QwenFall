"""Keys that browsers and macOS have for things that were left to the model (28 December): the address bar, history,
reader view, printing, a screenshot, locking the screen.

Only whole requests match. Where an engine has no key for a thing, nothing matches and the old way runs. None of these
deletes, sends or shuts anything down: printing and a screenshot of a region still wait for the user.
"""

from __future__ import annotations

import re

from .engines import engine

_THE = r"(?:(?:the|my|this)\s+)?"
# name: (only in a browser, what is said, keys by engine; "" is every browser, or macOS itself)
_KEYS: dict[str, tuple[bool, str, dict[str, tuple[str, ...]]]] = {
    "address_bar": (True, rf"(?:(?:go|jump)\s+to|focus(?:\s+on)?|select|highlight|click(?:\s+(?:on|in))?)\s+{_THE}(?:address|url)\s+bar", {"": ("cmd", "l")}),
    "history": (True, rf"(?:open|show(?:\s+me)?|view|pull\s+up|bring\s+up|go\s+to)\s+{_THE}(?:(?:browser|browsing)\s+)?history", {"gecko": ("cmd", "shift", "h"), "webkit": ("cmd", "y"), "chromium": ("cmd", "y")}),
    "print": (True, r"print\s+(?:this|the|that)\s+(?:web\s*)?(?:page|tab|website)", {"": ("cmd", "p")}),
    "reader": (
        True,
        rf"(?:(?:open|show(?:\s+me)?|turn\s+(?:on|off)|enter|exit|leave|close|switch\s+(?:to|on|off)|use|activate|enable|disable|toggle|put\s+(?:this|the)\s+page\s+in(?:to)?)\s+)?{_THE}reader\s+(?:view|mode)",
        {"gecko": ("cmd", "alt", "r"), "webkit": ("cmd", "shift", "r")},
    ),
    "screenshot": (False, r"(?:take|grab|capture)\s+(?:a\s+|another\s+)?(?:screen\s?shot|screen\s+capture)(?:\s+of\s+(?:(?:the|my)\s+)?(?:(?:whole|entire|full)\s+)?screen)?|screen\s?shot\s+(?:the|my|this)\s+(?:whole\s+|entire\s+)?screen", {"": ("cmd", "shift", "3")}),
    "screenshot_area": (
        False,
        r"(?:take|grab|capture)\s+(?:a\s+)?screen\s?shot\s+of\s+(?:(?:a|an|the)\s+)?(?:(?:selected\s+)?(?:region|area|selection)|(?:a\s+)?part\s+of\s+(?:the|my)\s+screen)"
        r"|(?:take|grab|capture)\s+(?:a\s+)?(?:partial|region|area|selection)\s+screen\s?shot|screen\s?shot\s+(?:a\s+)?(?:region|area|selection|part\s+of\s+(?:the|my)\s+screen)",
        {"": ("cmd", "shift", "4")},
    ),
    "lock": (False, r"lock\s+(?:(?:the|my|this)\s+)?(?:screen|mac|computer|macbook|laptop)(?:\s+screen)?", {"": ("cmd", "control", "q")}),
}  # fmt: skip
_RULES = {name: re.compile(said, re.I) for name, (_, said, _keys) in _KEYS.items()}


def asked(said: str, app: str | None, browser: bool) -> tuple[str, ...]:
    """The keys for `said` (without politeness) on a Mac, with `app` in front; () when nothing here is meant."""
    said = " ".join(said.strip(" .!?").split())
    name = next((name for name, rx in _RULES.items() if rx.fullmatch(said)), "")
    return keys(name, app, browser)


def keys(name: str, app: str | None, browser: bool) -> tuple[str, ...]:
    """The keys of one thing of _KEYS here; () where there are none."""
    if name not in _KEYS:
        return ()
    in_browser, _, by_engine = _KEYS[name]
    if not in_browser:
        return by_engine[""]
    return by_engine.get(engine(app), by_engine.get("", ())) if browser else ()
