""" "Open the tab that has a playing video", "show me the playing video": the tab that plays, wherever it is.

26 December: "Open the tab that has a playing video" was searched for on YouTube, and another video opened.

  asked(text)      Playing(browser) or None; every other word has to belong to such a request
  now()            what macOS says is playing (or paused last), as its media controls in the menu bar show it
  change(browser)  brings that tab up, in a process of its own as in tabbing.py; what to tell the user

A browser does not say which of its tabs plays, but macOS knows the title, and the tab has it, too. That title stays on this
Mac and is not logged.
"""

import json
import re
import subprocess
import sys
import time
from dataclasses import dataclass

from .engines import engine
from .here import _WISH, _plain
from .placing import PlacingError, _by_id, _get, _little, _sidebar_key, _tabs, _to_front, _wait
from .site_tab import _APPS, _WHERE
from .wordings import casual, trimmed

ASK_S, TIMEOUT_S = 2, 20

# ---------------------------------------------------------------- what is asked
_THINGS = r"(?:tabs?|windows?|pages?|browser)"
_MEDIA = r"(?:videos?|vids?|clips?|movies?|songs?|music|podcasts?|streams?|youtube)"
_SOUND = r"(?:noises?|sounds?|audio|music)"
_ON = re.compile(  # that it plays
    rf"\bplaying\b|\bplays\b|\bmaking (?:\w+ ){{0,3}}?{_SOUND}\b|\b{_SOUND} (?:is |that is |that's )?coming (?:from|out)\b|\b(?:with|has|have|got|having) (?:the |some |a )?{_SOUND}(?: on| in it)?\b", re.I
)
_WATCHED = re.compile(r"\b(?:watching|listening to)\b", re.I)  # only for a tab: "the video I was watching" may be closed by now
_WHAT = re.compile(rf"\b{_THINGS}\b|\b(?:the|that|this|my) (?:\w+ ){{0,3}}?{_MEDIA}\b|\b(?:whatever|whichever|what|what's|where|where's)\b", re.I)
_VERBS = "open opens opening bring go going get show take navigate head hop jump switch swap change flip return see view find locate pull pop focus select put display activate reveal give surface raise"
_VERB = re.compile(rf"\b(?:{_VERBS.replace(' ', '|')})\b", re.I)
_WHERE_IS = re.compile(rf"(?:(?:in |on )?(?:which|what) {_THINGS}\b|(?:where|where's)\b)", re.I)  # "which tab is playing"
_OTHER_ASK = re.compile(r"(?:is|are|was|were|do|does|did|has|have|should|why|how|when|who|what|what's)\b", re.I)
_NOT = re.compile(r"\b(?:not|no|never|without|every|all of|both|\w+n't|dont|isnt|new|another)\b(?! idea)", re.I)
_START = re.compile(rf"\b(?:get|start|keep|set|make|have)\b (?:\w+ ){{0,3}}?{_MEDIA} (?:\w+ )?playing\b", re.I)  # "get the video playing": play it
_KNOWN = frozenset(
    f"{_VERBS} tab tabs window windows page browser video videos vid vids clip clips movie song songs music podcast stream youtube media one thing player"
    " playing plays making noise noises sound sounds audio coming watching listening"
    " i i'm i'd i'll me my we us you it it's its the a an that that's this which what what's whatever whichever where where's is are was has have having got had with of"
    " to into in inside on at from for so and then by up back out over just only also now currently right quickly quick fast real really away still already actively moment"
    " front forward foreground background somewhere screen app site can could would will please kindly like love want need wanna gotta let let's hey yo hi ok okay well um uh again somehow"
    " some any all much there here currently-playing be able mind thanks thank".split()
)


@dataclass(frozen=True)
class Playing:
    browser: str = ""  # the one that is named


def asked(text: str) -> Playing | None:
    """As it is said, else without "yo so like can u"."""
    return _asked(text) or _asked(casual(text))


