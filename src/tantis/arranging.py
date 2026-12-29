"""Windows arranged in other ways than on a half of the screen (placing.py): in the middle, on a third, larger and smaller, two apps
side by side, the others hidden, the desktop bare; and the way to the other window, the last app and the next desktop.

29 December: "center this window" and "put Safari and Zen side by side" went to the small model, which looked for a button. As in
placing.py this is no list of phrases (that read 27% of what a local model came up with): the aim is found, and then every other word
has to belong to such a request, or something else is asked ("center the title", "hide the comments").

  asked(text, is_app)   "window center", "window left-third safari", "pair beside safari | zen", "hide others notes", "hide desk",
                        or "press cmd+tab"
"""

import re

from .placing import _ASKS, _COURTESY, _apps_in, _belongs, _set

_EXTRA = _set(
    "yo u ya pls plz thx kinda sorta gonna wanna gimme lemme everything else all every other others rest stuff things clutter mess windows apps applications programs ones both two except but besides than apart aside"
    " only visible open opened leaving left behind down slightly tad bit lot notch touch smidge while still two each next second again back time them they so see view clean clear quick sec second minute any more less"
    " been had last previous current size dimensions if desktop i'll he'd don't not without closing close-up being middle moment okay cool sure how about off front together equal equally evenly between using used working before"
)
_WINDOW = r"(?:windows?|app|application|program)"
_HIDE = r"(?:hid(?:e|es|ing|den)|minimi[sz](?:e|es|ing|ed)|tuck(?:ing)?|stash|ditch|clear(?:ing)?|sweep(?:ing)?|collapse|vanish|disappear|get rid of|out of (?:the|my) (?:way|face|sight)|put away|conceal|drop|away|dismiss)"
_THE_OTHERS = re.compile(
    r"\b(?:everything|all|windows|apps|stuff|clutter|screen|view|things|programs|applications)\b.*\b(?:but|except|besides|other than|apart from|aside from|keep|keeping|leave|leaving)\b|\b(?:everything|anything) else\b|\bthe (?:rest|others?)\b"
    r"|\b(?:other|every other) (?:open )?(?:windows?|apps?|applications?|programs?|ones|stuff|things)\b|\bonly (?:show|see|have|keep|leave|want|@|this|the current)\b|\b(?:just|only) (?:show|leave|keep|see|have)\b|@ (?:\w+ )?(?:is )?(?:the )?only\b|\bso (?:that )?only\b"
)
_ONLY = re.compile(r"\bonly\b|\bjust (?:show|leave|keep|see)\b")
_ALL = re.compile(r"\b(?:all|every|everything)\b|\bwindows\b|\bthese windows\b|\b(?:clear|clean|tidy|declutter) (?:off |up )?(?:the|my) (?:whole |entire )?(?:screen|workspace|deck|clutter)\b")
_DESK = re.compile(r"\b(?:show|see|reveal|get|take|view|uncover|expose|go|back|bring|look|display|clear|find|peek|jump|need|access|switch|just|bare|want|make|restore)\b.*\b(?:the|my) (?:bare |empty |clean |actual |whole |mac |main )?desktop\b(?! (?:folder|picture|app|file|icon|background|wallpaper))|^(?:show )?desktop$|\bdesktop view\b")
_BIG, _SMALL = r"(?:bigger|larger|enlarge|expand|grow|increase|scale up|blow up|less small)", r"(?:smaller|shrink|reduce|decrease|scale down|less big|tinier|compact)"
_GROWS = re.compile(rf"\b(?:{_BIG}|{_SMALL}|widen|wider|broader|narrower|narrow|taller|shorter|less wide|less tall|expanding|enlarging|shrinking|increasing|reducing|growing|widening|stretch(?:ing)?|scal(?:e|ing)|resiz(?:e|ing)|trim|upscale|chunkier|expansive|more (?:space|room))\b")
_MIDDLE = re.compile(r"\b(?:re-?)?(?:cent(?:er|re)(?:ed|ing)?|centering|middle)\b")
_THIRDS = re.compile(r"\b(?:(?P<side>left|right|middle|center|centre|first|last)(?:most)?(?: hand)?(?: side)? )?(?:(?P<n>two|2|one|1|a) )?thirds?\b(?: (?:on|of|at|to)(?: the| my)? (?P<after>left|right|middle|center|centre)(?: side| hand side)?)?")
_BESIDE = re.compile(r"\b(?:side by side|side to side|next to|beside|alongside|along side|split|splits|splitting|half and half|adjacent|tile|tiled|tiling|share the screen|each (?:take|get|side|half)|either side|each other|in parallel|two halves|halves|together|(?:at|on) (?:the same time|once|one screen))\b|@.*\bleft\b.*@.*\bright\b|@.*\bright\b.*@.*\bleft\b|\bleft\b.*@.*\bright\b.*@")
_WORDS = _set(
    "same at once organize position actually okay tiny where send side beside alongside along split splits splitting adjacent tile tiled tiling share halves parallel together screen half either hide hides hiding hidden minimize minimizes minimizing minimise tuck tucking stash ditch clear clearing sweep collapse vanish disappear rid conceal"
    " dismiss reveal see uncover expose look peek jump access bare bigger larger enlarge enlarging expand expanding grow growing increase increasing smaller shrink shrinking reduce reducing decrease tinier compact widen widening wider broader narrower narrow taller shorter wide tall"
    " width height stretch stretching scale scaling resize resizing trim center centre centered centred centering middle recenter third thirds left right first one 1 2 keep keeping leave leave leaves without anything find get gets getting got turn cover wants wanted main edges edge"
    " @ screen workspace deck clutter these face sight room space amount small tidy declutter upscale expansive chunkier dead perfectly square balanced lined equal equally halfway onto everything's else's apps' hey uh um well able display showing visible view views drop away"
)
_GO = r"(?:hit|return|switch|switching|go|going|jump|flip|change|toggle|cycle|swap|move|hop|skip|take|bring|get|show|give|pull|return|head|swipe|slide|shift|scoot|let|see|put|next|back)"
_OTHER_WINDOW = re.compile(rf"\b{_GO}\b.*\b(?:other|next|second|previous|last) (?:open |one of the |app )?window\b|\b(?:other|next) window\b$")
_LAST_APP = re.compile(
    rf"\b{_GO}\b.*\b(?:last|previous|prior|other|earlier|most recent) (?:\w+ )?(?:app|application|program|software)\b|\b(?:last|previous) (?:used )?(?:app|application|program)\b$"
    rf"|\b{_GO}\b.*\b(?:app|application|program|software|thing|what|whatever|where|one)\b.*\bi (?:was|had|just|used|came)\b.*\b(?:doing|just|before|last|using|on|in|open|working|used|at|from|left|earlier)\b"
)
_NEXT_SPACE = re.compile(r"\b(?P<which>next|other|right|following|second|previous|last|left|prior|first|before)\b(?: \w+)? (?:desktop|space|workspace|virtual desktop)\b|\b(?:desktop|space|workspace) (?P<b>before)\b|\b(?:desktop|space|workspace) (?:to|on) (?:the|my) (?P<after>right|left)\b|\b(?:back|over|forward) (?:a|one) (?:desktop|space|workspace)\b")
_GOES = _set(
    "switch switching go going jump flip change changing toggle cycle swap move hop skip take bring get show give pull return head swipe slide shift scoot other next second previous last one of app application program window windows prior earlier most recent recently just before using used on in open"
    " hit with software where task doing working was had were from left at came thing what whatever desktop space spaces workspace virtual right following first a forward again same looking doing currently within there that navigate"
)


