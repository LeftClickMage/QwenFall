""" "Write me a comment that says this is a very cool experience, but do not press send", on a YouTube video.

25 December, 20:51: the 4B typed at once, without a click into the box. On YouTube letters are shortcuts, and each space
scrolls: the page went far past the comments, nothing was in the box, and it said "Done". So code goes to the box, clicks it,
sees that it has the keys, types, and reads back what is there. "Comment" is pressed only when the user asks to post it: it
is public, and under their name. The steps on the page are in steps.py (`_write_comment`).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .look import _ask

SCREENS = 9  # down from the player to the box, 0.6 of a screen each
SCREENS_OPEN = 24  # 26 December: under an open description with chapters the box was more than nine down
BOX = re.compile(r"\W*add a (?:public )?(?:comment|reply)\b\W*", re.I)
OFF = re.compile(r"\bcomments are turned off\b", re.I)
SEND = re.compile(r"\W*comment\W*", re.I)
MOST = 1500  # letters
PROMPT = (
    "Write a comment for a YouTube video{title}: {what}. One or two short sentences, in plain words, as the user would write it "
    "themselves. No hashtags and no quotation marks. Reply with only the comment."
)

_LEAD = (
    r"(?:(?:(?:can|could|would|will)\s+you(?:\s+(?:be\s+able\s+to|kindly|possibly))?|please|hey|ok|okay|now|then|and|just|so|also|um+|uh+|go\s+ahead\s+and|help\s+me|i(?:'d|\s+would)?\s+(?:want|like|need)\s+(?:you\s+)?to|i\s+want|i\s+need"
    r"|(?:go|scroll)\s+(?:down\s+)?to\s+the\s+comments?(?:\s+(?:section|box))?(?:\s+and)?)[\s,]+)*"
)
_VERB = r"(?P<verb>write|type|leave|post|put|make|add|drop|submit|publish|send|enter|draft|create|give|do|compose|craft|pen|jot|prepare|insert|place|throw|key)"
_WHERE = r"(?:\s+(?:on|under|below|for|to|in|here\s+on)\s+(?:(?:the|this|that|his|her|their)\s+)?(?:you\s?tube\s+)?(?:video|vid|clip|one|comments?(?:\s+(?:section|box|field))?|here|it|you\s?tube)|\s+(?:down\s+)?here)?"
_KIND = r"(?P<kind>(?:(?:new|nice|short|quick|public|little|positive|funny|good|kind|friendly|polite|youtube|you\s+tube|long|critical|great|sweet|supportive|simple|random|thoughtful)\s+)*)"
_SAYS = r"(?:that\s+(?:just\s+)?(?:says?|reads?|goes)|which\s+says?|saying|that\s+is|with\s+the\s+(?:text|words)|with|says?|and\s+(?:say|write|type|put)|like)"
_COMMENT = rf"(?:an?|the|this|my|one|another|some)?\s*{_KIND}comments?"
_MARKS = " \t\"'“”‘’:,-"

_ASKS = (
    re.compile(rf"{_LEAD}{_VERB}\s+(?:me\s+|down\s+|up\s+|out\s+|in\s+)*{_COMMENT}{_WHERE}\s*(?:{_SAYS}\b\s*[:,]?|[:,])\s*(?P<text>\S.*)", re.I | re.S),
    re.compile(rf"{_LEAD}(?P<verb>comment){_WHERE}\s*(?:{_SAYS}|that|[:,])\s*[:,]?\s*(?P<text>\S.*)", re.I | re.S),
    re.compile(rf"{_LEAD}(?P<verb>comment)\s+(?P<text>[\"“].+?[\"”]){_WHERE}(?P<rest>.*)", re.I | re.S),
    re.compile(rf"{_LEAD}(?P<verb>comment)\s+(?!(?:on|about|for)\b)(?P<text>\S.*?)\s+(?:on|under|below)\s+(?:the|this|that|his|her|their)\s+(?:you\s?tube\s+)?(?:video|vid|clip)(?P<rest>.*)", re.I | re.S),
    re.compile(rf"{_LEAD}{_VERB}\s+(?:out\s+|down\s+)?(?:the|this)\s+comment\s+(?!(?:about|on|under|for|to|in|section|box|saying|that)\b)(?P<text>\S.*?)(?:\s+(?:on|under|below|to)\s+(?:the|this|that|his|her|their)\s+(?:you\s?tube\s+)?(?:video|vid|clip))(?P<rest>.*)", re.I | re.S),
    re.compile(rf"{_LEAD}(?P<verb>say|write|type|put|post|enter|leave|add|drop|draft)\s+(?:out\s+|down\s+)?(?!(?:a|an|the|my)\s+comment)(?P<text>\S.*?)\s+(?:in|into|as)\s+(?:(?:the|a|my)\s+)?(?:(?:you\s?tube|video)\s+)?comments?(?:\s+(?:section|box|field))?(?:\s+(?:on|under|below|for|to)\s+(?:(?:the|this|that|his|her|their)\s+(?:you\s?tube\s+)?(?:video|vid|clip)|it|this|that))?(?P<rest>\W.*|)", re.I | re.S),
)  # fmt: skip
_ABOUT = re.compile(
    rf"{_LEAD}{_VERB}\s+(?:me\s+|up\s+)*{_COMMENT}{_WHERE}\s*(?P<what>(?:about|on\s+how|telling|thanking|praising|asking|complimenting|congratulating|that\s+(?:tells|thanks|asks|praises|compliments|explains|talks|congratulates))\b.+|)", re.I | re.S
)
# Said about the sending, at the end.
_PRESS = r"(?:press|hit|click|tap|push)(?:ing)?(?:\s+on)?\s+(?:the\s+)?(?:send|post|comment|submit|enter|return|publish|it|anything)(?:\s+button)?"
_SENDS = rf"(?:(?:actually\s+|really\s+)?(?:{_PRESS}|(?:send|post|submit|publish)(?:ing)?(?:\s+(?:it|that|this|the\s+comment|anything))?))"
_NOT_SENT = re.compile(
    rf"[\s,.;]*(?:\b(?:but|and|just|though)\b[\s,]*)*(?:\bplease\b[\s,]*)?(?:\b(?:do\s+not|don'?t|dont|never|without|no|not|refrain\s+from|avoid|hold\s+off\s+on|wait\s+(?:before|on))\b\s+(?:actually\s+)?{_SENDS}|\b(?:keep|save|leave)\s+it\s+(?:as\s+a\s+draft|in\s+(?:the\s+)?drafts?).*?|\bi(?:'ll|\s+will|\s+want\s+to|'d\s+like\s+to)\s+(?:{_SENDS})(?:\s+(?:myself|on\s+my\s+own))?|\bleave\s+it\s+(?:there|in\s+the\s+box|unsent|for\s+me).*?|\blet\s+me\s+{_SENDS}(?:\s+myself)?)"
    r"(?:\s+(?:(?:just\s+)?yet|please|for\s+now|though|until\s+i.*|myself|ok(?:ay)?|now|at\s+all))*[\s.!?]*$", re.I)  # fmt: skip
_SENT = re.compile(rf"[\s,.;]*(?:\b(?:and|then|and\s+then)\b[\s,]*)+(?:please\s+|just\s+|also\s+|go\s+ahead\s+and\s+)*{_SENDS}(?:\s+(?:please|for\s+me|now|too|right\s+away))*[\s.!?]*$", re.I)
_TAIL = re.compile(r"[\s,]*\b(?:please|for\s+me|thanks|thank\s+you)[\s.!?]*$", re.I)
_OTHER = re.compile(r"\b(?:in\s+(?:my|the|this)\s+(?:code|function|file|document|doc|script|spreadsheet|sheet|cell|pull\s+request|repo)|github|instagram|facebook|reddit|tik\s?tok|twitter|linkedin|google\s+docs?)\b", re.I)
_REPLIES = re.compile(r"^\W*(?:\w+\W+){0,4}?(?:reply|respond|delete|remove|find|read|show|like|edit|pin|report|summari[sz]e)\b", re.I)


@dataclass
class NewComment:
    text: str  # what it is to say; "" while `what` has to be written first
    what: str = ""
    posts: bool = False  # the user asked for it to go out
    stage: str = "start"  # start, look, clicked, typed, over
    screens: int = 0
    clicks: int = 0
    far: bool = False  # the description is open, so the box is a long way down


def new_comment(task: str) -> NewComment | None:
    """The comment that `task` wants on the video, when that is all it asks for."""
    said = " ".join(task.replace("\u2019", "'").split())
    if len(said) > MOST or not re.search(r"\bcomments?\b", said, re.I) or _REPLIES.match(said):
        return None
    body, forbidden, asked = said, False, False
    if m := _NOT_SENT.search(body):
        body, forbidden = body[: m.start()], True
    elif m := _SENT.search(body):
        body, asked = body[: m.start()], True
    for rx in _ASKS:
        if (m := rx.fullmatch(body.strip())) is None:
            continue
        rest = (m.groupdict().get("rest") or "").strip(" .,!?")
        if rest and not re.fullmatch(r"(?:please|for me|thanks|thank you|now)", rest, re.I) or _OTHER.search(body[: m.start("text")]) or _OTHER.search(rest):
            return None
        text = m["text"].strip()
        if text[:1] in "\"“'‘" and text[-1:] in "\"”'’." and len(text) > 2:
            text = text.strip(" .") if text[-1] == "." and text[-2] in "\"”'’" else text
        else:
            text = _TAIL.sub("", text) or text
        text = text.strip(_MARKS)
        if text[-1:] == "?" and re.match(r"\W*(?:\w+\W+){0,2}?(?:can|could|would|will)\s+you\b", said, re.I) and not re.match(r"(?:what|when|where|who|why|how|which|is|are|was|were|do|does|did|can|could|will|would|should|have|has|any)\b", text, re.I):
            text = text.rstrip("? ")  # that of "can you ...?"
        if not re.search(r"\w|[^\x00-\x7f]", text) or re.fullmatch(r"(?:it|this|that|something|anything|a|an|the)(?:\s+\w+)?", text, re.I):
            return None
        posts = not forbidden and (asked or m["verb"].lower() in ("post", "submit", "publish", "send"))
        return NewComment(text[:1].upper() + text[1:], posts=posts)
    if (m := _ABOUT.fullmatch(_TAIL.sub("", body).strip(" .,!?"))) and (m["what"] or m["kind"].strip()) and not _OTHER.search(body):
        kind = " ".join(m["kind"].split())
        what = f"a {kind + ' ' if kind else ''}comment {m['what']}".strip()
        return NewComment("", what, posts=not forbidden and (asked or m["verb"].lower() in ("post", "submit", "publish")))
    return None


async def written(provider, what: str, title: str = "") -> str:
    """The words of a comment that the user only described."""
    said = (await _ask(provider, PROMPT.format(what=what, title=f' called "{title}"' if title else ""), None, 120)).strip(" \"“”\n")
    return " ".join(said.split())[:500]


def plain(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", text.lower())


def there(texts: list[str], comment: str) -> bool:
    """The comment stands among what the page shows; a box may tell only its beginning."""
    want = plain(comment)
    for t in texts:
        has = plain(t)
        if has and (has == want or len(has) >= min(24, len(want)) and (want.startswith(has) or has.startswith(want))) or not want and t.strip() == comment.strip():
            return True
    return False
