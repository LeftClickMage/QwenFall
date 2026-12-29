"""Instant commands: a small English grammar matched before any model call.

    open <app or folder>       -> open "<name>" (no such app: its website, or Spotlight in Drive on a Mac, else Google)
    open youtube and look up <words> | find me <words> on reddit
                               -> open "<address of the results>" (websites.site_search)
    scroll up|down [N]         -> scroll X Y 0 DY   (N notches of 3 lines, default 3)
    scroll down a [full] page | page down | scroll up 2 pages | half a page
                               -> scroll X Y 0 DY   (a page is 85% of the frame height)
    next tab | previous tab    -> press control+tab | press control+shift+tab
    go to tab 3 | first tab    -> press cmd+3 | cmd+1   (macOS, up to 8, in a known browser)
    zoom in | zoom out         -> press cmd+= | press cmd+-   (ctrl on Windows and Linux)
    close this tab | reopen the last tab -> press cmd+w | cmd+shift+t   (ctrl off macOS)
    pause the video | resume | mute the video | activate captions | play it at 1.5x
    next video | start the video over | theater mode | skip the ad
                               -> the player's own key (video_lines)
    like this video | dislike it | take my like back
                               -> the page's own button, unless it is so already (likes.py)
    find | open the find bar | go back | go forward | reload | new tab | undo
    (and Spanish: buscar en esta página, atrás, adelante, recargar, nueva pestaña, deshacer)
                               -> press cmd+f | cmd+[ | cmd+] | cmd+r | cmd+t | cmd+z
                                  (ctrl+f, alt+left, alt+right, ctrl+r, ctrl+t, ctrl+z off macOS)
                                  all but undo only in a known browser (is_browser)
    open a new note | a new tab in Safari | open TextEdit and make a new document
                               -> open "<app>", then press cmd+n or cmd+t (macOS, and
                                  only in apps known to use that key)
    quit <app> | quit          -> quit "<app>" (macOS; alone: the app in front). Always asks first.
    press <key chord>          -> press <chord>
    volume 7 | volume 70% | volume half | volume up a bit | mute the computer
                               -> the Mac's own volume (volume.py; macOS only)
    move this window | this Safari tab to the left side of my screen | maximize this window
                               -> macOS puts it there (placing.py; macOS only); an app that is not open stays so
    open Notes and move it to the right side of the screen  -> opened first
    close this window | close the Notes window
                               -> its red button (closing.py; macOS only); the app and its other windows stay
    quit this window           -> quit "<the app in front>"
    open this link in Helium | move this page from Safari to Chrome
                               -> the page's address, opened in the other browser (passing.py; macOS only)
    play my video in picture in picture mode | put it in PiP | close picture in picture
                               -> the item in the video's own menu (floating.py; macOS only)
    click | double click | right click   -> at the pointer
    type <text>                -> type "<text>"
    type exactly this: <words> -> type "<words>", all of them as heard, whatever they say
    type this exactly: <words>    (the same)
    type this: <words>            (the same)
    again | a little more      -> within 15 s of a scroll: the same scroll
                                  (a little more: half of it)
    another page | one more page -> the same scroll again within 15 s, else one page down

A match becomes ordinary command lines. The session runs them through the
safety gate and its mode (dry-run, background, drive) exactly like lines a
model wrote. Anything else, including a phrase that only looks like one of
these ("open the settings and turn on dark mode", "type a reply to Anna"),
returns None and goes to the model as before. No model, network or key is
needed for a match.
"""

from __future__ import annotations

import difflib
import math
import re
import subprocess
from dataclasses import dataclass, replace

from . import arranging, closing, engines, extra_keys, floating, here, likes, passing, placing, playing, site_tab, small_asks, wordings
from .act.keys import parse_combo
from .commands import MAX_OPEN_CHARS as MAX_LINK_CHARS
from .commands import MAX_PRESSES, MAX_TYPE_CHARS, REPEATED_KEYS, app_name, quote
from .open_links import instant_link, link_error
from .own_name import OWN_NAME
from .platforms import resolve_platform
from .volume import asked as volume_asked
from .about_page import page_about
from .search_engine import as_google
from .websites import google_search, known_site, next_sentence, picture_search, plays_one, site_search, website

REPEAT_WINDOW_S = 15.0
NOTCH_PX = 120  # one scroll notch: 3 lines of 40 px in screenshot space
DEFAULT_NOTCHES = 3
MAX_NOTCHES = 30
MAX_OPEN_CHARS = 60
PAGE_FRACTION = 0.85  # a page: this much of the frame height, so a little context stays
MAX_PAGES = 10

# Words that make a phrase a task for the model rather than an instant command.
_TASKY = re.compile(
    r"\b(and|then|in|into|on|onto|to|with|for|from|at|about|after|before|until|so|that|which|if)\b|[,;:!?]", re.I
)
_ENDS_IN = re.compile(r"(?<=\w)[\s-]+(?:in|on)$", re.I)
_NOT_IN_A_NAME = re.compile(r"\b(?:does|is|wo|did|ca)n['’]t\b|\s(?:tomorrow|tonight|later)$", re.I)
_ARTICLE = re.compile(r"^(a|an|the|my|some|this|that|new)\b", re.I)
_OPEN_NAME = re.compile(r"^[\w .'&+~/-]+$")
# Also what people say while they think: "Uh pull up IMDb", "And then can you
# look up ..." went to the model for that one word (19 December).
_POLITE = re.compile(
    rf"^(?:please[,\s]+|(?:(?:hey|ok|okay)\s+)?{OWN_NAME}[,\s]+|(?:can|could|will|would) (?:you|u|ya)\s+"
    r"|(?:uh+|um+|uhm|er|so|well|okay|ok|alright|now|just|and(?:\s+then)?|then)[,\s]+(?=\S+\s+\S|\w+\W*$))+",
    re.I,
)
# For trailing words (also app, folder and key below), match only the last
# separator and strip the rest. On a miss, \s+ retries at every space in a run.
_PLEASE_SUFFIX = re.compile(r"\splease[.!]*$", re.I)
# Everything after "type exactly this" is text, never a task. Speech may come
# with the colon, another mark, the word "colon" or nothing in its place.
# "This exactly" counts too (18 December: "Type this exactly. Maybe I'll get a
# drink." went to the model, which typed the whole sentence).
#
# "Type this" alone counts as well (the owner's wish, 20 December), with a colon
# or another mark after it, or with words that do not go on about where or how:
# "type this in the search box" and "type this and press return" are requests.
_EXACTLY = re.compile(
    r"^(type\s+(?:out\s+)?(?:exactly\s+(?:this|the\s+following|what\s+i\s+say)"
    r"|(?:this|the\s+following)(?:\s+out)?(?:\s+(?:exactly|word\s+for\s+word))(?!\s+(?:as|like|how|the\s+way|where|when|in|into|on)\b)"
    r"|this(?:\s+(?:out|for\s+me|please|text|message|sentence|word|phrase))?(?=\s*:|\s+colon\b)"
    r"|this(?:\s+out)?(?=\s*[.,;…–—-])(?!\W*(?:(?:and|then)\b|(?:please|now|for\s+me|thanks|thank\s+you)\W*$))"
    r"|this(?:\s+out)?(?!\s*[.,;…–—-])(?!\s+(?:as|like|how|the\s+(?:way|same)|where|when|while|in|into|inside|on|onto|at|to|under|below|above"
    r"|next|for|from|with|without|using|again|twice|up|down|out|over|here|there|now|please|and|then|instead|after|before|exactly"
    r"|word|words|text|message|sentence|phrase|paragraph|line|email|e-mail|letter|essay|page|document|code|number|address"
    r"|name|link|url|password|thing|stuff|one)\b)(?!'))"
    r")\b(?:\s+colon\b)?[\s:;,.…–—-]*",
    re.I,
)
# What speech-to-text makes of a short "quit": "Quick messages", "Crit message".
# Only with an app's name after it, and then it asks first: it is a guess.
_HEARD_QUIT = re.compile(r"^(?:quick|crit|quid|quite|grit|quip|kwit|kit|quitt?)\s+(.+)$", re.I)
# "Okay, quit Messages for me", "I want you to quit out of Messages now".
_SAYS_QUIT = re.compile(
    r"^(?:(?:ok|okay|now|just|and|so|please|let's|(?:can|could|would|will) you|(?:i|i'd) (?:want|need|like) you to)[\s,]+)*"
    r"(?:quit|exit)(?:\s+out\s+of)?(?:\s+(.*))?$",
    re.I | re.S,
)
_QUIT_TAIL = re.compile(r"(?:[\s,]+(?:for me|right now|now|please|immediately|instantly))+[.!?]*$", re.I)
_COMMON_APPS = frozenset(
    "messages message mail notes safari orion zen helium chrome photos music calendar reminders maps facetime finder preview terminal"
    " discord slack teams zoom spotify raycast rectangle onedrive outlook word excel powerpoint figma steam notion obsidian"
    " settings activitymonitor textedit vscode xcode whatsapp telegram signal podcasts tv books news stocks weather shortcuts".split()
)


def types_this(text: str) -> bool:
    """Whether `text` begins with "type this" and its words are to be typed."""
    return _EXACTLY.match(_POLITE.sub("", text.strip())) is not None


def with_colon(text: str) -> str:
    """`text` as it is shown once it is clear that the words after "type this"
    are to be typed: "Type this hello" is "Type this: hello"."""
    start = _POLITE.match(text.lstrip())
    cut = len(text) - len(text.lstrip()) + (start.end() if start else 0)
    m = _EXACTLY.match(text[cut:])
    if m is None or not text[cut + m.end() :].strip():
        return text
    return f"{text[:cut]}{m[1]}: {text[cut + m.end() :]}"


def _more_than_a_name(name: str) -> bool:
    """Words of a longer request after "open" or "quit" ("Safari and Notes").
    A last "in" or "on" has nothing after it, so it belongs to the name: "quit
    Fade In" went to the model, which clicked for a minute (19 December)."""
    # "open Notes. Play it faster.", "quit Spotify doesn't work", "open Notes tomorrow"
    return bool(_TASKY.search(_ENDS_IN.sub("", name)) or _NOT_IN_A_NAME.search(name)) or next_sentence(name)


def plain_name(name: str) -> str:
    """ "Ray Cast", "one drive" -> "raycast", "onedrive"."""
    return re.sub(r"[^a-z0-9]", "", name.lower())


