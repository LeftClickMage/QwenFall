"""The video in a small window that stays on top: "play my video in picture in
picture mode", "put this video in PiP", "close picture in picture".

22 December 2026, the owner's wish. No browser has a key or a menu bar item
for it; what they all have is the menu of the video itself (right-click). That
one is opened through Accessibility, so the pointer stays where it is. A site
with a menu of its own (YouTube) shows that first, and the browser's at the
second time. No model and no picture of the screen is needed.

23 December: Zen and Firefox have a key for it instead, and list every button
of their small window (Close, Send back to tab, Play), so there the menu is
not needed (`_enter_gecko`, `_leave`).

  asked(text)          "play", "on", "back" or "close", and " in helium" after it
  change(want, front)  does it, and says what happened

The work is done in a process of its own (`python -m tantis.floating`), for
the reasons in placing.py.
"""

import json
import re
import subprocess
import sys
import time

from .act.quartz import OUR_TAG
from .engines import engine
from .passing import open_browsers, pick
from .placing import _COURTESY, PlacingError, _by_id, _get, _keys, _to_front, _wait
from .wordings import _verb

TIMEOUT_S = 25


# ---------------------------------------------------------------- what is asked
#
# As in placing.py and passing.py: no list of phrases. The name of the mode is found, and every other word has to
# belong to such a request ("take a picture", "the settings", "MrBeast" do not).


def _set(words: str) -> frozenset[str]:
    return frozenset(words.split())


