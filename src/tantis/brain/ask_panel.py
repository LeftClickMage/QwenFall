"""Which questions belong in the Ask panel of the YouTube video that is open.

28 December, the owner: "it used lookup when I asked it something in the video, which it should have used the ask panel", and
"asking it explicitly to use the ask panel, it failed and tried clicking random stuff". "How much is this guy's rig" became a
hidden lookup, "What camera is this?" was answered from the title, and "Use the ask panel. How much ..." went to the model,
which clicked twice beside the panel.

  named(text)            the question for the panel when the user names it ("use the ask panel to ...", "ask Gemini ..."), "" for
                         the panel alone; None when it is not named
  about_shown(text, title)   with a video page in front: whether the question goes to its panel. In doubt it does; what plainly
                         has nothing to do with the video (weather, news, "look up ...", the user's own things) goes as before

No model is asked. Whether a video is open is for the page's address to say (server/session.py).
"""

from __future__ import annotations

import re

from ..instant import _POLITE
from . import careful_asks, lookup_asks

# ------------------------------------------------------------------ the panel by its name
# Speech writes "ask panel" as "asked panel", "as panel", "Ask Panel".
_PANEL = (
    r"(?:(?:the|that|this|its|youtube(?:'s)?|video(?:'s)?|gemini(?:'s)?)\s+){0,3}(?:asks?|asked|as|ass)(?:\s+(?:ai|gemini|youtube|about\s+this\s+video))?[\s-]*(?:panels?|pannel|button|feature|tool|box|window|sidebar|side\s?bar|field|section|option)"
    r"|(?:the\s+|youtube's\s+|that\s+)?gemini\s+(?:panel|button|box|sidebar|field)(?:\s+on\s+youtube)?"
)
_USES = r"(?:use|using|open(?:\s+up)?|try|trying|check|go\s+(?:in)?to|click(?:\s+on)?|press|pull\s+up|with|via|through|by\s+using|in|inside|on|into|from)"
_FILL = r"(?:(?:no|yes|ok|okay|hey|well|so|but|now|then|and|please|just|actually|instead|again|wait|um+|uh+|like|can\s+you|could\s+you|would\s+you|will\s+you|i\s+want\s+you\s+to|i\s+said|i\s+told\s+you\s+to|you\s+(?:should|have\s+to|need\s+to)|go\s+ahead\s+and|try\s+to)[\s,.!]+)*"
_TO_ASK = r"(?:[\s,.:;!-]+(?:(?:and|to|for|then|on\s+the\s+video|on\s+this\s+video|in\s+this\s+video)[\s,]+)*(?:(?:please\s+)?(?:find\s+out|figure\s+out|ask(?:\s+(?:it|gemini|them))?|see|check|tell\s+me|answer|type(?:\s+in)?|write|enter|get)[\s,:]+(?=(?:what|who|when|where|why|how|which|whether|if|about|is|are|does|do|did|can|the|this|his|her|for)\b))?)"
_FIRST = re.compile(rf"^{_FILL}(?:{_USES}\s+(?:{_PANEL})|ask\s+(?:in\s+)?(?:{_PANEL}))(?=\W|$)(?:{_TO_ASK}(?P<what>\S.*))?$", re.I | re.S)
_LAST = re.compile(
    rf"^{_FILL}(?P<what>\S.*?)[\s,.?!:;-]+(?:(?:and|please|but|by|can\s+you|could\s+you|just)\s+)*(?:{_USES}|ask|to)\s+(?:{_PANEL})(?:\s+(?:for\s+(?:that|this|it|me)|to\s+(?:find\s+out|answer(?:\s+(?:it|that|this))?|check)|please|instead|again|on\s+youtube|on\s+(?:the|this)\s+video|this\s+time|now))*$",
    re.I | re.S,
)
# "Ask Gemini how much the rig is", not "ask Gemini on its website", "open Gemini and ask it".
_GEMINI = re.compile(rf"^{_FILL}(?:ask|use|have|get)\s+gemini(?=\W|$)(?:{_TO_ASK}(?P<what>\S.*))?$", re.I | re.S)
_GEMINI_LAST = re.compile(rf"^{_FILL}(?P<what>\S.*?)[\s,.?!:;-]+(?:(?:and|please|just)\s+)*(?:ask|use|using|with)\s+gemini(?:\s+(?:for\s+(?:that|this|it|me)|please|instead|again|about\s+(?:it|that|this)))*$", re.I | re.S)
_ITS_SITE = re.compile(r"\bgemini\.google|\b(?:new|another|separate)\s+(?:tab|window)\b|\bgemini(?:'s)?\s+(?:website|site|app|page)\b|\b(?:open|go\s+to|pull\s+up)\s+gemini\b|\b(?:write|draft|draw|generate|create|make)\s+(?:me\s+)?an?\s+(?:poem|story|essay|e-?mail|letter|image|picture|photo|song|code|script)\b", re.I)
# "Use Gemini on the right to answer the questions on the left", "get Gemini in this browser": a window (exam, windows).
_BESIDE = re.compile(r"\b(?:on|to|at|in)\s+(?:the\s+|my\s+)?(?:right|left)\b|\bgemini\s+(?:right|left)\b|\b(?:this|my|the)\s+(?:browser|window)\b|\b(?:quiz|exam|test|submit)\b|\bgemini\s+(?:up|open|right\s+here|here)\W*$|\b(?:open|close|move|put|show)\b.{0,30}\bgemini\W*$", re.I)
# Nothing of its own: the question that was asked before.
_THAT = re.compile(r"(?:(?:it|that|this|them|again|instead|please|the\s+(?:same\s+)?question|the\s+same(?:\s+thing)?|my\s+question|question|for|about|now|though|ask|asked|type|put|answer|thing)\b[\s,.]*)+", re.I)
_TYPED = re.compile(r"^(?:type|put|write|enter|ask|say|paste)(?:\s+in)?[\s,:]+(?=\S)", re.I)
_TYPE_IT = re.compile(r"[\s,.?!;:]+(?:(?:and|then|please|just)\s+)*(?:type|put|write|enter|ask|say|paste)\s+(?:it|that|this)(?:\s+in)?$", re.I)
# "How do I use the ask panel", "what is the ask panel", "close the ask panel": about it.
_OF_IT = re.compile(rf"^(?:how\s+(?:do|can|does)|what(?:'s|\s+is)|where(?:'s|\s+is)|close|hide|shut|why|who\s+made|is\s+there|does)\b.{{0,24}}(?:{_PANEL}|gemini)\W*$|\b(?:close|hide|don'?t\s+(?:use|open|ask)|do\s+not\s+(?:use|open|ask)|without|not)\s+(?:using\s+)?(?:{_PANEL})", re.I)


