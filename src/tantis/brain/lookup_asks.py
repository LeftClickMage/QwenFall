"""Which requests are answered by a Hidden Lookup (brain/lookup.py), and which stay as they were.

The owner, 28 December, afternoon: "look up X" is to be seen, a website, a picture or the video on the screen (`asked`), and
goes the way it went before there was a Hidden Lookup. That runs by itself where the model here does not know, and otherwise
only when it is named: "use look up to find X" (`uses`). "How do I make a fire" is answered by the model on this Mac; what that model does not know (software, for one) is looked up, "it stops itself before it's wrong"; what changes
with the day ("whats the weather today", "who's the upcoming mayor of michigan") is always looked up. What is on the screen,
the user's own things and tasks keep their old path, and so do searches that are to be seen ("on YouTube", "open a tab").

Four answers: `uses` (Hidden Lookup by its name), `asked` (to be looked up on the screen), `current` (only the web knows it today), `may_ask_model` (a question of
knowledge: the model is asked whether it is sure, unless `unfamiliar` already says that it is not).
"""

from __future__ import annotations

import asyncio
import re

from ..own_name import OWN_NAME
from ..providers.base import Message

_LEAD = re.compile(
    rf"^(?:\W+|(?:hey|hi|yo|ok|okay|so|um+|uh+|oh|well|alright|actually|and|also|now|then|please|pls|plz|quickly|real quick|{OWN_NAME}|buddy)\b[\s,]*"
    r"|would you (?:mind|be able to)\s+"
    r"|(?:can|could|would|will) (?:you|u)[\s,]+(?:please\s+|maybe\s+|quickly\s+|real quick\s+|go ahead and\s+|go\s+|possibly\s+|kindly\s+)*"
    r"|(?:i (?:want|need|would like|'?d like)|i'm gonna need|i need|help me)\s+(?:you\s+)?(?:to\s+)?"
    r"|(?:go ahead and|go and|let'?s|quickly|just|maybe)\s+)+",
    re.I,
)
_TAIL = re.compile(rf"(?:[\s,]+(?:please|pls|plz|for me|real quick|quickly|thanks|thank you|{OWN_NAME}|buddy|man|bro|dude))+[\s.?!]*$|[\s.?!]+$", re.I)


# As speech recognition writes them: "um, can you like look up", "uh, what's, like, the score".
_FILLERS = re.compile(r"\b(?:um+|uh+|er+m*)\b[,.]?|(?:(?<=,)|^)\s*(?:like|you know|wait|so)\s*,|(?<=\byou )like (?=look|search|find|do|check|tell)", re.I)


def _said(text: str) -> str:
    """The request without its greeting, "can you" and "for me"."""
    text = " ".join(text.replace("’", "'").split())
    text = _FILLERS.sub(" ", text)
    return _TAIL.sub("", _LEAD.sub("", " ".join(text.split()))).strip()


# The user says to look it up. The words after it are what is wanted.
_VERBS = (
    r"(?:look(?:(?:ing)?\s+|-)?up(?:\s+online)?"
    r"|look\s+(?:online|on\s+the\s+(?:web|internet))\s+(?:for|to\s+(?:see|find\s+out)|and\s+(?:see|find\s+out|tell\s+me)|about)?"
    r"|search(?:ing)?\s+up|web\s+search(?:\s+for)?"
    r"|search\s+(?:(?:the\s+(?:web|internet))|online|on\s+the\s+(?:web|internet))\s+(?:for|about|to\s+(?:see|find\s+out))"
    r"|(?:do|run)\s+a\s+(?:quick\s+)?(?:web\s+|online\s+|internet\s+)?search\s+(?:on|for|about)"
    r"|(?:check|find\s+out|see|find)\s+online(?:\s+(?:for|about))?"
    r"|find\s+me\s+(?:some\s+)?(?:info|information)\s+(?:on|about)"
    r"|look\s+(?:it|this)\s+up(?:\s+online)?(?:\s+(?:to|and)\s+see)?(?=[\s,:]+(?:how|what|who|when|where|why|which|whether|if)\b))"
)
_LOOKS_UP = re.compile(rf"^{_VERBS}(?:\s+(?:for\s+me|quickly|real quick))?[\s,:]+(?P<what>.+)$", re.I)
_SPLIT = re.compile(r"^look(?:ing)?\s+(?!(?:at|into|to|through|over|in|on|around|back|down|out|under)\b)(?P<what>.{2,160}?)\s+up(?:\s+(?:online|on\s+(?:the\s+(?:web|internet)|google)|for\s+me))*$", re.I)
_AT_END = re.compile(
    r"^(?P<what>.{4,}?)[\s,.?!;-]+(?:(?:can|could)\s+you\s+)?(?:please\s+)?(?:look\s+(?:it|that|this)\s+up|look\s+up\s+(?:online|the\s+answer)|google\s+(?:it|that)|search\s+(?:it|that)\s+up"
    r"|(?:check|search|find\s+out)\s+(?:it\s+)?online|look\s+online)(?:\s+(?:online|for\s+me|please))*$",
    re.I,
)
_ONLINE = re.compile(r"^(?P<what>(?:how|what|who|when|where|why|which|is|are|does|do|can|did|will)\b.{4,}?)\s+(?:online|on\s+the\s+(?:web|internet))$|^(?:tell me|check)\s+(?P<too>.{4,}?)\s+(?:online|on\s+the\s+(?:web|internet))$", re.I)
# "Look it up", "google that": what was asked before.
AGAIN = re.compile(r"^(?:no[\s,]+)?(?:look\s+(?:it|that|this|them)\s+up|look\s+up\s+(?:it|that|the\s+answer|online)|search\s+(?:it|that)\s+up|check\s+(?:it\s+|that\s+)?online|look\s+online|google\s+(?:it|that))(?:\s+(?:online|then|instead|to\s+(?:make\s+sure|be\s+sure|check)|and\s+(?:check|see)))*$", re.I)

# Something to look through or to watch, a page that is wanted as a page, or a list of the user's own.
# To be compared on a page: "search the web for cheap car rentals" opens it, as before; "look up cheap flights" was said to be looked up.
_SHOPPING = re.compile(r"\b(?:cheap(?:er|est)?|deals? (?:on|for)|rentals?|for sale|second-?hand|discount(?:ed|s)?|coupons?)\b|\b(?:flights?|hotels?|tickets?|airbnbs?) (?:to|in|for|from|near)\b", re.I)
_FOR_THE_BROWSER = re.compile(
    r"\b(?:videos?|documentar(?:y|ies)|songs?|music video|playlist|trailer|jobs?|internships?|job (?:posts?|postings?|openings?|roles?)|postings?|(?:analyst|engineering?|developer) roles?)\b"
    r"|^(?:an?|the) (?:web ?page|page|site|website)\b|\b(?:grocery|shopping|to-?do|packing) list\b|\bsimplify\b.{0,20}\b(?:today|now)\b",
    re.I,
)
# It is to be seen, done on a site, or used: a task for the browser or the screen, as before.
_VISIBLE = re.compile(
    r"\b(?:(?:on|in|at|from|using|with|through|via)\s+(?:the\s+|my\s+|a\s+new\s+|a\s+)?(?:youtube|you tube|amazon|ebay|walmart|etsy|reddit|imdb|wikipedia|netflix|spotify|github|twitter|tiktok|instagram|pinterest|linkedin|yelp|maps|google maps|zen|safari|chrome|firefox|helium|browser|tab|window|finder|spotlight|app store|settings|notes|messages|mail|calendar|slack|discord|my \w+)\b"
    r"|google maps)\b"
    r"|\b(?:new tab|open (?:a|the|up|it|that|them)\b|pull (?:it |that )?up|show me (?:pictures|images|photos|videos)|(?:pictures?|images?|photos?|videos?) of)\b"
    r"|^(?:images?|pictures?|photos?|videos?)\b"
    r"|\b(?:and|then)\s+(?:then\s+)?(?:(?:like|um+|uh+)[\s,]+)?(?:list them|click|play|open|add|send|type|put|save|write|copy|paste|download|buy|order|book|apply|make|create|email|text|message|reply|post|share|watch|scroll|go|draw|bookmark|print|insert|fill)\b",
    re.I,
)
# The user's own, or what is in front of them.
_OWN = re.compile(
    r"\b(?:my|mine|our|ours)\b|\b(?:this|these|that)\s+(?:page|tab|window|screen|file|folder|document|doc|note|email|e-?mail|message|video|picture|photo|image|site|website|article|company|topic|stuff|thing|subject|code|error|problem|question|word|sentence|paragraph|button|menu|one|app|assignment|chart|graph|table|list|spreadsheet|slide)\b"
    r"|\b(?:about|on|of) this\b|\b(?:question|problem|exercise|number) \d+\b|\b(?:option|answer|choice) [a-e]\b(?!\s+\w{3,}ing)|\bon\s+(?:the\s+|my\s+)?(?:screen|monitor)\b|\b(?:displayed|currently open)\b|\b(?:here|selected|highlighted|clipboard)\b|^(?:what|who)(?:'s| is| are)?\s+(?:this|that|these)\b|\bwhat does (?:it|this|that) say\b"
    r"|\b(?:sent|texted|told|messaged|emailed) me\b|\bhow (?:much|many) .{1,40}\b(?:do|does) (?:i|we)\b.{0,30}\b(?:have|left)\b|\b(?:grocery|shopping|to-?do) list\b|\bthe (?:note|e-?mail|message) (?:about|from)\b|\b(?:last|latest|new|unread) (?:message|text|e-?mail)s?\b|\bdid (?-i:[A-Z])\w+ (?:say|send|text|write|reply)\b|\bi (?!need\b|feed\b|shed\b)[a-z]{2,}ed\b|\b(?:did|have|am|was)\s+i\b|\bi (?:have|had|was|am|did|wrote|saved|sent|got|need to do|left|put)\b|\bfor me to\b",
    re.I,
)
# "How do I change my wallpaper": about how it is done, though it says "my".
_HOW_DONE = re.compile(r"^(?:how (?:do|can|would|should) (?:i|you|we)|how to|where (?:do|can) (?:i|you)|what(?:'s| is) the (?:shortcut|keyboard shortcut|best way) to)\b", re.I)
_ORDER = re.compile(
    r"^(?:open|close|quit|launch|start|stop|click|press|type|enter|send|reply|respond|play|pause|resume|skip|scroll|switch|go|turn|set|mute|unmute|move|drag|delete|remove|rename|save|copy|paste|cut|undo|redo|draw|highlight|select|fill|apply|submit|download|install|add|put|make|create|write|draft|compose|message|text|email|call|remind|schedule|book|order|buy|zoom|minimi[sz]e|maximi[sz]e|hide|restart|shut|sleep|lock|log|sign|read|solve|answer|finish|do|edit|fix|change|take|show me|point|circle|keep|organi[sz]e|sort|like|subscribe|refresh|reload|bookmark|print|share|attach|upload|join|leave|record|screenshot|translate|rewrite|summari[sz]e|proofread|calculate|convert|research|generate|give me (?:a|an)\b)\b",
    re.I,
)
# Work that has its own way: documents, homework, lists (report_asks, research_asks, writing, exam).
# "Is there a new driver for my graphics card": about what the maker put out, though it says "my".
_NEW_FOR = re.compile(r"\b(?:new|fresh|latest) (?:update|patch|build|firmware|driver|version) (?:for|of) my\b", re.I)
_HAS_A_WAY = re.compile(
    r"\b(?:report|research paper|essay|homework|assignment|summary|summari[sz]e|poem|story|paper on|document|outline|quiz|exam|spreadsheet|presentation|slides?|list of (?:all|every))\b"
    r"|\b(?:research|websites?|sources|articles|google docs?|word docs?|(?:new|a) docs?|(?:few|several|multiple|different|couple of) (?:\w+ )?sites)\b",
    re.I,
)


