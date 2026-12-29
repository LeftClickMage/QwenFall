"""The tabs that Tantis opened to find something out, closed again when it has read them, and the user's own page back in front.

The owner, 28 December: "if the bot opens websites to do research, make the bot close the tabs after gathering all the info and
bring the user back to his original page (unless it still needs those tabs open)".

  same_page(a, b)  whether two addresses are the same page: the http or www of it, and what only follows the reader, do not count
  change(job)      closes them in a process of its own, as in tabbing.py; {"closed": how many, "left": how many are still there}

A tab is closed only when it is certain that it is one of them: its address is compared right before it goes. It begins with the
one in front, which has to be the last one that was opened. Is another page there, the user has gone elsewhere, and all stay as
they are. The last tab of a window that was there before stays too: the window would go with it. When in doubt it stays open.
Who opened what is kept in server/tidying.py.
"""

import json
import re
import subprocess
import sys
import time
from urllib.parse import parse_qsl, urlsplit

from . import fronting
from .engines import engine
from .passing import _shows
from .placing import PlacingError, _app, _every_tab, _get, _keys, _little, _sidebar_key, _to_front, _wait, _window
from .tabbing import _name
from .websites import is_results

TIMEOUT_S = 15
CLOSES_S = 2.0  # for one tab to be gone
_W = 13  # the key
# Says where the reader came from, not which page it is.
_FOLLOWS = re.compile(r"(?:utm_\w+|gclid|gbraid|wbraid|fbclid|msclkid|mc_[ce]id|igshid|srsltid|_ga|_gl|ref_src)$", re.I)
_RESULTS = ("q", "udm", "tbm", "start")  # of a page of results: Google adds a dozen more by itself


def _plain(address: str) -> tuple:
    try:
        u = urlsplit(address or "")
        host = (u.hostname or "").removeprefix("www.")
    except ValueError:
        return ()
    if u.scheme not in ("http", "https") or not host:
        return ()
    asks = [(k, v) for k, v in parse_qsl(u.query, keep_blank_values=True) if (k in _RESULTS if is_results(address) else not _FOLLOWS.match(k))]
    return host, u.path.rstrip("/"), tuple(sorted(asks))


def same_page(a: str, b: str) -> bool:
    return bool(_plain(a)) and _plain(a) == _plain(b)


def change(job: dict) -> dict:
    """`job`: the browser, the pages in the order in which they were opened, the numbers of the windows that were there before,
    where the user was, and `quiet` for no keys and nothing brought forward (after a stop)."""
    none = {"closed": 0, "left": len(job["pages"])}
    try:
        done = subprocess.run([sys.executable, "-m", "tantis.untab"], input=json.dumps(job), capture_output=True, text=True, timeout=TIMEOUT_S)
        said = json.loads(done.stdout)
        return {"closed": int(said["closed"]), "left": int(said["left"])}
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired):
        return none


# ---------------------------------------------------------------- in the process of its own


def _close_item(app_el):
    """What Command-W is in the File menu now ("Close Tab", in any language); None when it cannot be told."""
    menus = _get(_get(app_el, "AXMenuBar"), "AXChildren") or []
    found = [
        item
        for menu in menus[2:3]  # Apple, the app, File
        for sub in _get(menu, "AXChildren") or []
        for item in _get(sub, "AXChildren") or []
        if str(_get(item, "AXMenuItemCmdChar") or "").upper() == "W" and _get(item, "AXMenuItemCmdModifiers") == 0 and _get(item, "AXEnabled")
    ]
    return found[0] if len(found) == 1 else None


def _is_new(pid: int, window, before: list[int]) -> bool:
    """The window came with these pages. One that cannot be told apart counts as the user's."""
    title = " ".join(str(_get(window, "AXTitle") or "").split())
    same = [w for w in fronting.windows() if w.pid == pid and w.title == title]
    return bool(title) and len(same) == 1 and same[0].id not in before


