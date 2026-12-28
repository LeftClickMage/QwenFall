""" "Open Gemini in this window", "pull up gemini.google.com here": a website, as a new tab of the window in front.

22 December 2026: the file commands took "this window" for one of Finder's, with Safari in front, and three such
requests ended with "Finder shows no folder".

  site_here(text)      the site's address; None when it is about something else
  without_here(text)   the request without "in this window", for the other rules

"In this tab" (its page would be gone), a new or a private window, and two sites at once are not meant here.
"""

import re

from .closing import _WISH as _WOULD_BE
from .websites import _SITES, known_site, website

_OF_IT = r"(?:(?:same|very|current|currently|open|opened|active|existing|exact|front|frontmost|focused|particular|specific|safari|chrome|google chrome|helium|firefox|arc|brave|edge|orion|zen|web|internet|browser) )*"
_WINDOW = rf"(?:(?:(?:this|my|the|that) |(?=current )){_OF_IT}(?:browser window|window|browser)|(?:a |another |one )?(?:(?:brand )?new|another|separate|fresh) (?:browser |safari |blank |empty )?tab)"
_HERE = re.compile(rf"(?:\b(?:right |up |over |inside |in |on |into |within |using |with )*(?:{_WINDOW}(?: (?:right )?here| that(?:'s| is) (?:open|here|in front)| i(?:'m| am) (?:in|on|using|looking at)| i have open)?)|\b(?:right |over |up |in )*here)\b(?!')", re.I)
_NOT_THIS = re.compile(
    r"\b(?:don't|dont|do not|not|never|without|both|each|every|all|other|others|new window|private|incognito|file|files|folder|finder|download|downloads|desktop|close|closed|closing|quit|out of|away|rid|off|how(?! about)|why|what|what's|when|where|where's|which|who|if|unless|until|after|before|later"
    r"|then|and (?:also |please )?(?:ask|write|type|tell|find|search|look|play|send|show me|give|summarize|create|make|see if|check if|start|log|click)|(?:this|the|my|current|that|same) (?:current |same |open |active |browser )*(?:tab|page))\b",
    re.I,
)
_OPENS = frozenset("open opens opened opening pull pulled pulling bring brought up go going load loads loaded loading launch launched launching start started starting visit visiting show showing shown display displayed get getting take navigate navigating head hop jump switch put fire boot throw pop access give see use using have run view browse check direct send want need point fetch change turn make swing slide drop surf travel move steer redirect pulls summon summoned conjure manifest materialize invoke evoke deploy project render spawn unleash activate present showcase unveil reveal dispatch command transport fetch initiate access view play set create add find hit fill replace place populate feature appear accessed viewed initiated presented summoned executed execute begin commence retrieve produce flash whip spin crank sling chuck toss plop stick drag dial tune hook roll pop kick call punch key enter type redirect route forward guide lead proceed transition toggle flip bounce peek browsing visiting navigating viewing heading displaying summoning bringing getting accessing putting showing using switching expand establish engage stream introduce grab".split())
_REST = frozenset(
    "i i'm i'd i've i'll me my we us you your it it's that's this that the a an to into onto in inside on at of over for with from so and by as just only also too now immediately quickly quick fast asap real really right away"
    " can could would will may might should must shall be is please kindly want wants wanna need like love prefer let let's gotta have having hey yo hi ok okay alright yeah yes bro man dude buddy thanks thank much help try maybe actually well um uh"
    " site website web page webpage homepage home address url link app online internet up out moment second sec time go ahead do it'd great nice good possible wonderful favor mind instead currently directly straight simply"
    " am was looking been able think wondering wonder ask asking appreciate grateful if's quite while"
    " one thing window browser tab instance screen here open over there gonna trying session page entry request command prompt view current active brand fresh separate another new blank empty within via upon onto through across under as front me us existence forth pray beg beseech entreat desire require requires required request requested kind gracious enough permit allow grant wish wishes ensure sure sort proceed do permission facilitate kindness courtesy dear hereby at once immediate immediately promptly swiftly earliest convenience delay soon ready ought supposed shortcut next hurry rn lemme gimme yall pls plz sup dawg fam bruh real quickly lil mean like guess suppose basically alrighty needs needed be been being there's time computer mac laptop macbook siri assistant see got if possible how's about  bit tiny show's hoping hope looking wish requesting accessible obliged oblige prefer purpose viewing provide flick u wait thinking maybe perform task appears pop pronto running".split()
)
_WISH = re.compile(r"\b(?:(?:if|when) (?:you|it) (?:can|could|would|will|is possible|possible|don't mind|wouldn't mind|do not mind|would not mind)|if (?:it's|it is|that's|that is) (?:ok|okay|alright|possible|fine)|if possible|would you mind|do you mind|i (?:was |am |'m )?(?:just )?wonder(?:ing)? if)\b", re.I)
_WHY = re.compile(
    r"[\s,]+(?:because|since|cause|cuz|as (?:i|it|we|my)\b|for (?:my|a|some|the)\b(?! moment| sec| minute| second)|so (?:that )?(?:i|we) (?:can|could|may|might)\b|to (?:watch|check|read|relax|see|listen|browse|catch|help|get|start|look at|study|work|kill|pass|stay|keep|save|take)\b"
    r"|(?:i|we) (?:need|want|have|gotta|wanna|would like) to\b)[^,;.]*$",
    re.I,
)
_WHY_FIRST = re.compile(r"^(?:(?:so|well|okay|hey)[\s,]+)?(?:because|since|as|now that|i|i'm|i've|i'd|my|it's|it is|to|for|we|we're|time)\b[^,;.]*(?:[,;.]+\s*(?:so\s+)?|\s+so\s+)(?=\S)", re.I)
# A reason that is a task of its own: "to find a video about cats", "so I can ask it for an essay"
_MORE = re.compile(r"\b(?:ask(?!ing you)|write|find|search|look (?:up|for)|play|send|type|tell|solve|answer|reply|respond|email|message|post|buy|order|make|create|summarize|translate|latest|newest|called|named|by|click|log ?in|sign|and)\b", re.I)
_TELLS = re.compile(r"\b(?:is|are|was|it's|that's|'s|have|has|had|got|i've)\b.*\b(?:already|open|opened|up|running|loaded|here)\b(?!.*\b(?:please|can|could|would|so)\b)", re.I)
_DOT = re.compile(r"(?<=\w)\s+dot\s+(?=(?:\w+\s+dot\s+)?(?:com|org|net|edu|gov|io|tv|ai|dev|app|co)\b)", re.I)
_ASKS = re.compile(r"(?:is|are|was|does|did|has|have i|should)\b", re.I)
_NAMES = sorted(_SITES, key=len, reverse=True)
_NAMED = re.compile(r"(?<![\w.])(?:" + "|".join(map(re.escape, _NAMES)) + r")(?:'s)?(?![\w.+])", re.I)
_WRITTEN = re.compile(r"(?<![\w./@])(?:https?://)?(?:www\.)?[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:com|org|net|edu|gov|io|tv|ai|dev|app|co|me|us|uk|ca)(?:/[^\s,;]*)?(?![\w@])", re.I)