# Told to look it up, "why my dishwasher is loud" is a question for the web; "my flight status" and "this page" are not.
_MINE = re.compile(
    r"\b(?:my|our) (?:\w+ )?(?:flight|order|package|delivery|payment|account|grades?|balance|e-?mails?|mail|messages?|texts?|calendar|schedule|files?|folders?|notes?|screen|inbox|passwords?|address|photos?|documents?|class(?:es)?|assignments?|homework|bank|bill|appointment|meetings?|reservation|booking|downloads?)\b"
    r"|\b(?:this|these|that) (?:page|tab|window|screen|file|folder|document|doc|note|email|e-?mail|message|picture|photo|image|site|website|article|code|error|problem|question|word|sentence|paragraph|button|menu|app|assignment|chart|graph|table|list|spreadsheet|slide|software|program|application|tool|phone|company|topic|stuff|thing|subject|one)\b"
    r"|\bon (?:the |my )?(?:screen|monitor)\b|\b(?:here|selected|highlighted|clipboard)\b|\b(?:did|have|am|was) i\b",
    re.I,
)


# "Look up how this works", "look up the meaning of this": it is on the screen.
_POINTS_AT = re.compile(r"\b(?:this|these)\W*$|\b(?:this|these) (?:works?|means?|is|does)\b|\b(?:front|back|garage) door\b", re.I)


def asked(text: str) -> str:
    """What the user said to look up, as they said it; "" when they did not say so, or it is a task for the screen."""
    said = _said(text)
    if not said or len(said) > 300:
        return ""
    what = ""
    for rx in (_LOOKS_UP, _SPLIT, _AT_END, _ONLINE):
        if m := rx.match(said):
            what = next(g for g in m.groups() if g is not None).strip(" ,.?!:;\"")
            break
    if not what or re.fullmatch(r"(?:it|that|this|them|those|these|online|the answer|at .{1,20}|to .{1,20})", what, re.I):
        return ""
    if _VISIBLE.search(said) or _HAS_A_WAY.search(said) and not _HOW_DONE.match(what) or _FOR_THE_BROWSER.search(what) or re.match(r"(?:my|this|these)\b", what, re.I):
        return ""
    if (_MINE.search(what) or _POINTS_AT.search(what)) and not _HOW_DONE.match(what):
        return ""
    if re.match(r"(?:web\s+)?search", said, re.I) and _SHOPPING.search(what) and not _QUESTION.match(what):
        return ""
    if re.search(r"\bthe (?:\w+ )?(?:note|password)\b", what, re.I) or re.match(r"(?:find|check|see)\b", said, re.I) and _IN_FRONT.search(what):
        return ""  # "look up the password note", "find out how many likes are displayed"
    return text.strip()


# "Use look up to find ...", "using lookup, who ...", "do a hidden lookup on ...". Not Excel's function.
_ITS_NAME = r"(?:(?:the|your|a|an|that)\s+)?(?:(?:hidden|private|secret|quick)\s+){0,2}look[\s-]?ups?(?:\s+(?:tool|feature|mode|thing|function(?=\s+to\b)))?(?!\s+(?:function|table|formula|field|value|column|array)s?\b)"
_BY_NAME = re.compile(
    rf"^(?:(?:use|using|with|via|through|run|try|activate|turn\s+on|start)\s+{_ITS_NAME}(?:\s+(?:on\s+(?:google|the\s+(?:web|internet))|online))?|(?:do|run|make)\s+(?:a|an|the|some)\s+(?:(?:hidden|private|secret|quick)\s+)*look[\s-]?up|(?:the\s+)?hidden\s+look[\s-]?up)"
    r"(?P<rest>[\s,:.-]+(?:(?:and|to|for|on|about|of|then|please)[\s,]+)*"
    r"(?:(?:find(?:\s+out)?|look\s+(?:up|for|into)|search(?:\s+(?:up|for))?|get|check|see|tell|learn|figure\s+out|answer|research)\s+(?:me\s+)?(?:for\s+|out\s+|about\s+)?)?(?P<what>\S.*))?$",
    re.I,
)
_NAMED_LAST = re.compile(rf"^(?:(?:find(?:\s+out)?|look\s+(?:up|for|into)|search(?:\s+(?:up|for))?|get|check|see|tell\s+me)\s+(?:me\s+)?(?:for\s+)?)?(?P<what>.{{3,}}?)[\s,.?!-]+(?:(?:and|please|but)\s+)?(?:use|using|with|via|through)\s+{_ITS_NAME}(?:\s+(?:for\s+(?:that|this|it)|to\s+(?:find|check)(?:\s+(?:it|out|that))?))?$", re.I)
_SHEET = re.compile(r"\b(?:excel|google sheets|spreadsheet|[vxh]look\s?up|cells?|formula)\b", re.I)


def uses(text: str) -> str | None:
    """What Hidden Lookup is told by its name to find; "" for the question before ("use look up"), None when it is not named."""
    said = _said(text)
    if not said or len(said) > 300 or _SHEET.search(said):
        return None
    if _VISIBLE.search(said) or _MINE.search(said) and not _HOW_DONE.search(said):
        return None  # "... and put it in my notes": work on the screen
    if m := _BY_NAME.match(said):
        what = (m["what"] or "").strip(" ,.?!:;\"")
        return "" if re.fullmatch(r"(?:(?:it|that|this|them|out|the answer|for|please|instead|again|now)\s*)*", what, re.I) else what
    if (m := _NAMED_LAST.match(said)) and not _ORDER.match(said):
        what = m["what"].strip(" ,.?!:;\"")
        return "" if re.fullmatch(r"(?:it|that|this|them|the answer|(?:look|search) (?:it|that) up)", what, re.I) else what
    return None


