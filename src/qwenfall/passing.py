"""The page in one browser, opened in another: "open this link in Helium",
"move this page from Safari to Chrome".

22 December 2026: no rule read it, so the small model clicked about in
Helium's welcome pages. The browser in front gives the page's address through
Accessibility, and macOS opens it in the other one. No model, no picture, no
keys, and the clipboard stays as it is. The page stays open where it was.

  asked(text)          "helium", "helium from safari": where to, and from where
  change(want, front)  does it, and says what happened

The work is done in a process of its own (`python -m qwenfall.passing`), for
the reasons in placing.py.
"""

import json
import re
import subprocess
import sys
import time

from .placing import OPENS_S, PlacingError, _app, _done, _get, _put, _to_front, _wait, _window
from .wordings import _verb

TIMEOUT_S = 20

# ---------------------------------------------------------------- what is asked
#
# Not a list of phrases: 711 wordings by a local model had 293 of them. The browsers in the sentence are found, and
# which of them the page goes to. Every other word has to belong to such a request; one that does not ("bookmark",
# "Anna", "the first link") means that something else, or something more, is asked.


def _set(words: str) -> frozenset[str]:
    return frozenset(words.split())


_THING = _set("destination traffic experience page webpage site website link url address tab window article video post story thread blog view content session screen thing thingy stuff one information")
_PAGE = _set("page webpage site website url")  # "the page" is the one that is open; "the link" may be one on it
_THIS = _set("this that current active same my")
_BETWEEN = _set("this that the my a an current currently active open opened same specific particular exact very whole entire whatever web internet online browser browsing one existing loaded visible")
_OPENS = _set(
    "open opens opening reopen launch load loads loading show display view see run running start pull bring put get getting move send transfer switch take throw toss pop drop"
    " chuck dump slide shove flip fling blast fire boot shoot kick bounce snap flick hook stick slap push drag shift pass hand give carry relocate redirect transition transport"
    " migrate port route direct forward export convert swap change continue resume visit access use using go head jump hop navigate browse look watch read pick bump"
    " fetch grab copy duplicate replicate mirror make have want need set place plug hit beam yeet stream finish transferring moving switching sending putting bringing turn work"
    " appear pulled up rip flash displace snatch working hustle blitz paste assist needs check play zap ship dunk snag relay dispatch yank scoop cast gimme do accessed map"
)  # fmt: skip
_WISH = _set("want need like wanna gotta prefer love rather let lets")
_DONE = _set("opened moved loaded launched pulled transferred switched sent put shown displayed brought running")
_REST = _set(
    "i i'm i'd i've i'll we me you your it is it's that's what what's which where to in into onto on inside within with via through for from of out off over up across at by here there"
    " and so but can could would will may might be able possible please kindly just also too as well instead now right immediately quickly quick fast asap pronto hurry real really quickie"
    " go ahead do try trying think looking at viewing reading watching seeing visiting am was been already currently stop leave ditch quit"
    " hey yo hi ok okay alright yeah yes bro dude man bruh dear honey buddy dope cool sweet sure maybe actually basically again then's thanks thank much guys"
    " app application program software thing window called version environment copy new directly straight all's way over my i need how's about"
    " if mind don't wouldn't not be while rather than us let's help appreciate grateful sorry computer mac laptop assistant going live dearie specifically by opening hurry quick swiftly out"
)  # fmt: skip
_KNOWN = _THING | _BETWEEN | _OPENS | _WISH | _DONE | _REST
_APP = _set("browser app application program software computer mac laptop")
_INTO = _set("to into onto")
_IN = _set("in on with via through using inside within for at over")
_CALLS = _set("use open opens launch start make have let set fire boot run try want need prefer get load")
_TAKES = _set("take grab copy get fetch stop pull bring i'm")
_MAKERS = _set("google microsoft mozilla")
_EDITIONS = _set("browser canary beta dev developer edition nightly technology preview twilight")
_ASKS = re.compile(r"(?:is|are|was|does|do|did|has|have you|what|what's|which|where|how|why|who|when|should)\b")
_COURTESY = re.compile(
    r"\b(?:if (?:it is|it's|that's|that is) (?:ok|okay|alright|all right|possible|fine)(?: with you)?|if (?:you (?:can|could|would|please)|possible)"
    r"|(?:if you )?(?:don't|do not|wouldn't|would not) mind|(?:would|do|d') ?you mind|do me a (?:favor|solid) and|be (?:a dear|so kind|kind enough|nice enough)(?: (?:as|and))?(?: to)?"
    r"|(?:is|would) it (?:be )?(?:ok|okay|alright|all right|possible)(?: (?:if you(?: can| could)?|for you to|to))?|is there (?:any|a) (?:way|chance)(?: (?:that )?you can| to)?"
    r"|may i (?:ask|request)(?: that)?(?: you)?(?: to)?|(?:thank you|thanks)(?: (?:so|very) much| a lot| a bunch)?|as soon as (?:you can|possible)|real quick|right (?:now|away)|for a (?:sec|second|minute|moment)|i was wondering|i wonder|go ahead and)\b"
)
# What is open already: no verb, but which page is meant.
_IS_OPEN = re.compile(r"\b(?:(?:that |which )?(?:is|i have|i've got|i got|i have got)(?: currently| already| right now)? (?:open|opened|up)|that's (?:currently |already )?(?:open|up)|(?<=this )open(?= (?!in |on |with |up )[a-z])|(?<=my )open(?= [a-z])|currently open(?:ed)?)\b")


