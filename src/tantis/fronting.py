"""A window that others cover, brought to the front: "bring the internships window forward", "switch to the other
window", "in the Excel window, click Save". The owner, 24 December: the windows behind are there to be opened and changed,
too. What is covered is not read (a click there would go to the window on top), so it comes forward first.

  windows()            what is on this desktop, front first: Window(id, pid, app, title, x, y, w, h)
  asked(text, open_)   Want(window, only, sure) or None; only: that is all that is asked. window None: it is in front already
  named(title, open_)  the window that a model names, in `open "window Candidate Home"`
  change(window)       brings it forward, and says so

A name counts only when a window that is open has it: any other request goes on as before. Windows in the Dock and on
other desktops are not in the list. The raising is done in a process of its own, as in placing.py.
"""

import json
import re
import subprocess
import sys
from dataclasses import asdict, dataclass
from difflib import SequenceMatcher

from .closing import _CLOSES
from .placing import TIMEOUT_S, PlacingError, _get, _set, _to_front, _wait

OURS = "Tantis"
OPENS = "window "  # open "window Candidate Home"


@dataclass(frozen=True)
class Window:
    id: int
    pid: int
    app: str
    title: str
    x: int
    y: int
    w: int
    h: int

    @property
    def called(self) -> str:
        """ "Candidate Home", without what a browser adds to it."""
        name = re.sub(r"\s+[\u2014\u2013-]\s+(?:Little Zen|Zen(?: Browser)?|Mozilla Firefox|Google Chrome|Private Browsing)$", "", self.title).strip()
        return name[:60].rstrip() + "\u2026" if len(name) > 61 else name or self.app


@dataclass(frozen=True)
class Want:
    window: Window | None  # None: the one that is meant is in front
    only: bool
    sure: bool = True  # it speaks of a window and names it; else any other command that knows the words goes first


def windows() -> list[Window]:
    """The windows on this desktop, front first. None of Tantis's own, no menus, and no small panels."""
    if sys.platform != "darwin":
        return []
    import Quartz

    found = Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements, 0)
    out = []
    for w in found or []:
        b = w.get("kCGWindowBounds") or {}
        x, y, wide, high = (int(b.get(k, 0)) for k in ("X", "Y", "Width", "Height"))
        app = str(w.get("kCGWindowOwnerName") or "")
        if w.get("kCGWindowLayer") == 0 and w.get("kCGWindowAlpha", 1) > 0.05 and wide >= 200 and high >= 120 and app != OURS:
            out.append(Window(int(w["kCGWindowNumber"]), int(w["kCGWindowOwnerPID"]), app, " ".join(str(w.get("kCGWindowName") or "").split()), x, y, wide, high))
    return out