# More than the search is wanted, or it cannot be read without what was said before: the planner's.
_AND_MORE = re.compile(r"\b(?:and|then|but)\s+(?:then\s+|also\s+|please\s+)*(?:tell|give|show|explain|let me|see|read|answer|summari[sz]e|say|list|compare|find|get|check|look|search|pick|choose|use|solve|figure|help|bring|pull|start|close|draft|turn|remind)\b|\b(?:tell|give|let) me\b|[.;?!]\s+\w", re.I)
_BEFORE = re.compile(r"\b(?:he|she|him|his|her|hers|they|them|their)\b|\b(?:that|those|these|this)$|\bit\b(?!\s+(?:takes?|means?|costs?|is to|rains?|snows?))", re.I)
# "Look up the", "look up the weather in": a breath in the middle of a spoken request.
_UNFINISHED = re.compile(
    r"(?:^|\s)(?:an?|the|and|or|my|some|what|who|where|when|how|why)$"
    r"|^(?!.*\b(?:what|who|whom|whose|which|where|when|how|why|if|whether)\b.*\s\S+\s+\S+$)(?:.*\s)?(?:of|to|for|with|from|by|about|in|on|is|are|do|does)$",  # "how tall the tower is", "where koalas come from" end so
    re.I,
)
_PICTURES = re.compile(
    r"^(?:(?:a|an|the|some|any|a few|me|good|nice|cool|cute|real|hd)\s+)*(?:pictures?|pics?|images?|photos?|photographs?)\s+(?:of|for|from|with|showing)\s+(?P<of>.+)$"
    r"|^(?:(?:a|an|some|any)\s+)?(?P<kind>.+?)\s+(?:pictures?|pics?|images?|photos?|photographs?)$",
    re.I,
)
_LOOKED_UP = re.compile(r"^(?:look(?:(?:ing)?\s+|-)?up|search(?:ing)?\s+up)(?:\s+(?:online|for\s+me|quickly|real\s+quick|on\s+google(?:\s+images)?))?[\s,:]+(?P<what>.+?)(?:\s+(?:online|on\s+(?:the\s+(?:web|internet)|google(?:\s+images)?)))?$", re.I)


# "Find me pictures of lighthouses in my browser": where it is wanted, and no word of the search (29 December: the model went
# for them by itself, 16 s, and opened a page of wallpapers).
_IN_BROWSER = re.compile(r"[\s,]+(?:(?:in|on|with|using|inside)\s+(?:my|the|a|this)\s+(?:(?:web|default|normal|own|regular|actual|internet)\s+)*browser|(?:in|on)\s+a(?:nother|\s+(?:new|separate|different))\s+tab)(?=[\s.!?]*$)", re.I)


def shown(text: str) -> tuple[str, str] | None:
    """("pictures" or "web", the words) of a "look up ..." that is one search, to be put on the screen without a model."""
    said = _IN_BROWSER.sub("", _said(text)).rstrip(" .?!")
    if len(said) > 200:
        return None
    m = _LOOKED_UP.match(said)
    if m and (p := _PICTURES.match(m["what"])):
        what = (p["of"] or p["kind"]).strip(" ,\"")
        if _AND_MORE.search(what) or _MINE.search(what) or _BEFORE.search(what) or _UNFINISHED.search(what) or re.match(r"my\b", what, re.I) or re.search(r"\b(?:and|then)\s+(?:save|send|download|put|open|copy|print|set|use|add|paste|make)\b", what, re.I):
            return None
        return "pictures", re.sub(r"^(?:an?|the)\s+(?=\S)", "", what, flags=re.I)
    if not asked(said):
        return None
    what = next(next(g for g in m.groups() if g is not None) for rx in (_LOOKS_UP, _SPLIT, _AT_END, _ONLINE) if (m := rx.match(said))).strip(" ,.?!:;\"")
    if m := _LOOKED_UP.match(said):
        what = m["what"].strip(" ,.?!:;\"")
    what = re.sub(r"^(?:that|those|these|this)[\s,]+(?=\S+\s+\S)", "", what, flags=re.I)  # "that new Zelda game"
    what = re.sub(r"^(?:some|any|a bit of|a little)\s+(?:info(?:rmation)?|stuff|details|facts)\s+(?:on|about)[\s,]+", "", what, flags=re.I)
    what = re.sub(r"\b(about|on|for|of|in|to|the|a),\s+", r"\1 ", what)  # where "um" was
    if re.search(r"\b[A-Z](?:-[A-Z]){2,}\b", what) or re.search(r"\bfrom (?:a few|several|various|multiple|different)\b|\bon various\b", what, re.I):
        return None  # a name that is spelled (spelled.py), or research on several pages
    return None if _AND_MORE.search(what) or _BEFORE.search(what) or _UNFINISHED.search(what) else ("web", what)


# "Find me an ARRI microfiber cloth": the same as looking it up. 28 December, 23:11: no rule read it, and the small model opened
# Google's front page, typed beside its box and said "found".
_FINDS = re.compile(
    r"^(?:(?:can|could)\s+you[\s,]+|like[\s,]+|(?:try|go|help|assist)\s+(?:and\s+|to\s+|me\s+(?:in\s+|to\s+)?)?|(?:(?:would|is)\s+it\s+)?(?:be\s+)?(?:possible|able)\s+(?:for\s+you\s+)?to\s+|mind\s+|(?:let'?s\s+see|let\s+me)[\s,]+|be\s+so\s+kind\s+as\s+to\s+|see\s+(?:if|whether)\s+(?:you|we)\s+can\s+|(?:i'm|i\s+am|we're)\s+(?=looking|searching|shopping|hunting))*"
    r"(?:(?:find(?:ing)?|locat(?:e|ing)|track(?:ing)?\s+down|hunt(?:ing)?\s+down|dig(?:ging)?\s+up|scout\s+out)(?P<me>\s+(?:me|us))?"
    r"|(?P<gets>(?:get|grab|fetch|show)\s+(?:me|us)|(?:get|grab|fetch|retrieve|source|pull\s+up|pick\s+out)(?=\s+(?:an?|some|the)\s))"
    r"|(?P<looks>(?:search|look|shop|hunt|brows|scout|scour|check|seek)(?:e|ing)?(?:\s+(?:around|online|the\s+(?:web|internet)))?\s+(?:for|out)|(?:do|run)\s+a\s+(?:quick\s+)?search\s+for|(?:check|see)\s+(?:if|whether)\s+there(?:'s|\s+is|\s+are))(?:\s+(?:me|us)(?=\s+an?\b))?)"
    r"[\s,:]+(?P<what>.+?)(?P<online>[\s,]+(?:online|on\s+(?:the\s+(?:web|internet)|google)|from\s+the\s+(?:web|internet)))?$",
    re.I,
)
# "I need a rain jacket, can you find one?"
_THEN_FIND = re.compile(
    r"^(?:(?:i|we)\s+(?:need|want)\s+|(?:i'm|i\s+am)\s+looking\s+for\s+)?(?P<what>(?:an?|some)\s+.+?)[\s,.;?!]+(?:(?:can|could|would|will)\s+you[\s,]+)?(?:please\s+)?(?:find|get|look\s+for|search\s+for|track\s+down)\s+(?:me\s+)?(?:one|it|some|any|them)$", re.I
)
_WHERE_SOLD = re.compile(r"^where\s+(?:(?:i|we|you)\s+(?:can|could)|to)\s+(?:buy|get|find|order|purchase)\s+(?=\S)", re.I)
# Without "a" or "some": several of a kind ("used Dune copies"), or words that only a shop, a map or the web answers.
_OF_A_KIND = re.compile(r"\b(?P<sure>tickets?|for\s+sale|second[\s-]?hand|used|pre-?owned|deals?|prices?|shops?|stores?|near(?:by)?|recipes?|adapters?|manuals?|listings?|availability|stock)\b|\b\w{3,}s\s+(?:located\s+)?(?:in|near|around)\s+(?!the\b|my\b)\w|^(?![A-Z][a-z]+$)(?:[\w'-]+\s+){1,7}\w{2,}[^s'\W]s$", re.I)
_THE_ONLY_ONE = re.compile(r"^the\s+(?:(?:nearest|closest)\s+\S|(?:[\w-]+\s+){0,4}(?:(?:user|owner'?s|instruction|service|repair)\s+)(?:manual|guide)\b)", re.I)
_THEN_MORE = re.compile(r"\b(?:and|then)\b[\s,]+(?:then[\s,]+)?(?:e-?mail|text|send|compare|summari[sz]e|write|tell|put|save|add|open|read|construct|build|make|create|share|print|copy|message|forward|check|list|pick|choose|show|give|buy|order|play|download)\b|\band\s+then\b", re.I)
_ONE_OF_THEM = re.compile(r"^(?:an?|some|any|one|a\s+(?:few|couple)(?:\s+of)?|a\s+pair\s+of)\s+\S", re.I)
# On this Mac, on the page, in the app or in the video: looked for there, not on the web.
_NOT_ON_THE_WEB = re.compile(
    r"\b(?:files?|folders?|documents?|docs?|pdfs?|spreadsheets?|screen\s?shots?|e-?mails?|messages?|texts?|voicemails?|notes?|tabs?|windows?|buttons?|menus?|icons?|settings?|toolbars?|sidebars?|shortcuts?|downloads?|bookmarks?|passwords?"
    r"|contacts?|reminders?|events?|meetings?|appointments?|conversations?|threads?|assignments?|homework|sentences?|paragraphs?|words?|lines?|sections?|links?|typos?|mistakes?|errors?|bugs?|answers?|solutions?|equations?)$"
    r"|^(?:an?|some|any)\s+(?:(?:free|open|good|better|new|different|other|quick|easy)\s+)*(?:time|slot|spot|moment|part|scene|point|bit|way|reason|excuse|place\s+(?:for|to\s+put)|balance|video|clip|movie|film|show|song|playlist|podcast|channel|trailer|documentary)\b"
    r"|^(?:(?:an?|some|any|one)\s+)?(?:\w+\s+)?(?:files?|folders?|documents?|e-?mails?|messages?|notes?|comments?|tabs?|windows?|buttons?|settings?|screen\s?shots?)\s+(?:by|that|which|where|with|of|in|into|on|from|about|for|near|called|named|containing|mentioning|asking|saying|i|we)\b"
    r"|\b(?:new|private|incognito)\s+(?:[\w.]+\s+)?(?:windows?|tabs?)\b|\b(?:this|these|those)\b(?!\s+(?:week|weekend|month|year|summer|winter|spring|fall|season|evening|morning|afternoon)\b)"
    # Pages and videos have their own way: one of them is opened, not a list of results.
    r"|^(?:(?:an?|some|any)\s+)?(?:[\w-]+\s+){0,3}(?:articles?|blogs?|vlogs?|series|comments?|grades?|gigs?|openings?|hiring|posts?|(?:web\s?)?pages?|(?:web\s?)?sites?|sources?|studies|papers?|clips?|compilations?|gameplay|footage|segments?|recordings?|roles?|positions?|movies?|films?|songs?|music|shows?|episodes?|playlists?)\b(?!\s+(?:clamps?|clips?|holders?|towels?|cutters?|weights?))"
    r"|\blocal\s+(?:ai|model)$|^(?:the|an?)\s+links?\s+to\b|\bopportunities\b|\blike\s+(?:this|that|these|those|the\s+one|it)\b|\b(?:reddit|you\s?tube|tiktok|instagram|netflix|spotify|amazon|ebay|etsy|wikipedia|imdb)\b"
    r"|\b(?:in|on|from|inside|under)\s+(?:my|the|this|that|these|here)\s+(?:\w+\s+)?(?:mac|computer|laptop|desktop|downloads?|documents?|folder|drive|page|tab|window|screen|app|video|clip|movie|list|menu|toolbar|timeline|calendar|inbox|e-?mail|chat|document|code|text|article|chapter|book|pdf|file|notes?)\b"
    r"|\b(?:said|says|mentions?|talks?|explains?|shows?\s+up)\s+(?:that|how|where|about|in)\b",
    re.I,
)


