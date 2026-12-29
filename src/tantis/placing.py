"""Windows and tabs put in their place: "move this window to the left side of
my screen", "put this Safari tab on the right half", "maximize this window".

22 December 2026: nothing here could move a window, so the small model looked
for a "tab menu button" that no browser has, and clicked about for 45 s. macOS
does it when asked, through Accessibility, which the brain has from the app
that starts it. No model and no picture of the screen is needed.

  asked(text)          "tab left", "window right Safari", "open right Notes": what, where, whose
  change(want, front)  does it, and says what happened

"Page left zen" is a page for another browser, whose window goes there (passing.py). A tab leaves its window by the app's own menu, "Move Tab to New Window". The
work is done in a process of its own (`python -m tantis.placing`): one that
runs for days is not told when a screen is plugged in or another app comes
to the front.
"""

import json
import re
import subprocess
import sys
import time
from pathlib import Path

from .act.quartz import OUR_TAG
from .engines import engine
from .wordings import _verb

TIMEOUT_S = 12
OPENS_S = 20  # how long an app may take to show its first window
OWN_ID = "ai.tantis.app"

# Where: x, y, width and height, as parts of the screen without menu bar and Dock.
PLACES = {
    "left": (0, 0, 0.5, 1), "right": (0.5, 0, 0.5, 1), "top": (0, 0, 1, 0.5), "bottom": (0, 0.5, 1, 0.5),
    "top-left": (0, 0, 0.5, 0.5), "top-right": (0.5, 0, 0.5, 0.5),
    "bottom-left": (0, 0.5, 0.5, 0.5), "bottom-right": (0.5, 0.5, 0.5, 0.5), "fill": (0, 0, 1, 1),
    "left-third": (0, 0, 1 / 3, 1), "middle-third": (1 / 3, 0, 1 / 3, 1), "right-third": (2 / 3, 0, 1 / 3, 1), "left-two-thirds": (0, 0, 2 / 3, 1), "right-two-thirds": (1 / 3, 0, 2 / 3, 1),
}  # fmt: skip
# Where the window stands decides: in the middle at its size, or larger and smaller around its own middle.
SIZES = {"center": (1, 1), "bigger": (1.25, 1.25), "smaller": (0.8, 0.8), "much-bigger": (1.6, 1.6), "much-smaller": (0.6, 0.6), "wider": (1.25, 1), "narrower": (0.8, 1), "taller": (1, 1.25), "shorter": (1, 0.8)}
_CALLED = {"top": "top half", "bottom": "bottom half", "left": "left half", "right": "right half"}

# ---------------------------------------------------------------- what is asked
#
# Not a list of phrases: that had a third of what a local model came up with (22 December). The place is found, then
# what is to go there; every other word has to belong to such a request, or something else is asked ("the picture",
# "the other monitor", "a bit smaller").


def _set(words: str) -> frozenset[str]:
    return frozenset(words.split())