def _clean(text: str) -> str:
    s = " ".join(re.sub(r"[^a-z0-9' ]+|\b(?:u+m+|u+h+|er+m*)\b", " ", text.lower().replace("\u2019", "'")).split())
    return " ".join(_COURTESY.sub(" ", s).split())


def _only(left: list[str], known: frozenset[str]) -> bool:
    return all(w in known or w in _EXTRA or _belongs(w) for w in left)


def _way(s: str) -> str | None:
    """Larger or smaller, and in which direction."""
    if re.search(r"\bas (?:big|large|wide)\b|\bfull\b|\bmaxim|\bto (?:fit|fill)\b|\b(?:to|by) \d|\bscreen\b|\bdown to\b|\bshrink\b.* down$", s):  # "shrink this window down": it is minimized (wordings.py)
        return None
    if re.search(r"\b(?:wider|widen(?:ing)?|broader|increas\w* the width|less narrow)\b", s):
        return "wider"
    if re.search(r"\b(?:narrower|narrow|less wide|(?:reduc|decreas)\w* the width)\b", s):
        return "narrower"
    if re.search(r"\btaller\b|\bincreas\w* the height\b", s):
        return "taller"
    if re.search(r"\bshorter\b|\bless tall\b", s):
        return "shorter"
    small = re.search(r"\b(?:smaller|shrink(?:ing)?|reduc(?:e|ing)|decrease|tinier|compact|less big|trim|scal\w+ (?:\w+ ){0,4}down)\b", s) and not re.search(r"\bless small", s)
    big = re.search(r"\b(?:bigger|larger|enlarg(?:e|ing)|expand(?:ing)?|grow(?:ing)?|increas(?:e|ing)|stretch(?:ing)?|upscale|chunkier|expansive|(?:more|bit of) (?:space|room)|less small|scal\w+ (?:\w+ ){0,4}up)\b", s)
    if bool(small) == bool(big):
        return None
    much = "much-" if re.search(r"\b(?:a lot|much|way|a whole lot|a ton)\b", s) else ""
    return much + ("smaller" if small else "bigger")