# A picture of these is among the user's own, in Photos or in a folder.
_THEIRS = re.compile(r"\b(?:me|us|myself|ourselves|mom|mum|dad|grandma|grandpa|mother|father|sister|brother|wife|husband|son|daughter|kids?|cousin|aunt|uncle|friends?|family|taken|took|saved|downloaded|album|camera roll|library|from\s+(?:last|yesterday|today|the\s+(?:trip|party|wedding)))\b", re.I)


_PIC = r"(?:pictures?|pics?|images?|photos?|photographs?|photography|imagery)"
_SHOWS = (
    r"(?:(?:please\s+)?(?:show|display|find|get|grab|fetch|give|bring\s+up|pull\s+up|put\s+up|pop\s+up|present|retrieve|reveal|spot|scan\s+(?:(?:the\s+)?(?:web|internet)\s+)?for|search(?:\s+(?:up|(?:(?:the\s+)?(?:web|internet|online)\s+)?for))?|look\s+(?:up|for)|let\s+(?:me|us)\s+see|see|view|locate)(?:ing)?"
    r"|(?:i|we)(?:'d|\s+would)?\s+(?:want|wanna|need|like|love)\s+(?:to\s+)?(?:see|look\s+at|find)?|(?:can|could|may)\s+(?:i|we)\s+(?:please\s+)?(?:see|get|have|look\s+at)|i'm\s+looking\s+for)(?:\s+(?:me|us))?(?:\s+up)?"
)
_WHERE_SEEN = r"(?:[\s,]+(?:online|on\s+(?:the\s+|my\s+)?(?:web|internet|google|screen)|from\s+(?:the\s+)?(?:web|internet|online)|for\s+(?:me|us)|please|now|right\s+now|real\s+quick|quickly|would\s+you|okay|ok))*"
_NO_OWN = r"(?!(?:the|my|our|your|his|her|their|this|that|these|those|all|recent|new|latest|last|first|next|more|selected|hidden|deleted|favou?rite|profile|every|each|other|which|what|where)\b)"
_PICTURES_OF = re.compile(
    rf"^{_SHOWS}\s+(?:(?:an?|some|any|a\s+few|a\s+couple(?:\s+of)?|a\s+bunch\s+of|good|nice|cool|cute|real|hd|high[\s-]res(?:olution)?|beautiful|pretty|great|more|clear)\s+)*(?P<how>(?:{_NO_OWN}[\w-]+\s+){{0,2}}?)(?:{_PIC}|shots?|portraits?)\s+(?:of|showing|with)\s+(?P<of>.+?){_WHERE_SEEN}$"
    rf"|^{_SHOWS}\s+(?:(?:an?|some|any|a\s+few|a\s+couple(?:\s+of)?)\s+)?(?P<kind>{_NO_OWN}\S.*?)\s+{_PIC}{_WHERE_SEEN}$"
    rf"|^(?:{_SHOWS}\s+)?what\s+(?P<looks>(?!(?:it|this|that|these|those|he|she|they|i|we|you|my|our|your)\b)\S.*?)\s+look(?:s|ed)?\s+like(?P<when>\s+(?:at\s+(?:night|sunset|sunrise|dawn|dusk)|in\s+(?:the\s+)?(?:spring|summer|fall|autumn|winter|snow|rain|dark)|up\s+close|from\s+(?:above|space)))?{_WHERE_SEEN}$",
    re.I,
)


def _pictures_of(said: str) -> str:
    """What pictures are wanted of, from the web: "show me Saturn images", "what a red panda looks like"; "" for one's own, for
    those on the screen and when something is to be done with them."""
    if len(said) > 160 or not (m := _PICTURES_OF.match(said)) or m["looks"] and not re.match(_SHOWS, said, re.I):
        return ""
    of = re.sub(r"^(?:an?|some)\s+(?=\S{2})", "", (m["of"] or m["kind"] or m["looks"]).strip(" ,.?!:;\""))
    if (how := (m["how"] or "").strip()) and not re.fullmatch(r"(?:(?:an?|some|good|nice|clear)\s*)+", how, re.I):
        of = f"{of} {how}" if re.match(r"the\b", of, re.I) else f"{how} {of}"  # "a night photo of the Eiffel Tower"
    of += m["when"] or ""
    if re.search(r"\bhow\s+to\b|\b(?:instructions?|info(?:rmation)?|picture\s+in|(?:web\s?)?pages?|(?:web\s?)?sites?|articles?|videos?)\b|(?<![\w'])[a-z](?:[\s-]+[a-z]){2,}(?![\w'])", of, re.I):
        return ""  # Picture in Picture; a name that is spelled (spelled.py)
    if _THEIRS.search(of) or _MINE.search(said) or _POINTS_AT.search(of) or _PERSONAL.search(of) or _THEN_MORE.search(said) or _VISIBLE.search(of) or _AND_MORE.search(of) or _BEFORE.search(of) or _UNFINISHED.search(of):
        return ""
    if re.search(r"\b(?:i|we|you|it|this|that|these|those|here|my|our|your)\b|\b(?:in|on|from|inside)\s+(?:the\s+|my\s+)?(?:\w+\s+)?(?:photos|finder|folder|files?|desktop|downloads?|documents?|page|tab|window|app|chat|message|e-?mail|note|video|album|phone|mac|computer)\b", of, re.I):
        return ""
    return of


def finds(text: str, browsing: bool = True) -> tuple[str, str] | None:
    """What `shown` says of "find me X", "search for an X": one thing that is found on the web, and nothing to be done with it.
    `browsing`: a browser is in front. In another app "find a gradient" can mean a tool, so there the user has to say "me"."""
    from .choosing import asked as chooses

    said = re.sub(r"[\s,.]+(?:would|could|can)\s+you$", "", _said(text), flags=re.I)
    said = (where := _IN_BROWSER.search(said)) and said[: where.start()] or said
    if of := _pictures_of(said):
        return "pictures", of
    m = _FINDS.match(said)
    if (asks := _THEN_FIND.match(said)) and not (m and m["me"]):
        m = None
    if m is None and asks is None or len(said) > 200:
        return None
    online = bool(m and m["online"])
    what = (m or asks)["what"]
    if not (browsing or online or asks or m and (m["me"] or m["gets"]) or _PICTURES.match(what)):
        return None
    if sold := _WHERE_SOLD.match(what):
        what = what[sold.end() :]
    what = re.sub(r"[\s,]+(?:because|since\s+(?:i|my|we)|so\s+(?:that\s+)?(?:i|we)|(?:when|if)\s+you\s+(?:can|get|have)|(?:that\s+)?(?:you|i|we)\s+can\s+(?:find|get|buy|download|order))\b.*$", "", what, flags=re.I)
    what = re.sub(r"[\s,]+(?:available|somewhere|anywhere|right\s+now|out\s+there|today)$", "", what, flags=re.I).strip(" ,.?!:;\"")
    what = re.sub(r"^(an?|some|any),\s+", r"\1 ", what, flags=re.I)  # where "um" was
    what = thing = re.sub(r"\s+(?:to|for\s+me\s+to)\s+(?:download|buy|order|purchase|use)$", "", what, flags=re.I)
    if re.search(r"(?<![\w'])[a-z](?:[\s-]+[a-z]){2,}(?![\w'])", said, re.I) or re.search(r"\bones?$", what, re.I):
        return None  # a name that is spelled (spelled.py); "a blue one" needs what was said before
    if not (m and m["me"] or online or asks or sold or _ONE_OF_THEM.match(what) or _THE_ONLY_ONE.match(what) or not re.match(r"the\b", what, re.I) and (kind := _OF_A_KIND.search(what)) and (kind["sure"] or not (m and m["gets"]))):
        return None
    if _NOT_ON_THE_WEB.search(thing) and not online or not _THE_ONLY_ONE.match(thing) and re.match(r"(?:out|the|that|this|these|those|my|our|your|his|her|their|it|all|every|each|who|what|when|where|why|how|which|if|whether|to|for|in|on|at)\b", thing, re.I):
        return None
    if _THEIRS.search(thing) and re.search(rf"\b{_PIC}\b", thing, re.I) and not online:
        return None  # "a photo I took"
    seen = _PICTURES.match(thing) if not _THEIRS.search(thing) else None  # "an image of a seal": `_VISIBLE` keeps it from the Hidden Lookup, and here it is to be seen
    if chooses(text) is not None or _FOR_THE_BROWSER.search(thing) or _HAS_A_WAY.search(said) or _VISIBLE.search(seen["of"] or "" if seen else said) or _THEN_MORE.search(said):
        return None  # "a good budget X" compares pages, and jobs, videos and reports have their own way
    if _MINE.search(thing) or _POINTS_AT.search(thing) or _PERSONAL.search(thing):
        return None
    plain = re.sub(r"^an?\s+(?=\S{2})", "", thing)  # "a ARRI cloth"; "A Quiet Place" keeps its own
    return shown(f"look up {'where to buy ' + thing if sold else plain}")