_MOVE = _set(
    "move put place snap tile dock send shift slide drag push throw get bring set stick position reposition resize have make take grab arrange align relocate locate pin park tuck"
    " settle lock fit toss shove bump pop anchor stash clamp lay layout drop swing nudge flip pull stow mount fix nest plant hang attach assign scoot squeeze slap chuck kick"
    " switch change adjust navigate transfer keep leave expand enlarge stretch scale extend fill cover occupy use maximize maximise grow blow zip slam fling plop sling whip"
    " jam wedge rest confine restrict direct guide go sit show appear live want need like give let split tuck orient situate deposit spread run display span hog blast crank rip dump occupies extract land partition slot stage slam yank whack shoot yeet sit isolate detach aside convert become organize load find stay"
)  # fmt: skip
_REST = _set(
    "i i'm i'd i've me my we us you your it it's its this that these the a an thing one what whatever to into onto in on at of over up down across by for with from off out so and then"
    " can could would will may might should be able possible please kindly just only also too instead now immediately quickly quick fast asap hurry real really here there all"
    " is are am been was want wanna need like love prefer gotta let's hey yo hi ok okay alright yeah yes bro dude man dear honey thanks thank much help try trying maybe actually"
    " window windows app application program browser tab view screen display monitor desktop laptop mac macbook computer web page own new separate standalone alone solo itself single"
    " active current currently front frontmost foremost focused present same specific particular whole entire full exact exactly directly straight neatly nicely completely entirely fully"
    " way side space area part position spot place size big large mode moved placed positioned snapped docked put set shifted maximized expanded resized sized located aligned"
    " moving placing putting going make sure pretty somewhere go ahead mind hand more room work see better as must turn windowed box thingy little away very really super turned independent pane workspace available state foreground using edges view software location sure size ensure possibly"
)  # fmt: skip
_KNOWN = _MOVE | _REST
_MAKERS = _set("google microsoft apple")
_A_WORD = _set(
    "word message mail preview terminal book books music news numbers rectangle pages games clock console fusion journal contacts magnifier dictionary shortcuts blender rust maps photos stocks chess grapher weather"
)  # "this word", "the rectangle": no app
_MINE = _set("mail music news photos stocks maps contacts books")  # "my mail" is the app
_NO_APP = _set("screenshot apps home phone activate deactivate idle tips")  # apps, too, but hardly ever meant
_ASKS = re.compile(r"(?:is|are|was|does|do|did|has|what|what's|which|where|where's|how|why|who|when|should)\b(?! (?:i'm|i am|i see|is (?:in front|open|on (?:my|the) screen)))")
_COURTESY = re.compile(
    r"\b(?:if (?:it is|it's|that's|that is) (?:ok|okay|alright|all right|possible|fine)(?: with you)?|if (?:you (?:can|could|would|please)|possible)"
    r"|(?:if you )?(?:don't|do not|wouldn't|would not) mind|(?:would|do|d') ?you mind|would you(?=$)|do me a (?:favor|solid) and|be (?:a dear|so kind|kind enough|nice enough)(?: (?:as|and))?(?: to)?"
    r"|(?:is|would) it (?:be )?(?:ok|okay|alright|all right|possible)(?: (?:if you(?: can| could)?|for you to|to))?|is there (?:any|a) (?:way|chance)(?: (?:that )?you can| to)?"
    r"|(?:can|may|could) i (?:ask|request|have you|get you)(?: that)?(?: you)?(?: to)?|(?:thank you|thanks)(?: (?:so|very) much| a lot| a bunch)?|as soon as (?:you can|possible)|real quick"
    r"|i was wondering|i wonder|i think|for a (?:sec|second|minute|moment)|all the way|right (?:now|away|here|there|this second)|right(?= (?:in|on|into|onto|at|over|up|to) )|you know)\b"
)
# Which window: the one in front, in many words. Not a place ("the window on top").
_FRONT = re.compile(
    r"\b(window|app|tab|program|whatever|what|thing) (?:(?:that |which )?(?:is|i have)? ?(?:currently |right now )?(?:in (?:the )?(?:front|focus|view|use|foreground)(?: of me)?|on top|on (?:my|the) screen|open|active|(?<=is )up|selected|focused)(?: (?:now|currently))?"
    r"|(?:that )?(?:i'm|i am|i see|i was)(?: currently)?(?: (?:using|on|in|looking at|working (?:on|in|with)|viewing|reading|seeing))?)(?= |$)"
)
_SCREEN = r"(?:screen|display|monitor|desktop|laptop|mac|macbook|computer|workspace)"
_OF_SCREEN = rf"(?: (?:of|on|in) (?:(?:my|the|this) )?(?:(?:whole|entire|mac|computer|laptop|macbook) )?{_SCREEN})"
_PART = r"(?:(?:side|pane|panel|half|edge|part|corner|section|portion|area|region|quarter|quadrant|position|spot|space)\b)"
_SMALL_SCREEN = rf"(?: (?:{_SCREEN})(?: {_PART})?)?"
_CORNERS = re.compile(
    rf"\b(?P<h4>left|right)(?: hand)? (?:corner|side) (?:at|on|in|down at|up at) the (?P<v4>top|bottom)\b(?P<screen4>{_OF_SCREEN}?)|\b(?P<v5>down|up) (?P<h5>left|right)\b(?! (?:side|half))"
    rf"|\b(?:corner (?P<v6>down|up)(?: there)?|(?P<v7>down|up) (?:in|at) the corner|corner (?P<v8>down|up) there) (?:on|to|at) the (?P<h6>left|right)\b(?: side)?(?P<screen6>{_OF_SCREEN}?)|"
    rf"\b(?:{_PART} (?:(?:at|in|on|to|of|down|up|over|by) )?(?:the )?)?(?:(?P<v>top|upper|bottom|lower)(?:most)? ?(?:and |on the |to the )?(?P<h>left|right)(?:most)?|(?P<h2>left|right) (?P<v2>top|upper|bottom|lower)(?= |$))(?: hand)?(?: (?P<half>{_PART}))?(?P<screen>{_OF_SCREEN}|{_SMALL_SCREEN})"
    rf"|\b(?:corner )?(?P<v3>down|up) (?:and )?(?:(?:over )?(?:to|on|in|at) the )(?P<h3>left|right)(?! (?:side|half))(?: corner)?(?P<screen3>{_OF_SCREEN}?)"
)
_SIDES = re.compile(rf"\b(?P<side>left|right|top|bottom|upper|lower)(?:most)?(?: hand)?(?: (?P<half>{_PART}))?(?P<screen>{_OF_SCREEN}|{_SMALL_SCREEN})")
_WHOLE = r"(?:(?:whole|entire|full|all|total|complete)(?: of)?(?: (?:the|my))?)"
_FILLS = re.compile(
    rf"\bmaximi[sz](?:ed?|ing)\b(?: (?:to|in) (?:full|maximum|max) (?:size|screen))?|\bmax(?:imum)? ?(?:out|size|it)?\b"
    rf"|\b(?:fill|fills|filling|cover|covers|occupy|occupies|take up|takes up|take over|fit|use|span)(?: up)? (?:(?:all|the|my|of|up) )*(?:{_WHOLE} )?(?:{_SCREEN}|everything|(?:available )?space)(?! (?:with )?{_PART})"
    rf"|\bfull ?(?:screen|size)\b(?: mode)?|\b{_WHOLE} (?:{_SCREEN}|space)\b|\bas (?:big|large|wide) as (?:possible|it (?:goes|gets|can(?: be| go| get)?)|you can(?: make it)?)|\bto fit (?:the|my) {_SCREEN}\b"
)


_HUGE = re.compile(r"\b(?:huge|massive|giant|gigantic|enormous)\b|\b(?:big|biggest|large|largest)(?: as possible| size| mode)?\b|\bblow\b(?=.* up\b)")  # of a window; "blow this up" is a picture, perhaps


# Why, not what: "... to the left so I can see my notes" moved Notes (23 December).
_WHY = re.compile(r" (?:so (?:that )?(?:i|we) (?:can|could|have)|because|since|cause|cuz|while i|in order to|to (?:see|read|watch|compare|work on|make room for))\b.*$")
_NOT_FULL = re.compile(r"\b(?:out of|exit|leave|stop|end|quit|no longer|not|off) (?:the |this |that )?(?:full ?(?:screen|size)|maximi[sz]ed)\b|\bun ?(?:maximi[sz]e|full ?screen)\b|\bfull ?screen off\b")
# "A little to the left", "too big": no half of the screen, and not all of it.
_A_BIT = re.compile(r"\b(?:a (?:little|bit|tad|touch|smidge)|slightly|an inch|too (?:big|large|huge|wide))\b")
_MANY = re.compile(r"\b(?:all|both|every|each|two|three|other|another) (?:of )?(?:(?:the|my|these|those|open|other|safari|browser) )*windows?\b")  # one window is moved here