# With another browser in front, "turn it up in Zen" opened the page there (23 December): these say what the page or its
# video is to do. And "the page on the right" is not the one in use.
_NOT_OPENED = re.compile(
    r"\b(?:turn|turning|switch|switching|crank) (?:\w+ ){0,3}?(?:up|down|off|on)\b(?! to\b)|\b(?:start|starting|play|playing|begin) (?:\w+ ){0,2}?(?:over|again)\b|\bout of (?:it|this|that)\b"
    r"|\b(?:leave|leaving|keep|keeping|let) (?:it|this|that|the|my)\b|\b(?:set|change) (?:it|this|that) in\b|\b(?:page|link|tab|window|one|site|website) on the (?:left|right)\b"
)
_STOPS = re.compile(r"\b(?:stop|stopping|pause|quit|end|cancel|mute)\b")
_THERE = re.compile(r"\b(?:open|move|send|put|switch|load|show|use|bring|take|transfer|continue)\b")
_NO_VERB = re.compile(r"(?:ok |okay |and |just )*(?:this|that) (?:(?:web ?)?(?:page|site|website|link|tab|article|video) )?(?:in|with|using) (?:the )?<[^>]+>(?: (?:please|now|instead|browser))*")  # "this page in Safari please"


def _browsers(words: list[str], is_browser) -> list[str]:
    """The words, with each browser as one: "<google chrome>"."""
    out, i = [], 0
    while i < len(words):
        j = i + (words[i] in _MAKERS and i + 1 < len(words))
        if not is_browser(words[j]) or words[j] == "browser":
            out.append(words[i])
            i += 1
            continue
        end = j + 1
        while end < len(words) and words[end] in _EDITIONS:
            end += 1
        name = " ".join(w for w in words[i:end] if w != "browser")
        if not out or out[-1] != f"<{name}>":  # "in Arc, Arc"
            out.append(f"<{name}>")
        i = end
    return out


def _belongs(word: str) -> bool:
    return word in _KNOWN or word.startswith("<") or word.endswith("ing") and _verb(word[:-3]) in _OPENS


def _role(words: list[str], i: int) -> str:
    """What the browser at `i` is to the page: "from", "to" (surely), "in" (where to, or where it is), or ""."""
    k = i - 1
    while k >= 0 and words[k] in _BETWEEN | {"new"} and words[k] != "open":
        k -= 1
    before = words[k] if k >= 0 else ""
    after = next((w for w in words[i + 1 :] if w not in ("web", "internet", "online", "browser")), "")  # "this Safari web page"
    if before in ("from", "of", "leave", "ditch", "off", "not"):
        return "from"
    if before in _IN and k and words[k - 1] in ("is", "it's", "i'm", "that's", "stop"):
        return "from"  # "open this in Helium, it is in Safari", "stop using Safari"
    if before in _INTO:
        there = {"this", "my", "current"} & set(words[k + 1 : i]) and after in _THING - {"thing", "one", "window", "session"}
        return "from" if there else "to"  # "go to this Safari page using Helium"
    if before in _CALLS and after in ("one", "thing") and not {"this", "that", "my"} & set(words[k + 1 : i]):
        return "call"
    if before in _IN and not (before == "for" and k and words[k - 1] in ("safari", "link")):
        return "in"
    if after in _THING:
        return "from"  # "this Safari page", "move Safari page to ..."
    return "call" if before in _CALLS or before in ("called", "find") else ""


