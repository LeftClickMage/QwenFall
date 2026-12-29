""" "Send this video to Nora", "text this link to Jordan", "copy the link of this video": the page in front, passed on.

The owner, 28 December: like the thumbs up, sharing was missing. These rules only read the request; brain/share.py
takes the address of the page and carries it out, a message through the same steps as any other (the right
conversation is seen open before a word is typed, and the settings decide whether Return is asked about).

A request that is not wholly about the page in front does not match: "send this file to Nora", "send this to Safari",
"text Nora that this video is great" and "send it to the other screen" keep their old way.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import parse_qsl, urlsplit, urlunsplit

from .brain.answers import chat_with
from .own_name import OWN_NAME


@dataclass(frozen=True)
class Share:
    how: str  # "messages" | "copy" | "mail"
    who: str = ""
    time: bool = False  # the address is to start where the video is now
    words: str = ""  # said with it
    it: bool = False  # "send it to Nora": only when nothing was done just before that "it" could mean
    vague: bool = False  # "send this to Nora": no page, video or link is named
    hold: bool = False  # "... and do not send": written into the conversation, and left there


_VIDEOS = r"(?:(?:you\s?tube|yt)\s+)?(?:video|vid|clip|short|stream|episode|podcast)"
_NOUN = rf"(?:{_VIDEOS}|(?:web\s?)?page|(?:web\s?)?site|article|news\s+article|news\s+story|blog\s+post|post|thread|recipe|listing|song|tab|story|thing\s+i'?m\s+(?:watching|reading|looking\s+at))"
_LINK = r"(?:link|url|u\.r\.l\.|(?:web\s+)?address)"
_THE = r"(?:this|that|the|the\s+current|this\s+current)"
# "this video", "the link to this article", "this page's link", "what I'm watching"
_PAGE = (
    rf"(?:{_THE}\s+(?:{_NOUN}\s+{_LINK}|{_NOUN}'s\s+{_LINK}|{_NOUN}|{_LINK}(?:\s+(?:of|to|for)\s+(?:(?:{_THE}|what)\s+)?(?:{_NOUN}|one|i'?m\s+(?:watching|reading|on|looking\s+at)))?)(?:\s+(?:right\s+here|here))?(?:\s+(?:i'?m\s+(?:watching|reading|on|looking\s+at|viewing)|i\s+have\s+open))?"
    rf"|a\s+{_LINK}(?:\s+(?:to|of|for)\s+(?:{_THE}(?:\s+{_NOUN})?|what\s+i'?m\s+(?:watching|reading|on|looking\s+at)))"
    rf"|{_LINK}\s+(?:to|of|for)\s+{_THE}(?:\s+{_NOUN})?"
    rf"|what\s+i'?m\s+(?:watching|reading|looking\s+at)"
    rf"|this(?:\s+one)?|it)"
)  # fmt: skip
_APP = r"(?:i\s?messages?|(?:the\s+)?messages(?:\s+app)?|text(?:\s+message)?|sms|a\s+text(?:\s+message)?|an?\s+i\s?message|a\s+message)"
_VIA = rf"(?:\s+(?:through|via|on|in|using|over|by|with|as)\s+(?:my\s+)?{_APP})"
_MAIL = r"(?:\s+(?:through|via|in|using|over|by|with|as|on)\s+(?:my\s+|an?\s+)?(?:e-?mail|mail(?:\s+app)?)|'s\s+(?:e-?mail(?:\s+address)?|inbox))"
_KIN = r"(?:mom|mum|mommy|mama|dad|daddy|grandma|grandpa)"
_WHO = rf"(?P<who>(?:my\s+)?{_KIN}|(?:the\s+)?(?:[\w'&-]+\s+){{1,4}}?group(?:\s*chat)?|(?!my\b|the\b|a\b|an\b)[^\W\d_]+(?:[-'][^\W\d_]+)?(?:\s+[^\W\d_]+(?:[-'][^\W\d_]+)?){{0,2}}?)"
_VERB = r"(?P<verb>send|share|text|message|i-?message|forward|shoot|drop|e-?mail|mail|pass|relay)"
_OVER = r"(?:\s+(?:over|off|along))?"
_FORMS = (
    # "send this video to Nora", "share this with Nora through messages"
    re.compile(rf"{_VERB}{_OVER}\s+(?P<page>{_PAGE}){_OVER}(?P<via1>{_VIA}|{_MAIL})?\s+(?:to|with)\s+{_WHO}(?P<via2>{_VIA}|{_MAIL})?", re.I),
    # "send Nora this video", "text Jordan the link to this"
    re.compile(rf"{_VERB}{_OVER}\s+{_WHO}\s+(?P<page>{_PAGE})(?P<via2>{_VIA}|{_MAIL})?", re.I),
    # "send a message to Nora with this link"
    re.compile(rf"(?P<verb>send|shoot|drop|write)\s+(?:(?:an?\s+)?(?:i\s?message|message|text)\s+to\s+{_WHO}|{_WHO.replace('<who>', '<who2>')}\s+(?:an?\s+)(?:i\s?message|message|text))\s+(?:with|containing)\s+(?P<page>{_PAGE})", re.I),
)
_OPEN = r"(?:i'?m\s+(?:watching|reading|on|looking\s+at|viewing)|i\s+have\s+open)"
# "the link of this video", "the current URL", "this site's address", "the link to what I'm looking at"
_OF_IT = rf"(?:(?:of|to|for|from)\s+(?:{_THE}\s+(?:{_NOUN}|one)(?:\s+{_OPEN})?|this|(?:what|the\s+(?:{_NOUN}))\s+{_OPEN}))"
_A_LINK = rf"(?:(?:{_THE}|a)\s+)?(?:(?:current|active|web|page)\s+)?(?:(?:{_NOUN})(?:'s)?\s+)?(?:(?:web|current)\s+)?{_LINK}"
_CLIP = r"(?:\s+(?:to|onto|on|in|into)\s+(?:my\s+|the\s+)?clip\s?board)"
_COPY = re.compile(
    rf"(?:copy|grab|snag)\s+(?:me\s+)?{_A_LINK}(?:\s+{_OF_IT}|\s+{_OPEN})?{_CLIP}?"
    rf"|(?:put|save)\s+{_A_LINK}(?:\s+{_OF_IT})?{_CLIP}"
    rf"|(?:get|grab)\s+(?:me\s+)?{_A_LINK}(?:\s+{_OF_IT})?\s+and\s+copy\s+it",
    re.I,
)
# With a time asked for, "get the link ..." is a copy too.
_GET_TIMED = re.compile(rf"(?:get|i\s+need|send\s+me|give\s+me)\s+(?:me\s+)?{_A_LINK}(?:\s+{_OF_IT})?", re.I)
_MOMENT = r"(?:(?:this|the\s+current|the|my\s+current)\s+(?:exact\s+)?(?:time(?:\s?stamp|\s+code)?|point|spot|moment|second|position|part|frame)(?:\s+(?:in\s+(?:time|the\s+video)|i'?m\s+at))?|current\s+(?:time(?:\s?stamp)?|spot|point)|here|(?:right\s+)?now|where\s+(?:i\s+am|i'?m(?:\s+(?:at|watching(?:\s+it)?))?|it\s+is|we\s+are)(?:\s+(?:right\s+)?now)?)"
_TIME = re.compile(
    r",?\s+(?:with|and\s+(?:include|add))\s+(?:the\s+)?(?:current\s+)?(?:time\s?(?:stamp|code)|time)(?:\s+(?:included|for\s+right\s+now))?(?:\s+as\s+the\s+start)?(?:\s+for\s+right\s+now)?\b"
    rf"|,?\s+(?:(?:and\s+)?(?:make\s+sure\s+)?(?:it\s+)?(?:starts?|starting|to\s+start)(?:\s+(?:right\s+)?(?:at|from))?|(?<!looking\s)at|from|for(?!\s+now\b)|with)\s+{_MOMENT}\b(?:\s+as\s+the\s+start)?"
    r"|,?\s+with\s+the\s+start\s+time\s+set\s+to\s+this\s+moment\b"
    r"|\btime[\s-]?stamped\s+(?=(?:video\s+)?(?:link|url))",
    re.I,
)
_WORDS = re.compile(r"[\s,;.]+(?:and\s+(?:say|tell\s+(?:him|her|them)|write|add(?!\s+(?:the\s+)?(?:current\s+)?time))|saying|and\s+add\s+the\s+words|with\s+the\s+(?:message|words|note|caption))(?:\s+that)?[\s:,]+(?P<words>\S.*)$", re.I | re.S)
_LEAD = re.compile(
    rf"^(?:(?:please|hey|yo|ok|okay|so|um+|uh+|like|now|just|quickly|also|then|and|(?:can|could|will|would)\s+(?:you|u|ya)(?:\s+(?:mind|be\s+able\s+to|please))?|would\s+it\s+be\s+possible\s+to|go\s+ahead\s+and|i\s+(?:want|need|would\s+like)\s+(?:you\s+)?to|{OWN_NAME})[\s,]+)*"
    r"(?:(?:open|use|go\s+(?:in)?to)\s+(?:my\s+|the\s+)?(?:i?messages?(?:\s+app)?|mail)\s+(?:and|to)\s+)?",
    re.I,
)
# 28 December: "share this video to ... on messages and do not send" matched nothing here, and a 4B clicked at the page's
# Share button for 40 seconds.
_HOLD = re.compile(
    r"[\s,;.]+(?:(?:and|but|just|only|then|please)[\s,]+)*(?:(?:do\s+not|don'?t|do\s+n't|never|without)\s+(?:(?:actually|really|yet|you)\s+)?(?:send(?:ing)?|(?:hit|press|click|tap)(?:ting|ing|ping)?\s+(?:on\s+)?(?:send|return|enter))"
    r"|(?:i'?ll|i\s+will|let\s+me|i\s+want\s+to)\s+(?:send|press\s+send|hit\s+send)|leave\s+(?:it|that)\s+(?:unsent|as\s+a\s+draft)|as\s+a\s+draft)"
    r"(?:\s+(?:it|this|that|the\s+(?:message|text|link|video)|anything))?(?:\s+(?:off|out|yet|though|myself|for\s+now|just\s+yet|right\s+now|now|for\s+me|please))*[\s.!?]*$",
    re.I,
)
_TAIL = re.compile(r"(?:[\s,]+(?:please|pls|for\s+me|real\s+quick|right\s+now|now|quickly|thanks|thank\s+you|ok(?:ay)?|like|dude|bro))+$", re.I)
# "um", "uh", and "like" between commas or after "can you", "so", "um": said while thinking.
_FILLER = re.compile(r"(?:^|(?<=[\s,]))(?:um+|uh+)\b,?\s*|(?<=,)\s*like\s*,", re.I)
_ING = {"sending": "send", "sharing": "share", "texting": "text", "forwarding": "forward", "messaging": "message", "emailing": "email", "copying": "copy"}
# Somewhere to put it, not somebody.
_NOBODY = frozenset(
    "me him her them us it you this that everyone everybody someone somebody anyone people myself yourself all both each one two more reddit twitter x whatsapp instagram discord slack snapchat telegram signal facebook messenger tiktok linkedin"
    " notes note reminders reminder calendar safari zen chrome helium orion firefox brave edge arc word pages numbers excel google docs drive sheets mail email gmail outlook messages message text printer print tv airdrop desktop downloads documents finder trash bin"
    " phone iphone ipad watch mac macbook laptop computer kindle clipboard bluetooth school work home bed back again today tonight tomorrow later soon here there left right top bottom up down side half other another next window screen display monitor tab browser folder file"
    " private public new friend friends family class team boss teacher professor brother sister wife husband girlfriend boyfriend partner kids mine theirs hers his ours yours app group chat".split()
)


def _person(raw: str, typed_ok: bool, sure: bool = False) -> str:
    """ "my mom" -> "Mom", "the Jordan and Casey group chat" -> "Jordan and Casey"; "" when it is nobody."""
    said = " ".join(raw.split())
    said = re.sub(rf"^my\s+(?={_KIN}$)", "", said, flags=re.I)
    if re.search(r"\sgroup(?:\s*chat)?$", said, re.I):
        name = re.sub(r"^(?:the|my|our)\s+|\sgroup(?:\s*chat)?$", "", said, flags=re.I).strip()
        return name if name and name.lower() not in _NOBODY else ""
    words = said.split()
    if any(w.lower() in _NOBODY for w in words):
        return ""
    if re.fullmatch(_KIN, said, re.I):
        return said.capitalize()
    if sure and len(words) > 1 and words[0][:1].isupper():
        said = " ".join(w if w[:1].isupper() else w.capitalize() for w in words)  # "Orlin vak see": a surname heard as words
        words = said.split()
    if not all(w[:1].isupper() for w in words):
        # Typed without capitals: only one word, and only where messages were asked for.
        if not (typed_ok and len(words) == 1 and len(said) >= 3):
            return ""
        said = said.capitalize()
    # The same person must be read by the steps that find the conversation (brain/answers.chat_with).
    return said if chat_with(f"Send a message to {said}") == said.split()[0] or chat_with(f"Send a message to {said}") == said else ""


def asked(text: str) -> Share | None:
    """What `text` asks to have passed on, when that is all it asks."""
    said = " ".join((text or "").replace("\u2019", "'").split())
    if not 8 <= len(said) <= 300 or "\n" in text:
        return None
    said = _FILLER.sub(" ", said)
    said = re.sub(r"\bi am\b", "i'm", " ".join(said.split()).strip(" ,"), flags=re.I)
    words = ""
    said, hold = _HOLD.subn("", said)
    if m := _WORDS.search(said):
        words, said = m["words"].strip().strip('"\u201c\u201d').rstrip(), said[: m.start()]
    said, timed = _TIME.subn("", said.rstrip(" .!?"))  # first: "right now" at the end is the moment meant, no politeness
    said = _TAIL.sub("", _LEAD.sub("", said.rstrip(" .!?"))).rstrip(" ,.!?")
    said = re.sub(r"^(\w+ing)\b", lambda m: _ING.get(m[1].lower(), m[1]), said)
    said = re.sub(r"^(can\s+you|could\s+you|so)[\s,]+like[\s,]+", "", said, flags=re.I)
    said, later = _TIME.subn("", said)
    timed += later
    said = _TAIL.sub("", said).rstrip(" ,.!?")
    if (_COPY.fullmatch(said) or timed and _GET_TIMED.fullmatch(said)) and not words and not hold:
        return Share("copy", time=bool(timed))
    for form in _FORMS:
        if not (m := form.fullmatch(said)):
            continue
        groups = m.groupdict()
        verb, via = groups["verb"].lower(), f"{groups.get('via1') or ''}{groups.get('via2') or ''}"
        mail = "mail" in verb or bool(re.search(r"\b(?:e-?mail|mail|inbox)", via, re.I))
        page = " ".join(groups["page"].lower().split())
        if verb in ("drop", "pass", "relay") and not via:
            return None  # "drop this on the desktop"
        if re.fullmatch(r"(?:this|that|the|the current|this current) address(?: (?:right )?here)?", page):
            return None  # "send Nora the address" is a street's, more often than the page's
        who = _person(groups.get("who") or groups.get("who2") or "", bool(via) or verb in ("text", "message", "imessage"), sure=bool(via) and not mail)
        if not who or (words or hold) and mail:
            return None
        return Share("mail" if mail else "messages", who, bool(timed), words, page == "it", page in ("it", "this", "this one"), bool(hold))
    return None


_TRACKING = re.compile(r"^(?:utm_\w+|fbclid|gclid|dclid|msclkid|yclid|mc_cid|mc_eid|igsh|igshid|si|feature|pp|ab_channel|ref_src|ref_url|_hsenc|_hsmi|mkt_tok|vero_id|cmpid|smid|share_id|spm)$", re.I)


def _youtube_id(host: str, path: str, query: str) -> str:
    if host == "youtu.be":
        return path.strip("/").split("/")[0]
    if host in ("youtube.com", "m.youtube.com", "music.youtube.com") and path == "/watch":
        return dict(parse_qsl(query)).get("v", "")
    return ""


def clean(address: str, seconds: int | None = None) -> str:
    """The address to pass on: a video without its playlist, place and tracking; any other page without tracking.
    `seconds`: a video starts there. "" when `address` is no web page."""
    try:
        u = urlsplit((address or "").strip())
    except ValueError:
        return ""
    host = (u.hostname or "").removeprefix("www.")
    if u.scheme not in ("http", "https") or not host or "." not in host:
        return ""
    at = f"&t={seconds}s" if seconds else ""
    if (video := _youtube_id(host, u.path, u.query)) and re.fullmatch(r"[\w-]{6,20}", video):
        return f"https://www.youtube.com/watch?v={video}{at}"
    if host in ("youtube.com", "m.youtube.com") and (m := re.match(r"/(shorts|live)/([\w-]{6,20})", u.path)):
        return f"https://www.youtube.com/{m[1]}/{m[2]}" + (f"?t={seconds}" if seconds else "")
    # The other parts stay as they are written: a key in them may not survive being encoded again.
    query = "&".join(p for p in u.query.split("&") if p and not _TRACKING.match(p.split("=", 1)[0]))
    return urlunsplit((u.scheme, u.netloc.rsplit("@", 1)[-1], u.path, query, u.fragment))


def is_video(address: str) -> bool:
    return re.match(r"https://www\.youtube\.com/(?:watch\?v=|shorts/|live/)", clean(address)) is not None


# What is open there is the user's own mail, file or chat: "this" means that, not its address, which nobody else could open.
_OWN = re.compile(r"(?:mail|docs|drive|photos|messages|calendar|keep)\.google\.com|outlook\.(?:live|office|office365)\.com|mail\.(?:yahoo|proton)\.(?:com|me)|(?:[\w-]+\.)?icloud\.com|web\.whatsapp\.com|(?:[\w-]+\.)?sharepoint\.com")


def own_content(address: str) -> bool:
    try:
        return _OWN.fullmatch((urlsplit(address or "").hostname or "").removeprefix("www.")) is not None
    except ValueError:
        return False