class PlacingError(RuntimeError):
    """It could not be moved; the message is for the user."""


# "Open Notes and move it to the right". Only then is an app opened that is not (the owner, 22 December).
_OPENING = re.compile(
    r"(?<!the )(?<!my )(?<!this )(?<!is )(?<!currently )(?<!already )(?<!that's )(?<!it's )\b(?:(?:open|launch|start|activate)(?:ed|d|ing|s)?|run|(?:fire|firing|boot|booting|pull|pulling|bring|bringing)(?= up\b| (?:the |my )?[a-z]+(?: [a-z]+)? up\b)|get(?= (?:[a-z]+ ){1,4}(?:open|running|going|started)\b))\b"
)
_TO_OPEN = _set("open opened opening opens launch launched launching start started starting fire firing boot booting once after when loads loaded ready running going get activate activated")
_FOLDERS = ("/Applications", "/System/Applications", "~/Applications")
_seen: tuple[float, dict[str, str]] = (0.0, {})


def installed() -> dict[str, str]:
    """The apps on this Mac, by what they are called: "microsoft word" and "word" -> its path."""
    global _seen
    if sys.platform != "darwin":
        return {}
    if _seen[1] and time.monotonic() - _seen[0] < 60:
        return _seen[1]
    found: dict[str, str] = {}
    for folder in _FOLDERS:
        root = Path(folder).expanduser()
        for path in sorted([*root.glob("*.app"), *root.glob("*/*.app")], key=lambda p: (len(p.parts), len(p.name))):
            full = path.name.removesuffix(".app").lower()
            short = re.sub(r"^(?:microsoft|google|adobe|apple|davinci) |\.us$| (?:20\d\d|\d+)$", "", re.sub(r" (?:20\d\d|\d+)$", "", full))
            for name in (full, short):
                found.setdefault(name, str(path))
    found["finder"] = "/System/Library/CoreServices/Finder.app"
    _seen = time.monotonic(), found
    return found


def _belongs(word: str) -> bool:
    """In the vocabulary, in any form: "placing", "goes", "situated"."""
    if word in _KNOWN:
        return True
    stems = [_verb(word[:-3])] if word.endswith("ing") else [word[:-1], word[:-2]] if word.endswith(("es", "ed")) else [word[:-1]] if word.endswith("s") else []
    return any(x in _MOVE for x in stems)


def _app_in(words: list[str], is_app) -> tuple[str | None, list[str]]:
    """The app that is named, "" for none and None for two of them; and the other words."""
    if (found := _apps_in(words, is_app)) is None:
        return None, words
    names = found[0]
    return (names[0] if names else "") if len(set(names)) < 2 else None, [w for w in found[1] if w != "@"]


def _apps_in(words: list[str], is_app) -> tuple[list[str], list[str]] | None:
    """The apps that are named, and the words with "@" for each; None when one may be something else ("my mail")."""
    names, left, i = [], [], 0
    while i < len(words):
        for n in range(min(4, len(words) - i), 0, -1):
            name = " ".join(words[i : i + n])
            if name != "edge" and is_app(name):
                break
        else:
            left.append(words[i])
            i += 1
            continue
        before, after = words[i - 1] if i else "", words[i + n] if i + n < len(words) else ""
        if name in _NO_APP and after not in ("window", "app", "application", "program"):
            left += words[i : i + n]
            i += n
            continue
        if (name in _A_WORD and before in ("this", "that", "a", "these", *(() if name in _MINE else ("my", "the")))) and after not in ("window", "app", "application", "program"):
            return None
        if left and left[-1] in _MAKERS:
            left.pop()
        names.append(name)
        left.append("@")
        i += n
    return names, left


# "Move this page to the bottom left" (22 December): the browser's window. Only as what is moved, never as where:
# "go to the bottom of this page" scrolls, "put the logo at the top right of the page" is a document's.
_PAGE = re.compile(
    r"(?<!\bof )(?<!\bon )(?<!\bin )(?<!\bat )(?<!\bto )(?<!\bfrom )(?<!\binto )\b(?:this|the|my|that)(?: (?:whole|entire|current|open))? (?:web ?|internet |browser )?(?:page|site|website)\b"
    r"(?! (?:number|break|border|title|up\b(?! (?:to|in|at|on)\b)|down\b(?! (?:to|in|at|on|into)\b)|before|after|behind|between)\b)"
)
_NOT_MOVED = re.compile(r"^(?:please )?go\b(?! (?:ahead|on and)\b)|\b(?:turn|navigate|read|find out|scale|stretch|extend|zoom|expand|enlarge|adjust the size)\b")


def _page_and_place(text: str, browsing: bool) -> str | None:
    """ "Open this page in Zen on the left half": two things, of which only the window was seen (23 December)."""
    from .instant import is_browser
    from .passing import with_place

    return with_place(text, asked, is_browser, "" if browsing else "another app")


# "Go to the top in Zen" is about what the window shows, not about the window.
_WITHIN = re.compile(r"\b(?:(?:go|jump|scroll|get|skip|take me|bring me|get me|back)(?: (?:back|up|down|over|right|all the way))* to|show(?: me)?|see|read) the (?:very )?(?:top|bottom|left|right|end)\b(?! (?:of (?:my|the) screen\b))")
_HALF = re.compile(r"\bhalf (?:of )?(?:the |my |a )?screen (?:(?:on|to|at) (?:the |my )?)?(left|right)\b(?: side)?")  # "half the screen on the left"


