"""The address of the page in the browser, which the app reads beside the picture.

A small model cannot see that a page has changed: on 21 December "Go to this
YouTuber's channel homepage" took 49 s. It pressed Subscribe, clicked the
channel's name four times, and looked three more times at the channel's own page
before it said so. The address says it at once.

Nothing here reads the page or asks a model.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import parse_qsl, unquote, urlencode, urlsplit

from ..wordings import trimmed
from .aim import _usable
from .cards import covered, name_of

SHOWN = 120  # characters of an address that a model gets to see
_TELLS = ("v", "q", "search_query", "list")  # what an address asks for; other parts can be a key to an account


def _parts(address: str) -> tuple[str, str, str]:
    """(host without www, path, query), or three empty strings."""
    try:
        u = urlsplit(address)
        host = (u.hostname or "").removeprefix("www.")
    except ValueError:
        return "", "", ""
    return (host, u.path, u.query) if u.scheme in ("http", "https") and host else ("", "", "")


def shown(address: str) -> str:
    """The address as a model may see it: no sign-in keys, nothing long."""
    host, path, query = _parts(address)
    if not host:
        return ""
    path = "/".join(p if len(p) <= 60 else p[:20] + "..." for p in unquote(path).split("/")).rstrip("/")
    asks = urlencode([(k, v) for k, v in parse_qsl(query) if k in _TELLS])
    return " ".join((host + path + (f"?{asks}" if asks else "")).split())[:SHOWN]


def page_line(now: str, before: str = "") -> str:
    """The line about it in the model's context. `before`: where it was when the last commands were written."""
    if not (here := shown(now)):
        return ""
    line = f"Page address: {here}"
    if before and before != now and (was := shown(before)) and was != here:
        line += f" (a new page has opened: before your last command it was {was})"
    return line


# ------------------------------------------------------------ YouTube's channels
def on_youtube(address: str) -> bool:
    return _parts(address)[0] in ("youtube.com", "m.youtube.com")


def on_a_video(address: str) -> bool:
    return on_youtube(address) and re.match(r"/(?:watch|shorts/|live/)", _parts(address)[1]) is not None


def channel_of(address: str) -> str:
    """ "/@IShowSpeed" for any page of that channel, "" elsewhere."""
    if not on_youtube(address):
        return ""
    m = re.match(r"/(?:@[^/]+|(?:channel|c|user)/[^/]+)", _parts(address)[1])
    return m[0] if m else ""


def channel_home(address: str) -> str:
    return f"https://www.youtube.com{channel_of(address)}"


def is_channel_home(address: str) -> bool:
    path = _parts(address)[1].rstrip("/")
    return bool(channel_of(address)) and path in (channel_of(address), channel_of(address) + "/featured")


def is_channel_videos(address: str) -> bool:
    return bool(channel_of(address)) and _parts(address)[1].rstrip("/") == channel_of(address) + "/videos"


_GO = re.compile(
    r"\W*(?:(?:hey|ok|okay|now|please|just|(?:can|could|would|will) you)\W+)*"
    r"(?:go(?: back)? (?:in)?to|open(?: up)?|visit|show(?: me)?|take me to|bring(?: me)? (?:up|to)|pull up|navigate to|head to"
    r"|switch to|click(?: on)?|press(?: on)?|tap(?: on)?|see|view|check out|look at|go (?:on|onto|into|over to)|get (?:me )?to|jump to)\s+(?P<rest>.+)",
    re.I | re.S,
)
_PERSON = set("youtuber youtubers creator creators person persons guy guys man woman uploader owner streamer artist".split())
_FILLER = set("this that the his her their hers its youtube you tube video videos home homepage page main of for who made profile".split())
_FILLER |= set("posted uploaded it please now channel channels s".split())


def asks_for_their_channel(task: str) -> bool:
    """ "Go to this YouTuber's channel homepage", said about the video that is
    open. Not with a name in it, and not when more is to be done there."""
    said = trimmed(task)
    m = _GO.fullmatch(said)
    if not m and not re.match(r"(?:the\s+)?channel\s+(?:of|for)\b", said, re.I):
        return False
    words = re.findall(r"[^\W_]+", (m["rest"] if m else said).lower())
    if set(words) - _FILLER - _PERSON or "videos" in words:
        return False
    whose = _PERSON | {"his", "her", "their"}
    return bool({"channel", "channels"} & set(words) or whose & set(words) and {"page", "homepage", "profile", "youtube"} & set(words))