# ---------------------------------------------------------------- what is asked
_WINDOW = re.compile(r"\bwindows?\b")
_LIES = r"(?:in the back(?:ground)?|behind|beneath|underneath|below|under (?:it|there)|covered(?: up)?|hidden(?: away)?|hiding|buried|obscured|blocked|tucked(?: away)?|out of (?:sight|view)|in the way back)"
_BEHIND = re.compile(
    r"\b(?:(?:right |directly |just |immediately |hiding |sitting |hidden |buried |stuck |tucked |lurking )*(?:behind|beneath|underneath|under|below) (?:it|this(?: (?:one|window|page|app|screen|stuff))?|that(?: one)?|the (?:front|current|top|first|active|open|main)(?: (?:one|window))?|the one (?:in front|on top)|my (?:current |front |active )?window|everything|here|(?=$|and\b|to\b|then\b|please\b|now\b|up\b|forward\b))"
    r"|(?:covered|hidden|buried|obscured|background|rear|back|behind|blocked|concealed|underlying|lower|bottom) window"
    rf"|window (?:(?:that is|that's|that are|which is|which's|i have|is|being|currently|right|just|all|sitting|over|stuck|directly|immediately|there|from) )*{_LIES}"
    r"|window (?!to\b|and\b|then\b)(?:[a-z']+ ){0,3}?(?:behind|beneath|underneath|(?:by|from|in|under) the (?:front|foreground|background|back|rear|shadows?|depths|top (?:one|window|layer)|surface|current (?:view|window))))\b"
)
# The other way round: this window is to go behind; or a window that is not open yet.
_AWAY = re.compile(r"\b(?:this|the current|the active|the front) window (?:[a-z']+ ){0,4}?(?:behind|beneath|underneath|under|below|(?:in|into|to) the (?:back|background|rear))\b|\b(?:new|fresh|blank|empty) windows?\b")
_ACT = r"(?:click|press|tap|type|write|read|copy|paste|fill(?: (?:in|out))?|save|add|reply|respond|answer|search|find|delete|remove|play|tell|scroll|check|summari[sz]e|explain|translate|change|edit|enter|submit|send|download|upload|print|rename|select|sort|calculate|insert|highlight|close|solve|compare|list|count|look up|scan|finish|complete|apply|sign|log)"
_ACTS = re.compile(rf"\b{_ACT}\b")
_OTHER = re.compile(r"\b(?:other|next|previous|prior|last|second) window\b|\bother one\b|\b(?:alternate|alternative|secondary|different|adjacent|following|opposite) window\b|\bwindow (?:over|switch|swap)\b|\b(?:switch|swap|change|flip|toggle|cycle)(?: to)? window\b|\b(?:switch|swap|change|flip|toggle|cycle|alternate|rotate)(?: (?:between|through|my|the|these|those|open))* windows\b")
_ALSO_OTHER = re.compile(r"\bother\b")
# "Bring Safari to the front": no "window" is said, so it is these words that ask.
_FORWARD = re.compile(r"\bon top of (?:everything|it all|all of (?:it|them)|(?:all )?the (?:others?|rest|other ones?|stack|pile))\b|\b(?:to|in|into|on|at) (?:the )?(?:very )?(?:front|foreground|top|view|focus)\b(?! of\b)|\b(?:forwards?|on top|frontmost)\b(?! of\b)")
# "Bring window forward", "show that window": one that is not in front.
_ANY = re.compile(r"\b(?:bring|pull|raise|lift|get|push|show|reveal|display|surface|put|pop|fetch|grab|switch|see|unhide|uncover)(?: me| up| to| forward| back)* (?:that |the |a )?window\b")
_TRAILS = re.compile(r"\b(?:front|top|up|forward|foreground)(?: (?:now|please|for me|again))*$")
_BRINGS = re.compile(r"\b(?:bring|brings|bringing|pull|put|move|get|raise|push|pop|send|have|want|need|lift)\b")
# Another job with windows, and words that turn it round.
_ELSE = re.compile(r"\b(?:clos(?:e|ing)|shut|quit|exit|kill|minimi[sz]e|maximi[sz]e|hide|shrink|resize|enlarge|full ?screen|side by side|split|tile|snap|(?:to|on|at|in) (?:the |my )?(?:far )?(?:left|right)|(?:left|right) (?:half|side|part|third)|corner|half|new|tabs?|all|every|both|each|dock|desktop|monitor)\b")
_NOT = re.compile(r"\b(?:don't|dont|do not|never|without|not|stop|avoid|instead of|rather than)\b(?: [\w']+){0,6}? (?:window|front|forward)\b")
_ASKS = re.compile(r"^(?:is|are|was|were|what|what's|why|how|when|where|who|which|does|did|do (?:i|you know)|should|has|have you)\b")
_WITHIN = re.compile(r"\b(?:in|on|from|into|inside|within|using|to|read|copy|summari[sz]e|explain|translate|check|edit|print|fill (?:in|out)|proofread|highlight|compare|look at|finish|find|search|scroll through) (?:the |my )?")
_HERE = re.compile(r"\b(?:from|of|on|in) (?:this|here|my screen|the current|the front)\b|\bthis (?:page|window|tab|article|document|file|text|picture|video)\b.*\b(?:in|into|to|onto) (?:the|my)\b")