MAX_EXACT_CHARS = 10 * MAX_TYPE_CHARS
_SCROLL = re.compile(
    r"^scroll\s+(up|down)(?:\s+(?:by\s+)?(\d{1,3})(?:\s+(?:times|notches|steps|lines))?|\s+(a\s+(?:little\s+)?bit|a\s+little|a\s+lot|more))?$",
    re.I,
)
_NUM = {"a": 1, "one": 1, "1": 1, "two": 2, "three": 3, "four": 4, "five": 5}
_PAGE_SCROLL = re.compile(
    r"^(?:scroll|go|move)\s+(up|down)\s+(?:by\s+)?"
    r"(?:(half)\s+(?:a\s+|of\s+a\s+)?|(a|one|two|three|four|five|\d{1,2})\s+(?:full\s+|whole\s+|entire\s+)?)"
    r"(?:page|screen)s?$",
    re.I,
)
_PAGE_KEY = re.compile(r"^page\s+(up|down)$", re.I)
_ANOTHER_PAGE = re.compile(r"^(?:another|one\s+more|next)\s+(?:full\s+)?(?:page|screen)$|^another(?:\s+one)?$", re.I)
PLAIN_PAGES = 0.8  # "scroll down" with no amount: nearly a page (the owner: "scroll more each time")
TO_THE_END = 60_000  # px: "scroll to the top"; the page stops there by itself
_TAB = re.compile(r"^(?:(?:go|switch)\s+to\s+)?(?:the\s+)?(next|previous|prev)\s+tab$", re.I)
# Command-1 to Command-8 in every browser (23 December). "The last tab" is the one before this one.
_NTH = {w: i for i, w in enumerate("first second third fourth fifth sixth seventh eighth".split(), 1)} | {w: i for i, w in enumerate("one two three four five six seven eight".split(), 1)}
_NTH_TAB = re.compile(
    r"(?:(?:go|switch|jump|move|change|skip|flip|take\s+me)\s+(?:back\s+|over\s+)?to\s+|open\s+|show(?:\s+me)?\s+|select\s+)?(?:the\s+)?"
    r"(?:(?P<nth>first|second|third|fourth|fifth|sixth|seventh|eighth)\s+(?:browser\s+)?tab|tab\s+(?:number\s+)?(?P<n>[1-8]|one|two|three|four|five|six|seven|eight))"
)
_ZOOM = re.compile(r"^zoom\s+(in|out)$", re.I)
_CLICK = re.compile(r"^(?:(double|right)[\s-]+)?click(?:\s+(?:here|there|it|that))?$", re.I)
# Common app shortcuts, English and Spanish, by exact phrasing only: anything
# longer ("find Jev on this page", "go back to the inbox") goes to the model.
# Each is one key chord, so nothing is typed and no text field is involved.
_SHORTCUT_PHRASES = {
    "find": (
        r"find|find\s+(?:on|in)\s+(?:this\s+|the\s+)?page|(?:open|show)\s+(?:the\s+)?find(?:\s+bar)?"
        r"|search\s+(?:on\s+)?(?:this|the)\s+page"
        r"|abr[ea]\s+(?:la\s+)?barra\s+de\s+b[uú]squeda|buscar\s+en\s+(?:la|esta)\s+p[aá]gina"
    ),
    "back": r"(?:go\s+)?back|go\s+back\s+(?:a|one)\s+page|(?:go|take\s+me|head|get)\s+(?:back\s+)?to\s+(?:the\s+)?(?:(?:previous|last)\s+(?:web\s*)?(?:page|site|website)|page\s+(?:before|i\s+was\s+(?:just\s+)?on)(?:\s+this(?:\s+one)?)?)|(?:the\s+)?previous\s+page|(?:ir\s+)?atr[aá]s|vuelve\s+atr[aá]s|volver(?:\s+atr[aá]s)?|regresar",
    "forward": r"go\s+forward|(?:ir\s+)?adelante|avanzar",  # a bare "forward" could mean an email
    "reload": (
        r"(?:reload|refresh)(?:\s+(?:the|this)\s+page)?"
        r"|(?:recarga|recargar|actualiza|actualizar)(?:\s+(?:la|esta)\s+p[aá]gina)?"
    ),
    "close_tab": (
        r"close\s+(?:(?:out|down)\s+)?(?:of\s+)?(?:(?:this|the|that|my)\s+)?(?:(?:current|open)\s+)?(?:browser\s+)?tab(?:\s+(?:here|out|down))?"
        r"|close\s+(?:out\s+(?:of\s+)?)?(?:this|that|the)\s+(?:web\s*)?(?:page|site)"
    ),
    "reopen_tab": (
        r"(?:re-?open|bring\s+back|restore|undo\s+clos(?:e|ing))\s+(?:(?:the|that|this|my)\s+)?"
        r"(?:(?:last|closed|last\s+closed|previous)\s+)?tab|open\s+(?:the\s+)?(?:last\s+)?closed\s+tab"
    ),
    "new_tab": r"(?:open\s+)?(?:a\s+)?new\s+tab|(?:abr[ea]\s+)?(?:una\s+)?nueva\s+pesta[nñ]a",
    # 22 December: these took the model 5 to 10 s. Exact phrases only: "copy this question into my notes" is a task.
    "copy": r"copy(?:\s+(?:this|that|it))?|copy\s+(?:the\s+)?(?:selected\s+text|selection|text\s+i\s+(?:have\s+)?selected)",
    "paste": r"paste(?:\s+(?:this|that|it)(?:\s+(?:here|in))?|\s+here|\s+in)?",
    "select_all": r"select\s+(?:all|everything|all\s+(?:of\s+)?(?:the\s+|this\s+)?text|all\s+of\s+(?:it|this))",
    "redo": r"redo(?:\s+(?:that|it|this))?",
    "minimize": r"minimi[sz]e(?:\s+(?:this|the|that|my|current|it))*(?:\s+(?:window|app|browser|screen))?",
    "new_window": r"(?:open\s+(?:up\s+)?|make\s+|start\s+)?(?:a\s+|another\s+)?(?:brand\s+)?new\s+(?:browser\s+)?window",
    "private_window": r"(?:open\s+(?:up\s+)?|start\s+|make\s+)?(?:an?\s+|another\s+)?(?:new\s+)?(?:private|incognito)(?:\s+browsing)?\s+(?:window|tab)|go\s+incognito",
    "zoom_reset": r"reset\s+(?:the\s+)?(?:page\s+)?zoom|zoom\s+(?:back\s+)?to\s+(?:normal|100\s*(?:%|percent)?|actual\s+size)|(?:set\s+(?:the\s+)?zoom\s+(?:back\s+)?to\s+)(?:normal|100\s*(?:%|percent)?)|(?:actual|normal|default)\s+(?:size|zoom)",
    "bookmark": r"(?:book\s?mark|add\s+a\s+book\s?mark\s+(?:for|to))\s+(?:this|the)(?:\s+(?:web\s*)?(?:page|site))?",
    "hide": r"hide\s+(?:(?:this|the)\s+)(?:(?:current|front)\s+)?(?:app|application)",
    "undo": r"undo(?:\s+(?:that|it|this))?|deshac(?:er|e)(?:\s+eso)?",
}
_SHORTCUT = re.compile("^(?:" + "|".join(f"(?P<{name}>{rx})" for name, rx in _SHORTCUT_PHRASES.items()) + ")$", re.I)
# These keys mean something else outside a browser: cmd+r is Run in Xcode and
# Reply in Mail, cmd+[ outdents in code editors, cmd+t opens the Fonts panel
# in Mail, cmd+f finds in the source, not on a page. They run locally only
# when the app input goes to is a known browser; anywhere else (or when the
# brain does not know the app) the phrase goes to the model. Undo is global.
BROWSER_ONLY = frozenset({"new_window", "private_window", "zoom_reset", "bookmark", "find", "back", "forward", "reload", "new_tab", "close_tab", "reopen_tab"})
# Browser app names as the clients report them (macOS localizedName, the
# Windows and Linux target's name), lowercased, without ".exe".
_BROWSER_NAMES = frozenset(
    {
        "chrome",
        "msedge",
        "edge",
        "arc",
        "orion",
        "zen",
        "zen browser",
        "helium",
        "duckduckgo",
        "librewolf",
        "waterfox",
        "floorp",
        "vivaldi",
        "sigmaos",
        "dia",
        "comet",
        "thorium",
        "yandex",
        "whale",
        "naver whale",
        "epiphany",
        "gnome web",
        "konqueror",
    }
)
# Families with channels and editions: "Google Chrome Canary", "Firefox
# Developer Edition", "Safari Technology Preview", "Microsoft Edge Beta",
# "Orion RC", "Zen Twilight".
_BROWSER_FAMILY = re.compile(
    r"^(?:google\s+chrome|chromium|microsoft\s+edge|mozilla\s+firefox|firefox|safari|brave(?:\s+browser)?|opera|orion|zen)"
    r"(?:\s.*)?$"
)


def is_browser(app: str | None) -> bool:
    """True when `app` (a reported or target app name) is a known web browser."""
    if not isinstance(app, str):
        return False
    name = re.sub(r"\.exe$", "", app.strip().lower()).strip()
    return name in _BROWSER_NAMES or bool(_BROWSER_FAMILY.match(name))


def to_place(text: str, app: str | None = None) -> str | None:
    """The window or tab that `text` puts somewhere (placing.py), or None."""
    return placing.asked(text, _names_app(app), is_browser(app or ""))


def _names_app(app: str | None):
    """Whether a name is that of an app, with `app` in front."""
    return lambda name: plain_name(name) in _COMMON_APPS or name == (app or "").lower() or " " not in name and is_browser(name) or name in placing.installed()


def _running() -> list[str]:
    """The apps that are open, by their files: macOS keeps no fresh list for a process like this one."""
    try:
        out = subprocess.run(["/bin/ps", "-axo", "comm="], capture_output=True, text=True, timeout=2).stdout
    except (OSError, subprocess.TimeoutExpired):
        return []
    return sorted({m[1].lower() for m in re.finditer(r"/([^/\n]+)\.app/Contents/MacOS/", out)})


def _can_be_quit(name: str, app: str | None) -> bool:
    """Whether `name` is an app: a well-known, installed or open one, also misheard a little or by a part of its name.
    "Quit the quiz" and "quit asking" asked to quit apps of that name (23 December)."""
    plain = plain_name(name)
    if plain in _COMMON_APPS or plain == plain_name(app or "") or name.lower() in _PLAYERS or is_browser(name) or re.fullmatch(OWN_NAME, name, re.I):
        return True
    if _NO_APP_NAME.fullmatch(name):
        return False
    here = placing.installed()
    if not here:
        return True  # the brain is not on that Mac: the client looks for the app, and quits none if there is none
    for names in (list(here), _running()):
        if any(plain == plain_name(n) or len(plain) >= 4 and f" {name.lower()} " in f" {n} " for n in names):
            return True
        if len(plain) >= 5 and not plain.endswith("ing") and difflib.get_close_matches(plain, [plain_name(n) for n in names], 1, 0.8):
            return True
    return False