# "Search for pictures of ...", "... on Bing", "... in my browser": a page of results is wanted (the owner's rule: "look up X"
# opens on the screen). Otherwise the photo comes into the bubble (brain/pictures.py).
_ON_A_PAGE = re.compile(
    r"^(?:(?:please|just|quickly)\s+)*(?:search|look|google|browse|open)\b"
    r"|\b(?:google|bing|duckduckgo|yahoo|brave\s+search|ecosia|startpage|kagi|browser|safari|chrome|zen|firefox|arc|tabs?|window|pinterest|instagram|flickr|unsplash|pexels|reddit|facebook|wikipedia|website|wallpapers?)\b",
    re.I,
)
_NUMBERS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "a couple of": 2, "a couple": 2}
_COUNTED = re.compile(r"\b(?P<n>two|three|four|five|six|seven|eight|nine|ten|a\s+dozen|a\s+couple(?:\s+of)?|\d{1,3})\s+(?=(?:(?:good|nice|different|more|cute|real)\s+)*(?:pictures|pics|images|photos|photographs|shots)\b)", re.I)
_PIC_WORD = re.compile(rf"\b(?:{_PIC}|videos?|clips?|shots?|lists?|examples?|steps|ways?|recipes?|info(?:rmation)?|facts?|links?|maps?|footage|calculators?|calendars?|manuals?|instructions?|news|near|nearby)\b", re.I)
_PLURAL = re.compile(r"\b(?:pictures|pics|images|photos|photographs|shots|portraits)\b", re.I)
# "What does a red panda look like?" Not of a day, a plan or a good resume, which are told and not shown.
_LOOKS_HOW = re.compile(
    r"^(?:(?:so|yo|hey|and|like)[\s,]+)*(?:what|how)\s+(?:does|do|did|would)\s+(?P<of>(?:an?\s+|the\s+(?=(?-i:[A-Z0-9]))|(?!(?:an?|the|it|its|this|that|these|those|he|she|they|i|we|you|my|our|your|his|her|their|everything|things?)\b))\S.{0,70}?)\s+look(?:\s+like)?(?P<when>\s+(?:at\s+(?:night|sunset|sunrise|dawn|dusk)|in\s+(?:the\s+)?(?:spring|summer|fall|autumn|winter|snow)|up\s+close|from\s+(?:above|space)|under\s?water))?(?:[\s,]+(?:please|exactly|for\s+real|in\s+real\s+life|irl|in\s+person|anyway|again|then))*$",
    re.I,
)
# "Tell me what coral reefs look like", "what's a red panda supposed to look like": the same question.
_ALSO_ASKED = [
    (re.compile(r"^(?:(?:please|just|so|like|yo|hey|uh|um)[\s,]+)*(?:(?:can|could|would|will)\s+you\s+)?(?:please\s+)?(?:tell\s+me|let\s+me\s+(?:know|see)|show\s+me|do\s+you\s+know|(?:i\s+)?(?:wonder|want\s+to\s+(?:know|see)|wanna\s+(?:know|see)|need\s+to\s+(?:know|see)|forgot|have\s+no\s+idea)|i'm\s+(?:curious|wondering)|any\s+idea|curious)\s+(?:what|how)\s+(?P<of>(?!to\b|the\s+(?-i:[a-z])).+?)\s+(?:(?:is|are|was|were)\s+(?:supposed|meant)\s+to\s+look|looks?|looked)(?P<rest>\s+like.*|(?:\s+(?:at|in|up|from|please|exactly)\b.*)?)$", re.I), r"what does \g<of> look like\g<rest>"),
    (re.compile(r"^(?:so\s+)?what(?:'s|\s+is|\s+are|\s+was|\s+were)\s+(?P<of>.+?)\s+(?:(?:supposed|meant)\s+to\s+)?look(?:ing)?\s+like(?P<rest>.*)$", re.I), r"what does \g<of> look like\g<rest>"),
    (re.compile(r"^(?:(?:do\s+)?you\s+)?(?:got|have(?:\s+you\s+got)?|are\s+there)\s+(?:any|some|a)\s+(?=(?:\w+\s+){0,2}(?:pictures?|pics?|images?|photos?)\s+of\b)", re.I), "show me some "),
]
_TOLD_NOT_SHOWN = re.compile(
    r"\b(?:good|typical|healthy|average|ideal|perfect|normal|successful|strong|best|days?|weeks?|months?|years?|morning|schedule|plan|diet|r[e\u00e9]sum[e\u00e9]|letter|process|success|budget|routine|life|future|code|career|timeline|relationship|workflow|strategy|business|market|economy|interview|contract|agreement|meeting|failure|leadership|weather|forecast|error|output|layout|format|syntax|url|e-?mail|message|answer|essay|report)\b",
    re.I,
)


def for_the_bubble(text: str) -> tuple[str, int, bool] | None:
    """(of what, how many, by its name) of a photo that is shown in the bubble: "show me a photo of a seal", "what does a red panda
    look like?", "use look up, show me a seal". None where a page of results, or one of the user's own pictures, is meant."""
    said = re.sub(r"[\s,.]+(?:would|could|can)\s+you$", "", _said(text), flags=re.I)
    if not said or len(said) > 200 or _SHEET.search(said):
        return None
    said = _FILLER.sub("", said)
    named, count = False, 0
    for rx in (_BY_NAME, _NAMED_LAST):
        if (m := rx.match(said)) and m["what"]:
            said, named = _LEADS_IN.sub("", m["what"].strip(" ,.?!:;\"")), True
            break
    said = _LEADS_IN.sub("", said)
    if m := _COUNTED.search(said):
        n = " ".join(m["n"].lower().split())
        count = _NUMBERS.get(n, int(n) if n.isdigit() else 99)
        said = said[: m.start()] + said[m.end() :]
    asked_how = said
    for rx, plain in _ALSO_ASKED:
        asked_how = re.sub(r"(?<=look like) like\b", "", rx.sub(plain, asked_how))
    if asked_how.startswith("show me some "):
        said = asked_how
    if m := _LOOKS_HOW.match(asked_how):
        if _TOLD_NOT_SHOWN.search(m["of"]) or _AND_MORE.search(m["of"]) or _MINE.search(m["of"]) or _BEFORE.search(m["of"]) or _POINTS_AT.search(m["of"]) or _PERSONAL.search(m["of"]):
            return None
        return re.sub(r"^an?\s+(?=\S{2})", "", m["of"], flags=re.I) + (m["when"] or ""), 1, named
    if named and (m := re.match(r"(?:show|display|see|let\s+me\s+see|i\s+want\s+to\s+see)\s+(?:me\s+)?(?P<of>(?!(?:how|what|where|when|why|who|which|if|whether|me)\b)(?!the\s+(?-i:[a-z]))\S.{1,60})$", said, re.I)) and not _PIC_WORD.search(said):
        said = f"show me a photo of {m['of']}"  # "use look up, show me a seal"
    of = _pictures_of(said) or named and _pictures_of(f"show me {said}") or ""
    if not of or not named and _ON_A_PAGE.search(said) or count > 6:
        return None
    return of, count or (3 if _PLURAL.search(said) else 1), named