def _said(text: str) -> str:
    return " ".join(text.replace("\u2019", "'").split())


# "What camera is the video talking about? Look it up online": the panel knows the video, and these words are not for it. This
# program had put them there itself on 28 December (unsure.to_look_up).
_LOOK_IT_UP = re.compile(
    r"^(?P<what>\S.{3,}?)(?:\s*[,.?!;:\u2013\u2014-]+\s*|\s+(?=(?:and|then|please|can|could)\b))(?:(?:and|then|please|just|also|can\s+you|could\s+you|would\s+you|go)[\s,]+)*"
    r"(?:look\s+(?:it|that|this)\s+up|look\s+up\s+(?:online|the\s+answer|it|that)|google\s+(?:it|that)|(?:search|look)\s+(?:for\s+)?(?:it|that)(?:\s+up)?|(?:check|search|look)\s+online)"
    r"(?:[\s,]+(?:online|on\s+(?:the\s+(?:web|internet)|google)|for\s+me|please|too|quickly))*[\s.?!]*$",
    re.I | re.S,
)


def without_look_up(text: str) -> str:
    """The question without a "look it up online" after it."""
    m = _LOOK_IT_UP.match(text.strip())
    return m["what"] if m else text


def named(text: str) -> str | None:
    said = _said(without_look_up(text)).strip(" .?!,")
    if not said or len(said) > 400 or not re.search(r"\b(?:asks?|asked|ass?|gemini)\b", said, re.I) or _OF_IT.search(said):
        return None
    m = _FIRST.match(said) or _LAST.match(said)
    if m is None and not _ITS_SITE.search(said) and not _BESIDE.search(said):
        m = _GEMINI.match(said) or _GEMINI_LAST.match(said)
    if m is None:
        return None
    what = (m["what"] or "").strip(" \"'\u201c\u201d,.?!:;")
    what = _TYPED.sub("", what).strip(" \"'\u201c\u201d,.?!:;")
    what = _TYPE_IT.sub("", what)
    return "" if not what or _THAT.fullmatch(what) else what