def asked(text: str, is_app=lambda name: False, browsing: bool = False) -> str | None:
    """What a request moves, where to and whose it is: "tab left", "window
    top-right Notes"; None when it is about something else. It has to say
    "window" or an app's name (the owner, 22 December), or "tab" and a part of
    the screen: "put this on the left" may be a picture. `is_app` says whether
    a name is an app's, `browsing` that a browser is in front: there "this
    page" is its window."""
    if len(text) > 200:
        return None
    if (page := _page_and_place(text, browsing)) is not None:
        return page and f"page {page}" or None
    s = " ".join(re.sub(r"[^a-z0-9' ]+|\b(?:u+m+|u+h+|er+m*)\b|(?<!would )(?<!'d )(?<!i )\blike\b", " ", text.lower().replace("’", "'")).split())
    s = re.sub(r"\bnot the (?:whole |entire )?window\b", " ", s)
    s = re.sub(r"\b(?:two|too) (?=the (?:left|right|top|bottom|upper|lower)\b)", "to ", s)  # as it is heard
    s = _HALF.sub(r"\1 half of the screen", s)
    s = re.sub(r"^window (?=to (?:the )?(?:left|right|top|bottom)\b|(?:top|bottom|upper|lower) (?:left|right)\b)(?!.* of (?!(?:my |the )?(?:screen|display|monitor)\b))", "move this window ", s)
    if (m := _WHY.search(s)) and any(rx.search(s[: m.start()]) for rx in (_CORNERS, _SIDES, _FILLS)):
        s = s[: m.start()]
    s = " ".join(_COURTESY.sub(" ", s).split())
    if "tab" not in s.split() and s.endswith(" on top"):
        return None  # above the others
    if _NOT_FULL.search(s) or _MANY.search(s) or _A_BIT.search(s):
        return None
    if not s or _ASKS.match(s) or re.search(r"\b(?:the|my) dock\b|\btabs\b|\b(?:switch|go|jump|flip|hop|get|take me|move|back) (?:over )?to (?:the|my) (?:tab|window|app)\b|\b(?:left|right|top|bottom|upper|lower) (?:window|tab|app|one)\b", s):
        return None  # "the left tab": another one
    s = re.sub(r"\b(\w+(?: \w+){1,2}) \1\b", r"\1", s)  # "this page, this page to the left"
    paged = browsing and _PAGE.search(s) is not None and not _NOT_MOVED.search(s)
    if paged:
        s = _PAGE.sub("this window", s, count=1)
        if re.search(r"\b(?:page|site|website|document|pdf)\b", s):
            return None
    s = re.sub(r"\bzoom (?=this window|the window|this app)", "expand ", s)
    opens, whole = bool(_OPENING.search(s)), s
    s = " ".join(_FRONT.sub(r"\1 front", s).split())

    among = re.search(r"\b(?:left|right)(?:most)? (?:position|spot|space|part|edge)\b", s)  # of the row of tabs
    places, sure, screen = set(), False, False
    for rx in (_CORNERS, _SIDES):
        for m in rx.finditer(s):
            g = m.groupdict()
            if rx is _CORNERS:
                v, h = (next(g[k] for k in sorted(g) if k[0] == c and g[k]) for c in "vh")
                v = {"down": "bottom", "up": "top"}.get(v, v)
                places.add(f"{v}-{h}".replace("upper", "top").replace("lower", "bottom"))
            else:
                places.add(g["side"].replace("upper", "top").replace("lower", "bottom"))
            sure |= bool(g["half"]) or rx is _CORNERS
            screen |= any((g[k] or "").strip() for k in g if k.startswith("screen")) or g["half"] in ("half", "quarter", "quadrant")
        s = rx.sub(" ", s)
    corners = [p for p in places if "-" in p]
    places = {p for p in places if "-" in p or not any(p in c.split("-") for c in corners)}  # "top right corner, right"
    fills = bool(_FILLS.search(s))
    screen |= bool(re.search(r"\bsplit (?:the |my )?screen\b", s))
    huge = not fills and not places and bool(_HUGE.search(s))
    fills |= huge
    s = _HUGE.sub(" ", _FILLS.sub(" ", s)) if fills else s
    if len(places) + fills != 1 or paged and (fills or places <= {"top", "bottom"} and not (sure or screen)):
        return None  # "move this page to the bottom" scrolls
    place = "fill" if fills else places.pop()

    name, words = _app_in(s.split(), is_app)
    if name:  # "the open Notes window" is one, too
        words = [w for w in words if w not in _TO_OPEN and not (opens and w == "up")]
    if name is None or not all(_belongs(w) for w in words):
        return None
    if name and re.search(r"\bthis (?:window|tab|app)\b", s) and not re.search(rf"\b(?:of|from|in) {re.escape(name)}\b|\b{re.escape(name)} (?:window|tab|app)\b", s):
        return None  # "to see my email in Notes, move this window ...": which of them?
    if name and not opens and re.search(
        rf"\b(?:left|right|top|bottom|side|half|corner) of (?:the |my )?{re.escape(name)}\b|(?<!on )(?<!to )(?<!in )\bthe (?:top |bottom |upper |lower )?(?:left|right) {re.escape(name)}\b"
        rf"|\b(?:use|find) (?:the |my )?{re.escape(name)}\b(?! (?:window|app|program|and)\b)", whole
    ):  # fmt: skip
        return None  # "to the left of Notes" is a place beside it; "find Notes in the top left corner", "use the calculator on the left"
    if name and not opens and _WITHIN.search(whole) and re.search(rf"\b(?:in|on|inside|within|of) (?:the |my )?{re.escape(name)}\b", whole):
        return None
    if name == "zoom" and re.search(r"\bzoom (?:in|out|this|it|that)\b", s):
        return None
    has = set(words)
    if opens and name:
        if has & {"new", "tab"} or not (fills or sure or screen or has & (_MOVE - {"go", "show", "get"})):
            return None  # "open a new Notes window ..."; "open Messages on the left" may be on the page
        return f"open {place} {name}"
    tab = "tab" in has
    window = bool(name) or bool(has & {"window", "windows", "app", "application", "program", "browser"})
    if huge and (tab or not window):
        return None
    if not (tab or window):
        return None  # "put this on the left", "go to the left", "top right"
    moves = bool(has & _MOVE) or fills
    here = "this" in has and (window or tab)
    if not moves and not (name and (sure or screen or "-" in place) or here and (sure or screen or "to" in has) or (window or tab) and screen):
        return None  # "the window on the right side"; but "Notes, right half"
    if tab:
        own = has & {"window", "own", "alone", "solo", "itself", "standalone", "separate", "single"}
        if place in ("left", "right") and not (sure and not among or screen or own):
            return None  # "move this tab to the left": among the tabs, perhaps
    return f"{'tab' if tab else 'window'} {place} {name}".strip()