def _asked(text: str) -> Playing | None:
    said = trimmed(_WISH.sub(" ", _plain(text).replace("-", " ")))
    said = re.sub(r"\bgoogle chrome\b", "Chrome", said, flags=re.I)
    if not said or len(said) > 160 or '"' in said or _NOT.search(said):
        return None
    tab = re.search(rf"\b{_THINGS}\b", said, re.I)
    if not _ON.search(said) and not (tab and _WATCHED.search(_plain(text))) or not _WHAT.search(said):
        return None
    if not tab and _START.search(said):
        return None
    where = _WHERE_IS.match(said)
    if not where and (_OTHER_ASK.match(said) or not _VERB.search(said)):
        return None  # "is the video playing", "the video is playing"
    apps = {_APPS[(m["a"] or m["b"] or m["c"]).lower()] for m in _WHERE.finditer(said)}
    if len(apps) > 1:
        return None
    rest = _WHERE.sub(" ", said)
    # A single letter is a slip of the tongue: "a playing w video".
    if any(w not in _KNOWN and len(w) > 1 for w in re.findall(r"[a-z0-9']+", rest.lower())):
        return None
    return Playing(next(iter(apps), ""))


# ---------------------------------------------------------------- what plays
_SCRIPT = """function run() {
  ObjC.import('Foundation')
  $.NSBundle.bundleWithPath('/System/Library/PrivateFrameworks/MediaRemote.framework/').load
  const R = $.NSClassFromString('MRNowPlayingRequest'), s = v => { const u = ObjC.unwrap(v); return typeof u === 'string' ? u : '' }
  const path = R.localNowPlayingPlayerPath, item = R.localNowPlayingItem
  if (path.isNil() || item.isNil()) return 'null'
  const c = path.client, info = item.nowPlayingInfo, get = k => info.isNil() ? '' : s(info.valueForKey('kMRMediaRemoteNowPlayingInfo' + k))
  return JSON.stringify({bundle: s(c.parentApplicationBundleIdentifier) || s(c.bundleIdentifier), app: s(c.displayName), title: get('Title'), artist: get('Artist'), playing: !!R.localIsPlaying})
}"""


@dataclass(frozen=True)
class Now:
    app: str  # as it calls itself
    bundle: str  # of the browser, also where a helper of its own plays (Safari)
    title: str
    artist: str
    playing: bool  # False: paused


def now() -> Now | None:
    """What plays, or was paused last; None when nothing did, or macOS does not say."""
    try:
        done = subprocess.run(["/usr/bin/osascript", "-l", "JavaScript", "-e", _SCRIPT], capture_output=True, text=True, timeout=ASK_S)
        got = json.loads(done.stdout)
        if done.returncode or not isinstance(got, dict) or not got["bundle"]:
            return None
        return Now(got["app"], got["bundle"], " ".join(got["title"].split()), " ".join(got["artist"].split()), got["playing"] is True)
    except (OSError, ValueError, KeyError, AttributeError, subprocess.TimeoutExpired):
        return None


# ---------------------------------------------------------------- its tab
def _clean(name) -> str:
    """Without what stands before a title: "(3) ", a sign that it plays."""
    said = " ".join(str(name or "").replace("\u200e", "").split())
    return re.sub(r"^(?:\(\d+\+?\)\s*|[\u25b6\u25ba\u23f8\u266a\u266b\U0001f50a\U0001f507]\ufe0f?\s*)+", "", said)


def fits(name, now: Now) -> int:
    """3: the title and the site after it ("Frogs - YouTube"), 2: a title that was cut, or with its artist, 1: the title and
    more ("Frogs | Part 2 - YouTube"), 0: another page."""
    low, title = _clean(name).lower(), _clean(now.title).lower()
    if not low or not title:
        return 0
    if low == title or low.startswith(title) and re.fullmatch(r"(?:\s+[-\u2013\u2014]\s+[^-\u2013\u2014|]{1,30}){1,2}", low[len(title) :]):
        return 3
    if m := re.match(r"(.{12,}?)\s*(?:\u2026|\.\.\.)", low):
        if title.startswith(m[1]):
            return 2
    if now.artist and low.startswith(title) and re.search(rf"(?<!\w){re.escape(now.artist.lower())}(?!\w)", low[len(title) :]):
        return 2
    return int(len(title) >= 4 and low.startswith(title) and re.match(r"\s*[-\u2013\u2014|\u00b7\u2022:(]", low[len(title) :]) is not None)


def _best(items: list, now: Now):
    """The one with that title. One that only begins like it counts when no other does."""
    rows = [(fits(_name(i), now), i) for i in items]
    top = max((n for n, _ in rows), default=0)
    best = [i for n, i in rows if n == top]
    return best[0] if top > 1 or top == 1 and len(best) == 1 else None


def _name(el) -> str:
    return " ".join(str(_get(el, "AXTitle") or _get(el, "AXDescription") or "").split())