# "Picture and picture" is how it is often said, and heard.
_MODE = re.compile(
    r"\b(?:pictures?|pic|pick|pitcher) (?:in|and|n|an|on|within|inside|into) (?:(?:a|an|the) )?(?:pictures?|pics?|pick|pitcher)\b(?: (?:in|and) (?:pictures?|pic)\b)?"
    r"|\bp i p\b|\bpip\b|\b(?:pep|pit|pipp|pips|pipe) (?=mode|view)"
)
# Not its name but what it is: only with a word about a video, too. "A separate window" is a new one of the browser,
# and the mini player is YouTube's own.
_OF_VIDEO = r"(?:video|videos|vid|movie|film|clip|show|episode|stream|livestream|lecture)"
_SAYS_VIDEO = re.compile(rf"\b(?:{_OF_VIDEO}|play|playing|watch|watching)\b")
_LITTLE = r"(?:small|smaller|little|tiny|mini|miniature|detached|pop up|pop out|popup|popout|floating|overlay)"
_SMALL = re.compile(
    rf"\bfloat(?:ing|s)?\b|\b{_LITTLE} (?:(?:{_LITTLE}|separate|corner|square|pop|video|movie|picture|playback|moving|screen) )*(?:window|box|view|screen|square|overlay|frame|display|bubble|popup|pop up|rectangle|mode)\b"
    rf"|\bpop (?:(?:this|the|that|my) )?(?:playing )?{_OF_VIDEO} out\b|\bpop out (?:this|the|that|my) {_OF_VIDEO}\b|\b{_OF_VIDEO} (?:(?:to )?(?:pop out|stays?|play(?:ing)?|always|show) )?on top of (?:everything|all|my|the|other)\b|\b{_OF_VIDEO} overlay\b"
)
_SMALL_ONE = re.compile(rf"\b{_LITTLE} (?:{_LITTLE} )*{_OF_VIDEO}\b")  # "close that little video"; but not "play the small video"
_TO_PAGE = re.compile(rf"\b(?:{_OF_VIDEO} (?:(?:to )?go )?back|return (?:(?:the|this|my) )?{_OF_VIDEO}|{_OF_VIDEO} to return) (?:to|on|onto|in|into) (?:(?:its|the|my|this) )?(?:(?:original|main|actual|very|own|full|normal|source|web) )*(?:page|tab|webpage|website|site)\b")
_VIDEO = _set("video videos vid clip movie film show episode song music playback stream livestream podcast youtube lecture tutorial lesson player content thing one footage media game match")
_DOES = _set(
    "play playing watch watching start run put place make have get set turn switch go enter activate enable use open launch show display bring pop move throw stick keep toggle engage trigger change convert float"
    " shrink minimize send drop pull push flip shift transfer transform view see resume continue begin initiate let give shove slap toss kick fire hit press do try stream pin need want like love prefer wanna gotta"
    " take slide swap transition snap detach apply execute allow leave load hop jump work bump chuck set fling pull zap crank select choose click invoke boot throwing swing utilize slip tuck dock gimme deploy project request blast implement grab detach stay stays float floats cast operate returning isolate"
)  # fmt: skip
_REST = _set(
    "i i'm i'd i've i'll me my mine we us you your it it's its that's this that these the a an is be am are was been what whatever which to into in inside on onto as with via through using for from of at by over up out and so then"
    " can could would will may might should able possible please kindly just only also too instead now immediately quickly quick fast asap hurry real really here there right still again back ahead away soon"
    " hey yo hi hello ok okay alright yeah yes bro dude man bruh dear honey buddy sweetie thanks thank much um uh like well maybe actually basically mode modes view window screen format feature function option setting style state form size"
    " floating small little tiny mini smaller pop popup corner overlay top always current currently active open opened running present web webpage page tab browser website site mac computer laptop computer's assistant siri tantis"
    " going sure make thingy stuff button icon whole entire own separate gonna got if when how's about let's help think could've way want's needed wanted want go one while moment second side everything other apps windows separate square box bubble frame corner display session original page its miniature detached overlay popup rectangle on top it'll everything's meanwhile available playback picture already flick ongoing down version"
)  # fmt: skip
_KNOWN = _VIDEO | _DOES | _REST
_CLOSES = _set("close closing hide dismiss remove kill shut stop end ending cancel rid delete clear ditch bin nix lose ax axe bust dump terminate suppress discard collapse erase abort scrap gone disappear closed ended stopped halt abandon release deselect")
_LEAVES = _set("off exit exiting leave leaving quit disable deactivate restore return undo normal regular original out back turning")
_DROPS = re.compile(r"\b(?:drop|zap|shove|toss|minimi[sz]e|cut|clean up|fold|trash|chuck) (?:the|that|this|my) (?:(?:small|little|tiny|floating) )*(?:video |movie )?(?:<mode>|window)|\b(?:minimi[sz]e|drop|zap) <mode>")
_ASKS = re.compile(r"(?:is|are|was|does|do (?=i|you|we|they)|did|has|what|what's|which|where|where's|how|why|who|when|should)\b(?! (?:i'm|i am) )")
# "... so I can take notes": why, not what.
_WHY = re.compile(r" (?:so (?:that )?(?:i|we|it|my|the)\b|because|cause|cuz|since|while|whilst|as i|in order to|to (?!(?:the|this|my|it|that|its|a|an|on|off|play|go|be|stay|start|float|show|pop|run|turn|open|stop|close|disappear|appear)\b)[a-z]+|i (?:have|need|want|got|gotta|am|must)\b|i'm\b|but i\b|and i\b).*$")
_NAMED = re.compile(r"\b(?:a|some|any|another|random) (?:[a-z]+ ){0,2}(?:video|movie|clip|show|film|episode|song|stream)\b(?! (?:window|player|mode|view|in a|overlay))")


# The small window itself, moved or made bigger (23 December: opened a second one); and a picture in a frame.
_ITS_SIZE = re.compile(
    rf"\b(?:make|move|drag|slide|shift|resize|nudge) (?:the|my|this|that) (?:{_MODE.pattern})(?: (?:window|video|player|box))? (?:\w+ ){{0,2}}(?:small|smaller|tiny|big|bigger|large|larger|wider|to|into|over|up|down|left|right)\b"
    r"|\bin (?:a|the|my) picture frame\b"
)


def _belongs(word: str) -> bool:
    if word in _KNOWN or word in _CLOSES or word in _LEAVES:
        return True
    stems = [_verb(word[:-3])] if word.endswith("ing") else [word[:-1], word[:-2]] if word.endswith("ed") else [word[:-1]] if word.endswith("s") else []
    return any(x in _DOES for x in stems)