def rect_in(place: str, x: float, y: float, w: float, h: float) -> tuple[float, float, float, float]:
    """The place in a screen whose free part is x, y, w, h."""
    px, py, pw, ph = PLACES[place]
    return x + round(w * px), y + round(h * py), round(w * pw), round(h * ph)


def _cap(name: str) -> str:
    """As the app writes itself: "textedit" is TextEdit."""
    name = Path(installed()[name]).stem if name in installed() else name
    return " ".join(w[:1].upper() + w[1:] for w in name.split())


def change(want: str, front: str = "") -> str:
    """Do it, in the app that `want` names or else in `front`; what to tell the user."""
    what, place, *name = want.split(" ", 2)
    if what == "page":
        to, _, source = name[0].partition(" from ")
        if source or f" {to} " not in f" {front.lower()} ":
            from . import passing

            return passing.change(name[0], front, place)
        what = "window"  # it is in that browser already
    if what == "pair":
        a, b = name[0].split(" | ")
        change(f"open left {a}", front)
        change(f"open right {b}", front)
        return f"Put {_cap(a)} on the left and {_cap(b)} on the right"
    if (what, place) == ("hide", "desk"):
        subprocess.run(["/usr/bin/open", "-a", "Mission Control", "--args", "1"], capture_output=True, timeout=10)
        return "Showed the desktop. Say it again and the windows come back"
    args = [sys.executable, "-m", "tantis.placing", what, place, name[0] if name else "", front]
    try:
        done = subprocess.run(args, capture_output=True, text=True, timeout=TIMEOUT_S + (OPENS_S if what == "open" else 8 if what == "tab" else 0))
        said = json.loads(done.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        raise PlacingError(f"The {'window' if what == 'open' else what} could not be moved. Try again.") from None
    if not said["ok"]:
        raise PlacingError(said["say"])
    return said["say"]


# ---------------------------------------------------------------- in the process of its own


def _get(el, name):
    import ApplicationServices as AS

    err, value = AS.AXUIElementCopyAttributeValue(el, name, None)
    return value if err == 0 else None


def _wait(ready, seconds: float):
    """What `ready` gives as soon as it gives something, or None."""
    until = time.monotonic() + seconds
    while True:
        if got := ready():
            return got
        if time.monotonic() > until:
            return None
        time.sleep(0.05)


def _app(name: str, front: str):
    """The app that is meant: by its name or process number, else the one in front."""
    import AppKit
    import Quartz

    space = AppKit.NSWorkspace.sharedWorkspace()
    apps = [a for a in space.runningApplications() if a.activationPolicy() == 0 and a.bundleIdentifier() != OWN_ID]

    def named(wanted):
        """By what it calls itself or by its file: Visual Studio Code calls itself "Code", Zoom "zoom.us"."""
        low = wanted.lower().strip()
        short = low.removesuffix(" browser") or low
        path = installed().get(low)

        def fits(a):
            """How well, the least the best: "chrome" is Google Chrome, and not Google Chrome Canary."""
            url = a.bundleURL()
            file = str(url.path()) if url is not None else ""
            names = {(a.localizedName() or "").lower(), file.rsplit("/", 1)[-1].removesuffix(".app").lower()}
            if low in names or low == str(a.processIdentifier()):
                return 0
            if path and file == path or short in names:
                return 1
            return min((len(n) + 1 for n in names if f" {low} " in f" {n} "), default=None)

        found = [(score, not a.isActive(), i) for i, a in enumerate(apps) if (score := fits(a)) is not None]
        return apps[min(found)[2]] if found else None  # of two with one name, the one in use

    if name:
        if app := named(name):
            return app
        raise PlacingError(f"{name[:1].upper() + name[1:]} is not open.")
    if front and (app := named(front)):
        return app
    now = space.frontmostApplication()
    if now is not None and any(a.processIdentifier() == now.processIdentifier() for a in apps):
        return now
    # Tantis's own box is in front: the app whose window is the next one down.
    seen = Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements, 0) or []
    for w in seen:
        if w.get("kCGWindowLayer") == 0 and (app := next((a for a in apps if a.processIdentifier() == w.get("kCGWindowOwnerPID")), None)):
            return app
    raise PlacingError("There is no window to move.")


