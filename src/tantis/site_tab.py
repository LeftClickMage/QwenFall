""" "Open my YouTube tab in Zen", "open Gmail in Safari", "switch to the tab with Wikipedia": a site, with a tab or a browser named.

26 December, the owner: "failed to open youtube tab in zen". No rule read it: "tab" was no part of a site's name and "in Zen" none
either, so the small model looked for the tab in the picture.

  asked(text)   SiteTab(site, browser, there) or None; every other word has to belong to such a request

`browser`: the app that is named, "" for the one in front. `there`: a tab that is open already may be meant ("my YouTube tab"),
and no new one was asked for.
"""

import re
from dataclasses import dataclass

from .here import _NAMED, _WHY, _WISH, _WRITTEN, _plain
from .websites import known_site, website
from .wordings import casual, trimmed

_APPS = {"safari": "Safari", "zen": "Zen", "firefox": "Firefox", "chrome": "Google Chrome", "helium": "Helium", "arc": "Arc",
         "brave": "Brave Browser", "microsoft edge": "Microsoft Edge", "edge": "Microsoft Edge", "orion": "Orion"}  # fmt: skip
_NAME = "|".join(_APPS)
_WHERE = re.compile(rf"\b(?:(?:in|on|inside|within|using|with|via|to|into|use|open|launch|start|from) (?:(?:the|my) )?(?P<a>{_NAME})(?: (?:browser|window|app))?|(?P<b>{_NAME}) (?=(?:browser )?tab\b)|(?<=\btab )(?P<c>{_NAME})$)\b(?!')", re.I)
_TAB = re.compile(r"\btab\b", re.I)
_NEW = re.compile(r"\b(?:new|another|separate|fresh|second|extra|blank|empty)\b|\ban? (?=(?:[\w.]+ ){1,3}tab\b)", re.I)
_FRESH = re.compile(r"\b(?:open|opening|launch|start|use|put|load|fire)\b", re.I)  # "open YouTube in Zen": its home page, not the video there
# What brings a tab up. Not "move", "play", "type" or "close", which do something else with it.
_OPENS = "open opens opening reopen pull bring go going load launch start visit show get take navigate head hop jump switch swap change flip return view see find give put fire boot make create add use select focus pop want need have display access locate activate fetch reveal grab navigate enable toss swing hit locating finding opening"
_REST = (
    "i i'm i'd i'll me my we us you your it the a an to into onto in inside on at of over for with from so and then by up back out just only also now quickly quick fast real really right away has have having"
    " that new another separate fresh second extra blank empty other already is currently opened existing current"
    " can could would will please kindly like love let let's gotta wanna hey yo hi ok okay well um uh"
    " site website page homepage browser tab front forward app again mind thanks thank screen that be able using within"
)
_KNOWN = frozenset(f"{_OPENS} {_REST}".split())
_ASKS = re.compile(r"(?:is|are|was|were|do|does|did|has|have (?:i|you)|should|what|what's|why|how|when|where|where's|which|who)\b", re.I)
_NOT = re.compile(r"\b(?:don't|dont|do not|not|never|without|both|every|all|private|incognito)\b", re.I)


@dataclass(frozen=True)
class SiteTab:
    site: str  # its address
    browser: str
    there: bool


# What for, that asks for nothing more
_TO = re.compile(r"\s+(?:to (?:continue|begin|unwind|catch up|see what|find (?:a|some|something) (?:\w+ ?){1,2}$)|for some )[^,;.]*$", re.I)


def asked(text: str) -> SiteTab | None:
    """As it is said, else without its reason: "the Netflix tab in Safari because I am bored"."""
    return _asked(text) or _asked(short) if (short := _TO.sub("", _WHY.sub("", casual(text).strip(" .!?,")))) and _TAB.search(short) else _asked(text)


def _asked(text: str) -> SiteTab | None:
    said = trimmed(_WISH.sub(" ", _plain(text)))
    said = re.sub(r"\b(switch|change|flip) tabs to\b", r"\1 to the tab", said, flags=re.I)
    said = re.sub(r"\bgoogle chrome\b", "Chrome", said, flags=re.I)  # not the site Google
    if not said or len(said) > 160 or '"' in said or _ASKS.match(said) or _NOT.search(said):
        return None
    found = _WRITTEN.findall(said) or [re.sub(r"'s$", "", n) for n in _NAMED.findall(said)]
    if len(found) != 1 or not (known_site(found[0]) or "." in found[0]) or (site := website(found[0])) is None:
        return None
    rest = " ".join(_NAMED.sub(" ", _WRITTEN.sub(" ", said)).split())
    apps = {_APPS[(m["a"] or m["b"] or m["c"]).lower()] for m in _WHERE.finditer(rest)}
    if len(apps) > 1 or not apps and not _TAB.search(rest):
        return None  # "open YouTube" alone: as before
    rest = re.sub(rf"\b(?:{_NAME})\b", " ", rest, flags=re.I) if apps else rest
    if any(w not in _KNOWN for w in re.findall(r"[a-z0-9']+", rest.lower())):
        return None
    return SiteTab(site, next(iter(apps), ""), _NEW.search(said) is None and (_TAB.search(rest) is not None or not _FRESH.search(said)))