def asked(text: str, is_app=lambda name: False) -> str | None:
    """What a request does with the windows, or None."""
    if len(text) > 200:
        return None
    s = _clean(text)
    if not s or _ASKS.match(s) or re.search(r"\b(?:don't|do not|never|instead of|when|because)\b", s) or (found := _apps_in(s.split(), is_app)) is None:
        return None
    names, left = list(dict.fromkeys(found[0])), found[1]
    t = " ".join(left)
    if not names and _only(left, _GOES) and "closed" not in left:
        if m := _NEXT_SPACE.search(t):
            back = re.search(r"\b(?:previous|last|left|prior|first|before)\b", m[0]) or re.search(r"\bback\b", t)
            return f"press control+{'left' if back else 'right'}"
        if _OTHER_WINDOW.search(t):
            return "press cmd+`"
        if _LAST_APP.search(t):
            return "press cmd+tab"
    if len(names) > 2 or not _only(left, _WORDS):
        return None
    hides = re.search(rf"\b{_HIDE}\b", t)
    if len(names) == 2:
        if hides or not _BESIDE.search(t):
            return None
        turned = re.search(r"@(?: \w+){0,5}? right\b.*@(?: \w+){0,5}? left\b", t)
        return f"pair beside {' | '.join(names[::-1] if turned else names)}"
    name = names[0] if names else ""
    named = bool(name) or re.search(rf"\b{_WINDOW}\b", t) is not None
    if _THE_OTHERS.search(t) and (hides or _ONLY.search(t)):
        return f"hide others {name}".strip()
    if not name and (_DESK.search(t) or hides and _ALL.search(t)):
        return "hide desk" if not re.search(r"\b(?:in|on|to|from) (?:the|my) desktop\b(?! view)", t) or re.search(r"\b(?:go|back|get|take me|switch|jump)\b.* to (?:the|my) desktop\b", t) else None
    if hides:
        if re.search(r"\b(?:get rid of|clear|ditch|drop|dismiss|left|right|side)\b", t):
            return None  # "get rid of this app": to be quit, or deleted
        return f"hide app {name}".strip() if (name or re.search(r"\bthis (?:whole )?(?:app|application|program)\b", t)) and not _ALL.search(t) else None
    if m := _THIRDS.search(t):
        side = {"center": "middle", "centre": "middle", "first": "left", "last": "right"}.get(m["side"] or m["after"] or "", m["side"] or m["after"])
        wide = m["n"] in ("two", "2")
        return f"window {side}-{'two-thirds' if wide else 'third'} {name}".strip() if side and not (wide and side == "middle") else None
    if not named:
        return None  # "center this", "make it bigger": what is in the window, perhaps
    if _MIDDLE.search(t) and not re.search(r"\b(?:left|right|top|bottom|half)\b", t):
        return f"window center {name}".strip()
    if _GROWS.search(t) and (way := _way(t)):
        return f"window {way} {name}".strip()
    return None