# "Uh, I was thinking, like, show me ..."
_FILLER = re.compile(r"(?:(?<=[\s,])|^)(?:u+m+|u+h+|like|maybe|you\s+know|okay|ok|wait|hey|so)\s*,\s*", re.I)
_LEADS_IN = re.compile(r"^(?:(?:and|then|please|maybe|can\s+you|could\s+you|would\s+you|i\s+was\s+(?:thinking|wondering)|i'm\s+thinking|let's\s+see(?=\s*,)|let\s+me\s+see(?=\s*,))[\s,]+)+", re.I)
_TO_SEE = re.compile(
    r"^(?:(?:please|just|uh|um|like|yo|hey|okay|ok|so)[\s,]+)*(?:(?:can|could|may)\s+(?:i|we)\s+(?:please\s+)?(?:see|look\s+at)|(?:show|display)(?:\s+(?:me|us))?|(?:let|lemme)(?:\s+(?:me|us))?\s+see|let's\s+see|(?:(?:i|we)(?:(?:'d|\s+would)\s+(?:like|love)|\s+want|\s+wanna|\s+need)\s+(?:to\s+)?)?(?:see|look\s+at))\s+"
    r"(?P<of>(?!(?:me|us|how|what|where|when|why|who|which|if|whether|something|anything|it|this|that|these|those|my|our|your|his|her|their|all|every|everything|more|another|next)\b)(?!the\s+(?-i:[a-z]))\S.{1,50}?)(?:\s+(?:please|now|real\s+quick|or\s+something|on\s+(?:the|my)\s+screen))*$",
    re.I,
)
PHOTO_PROMPT = """Someone tells the assistant on their computer: "{said}"
Would a photo of it answer them? Yes for an animal, a person, a place, food, a plant, a vehicle, a product or another thing one can photograph. No for an app, a window, a file, a page, a list, a map, a document, a message, a setting, a video, news, a price or information. Reply with only yes or no."""


def maybe_a_photo(text: str) -> str:
    """ "Show me Saturn", "can I see some red pandas": as many words long as "show me Safari". The local model tells which."""
    said = _LEADS_IN.sub("", _FILLER.sub("", re.sub(r"[\s,.]+(?:would|could|can)\s+you$", "", _said(text), flags=re.I)))
    if not (m := _TO_SEE.match(said)) or len(said.split()) > 10 or _PIC_WORD.search(said) or re.search(r"\b[A-Za-z](?:-[A-Za-z]){2,}\b", said) or _ON_A_PAGE.search(said) or _MINE.search(said) or _POINTS_AT.search(said) or _PERSONAL.search(said) or _THEN_MORE.search(said) or _AND_MORE.search(said) or _BEFORE.search(said) or _UNFINISHED.search(said):
        return ""
    return re.sub(r"^(?:an?|some|a\s+few|a\s+couple\s+of)\s+(?=\S{2})", "", m["of"].strip(" ,.?!"), flags=re.I)


# After a photo was shown: the next ones, or all of them on a page.
_MORE_OF_THEM = re.compile(
    r"^(?:(?:can|could|may)\s+(?:i|you|we)\s+(?:please\s+)?)?(?:(?:show|give|get|find)(?:\s+(?:me|us))?|see|have|let\s+me\s+see|try|i\s+want|i'd\s+like)?\s*(?:(?:some|a\s+few|two|three|an?|the|any)\s+)*"
    r"(?P<which>more|others?|another|different|next)(?:\s+(?P<what>ones?|pictures?|pics?|images?|photos?|photographs?))?(?:\s+of\s+(?:it|them|that|those|these|him|her))?(?:\s+please)?$",
    re.I,
)
_ON_THE_PAGE = re.compile(r"^(?:open|show|see|put|look\s+at)(?:\s+me)?\s+(?:it|them|these|those|that|this|all(?:\s+of\s+(?:it|them))?|more|(?:the|these|those)\s+(?:pictures?|photos?|images?|results?))\s+(?:up\s+)?(?:in|on|with)\s+(?:the|my|a)\s+(?:web\s+)?(?:browser|page|tab|screen)$", re.I)


def after_a_photo(text: str) -> tuple[str, int] | None:
    """("more", how many) or ("page", 0), for the photos that were just shown."""
    said = _said(text).rstrip(" .?!")
    if _ON_THE_PAGE.match(said):
        return "page", 0
    if (m := _MORE_OF_THEM.match(said)) and said.lower() not in ("next", "the next", "different", "other", "others"):
        one = m["which"].lower() in ("another", "next") or (m["what"] or "s")[-1].lower() != "s"
        return "more", 1 if one else 3
    return None


_FINDS_OUT = re.compile(r"^find\s+out(?:\s+for\s+me)?[\s,:]+(?P<what>.{3,})$", re.I)


_ONLY_FINDS = re.compile(r"^(?:find|locate|search|look(?:\s+up|\s+for)?|get\s+me|show\s+me|pull\s+up|give\s+me)\b", re.I)
_WRITES = re.compile(r"\b(?:write|type|send|say|tell|ask|text|message|reply|respond|post|comment|enter|put|add|fill|note|draft|chat|prompt|submit|insert|paste|copy|share|e-?mail)\b", re.I)


def only_finds(text: str) -> bool:
    """Something is to be found or shown, and nothing written, sent or put anywhere: no reason to type into a chat."""
    said = _said(text)
    return _ONLY_FINDS.match(said) is not None and not _WRITES.search(said)


def finds_out(text: str) -> bool:
    """ "Find out about black holes": an answer is wanted, not a page."""
    said = _said(text)
    m = _FINDS_OUT.match(said)
    if m is None or len(said) > 300 or _VISIBLE.search(said) or _FOR_THE_BROWSER.search(said) or _HAS_A_WAY.search(said):
        return False
    what = m["what"]
    return not (_AND_MORE.search(what) or _MINE.search(what) or _POINTS_AT.search(what) or _IN_FRONT.search(what) or _PERSONAL.search(what))