def _opened(name: str) -> None:
    """The app called `name`, opened, or in front if it was open; back once it shows a window."""
    import ApplicationServices as AS
    import Foundation

    path = installed().get(name) or next((p for n, p in installed().items() if f" {name} " in f" {n} "), None)
    if path is None:
        raise PlacingError(f"There is no app called {name[:1].upper() + name[1:]} on this Mac.")
    if subprocess.run(["/usr/bin/open", path], capture_output=True, timeout=10).returncode:
        raise PlacingError(f"{name[:1].upper() + name[1:]} did not open.")

    def shows():
        # A process hears of a new app only when its run loop turns.
        Foundation.NSRunLoop.currentRunLoop().runUntilDate_(Foundation.NSDate.dateWithTimeIntervalSinceNow_(0.1))
        try:
            app = _app(name, "")
        except PlacingError:
            return None
        el = AS.AXUIElementCreateApplication(app.processIdentifier())
        AS.AXUIElementSetMessagingTimeout(el, 2)
        return _window(el)

    if _wait(shows, OPENS_S - 4) is None:
        raise PlacingError(f"{name[:1].upper() + name[1:]} is open, but it shows no window to move yet.")
    time.sleep(0.4)  # many put their first window back where it was


def _by_id(window, name: str):
    """The button with this id in a small window of Zen or Firefox; not looked for in a window with a page."""
    if _get(window, "AXDocument") and str(_get(window, "AXDocument")).startswith("http"):
        return None
    todo = [(window, 0)]
    while todo:
        el, depth = todo.pop()
        if _get(el, "AXRole") == "AXButton" and _get(el, "AXDOMIdentifier") == name:
            return el
        if depth < 5 and _get(el, "AXRole") not in ("AXWebArea", "AXScrollArea", "AXToolbar"):
            todo += [(kid, depth + 1) for kid in (_get(el, "AXChildren") or [])[:20]]
    return None


def _window(app_el):
    """Its window in front, and not a dialog, a panel or the small window of a video (Zen's counts as a standard one)."""
    windows = [_get(app_el, "AXFocusedWindow"), _get(app_el, "AXMainWindow"), *(_get(app_el, "AXWindows") or [])]
    windows = [w for w in windows if w is not None and not _get(w, "AXMinimized")]
    return next((w for w in windows if _get(w, "AXSubrole") == "AXStandardWindow" and _by_id(w, "unpip") is None), None)


def _from_dock(app_el):
    """Its window in the Dock, brought back; None when it has none there."""
    import ApplicationServices as AS

    down = [w for w in _get(app_el, "AXWindows") or [] if _get(w, "AXMinimized") and _get(w, "AXSubrole") in ("AXStandardWindow", "AXDialog")]  # a minimized one may call itself a dialog
    if not down:
        return None
    AS.AXUIElementSetAttributeValue(down[0], "AXMinimized", False)
    if _wait(lambda: not _get(down[0], "AXMinimized"), 2) is None:
        return None
    time.sleep(0.5)  # it grows out of the Dock, and is moved after that
    return down[0]


def _first_row(el, depth: int = 6) -> list:
    """The tabs of the first group that has any."""
    kids = _get(el, "AXChildren") or []
    if tabs := [k for k in kids if _get(k, "AXSubrole") == "AXTabButton"]:
        return tabs
    if depth:
        for k in kids[:40]:
            if _get(k, "AXRole") != "AXWebArea" and (tabs := _first_row(k, depth - 1)):
                return tabs
    return []


def _every_tab(el, depth: int = 9) -> list:
    """Every tab of the window, group after group. 28 December, live: Zen has the pinned ones in a group of their own, 9 of 41,
    and with the first group only the other 32 were not there: not by name, not as the one that plays, not to be moved."""
    out = []
    for kid in _get(el, "AXChildren") or []:
        if _get(kid, "AXSubrole") == "AXTabButton":
            out.append(kid)
        elif depth and _get(kid, "AXRole") != "AXWebArea":
            out += _every_tab(kid, depth - 1)
    return out


def _tabs(window, gecko: bool) -> list:
    """The tabs that the window shows; none when it has no row of them. Safari and Chrome have them all in one row."""
    return _every_tab(window) if gecko else _first_row(window)


def _pinned(tab) -> bool:
    """The tab in front, and pinned: Safari says so in its identifier."""
    says = str(_get(tab, "AXIdentifier") or "")
    return "isPinned=true" in says and "isActive=true" in says


def _to_front(app, app_el):
    """In front of the others: a menu acts on the window in front, of the app in front."""
    import ApplicationServices as AS

    if not _get(app_el, "AXFrontmost"):
        AS.AXUIElementSetAttributeValue(app_el, "AXFrontmost", True)
        if _wait(lambda: _get(app_el, "AXFrontmost"), 1.5) is None:
            app.activateWithOptions_(0)
        time.sleep(0.15)


def _keys(code: int, flags: int) -> None:
    """One press of a key with its modifiers, to the app in front."""
    import Quartz

    for down in (True, False):
        event = Quartz.CGEventCreateKeyboardEvent(None, code, down)
        Quartz.CGEventSetFlags(event, flags)
        # 29 December: without our mark the app took Option-Command-S, which shows the tabs of Zen, for the user's own hand, and
        # stopped the report that had just read its last page.
        Quartz.CGEventSetIntegerValueField(event, Quartz.kCGEventSourceUserData, OUR_TAG)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)
        time.sleep(0.04)


def _sidebar_key() -> None:
    """Option-Command-S: Zen in compact mode shows its sidebar, and hides it at the next press."""
    import Quartz

    _keys(1, Quartz.kCGEventFlagMaskCommand | Quartz.kCGEventFlagMaskAlternate)


def _titled(items, title: str, name: str = "-"):
    """The menu item with this title, or with this identifier, which is the same in every language."""
    return next((i for i in items or [] if (_get(i, "AXTitle") or "").lower() == title or _get(i, "AXIdentifier") == name), None)