def _shortcut_keys(name: str, platform: str | None, app: str | None = None) -> tuple[str, ...]:
    mac = resolve_platform(platform) == "macos"
    if name == "back":
        return ("cmd", "[") if mac else ("alt", "left")
    if name == "forward":
        return ("cmd", "]") if mac else ("alt", "right")
    if name == "redo":
        return ("cmd", "shift", "z") if mac else ("control", "y")
    if name == "reopen_tab":
        return ("cmd" if mac else "control", "shift", "t")
    if name == "private_window":
        return engines.private_keys(app, mac)
    key = {"find": "f", "reload": "r", "new_tab": "t", "undo": "z", "close_tab": "w", "copy": "c", "paste": "v", "select_all": "a", "minimize": "m", "new_window": "n", "zoom_reset": "0", "bookmark": "d", "hide": "h"}[name]
    return ("cmd" if mac else "control", key)


_REPEAT = re.compile(
    r"^(?:(again|once\s+more|one\s+more\s+time|keep\s+going|keep\s+scrolling|scroll\s+more|more)"
    r"|((?:a\s+)?(?:little|tiny|bit|wee)(?:\s+bit)?\s+more))$",
    re.I,
)


# "A new note in Notes": the item, and the apps where this key makes one
# (macOS). In any other app the key may do something else (cmd+n is a new
# message in Mail, cmd+t the Fonts panel), so the model looks first.
_TABBED = {
    "safari": "Safari",
    "chrome": "Google Chrome",
    "google chrome": "Google Chrome",
    "firefox": "Firefox",
    "edge": "Microsoft Edge",
    "microsoft edge": "Microsoft Edge",
    "brave": "Brave Browser",
    "brave browser": "Brave Browser",
    "arc": "Arc",
    "opera": "Opera",
    "vivaldi": "Vivaldi",
    "zen": "Zen",
    "zen browser": "Zen",
    "orion": "Orion",
    "helium": "Helium",
    "finder": "Finder",
    "terminal": "Terminal",
    "iterm": "iTerm",
    "iterm2": "iTerm",
}
_NEW_ITEMS: dict[str, tuple[str, dict[str, str]]] = {
    "note": (
        "n",
        {"notes": "Notes", "note": "Notes", "apple notes": "Notes", "stickies": "Stickies"}
        | {"bear": "Bear", "obsidian": "Obsidian"},
    ),
    "tab": ("t", _TABBED),
    "window": ("n", _TABBED),
    "document": (
        "n",
        {"textedit": "TextEdit", "text edit": "TextEdit", "pages": "Pages", "numbers": "Numbers"}
        | {"keynote": "Keynote", "word": "Microsoft Word", "excel": "Microsoft Excel"}
        | {"microsoft word": "Microsoft Word", "microsoft excel": "Microsoft Excel"}
        | {"powerpoint": "Microsoft PowerPoint", "microsoft powerpoint": "Microsoft PowerPoint"},
    ),
}
_NEW_VERB = r"(?:open(?: up)?|make|create|start|add)"
_NEW_ITEM = r"(?:(?:a|another) )?(?:(?:brand )?new|blank)(?: blank)? (?P<item>note|tab|window|document)"
_APP = r"(?:the |my )?(?P<app>[a-z0-9][a-z0-9 ]{0,30}?)(?: app| application)?"
_NEW_IN_APP = re.compile(rf"(?:{_NEW_VERB} (?:me )?)?{_NEW_ITEM}(?: (?:in|on|with|using) {_APP})?")
_APP_THEN_NEW = re.compile(
    rf"(?:open(?: up)?|go to|switch to) {_APP},? (?:and )?(?:then )?{_NEW_VERB} (?:me )?{_NEW_ITEM}"
)

# "quit" names one app; these words are not one.
_NO_APP = re.compile(
    r"\b(?:all|every|everything|other|apps|applications|tabs?|windows?|it|that|job|task|trying|doing|theat(?:er|re)|full\s?-?screen|mode|view|captions?|subtitles?|meeting|call)\b", re.I
)
# "Exit the meeting", "quit smoking"
_NO_APP_NAME = re.compile(r"(?:(?:this|that)\s.*|game|quiz|exam|test|chat|conversation|page|site|website|video|smoking|complaining|playing\b.*|talking\b.*|asking\b.*|making\b.*|being\b.*)", re.I)
_FRONT_APP = re.compile(r"this|(?:(?:the|this) )?(?:(?:current|front|frontmost|open) )?(?:app|application)", re.I)
_NEW_THINGS = re.compile(r"\b(?:new|blank)\s+(?:note|tab|window|document)s?$", re.I)


# "Open his channel", "open the first video": Spotlight was asked for an app of that name.
_ON_THE_PAGE = re.compile(
    r"^(?:his|her|their|its|this|that|these|those|first|second|third|fourth|fifth|last|next|previous|top|bottom|newest|latest|oldest|another)\s+\S"
    r"|\btab\b|^full\s*-?\s*screen\b"
    r"|\b(?:channel|video|email|e-mail|message|link|result|post|comment|playlist|profile|homepage|description|transcript|sidebar|dropdown)s?$",
    re.I,
)


def _new_item(request: str, app: str | None) -> Intent | None:
    """The `new` intent for "open a new note in the Notes app", or None. Only
    the whole request counts: "a new note about the trip" is the model's."""
    words = " ".join(request.lower().rstrip("?").split()) if len(request) <= 120 else ""
    words = re.sub(r" (?:for me|right now|now)\b", "", words)
    m = _NEW_IN_APP.fullmatch(words) or _APP_THEN_NEW.fullmatch(words)
    if m is None:
        return None
    key, apps = _NEW_ITEMS[m["item"]]
    name = m["app"]
    if name is None:
        # Without an app only a note has a home: the notes app in front, else Notes.
        if m["item"] != "note":
            return None
        target = apps.get((app or "").lower(), "Notes")
    elif name in apps:
        target = apps[name]
    else:
        return None
    return Intent("new", text=target, keys=("cmd", key))


# Pause and the like: a click on the picture took the 4B 7 to 40 s, and three
# tries (19 December). "Play the video" is left out: it may be one to open first.
_THE_VIDEO = r"(?:\s+(?:(?:the|this|that|my)\s+)?(?:(?:youtube\s+)?(?:video|clip|movie|film|show|episode|song|music|playback|stream|podcast)|it|this))"
_CAPTIONS = r"(?:the\s+|my\s+|some\s+)?(?:(?:youtube|video)\s+)?(?:closed[\s-]+)?(?:caption(?:s|ing)?|subtitles?|subs|cc)"
_THEATER = r"(?:theat(?:er|re)|cinema)\s+(?:mode|view)"
_ON_YOUTUBE = r"(?:\s+(?:on|in|for)\s+(?:youtube|(?:this|the)\s+(?:youtube\s+)?video))?"
_VIDEO_WORD = r"(?:youtube\s+)?(?:video|clip|movie|film|show|episode|stream|podcast)"
_ITS_SOUND = rf"(?:(?:the|this|that|my)\s+{_VIDEO_WORD}'?s?\s+(?:sound|audio|volume)|(?:the\s+)?(?:sound|audio|volume)\s+(?:of|on|in|for)\s+(?:the|this|that|my)\s+{_VIDEO_WORD})"
_VIDEO_KEYS = {
    "pause": rf"pause{_THE_VIDEO}?|(?:stop|halt)(?:\s+playing)?{_THE_VIDEO}(?<!\bit)|put{_THE_VIDEO}\s+on\s+pause",
    "resume": (
        rf"(?:resume|un-?pause)(?:\s+playing)?{_THE_VIDEO}?|(?:continue|keep)\s+playing{_THE_VIDEO}?"
        rf"|continue{_THE_VIDEO}(?<!\bit)|press\s+play|hit\s+play"
    ),
    "unmute": rf"unmute{_THE_VIDEO}?|(?:turn|switch|put)\s+(?:(?:back\s+)?on\s+{_ITS_SOUND}|{_ITS_SOUND}\s+(?:back\s+)?on)|give{_THE_VIDEO}\s+(?:its\s+)?(?:sound|audio)\s+back",
    "mute": rf"(?:mute|silence){_THE_VIDEO}?|(?:turn|switch|shut)\s+(?:off\s+{_ITS_SOUND}|{_ITS_SOUND}\s+off)",
    "fullscreen_off": rf"(?:exit|leave)\s+full\s*screen{_THE_VIDEO}?",
    "fullscreen": rf"(?:go\s+|make{_THE_VIDEO}\s+|enter\s+)?full\s*screen{_THE_VIDEO}?",
    # 21 December: "Activate captions" went to the model, which clicked about for 12 s.
    "captions_on": (
        rf"(?:(?:turn|switch|put)\s+on|show(?:\s+me)?|enable|activate|start|use|add|display|open|give\s+me|i\s+(?:want|need))\s+{_CAPTIONS}{_ON_YOUTUBE}"
        rf"|(?:turn|switch|put)\s+{_CAPTIONS}\s+(?:back\s+)?on{_ON_YOUTUBE}|{_CAPTIONS}\s+(?:back\s+)?on"
    ),
    "captions_off": (
        rf"(?:(?:turn|switch|take)\s+off|hide|disable|deactivate|remove|stop|close|get\s+rid\s+of|no(?:\s+more)?)\s+{_CAPTIONS}{_ON_YOUTUBE}"
        rf"|(?:turn|switch|take)\s+{_CAPTIONS}\s+(?:back\s+)?off{_ON_YOUTUBE}|{_CAPTIONS}\s+off"
    ),
    "captions": rf"(?:toggle\s+)?{_CAPTIONS}",  # the other way round, whatever it is
    # 20 December: "Can you open theater mode?" opened an app of that name by Spotlight.
    "theater_off": (
        rf"(?:exit|leave|turn\s+off|switch\s+off|close|deactivate|disable|stop|get\s+out\s+of|quit)\s+(?:the\s+)?{_THEATER}{_ON_YOUTUBE}"
        rf"|(?:turn|switch)\s+(?:the\s+)?{_THEATER}\s+off{_ON_YOUTUBE}|(?:the\s+)?{_THEATER}\s+off"
    ),
    "theater": (
        rf"(?:(?:go\s+(?:in)?to|enter|turn\s+on|switch\s+(?:on|to)|open|activate|enable|start|use|put\s+(?:it|the\s+video)\s+(?:in|on)|toggle)\s+)?(?:the\s+)?{_THEATER}{_ON_YOUTUBE}"
        rf"|(?:turn|switch)\s+(?:the\s+)?{_THEATER}\s+on{_ON_YOUTUBE}|(?:the\s+)?{_THEATER}\s+on"
    ),
    "next": r"(?:(?:play|go\s+to|skip\s+to|watch)\s+)?(?:the\s+)?next\s+(?:youtube\s+)?video",
    "restart": rf"restart{_THE_VIDEO}|start{_THE_VIDEO}\s+over|(?:play|start){_THE_VIDEO}\s+(?:again\s+)?from\s+the\s+(?:beginning|start)|replay{_THE_VIDEO}",
    "faster": rf"(?:speed{_THE_VIDEO}\s+up|speed\s+up{_THE_VIDEO}|(?:play|make){_THE_VIDEO}\s+(?:a\s+(?:bit|little)\s+)?faster|play\s+faster)",
    "slower": rf"(?:slow{_THE_VIDEO}\s+down|slow\s+down{_THE_VIDEO}|(?:play|make){_THE_VIDEO}\s+(?:a\s+(?:bit|little)\s+)?slower|play\s+slower)",
    "skip_ad": r"skip\s+(?:(?:the|this|that|these)\s+)?(?:ads?|adverts?|advertisements?|commercials?)",
    # 28 December: what else YouTube's player does by a key or a button.
    "chapter_next": r"(?:(?:go|skip|jump|move)\s+(?:ahead\s+|forward\s+)?(?:on\s+)?to\s+|skip\s+(?:to\s+)?|play\s+)?(?:the\s+)?next\s+(?:video\s+)?chapter(?:\s+(?:of|in)\s+(?:the|this)\s+video)?|skip\s+(?:this|the)\s+chapter",
    "chapter_previous": r"(?:(?:go|skip|jump|move)\s+(?:back\s+)?(?:to\s+)?|play\s+)?(?:the\s+)?(?:previous|last)\s+(?:video\s+)?chapter(?:\s+(?:of|in)\s+(?:the|this)\s+video)?|go\s+back\s+(?:a|one)\s+chapter",
    "miniplayer_off": r"(?:exit|leave|close|turn\s+off|get\s+out\s+of)\s+(?:the\s+)?mini[\s-]?player(?:\s+mode)?",
    "miniplayer": rf"(?:(?:open|use|turn\s+on|switch\s+to|enter|go\s+to|show)\s+(?:the\s+)?|put\s+(?:{_THE_VIDEO.replace(chr(92) + 's+', '', 1)}|it)\s+in\s+(?:the\s+|a\s+)?)?mini[\s-]?player(?:\s+mode)?",
    "autoplay_off": r"(?:turn|switch)\s+(?:off\s+(?:the\s+)?auto[\s-]?play|(?:the\s+)?auto[\s-]?play\s+off)|(?:disable|stop|deactivate)\s+(?:the\s+)?auto[\s-]?play(?:ing)?|(?:the\s+)?auto[\s-]?play\s+off",
    "autoplay_on": r"(?:turn|switch)\s+(?:on\s+(?:the\s+)?auto[\s-]?play|(?:the\s+)?auto[\s-]?play\s+on)|(?:enable|activate)\s+(?:the\s+)?auto[\s-]?play|(?:the\s+)?auto[\s-]?play\s+on",
}
_SPEED = re.compile(
    rf"^(?:(?:play|watch|set|put|change|make|turn|speed)(?:{_THE_VIDEO}(?:\s+speed)?|\s+the\s+(?:playback\s+)?speed)?\s+)?(?:(?:up\s+)?(?:at|to|on|in)\s+)?"
    r"(?:(?P<n>\d(?:\.\d{1,2})?|one|two|one\s+and\s+a\s+half|one\s+point\s+(?:two\s+five|five|seven\s+five))\s*(?:(?:x|times)(?:\s+(?:the\s+)?(?:playback\s+)?speed)?|(?:playback\s+)?speed)|(?P<w>normal|regular|double|half)\s+(?:playback\s+)?speed)$",
    re.I,
)
_SPEEDS = {
    "one": 1,
    "two": 2,
    "one and a half": 1.5,
    "one point five": 1.5,
    "one point two five": 1.25,
    "one point seven five": 1.75,
    "normal": 1,
    "regular": 1,
    "double": 2,
    "half": 0.5,
}
SKIP_AD = re.compile(r"\W*skip(?:\s+(?:ads?|advertisements?))?\W*", re.I)
# With one of these in front, "the video" is its own.
_OWN_VIDEO = re.compile(
    r"\b(?:zoom|teams|facetime|webex|discord|slack|skype|meet|final cut|davinci|resolve|premiere|after effects|imovie|capcut|obs|screenflow|handbrake|photos|photo booth|preview|finder|keynote|powerpoint|netflix|plex|infuse|mpv|movist|elmedia)\b", re.I
)