_BESIDE = (  # the buttons in the row of the channel's name, the surest first
    re.compile(r"\W*(?:un)?subscribed?\b.*|.*\bnotification setting\b.*", re.I | re.S),
    re.compile(r"\W*(?:join this channel|(?:dis)?like this video)\b.*", re.I | re.S),
)
ROW = 40  # px between the middles of two things in that row


def owner_link(controls: list[dict], width: int, height: int) -> dict | None:
    """The link to the channel of the open video: in the row of Subscribe, to
    its left. The page has other channels' links too, in the description."""
    links = []
    for el in controls:
        if el.get("role") != "AXLink" or not channel_of(str(el.get("url") or "")) or not _usable(el):
            continue
        x, y = _middle(el)
        if 0 < x < width and 0 < y < height and not covered(el, x, y, controls, height):
            links.append(el)
    for names in _BESIDE:
        rows = [el for el in controls if el.get("role") not in ("AXLink", "AXStaticText") and names.fullmatch(name_of(el))]
        for button in sorted(rows, key=lambda el: el["y"]):
            bx, by = _middle(button)
            near = [el for el in links if _middle(el)[0] < bx and abs(_middle(el)[1] - by) <= ROW]
            if near:
                # The picture and the name both lead there: the one with the name in its address, then the nearest.
                return max(near, key=lambda el: ("/@" in el["url"], el["x"]))
    return None


def _middle(el: dict) -> tuple[int, int]:
    return el["x"] + el["w"] // 2, el["y"] + el["h"] // 2


@dataclass
class ToChannel:
    """The way to the channel of the open video (steps.py, `_their_channel`)."""

    stage: str = "look"  # look, clicked, opened, over
    scrolls: int = 0
    name: str = ""
    url: str = ""


# ------------------------------------------------------ what nobody asked for
_FOLLOWS = re.compile(r"\W*(?:subscribe|unsubscribe|follow|unfollow)(?: (?:to|button|now|channel)\b.*)?\W*", re.I | re.S)
_JOINS = re.compile(r"\W*join(?: (?:this channel|button)\b.*)?\W*", re.I | re.S)  # YouTube's: it costs money
_ASKED = re.compile(
    r"subscri|\bfollow|\bjoin|\bsign(?:ing)? ?(?:me )?up|\bnewsletter|\bmember|\bnotif|\bbell\b|\bbuttons?\b|\balerts?\b", re.I
)


def unasked(task: str, label: str, control: dict, address: str = "") -> str:
    """ "subscribe" when this click would follow someone and the request has no
    word of it. What the app calls the control counts before the model's label."""
    if _ASKED.search(task) or control.get("role") == "AXLink":  # a link with that word is an article or a video
        return ""
    name = name_of(control) if control else ""
    name = name or label
    if _FOLLOWS.fullmatch(name):
        return "subscribe or follow"
    return "join" if on_youtube(address) and _JOINS.fullmatch(name) else ""


# What cannot be taken back. 22 December, a made-up job page: the user only said when they can start, the form code found
# no field for it any more, and the 4B typed something and pressed "Submit Application".
_END = r"(?: (?:now|and finish|and close))?\W*"
_SENDS_IT = re.compile(
    rf"\W*(?:(?:submit|send|finish|complete|finali[sz]e)(?: in| off)? (?:(?:my|your|the|this|an?) )?(?:(?:job|internship|online) )?application|(?:agree|sign|certify|review|save|confirm) (?:and|&) (?:submit|send)|submit (?:and|&) \w+){_END}", re.I)  # fmt: skip
