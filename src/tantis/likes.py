""" "Like this video", "dislike it", "take my like back": YouTube's two buttons under the video, pressed without a model; and its Subscribe button.

25 December, the owner: "Like and dislike the video should be instant commands if possible. If the bot cannot find the
instant like / dislike button, then use the model to find it." It took 13 s and two models. The page says whether a button
is pressed in, so what is liked already is not pressed again, which would take the like back.

28 December, the owner named YouTube's other buttons as what was missing: Subscribe. Only on YouTube, only its own
"Subscribe to <channel>." button, and only when it is plainly said: "click on the Subscribe button" goes to the model as
before. Unsubscribing and Watch later sit in menus that only show to a signed-in account, so they stay with the model.
"""

from __future__ import annotations

import re
from urllib.parse import urlsplit

from .wordings import trimmed

KINDS = ("like", "dislike", "unlike", "undislike", "subscribe")

_VID = r"(?:(?:the|this|that|my|his|her|their)\s+)?(?:(?:current|open|whole)\s+)?(?:you\s?tube\s+)?(?:video|vid|clip|short|one|upload|content|thing|page)(?:\s+(?:here|that\s+is\s+playing|that's\s+playing|playing|(?:currently\s+)?open|on\s+(?:the\s+|my\s+)?screen))?"
_IT = rf"(?:{_VID}|it|this|that)"
_ON_IT = rf"(?:\s+(?:on|to|for|from|off(?:\s+of)?|of|under|below|here\s+on)\s+(?:{_IT}|you\s?tube|(?:the|my)\s+screen))?"
_HIT = r"(?:(?:go\s+)?(?:and\s+)?hit|press|click(?:\s+on)?|tap(?:\s+on)?|push|smash|use|select)"
_GIVE = r"(?:give|leave|drop|put|add|throw|send|show)"
_BACK = r"(?:remove|undo|take\s+(?:back|away|off)|get\s+rid\s+of|cancel|delete|clear|retract|revoke|withdraw|reverse|un-?\s?do|un-?\s?press|un-?\s?click|turn\s+off|drop)"
_UP = r"(?:thumbs?[\s-]*up)"
_DOWN = r"(?:thumbs?[\s-]*down)"


def _both(name: str, thumb: str) -> str:
    """A like, or a dislike: `name` is the word, `thumb` the thumb."""
    n = rf"(?:{name}|{thumb})"
    return "|".join((
        rf"(?:go\s+(?:ahead\s+and\s+)?)?{name}\s+{_IT}(?:\s+(?:on\s+you\s?tube|for\s+me))?",
        rf"{thumb}\s+(?:(?:for|on|to)\s+)?{_IT}",
        rf"{_GIVE}\s+{_IT}\s+(?:a|my|the|one)\s+(?:big\s+|quick\s+|huge\s+|nice\s+)?{n}",
        rf"(?:{_GIVE}|do|register|perform|cast|record|submit)\s+(?:a|my|the|one)\s+(?:big\s+|quick\s+|huge\s+|nice\s+)?{n}{_ON_IT}",
        rf"{_HIT}\s+(?:the\s+|that\s+|on\s+)*(?:you\s?tube\s+)?{n}(?:\s+(?:button|icon|option|thing|symbol))?{_ON_IT}",
        rf"{name}\s+button",
        rf"mark\s+{_IT}\s+as\s+(?:{name}d|a\s+{name})",
        rf"{'up' if name == 'like' else 'down'}vote\s+{_IT}",
    ))  # fmt: skip


def _undone(name: str, thumb: str) -> str:
    n = rf"(?:{name}|{thumb})"
    return "|".join((
        rf"(?:unmark|scrub|erase|rip|pull)\s+(?:my|the|that|this)\s+{n}(?:\s+(?:back|off))?{_ON_IT}",
        rf"un-?\s?{name}\s+(?:that\s+)?(?:you\s?tube\s+)?(?:{_IT}|thing)(?:\s+(?:on\s+you\s?tube|for\s+me))?|un-?\s?{name}",
        rf"{_BACK}\s+(?:my|the|that|this|your)\s+{n}{_ON_IT}",
        rf"take\s+(?:my|the|that|your)\s+{n}\s+(?:back|away|off){_ON_IT}",
        rf"take\s+(?:my|the|that|your)\s+{n}\s+(?:off|from)\s+(?:of\s+)?{_IT}",
        rf"turn\s+(?:my|the|that)\s+{n}\s+off{_ON_IT}",
    ))  # fmt: skip