def _names_the_page(words: list[str]) -> bool:
    """ "This", "it", "the page", "what I'm looking at"; not "a page", "a new tab", "this browser"."""
    alone = len({w for w in words if w.startswith("<")}) == 1
    for i, w in enumerate(words):
        after, then = (words[i + 1 : i + 3] + ["", ""])[:2]
        if w in ("it", "what", "here") or w == "that's":
            return True
        if w in ("this", "that"):
            its_app = after in _APP and then not in _THING or after.startswith("<") and then in _APP | ({"window"} if alone else set())
            if not its_app and not (after.startswith("<") and then not in _THING | {"web"} and i and words[i - 1] in _INTO):
                return True
        elif w in _THIS | {"the"}:
            k = i + 1
            while k < len(words) and (words[k] in _BETWEEN or words[k].startswith("<")):
                k += 1
            if k < len(words) and words[k] in (_PAGE if w == "the" and alone and not {"open", "current", "active", "loaded", "visible"} & set(words[i:k]) else _THING - {"thing", "one", "stuff"}) and "new" not in words[i:k]:
                return True
        elif w in _PAGE and i and words[i - 1].startswith("<") and i + 1 < len(words):
            return True  # "move Safari page to Helium"
    return False


def asked(text: str, is_browser=lambda name: False, front: str = "") -> str | None:
    """Where a request sends the page that is open, "helium" or "helium from
    safari"; None when it is about something else: "open this link in a new
    tab", "put this in Notes". `front` is the app in front, when that is known: if it is
    no browser, "this link" is one in a message, perhaps."""
    if len(text) > 200:
        return None
    s = " ".join(re.sub(r"[^a-z0-9' ]+|\b(?:u+m+|u+h+|er+m*|like)\b(?<!'d like)(?<!would like)", " ", text.lower().replace("’", "'")).split())
    s = " ".join(_COURTESY.sub(" ", s).split())
    if _ASKS.match(s) or re.search(r"\b(?:look|looking) (?:(?:this|that|it) )?up\b", s) or re.search(
        r"\bcheck\b(?!.*\bout\b)|\b(?:link|url|address) (?:for|to|of) (?:the|this|that)\b|\bif\b|\bis already\b", s
    ):  # "send the link of the page", "see if it is open"
        return None
    words = _browsers([w.removesuffix("'s") if w not in ("it's", "that's", "what's", "let's") else w for w in s.split()], is_browser)
    at = [i for i, w in enumerate(words) if w.startswith("<")]
    names = list(dict.fromkeys(words[i].strip("<>") for i in at))
    if _NOT_OPENED.search(s) or len(names) == 1 and (stop := _STOPS.search(s)) and not _THERE.search(s, stop.end()):
        return None
    if not 1 <= len(names) <= 2 or any(not _belongs(w) for w in words):
        return None
    if any(w in ("not", "don't", "wouldn't") and not words[min(i + 1, len(words) - 1)].startswith("<") for i, w in enumerate(words)):
        return None  # "do not open this in Helium"; but "in Helium, not Chrome"

    # Something has to be asked for: "I have this page open in Helium" tells.
    plain = _browsers(_IS_OPEN.sub(" ", s).split(), is_browser)
    wish = any(w in _WISH for w in plain)
    if not (wish or any(w in _OPENS or w.endswith("ing") and _verb(w[:-3]) in _OPENS for w in plain) or re.match(r"(?:(?:yo|hey|quick|swiftly|just) )*<[^>]+> (?:this|that|it)\b", " ".join(words)) or _NO_VERB.fullmatch(" ".join(words)) and "?" not in text):
        return None
    if words[0] in ("i", "i'm", "i've", "we", "my") and not wish and not {"please", "can", "could", "but", "so"} & set(words):
        return None
    front = front.lower()
    if front and not is_browser(front) and "qwenfall" not in front and len(names) < 2 and not any(w in _PAGE | {"tab"} for w in words):
        return None
    straight = re.search(r"\b(?:open|view|load|show|launch)(?: up)? (?:in|with|using) (?:the )?<", " ".join(words))
    if not _names_the_page(words) and not straight:
        return None

    roles = {n: {_role(words, i) for i in at if words[i] == f"<{n}>"} for n in names}
    if len(names) == 1:
        name = names[0]
        if "from" in roles[name]:
            return None  # "open this Safari page": where?
        if {"copy", "duplicate"} & set(words) and "to" not in roles[name]:
            return None  # "copy the link in Safari"
        if {"read", "look", "watch", "check", "play"} & set(words) and not wish and (not front or name.split()[-1] in front):
            return None  # "read this page in Safari", which is there already
        return name
    first, second = names
    between = words[words.index(f"<{first}>") + 1 : words.index(f"<{second}>")]
    a, b = roles[first], roles[second]
    if between == ["and"]:
        return None  # in both
    if "from" in a and "from" in b:
        return None
    if "from" in a:
        return f"{second} from {first}"
    if "from" in b:
        return f"{first} from {second}"
    if "and" in between and a and not _TAKES & set(words[: words.index(f"<{first}>")]):
        return None  # "open this in Helium and open Safari": two things
    if "to" in a and "to" not in b or "call" in a and "in" in b:
        return f"{first} from {second}"
    return f"{second} from {first}"