def _plain(text: str) -> str:
    said = " ".join(text.replace("’", "'").split()).strip(" .!?,")
    return _DOT.sub(".", re.sub(r"\b(?:u+m+|u+h+|er+m*)\b,?\s*", "", said, flags=re.I))


def _without_why(said: str) -> str | None:
    """ "Open YouTube in this window because I am bored" -> "Open YouTube in this window"; None when the reason asks for more."""
    for rx in (_WHY, _WHY_FIRST):
        if (m := rx.search(said)) and _HERE.search(left := said[: m.start()] + said[m.end() :]) and (_NAMED.search(left) or _WRITTEN.search(left)):
            if _MORE.search(m[0]):
                return None
            said = left
    return said


def without_here(text: str) -> str | None:
    """ "Search Google for cats in this window" -> "Search Google for cats"; None when it says no such thing."""
    said = _plain(text)
    if len(said) > 300 or _NOT_THIS.search(_WISH.sub(" ", said)) or not _HERE.search(said):
        return None
    bare = " ".join(_HERE.sub(" ", said, count=1).split()).strip(" ,.")
    return bare if bare and not re.search(r"\b(?:window|tab)\b", bare, re.I) else None


def site_here(text: str) -> str | None:
    """The address of the one site that is to be opened in the window in front. Every other word has to belong to it."""
    said = _without_why(_WOULD_BE.sub(" ", _WISH.sub(" ", _plain(text))))
    if said is None or len(said) > 200 or re.match(r"(?:please )?(?:type|enter)\b(?!.*\.\w)", said, re.I) or _TELLS.search(said) or not _HERE.search(said) or _NOT_THIS.search(said) or _ASKS.match(said):
        return None
    rest = _HERE.sub(" ", said)
    if found := _WRITTEN.findall(rest):
        rest = _WRITTEN.sub(" ", rest)
        if named := _NAMED.findall(rest):  # "open Gemini, gemini.google.com"
            if any(plain not in found[0].lower() for plain in (n.lower().split()[-1] for n in named)):
                return None
            rest = _NAMED.sub(" ", rest)
    else:
        found = _NAMED.findall(rest)
        rest = _NAMED.sub(" ", rest)
    if len({f.lower() for f in found}) != 1:
        return None
    words = re.findall(r"[a-z0-9']+", rest.lower())
    if any(w not in _OPENS and w not in _REST for w in words):
        return None
    name = re.sub(r"'s$", "", found[0])
    return website(name) if known_site(name) or "." in name else None


def known_name(text: str) -> bool:
    """Whether the site is only named ("Gemini", which may be a folder in Finder), not written as an address."""
    return not _WRITTEN.search(_plain(text))