class _Tidy:
    def __init__(self, job: dict):
        import ApplicationServices as AS

        self.AS, self.job, self.quiet = AS, job, bool(job.get("quiet"))
        self.pages, self.closed = list(job["pages"]), 0
        self.app = _app(job["browser"], "")
        self.el = AS.AXUIElementCreateApplication(self.app.processIdentifier())
        AS.AXUIElementSetMessagingTimeout(self.el, 3)
        self.gecko, self.slid = engine(self.app.localizedName() or job["browser"]) == "gecko", False
        self.ours = time.monotonic()  # our last key

    def touched(self) -> bool:
        """The user has typed or clicked since this began. Also when macOS does not say."""
        ago = fronting.touched_s()
        return ago is None or ago < time.monotonic() - self.ours - 0.2

    def fits(self, address: str | None):
        return next((p for p in reversed(self.pages) if any(same_page(address or "", a) for a in p["addresses"])), None)

    def row(self, window) -> list:
        tabs = _every_tab(window)
        if not tabs and self.gecko and not self.quiet and not self.slid and not _little(window) and _get(self.el, "AXFrontmost"):
            _sidebar_key()  # compact mode: the tabs are not listed until their sidebar shows
            self.slid = True
            tabs = _wait(lambda: _every_tab(window), 1.5) or []
            time.sleep(0.25)
            self.ours = time.monotonic()
        return tabs

    def selected(self, window, title: str, wanted) -> bool:
        """The one tab with this title, brought up. Two of them could be the user's: neither."""
        named = [t for t in self.row(window) if title and _name(t) == title]
        if len(named) != 1:
            return False
        self.AS.AXUIElementPerformAction(named[0], "AXPress")
        return bool(_wait(lambda: wanted(_shows(window)), 1.5))

    def close(self, window, address: str) -> bool:
        """The tab in front there, which shows `address`."""
        tabs = len(self.row(window))
        if tabs < 2 and not _is_new(self.app.processIdentifier(), window, self.job["windows"]):
            return False
        item = None if self.gecko else _close_item(self.el)
        if item is None and self.quiet:
            return False
        if self.touched() or not _get(self.el, "AXFrontmost") or _shows(window) != address:
            return False
        if item is not None:
            self.AS.AXUIElementPerformAction(item, "AXPress")
        else:
            import Quartz

            _keys(_W, Quartz.kCGEventFlagMaskCommand)
            self.ours = time.monotonic()
        return bool(_wait(lambda: len(_every_tab(window)) < tabs or window not in (_get(self.el, "AXWindows") or []), CLOSES_S))

    def run(self) -> dict:
        if not _get(self.el, "AXFrontmost"):
            if self.quiet or not self.job.get("raise"):
                return self.told()  # the user is in another app
            _to_front(self.app, self.el)
        window = _window(self.el)
        now = _wait(lambda: _shows(window), 1.5) if window is not None else None
        if now is None or self.fits(now) is not self.pages[-1]:
            return self.told()  # not where it ended: they have gone elsewhere, or the page has
        try:
            while self.pages and not self.touched():
                window = _window(self.el)
                now = _wait(lambda window=window: _shows(window), 0.6) if window is not None else None
                if now is None:
                    break
                page = self.fits(now)
                if page is None:  # the browser went to another tab: is one of them left in this window?
                    page = next((p for p in reversed(self.pages) if self.selected(window, p["title"], lambda a, p=p: self.fits(a) is p)), None)
                    if page is None:
                        break
                    now = _shows(window)
                if not self.close(window, now):
                    break
                self.pages.remove(page)
                self.closed += 1
            if self.closed and not self.touched():
                self.back()
            return self.told()
        finally:
            if self.slid and _get(self.el, "AXFrontmost") and (window := _window(self.el)) is not None and _every_tab(window):
                _sidebar_key()

    def back(self) -> None:
        """To where the user was: that tab, and the window it is in."""
        was, stay = self.job.get("origin") or {}, self.job.get("stay")
        window = _window(self.el)
        if was.get("address") and window is not None and not same_page(_shows(window) or "", was["address"]):
            self.selected(window, was.get("title", ""), lambda a: same_page(a or "", was["address"]))
        to = stay or was.get("window")
        if self.quiet or not to:
            return
        there = fronting.Window(**to)
        front = next(iter(fronting.windows()), None)
        if front is None or front.id != there.id:
            fronting.main(there)

    def told(self) -> dict:
        """Those that the user has closed by now are not open any more: they are not in the row of tabs."""
        window = _window(self.el)
        names = [_name(t) for t in _every_tab(window)] if window is not None else []
        gone = [p for p in self.pages if len(names) > 1 and p["title"] and p["title"] not in names]
        return {"closed": self.closed, "left": len(self.pages) - len(gone)}


def main(job: dict) -> dict:
    import ApplicationServices as AS

    if not AS.AXIsProcessTrusted():
        raise PlacingError("Allow Accessibility for Tantis first: Settings > Permissions.")
    tidy = _Tidy(job)
    try:
        return tidy.run()
    except PlacingError:  # what is closed is closed: only the way back failed
        return tidy.told()


if __name__ == "__main__":
    told = json.loads(sys.stdin.read())
    try:
        out = main(told)
    except PlacingError:
        out = {"closed": 0, "left": len(told["pages"])}
    print(json.dumps(out))