def asked(text: str, is_browser=lambda name: False) -> str | None:
    """What a request wants with picture in picture: "play", "on", "back" (to
    its page) or "close", with " in safari" when a browser is named; None when
    it is about something else, a question or a video that has to be found."""
    if len(text) > 250:
        return None
    s = " ".join(re.sub(r"[^a-z0-9' ]+", " ", text.lower().replace("’", "'")).split())
    if not any(rx.search(s) for rx in (_MODE, _SMALL, _SMALL_ONE, _TO_PAGE)):
        return None
    if re.search(r"\bmini ?player\b", s) or _ITS_SIZE.search(s):
        return None  # YouTube's own
    s = " ".join(_COURTESY.sub(" ", re.sub(r"\b(?:u+m+|u+h+|er+m*)\b", " ", s)).split())
    s = re.sub(r"\b(?:i )?(?:don't|do not) (?:use|want|need|like)\b(?=.* (?:anymore|any more|any longer)$)|\bno more\b|\bdone with\b", "stop", s)
    s = re.sub(r" (?:anymore|any more|any longer)$", "", s)
    m = _MODE.search(s) or _TO_PAGE.search(s) or _SAYS_VIDEO.search(s) and _SMALL.search(s) or _SMALL_ONE.search(s)
    if not m or _ASKS.match(s) or _NAMED.search(s) or re.search(r"\b(?:not|don't|never|without|install)\b", s):
        return None
    at = max(m.end(), _SAYS_VIDEO.search(s).end() if m.re is _SMALL and " " in s[m.end() :] and not _SAYS_VIDEO.search(s[: m.end()]) else 0)
    s = s[:at] + _WHY.sub("", s[at:])
    drops, back = _DROPS.search(_MODE.sub("<mode>", s)), _TO_PAGE.search(s)
    words = _MODE.sub(" ", s).split()
    browsers = [w for w in words if is_browser(w) and w != "browser"]
    words = [w for w in words if w not in browsers and not (browsers and w in ("google", "microsoft", "mozilla"))]
    if len(set(browsers)) > 1 or not all(_belongs(w) for w in words):
        return None
    has = set(words)
    on = re.search(r"\bback (?:on|in|into|to)\b(?! (?:the|its|my) (?:page|tab|browser|website|site|normal))|\bon again\b", s)
    what = "play" if has & _set("play playing watch watching start resume continue begin stream") else "on"
    if back:
        what = "back"
    elif not on and (has & _CLOSES or drops or re.search(r"\bgo away\b|\boff (?:my|the) screen\b", s)):
        what = "close"
    elif not on and (has & (_LEAVES - {"back", "out", "original"}) or re.search(r"\bout of\b|\bback\b", s)):
        what = "back"
    if m.re is _SMALL_ONE and what not in ("close", "back"):
        return None
    return what + (f" in {browsers[0]}" if browsers else "")