def by_name(text: str) -> bool:
    """The panel itself is named, not only Gemini or an "Ask" button, which other sites have too: then nothing else will do,
    also without a video."""
    said = _said(text).strip(" .?!,")
    return named(said) is not None and bool(_FIRST.match(said) or _LAST.match(said)) and re.search(r"\bas\w*(?:\s+\w+){0,3}[\s-]*(?:panels?|pannel|side\s?bar)\b", said, re.I) is not None


# ------------------------------------------------------------------ a question while a video is open
_ASKS = re.compile(
    r"^(?:what|what's|whats|when|when's|where|where's|why|how|how's|hows|who|who's|whose|which|is|isn't|are|aren't|was|were|does|doesn't|do|did|didn't|has|have|can|could|will|would|should|any|tell\s+me|explain|describe|find\s+out|let\s+me\s+know)\b",
    re.I,
)
# Plainly not about it: what changes with the day, the user's own, the screen, this assistant, sums.
_ELSEWHERE = re.compile(
    r"\b(?:weather|forecast|rain(?:ing|y)?|snow(?:ing)?|umbrella|temperature\s+(?:outside|today|tonight|tomorrow)|(?:hot|cold|warm|sunny|windy)\s+(?:outside|today|tomorrow)|news|headlines|traffic|stock\s+(?:price|market)|exchange\s+rate|(?:gas|bitcoin|gold)\s+prices?"
    r"|(?:last|final)\s+(?:night's\s+)?score|(?:who|did)\b.{0,30}\b(?:win|won|play(?:ing)?)\b.{0,20}\b(?:last\s+night|yesterday|today|tonight|this\s+week(?:end)?)|president|prime\s+minister|mayor|governor|senator|election|pope|(?:open|closed?)\s+(?:today|tonight|tomorrow|right\s+now|now)|what\s+time\s+(?:is\s+it|it\s+is|does|do)|time\s+to\s+leave|hours\s+of\s+operation|time\s+(?:is\s+it\s+)?in\s+\w+"
    r"|(?:today|tomorrow|yesterday)'?s?\s+date|what\s+day\s+is|what(?:'s|\s+is)\s+(?:today|tomorrow|the\s+(?:date|time|day))|timers?|alarms?|reminders?|calendar|schedule|appointments?|my\s+(?!favou?rite\b)\w+|mine|e-?mails?|inbox|text(?:ed|s)?\s+me|messages?|clipboard|homework|assignments?|quiz|exam|question\s+\d+|(?:word|google)\s+docs?"
    r"|(?:on|in)\s+(?:my|the)\s+(?:screen|desktop|finder|dock)|tabs?|windows?\s+(?:open|are)|playlists?|subscriptions|(?:how\s+many|number\s+of)\s+(?:views?|likes?|dislikes?|subscribers?|comments?)|comments?|captions?|subtitles|volume|playback|full\s?screen|theat(?:er|re)\s+mode|wi-?fi|bluetooth|battery\s+(?:level|percentage)|disk|storage\s+left)\b"
    r"|\b(?:are|can|could|do|did|will|would|have)\s+you\b(?!\s+(?:tell|find|say|explain|see|ask|check|know|describe|figure))|\byour\b|\d\s*(?:[-+*/x\u00d7\u00f7]|times|plus|minus|divided\s+by|percent\s+of)\s*\d|\b(?:did|am|was|have)\s+i\b"
    r"|\b(?:the|this|that|these|those)\s+(?:\w+\s+)?(?:site|website|web\s?page|page|article|document|file|folder|window|browser|app|desktop|meeting|screen|e-?mail|clipboard|download|selection|text\s+box)\b|\bpicture[\s-]in[\s-]picture\b|\bwhere\b.*\b(?:button|icon|option|menu|tab|toolbar|command|shortcut|setting|bar)\b"
    r"|^(?:would|could|can|will)\s+(?:it|we)\b|^(?:do|did)\s+(?!(?:they|he|she|you|we|the|these|those|any|both|all)\b)|\b(?:won't|doesn't|isn't|not)\s+(?:it\s+)?(?:play|load|work)(?:ing)?\W*$|\bthis\s+(?:song|tune|track)\b"
    r"|\b(?:nearest|closest|nearby|near\s+me)\b|\b(?:sunny|cloudy)\b|\b(?:hot|cold|warm)\s+(?:is\s+)?(?:it|outside)\b|\btime\s+(?:is\s+)?(?:left|remaining)\b|\bwhy\b.*\b(?:playing|loading|black\s+screen|buffering|frozen|lagging)\b|\bchannel(?:'s)?\s+notifications\b"
    r"|\bwhats\s+the\s+(?:time|date|day)\b|\b(?:top|bottom|upper|lower)\s+(?:left|right)\b|\bcorner\b|\bfile\s?names?\b|\b(?:this|that|these|the)\s+(?:\w+\s+)?(?:doc|word|term|problem|paragraph|sentence|paper|software|program|spreadsheet|textbook)s?\b|\bin\s+(?:photoshop|excel|word|finder|davinci\s+resolve|premiere)\b|\bwho\s+(?:actually\s+)?(?:invented|discovered)\b|\bwhere\s+(?:can|do)\s+i\s+buy\b(?!\s+(?:it|this|that|one|these|those|them)\b)|\b(?:flight|bus|train)\b.{0,12}\b(?:leaves?|departs?|arrives?)\b",
    re.I,
)
_IT_IS = re.compile(r"\b(?:is|was|will)\s+it\s+(?:going\s+to\s+)?(?:rain|snow|\d|monday|tuesday|wednesday|thursday|friday|saturday|sunday|late|early|legal|illegal|safe|true|possible|normal|ok(?:ay)?|bad|healthy)\b|\bit\s+(?:takes?|costs?|means?)\s+to\b|\bhow\s+long\s+does\s+it\s+take\b|\bwhat\s+does\s+it\s+(?:take|mean)\s+(?:to|when)\b", re.I)
_POINTS = re.compile(
    r"\b(?:this|these|those|he|she|they|him|his|her|hers|them|their|theirs|he's|she's|they're)\b(?!\s+(?:year|century|decade|week|month|season|morning|weekend)\b)|\b(?:it|its|it's)\b"
    r"|\bthat\b(?=\s*(?:$|\w+\s*$|\w+\s+(?:is|was|he|she|they|cost|in|on)\b))|\b(?:video|vid|clip|episode|podcast|interview|tutorial|youtuber|creator|sponsor(?:ed|s|ing)?|narrator|presenter)\b"
    r"|\b(?:is|are|was|were|gets?|got|being)\s+(?:\w+\s+)?(?:used|using|shown|showing|mentioned|recommended|featured|reviewed|tested|compared|discussed|demonstrated|filmed|sold|wearing|holding|driving)\b",
    re.I,
)
# "How much does the rig cost", "what lens is on the camera". Not "the capital of France", nor what there is only one of.
_ONLY_ONE = r"(?:world|earth|sun|moon|sky|sea|oceans?|universe|solar|galaxy|milky|internet|web|us|usa|u\.s|uk|united|bible|quran|great|roman|ottoman|british|civil|cold|first|second|eiffel|statue|human|average|capital|population|boiling|melting|freezing|speed|meaning|definition|difference|history|chemical|square|largest|biggest|smallest|tallest|longest|fastest|highest|deepest|oldest|richest|president|government|economy|law|heart|brain|body|dinosaurs?|pyramids?|titanic|holocaust|constitution|stock)"
_THE_THING = re.compile(rf"\bthe\s+(?!{_ONLY_ONE}\b)(?:(?!(?:of|in|for|to|with|on|at|from|and|or|by|as|used)\b)(?-i:[a-z])[\w'-]*\s+){{0,3}}?(?-i:[a-z])[\w'-]+(?=\s*$|\s+(?:cost|weigh|have|has|is|are|was|were|do|does|did|can|will|come|came|look|sound|work|last|use|support|shoot|record|make|made|good|worth|better|waterproof|real|in\s+(?:the|this)\s+video|on\s+(?:the|this|his|her)|at\s+the\s+(?:end|start|beginning)|for\s*$|that\s+(?:he|she|they))\b)", re.I)
_SPECS = re.compile(
    r"^(?:(?:tell\s+me\s+)?(?:what(?:'s|\s+is|\s+are)|how\s+(?:much|big|heavy|long|good)\s+(?:is|are))\s+the\s+)(?:\w+\s+)?(?:price|cost|specs?|specifications?|resolution|sensor|weight|size|battery\s+life|warranty|release\s+date|name|brand|model|recipe|ingredients?|steps?|conclusion|verdict|winner|point|moral|twist|ending|song|music|setup|settings?|lens|rig|budget|result|code|discount)s?\W*$"
    r"|^which\s+(?:one|ones|\w+)\s+(?:is|was|are|did|does|wins?|won)\s+(?:the\s+)?(?:winner|best|better|cheapest|cheaper|worst|it|they)\b|^(?:who|which\s+(?:one|\w+))\s+(?:won|wins)$|^who(?:'s|\s+is|\s+was)\s+(?:talking|speaking|the\s+(?:guest|host|narrator|winner))\b|^what\s+(?:happens|happened)\s*(?:next|here|at\s+the\s+end|in\s+the\s+end)?\W*$",
    re.I,
)
# What changes with the day is not in a video that was made before, unless the question points at it.
_CHANGES = re.compile(r"\b(?:current(?:ly)?|latest|newest|next|new|upcoming|recent(?:ly)?|now|today|tonight|tomorrow|yesterday|this\s+(?:week|weekend|month|year|season)|last\s+(?:week|night|month|year))\b", re.I)
_WINS = re.compile(r"^(?:who|which\s+\w+)\s+(?:is\s+the\s+winner|won|wins)$", re.I)
_COSTS = re.compile(r"\b(?:how\s+much|cost|costs|price|worth)\b", re.I)
_AT_IT = re.compile(r"\b(?:this|that|these|those|he|she|they|him|his|her|their|video|clip|episode)\b", re.I)
_OF_ME = re.compile(r"\b(?:do|can|could|should|would|will|may|might|must)\s+(?:i|we)\b|\b(?:i|we)\s+(?:can|should|need|have\s+to|must)\b|^how\s+to\b", re.I)
_SMALL = frozenset(
    "about after again also always another around because been before being best better between both came come could does doing done down each even ever every first from give goes going good great have here into just know last less like little long look made make many more most much must name need never next only other over part people really same should some still such sure take tell than that their them then there these they thing things think this those time today used uses using very want watch were what when where which while will with work would year years your youtube video official full episode channel live stream shorts review explained tutorial cost costs price much kind type mean means says said happen happened long tall free world".split()
)