def change(want: str, front: str = "", place: str = "") -> str:
    """Do it, with the page of the browser that `want` names or else of `front`, and put its window at `place`; what to tell the user."""
    to, _, source = want.partition(" from ")
    args = [sys.executable, "-m", "qwenfall.passing", to, source, front, *([place] if place else [])]
    try:
        done = subprocess.run(args, capture_output=True, text=True, timeout=TIMEOUT_S + (OPENS_S if place else 0))
        said = json.loads(done.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        raise PlacingError("The page could not be opened there. Try again.") from None
    if not said["ok"]:
        raise PlacingError(said["say"])
    return said["say"]


def with_place(text: str, place_of, is_browser, front: str = "") -> str | None:
    """ "Open this page in Zen and put it on the left half": "left zen", or "left zen from safari". "" for a page that goes
    nowhere, None when no page and place are asked for. `place_of` reads "put this window on the left half"."""
    words = re.sub(r"[^a-z0-9' ]+", " ", text.lower().replace("’", "'")).split()
    for i in range(2, len(words) - 1):
        before = words[i - 1] if words[i - 1] not in ("the", "my", *_MAKERS) else words[i - 2]
        if before not in _IN | _INTO or before in ("for", "at") or words[i] == "browser" or not is_browser(words[i]):
            continue
        tail = re.sub(rf"^(?:browser )?{_PUTS}", "", " ".join(words[i + 1 :]))
        if tail.startswith("window") or not (put := place_of("put this window " + tail)) or not put.startswith("window "):
            continue
        head = " ".join(words[: i + 1])
        if to := asked(head, is_browser, front):
            return f"{put.split(' ')[1]} {to}"
        return "" if {"this", "it", "that"} & set(words[:i]) else None
    return None


_PUTS = r"(?:(?:and|then) )*(?:(?:put|move|snap|place|stick|send|make|tile|have|get|set|shove|slide|dock) (?:it|that|this|that one|this one|(?:the|that|this|its) (?:window|page)) )?"

# ---------------------------------------------------------------- in the process of its own


def pick(name: str, installed: list[tuple[str, str]]) -> tuple[str, str] | None:
    """The browser called `name` among (its name, its path): "chrome" is
    Google Chrome, and not Google Chrome Canary; the one in Applications
    before a copy on a disk image."""
    low = re.sub(r" browser$", "", name.lower().strip())

    def fits(called):
        called = called.lower()
        return called == low or low in called.split() or called.startswith(low + " ") or called.endswith(" " + low)

    found = [b for b in installed if fits(b[0])]
    return min(found, key=lambda b: (len(b[0]), b[1].startswith("/Volumes/"), not b[1].startswith("/Applications/")), default=None)


def page_url(address) -> str | None:
    """An address that another browser can open: no start page, no settings."""
    address = str(address or "")
    return address if re.match(r"(?:https?|file)://.", address, re.I) else None


def _web_area(el, depth: int = 14):
    if _get(el, "AXRole") == "AXWebArea":
        return el
    if depth:
        for kid in (_get(el, "AXChildren") or [])[:60]:
            if (found := _web_area(kid, depth - 1)) is not None:
                return found
    return None


def _shows(window) -> str | None:
    """The address in this window. Chromium and Firefox say it at the window; Safari only at the page."""
    if url := page_url(_get(window, "AXDocument")):
        return url
    area = _web_area(window)
    return page_url(_get(area, "AXURL")) if area is not None else None


def _address(app) -> str | None:
    """The address of the page in the front window of a browser."""
    import ApplicationServices as AS

    el = AS.AXUIElementCreateApplication(app.processIdentifier())
    AS.AXUIElementSetMessagingTimeout(el, 3)
    window = _window(el)  # not Zen's small window of a video, which may be the one in use
    if window is None:
        return None

    return _wait(lambda: _shows(window), 1.5)  # WebKit lists nothing the first time that it is asked


def _path(app) -> str:
    url = app.bundleURL()
    return str(url.path()) if url is not None else ""


def open_browsers(front: str = "") -> tuple[list[tuple[str, str]], list]:
    """The browsers on this Mac, (name, path); and those that are open, the one
    whose window is furthest in front first, and `front` before them all."""
    import AppKit
    import Quartz

    space = AppKit.NSWorkspace.sharedWorkspace()
    paths = [str(u.path()) for u in space.URLsForApplicationsToOpenURL_(AppKit.NSURL.URLWithString_("https://example.com"))]
    installed = [(p.rsplit("/", 1)[-1].removesuffix(".app"), p) for p in paths]
    names = {called for called, _ in installed}
    running = {a.processIdentifier(): a for a in space.runningApplications() if a.activationPolicy() == 0 and (a.localizedName() in names or _path(a) in paths)}  # "Zen Browser.app" calls itself "Zen"
    seen = Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements, 0) or []
    order = [w.get("kCGWindowOwnerPID") for w in seen if w.get("kCGWindowLayer") == 0]
    browsers = sorted(running.values(), key=lambda a: order.index(a.processIdentifier()) if a.processIdentifier() in order else len(order))
    return installed, sorted(browsers, key=lambda a: a.localizedName() != front)