_CHANNEL = r"(?:(?:this|that|the)\s+(?:you\s?tube\s+)?(?:channel|you\s?tuber|creator|guy|person)|(?:his|her|their)\s+(?:you\s?tube\s+)?channel|him|her|them)"
_SUBSCRIBE = (
    rf"(?:sub(?:scribe)?\s+to\s+(?:{_CHANNEL}|this\s+account)(?:\s+(?:on\s+you\s?tube|here|today))?|subscribe(?:\s+(?:here|on\s+you\s?tube))?)(?:\s+for\s+me)?"
    r"|add\s+(?:this|the)\s+channel\s+to\s+my\s+subscriptions"
    r"|(?:hit|smash)\s+(?:the\s+|that\s+)?subscribe(?:\s+button)?(?:\s+for\s+me)?"
)
_NOT_NOW = re.compile(r"^\W*(?:is|are|am|can\s+i|could\s+i|may\s+i|should|do|does|did|how|why|what|when|where|if|make\s+sure|don['\u2019]t\s+forget|remember)\b", re.I)  # a question, or an outro's line
_ASKED = {
    "subscribe": re.compile(_SUBSCRIBE, re.I),
    "unlike": re.compile(_undone("like", _UP), re.I),
    "undislike": re.compile(_undone("dislike", _DOWN), re.I),
    "dislike": re.compile(_both("dislike", _DOWN), re.I),
    "like": re.compile(_both("like", _UP), re.I),
}
_JUST = re.compile(r"\s+(?:that\s+)?(?:i|you|we)(?:'ve|\s+have)?\s+(?:just\s+|already\s+|accidentally\s+|mistakenly\s+)*(?:gave|given|put|left|liked|disliked|added|pressed|clicked|did|hit)(?:\s+(?:to\s+)?(?:it|this|there|on\s+it|(?:to\s+|on\s+)?(?:this|the|that)\s+(?:video|one|clip)))?(?:\s+(?:earlier|before|by\s+(?:accident|mistake)|accidentally|just\s+now))*$", re.I)  # "the like I just gave"
# "... because it is misleading", "... since I found it helpful": why, not what
_REASON = re.compile(r"[\s,;.]+(?:because|since|cause|'cause|cuz|coz|as|for)\s+(?:i|it|it's|its|this|that|that's|the|he|she|they|my|we)\b(?!\s+(?:video|clip)\s*$).*$|\s+(?:so\s+(?:that\s+)?(?:i|the|others|other|they|he|she|it|people|you\s?tube)|to\s+(?:show|let|support|boost|help|tell|make|express|thank|say|save))\b.*$", re.I | re.S)
_SENTENCE = re.compile(r"^\W*(?:i|we|you|he|she|they|people|does|do|did|is|are|what|why|how|who|if|when|would)\b(?!\s+(?:want|need|would\s+like)\s+(?:you\s+)?to\b)", re.I)