def _stems(text: str) -> set[str]:
    found = set()
    for word in re.findall(r"[^\W_]+(?:'s)?", text):
        w = word.lower().removesuffix("'s")
        if w in _SMALL or len(w) < 3 or len(w) == 3 and not (word.isupper() or word[0].isupper() or any(c.isdigit() for c in w)):
            continue
        found.add(w[:-1] if len(w) > 4 and w.endswith("s") and not w.endswith("ss") else w)
    return found


def video_title(title: str) -> str:
    """ "(3) A tiny camera - YouTube \u2014 Zen Browser" -> "A tiny camera"."""
    title = re.sub(r"^\(\d+\+?\)\s*", "", " ".join(title.split()))
    return re.split(r"\s+[-\u2013\u2014]\s+YouTube\b", title, maxsplit=1)[0].strip()


def bare(text: str) -> str:
    """The question without "can you" and "so, um"."""
    text = without_look_up(text)
    return re.sub(r"^(?:and|so|then|but|wait|ok|okay|hey|um+|uh+|like|also)[\s,]+", "", _POLITE.sub("", lookup_asks.plain(_said(text))), flags=re.I).strip(" .?!,")


def about_shown(text: str, title: str = "") -> bool:
    """The page in front is a video. Whether `text` asks something that its Ask panel is to answer."""
    from .video_asks import video_ask  # it asks here for the panel's name

    said = _said(text)
    if named(said) is not None:
        return True
    if (left := without_look_up(said)) != said:
        found = video_ask(left)
        if found is None or found.loose:
            return False  # to be looked up, as was said; only what names the video is for its panel
        said = left
    if not said or len(said) > 300 or lookup_asks.uses(said) is not None or lookup_asks.asked(said) or lookup_asks.shown(said):
        return False
    if re.match(r"\W*(?:(?:can|could|would)\s+you\s+|please\s+)*(?:look(?:ing)?[\s-]*up|search|google|open|find\s+me)\b", said, re.I):
        return False
    found = video_ask(said)
    if found is not None and not found.loose:
        return not found.after  # "find a video about X and summarize it": not this one
    plain = bare(said)
    if found is None and (not _ASKS.match(plain) or len(plain.split()) < 2):
        return False
    if _ELSEWHERE.search(plain) or _IT_IS.search(plain) or careful_asks.hazard(said):
        return False  # where a mistake does harm, the careful way stays (careful_asks.py)
    if _POINTS.search(plain) and not (_OF_ME.search(plain) and not _AT_IT.search(plain)):
        return True
    if not _COSTS.search(plain) and not _WINS.search(plain) and (_CHANGES.search(plain) or lookup_asks.current(plain)):
        return False
    if found is not None or _SPECS.search(plain):
        return True
    if _CHANGES.search(plain):
        return False
    return bool(_stems(plain) & _stems(video_title(title)) or _THE_THING.search(plain) and not _OF_ME.search(plain))