def on_top() -> str:
    """The browser whose window is furthest in front on the screen; "" when none shows one."""
    import Quartz

    seen = Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements, 0) or []
    shown = {w.get("kCGWindowOwnerPID") for w in seen if w.get("kCGWindowLayer") == 0 and w["kCGWindowBounds"]["Height"] >= 200}
    return next((a.localizedName() for a in open_browsers()[1] if a.processIdentifier() in shown), "")


def _place_it(name: str, url: str, place: str) -> str:
    """The window of `name` that has got the page, put at `place`; what was done, for the end of a sentence."""
    import ApplicationServices as AS
    import Foundation

    def got():
        # A process hears of a new app only when its run loop turns.
        Foundation.NSRunLoop.currentRunLoop().runUntilDate_(Foundation.NSDate.dateWithTimeIntervalSinceNow_(0.1))
        try:
            app = _app(name, "")
        except PlacingError:
            return None
        el = AS.AXUIElementCreateApplication(app.processIdentifier())
        AS.AXUIElementSetMessagingTimeout(el, 2)
        window = _window(el)
        same = window is not None and (_shows(window) or "").split("#")[0].rstrip("/") == url.split("#")[0].rstrip("/")
        return (app, el, window) if same else None

    # Only the window that shows this page: another one of that browser may be where the user wants it.
    if (found := _wait(got, OPENS_S - 8)) is None:
        return ", but its window did not show the page in time to be moved"
    app, el, window = found
    time.sleep(0.4)  # a new window may still go back to where the last one was
    try:
        sized = _put(window, place)
    except PlacingError:
        return ", but its window did not let itself be moved"
    _to_front(app, el)
    AS.AXUIElementPerformAction(window, "AXRaise")
    return f" and {_done(place)}" if sized or place != "fill" else ". Its window does not get any bigger than this"


def main(to: str, source: str = "", front: str = "", place: str = "") -> str:
    import ApplicationServices as AS

    if not AS.AXIsProcessTrusted():
        raise PlacingError("Allow Accessibility for QwenFall first: Settings > Permissions.")
    installed, browsers = open_browsers(front)
    target = pick(to, installed)
    if target is None:
        raise PlacingError(f"There is no browser called {to.title()} on this Mac.")
    if source:
        wanted = pick(source, [(a.localizedName(), "") for a in browsers])
        if wanted is None:
            raise PlacingError(f"{source.title()} is not open.")
        browsers = [a for a in browsers if a.localizedName() == wanted[0]]
    else:
        # Helium may be in front already: then the page of the browser behind it is meant.
        browsers = [a for a in browsers if a.localizedName() != target[0] and _path(a) != target[1]]
    if not browsers:
        raise PlacingError(f"No other browser is open to take the page from. {target[0]} is where it would go.")
    here = browsers[0].localizedName()
    url = _address(browsers[0])
    if url is None:
        raise PlacingError(f"{here} shows no web page that could be opened in {target[0]}.")
    if subprocess.run(["/usr/bin/open", "-a", target[1], url], capture_output=True, timeout=12).returncode:
        raise PlacingError(f"{target[0]} did not open the page.")
    return f"Opened the page from {here} in {target[0]}" + (_place_it(target[0], url, place) if place else "")


if __name__ == "__main__":
    try:
        out = {"ok": True, "say": main(*sys.argv[1:5])}
    except PlacingError as exc:
        out = {"ok": False, "say": str(exc)}
    print(json.dumps(out))