def _tab_menu_item(app_el, tab):
    """ "Move to New Window" in the menu of a tab, open now. Zen and Firefox have it only there, and list that menu
    nowhere: it is found by what is at a point beside the middle of the tab, where it opens."""
    import ApplicationServices as AS

    frame = _frame(tab)
    if frame is None:
        return None
    x, y, w, h = frame

    def menu():
        for dy in (14, -14, 40):
            err, el = AS.AXUIElementCopyElementAtPosition(app_el, x + w / 2 + 20, y + h / 2 + dy, None)
            while not err and el is not None and _get(el, "AXRole") != "AXMenu":
                el = _get(el, "AXParent")
            if not err and el is not None:
                return el
        return None

    AS.AXUIElementPerformAction(tab, "AXShowMenu")
    shown = _wait(menu, 2.5)
    move = _titled(_get(shown, "AXChildren"), "move tab") if shown is not None else None
    for sub in _get(move, "AXChildren") or [] if move is not None else []:
        if (item := _titled(_get(sub, "AXChildren"), "move to new window")) is not None:
            return item
    if shown is not None:
        AS.AXUIElementPerformAction(shown, "AXCancel")
    return None


def _little(window) -> bool:
    """Zen's window for a page from another app: one page, no tabs, and a button "Open in Zen"."""
    todo = [(window, 0)]
    while todo:
        el, depth = todo.pop()
        if _get(el, "AXRole") == "AXButton" and re.match(r"open in ", str(_get(el, "AXTitle") or _get(el, "AXDescription") or ""), re.I):
            return True
        if depth < 6 and _get(el, "AXRole") not in ("AXWebArea", "AXScrollArea"):
            todo += [(kid, depth + 1) for kid in (_get(el, "AXChildren") or [])[:40]]
    return False


def _own_window(app, app_el, window, name: str):
    """The tab in front, moved to a window of its own; `window` itself when it is the only one there."""
    import ApplicationServices as AS

    gecko, slid_out, item = engine(name) == "gecko", False, None
    if not gecko:
        for menu in _get(_get(app_el, "AXMenuBar"), "AXChildren") or []:
            for sub in _get(menu, "AXChildren") or []:
                item = item or _titled(_get(sub, "AXChildren"), "move tab to new window", "MoveTabToNewWindow")  # "... new private window" in one
    tabs = _tabs(window, gecko)
    if gecko and not tabs:
        if _little(window):
            return window
        # Compact mode: the sidebar with the tabs is away, and not listed until it is back.
        _to_front(app, app_el)
        if not _get(app_el, "AXFrontmost"):
            raise PlacingError(f"{name} did not come to the front. Click its window, then say it again.")  # another app would get the key
        AS.AXUIElementPerformAction(window, "AXRaise")
        _sidebar_key()
        tabs, slid_out = _wait(lambda: _tabs(window, gecko), 1.5) or [], True
        time.sleep(0.25)  # it slides in

    def slide_back():
        if slid_out and tabs and _get(app_el, "AXFrontmost"):
            AS.AXUIElementPerformAction(window, "AXRaise")
            time.sleep(0.15)
            _sidebar_key()
            time.sleep(0.15)

    if len(tabs) == 1:
        slide_back()
        return window
    if any(_pinned(t) for t in tabs):
        raise PlacingError(f"This tab is pinned, and {name} does not move pinned tabs. Unpin it first (right-click the tab), then say it again.")
    if not gecko and item is not None or gecko and tabs:
        _to_front(app, app_el)
        AS.AXUIElementPerformAction(window, "AXRaise")
    if gecko and (tab := next((t for t in tabs if _get(t, "AXSelected")), None)) is not None:
        try:
            item = _tab_menu_item(app_el, tab)
        except PlacingError:
            slide_back()
            raise
    if item is None:
        slide_back()
        raise PlacingError(f"{name} cannot move a tab to a window of its own. Say it with \"window\" to move the whole window.")

    def standing():
        # Without the small window of a video: Zen opens one by itself when its tab is left, and closes it again.
        windows = [w for w in _get(app_el, "AXWindows") or [] if _get(w, "AXSubrole") == "AXStandardWindow"]
        return [w for w in windows if _by_id(w, "unpip") is None]

    title, before = _get(window, "AXTitle"), len(standing())
    _wait(lambda: _get(item, "AXEnabled"), 1.5)  # off until the app has seen that it is in front
    AS.AXUIElementPerformAction(item, "AXPress")
    if _wait(lambda: len(standing()) > before, 2.5):
        time.sleep(0.25)  # it still opens
        # Two windows now. The tab's own has its title, and is in front; the one it left may count as the new one.
        front = _get(app_el, "AXFocusedWindow")
        named = [w for w in standing() if _get(w, "AXTitle") == title]
        own = named[0] if len(named) == 1 else front if front is not None else _window(app_el)
        slide_back()
        return own
    slide_back()
    if not tabs:
        return window  # no row of tabs: this is the only one
    raise PlacingError(f"{name} did not move the tab to a window of its own. Click its page once, then try again.")


def _frame(window):
    import ApplicationServices as AS

    pos, size = _get(window, "AXPosition"), _get(window, "AXSize")
    if pos is None or size is None:
        raise PlacingError("This window cannot be moved.")
    p, s = AS.AXValueGetValue(pos, AS.kAXValueCGPointType, None)[1], AS.AXValueGetValue(size, AS.kAXValueCGSizeType, None)[1]
    return p.x, p.y, s.width, s.height


