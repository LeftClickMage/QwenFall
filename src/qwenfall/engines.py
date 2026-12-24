"""Which engine a browser is built on, and what differs between them.

23 December 2026, the owner: everything has to work in Safari and in Zen. The two are built on different engines
(WebKit, Gecko), and most differences belong to the engine and not to one browser. They are kept here, so that no
other module asks for a browser by its name.
"""

import re

from .commands import quote

_GECKO = re.compile(r"\b(?:firefox|zen|librewolf|waterfox|floorp)\b", re.I)
_WEBKIT = re.compile(r"\b(?:safari|orion|epiphany|gnome web)\b", re.I)


def engine(browser: str | None) -> str:
    """ "gecko" for Zen and Firefox, "webkit" for Safari and Orion, "chromium" for every other browser; "" without a name."""
    name = browser or ""
    return "gecko" if _GECKO.search(name) else "webkit" if _WEBKIT.search(name) else "chromium" if name else ""


def private_keys(browser: str | None, macos: bool) -> tuple[str, ...]:
    """A private window: Shift-P in Firefox's family, Shift-N in the others."""
    return ("cmd" if macos else "control", "shift", "p" if engine(browser) == "gecko" else "n")


def typed_open(browser: str | None, address: str) -> list[str] | None:
    """The lines that open `address` as a new tab of the window in front, or None where macOS can hand it over.

    Zen shows an address that comes from another app in a "little window" of its own, without tabs, unless its user
    chose otherwise (1.27.1: ZenSpaceRoutingManager, the default route). So it is typed there, like a person would.
    The space at the end keeps the address field from completing it to a longer one that was visited before."""
    if not re.search(r"\bzen\b", browser or "", re.I) or not address.startswith("http"):
        return None
    return ["press cmd+t", "type " + quote(address + " "), "press return"]