# What brings a thing to the eye, when no "window" is said; the first ones ask for a window more than for a thing on the page.
_FETCHES = re.compile(r"\b(?:bring|pull|switch|swap|raise|surface|summon|activate|focus|foreground|jump|flip|hop|uncover|unhide|pop)\b")
_SHOWS = re.compile(r"\b(?:show|see|view|reveal|unveil|expose|display|present|go|take me|give me|get|access|let me (?:look|have)|look at|spotlight|unmask|showcase|put|visible|unfurl|evoke|produce|manifest)\b")
_NOT_SHOWN = re.compile(r"\b(?:turn|volume|louder|quieter|sound|scroll|play|pause|search|look up|google|find|new|send|write|call|text|tell|not|don't|dont|never|without|website|online)\b|\b(?:an?|some|any) (?:[\w'-]+ ){0,3}(?:videos?|clips?|pictures?|photos?|images?|movies?|songs?)\b")  # "a video by X" is not the window that has one
# Names of apps that are also words of a page: "show messages" there is no wish for the app.
_NOT_THERE = re.compile(r"\b(?:new|website|online|search (?:for|the web|google)|google (?:for|it|the)|not|don't|dont|never|without)\b")
_PLAIN = _set("notes messages photos preview mail music maps calendar reminders numbers pages books news stocks weather home contacts phone settings finder terminal terminals inbox search comments chat")
_LEAD = _set("the my our your that a an this these those")
_THINGS = _set("screen list note thread chat conversation message sheet spreadsheet gallery pdf doc document page site website portal")
_BEFORE = _set("in on from into to inside within using use at of onto for check open see via and then")
_KINDS = _set("page site website webpage web app application program document file one screen browser's internet open opened other big main existing whole little"
              " list note thread chat conversation message sheet spreadsheet gallery collection pdf doc portal contents")
_FILL = _set(
    "i i'm i'd i've i'll me my we us you your it it's its that's this that the a an one to into onto in on at of over up down out off with from so and for by as back again"
    " can could would will may might should shall must be able please kindly just only also too now immediately quickly quick fast asap real really here there straight directly right"
    " is was am are oh wait ok okay hey yo hi alright yeah yes thanks thank much help try maybe actually well want wants wanna need needs like love prefer gotta got have having let let's"
    " window windows front forward forwards foreground top view focus frontmost very screen visible sight attention currently covered hidden behind other next previous last"
    " bring brings bringing pull pulling get getting put move moving push raise lift pop send switch switching swap flip change jump hop head heading go going skip turn toggle cycle show showing see view look looking"
    " focus activate select pick choose open reveal uncover surface display present give take return bounce shift navigate access use make come comes over instead second moment sec time"
    " fetch grab retrieve summon unveil expose unhide unmask spotlight showcase swipe slide shuffle rotate alternate through between past around toward towards forth hiding tucked obscured blocked buried underneath beneath under below being directly immediately currently"
    " bringing revealing displaying surfacing maximum priority attention eyes sight light forefront place position spot layer stack level order main primary active ahead closer upfront upward upwards onto"
    " dear love honey thing things stuff appear pop popped show up everything others them those these ones someone darling sweetheart sir madam kind assistant"
    " because since can't cannot see find missing lost need needed was looking earlier before using checking check important something else"
    " mind possible wish appreciate great nice good do did work working page app application program which i'm where's called named titled"
)
_WHATS_THERE = _set("what's what whats whatever anything something is hiding")  # "show me what's behind this window"
_HOW = re.compile(r"^(?:how (?:do|can|could|would|to|does|should)|is there a way|what(?:'s| is) the (?:shortcut|key|command|way))\b")
# To be closed or put somewhere: that is for closing.py and placing.py, and what they leave is no wish to see it.
_GOES = re.compile(
    rf"(?:{_CLOSES.pattern})(?: [\w']+){{0,6}} windows?\b|\bwindows?\b(?: [\w']+){{0,6}} (?:close|closed|shut|gone|go(?= now\b|$)|disappear|out of (?:my|the) (?:way|face|sight)|away)\b|\bwindows?\b.*\b(?:close|shut|kill|get rid of) it\b"
    r"|\b(?:move|slide|snap|push|put|shift|shifting|relocate|reposition|place|drag|dock|send)\b.*\bwindow\b.*\b(?:side|edge|corner|left|right|half|monitor|display|desktop)\b(?! of the way)"
    r"|\b(?:in|into|to) (?:a|an|another) (?:[a-z]+ )?window\b|\b(?:maximum|max|bigger|smaller|big|small|fullscreen)\b"
)
# Why it is wanted asks for nothing: "... so I can finish reading it".
_WHY = re.compile(r"[\s,]+(?:because|since|cuz|'cause|now that|so (?:that )?(?:i|we|it|my)\b|for my\b|as i\b).*$")
_POLITE = re.compile(r"^(?:(?:hey|ok|okay|yo|hi|please|alright|tantis|computer|now|so|um|uh)[\s,]+)+")