def _screen_of(frame):
    """The free part of the screen that shows most of it, measured from the top left like the window."""
    import AppKit

    screens = AppKit.NSScreen.screens()
    top = screens[0].frame().size.height
    x, y, w, h = frame

    def shared(s):
        f = s.frame()
        sx, sy = f.origin.x, top - f.origin.y - f.size.height
        return max(0, min(x + w, sx + f.size.width) - max(x, sx)) * max(0, min(y + h, sy + f.size.height) - max(y, sy))

    v = max(screens, key=shared).visibleFrame()
    return v.origin.x, top - v.origin.y - v.size.height, v.size.width, v.size.height


def _put(window, place: str) -> bool:
    """Whether it got the size, too: some windows have a largest one."""
    import ApplicationServices as AS

    if _get(window, "AXFullScreen"):
        AS.AXUIElementSetAttributeValue(window, "AXFullScreen", False)
        _wait(lambda: not _get(window, "AXFullScreen"), 3)
        time.sleep(0.8)  # macOS slides it back, and moves nothing until then
    was = _frame(window)
    free = _screen_of(was)
    x, y, w, h = _around(was, free, SIZES[place]) if place in SIZES else rect_in(place, *free)

    def position(px, py):
        AS.AXUIElementSetAttributeValue(window, "AXPosition", AS.AXValueCreate(AS.kAXValueCGPointType, (px, py)))

    def size(sw=w, sh=h):
        AS.AXUIElementSetAttributeValue(window, "AXSize", AS.AXValueCreate(AS.kAXValueCGSizeType, (sw, sh)))

    # The size twice: a window is cut to the screen where it stands, before it has moved.
    size()
    position(x, y)
    size()
    time.sleep(0.15)
    _, _, now_w, now_h = _frame(window)
    # One that cannot get this small stays on the screen, at the edge that was asked for.
    right, low = place.endswith("right") or place.startswith("right"), place.startswith("bottom")
    position(free[0] + free[2] - now_w if right else x, free[1] + free[3] - now_h if low else y)
    time.sleep(0.1)
    now = _frame(window)
    at = (free[0] + free[2] - now[2] if right else x, free[1] + free[3] - now[3] if low else y)
    if abs(now[0] - at[0]) > 12 or abs(now[1] - at[1]) > 12:
        position(was[0], was[1])  # not left half done
        size(was[2], was[3])
        raise PlacingError("This window did not let itself be moved.")
    return now[2] > w * 0.9 and now[3] > h * 0.9


def _around(was, free, times: tuple[float, float]):
    """In the middle of the screen (times 1), or larger and smaller around its own middle, and never over the edge."""
    x, y, w, h = was
    fx, fy, fw, fh = free
    nw, nh = min(fw, max(320, w * times[0])), min(fh, max(240, h * times[1]))
    at = (fx + (fw - nw) / 2, fy + (fh - nh) / 2) if times == (1, 1) else (x + (w - nw) / 2, y + (h - nh) / 2)
    return round(min(max(at[0], fx), fx + fw - nw)), round(min(max(at[1], fy), fy + fh - nh)), round(nw), round(nh)


def _hide(which: str, name: str, front: str) -> str:
    import AppKit

    app = _app(name, front)
    called = app.localizedName() or "the app"
    if which == "app":
        app.hide()
        return f"Hid {called}"
    app.activateWithOptions_(0)
    away = [a for a in AppKit.NSWorkspace.sharedWorkspace().runningApplications() if a.activationPolicy() == 0 and a.processIdentifier() != app.processIdentifier() and a.bundleIdentifier() != OWN_ID and not a.isHidden()]
    for a in away:
        a.hide()
    return f"Hid everything but {called}" if away else f"Only {called} is showing already"


def _done(place: str) -> str:
    return "made it fill the screen" if place == "fill" else f"moved it to the {_CALLED.get(place, place.replace('-', ' ') + ' corner')} of the screen"


def main(what: str, place: str, name: str = "", front: str = "") -> str:
    import AppKit  # noqa: F401  (loads what the screens need)
    import ApplicationServices as AS

    if not AS.AXIsProcessTrusted():
        raise PlacingError("Allow Accessibility for Tantis first: Settings > Permissions.")
    if what == "hide":
        return _hide(place, name, front)
    if what == "open":
        _opened(name)
    app = _app(name, front)
    called = app.localizedName() or "The app"
    el = AS.AXUIElementCreateApplication(app.processIdentifier())
    AS.AXUIElementSetMessagingTimeout(el, 3)
    window = _window(el)
    if window is None and any(_get(w, "AXMinimized") for w in _get(el, "AXWindows") or []):
        window = _from_dock(el) if name else None  # "this window" is none that is in the Dock
        if window is None:
            raise PlacingError(f"The window of {called} is in the Dock. Click it there first.")
    if window is None:
        raise PlacingError(f"{called} has no open window to move.")
    if what == "tab":
        window = _own_window(app, el, window, called)
    sized = _put(window, place)
    if name:
        _to_front(app, el)
    AS.AXUIElementPerformAction(window, "AXRaise")
    thing = f"the {called} tab" if what == "tab" else called
    if place == "fill" and not sized:
        return f"{'Opened ' + thing + '. It' if what == 'open' else thing[:1].upper() + thing[1:]} does not get any bigger than this"
    if what == "open":
        return f"Opened {thing} and {_done(place)}"
    if place == "fill":
        return f"Made {thing} fill the screen"
    if place in SIZES:
        return f"Put {thing} in the middle of the screen" if place == "center" else f"Made {thing} {place.replace('much-', 'much ')}"
    if "third" in place:
        return f"Moved {thing} to the {place.replace('-', ' ')} of the screen"
    return f"Moved {thing} to the {_CALLED.get(place, place.replace('-', ' ') + ' corner')} of the screen"


if __name__ == "__main__":
    try:
        out = {"ok": True, "say": main(*sys.argv[1:5])}
    except PlacingError as exc:
        out = {"ok": False, "say": str(exc)}
    print(json.dumps(out))