def _running(now: Now):
    import AppKit

    apps = [a for a in AppKit.NSWorkspace.sharedWorkspace().runningApplications() if a.activationPolicy() == 0]
    return next((a for a in apps if a.bundleIdentifier() == now.bundle), None)


def show(now: Now | None, browser: str = "") -> str:
    """Bring it up; what to tell the user."""
    import ApplicationServices as AS

    from .instant import is_browser

    if not AS.AXIsProcessTrusted():
        raise PlacingError("Allow Accessibility for Tantis first: Settings > Permissions.")
    if now is None or (app := _running(now)) is None:
        raise PlacingError("Nothing is playing right now.")
    called = app.localizedName() or now.app or "The app"
    if browser and browser.lower() != called.lower():
        raise PlacingError(f"Nothing is playing in {browser}. It is {called} that {'plays' if now.playing else 'played last'}.")
    el = AS.AXUIElementCreateApplication(app.processIdentifier())
    AS.AXUIElementSetMessagingTimeout(el, 3)
    if not is_browser(called):
        _to_front(app, el)
        return f"Opened {called}"
    # The small window of a video, and Zen's for a page from another app, have no tabs.
    windows = [w for w in _get(el, "AXWindows") or [] if _get(w, "AXSubrole") == "AXStandardWindow" and _by_id(w, "unpip") is None]
    before = next((w for w in windows if not _get(w, "AXMinimized")), None)

    def raised(window) -> bool:
        if _get(window, "AXMinimized"):
            AS.AXUIElementSetAttributeValue(window, "AXMinimized", False)
            _wait(lambda: not _get(window, "AXMinimized"), 2)
        _to_front(app, el)
        AS.AXUIElementPerformAction(window, "AXRaise")
        return bool(_wait(lambda: _get(el, "AXFocusedWindow") == window, 1.0))

    def pressed(window, tab) -> str:
        """`window` is in front already."""
        name = _name(tab)

        def shown():
            return _get(tab, "AXSelected") or _get(tab, "AXValue") == 1

        if not shown():
            AS.AXUIElementPerformAction(tab, "AXPress")
            if not _wait(shown, 1.5):
                raise PlacingError(f"{called} did not switch to the tab \u201c{name[:60]}\u201d. Click it once.")
        return f"Opened the tab \u201c{_clean(name)[:60]}\u201d"

    if (window := _best(windows, now)) is not None and fits(_name(window), now) > 1:  # it is the tab in front there
        raised(window)
        return f"Opened the tab \u201c{_clean(now.title)[:60]}\u201d"
    gecko = engine(called) == "gecko"
    rows = [(window, tab) for window in windows for tab in _tabs(window, gecko)]
    if (tab := _best([t for _, t in rows], now)) is not None:
        window = next(w for w, t in rows if t is tab)
        raised(window)
        return pressed(window, tab)
    if window is not None:
        raised(window)
        return f"Opened the tab \u201c{_clean(_name(window))[:60]}\u201d"
    if gecko:  # compact mode: the tabs are not listed until their sidebar shows
        listed = [w for w, _ in rows]
        for window in windows:
            if any(w is window for w in listed) or _get(window, "AXMinimized") or _little(window) or not raised(window) or not _get(el, "AXFrontmost"):
                continue
            _sidebar_key()
            tabs = _wait(lambda window=window: _tabs(window, gecko), 1.5) or []
            time.sleep(0.25)
            try:
                if (tab := _best(tabs, now)) is not None:
                    return pressed(window, tab)
            finally:
                if tabs and _get(el, "AXFrontmost"):
                    _sidebar_key()
        if before is not None:
            raised(before)  # as it was
    raise PlacingError(f"{called} {'is playing' if now.playing else 'played last'}, but I cannot tell in which tab.")


def main(browser: str = "") -> str:
    return show(now(), browser)


def change(browser: str = "") -> str:
    """Bring the tab that plays up; what to tell the user."""
    try:
        done = subprocess.run([sys.executable, "-m", "tantis.playing", browser], capture_output=True, text=True, timeout=TIMEOUT_S)
        said = json.loads(done.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        raise PlacingError("The tab did not come up. Try again.") from None
    if not said["ok"]:
        raise PlacingError(said["say"])
    return said["say"]


if __name__ == "__main__":
    try:
        out = {"ok": True, "say": main(*sys.argv[1:2])}
    except PlacingError as exc:
        out = {"ok": False, "say": str(exc)}
    print(json.dumps(out))