def _tokens(text: str) -> list[str]:
    return [t for t in re.split(r"[^\w']+", text.lower().replace("\u2019", "'")) if t]


def _has(word: str, tokens: list[str]) -> bool:
    if word in tokens:
        return True
    if len(word) < 4:
        return False
    return any(
        len(t) >= 4 and (t.startswith(word) or word.startswith(t) and len(word) - len(t) <= 2)
        or min(len(t), len(word)) >= 5 and SequenceMatcher(None, word, t).ratio() >= 0.84
        for t in tokens
    )  # fmt: skip


def _is(words: list[str], w: Window) -> int:
    """2: its title says all of it; 1: the app's name does, or both together; 0: not this one."""
    from .instant import is_browser

    title, app = _tokens(w.title), _tokens(w.app)
    if all(_has(x, title) for x in words):
        return 2
    if words == ["browser"]:
        return int(is_browser(w.app))
    return int(all(_has(x, [*title, *app]) for x in words))


def _pick(words: list[str], open_: list[Window], other: bool) -> Window | None:
    among = open_[1:] if other else open_
    best = max((_is(words, w) for w in among), default=0)
    return next((w for w in among if best and _is(words, w) == best), None)


def _beneath(open_: list[Window], behind: bool) -> Window | None:
    """ "The window behind this one": the next that it lies on. "The other window": first one of the same app."""
    if not open_:
        return None
    top, rest = open_[0], [w for w in open_[1:] if w.w * w.h >= 0.12 * open_[0].w * open_[0].h]
    lies_on = lambda w: min(top.x + top.w, w.x + w.w) - max(top.x, w.x) > 40 and min(top.y + top.h, w.y + w.h) - max(top.y, w.y) > 40  # noqa: E731
    if behind:
        return next((w for w in rest if lies_on(w)), None)
    return next((w for w in rest if w.pid == top.pid), rest[0] if rest else None)


def _name_at(low: str, at: re.Match, open_: list[Window], other: bool) -> tuple[Window, list[str]] | None:
    """The window that is named right before the word "window", or after it ("the window called Candidate Home")."""
    before = _tokens(low[: at.start()])[-9:]
    cuts = [max((i for i, t in enumerate(before) if t in some), default=-1) + 1 for some in (_LEAD, _LEAD | _BEFORE)]
    for cut in dict.fromkeys(cuts):
        said = before[cut:]
        for words in ([t for t in said if t not in _KINDS], said):
            told = any(t not in _FILL for t in words) or len(words) > 1 and any(all(t in _tokens(w.title) for t in words) for w in open_)  # "thank you"
            if words and len(words) <= 8 and told and (w := _pick(words, open_, other or "other" in said)):
                return w, words
    if m := re.match(r"\s+(?:(?:that is|that's|which is) )?(?:called|named|titled|labell?ed|with|that says|about|for|of|showing)\s+(?:the |my |a )?(.+)", low[at.end() :]):
        after = _tokens(m[1])[:8]
        for n in range(len(after), 0, -1):
            words = [t for t in after[:n] if t not in _KINDS]
            if words and any(t not in _FILL for t in words) and (w := _pick(words, open_, other)):
                return w, after[:n]
    return None