def change(want: str, front: str = "") -> str:
    """Do it, in the browser that `want` names or else the nearest with a video; what to tell the user."""
    what, _, name = want.partition(" in ")
    args = [sys.executable, "-m", "tantis.floating", what, name, front]
    try:
        done = subprocess.run(args, capture_output=True, text=True, timeout=TIMEOUT_S)
        said = json.loads(done.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        raise PlacingError("Picture in picture did not work. Try again.") from None
    if not said["ok"]:
        raise PlacingError(said["say"])
    return said["say"]


# ---------------------------------------------------------------- in the process of its own

AGENT = "com.apple.PIPAgent"  # macOS shows the small window for Safari, and for apps such as TV
_SAFARIS = "WKMenuItemIdentifierTogglePictureInPicture"  # its item, in any language
_ITEM = re.compile(r"(?:enter |exit |start |stop |open |close |leave )?picture[- ]in[- ]picture", re.I)
_PLAYS = re.compile(r"\W*(play|pause)(?: (?:the )?video)?\W*(?:(?:\(?k\)?|keyboard shortcut.*)\W*)?", re.I)


def _all(el, depth: int = 70):
    yield el
    if depth:
        for kid in (_get(el, "AXChildren") or [])[:300]:
            yield from _all(kid, depth - 1)


def _page(window) -> list:
    """The elements of the pages in `window`, without the browser's own."""
    found, todo = [], [window]
    while todo:
        el = todo.pop()
        if _get(el, "AXRole") == "AXWebArea":
            found += _all(el)
        else:
            todo += list(_get(el, "AXChildren") or [])[::-1]
    return found


def _size(el) -> tuple[float, float]:
    import ApplicationServices as AS

    value = _get(el, "AXSize")
    size = AS.AXValueGetValue(value, AS.kAXValueCGSizeType, None)[1] if value is not None else None
    return (size.width, size.height) if size else (0, 0)


def rank(classes: list[str], name: str, width: float, height: float, leaf: bool) -> int:
    """How much something on a page looks like its video; 0 for not at all.
    Only Safari says which one it is."""
    if "html5-main-video" in classes:
        return 9  # YouTube's; without height until it starts
    if width < 200 or height < 110 or not 0.4 < width / height < 3:
        return 0
    words = " ".join([*classes, name]).lower()
    return (5 if "video" in words else 4 if "player" in words else 1) + leaf


def _videos(window) -> tuple[list, list]:
    """What may be the video on the page of `window`, the likeliest first; and the page's elements."""
    page = _page(window)
    if real := [e for e in page if _get(e, "AXSubrole") == "AXVideo"]:
        return sorted(real, key=lambda e: -_size(e)[0] * _size(e)[1])[:2], page
    found = []
    for e in page:
        classes = _get(e, "AXDOMClassList")
        if classes is None or _get(e, "AXRole") != "AXGroup":
            continue
        w, h = _size(e)
        if score := rank([str(c) for c in classes], str(_get(e, "AXDOMIdentifier") or ""), w, h, not _get(e, "AXChildren")):
            found.append((-score, -w * h, len(found), e))
    if _button(page)[0] is None:
        found = [f for f in found if f[0] <= -4]  # no player here: then no menu of some other block is opened either
    return [f[3] for f in sorted(found, key=lambda f: f[:3])][:4], page


def _menu(el):
    """The browser's menu that is open for `el`: a child of what is around it. A page's own menu has classes."""
    while el is not None and _get(el, "AXRole") != "AXApplication":
        for kid in _get(el, "AXChildren") or []:
            if _get(kid, "AXRole") == "AXMenu" and _get(kid, "AXDOMClassList") is None:
                return kid
        el = _get(el, "AXParent")
    return None


def _pip_item(video):
    """The item for picture in picture in the menu of `video`, which is left open; None, and no menu, when there is none."""
    import ApplicationServices as AS

    for seconds in (0.4, 0.8):  # the site's own menu first, then the browser's
        AS.AXUIElementPerformAction(video, "AXShowMenu")
        menu = _wait(lambda: _menu(video), seconds)
        if menu is None:
            continue
        for item in _get(menu, "AXChildren") or []:
            if (_get(item, "AXIdentifier") == _SAFARIS or _ITEM.fullmatch(str(_get(item, "AXTitle") or ""))) and _get(item, "AXEnabled"):
                return item
        AS.AXUIElementPerformAction(menu, "AXCancel")
        _wait(lambda: _menu(video) is None, 0.5)
        return None
    return None


def _button(page):
    """The player's button and whether the video plays; (None, None) when the page has none."""
    found = []
    for e in page:
        if _get(e, "AXRole") == "AXButton" and (m := _PLAYS.fullmatch(name := str(_get(e, "AXTitle") or _get(e, "AXDescription") or ""))):
            found.append(("k" not in name.lower(), len(found), e, m[1].lower() == "pause"))
    return min(found, key=lambda f: f[:2])[2:] if found else (None, None)


def _press(app, button):
    """Space on the page's button: Chromium says yes to AXPress, and does nothing."""
    import ApplicationServices as AS
    import Quartz

    AS.AXUIElementSetAttributeValue(button, "AXFocused", True)
    if _wait(lambda: _get(button, "AXFocused"), 0.6):
        for down in (True, False):
            event = Quartz.CGEventCreateKeyboardEvent(None, 49, down)
            Quartz.CGEventSetIntegerValueField(event, Quartz.kCGEventSourceUserData, OUR_TAG)
            Quartz.CGEventPostToPid(app.processIdentifier(), event)
            time.sleep(0.03)


def _small_windows() -> list[tuple[int, int]]:
    """The process and number of the windows above the others and below menus."""
    import Quartz

    seen = Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly, 0) or []
    return [(w["kCGWindowOwnerPID"], w["kCGWindowNumber"]) for w in seen if 0 < w.get("kCGWindowLayer", 0) < 20 and w["kCGWindowBounds"]["Height"] > 60]