_SUBMITS_WORK = re.compile(rf"\W*(?:(?:submit|finish|hand in|turn in|end|complete)(?: (?:my|your|the|this))? (?:quiz|exam|test|assignment|attempt|homework|assessment|work|all(?: answers)?(?: and finish)?|answers)|submit all and finish|turn in|hand in){_END}", re.I)
_PAYS = re.compile(rf"\W*(?:place (?:your |my |the )?order|buy (?:it )?now|pay(?: now| with .{{1,20}}| \W?[\d.,]+)?|(?:complete|confirm|finish) (?:your |my |the )?(?:purchase|order|payment|checkout)|confirm (?:and|&) pay|order now|purchase(?: now)?|start (?:my |your )?(?:free )?trial){_END}", re.I)
_BARE = re.compile(rf"\W*(?:submit|send|apply|finish|done|register|complete){_END}", re.I)
_ABOUT_A_JOB = re.compile(r"\b(?:resume|cover letter|careers?|applicants?|candidates?|equal (?:opportunity|employment)|sponsorship|internship|(?:job|your|my) application|voluntary (?:disclosures|self)|authorized to work|legally authorized|step \d+ of \d+)\b", re.I)
_JOB_SITES = re.compile(r"myworkday|workday|greenhouse\.io|lever\.co|icims|taleo|smartrecruiters|joinhandshake|ashbyhq|jobvite|brassring|successfactors", re.I)
_SAYS_SEND = re.compile(r"\b(?:submit\w*|send(?:ing)?|(?:turn|hand)(?:ing)? (?:it|this|that|them|in|my \w+|the \w+)|finali[sz]e)\b", re.I)
_SAYS_NOT = re.compile(r"\b(?:don'?t|dont|do not|never|not|without|before|until|no|stop (?:before|at))\b[^.;]{0,30}\b(?:submi|send|turn|hand)", re.I)
_SCHOOL_WORK = re.compile(r"\b(?:quiz(?:zes)?|exams?|tests?|questions?|homework|worksheets?|assignments?|problem sets?)\b", re.I)
_SAYS_PAY = re.compile(r"\b(?:buy|order|purchase|pay|check ?out|get me|trial|subscri\w*)\b", re.I)


def ends_it(name: str) -> bool:
    """A button that sends, hands in or pays, or may."""
    return any(rx.fullmatch(name) for rx in (_SENDS_IT, _SUBMITS_WORK, _PAYS, _BARE))


def _application(controls: list[dict], address: str) -> bool:
    texts = " ".join(str(el.get("value") or el.get("title") or "") for el in controls if el.get("role") in ("AXStaticText", "AXHeading", "AXButton", "AXLink"))
    return _JOB_SITES.search(address or "") is not None or len({m.lower() for m in _ABOUT_A_JOB.findall(texts)}) >= 2


def sends_unasked(task: str, name: str, controls: list[dict], address: str = "", waiting: bool = False) -> str:
    """What this button would send or pay for, when the user's words do not ask for that. `waiting`: a form that the
    code filled in is open. "" for everything else."""
    said = task.replace("\u2019", "'")
    sends = _SAYS_SEND.search(said) is not None and _SAYS_NOT.search(said) is None
    if _PAYS.fullmatch(name):
        return "" if _SAYS_PAY.search(said) else "buy or pay for anything"
    if _SENDS_IT.fullmatch(name):
        return "" if sends else "send the application"
    if _SUBMITS_WORK.fullmatch(name):
        return "" if sends or re.search(r"\bfinish (?:the|this|my) (?:quiz|exam|test|attempt)\b", said, re.I) and not _SAYS_NOT.search(said) else "hand in the work"
    # 23 December: "Don't do the quiz" went to the 4B, and it clicked a plain "Submit".
    if _BARE.fullmatch(name) and not sends and (_SAYS_NOT.search(said) or _SCHOOL_WORK.search(said)):
        return "hand in the work"
    if _BARE.fullmatch(name) and not sends and (waiting or _application(controls, address)):
        boxes = sum(el.get("role") in ("AXTextField", "AXTextArea", "AXComboBox", "AXPopUpButton", "AXRadioButton", "AXCheckBox", "AXIncrementor") and "search" not in name_of(el).lower() for el in controls)
        if boxes < 2 and re.fullmatch(r"\W*apply(?: now)?\W*", name, re.I) and re.search(r"\bappl", said, re.I):
            return ""  # the button that opens the form
        return "send the application"
    return ""