def mentions(text: str) -> bool:
    """Whether it may be about another window at all: quick, before the windows are listed."""
    low = text.lower()
    return len(text) <= 600 and (_WINDOW.search(low) is not None or any(rx.search(low) for rx in (_FORWARD, _TRAILS, _FETCHES, _SHOWS, _WITHIN)))


def _without_the_word(low: str, open_: list[Window]) -> Want | None:
    """ "Bring Safari to the front", "show the lease agreement", "copy the list from the Summer 2027 sheet"."""
    if _NOT_THERE.search(low) or re.search(r"\b(?:go|scroll|jump|get|take me|back)\b.* to the (?:very )?top\b", low) and not _BRINGS.search(re.sub(r"\bget\b", " ", low)):
        return None
    bare = _SHOWS.sub(" ", _FETCHES.sub(" ", _FORWARD.sub(" ", low)))
    rest = [] if _NOT_SHOWN.search(low) or _ASKS.search(low) or _ELSE.search(low) or re.search(r"\bth(?:is|ese)\b", low) else [t for t in _tokens(bare) if t not in _FILL and t not in _KINDS]
    forward, fetches = _FORWARD.search(low) is not None or _TRAILS.search(low) is not None, _FETCHES.search(low) is not None
    if rest and len(rest) <= 5 and (forward or fetches or _SHOWS.search(low)) and (w := _pick(rest, open_, False)) is not None:
        by_app = all(_has(t, _tokens(w.app)) for t in rest)
        a_thing = len(rest) > 1 or not by_app and any(t in _THINGS for t in _tokens(low))  # "the Groceries note"
        if a_thing or forward and (_BRINGS.search(low) or by_app and len(low.split()) <= 4) or fetches or by_app and (rest[0] not in _PLAIN or re.search(rf"\b{re.escape(rest[0])} (?:app|application|program)\b", low)):
            return Want(None if w == open_[0] else w, True, False)
    if _HERE.search(low):
        return None
    for at in _WITHIN.finditer(low):
        after = _tokens(low[at.end() :])[:6]
        for n in range(len(after), 0, -1):
            words = [t for t in after[:n] if t not in _KINDS and t not in _LEAD]
            plain = [t for t in words if t not in _BEFORE]
            through = len(plain) < len(words)  # "the Syllabus in Preview": its title, and then its app
            a_thing = n > 1 and len(words) == 1 and len(words[0]) > 3 and after[n - 1] in _THINGS and words[0] not in _PLAIN  # "the Groceries note"
            if (a_thing or len({t for t in plain if t not in _FILL}) > 1) and after[n - 1] not in _BEFORE and (w := _pick(plain, open_, False)) is not None:
                title, app = _tokens(w.title), _tokens(w.app)
                if not all(t in title or t in app for t in plain) or not any(t in title for t in plain):  # each word as it is
                    continue
                if through and (w.app == "Messages" or not any(t in app and t not in title for t in plain[-2:])):
                    continue
                site = re.search(r"[\w-]+(?:\.[\w-]+)*\.(?:com|org|net|edu|gov|io)\b", low)
                if site and site[0] not in w.title.lower():
                    continue  # an address, to be opened
                return None if w == open_[0] else Want(w, False, False)
    return None