def _agent_windows() -> list:
    """Those that macOS shows itself. By their process: that a new one runs, NSWorkspace would not say yet."""
    import AppKit
    import ApplicationServices as AS

    def is_agent(pid):
        app = AppKit.NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
        return app is not None and app.bundleIdentifier() == AGENT

    pids = dict.fromkeys(pid for pid, _ in _small_windows())
    return [w for pid in pids if is_agent(pid) for w in _get(AS.AXUIElementCreateApplication(pid), "AXWindows") or []]


def _own_windows(pid: int) -> list[int]:
    """Those of a Chromium browser."""
    return [number for owner, number in _small_windows() if owner == pid]


def _gecko_small(app) -> list:
    """The small windows of Zen or Firefox. Told by the button that sends the video back, as the title is translated."""
    import ApplicationServices as AS

    windows = _get(AS.AXUIElementCreateApplication(app.processIdentifier()), "AXWindows") or []
    return [w for w in windows if _by_id(w, "unpip") is not None]


def _toggle_key(app, window) -> None:
    """Option-Shift-Command-], the key of Zen and Firefox for picture in picture, for the video on the page in front."""
    import ApplicationServices as AS
    import Quartz

    el = AS.AXUIElementCreateApplication(app.processIdentifier())
    AS.AXUIElementPerformAction(window, "AXRaise")
    _to_front(app, el)
    if not _wait(lambda: _get(el, "AXFrontmost"), 1.5):
        raise PlacingError(f"{app.localizedName()} did not come to the front. Click its window, then say it again.")  # another app would get the key
    _keys(30, Quartz.kCGEventFlagMaskCommand | Quartz.kCGEventFlagMaskAlternate | Quartz.kCGEventFlagMaskShift)


def _enter_gecko(app, window, plays: bool) -> str | None:
    """As `_enter`, in Zen and Firefox."""
    import ApplicationServices as AS

    called = app.localizedName()
    button, running = _button(_page(window))
    if button is None:
        return None
    if _gecko_small(app):
        return f"The video in {called} is in picture in picture already"
    if plays and not running:
        AS.AXUIElementPerformAction(button, "AXPress")
        _wait(lambda: _button(_page(window))[1], 2.5)
    _toggle_key(app, window)
    if not (small := _wait(lambda: _gecko_small(app), 3)):
        raise PlacingError(f"{called} did not open picture in picture for this video.")
    if plays:
        _play_in(small)
    # The small window takes the keys here; the next request is about the page again.
    AS.AXUIElementPerformAction(window, "AXRaise")
    AS.AXUIElementSetAttributeValue(window, "AXMain", True)
    return f"{'Playing' if plays else 'Put'} the video from {called} in picture in picture"


def _standing(app) -> list:
    """The windows of an app with a page in them, the one in use first."""
    import ApplicationServices as AS

    el = AS.AXUIElementCreateApplication(app.processIdentifier())
    _get(el, "AXRole")  # Chromium lists its pages only once somebody has asked for this
    windows = [_get(el, "AXFocusedWindow"), _get(el, "AXMainWindow"), *(_get(el, "AXWindows") or [])]
    kept = []
    for w in windows:
        if w is not None and w not in kept and _get(w, "AXSubrole") == "AXStandardWindow" and not _get(w, "AXMinimized") and not _ITEM.fullmatch(str(_get(w, "AXTitle") or "")):
            kept.append(w)
    return kept


def _enter(app, window, plays: bool) -> str | None:
    """The video of `window` in a small window; None when it has no video that can."""
    import ApplicationServices as AS

    if engine(app.localizedName()) == "gecko":
        return _enter_gecko(app, window, plays)
    called = app.localizedName()
    videos, page = _videos(window)
    if not videos:
        return None
    button, running = _button(page)
    ran = running

    def start():
        nonlocal running
        _press(app, button)
        running = bool(_wait(lambda: _button(_page(window))[1], 2.5))
        return running

    if plays and button is not None and not running:
        start()  # first, as YouTube keeps a video that has not started off its page
    item = next((i for v in videos if (i := _pip_item(v)) is not None), None)
    if item is None and not plays and button is not None and not running and start():
        item = next((i for v in _videos(window)[0] if (i := _pip_item(v)) is not None), None)
    if item is None:
        if running and not ran:
            _press(app, _button(_page(window))[0])  # started for this, and to no use
        return None
    if str(_get(item, "AXTitle")).lower().startswith("exit") or _get(item, "AXMenuItemMarkChar"):
        AS.AXUIElementPerformAction(_get(item, "AXParent"), "AXCancel")
        return f"The video in {called} is in picture in picture already"
    webkit = _get(item, "AXIdentifier") == _SAFARIS
    AS.AXUIElementPerformAction(item, "AXPress")
    if not _wait(lambda: _agent_windows() if webkit else _own_windows(app.processIdentifier()), 3):
        raise PlacingError(f"{called} did not open picture in picture for this video.")
    if plays and webkit and not running:
        _play_in(_agent_windows())
    return f"{'Playing' if plays else 'Put'} the video from {called} in picture in picture"