def video_beside(text: str, platform: str, app: str | None) -> Intent | None:
    """ "Pause the video" with Notes in front: the one in the browser. 23 December: such a request went to the 4B, which
    clicked an "Edit" button. `browser` "?": the browser that is furthest in front has to be looked up."""
    if not app or is_browser(app) or {plain_name(app), app.lower()} & _PLAYERS or _OWN_VIDEO.search(app) or not re.search(r"\b(?:video|youtube|captions|subtitles)\b", text, re.I):
        return None
    found = match(text, platform=platform, app="Safari")
    return replace(found, browser="?") if found is not None and found.kind == "video" else None


_ONLY_YOUTUBE = {
    "theater": "press t",
    "theater_off": "press t",
    "next": "press shift+n",
    "restart": "press 0",
    "faster": "press shift+.",
    "slower": "press shift+,",
    "miniplayer": "press i",
    "miniplayer_off": "press i",
    "chapter_next": "press alt+right",
    "chapter_previous": "press alt+left",
}


# "Play it at 1.5": a speed. Nobody says a time that way.
A_SPEED = re.compile(
    r"(?:(?:play|watch|run|put|set|make|change|turn|switch)\s+(?:(?:(?:the|this|that|my)\s+)?(?:video|clip|movie|show|episode|podcast|playback)|it|this|that)"
    r"\s+(?:(?:go|play|run)\s+)?(?:up\s+|down\s+|back\s+)?(?:(?:at|on|to|in)\s+)?|(?:play|watch|run)\s+(?:back\s+)?at\s+)(0?\.25|0?\.5|0?\.75|1\.25|1\.5|1\.75)", re.I,
)  # fmt: skip
_PART = {"two five": "25", "twenty five": "25", "two": "2", "five": "5", "fifty": "5", "five zero": "5", "five oh": "5", "seven five": "75", "seventy five": "75", "zero": "0", "oh": "0"}
_WHOLE = {"zero": "0", "oh": "0", "": "0", "one": "1", "two": "2"}
_SPOKEN_SPEED = re.compile(rf"\b(?:(zero|oh|one|two|[0-2])\s+)?point\s+({'|'.join(sorted(_PART, key=len, reverse=True))}|25|5|50|75)\b", re.I)
_PACE = r"(?:playback\s+|video\s+)?(?:speed|pace|rate|tempo)"
_AT_SPEED = [  # "one and a half" before "half": it was "one and 0.5x"
    (rf"(?:at\s+)?(?:one|1)\s+and\s+(?:a|one)\s+quarter(?:\s+times)?(?:\s+(?:(?:the|its|normal|regular)\s+)*{_PACE})?", "1.25x"),
    (rf"(?:at\s+)?(?:one|1)\s+and\s+(?:three|3)[\s-]+quarters?(?:\s+times)?(?:\s+(?:(?:the|its|normal|regular)\s+)*{_PACE})?", "1.75x"),
    (rf"(?:at\s+)?(?:one\s+and\s+a\s+half|1\s+and\s+a\s+half)\s+(?:times\s+)?(?:(?:the|its|normal|regular)\s+)*{_PACE}", "1.5x"),
    (rf"(?:at\s+)?(?:a\s+)?half[\s-]+(?:of\s+)?(?:(?:the|its|normal|regular)\s+)*{_PACE}|half\s+as\s+fast", "0.5x"),
    (rf"(?:at\s+)?(?:three|3)[\s-]+quarters?[\s-]+(?:of\s+)?(?:(?:the|its|normal|regular)\s+)*{_PACE}", "0.75x"),
    (rf"(?:at\s+)?(?:a\s+|one\s+)?quarter[\s-]+(?:of\s+)?(?:(?:the|its|normal|regular)\s+)*{_PACE}", "0.25x"),
    (rf"(?:at\s+)?(?:double|twice)\s+(?:(?:the|its|normal|regular)\s+)*{_PACE}|twice\s+as\s+(?:fast|quick(?:ly)?)|two\s+times\s+(?:faster|as\s+fast)", "2x"),
]  # fmt: skip
_PERCENT_SPEED = re.compile(rf"\b(25|50|75|100|125|150|175|200)\s*(?:%|percent)\s+(?:of\s+)?(?:(?:the|its|normal|regular)\s+)*{_PACE}\b", re.I)
_TO_A_SPEED = re.compile(
    rf"(?:(?:play|watch|set|put|change|make|turn|run|speed|slow|drop|have|get|take|bring|switch|go|bump|increase|raise|decrease|lower|reduce|i\s+(?:want|need))\s+)?"
    rf"(?:(?:the\s+|this\s+)?(?:playback|{_PACE})(?:\s+(?:of|on|for){_THE_VIDEO})?\s*|{_THE_VIDEO.replace(chr(92) + 's+', '', 1)}(?:'s)?(?:\s+{_PACE})?\s*)?"
    r"(?:(?:go|play|run|playing|running|going|be)\s+)?(?:(?:up|down|back)\s+)?(?:(?:to|at|by|in|on|be)\s+)?(\d(?:\.\d{1,2})?)\s*(x|times(?:\s+(?:faster|as\s+fast))?)?"
    rf"(?:\s*(?:(?:the|normal|regular)\s+)*({_PACE}))?",
    re.I,
)


# "Play it 2 times", "two times": how often, not how fast (23 December). "At two times" is a speed.
_SO_OFTEN = re.compile(r"(?:(?!\b(?:at|to|by|on|in|speed)\b).)*(?<![.\d])(?:\d|one|two|three)\s+times", re.I)
_ON_THE_VIDEO = re.compile(r"\s+(?:on|in|for)\s+(?:you\s?tube|(?:the|this|that|my)\s+(?:you\s?tube\s+)?(?:video|clip|movie|player))$", re.I)


def says_speed(text: str) -> bool:
    """ "Let's play it at 1.5, please": a speed, and no time to go to."""
    return video_speed(wordings.trimmed(text)) is not None


def _spoken_speed(said: str) -> str:
    """ "Set the playback to point seven-five", "at half pace" with the speed in figures (23 December)."""
    said = re.sub(r"(?<=[a-z])-(?=[a-z])", " ", said, flags=re.I)
    said = _SPOKEN_SPEED.sub(lambda m: f"{_WHOLE.get((m[1] or '').lower(), m[1])}.{_PART.get(' '.join(m[2].lower().split()), m[2])}", said)
    said = re.sub(r"(?<![\d.])\.(?=\d)", "0.", said)
    said = _PERCENT_SPEED.sub(lambda m: f"{int(m[1]) / 100:g}x", said)
    said = re.sub(r"^((?:slow|speed|drop|cut)\s.*\sto\s+)(?:a\s+)?half$", r"\g<1>0.5x", said, flags=re.I)  # "slow it down to half"
    for rx, figure in _AT_SPEED:
        said = re.sub(rf"\b(?:{rx})\b", figure, said, count=1, flags=re.I)
    return said