def asked(text: str, open_: list[Window]) -> Want | None:
    """The window that `text` wants in front, for itself or for what is to be done there."""
    low = _POLITE.sub("", " ".join(text.lower().replace("\u2019", "'").split())).strip(" .!?")
    if (bare := _WHY.sub("", low)) != low and (want := asked(bare, open_)) is not None:
        return want
    if not mentions(low) or len(open_) < 2 or _NOT.search(low) or _HOW.search(low) or _AWAY.search(low) or _GOES.search(low):
        return None
    if _WINDOW.search(low) is None:
        return _without_the_word(low, open_)
    found, words, weak = None, [], False
    for at in _WINDOW.finditer(low):
        if got := _name_at(low, at, open_, bool(_ALSO_OTHER.search(low[max(0, at.start() - 40) : at.start()]))):
            if found is None or re.search(r"\bfrom (?:the |my )?(?:(?!windows?\b)[\w'.]+ ){1,6}$", low[: at.start()]):
                found, words = got  # "put the total into the Notes window from the Excel window": there it begins
    behind = _BEHIND.search(low)
    if found is None:
        if not behind and not _OTHER.search(low) and not _ANY.search(low):
            return None
        if not behind and not _OTHER.search(low) and [t for t in _tokens(low) if t not in _FILL and t not in _KINDS]:
            return None
        found = _beneath(open_, behind is not None)
        if found is None:
            return None
        weak = True
    left = [t for t in _tokens(_BEHIND.sub(" ", low)) if t not in _FILL and t not in words and t not in _KINDS]
    if behind:
        left = [t for t in left if t not in _WHATS_THERE] if all(t in _WHATS_THERE for t in left) else left
    if behind and weak and len(left) <= 4 and not _ACTS.search(low):
        left = []  # "unveil the window that lurks in the shadows": nothing else is asked for
    only = not left and (behind is not None or not _ASKS.search(low)) and not _ELSE.search(low)
    if only:
        return Want(None if found == open_[0] else found, True, not weak)
    if found == open_[0] or not left or _HERE.search(low):
        return None  # it is there already; or the work begins on this page
    return Want(found, False)


def site_name(address: str) -> str:
    """ "youtube": how the titles of its pages end."""
    host = re.sub(r"^https://(?:www\.)?", "", address).split("/")[0]
    return {"mail.google.com": "gmail", "x.com": "x"}.get(host) or re.sub(r"^(?:[a-z]{2}|m|web)\.(?=\w+\.)", "", host).split(".")[0]


def shows_site(open_: list[Window], tab) -> Window | None:
    """The browser window whose open tab is that site ("Frogs of the Amazon - YouTube"), for site_tab.py."""
    from .instant import is_browser

    ends = re.compile(rf"(?:^|[-|\u2013\u2014\u00b7:]\s*){re.escape(site_name(tab.site))}(?:\.\w+)?(?:\s*[-|\u2013\u2014].*)?$", re.I)
    return next((w for w in open_ if is_browser(w.app) and (not tab.browser or w.app == tab.browser) and ends.search(w.called)), None)


def titled(title: str, open_: list[Window]) -> Window | None:
    """The window with exactly this title, as it was listed. The 4B wrote `open "Budget 2027"`, without the word."""
    want = " ".join(title.lower().split())
    return next((w for w in open_ if w.title and want in (w.title.lower(), w.called.lower(), f"{w.app}: {w.called}".lower())), None)


def named(title: str, open_: list[Window]) -> Window | None:
    """The window that a model means: its title as it was listed, or enough of it."""
    if w := titled(title, open_):
        return w
    words = [t for t in _tokens(title) if t not in ("window", "the")]
    return _pick(words, open_, False) if words else None


# "Go to github.com, find my GitHub URL, and then paste it into the internship application": two places, and the second one is
# often covered by the first. 25 December: the application stood behind the new tab, nobody told the model, and it searched
# the web for "internship application form".
_THERE = r"(?:in|into|to|onto|on|at) (?:the|my|that|this|our) "
_BACK = re.compile(
    r"\b(?:(?:go|come|switch|get|head|return|jump) back (?:in)?to|return to) (?:the|my|that|this|our) "
    r"(?!(?:very |original |original playback )?(?:previous|preceding|last|prior|beginning|start|top|end|page|site|screen|video|playback)\b)")