def asked(text: str) -> str:
    """ "like", "dislike", "unlike" or "undislike", when that is all that `text` asks for; else ""."""
    text = " ".join(text.replace("\u2019", "'").split())
    if not 3 < len(text) <= 160:
        return ""
    wish = not _NOT_NOW.match(text)
    text = re.sub(r"^i\s+(?:really\s+)?(?:do\s+not|don't|did\s+not|didn't|hate|dislike|love|like|loved|liked)\s+(?:\w+\s+){0,4}?(?:video|it|this|one|clip)\s*[,.;]+\s*(?:so\s+)?(?=\S+\s+\S)", "", text, flags=re.I)  # "I don't like this video, press dislike"
    text = re.sub(r"[\s,]+(?:ok(?:ay)?|yeah|alright|will\s+you)[\s.!?]*$", "", text, flags=re.I)
    text = re.sub(r"^\W*(?:like\s*,\s*)+|^\W*(?:make\s+sure\s+(?:to|you)|don't\s+forget\s+to|remember\s+to)\s+", "", text, flags=re.I)
    text = _JUST.sub("", _REASON.sub("", text))
    said = re.sub(r"^(?:just|please|also|now|and|then|so|ok|okay|hey|go\s+ahead\s+and|quickly)\s+", "", trimmed(text), flags=re.I).strip(" .,!?")
    said = re.sub(r"^i\s+(?:want|need|would\s+like)\s+(?:you\s+)?to\s+", "", said, flags=re.I)
    if _SENTENCE.match(said):
        return ""
    return next((kind for kind, rx in _ASKED.items() if rx.fullmatch(said) and (wish or kind != "subscribe")), "")


_NAMES = {
    "like": re.compile(r"\W*like this (?:video|short)\b.*", re.I | re.S),
    "dislike": re.compile(r"\W*dislike this (?:video|short)\b.*", re.I | re.S),
    "subscribe": re.compile(r"\W*subscribe to \S.*", re.I | re.S),
}
_SUBSCRIBED = re.compile(r"\W*(?:unsubscribe from \S.*|unsubscribe\W*|subscribed\b.*)", re.I | re.S)  # what stands there instead


def which(kind: str) -> str:
    """The button that `kind` is about."""
    return "dislike" if kind in ("dislike", "undislike") else "subscribe" if kind == "subscribe" else "like"


def on_youtube(address: str | None) -> bool:
    """A Subscribe button anywhere else is a newsletter's or a paid one."""
    host = (urlsplit(address or "").hostname or "").lower()
    return host == "youtube.com" or host.endswith(".youtube.com")


def subscribed(controls: list[dict] | None) -> bool:
    return button(controls, "subscribe") is None and any(el.get("role") not in ("AXStaticText", "AXLink") and _SUBSCRIBED.fullmatch(_name(el)) for el in controls or [])


def _name(el: dict) -> str:
    return " ".join(str(el.get("title") or el.get("label") or "").split())


def named(kind: str, names: list[str]) -> bool:
    found = {" ".join(n.split()).lower() for n in names if _NAMES[which(kind)].fullmatch(" ".join(n.split()))}
    return len(found) == 1 if kind == "subscribe" else bool(found)


def button(controls: list[dict] | None, kind: str) -> dict | None:
    """YouTube's own button for it; also outside of the picture when `controls` has those."""
    found = [
        el for el in controls or []
        if el.get("role") not in ("AXStaticText", "AXLink", "AXImage", "AXGroup") and el.get("enabled") is not False and all(isinstance(el.get(k), int) for k in ("x", "y", "w", "h")) and _NAMES[which(kind)].fullmatch(_name(el))
    ]  # fmt: skip
    if kind == "subscribe" and len({_name(el).lower() for el in found}) > 1:
        return None  # several channels are offered: which one is meant is not for a rule
    return min(found, key=lambda el: el["y"], default=None)


def pressed_in(el: dict) -> bool | None:
    """Whether it is liked now; None when the page does not say."""
    if _NAMES["subscribe"].fullmatch(_name(el)):
        return False  # it offers to: once subscribed, this button is gone
    value = str(el.get("value") if el.get("value") is not None else "").strip().lower()
    return {"1": True, "true": True, "0": False, "false": False}.get(value)


def in_view(el: dict, height: int, top: int = 0) -> bool:
    """A click reaches it: below the page's bar at the top, and not under the edge of the window."""
    y = el["y"] + el["h"] // 2
    return max(top, 0) + 0.12 * height < y < height - 14


def settled(kind: str) -> str:
    """What to say when there is nothing to press."""
    return {
        "like": "You like this video already.",
        "dislike": "You dislike this video already.",
        "unlike": "There is no like of yours on this video.",
        "undislike": "There is no dislike of yours on this video.",
        "subscribe": "You are subscribed already.",
    }[kind]


def goal(kind: str) -> bool:
    return kind in ("like", "dislike", "subscribe")