# ------------------------------------------------------------------ what changes
_QUESTION = re.compile(
    r"^(?:what|what's|whats|wats|who|who's|whos|whose|when|when's|where|where's|why|how|how's|hows|which|is|isn't|are|aren't|was|were|does|do|did|will|would|should|could|can|has|have|any|anything)\b",
    re.I,
)
_ASKS_TOO = re.compile(r"^(?:find\s+out(?:\s+for\s+me)?|(?:tell(?:ing)?|inform(?:ing)?|let(?:ting)?) me(?: know)?(?: of| about)?|say(?=\s+(?:when|what|if|whether))|checking|tell me|do you know|let me know|i wonder|i want to know|i'm curious|check|give me the|show me the|get me the|what about|how about)\b(?:\s+(?:if|whether|about))?", re.I)
_TOPICS = re.compile(r"^(?:(?:the\s+)?(?:latest|today's|current|local|recent)\s+)?(?:weather|forecast|news|headlines|scores?|stock price|price of|gas prices?|exchange rate)\b", re.I)
_CURRENT = re.compile(
    r"\b(?:weather|forecast|(?:going to|gonna|will it|is it) (?:rain|snow|be (?:cold|hot|warm|sunny|windy|nice))|(?:rain|snow)(?:ing)? (?:today|tonight|tomorrow|this|outside|in)|temperature (?:outside|today|tonight|tomorrow|in|right now)|(?:hot|cold|warm) (?:outside|is it (?:outside|today|in))|need (?:a|an) (?:umbrella|jacket|coat)"
    r"|polls?\b|polling|electoral|frontrunner|leading candidates?\b|which candidate|(?:latest|most recent) (?:survey|data|numbers|results?)"
    r"|is it (?:sunny|cloudy|windy|raining|snowing|cold|hot|warm|freezing|humid)\b|how (?:hot|cold|warm) (?:is it|will it)|how much (?:rain|snow)|supposed to (?:rain|snow)|storm (?:coming|warning)|air quality|pollen|wind speed|(?:sunset|sunrise)(?: time)?|need (?:an? |my )?umbrella"
    r"|(?:local )?time (?:is it )?in (?!the (?:movie|book)\b)\w{3,}|(?<!electric )(?<!alternating )(?<!direct )\b(?:the|what's the) (?:current|upcoming) (?!in\b|through\b|flow|and\b|of\b|used\b|source|like\b|page\b|selection|window|tab\b|value|file|folder|director|user|slide|line\b|cell\b|view\b|screen)\w+"
    r"|how many (?:known |confirmed )?moons (?:does|has|are).{0,20}\b(?:jupiter|saturn|uranus|neptune)|which planet has the most moons|what planet has the most moons"  # more are found every year
    r"|(?:new|fresh) (?:update|patch|build|firmware|driver|version)\b"
    r"|news|headlines?|what(?:'s| is) happening|what happened (?:today|yesterday|this week|with|to|in the)"
    r"|who (?:won|wins|is winning|'s winning|lost|is leading|leads)|(?:the|last night's|today's|yesterday's) (?:\w+\s+)?scores?|score of|final score|standings|(?:did|do|are|is) (?:the )?[\w ]{2,30}?\b(?:win|won|lose|lost|play|playing)\b(?=.{0,30}\b(?:today|tonight|yesterday|last night|this week|this weekend|game)\b)"
    r"|(?:when|what time|where) (?:is|are|does|do) .{1,50}\b(?:play(?:ing)?|next (?:game|match|race|fight))|next (?:\w+ )?(?:game|match|race|episode|season|launch|election|eclipse|holiday|bowl|cup|olympics)"
    r"|how much (?:is|are|does|do) .{1,60}\b(?:cost|right now|today|now|worth|going for)|how much (?:is|are) (?:a|an|the) (?:\w+\s+){0,3}(?:ticket|iphone|ipad|macbook|airpods|playstation|ps5|xbox|switch|subscription|membership|bitcoin|share|stock)s?\b|price (?:of|for|on)|what (?:is|does) .{1,40}\b(?:cost|sell for)|(?:stock|share|gas|bitcoin|crypto|gold|oil) prices?|exchange rate|(?:dollar|euro|pound|yen)s? (?:to|in) (?:dollar|euro|pound|yen)|net worth"
    r"|(?:who(?:'s| is| are)|who's|name of) (?:the )?(?:(?:current|new|next|upcoming|incoming|acting)\s+)?(?:[\w']+\s+){0,3}?(?:president|vice president|prime minister|mayor|governor|senators?|representative|ceo|head coach|coach|chancellor|secretary of \w+|speaker|pope|king|queen|champions?|leader|owner|chair(?:man|woman|person)?)\b"
    r"|(?:upcoming|next|incoming|newly elected)\s+(?:\w+\s+){0,2}?(?:mayor|president|governor|senator|prime minister|election|movie|film|album|game|iphone|update|version)|elections?\b.{0,30}\b(?:results?|polls?|winner)|(?:results?|polls?|winner) (?:of|for|in) .{0,30}\belection|who(?:'s| is) running for"
    r"|release date|com(?:e|es|ing) out|(?:is|has) .{1,50}\b(?:out yet|been released|released yet)|when (?:is|does|will) .{1,50}\b(?:release[ds]?|launch(?:ed|es)?|air(?:s|ing)?|premiere[sd]?|drop(?:ping)?|start(?:ing)? again|be (?:out|released|available))"
    r"|(?:opening|closing|store|business) hours|hours (?:of|for)|what time (?:does|do|is|are) .{2,60}\b(?:open|close|start|end)s?\b|(?:is|are) .{2,50}\b(?:open|closed)\b(?:\s+(?:today|tonight|tomorrow|now|right now|on \w+days?|late))?$"
    r"|(?:latest|newest|current|most recent)\s+(?!in\b)(?:\w+\s+){0,3}?(?:version|release|update|model|episode|season|movie|film|album|song|book|iphone|ipad|macbook|mac\b|os\b|macos|ios|android|windows|game|chip|price|rate|record|news)|what version (?:is|of)|latest\b.{0,20}\bversion|newest (?!way)\w+"
    r"|(?:movies?|shows?|films?) (?:in theaters|playing|showing|out) (?:now|right now|this week|near|today|tonight)|in theaters (?:now|right now|this week)|flight status|traffic (?:on|to|in|near|right now|like)|(?:is|are) .{2,40}\bdown (?:right now|today|for everyone)"
    r"|(?:still alive)|how old is .{2,40}\b(?:now|today)|population of .{2,40}\b(?:now|today|currently)|(?:currently|right now|these days|nowadays|as of (?:now|today)|this (?:year|week|month|season|weekend)|last (?:night|week|month|year)|yesterday|today|tonight|tomorrow|recently|lately)\b)",
    re.I,
)
# About the thing itself, not about today: "why does it rain", "the difference between weather and climate".
_TIMELESS = re.compile(r"^(?:what(?:'s| is| are)? (?:the )?(?:difference|meaning|definition)|what causes|why (?:do|does|is|are)|how (?:do|does|can) (?:\w+ )?(?:form|work|happen|predict)|how (?:do|does) (?:a |the )?\w+ (?:work|form)|define|what does .{1,30} mean)\b", re.I)
_NOW = re.compile(r"\b(?:today|tonight|tomorrow|right now|currently|this (?:week|weekend|year|month))\b", re.I)
# Of what is in front of the user, however new it sounds: "how much does it cost", "is the window closed".
_OF_HERE = re.compile(
    r"\b(?:does|is|did|will|are|do) (?:it|they|this|that|these)\b(?!\s+(?:going|gonna|be |rain|snow|cold|hot|warm|sunny|windy|nice|supposed|raining|snowing))"
    r"|\b(?:the|that) (?:\w+ )?(?:window|video|tab|channel|screen|button|meeting|lecture|appointment)\b(?!\s+(?:game|store))|\b(?:tabs|windows|shifts)\b.{0,30}\bopen\b|\b(?:wi-?fi|bluetooth|like count)\b|\b(?:do|are) you\b(?!\s+know)|\bwhich (?:tab|window)\b",
    re.I,
)
# Asked of the clock or the calendar of this Mac, or of the assistant.
_LOCAL_NOW = re.compile(
    r"^what(?:'s| is)? (?:the )?(?:time|date|day)(?: is it)?(?: (?:today|right now|now|tomorrow|yesterday))?$|^what (?:time|day|date|year|month) (?:is|was|will) (?:it|today|tomorrow|yesterday)|^what(?:'s| is) (?:today|tomorrow|yesterday)(?:'s date)?$"
    r"|^how (?:many days|long) (?:until|till|to|since)\b|^(?:how are|are) you\b|\b(?:can|could) you\b|\bare you\b|^do you\b(?! know)|\byour\b|^what (?:should|can) (?:i|we)\b|^(?:how|why) (?:am|do) i\b.{0,30}\b(?:today|tonight)",
    re.I,
)


def _as_question(text: str) -> str:
    said = _said(text)
    if m := _ASKS_TOO.match(said):
        rest = said[m.end() :].strip()
        return rest if rest else ""
    return said if _QUESTION.match(said) or _TOPICS.match(said) else ""


# The people of the user's life and their days: "is he coming tonight", "what's Nora's address", "show me the top comments from
# today" passed for news and general knowledge (28 December, review), and would have gone to a search engine.
_PERSONAL = re.compile(
    r"\b(?:i'?m|i've|i'll|we're|we've|we (?:meet\w*|spen[dt]|leaving)|he|she|him|his|her)\b(?!.*\b(?:weather|rain\w*|snow\w*|umbrella|jacket)\b)"
    r"|\b(?-i:[A-Z])\w+'s (?:phone(?: number)?|number|address|e-?mail|birthday|flight|shift|class|appointment)\b"
    r"|\b(?:is|are) (?-i:[A-Z])\w+ (?:still )?(?:coming|free|online|busy|home|awake|around)\b"
    r"|\bwhat(?:'s| is) (?-i:[A-Z])\w+ up to\b|\bwhere does (?-i:[A-Z])\w+ live\b"
    r"|\bwhat(?:'s| is) (?:due\b|for (?:dinner|lunch|breakfast))|\bthe deadline\b(?! (?:for|to|of)\b)"
    r"|\b(?:the|that) (?:professor|teacher|boss) (?:post|say|said|sent|assign)\w*|\bwi-?fi password\b|\bpassword (?:for|to|of) the\b"
    r"|\bthe delivery\b|\b(?:front|back|garage) door\b|\b(?:the (?:top )?|any )comments\b|\bhappening on the (?:\d|first|second|third|\w+th\b)",
    re.I,
)
# Only a day is left: "what about tomorrow", with nothing before it to go on from.
_ONLY_WHEN = re.compile(r"^(?:(?:and|or|then|now|what about|how about|today|tonight|tomorrow|yesterday|this|next|week|weekend)\b\W*)+$", re.I)


def _not_for_the_web(said: str, question: str) -> bool:
    """A task, something of the user's own or on the screen, or work that has its own way."""
    return bool(
        _ORDER.match(said) and not _ASKS_TOO.match(said)
        or _VISIBLE.search(said) and not _HOW_DONE.match(question)
        or _HAS_A_WAY.search(said) and not _HOW_DONE.match(question)
        or _OWN.search(question) and not _HOW_DONE.match(question) and not _NEW_FOR.search(question)
        or _LOCAL_NOW.search(question)
        or _PERSONAL.search(said) and not _HOW_DONE.match(question)
    )


def plain(text: str) -> str:
    return _said(text)


def current(text: str) -> bool:
    """A question that only the web can answer today: weather, news, prices, who holds an office, what comes out when."""
    said, question = _said(text), _as_question(text)
    # "Check the weather" and "show me the news" ask too.
    if not question or len(said) > 300 or _not_for_the_web(said, question) or _ONLY_WHEN.match(said):
        return False
    if _OF_HERE.search(said) or _FOR_THE_BROWSER.search(question):
        return False
    if _TIMELESS.match(question) and not _NOW.search(question):
        return False
    return bool(_CURRENT.search(question))


# ------------------------------------------------------------------ knowledge
_MATHS = re.compile(
    r"\b(?:solve|calculate|compute|simplify|integrate|differentiate|derivative of|equation)\b|\d\s*[-+*/^=×÷]\s*\d|\d\s*(?:times|plus|minus|divided by|to the power of|squared|cubed|percent of|% of)\b|\b(?:square root|factorial) of\b",
    re.I,
)
_OPINION = re.compile(r"\b(?:what do you (?:think|like)|your (?:opinion|favou?rite)|should i|do you (?:think|like|prefer)|how are you|tell me a joke|who are you|what are you|what can you do)\b", re.I)