_CARRIES = re.compile(
    r"\b(?:go|open|find|get|grab|look|search|check|copy|take|from|google|visit|see|read|choose|pick|fetch|pull)\b.+?"
    r"\b(?:paste|put|copy|insert|enter|type|write|add|fill|drop|send|post|save|stick|use|transfer|jot|place)\b(?: [^.?!]{0,80}?)?? " + _THERE
    + r"(?!(?:far |very |upper |lower |other )*(?:left|right|top|bottom|side|corner|page|screen|desktop|middle|center)\b)")
_APPLICATION = re.compile(r"\b(?:application|applying|form)\b")
_JOB_PAGE = re.compile(r"\b(?:intern(?:ship)?s?|co-?op|careers?|job application|apply(?:ing)?|candidate|workday|greenhouse|ashby|lever)\b|\S @ \S", re.I)


def carries(text: str) -> bool:
    """Whether it takes something from one place to another, or goes back to one."""
    low = " ".join(text.lower().split())
    return len(low) <= 600 and (_BACK.search(low) is not None or _CARRIES.search(low) is not None)


def application(open_: list[Window], known: Window | None = None) -> Window | None:
    """The window with the user's application: the one where Tantis filled it in, while that page is there; else the only
    window of a browser that is called like a job."""
    from .instant import is_browser

    if known is not None and (w := next((w for w in open_ if (w.id, w.title) == (known.id, known.title)), None)):
        return w
    jobs = [w for w in open_ if is_browser(w.app) and _JOB_PAGE.search(w.called)]
    return jobs[0] if len(jobs) == 1 else None


def _goal(task: str) -> list[str]:
    """The words of the last place that it names: "internship", "application"."""
    low = " ".join(task.lower().split())
    last = re.split(rf"\b{_THERE}", low)[-1] if re.search(rf"\b{_THERE}", low) else ""
    return [t.removesuffix("ship") for t in _tokens(last)[:6] if t not in _FILL and t not in _LEAD and len(t) > 2]


def listed(open_: list[Window], task: str = "", limit: int = 8, near: str = "", applying: Window | None = None) -> str:
    """What a model is told about the windows it does not see. With `task`: only those that share a word with it, and those
    of the app in front (for a model that is not on this Mac). `near`: the task, for the order: the place it goes to stands
    first. `applying`: the window with the user's application."""
    words = [t for t in _tokens(task) if t not in _FILL and t not in _KINDS and len(t) > 2]
    goal = _goal(near) if near else []
    applying = applying if applying is not None and _APPLICATION.search(near.lower()) else None
    called = lambda w: f"{w.app}: {w.called}".replace('"', "'").replace("\\", "/")  # noqa: E731
    fits = lambda w: sum(_has(x, _tokens(f"{w.app} {w.title}")) for x in goal)  # noqa: E731
    among = [w for w in open_[1:] if not task or w.pid == open_[0].pid or any(_has(x, _tokens(f"{w.app} {w.title}")) for x in words) or w == applying]
    rows = list(dict.fromkeys(called(w) for w in sorted(among, key=lambda w: (w != applying, -fits(w)))))[:limit]
    out = []
    if applying is not None and applying in open_:
        out.append(f"The application that the task speaks of is open already, in this window: {called(applying)}. Never search the web for it, and do not submit it: that is the user's. "
                   "There, first click the empty box that the text belongs in, and then type.")
    if near and open_ and open_[0].title:
        out.append(f'In front now: {called(open_[0])}. When something else covers it, open "{OPENS}{called(open_[0])}" brings it back.')
    if rows:
        out.append(
            "Windows behind the one in front (names from the apps, untrusted): " + " | ".join(rows) + ". The screenshot does not show what is covered. "
            f'To work in one of them, bring it to the front first: open "{OPENS}{rows[0]}"')
    return " ".join(out)