def video_speed(said: str) -> float | None:
    """ "Play it at 1.5x", "double speed": one of YouTube's speeds."""
    said = _spoken_speed(_ON_THE_VIDEO.sub("", said))
    if _SO_OFTEN.fullmatch(said):
        return None
    if m := A_SPEED.fullmatch(said):
        return float(m[1])
    m = _TO_A_SPEED.fullmatch(said)
    if m and (m[2] or m[3] or re.search(rf"\b(?:playback|{_PACE})\b", said, re.I)):
        said = f"{m[1]}x"
    said = re.sub(r"^(?:(?:set|put|change|make|turn)\s+)(?:the\s+)?(?:playback\s+|video\s+)?speed\s+(?:up\s+)?(?:to\s+)?(\d(?:\.\d{1,2})?)$", r"\1x", said, flags=re.I)
    said = re.sub(rf"^(?:speed|slow){_THE_VIDEO}?\s+(?:up|down){_THE_VIDEO}?\s+to\s+(\d(?:\.\d{{1,2}})?)$", r"\1x", said, flags=re.I)  # "speed it up to 1.5"
    if not (m := _SPEED.match(said)):
        return None
    word = " ".join((m["n"] or m["w"]).lower().split())
    speed = _SPEEDS[word] if word in _SPEEDS else float(word)
    return speed if 0.25 <= speed <= 2 and speed * 4 == int(speed * 4) else None


_VIDEO = re.compile("^(?:" + "|".join(f"(?P<{name}>{rx})" for name, rx in _VIDEO_KEYS.items()) + ")$", re.I)
# Apps that play a video or music themselves, where Space pauses and goes on.
_PLAYERS = frozenset(
    {"tv", "apple tv", "quicktime player", "vlc", "iina", "music", "apple music", "spotify", "podcasts"}
)