# A question about the world begins like one, and not with "would it be possible to", "show me" or "is it".
_GENERAL = re.compile(
    r"^(?:(?:what|who|whom|whose|when|where|why|which|how)(?:'s|'re|'d)?\b(?!\s+(?:about|else|now|come)\b)"
    r"|(?:is|are|was|were|does|do|did|can|could|has|have|will) (?!(?:it|this|that|these|those|there|you|i|we|he|she|they|the|my|your|any|anyone|one)\b)\w)",
    re.I,
)
# What is in front of the user, or was just spoken of. 28 December: "how many people liked this clip", "what's on the left" and
# "how much is it" passed for general knowledge in the saved wordings, and would have gone to a search engine.
_IN_FRONT = re.compile(
    r"\b(?:this|these|those|here|there(?!'s|\s+(?:is|are|was|were)\b))\b(?!\s+(?:year|century|decade)\b)|\bthat\b(?=\s*(?:$|one\b|\w+\s*$))"
    r"|^\W*(?:\S+\s+){0,4}?(?:it|its|they|them|their|he|him|his|she|her)\b(?!\s+(?:called|mean|take|cost to)\b)"
    r"|\b(?:are|were|did|do|have|had|will|would|if|can|could) you\b(?<!how do you)(?<!how would you)(?<!how can you)(?<!how could you)(?<!what do you)|\b(?:you're|your|yours|i'm|i've|i'll|me|(?-i:us))\b|\byou\s*[?.]"
    r"|\b(?:click|upvotes?|highlights|mobile number|on (?:the|my) display|internships?)\b|\b(?:like|dislike|view) (?:count|tally)\b|\bwhat time (?:is|does|was) (?:lunch|dinner|class|practice|the (?:lecture|appointment|flight|class|event|show|call|interview|meeting))\b"
    r"|\b(?:tabs?|pages?|web ?pages?|web ?sites?|sites?|windows?(?! \d)|screens?|monitors?|corner|left|right(?! now)|top|bottom|upper|lower)\b"
    r"|\b(?:the|a|any|which|what|each|every) (?:\w+ )?(?:videos?(?! games?)|clips?|reels?|streams?|vids?|channels?|creators?|youtubers?|streamers?|broadcasters?|speakers?|hosts?|posts?|threads?|comments?|captions?|subtitles?|transcripts?|descriptions?|sections?|paragraphs?|chapters?|articles?|authors?(?! of)|buttons?|links?|icons?|menus?|fields?|boxes|forms?|apps?|applications?|notes?|files?|folders?|messages?|texts?|e-?mails?|documents?|docs?|questions?|answers?|options?|choices?|items?|products?|listings?|jobs?|roles?|positions?|internships?|postings?|deadlines?|requirements?|qualifications?|salary|assignments?|grades?|courses?|meetings?|errors?|main (?:idea|points?)|core idea|basic idea)\b"
    r"|\b(?:likes|dislikes|views|viewers|subscribers|playback|playing|loading|disliked|liked|traffic|delay)\b|\b(?:in|on) (?:the )?(?:picture|photo|image)\b",
    re.I,
)


# "How do I sew on a button": a shirt's, not a page's.
_CLOTHES = re.compile(r"\b(?:sew(?:ing|n)?|stitch(?:ing)?|(?:shirt|coat|jacket|pants|jeans|trouser) buttons?|buttonholes?)\b", re.I)
_HERE_TOO = re.compile(r"\b(?:this|these|those|here|that)\b", re.I)


def general(question: str) -> bool:
    """About the world, by all its words, and not about what is in front of the user."""
    if _HOW_DONE.match(question) and _SOFTWARE.search(question):  # "the top row in Excel", "the color page in DaVinci Resolve"
        return not _HERE_TOO.search(question)
    if _CLOTHES.search(question):
        question = re.sub(r"\bbuttons?\b", "knob", question, flags=re.I)
    return bool((_GENERAL.match(question) or question.lower().startswith("about ")) and len(question.split()) > 2 and not _IN_FRONT.search(question))


def may_ask_model(text: str) -> bool:
    """A question of knowledge that the model on this Mac would answer from memory."""
    said, question = _said(text), _as_question(text)
    if not question or not general(question):
        return False
    return 3 < len(said) <= 300 and not _not_for_the_web(said, question) and not _MATHS.search(said) and not _OPINION.search(said)


_APPS = (
    r"photoshop|illustrator|premiere|after effects|lightroom|indesign|figma|canva|blender|davinci|resolve|final cut|logic pro|garageband|fl studio|ableton|audacity|obs|unity|unreal|godot|autocad|fusion 360|solidworks|matlab"
    r"|excel|powerpoint|microsoft word|ms word|outlook|onenote|google (?:docs|sheets|slides|drive)|notion|obsidian|keynote|numbers app|pages app|gmail|slack|discord|zoom|teams|spotify|youtube|instagram|tiktok|snapchat|whatsapp|telegram|reddit|twitter"
    r"|gimp|krita|inkscape| in word|chrome|safari|firefox|zen|vs ?code|visual studio|xcode|android studio|intellij|pycharm|terminal|git|github|docker|ollama"
    r"|mac ?os|macbook|imac|a mac|on mac|iphone|ipad|apple watch|android|windows \d+|on windows|chromebook|linux|ubuntu|playstation|ps5|xbox|nintendo|steam|minecraft|roblox|fortnite|valorant|sims|zelda|pokemon|elden ring"
)
_SOFTWARE = re.compile(rf"\b(?:{_APPS})\b", re.I)
_SOFTWARE_ASKS = re.compile(
    r"^(?:how (?:do|can|would|should) (?:i|you|we)|how to|where (?:is|are|do|can)|what (?:menu|key|keys|button|panel|tab|tool|setting)|what(?:'s| is| does)|which|why (?:is|does|won't|can't|isn't)|is there|can (?:i|you)|does|walk me through)\b", re.I
)
_PARTS_OF = re.compile(r"\b(?:shortcut|hotkey|keybind(?:ing)?s?|menu|toolbar|settings?|preferences|plug-?in|extension|add-?on|export|import|toggle|dark mode|feature|command|firmware)\b", re.I)
_VERSION = re.compile(r"\bv?\d+\.\d+(?:\.\d+)?\b(?!\s*(?:percent|%|million|billion|miles?|km|kg|pounds?|dollars?|hours?))|\b(?:version|update) \d+\b|\b20(?:2[4-9]|[3-9]\d)\b", re.I)


def unfamiliar(text: str) -> bool:
    """Where a small model is wrong more often than not: how a program is worked (keys, menus and buttons move from version to
    version), a numbered version, a year of late. No question to the model: it says "sure" to these."""
    question = _as_question(text)
    if not question:
        return False
    return bool(
        _SOFTWARE.search(question) and _SOFTWARE_ASKS.match(question)
        or _PARTS_OF.search(question) and _HOW_DONE.match(question)
        or _VERSION.search(question)
    )


# ------------------------------------------------------------------ "and tomorrow?"
_GOES_ON = re.compile(
    r"^(?:and|what about|how about|and what about|what of|same (?:for|thing for)|or|but what about)\b"
    r"|^(?:in|for|on|near|at)\s+[\w' -]{2,30}$|^(?:tomorrow|tonight|this weekend|next week|yesterday)$"
    r"|^(?:how (?:old|tall|much|long|far|big) (?:is|are|was) (?:he|she|it|they|that)|when (?:is|was|does|did|will) (?:he|she|it|that|they)|who (?:is|was) (?:he|she|that)|where (?:is|was) (?:he|she|it|that))\b",
    re.I,
)


def goes_on(text: str) -> bool:
    """A few words that only mean something with the question before them."""
    said = " ".join(text.replace("’", "'").split())
    said = re.sub(r"^(?:(?:ok|okay|so|um|uh|oh|hey|now|well)[\s,]+)+", "", said, flags=re.I).strip(" .?!")
    return bool(said) and len(said.split()) <= 9 and bool(_GOES_ON.match(said)) and not _ORDER.match(_said(said)) and not _VISIBLE.search(said) and not _OWN.search(said)


_DAY = r"(?:today|tonight|tomorrow|this weekend|next week|this week|(?:on )?(?:mon|tues|wednes|thurs|fri|satur|sun)day)"
_DAYS = re.compile(rf"\b{_DAY}\b", re.I)
_DAY_AFTER = re.compile(rf"^(?:(?:ok|okay|so)[\s,]+)?(?:and|what about|how about)?[\s,]*(?P<day>{_DAY})\W*$", re.I)


TOGETHER = """A user asked: "{before}"
Then they said: "{task}"
Write the second as one complete question that makes sense on its own, with the words of the first. Add nothing else and answer nothing. Reply with the question only."""


async def together(provider, before: str, task: str, timeout: float = 6.0) -> str:
    """The question that a few words after another one ask. Every word of it has to come from the two, but for small ones."""
    # Another day is put where the day was: the 4B wrote "the weather today and tomorrow".
    if (day := _DAY_AFTER.match(task.strip())) and _DAYS.search(before):
        return _DAYS.sub(day["day"].lower(), before, count=1)
    said = ""
    try:
        async with asyncio.timeout(timeout):
            async for chunk in provider.stream([Message("user", TOGETHER.format(before=before[:300], task=task[:200]))], max_tokens=80):
                said += chunk
    except Exception:
        said = ""
    said = said.strip().splitlines()[0].strip().strip('"“”') if said.strip() else ""

    def words(s: str) -> list[str]:
        return re.findall(r"[a-z0-9]+", re.sub(r"['’]s\b", "", s.lower()))

    known = set(words(before)) | set(words(task)) | set("what is the whats will be in for on a an of to it how does do about who when where was are".split())
    now = words(said)
    fresh = [w for w in words(task) if w not in set("and what about how same thing for or but in on at near the".split())]
    if not now or any(w not in known for w in now) or not all(w in now for w in fresh):
        return f"{before.rstrip(' ?.!')}, {task}"
    return said