def _play_in(windows):
    import ApplicationServices as AS

    for b in (e for w in windows for e in _all(w, 4)):
        if _get(b, "AXRole") == "AXButton" and str(_get(b, "AXDescription")).lower() == "play":
            AS.AXUIElementPerformAction(b, "AXPress")
            return


def _leave(what: str, browsers: list, named: bool = False) -> str:
    """Close the small window, or send the video back to its page. `named`: only that of `browsers`."""
    import ApplicationServices as AS

    done = "Closed picture in picture" if what == "close" else "Put the video back on its page"
    for w in _agent_windows() if not named or any(engine(a.localizedName()) == "webkit" for a in browsers) else []:
        buttons = [e for e in _all(w, 4) if _get(e, "AXRole") == "AXButton"]
        close = next((b for b in buttons if _get(b, "AXSubrole") == "AXCloseButton"), None)
        back = next((b for b in buttons if str(_get(b, "AXDescription")).lower() == "restore"), None)
        if (b := close if what == "close" else back or close) is not None:
            AS.AXUIElementPerformAction(b, "AXPress")
            return done
    for app in browsers:
        pid = app.processIdentifier()
        if engine(app.localizedName()) == "gecko":
            for w in _gecko_small(app):
                AS.AXUIElementPerformAction(_by_id(w, "close" if what == "close" else "unpip"), "AXPress")
                if _wait(lambda app=app: not _gecko_small(app), 2):
                    return done
            continue
        if not _own_windows(pid):
            continue
        # That window takes no press; the video's own item, which is ticked now, switches it off.
        for window in _standing(app):
            for video in _videos(window)[0]:
                if (item := _pip_item(video)) is None:
                    continue
                if _get(item, "AXMenuItemMarkChar"):
                    AS.AXUIElementPerformAction(item, "AXPress")
                    if _wait(lambda pid=pid: not _own_windows(pid), 2):
                        return done
                else:
                    AS.AXUIElementPerformAction(_get(item, "AXParent"), "AXCancel")
                break
        raise PlacingError(f"Its tab in {app.localizedName()} is not in front. Open that tab, or close the small window with its x.")
    raise PlacingError("No video is in picture in picture.")


def main(what: str, name: str = "", front: str = "") -> str:
    import ApplicationServices as AS

    if not AS.AXIsProcessTrusted():
        raise PlacingError("Allow Accessibility for Tantis first: Settings > Permissions.")
    AS.AXUIElementSetMessagingTimeout(AS.AXUIElementCreateSystemWide(), 3)
    browsers = open_browsers(front)[1]
    if name:
        wanted = pick(name, [(a.localizedName(), "") for a in browsers])
        if wanted is None:
            raise PlacingError(f"{name.title()} is not open.")
        browsers = [a for a in browsers if a.localizedName() == wanted[0]]
    if what in ("close", "back"):
        return _leave(what, browsers, bool(name))
    for app in browsers:
        for window in _standing(app):
            _wait(lambda window=window: _button(_page(window))[0] or _videos(window)[0], 1.2)  # not listed yet the first time that a browser is asked
            if said := _enter(app, window, what == "play"):
                return said
    where = " or ".join(dict.fromkeys(a.localizedName() for a in browsers))
    raise PlacingError(f"I see no video in {where} that can go in picture in picture. Open its tab first." if where else "No browser is open.")


if __name__ == "__main__":
    try:
        out = {"ok": True, "say": main(*sys.argv[1:4])}
    except PlacingError as exc:
        out = {"ok": False, "say": str(exc)}
    print(json.dumps(out))