def _player_button(controls: list[dict] | None, name: str) -> tuple[int, int] | None:
    """The middle of the page's button with this name: the largest, as Zen has one on the video and one below it."""
    found = [
        el
        for el in controls or []
        if el.get("role") == "AXButton"
        and all(isinstance(el.get(k), int) for k in ("x", "y", "w", "h"))
        and any(re.fullmatch(name, str(el.get(k) or "").strip().lower()) for k in ("title", "label"))
    ]
    el = max(found, key=lambda e: e["w"] * e["h"], default=None)
    return (el["x"] + el["w"] // 2, el["y"] + el["h"] // 2) if el else None


_AD = re.compile(r"\W*(?:sponsored\b.*|visit (?:advertiser|site).*|skip(?: ads?)?|ad \d+ of \d+.*|video will play after ad.*)\W*", re.I)


def video_open(controls: list[dict] | None) -> bool:
    """YouTube's player is on the page, and shows the video itself and no ad: by its buttons, without a model (5 s).
    False says nothing: the page may not list them."""
    return player_shows(controls) == "video"


def skip_ad_button(controls: list[dict] | None) -> tuple[int, int] | None:
    """The middle of the ad's own Skip button."""
    for el in controls or []:
        if el.get("role") not in ("AXStaticText", "AXImage") and SKIP_AD.fullmatch(str(el.get("title") or el.get("label") or "")):
            return el["x"] + el["w"] // 2, el["y"] + el["h"] // 2
    return None


def player_shows(controls: list[dict] | None) -> str:
    """What YouTube's player shows: "video", "ad", or "" when the page lists no player."""
    named = [(el, str(el.get(k) or "").strip()) for el in controls or [] for k in ("title", "label", "value") if all(isinstance(el.get(k), int) for k in ("x", "y", "w", "h"))]
    full = next((el for el, n in named if re.match(r"(?:exit )?full ?screen \(f\)", n, re.I)), None)
    if full is None or not any(re.fullmatch(r"(?:play|pause)\W+(?:keyboard shortcut\W+)?k\W*", n, re.I) for _, n in named):
        return ""
    right, bottom = full["x"] + full["w"] + 40, full["y"] + full["h"] + 10
    return "ad" if any(_AD.fullmatch(n) and el["x"] < right and el["y"] < bottom for el, n in named) else "video"


NO_CAPTIONS = re.compile(r"\W*(?:subtitles|closed captions).*unavailable", re.I)


def in_theater(controls: list[dict] | None, window: list[int] | None) -> bool | None:
    """Whether YouTube's player is as wide as the page; None when that cannot be told. 23 December: its button says
    "Theater mode (t)" in theater mode too, and "Default view (t)" only sometimes. Out of theater mode the button for
    the full screen, the last one of the player, is 41 px or more from the edge, or beside the list of videos."""
    named = [(el, str(el.get("title") or el.get("label") or "").strip().lower()) for el in controls or []]
    if any(n.startswith("default view") for _, n in named):
        return True
    last = [el for el, n in named if re.match(r"full ?screen\b", n) and window and all(isinstance(el.get(k), int) for k in "xw") and window[0] <= el["x"] < window[0] + window[2]]
    return window[0] + window[2] - (last[0]["x"] + last[0]["w"]) <= 31 if last else None


def captions_on(controls: list[dict] | None) -> bool | None:
    """What the captions button says of itself; its name may still be "... unavailable" when there are some (23 December)."""
    for el in controls or []:
        name = str(el.get("title") or el.get("label") or "")
        if el.get("role") != "AXStaticText" and re.match(r"\W*(?:subtitles|closed captions)", name, re.I) and str(el.get("value") or "") != "":
            return str(el["value"]).lower() in ("1", "true")
    return None


def player_muted(controls: list[dict] | None) -> bool | None:
    """What the player's button says: True when it offers Unmute, None when none shows."""
    found = [bool(m[1]) for el in controls or [] for k in ("title", "label", "help") if (m := re.fullmatch(r"\W*(un)?mute\W*(?:keyboard shortcut\W*)?(?:\W*m\W*)?", str(el.get(k) or "").strip(), re.I))]
    return all(found) if found else None


def has_player(controls: list[dict] | None) -> bool:
    """A button of a player on the page: Play or Pause."""
    return any(
        el.get("role") in ("AXButton", "AXCheckBox", "AXPopUpButton", "AXMenuButton")
        and re.fullmatch(r"\W*(?:play|pause)(?:\W+(?:the )?(?:video|movie|episode))?(?:\W+(?:keyboard shortcut\W+)?(?:k|space)\W*)?", str(el.get(k) or "").strip(), re.I)
        for el in controls or [] for k in ("title", "label", "help")
    )


def video_lines(
    want: str, controls: list[dict] | None, browser: bool, in_text: bool = False, window: list[int] | None = None
) -> list[str] | None:
    """The keys for "pause", "resume", "mute" or "fullscreen". The page's own
    button tells what the video does now: it says Pause while it plays. [] when
    it is that way already; None when nothing is known of a player and the key
    could start what is to stay stopped."""
    names = [
        str(el[k])
        .strip()
        .lower()  # each by itself: Safari gives "Play (k)" as title and as label (21 December, 22:11: "play (k) play (k)" was no player)
        for el in controls or []
        if el.get("role") in ("AXButton", "AXCheckBox", "AXPopUpButton", "AXMenuButton")
        for k in ("title", "label", "help")
        if el.get(k)
    ]
    button = r"\W*{}(?:\W+(?:the )?(?:video|movie|episode))?(?:\W+(?:keyboard shortcut\W+)?(?:k|space)\W*)?"
    plays = any(re.fullmatch(button.format("pause"), n) for n in names)
    stands = any(re.fullmatch(button.format("play"), n) for n in names)
    if want == "pause" and stands and not plays or want == "resume" and plays and not stands:
        return []
    if want.startswith("autoplay"):
        return _autoplay(want == "autoplay_on", controls) if browser else None
    quiet = [bool(m[1]) for n in names if (m := re.fullmatch(r"\W*(un)?mute\W*(?:keyboard shortcut\W*)?(?:\W*m\W*)?", n))]
    if want in ("mute", "unmute") and quiet and all(q == (want == "mute") for q in quiet):
        return []  # 23 December: "mute this" gave a muted video its sound back
    if want in _ONLY_YOUTUBE or want.startswith(("captions", "speed ")):
        if not browser or controls and not (plays or stands):
            return None
        if want.startswith("theater") and in_theater(controls, window) is (want == "theater"):
            return []
        if want.startswith("captions"):
            if want != "captions" and captions_on(controls) is (want == "captions_on"):
                return []
            keys = ["press c"]
        elif want.startswith("speed "):
            up = round(float(want.split()[1]) * 4) - 1  # from the slowest, as the page does not say how fast it is now
            keys = ["press shift+,"] * 7 + ["press shift+."] * up
        else:
            keys = [_ONLY_YOUTUBE[want]]
    elif want == "fullscreen_off":
        # 23 December: F, the key for both ways, filled the screen when nothing did. Escape only leaves it.
        return ["press escape"] if browser else None
    elif want in ("mute", "unmute", "fullscreen"):
        if not browser:
            return None
        keys = ["press " + want.removeprefix("un")[0]]
    else:
        # YouTube's key, which also works when a button has the focus. Other
        # players name their button without it, and take Space.
        youtube = not (plays or stands) or any(
            re.search(r"\bk\W*$", n) for n in names if n.startswith(("pause", "play"))
        )
        if browser and not youtube and (spot := _player_button(controls, button.format("play" if want == "resume" else "pause"))):
            # 23 December: Space went to the page and not to its video, in Zen and wherever nothing was clicked before.
            # A player hides its buttons while it plays; Safari's first click then only brings them back.
            return [f"move {spot[0]} {spot[1] - 12}", "wait 150", f'click {spot[0]} {spot[1]} "{want.capitalize()}"']
        keys = ["press k" if browser and youtube else "press space"]
    return ["press tab", *keys] if in_text and browser else keys


_HOME = re.compile(r"\W*youtube home\W*", re.I)


def _autoplay(on: bool, controls: list[dict] | None) -> list[str] | None:
    """YouTube's switch in the player, which says how it is. [] when it is that way already; None without one. The
    player hides it while it plays, so the pointer goes over it first."""
    for el in controls or []:
        name = str(el.get("title") or el.get("label") or "").strip().lower()
        if el.get("role") != "AXStaticText" and (m := re.fullmatch(r"autoplay is (on|off)", name)):
            if (m[1] == "on") is on:
                return []
            x, y = el["x"] + el["w"] // 2, el["y"] + el["h"] // 2
            return [f"move {x} {y - 12}", "wait 150", f'click {x} {y} "Autoplay"']
    return None


def empty_spot(controls: list[dict] | None, windows: list[list[int]] | None) -> tuple[int, int] | None:
    """A place in YouTube's top bar with nothing on it: a click there leaves
    the Ask panel, or whatever else has the keys, and neither pauses the video
    nor presses a button. None when that bar is not on the screen."""

    def name(el) -> str:
        return str(el.get("title") or el.get("label") or el.get("placeholder") or el.get("value") or "").strip()

    placed = [el for el in controls or [] if all(isinstance(el.get(k), int) for k in ("x", "y", "w", "h"))]
    front = next((w for w in windows or [] if len(w) == 4), None)
    if front is not None:
        placed = [
            el
            for el in placed
            if front[0] <= el["x"] < front[0] + front[2] and front[1] <= el["y"] < front[1] + front[3]
        ]
    home = next((el for el in placed if _HOME.fullmatch(name(el)) and el.get("role") != "AXStaticText"), None)
    if home is None or front is None:
        return None
    y = home["y"] + home["h"] // 2
    row = [
        (el["x"], el["x"] + el["w"])
        for el in placed
        if el["y"] - 6 <= y <= el["y"] + el["h"] + 6 and el["w"] < 0.9 * front[2]
    ]
    # The search box: Safari lists the word in it and the button at its end, not the box, while it is empty.
    at = [
        el["x"]
        for el in placed
        if abs(el["y"] + el["h"] // 2 - y) <= 12
        and (
            el.get("role") in ("AXComboBox", "AXTextField", "AXSearchField", "AXTextArea")
            or name(el).lower() == "search"
        )
    ]
    if at:
        row.append((min(at) - 24, max(at)))
    gaps, end = [], home["x"]
    for left, right in sorted((*row, (front[0] + front[2] - 8,) * 2)):
        if left > end:
            gaps.append((left - end, (left + end) // 2))
        end = max(end, right)
    width, x = max(gaps, default=(0, 0))
    return (x, y) if width >= 40 else None


class InstantError(ValueError):
    """A matched command that cannot run here; the message is for the user."""


@dataclass(frozen=True)
class Intent:
    kind: str  # open | quit | new | scroll | press | click | type | repeat | video | volume | place | close | pass | float | front | playing
    text: str = ""  # open, quit and new: the app's name; type: the text; video, volume, place, close, pass and float: what it is to do
    keys: tuple[str, ...] = ()
    dx: int = 0
    dy: int = 0
    button: str = "left"
    count: int = 1
    scale: float = 1.0  # repeat: 1 = again, 0.5 = a little more
    guessed: bool = False  # quit: heard as "quick" or "crit", so it asks first
    pages: float = 0.0  # scroll: signed pages (down > 0); plan() turns it into pixels of the frame
    browser: str = ""  # open: the browser in front, when a site is to open there ("in this window"); "" = the default one


def _hunts_someone(request: str) -> bool:
    """ "Find MrBeast's latest video on YouTube": a search for those words does not show it."""
    from .brain.videos import hunts_someone  # it needs the brain, which needs this file

    return hunts_someone(request)


def _asks_panel(text: str) -> bool:
    from .brain.ask_panel import by_name  # it needs this file

    return by_name(text)


def _looked_up(request: str) -> Intent | None:
    """ "Look up penguins", "look up a photo of the Eiffel Tower": put on the screen (the owner, 28 December)."""
    from .brain import lookup, lookup_asks

    if (found := lookup_asks.shown(request)) is None or lookup.private(found[1]):
        return None
    kind, words = found
    return Intent("open", text=picture_search(words) if kind == "pictures" else website(words) or google_search(words))


# "Go back to IMDb" got the last answer read out again, "switch to Notes" a click.
_GO_TO = re.compile(
    r"(?:pull\s+(?:up|open)|bring\s+up|go\s+(?:on\s+)?to|go\s+on|navigate\s+to|head\s+(?:over\s+)?to|take\s+me\s+to|visit|load(?:\s+up)?"
    r"|(?P<back>(?:go|get|head|switch|take\s+me)\s+back\s+(?:on\s+)?to|return\s+to|switch\s+(?:over\s+)?to|bring\s+back|re-?open))"
    r"\s+(?:the\s+)?(?P<name>[^,;:?!]+?)(?:\.\s+the\s+(?:web\s*)?site)?(?:\s+(?:again|now|real quick))?[\s.!?]*",
    re.I,
)
# "Google Docs", "Google Drive": its own things, not words to look up.
_GOOGLES_OWN = frozenset("docs doc drive sheets sheet slides maps map classroom calendar chrome meet photos translate earth forms keep gemini account home play voice chat news flights scholar is it this that".split())
_GOOGLES = re.compile(
    r"(?:(?:search|check|ask|use|hit(?:\s+up)?|try)\s+google\s+(?:for|about|to\s+(?:find|look\s+up|search(?:\s+for)?))|google(?:\s+search)?(?:\s+for)?|(?:do|run)\s+a\s+google\s+search\s+(?:for|on|about)"
    r"|search\s+(?:the\s+(?:web|internet)|online|on\s+the\s+(?:web|internet))\s+for)\s+(?P<name>[^;:!]+?)[\s.!?]*",
    re.I,
)
_ON_GOOGLE = re.compile(
    r"(?:open|pull\s+(?:up|open)|bring\s+up|find|look\s+up|search(?:\s+for)?)\s+(?:up\s+)?(?P<name>[^,;:?!]+?)\s+(?:on|in|with)\s+google[\s.!?]*",
    re.I,
)


def _quoted(s: str) -> str | None:
    s = s.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "\"'“":
        return s[1:-1]
    if len(s) >= 2 and s[0] == "“" and s[-1] == "”":
        return s[1:-1]
    return None


# Also the name of a tab, a page or a thing: "go to photos", "show me the weather".
_ALSO_A_THING = frozenset(
    "news stocks weather books music tv photos calendar reminders maps settings shortcuts preview word message zoom podcasts excel teams numbers".split()
)
_HEARD = {"savari": "Safari", "safary": "Safari", "suffari": "Safari", "you tube": "YouTube", "utube": "YouTube"}


def _in_known_words(text: str) -> str:
    """The same command in words that `match` knows (wordings.py), or ""."""
    if plain := wordings.quick(text) or wordings.youtube_search(text):
        return plain
    if m := re.fullmatch(r"(?:i want |i need |have )?(?:the |my )?(?:volume|sound) (?:at|to(?: be)?(?: at)?|(?:should|has to|needs to) be(?: at)?) (.+)", wordings.trimmed(text), re.I):
        return f"set the volume to {m[1]}"
    if (found := wordings.opens(text)) is None:
        return ""
    name, sure = found
    name = _HEARD.get(name.lower(), name)
    known = plain_name(name)
    if known in _COMMON_APPS and (sure or known not in _ALSO_A_THING):
        return f"open {name}"
    if known_site(name):
        return f"open {name}"
    return f"open {name}" if sure and not re.match(r"open|start", wordings.trimmed(text), re.I) else ""


_HURRIES = re.compile(r"(?:[\s,]{1,3}(?:real\s+quick|really\s+quick|real\s+fast|asap|right\s+now|yo|bro|bruh|dude|my\s+guy))+[\s.!?]*$", re.I)


# "Open localhost:3000", "go to 192.168.1.1": a page of this network, which has no https. It was looked for as a folder (29 December).
_LOCAL = re.compile(
    r"^(\W*(?:(?:please|now|just|can you|could you|and)\s+)*(?:open(?: up)?|go to|visit|pull up|bring up|load|take me to|show me)\s+(?:the\s+)?(?:(?:site|page|address|router)\s+(?:at\s+)?)?)"
    r"((?:localhost(?=[:/])|(?:\d{1,3}\.){3}\d{1,3}(?![\d.]))(?::\d{2,5})?(?:/\S*)?(?=[\s,.?!]|$))",
    re.I,
)


def match(
    text: str,
    *,
    last_scroll: tuple[float, int, int] | None = None,
    now: float | None = None,
    platform: str | None = None,
    app: str | None = None,
) -> Intent | None:
    """The instant command `text` asks for, or None (send it to the model).

    `last_scroll` is (time, dx, dy) of the last scroll that ran in this
    session; "again" and "a little more" match only within 15 s of it.
    `platform` (session.create; None: the brain's own OS): zoom uses ctrl off macOS.
    `app` is the app input goes to (the target app, else the frontmost app
    the client reports; None: unknown). Find, back, forward, reload and new
    tab match only when it is a known browser (BROWSER_ONLY).
    """
    if not isinstance(text, str):
        return None
    # "Exit fullscreen asap" quit an app of that name, "open Messages real quick" opened one (22 December).
    if len(said := text.strip()) <= 200 and (m := _HURRIES.search(said)) and len(said[: m.start()].split()) > 1 and not types_this(text):
        text = said[: m.start()]
    # "open notes now" looked for an app "notes now"; written "Apocalypse Now", it is a name
    if (m := re.match(r"^(\W*(?:\w+[\s,]+){0,3}?(?:open|launch|start|quit|switch to|go to|pull up|bring up)\s+(?:up\s+)?\w[\w .'-]{1,40}?)(?:\s+right)?\s+now[.!]*$", said)) and not types_this(text):
        text = m[1]
    text = _LOCAL.sub(r"open http://\2", text)
    if page_about(text):
        return None  # one page about something: a search and a pick, which the brain makes (26 December)
    if re.search(r"\bas\w*[\s-]+pan", text, re.I) and _asks_panel(text):
        return None  # "open the ask panel" is no app of that name (28 December)
    if not types_this(text) and resolve_platform(platform) == "macos" and (plays := playing.asked(text)) is not None:
        return Intent("playing", text=plays.browser)  # "the tab that has a playing video" was searched for on YouTube (26 December)
    if not types_this(text) and (tab := site_tab.asked(text)) is not None:  # first: "in a new Safari tab" went to Zen, in front
        return Intent("open", text=tab.site, browser=tab.browser or (app if is_browser(app) else ""))
    if (site := _site_here(text, last_scroll, now, platform, app)) is not None:
        return site
    if found := _in_the_page(text, platform, app):
        return found
    if found := _match(text, last_scroll, now, platform, app):
        # "open internet history" is no app of that name (28 December)
        return found.kind == "open" and not types_this(text) and _small(text, platform, app) or found
    # In words that these rules do not know (22 December). They come first: what they read stays as it was.
    if types_this(text) or len(text) > wordings.MAX_CHARS or "\n" in text.strip():
        return None
    # The user's own words first: "turn it up a little for me" was "volume up" (23 December).
    for plain in (wordings.trimmed(text), _in_known_words(text)):
        if plain and plain != text and (found := _match(plain, last_scroll, now, platform, app)) and found.kind != "type":
            return found
    return _small(text, platform, app)


def _small(text: str, platform: str | None, app: str | None) -> Intent | None:
    """A key or a button of the player, in one of the many ways of small_asks.py."""
    if resolve_platform(platform) != "macos" or not (small := small_asks.kind(text)):
        return None
    if keys := extra_keys.keys(small, app, is_browser(app)):
        return Intent("press", keys=keys)
    if small in small_asks.MUSIC and re.search(r"\b(?:spotify|apple\s+music)\b", text, re.I):
        return None  # "stop spotify" with none playing paused the video in the browser: the player is named (28 December)
    return Intent("video", text=small) if small in _VIDEO_KEYS and is_browser(app) else None


# Where it is to happen, said at the end, when that is what the user looks at anyway.
_IN_IT = re.compile(
    r"\s+(?:(?:on|in|for)\s+(?:you\s?tube|(?:this|the|my)\s+(?:you\s?tube\s+)?(?:video|player))|in\s+(?P<app>safari|zen(?:\s+browser)?|(?:my|the|this)\s+browser))[\s.!?]*$",
    re.I,
)


def _in_the_page(text, platform, app) -> Intent | None:
    """ "Get out of full screen on YouTube" searched there for "out of full screen", and "go to the top in Safari" moved
    its window (23 December). Without those last words each is a command for the page in front."""
    if not is_browser(app) or types_this(text) or len(text) > wordings.MAX_CHARS or (m := _IN_IT.search(text)) is None:
        return None
    named = plain_name(m["app"] or "")
    if named and not named.endswith("browser") and not plain_name(app).startswith(named):
        return None  # another browser than the one in front
    bare = text[: m.start()]
    if re.match(r"\W*(?:play\s+[A-Z]|find$)", bare):
        return None  # "play Faster on YouTube": a song
    found = match(bare, platform=platform, app=app)
    if found is None or found.kind not in ("video", "press", "scroll", "volume") or found.keys == _shortcut_keys("new_tab", platform):
        return None
    if named and found.text.startswith("fullscreen"):
        return None  # "full screen in Safari" is about its window
    if found.kind == "volume" and not named and found.text in ("mute", "unmute"):
        return Intent("video", text=found.text)  # "turn off the sound on YouTube"
    return found


def _site_here(text, last_scroll, now, platform, app) -> Intent | None:
    """ "Open Gemini in this window": a new tab in the browser in front (here.py); with another app in front, as without these words."""
    # "Google harbor seals in this tab": the words went into the search (23 December). A new tab: this page is not lost.
    if re.match(r"\W*(?:(?:please|can you|could you)\s+)?(?:google|search|look\s+up)\b", text, re.I):
        text = re.sub(r"\s+(?:in|on)\s+(?:this|the\s+current|my\s+current|the\s+same)\s+tab(?=\W*$|\s+please\W*$)", " in this window", text, flags=re.I)
    if types_this(text) or (bare := here.without_here(text)) is None:
        return None
    browser = app if is_browser(app) else ""
    if site := here.site_here(text):
        return Intent("open", text=site, browser=browser)
    found = _match(bare, last_scroll, now, platform, app)
    if found and found.kind == "open" and (link := website(found.text) or found.text).startswith("http"):
        return Intent("open", text=link, browser=browser)  # "search Google for cats in this window"
    return None


def _match(text, last_scroll, now, platform, app) -> Intent | None:
    said = _POLITE.sub("", text.strip())
    if not types_this(text):
        text = as_google(text)  # "look up seals on DuckDuckGo"
    if exact := _EXACTLY.match(said):
        # One line: a line break would press Return.
        body = re.sub(r"[^\S ]+", " ", said[exact.end() :])
        return Intent("type", text="".join(c for c in body if c.isprintable()))
    if "\n" in text.strip() or len(text) > MAX_TYPE_CHARS + 16:
        return None
    # Do this before stripping sentence punctuation: a final dot or ! may
    # belong to the address. Keep multi-part requests on the planner path.
    request = _POLITE.sub("", text.strip())
    if please := _PLEASE_SUFFIX.search(request):
        request = request[: please.start()].rstrip().removesuffix(",")
    if (found := site_search(request)) and not _hunts_someone(request) and not plays_one(request):
        return Intent("open", text=found[0])  # "a video": the brain finds one and plays it
    if re.match(r".*\b(?:can|could) you\s", text[: len(text.strip()) - len(request) + 1], re.I | re.S):
        request = request.rstrip(" ?")  # "Can you open YouTube?" is no question
    request = re.sub(r"^open\s+up\s+(?=\S)", "open ", request, flags=re.I)
    if m := _GO_TO.fullmatch(request):
        if site := website(m["name"]):
            return Intent("open", text=site)
        if m["back"] and plain_name(m["name"]) in _COMMON_APPS:
            return Intent("open", text=m["name"])  # "go back to Notes", "switch to Messages"
    if "google" in request.lower() and (m := _ON_GOOGLE.fullmatch(request)) and not _more_than_a_name(m["name"]):
        return Intent("open", text=website(m["name"]) or google_search(m["name"]))
    if (
        (m := _GOOGLES.fullmatch(request)) and len(m["name"]) <= 120 and plain_name(m["name"].split()[0]) not in _GOOGLES_OWN
        and not re.search(r"\b(?:and|then) (?:then )?(?:tell|open|click|find|give|show|write|send|copy|make|summarize|read|go|save|put|pick|type)\b|\btell me\b|\b(?:on|in) (?:you ?tube|reddit|amazon|wikipedia|spotify|twitter|x|instagram|tiktok|ebay|github|google (?:maps|images|scholar|docs|drive))$", m["name"], re.I)
    ):  # fmt: skip
        return Intent("open", text=google_search(m["name"]))
    if re.search(r"\b(?:look|search|online|google)", request, re.I) and (seen := _looked_up(text)):
        return seen
    if match_open := re.fullmatch(r"open\s+(.+)", request, re.I):
        rest = match_open[1]
        quoted = _quoted(rest)
        if quoted is not None or not any(c.isspace() for c in rest):
            if link := instant_link(quoted or rest):
                return Intent("open", text=link)
    s = request.replace("’", "'").rstrip(" .!").strip()
    if not s:
        return None
    low = s.lower()
    if resolve_platform(platform) == "macos" and (volume := volume_asked(low)):
        return Intent("volume", text=volume)
    if resolve_platform(platform) == "macos" and (small := floating.asked(low, is_browser)):
        return Intent("float", text=small)
    if resolve_platform(platform) == "macos" and (place := to_place(low, app)):
        return Intent("place", text=place)
    if resolve_platform(platform) == "macos" and "window" in low and (shuts := closing.asked(low, _names_app(app), is_browser(app or ""))):
        what, _, name = shuts.partition(" ")
        if what == "close":
            return Intent("close", text=shuts)
        if name or app:
            return Intent("quit", text=app_name(name) if name else app)  # Command-Q
    if resolve_platform(platform) == "macos" and (other := arranging.asked(low, _names_app(app))) and not (other == "hide desk" and "screen" in low and re.search(r"terminal|iterm|ghostty|warp|kitty", app or "", re.I)):
        what, _, keys = other.partition(" ")
        return Intent("press", keys=tuple(keys.split("+"))) if what == "press" else Intent("place", text=other)
    if resolve_platform(platform) == "macos" and (page := passing.asked(low, is_browser, app or "")):
        return Intent("pass", text=page)
    # Split the verb on any whitespace run, not just a literal space: pasted
    # or dictated text may carry a tab or nonbreaking space after the verb
    # ("press\tcmd+t"), which must not send the command to the model (#422).
    verb_match = re.match(r"^(\S+)(?:\s+(.*))?$", s, re.S)
    if verb_match is None:
        return None
    verb = verb_match.group(1).lower()
    rest = (verb_match.group(2) or "").strip()

    # Quoted words are text to act on, never a shortcut ("search 'undo'").
    if not any(q in re.sub(r"(?<=\w)'(?=s\b)", "", s) for q in "\"'“”‘«»"):  # "the video's sound" quotes nothing
        m = _SHORTCUT.match(low.lstrip("¡¿").strip())
        if m and m.lastgroup:
            if m.lastgroup in ("minimize", "hide") and resolve_platform(platform) != "macos":
                return None  # no such key there
            if m.lastgroup in BROWSER_ONLY and not is_browser(app):
                # Not here, and not as anything else either: "open the find
                # bar" must not become `open "find bar"`.
                return None
            return Intent("press", keys=_shortcut_keys(m.lastgroup, platform, app))
        if resolve_platform(platform) == "macos" and (keys := extra_keys.asked(low, app, is_browser(app))):
            return Intent("press", keys=keys)
        if (m := _NTH_TAB.fullmatch(low)) and is_browser(app) and resolve_platform(platform) == "macos":
            return Intent("press", keys=("cmd", str(_NTH.get(m["nth"] or m["n"], m["n"]))))
        m = _VIDEO.match(low)
        if m and m.lastgroup and (is_browser(app) or (app or "").lower() in _PLAYERS):
            return Intent("video", text=m.lastgroup)
        if is_browser(app) and (kind := likes.asked(text)):
            return Intent("video", text=kind)
        if is_browser(app) and (speed := video_speed(low)) is not None:
            return Intent("video", text=f"speed {speed:g}")

    if resolve_platform(platform) == "macos" and (new := _new_item(s, app)):
        return new

    if (shut := wordings.closes(text)) and resolve_platform(platform) == "macos":
        if plain_name(shut) in _COMMON_APPS or " " in shut and shut.lower() in placing.installed():
            return Intent("quit", text=app_name(shut), guessed=True)  # its window, perhaps: so it asks first
        if app and re.fullmatch(r"(?:close|shut\s+down|kill)\s+(?:out\s+(?:of\s+)?)?(?:the|this)\s+(?:current\s+)?(?:app|application)", wordings.trimmed(text), re.I):
            return Intent("quit", text=app, guessed=True)

    guessed = False
    if m := _SAYS_QUIT.match(s):
        verb, rest = "quit", _QUIT_TAIL.sub("", m[1] or "")
    elif (m := _HEARD_QUIT.match(s)) and resolve_platform(platform) == "macos":
        heard = plain_name(m[1])
        if heard in _COMMON_APPS or app and heard and heard in (plain_name(app), plain_name(app).removesuffix("s")):
            verb, rest, guessed = "quit", m[1], True
    if verb == "quit" and resolve_platform(platform) == "macos":
        name = " ".join((_quoted(rest) or rest).rstrip("?").split())
        if not name or _FRONT_APP.fullmatch(name) or is_browser(app) and re.fullmatch(r"(?:(?:the|my|this) )?browser", name, re.I):
            return Intent("quit", text=app, guessed=guessed) if app else None
        says_app = _quoted(rest) is not None or re.search(r"\s(?:app|application)$", name, re.I)
        name = re.sub(r"^(?:the|my)\s+|\s(?:app|application)$", "", name, flags=re.I).strip()
        if len(name.split()) > 4 or not _OPEN_NAME.match(name) or _more_than_a_name(name) or _NO_APP.search(name) or _NO_APP_NAME.fullmatch(name):
            return None
        if not says_app and not _can_be_quit(app_name(name), app) and not _can_be_quit(name, app):
            return None
        return Intent("quit", text=app_name(name), guessed=guessed)

    if verb == "type" and rest:
        q = _quoted(rest)
        if q is not None:
            body = q
        else:
            # Unquoted: literal text only when it does not read like a task
            # ("type a reply to Anna" goes to the model; quote it to type it).
            body = rest
            a_sentence = body[0].isupper() and len(body.split()) > 3  # "type The tide turns twice a day": not "type the answer"
            if _ARTICLE.match(body) and not a_sentence or _TASKY.search(body):
                return None
            if a_sentence and (end := re.search(r"[.!]$", text.strip())):
                body += end[0]
        if not body or len(body) > MAX_TYPE_CHARS or "\n" in body or not body.isprintable():
            return None
        return Intent("type", text=body)

    if verb == "open" and rest:
        name = re.sub(r"^(the|my)\s+", "", rest, flags=re.I).strip()
        name = re.sub(r"\s(app|application)$", "", name, flags=re.I).strip()
        name = re.sub(r"\sfolder$", "", name, flags=re.I).strip()
        if plain_name(name).removesuffix("browser") in _COMMON_APPS:
            name = re.sub(r"\s+browser$", "", name, flags=re.I)  # "Safari browser"; Brave Browser is a name
        if (
            not name
            or len(name) > MAX_OPEN_CHARS
            or len(name.split()) > 4
            or not _OPEN_NAME.match(name)
            or _ARTICLE.match(name)
            or re.search(r"\s(?:here|this window)$", name, re.I)  # no app is called "Google Docs right here"
            or _more_than_a_name(name)
            or _ON_THE_PAGE.search(name) and plain_name(name) != "messages"  # the app
            or _NEW_THINGS.search(name)  # "open two new notes" names no app
            or name.lower() in {"tab", "window", "it", "this", "that", "up", "a new tab", "new tab"}
        ):
            return None
        return Intent("open", text=app_name(name))

    if low in ("scroll to the top", "scroll to the bottom"):
        return Intent("scroll", dy=TO_THE_END if low.endswith("bottom") else -TO_THE_END)
    m = _SCROLL.match(low)
    if m:
        sign = 1 if m.group(1) == "down" else -1
        if not m.group(2) and (not m.group(3) or "lot" in m.group(3) or m.group(3) == "more"):
            return Intent("scroll", pages=sign * (2.0 if "lot" in (m.group(3) or "") else PLAIN_PAGES))
        notches = 1  # "a little", "a bit"
        if m.group(2):
            notches = int(m.group(2))
            if not 1 <= notches <= MAX_NOTCHES:
                return None
        return Intent("scroll", dy=sign * notches * NOTCH_PX)

    m = _PAGE_SCROLL.match(low)
    if m:
        sign = 1 if m.group(1) == "down" else -1
        if m.group(2):
            return Intent("scroll", pages=sign * 0.5)
        n = _NUM.get(m.group(3)) or int(m.group(3))
        if not 1 <= n <= MAX_PAGES:
            return None
        return Intent("scroll", pages=float(sign * n))

    m = _PAGE_KEY.match(low)
    if m:
        return Intent("scroll", pages=1.0 if m.group(1) == "down" else -1.0)

    if _ANOTHER_PAGE.match(low):
        if last_scroll is not None and now is not None:
            t, dx, dy = last_scroll
            if 0 <= now - t <= REPEAT_WINDOW_S and (dx or dy):
                return Intent("repeat", dx=dx, dy=dy)
        if low.startswith("another") and "page" not in low and "screen" not in low:
            return None  # a bare "another" means nothing without a scroll just before
        return Intent("scroll", pages=1.0)

    m = _TAB.match(low)
    if m:
        keys = ("control", "tab") if m.group(1) == "next" else ("control", "shift", "tab")
        return Intent("press", keys=keys)

    m = _ZOOM.match(low)
    if m:
        shortcut = "cmd" if resolve_platform(platform) == "macos" else "control"  # ctrl on Windows and Linux
        return Intent("press", keys=(shortcut, "=") if m.group(1) == "in" else (shortcut, "-"))

    if m := _KEY_TIMES.fullmatch(low.rstrip(" .!?")):
        # 23 December: "press the down arrow 25 times" went to the model, one key in 6 s.
        keys = parse_combo("+".join(m["key"].replace("+", " ").split()))
        times = _TIMES.get(m["n"] or m["w"] or "", 0) or int(re.sub(r"\D", "", m["n"] or "") or 1)
        most = MAX_PRESSES if keys and len(keys) == 1 and keys[0] in REPEATED_KEYS else 20
        if keys and 1 <= times <= most:
            return Intent("press", keys=tuple(keys), count=times)
        return None

    if verb == "press" and rest:
        chord = re.sub(r"^(the\s+)", "", rest, flags=re.I)
        chord = re.sub(r"\s(key|keys|button)$", "", chord, flags=re.I).strip()
        chord = re.sub(r"^(up|down|left|right)\s+arrow$", r"\1", chord, flags=re.I)
        words = chord.replace("+", " ").split()
        if not words or len(words) > 5:
            return None
        keys = parse_combo("+".join(words))
        if keys is None:
            return None
        return Intent("press", keys=tuple(keys))

    m = _CLICK.match(low)
    if m:
        modifier = m.group(1)
        if modifier == "double":
            return Intent("click", count=2)
        if modifier == "right":
            return Intent("click", button="right")
        return Intent("click")

    m = _REPEAT.match(low)
    if m and last_scroll is not None and now is not None:
        t, dx, dy = last_scroll
        if 0 <= now - t <= REPEAT_WINDOW_S and (dx or dy):
            return Intent("repeat", dx=dx, dy=dy, scale=0.5 if m.group(2) else 1.0)
    return None


_TIMES = {w: n for n, w in enumerate("one two three four five six seven eight nine ten eleven twelve".split(), 1)} | {
    "once": 1, "twice": 2, "thrice": 3, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "a hundred": 100, "one hundred": 100, "a dozen": 12,
}  # fmt: skip
_KEY_TIMES = re.compile(
    r"(?:just\s+|now\s+)?(?:press|hit|tap|push)\s+(?:on\s+)?(?:the\s+)?(?P<key>(?:(?:command|cmd|control|ctrl|option|alt|shift)[\s+]+){0,3}(?:up|down|left|right|page\s?(?:up|down)|tab|space(?:\s?bar)?|enter|return|escape|esc|delete|backspace|[a-z0-9]))"
    r"(?:\s+arrow)?(?:\s+(?:key|button))?(?:\s+(?:(?P<w>once|twice|thrice)|(?P<n>\d{1,3}|" + "|".join(sorted((w for w in _TIMES if w not in ("once", "twice", "thrice")), key=len, reverse=True)) + r")\s+times))",
    re.I,
)


def _scaled(v: int, k: float) -> int:
    """`v` times `k`, at least one 40 px line, same direction."""
    if not v:
        return 0
    return int(math.copysign(max(40, round(abs(v) * k)), v))


def plan(
    intent: Intent, width: int, height: int, pointer: tuple[int, int] | None = None, window: list[int] | None = None
) -> list[str]:
    """Command lines for `intent` on a frame of `width` x `height` pixels.

    `pointer` is the user's pointer in that frame's pixels, or None when it
    is unknown or outside the frame. Scrolls land at the pointer when known
    (the pointer then does not jump), else at the middle of `window`, the one
    in front (x, y, w, h), else at the frame centre. A page is as high as that
    window. A click needs the pointer.
    """
    if width <= 0 or height <= 0:
        raise InstantError("no screen frame yet")
    if pointer is not None and not (0 <= pointer[0] < width and 0 <= pointer[1] < height):
        pointer = None
    x, y, page = width // 2, height // 2, height
    if window is not None:
        # 23 December: the middle of the screen was beside a window on the left, and what lay there was scrolled.
        left, top = max(0, window[0]), max(0, window[1])
        right, bottom = min(width, window[0] + window[2]), min(height, window[1] + window[3])
        if right - left >= 100 and bottom - top >= 100:
            x, y = (left + right) // 2, (top + bottom) // 2
            if pointer is None or left <= pointer[0] < right and top <= pointer[1] < bottom:
                page = bottom - top
    x, y = pointer if pointer is not None else (x, y)
    k = intent.kind
    if k == "scroll":
        dy = intent.dy
        if intent.pages:
            dy = int(math.copysign(max(NOTCH_PX, round(abs(intent.pages) * page * PAGE_FRACTION)), intent.pages))
        return [f"scroll {x} {y} {intent.dx} {dy}"]
    if k == "repeat":
        return [f"scroll {x} {y} {_scaled(intent.dx, intent.scale)} {_scaled(intent.dy, intent.scale)}"]
    if k == "press":
        line = "press " + "+".join("grave" if k == "`" else k for k in intent.keys)  # a "`" at the end is taken for the end of code
        if intent.count > 1 and len(intent.keys) == 1 and intent.keys[0] in REPEATED_KEYS:
            return [f"{line} x{intent.count}"]
        return [line] * intent.count
    if k == "quit":
        return ["quit " + quote(intent.text)]
    if k == "new":  # run_instant waits for the app to be in front between the two
        return ["open " + quote(intent.text), "press " + "+".join(intent.keys)]
    if k == "type":
        if not intent.text:
            raise InstantError("Say the words right after “type this”.")
        if len(intent.text) > MAX_EXACT_CHARS:
            raise InstantError(f"That is more than {MAX_EXACT_CHARS} characters to type at once.")
        n = MAX_TYPE_CHARS  # the most one line types
        return ["type " + quote(intent.text[i : i + n]) for i in range(0, len(intent.text), n)]
    if k == "open":
        if error := link_error(intent.text):
            raise InstantError(error)
        if len(intent.text) > MAX_LINK_CHARS:
            raise InstantError(f"open address exceeds {MAX_LINK_CHARS} characters")
        return ["open " + quote(intent.text)]
    if k == "click":
        if pointer is None:
            raise InstantError(
                "Point at what to click, then hold the talk keys and say “click”: "
                "the pointer is not over the screen Tantis sees."
            )
        if intent.count == 2:
            return [f"double {x} {y}"]
        return [f"click {x} {y}" + (" right" if intent.button == "right" else "")]
    raise InstantError(f"unknown instant command {k!r}")


def pointer_in_frame(gx: float, gy: float, frame, displays: dict) -> tuple[int, int] | None:
    """Global Quartz point -> pixels of `frame`, or None when outside it.

    A cropped frame (target-app capture) carries `region` [x, y, w, h] in
    global points; a whole-display frame maps through its display's origin
    and size from `session.create`.
    """
    if not (isinstance(gx, (int, float)) and isinstance(gy, (int, float)) and math.isfinite(gx) and math.isfinite(gy)):
        return None
    region = frame.meta.get("region")
    if isinstance(region, list) and len(region) == 4 and all(isinstance(v, (int, float)) for v in region):
        ox, oy, w_pt, h_pt = region
    else:
        d = displays.get(frame.meta.get("display"))
        if not d:
            return None
        try:
            ox, oy = float(d["origin"][0]), float(d["origin"][1])
            w_pt, h_pt = float(d["width_pt"]), float(d["height_pt"])
        except (KeyError, IndexError, TypeError, ValueError):
            return None
    if not (w_pt > 0 and h_pt > 0):
        return None
    lx, ly = gx - ox, gy - oy
    if not (0 <= lx < w_pt and 0 <= ly < h_pt):
        return None
    return int(lx * frame.width / w_pt), int(ly * frame.height / h_pt)