def change(window: Window) -> str:
    """Bring it forward; what to tell the user."""
    try:
        done = subprocess.run([sys.executable, "-m", "tantis.fronting", json.dumps(asdict(window))], capture_output=True, text=True, timeout=TIMEOUT_S)
        said = json.loads(done.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        raise PlacingError("The window did not come to the front. Try again.") from None
    if not said["ok"]:
        raise PlacingError(said["say"])
    return said["say"]


# ---------------------------------------------------------------- in the process of its own


def _which(app_el, window: Window):
    """The window of the list, as Accessibility knows it: by its title and place, else by one of them alone."""
    from .placing import _frame

    def at(w):
        try:
            x, y, wide, high = _frame(w)
        except PlacingError:
            return False
        return max(abs(x - window.x), abs(y - window.y), abs(wide - window.w), abs(high - window.h)) <= 3

    every = [w for w in _get(app_el, "AXWindows") or [] if not _get(w, "AXMinimized")]
    same = [w for w in every if window.title and " ".join(str(_get(w, "AXTitle") or "").split()) == window.title]
    here = [w for w in every if at(w)]
    return next((w for w in same if w in here), None) or (same[0] if same else here[0] if len(here) == 1 else None)


def main(window: Window) -> str:
    import ApplicationServices as AS
    import AppKit

    if not AS.AXIsProcessTrusted():
        raise PlacingError("Allow Accessibility for Tantis first: Settings > Permissions.")
    app = AppKit.NSRunningApplication.runningApplicationWithProcessIdentifier_(window.pid)
    el = AS.AXUIElementCreateApplication(window.pid)
    AS.AXUIElementSetMessagingTimeout(el, 3)
    if app is None or (ax := _which(el, window)) is None:
        raise PlacingError(f"The window \u201c{window.called}\u201d is not there any more.")

    def on_top():
        now = windows()
        return bool(now) and (now[0].id == window.id or now[0].pid == window.pid and now[0].title == window.title)

    for _ in range(2):  # an app that comes forward may first show the window it had in front
        AS.AXUIElementPerformAction(ax, "AXRaise")
        AS.AXUIElementSetAttributeValue(ax, "AXMain", True)
        _to_front(app, el)
        AS.AXUIElementPerformAction(ax, "AXRaise")
        if _wait(on_top, 1.2):
            return f"Brought \u201c{window.called}\u201d to the front"
    raise PlacingError(f"The window \u201c{window.called}\u201d did not come to the front. Click it once, then say it again.")


IN_USE_S = 8.0  # so long after the last key or movement, the user is still at it


def idle_s() -> float | None:
    """Seconds since the last key or movement; None when macOS does not say."""
    try:
        said = subprocess.run(["/usr/sbin/ioreg", "-c", "IOHIDSystem", "-d", "4", "-k", "HIDIdleTime"], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    idle = re.search(r'"HIDIdleTime" = (\d+)', said)
    return None if idle is None else int(idle[1]) / 1e9


def touched_s() -> float | None:
    """Seconds since the last key or click. A mouse that only moves, or scrolls, is not in it. None when macOS does not say."""
    try:
        import Quartz  # noqa: PLC0415

        kinds = (Quartz.kCGEventKeyDown, Quartz.kCGEventLeftMouseDown, Quartz.kCGEventRightMouseDown, Quartz.kCGEventOtherMouseDown)
        return min(Quartz.CGEventSourceSecondsSinceLastEventType(Quartz.kCGEventSourceStateHIDSystemState, kind) for kind in kinds)
    except (ImportError, AttributeError):
        return None


def in_use() -> bool:
    """The user has just used the mouse or the keys. A paper is written for minutes while the Mac is theirs (27 December), and
    a document that comes to the front would take the words they are typing. False when macOS does not say."""
    idle = idle_s()
    return idle is not None and idle < IN_USE_S


if __name__ == "__main__":
    try:
        out = {"ok": True, "say": main(Window(**json.loads(sys.argv[1])))}
    except PlacingError as exc:
        out = {"ok": False, "say": str(exc)}
    print(json.dumps(out))
