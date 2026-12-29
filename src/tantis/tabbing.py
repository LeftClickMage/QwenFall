"""A tab that is open already, brought up by its name: "open the YouTube tab in Zen".

26 December: the small model clicked the top left corner of the screen for it and said that the tab was open.
The pressing is done in a process of its own, as in placing.py."""

import json
import re
import subprocess
import sys
import time

from .engines import engine
from .placing import TIMEOUT_S, PlacingError, _app, _get, _little, _sidebar_key, _tabs, _to_front, _wait, _window


def _name(tab) -> str:
    return " ".join(str(_get(tab, "AXTitle") or _get(tab, "AXDescription") or "").split())


def _fits(name: str, wanted: str) -> int:
    """3: the site's own part of the title ("Frogs of the Amazon - YouTube"), 1: a word of it, 0: not at all."""
    word = rf"(?<!\w){re.escape(wanted)}(?!\w)"
    if re.search(rf"(?:^|\s[-|\u2013\u2014\u00b7:]\s)(?:\(\d+\+?\)\s*)?{word}\s*(?:$|\s[-|\u2013\u2014])", name, re.I):
        return 3
    return int(bool(re.search(word, name, re.I)))


def pick(tabs: list, wanted: str):
    """The best one; of equals the open one, else the first."""
    rows = [(_fits(_name(t), wanted), bool(_get(t, "AXSelected") or _get(t, "AXValue") == 1), -i) for i, t in enumerate(tabs)]
    best = max(rows, default=(0, False, 0))
    return tabs[-best[2]] if best[0] == 3 else None  # a page that only speaks of the site is not its tab


def main(wanted: str, browser: str, front: str) -> str:
    import ApplicationServices as AS

    if not AS.AXIsProcessTrusted():
        raise PlacingError("Allow Accessibility for Tantis first: Settings > Permissions.")
    app = _app(browser, front)
    el, called = AS.AXUIElementCreateApplication(app.processIdentifier()), app.localizedName() or browser
    AS.AXUIElementSetMessagingTimeout(el, 3)
    if (window := _window(el)) is None:
        raise PlacingError(f"{called} shows no window.")
    gecko = engine(called) == "gecko"
    tabs, slid = _tabs(window, gecko), False
    _to_front(app, el)
    AS.AXUIElementPerformAction(window, "AXRaise")
    if not tabs and gecko and not _little(window) and _get(el, "AXFrontmost"):
        _sidebar_key()  # compact mode: the tabs are not listed until their sidebar shows
        tabs, slid = _wait(lambda: _tabs(window, gecko), 1.5) or [], True
        time.sleep(0.25)
    try:
        if (tab := pick(tabs, wanted)) is None:
            raise PlacingError(f"I see no {wanted} tab in {called}.")
        name = _name(tab)

        def shown():
            return _get(tab, "AXSelected") or _get(tab, "AXValue") == 1

        if not shown():
            AS.AXUIElementPerformAction(tab, "AXPress")
            if not _wait(shown, 1.5):
                raise PlacingError(f"{called} did not switch to the tab \u201c{name[:60]}\u201d. Click it once.")
        return f"Opened the tab \u201c{name[:60]}\u201d"
    finally:
        if slid and tabs and _get(el, "AXFrontmost"):
            _sidebar_key()


def change(wanted: str, browser: str, front: str) -> str:
    """Bring that tab up; what to tell the user."""
    try:
        done = subprocess.run([sys.executable, "-m", "tantis.tabbing", wanted, browser, front], capture_output=True, text=True, timeout=TIMEOUT_S)
        said = json.loads(done.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        raise PlacingError("The tab did not come up. Try again.") from None
    if not said["ok"]:
        raise PlacingError(said["say"])
    return said["say"]


if __name__ == "__main__":
    try:
        out = {"ok": True, "say": main(*sys.argv[1:4])}
    except PlacingError as exc:
        out = {"ok": False, "say": str(exc)}
    print(json.dumps(out))
