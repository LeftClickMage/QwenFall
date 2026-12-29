""" "Use local AI. Who is the president of the United States?": answered by the model on this Mac, and nothing goes to the web.

28 December, the owner said just that, and the question was typed into Google: nothing read the order, and as the words did not
begin like a question any more, they went to the planner with the picture of a search page. Now the order is taken off the request
here, before anything else reads it, and holds for that one request (server/locally.py).

  asked(text)      Local(rest, kind) or None
    question       what the model answers by itself, without the order: "Who is the president ...?"
    work           something to do, or about what is on the screen: done as ever, but without a search
    again          only the order: the question before is meant
    always         "always use local AI": it holds for one request at a time, and that is said
  can_change, only_today   what an answer from memory is worth, for the note under it

The order can stand before or after the question, and be said the other way round: "without looking it up", "from memory". How
somebody uses local AI ("how do I run a local model", "a report on local AI models") is a question like any other.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from . import from_memory, known, lookup, lookup_asks

# ------------------------------------------------------------------ the order
_MAC = r"(?:(?:this|my|the|your)\s+)?(?:mac(?:book)?|computer|machine|laptop|device)"
_MODEL = r"(?:a\.?\s?i\.?(?!\w)|eye|ay|llm|language\s+model|model|brain|assistant)(?:\s+models?)?"
# "Local eye", "local a i": as speech recognition writes it.
_AI = (
    rf"(?:(?:the|your|my|a|an|only|just|our)\s+){{0,3}}(?:(?:local(?:ly)?|on[\s-]?device|offline|built[\s-]?in)\s+{_MODEL}(?:\s+(?:on|of)\s+{_MAC})?"
    rf"|{_MODEL}\s+(?:that(?:'s|\s+is|\s+runs)\s+)?(?:on|in|of)\s+{_MAC})"
)
_THIS = r"(?:(?:this|that|my|the)\s+(?:one|question|request|time)|this|that|it|them|these)"
_USE = r"(?:(?:please|just|only|now|then|instead|and|but|so|no|nah|okay|ok)[\s,]+)*(?:(?:use|used|using|with|via|through|try|you\s+use|go\s+with|stick\s+(?:to|with)|rely\s+on|ask)(?:\s+only|\s+just)?|(?:run|do|try|answer|ask|keep|put)\s+(?:me\s+)?(?:" + _THIS + r"\s+)?(?:with|on|to|using|through|by|in))"
_LOOK = (
    r"(?:look(?:ing)?\s+(?:(?:it|that|this|them|anything|things?|stuff)\s+)?up(?:\s+(?:it|that|this|anything|online))?|(?:a\s+|any\s+|the\s+|using\s+|use\s+)*(?:hidden\s+)?look[\s-]?ups?"
    r"|(?:do(?:ing)?\s+)?(?:a\s+)?(?:web\s+|google\s+|internet\s+|online\s+)?search(?:ing|es)?(?:\s+(?:for\s+)?(?:it|that|this|anything))?(?:\s+(?:on\s+|through\s+)?(?:the\s+)?(?:web|internet|google|online))?|googl(?:e|ing)(?:\s+(?:it|that|this|anything))?"
    r"|(?:go(?:ing)?|check(?:ing)?|look(?:ing)?)\s+(?:it\s+)?(?:online|on\s+(?:the\s+)?(?:web|internet|google))"
    r"|us(?:e|ing)\s+(?:the\s+)?(?:web|internet|google|browser|a\s+search\s+engine|a\s+browser))"
)
_NET = r"(?:the\s+|any\s+)?(?:internet|web|web\s+search|google)(?:\s+(?:access|connection))?"
_KNOW = r"(?:from\s+(?:your\s+)?(?:own\s+)?memory|(?:from\s+)?what\s+you\s+(?:already\s+)?know|off\s+the\s+top\s+of\s+your\s+head)"
_OWN_HEAD = r"us(?:e|ing)\s+(?:only\s+)?(?:your\s+(?:own\s+)?(?:knowledge|memory|brain|head)|what\s+you\s+(?:already\s+)?know)"
_ANSWER = r"(?:(?:please|just|and|but|only)[\s,]+)*(?:answer|do|say|tell\s+me|explain|run|stay|work)(?:\s+(?:me|" + _THIS + r"))?(?:\s+(?:question))?"
_SOFT = r"(?:(?:please|just|and|but|so|ok|okay|thanks|now|then)[\s,]+)*"
# Orders that are clear by themselves, and those that need a pause beside them: "which apps don't use the internet".
_CLEAR = rf"(?:{_USE}\s+{_AI}|{_SOFT}{_OWN_HEAD}|{_SOFT}without\s+{_LOOK})"
_PAUSED = (
    rf"(?:{_SOFT}(?:do\s+not|don'?t|never|no\s+need\s+to)\s+(?:you\s+)?{_LOOK}|{_SOFT}no\s+(?:{_NET}|look(?:ing)?[\s-]?(?:it\s+)?ups?|(?:web\s+)?search(?:es|ing)?|googling)(?!\w)"
    rf"|{_SOFT}(?:{_ANSWER}\s+)?(?:{_KNOW}|locally|offline|without\s+{_NET})|{_SOFT}{_AI}(?:\s+only)?|{_SOFT}use\s+local(?:ly)?)"
)
_MORE = r"(?:[\s,]+(?:please|only|instead|thanks|thank\s+you|for\s+(?:me|" + _THIS + r")|to\s+answer(?:\s+" + _THIS + r")?|this\s+time|here|again|(?:and\s+)?not\s+" + _NET + r"))*"
_GAP = r"(?:\s*[,.:;!?\u2013\u2014-]+\s+)"  # and not "fake:offline"
# What stands between "use local AI" and the question.
_THEN = r"(?:(?:and|to|then|uh+|um+|so|please|just|but|now|for)[\s,]+)*"
_FIRST = re.compile(rf"^(?:{_CLEAR}|{_PAUSED}){_MORE}(?:{_GAP}|\s+(?=\S)|[\s.!?]*$)", re.I)
_LAST_PAUSED = re.compile(rf"(?:{_GAP}|\s+(?=(?:and|but|please|just)\s))(?:{_CLEAR}|{_PAUSED}){_MORE}[\s.!?]*$", re.I)
_LAST = re.compile(rf"\s+(?:{_CLEAR}){_MORE}[\s.!?]*$", re.I)
_LAST_KNOW = re.compile(r"\s+from\s+(?:your\s+)?(?:own\s+)?memory[\s.!?]*$", re.I)
# After the order without a pause: an order's own words, or how a request begins. "Use local AI models in my report" is none.
_BEGINS = re.compile(
    r"^(?:(?:and|to|then|for|so|please|just|but|now|uh+|um+|about|if|whether)\b|(?:who|what|when|where|which|why|how|whose|whom)(?:'?s|'?re|'?d)?\b|(?:is|are|was|were|does|do|did|can|could|will|would|has|have|should|answer|tell|explain|give|define|describe|name|list|translate|write|summari[sz]e|solve|calculate|convert|compare|suggest)\b)",
    re.I,
)
_LET = re.compile(rf"^{_SOFT}(?:let|have|get|ask|tell)\s+{_AI}(?:\s*,)?\s+(?:to\s+)?(?:(?:answer|handle|do|try)(?:\s+{_THIS})?(?=\s*[,.:;?!-]|\s*$)\s*[,.:;?!-]*\s*)?", re.I)
_NEGATED = re.compile(rf"\b(?:don'?t|do\s+not|not|never|stop|without|instead\s+of|rather\s+than)\s+(?:(?:use|using|ask|asking|with)\s+)?{_AI}", re.I)
_USES_LOOKUP = re.compile(r"\buse\s+(?:the\s+)?(?:hidden\s+)?look[\s-]?up\b", re.I)
# How one uses such a model, or where it runs: the words belong to the question.
_ABOUT_AI = re.compile(
    r"^(?:how\s+(?:do|can|would|should|could|to)\b.{0,60}\b(?:summari[sz]e|write|translate|code|program|generate|transcribe|build|run|set\s?up|chat|create|edit|analy[sz]e|automate|train|search|organi[sz]e|draft|make|start|begin|work|use|get|connect|download|install|develop|protect|save)\b"
    r"|(?:what|which)\s+(?:can|could|should|do|does|are|is)\b.{0,40}\b(?:do|happens?|wrong|benefits?|advantages?|risks?|point|way|like|get|better|best|possible|difference|problems?|apps?|tools?|programs?)$"
    r"|(?:should|can|could|may|do|did|must|am|are|is|will|would)\s+(?:i|we|you|it|people|anyone|there|they)\b.{0,40}$)"
    r"|\b(?:phones?|laptops?|computers?|macs?|apps?|browsers?|devices?|cameras?|robots?|cars?|tablets?|software|programs?|pcs?|glasses|come|comes|works?|ships?|compatible|deal|experience|problems?|people|compan(?:y|ies)|best|start|by|of|about|for|than|like|and|or|is|are|not|to|i|we|you|they|it|people|anyone)$",
    re.I,
)
_EXPLAINS = re.compile(r"^(?:explain|describe|define|teach|tell\s+me)\b", re.I)  # "explain how a jet engine works using local AI"
# "Tell me without going online what a haiku is."
_MIDDLE = re.compile(rf"^(?:tell\s+me|answer|explain|say)[\s,]+(?:{_CLEAR}|{_SOFT}(?:{_KNOW}|locally|offline|without\s+{_NET}))[\s,]+(?=(?:who|what|when|where|which|why|how|whose|if|whether|about)\b)", re.I)
_STORED = re.compile(r"\b(?:delete|remove|erase|clear|recover|restore|free|load|draw|play|recite|read|save|store|wipe|copy|move|lost)\b|^how\s+(?:do|can|to)\b", re.I)  # "delete photos from memory"
_NO_LINE = re.compile(rf"^{_SOFT}(?:no|without)\s+{_NET}", re.I)
_TO_MEND = re.compile(r"\b(?:fix|wi-?fi|router|modem|connect\w*|reconnect|help|internet|(?:what|why)\s+(?:do|should|can|is|does)\s+(?:i\s+do|it|that|this))\b", re.I)  # "no internet, how do I fix it"
_SWITCH = re.compile(rf"^{_SOFT}(?:always\s+|from\s+now\s+on[\s,]+)(?:use|using)\s+{_AI}|^{_SOFT}use\s+{_AI}{_MORE}\s+(?:from\s+now\s+on|every\s+time|by\s+default|for\s+everything|always)[\s.!]*$|^{_SOFT}(?:switch|change)\s+to\s+{_AI}[\s.!]*$", re.I)
# Nothing is left to answer.
_NOTHING = re.compile(rf"^(?:(?:just|please|then|and|so|now|again|instead|no|answer|tell\s+me|say|do|try|{_THIS}|for|again|the\s+answer|i\s+said|me|can\s+you|with|question)[\s,.!?]*)*$", re.I)

# ------------------------------------------------------------------ what is left
_ANSWERS = re.compile(r"^(?:(?:please|just|then|and|to|so|now|uh+|um+)[\s,]+)*(?:answer\s+(?:" + _THIS + r"\s*)?(?:question)?[\s,:.]+|(?:help\s+me\s+)?(?:find\s+out|figure\s+out)\s+)", re.I)
_TELL = re.compile(r"^(?:tell|inform)\s+me\s+(?!a\b|an\b|some\b|about\b|something\b)|^let\s+me\s+know\s+", re.I)
_LOOK_VERB = re.compile(r"^(?:look\s+up|search\s+up|search\s+for|google|look\s+for)\s+(?=\S)", re.I)
_SAYS_WHERE = re.compile(r"\b(?:on|in)\s+(?:google|youtube|safari|chrome|zen|the\s+browser|firefox|amazon|reddit|wikipedia)\b|^search\s+(?:google|youtube|the\s+web)\b", re.I)
_HERE = re.compile(
    r"\b(?:this|these|that|those|the)\s+(?:\w+\s+)?(?:page|tab|window|screen|file|folder|document|doc|note|e-?mail|message|pictures?|photo|image|site|website|article|error|code|paragraph|sentence|text|button|menu|video|clip|pdf|slide|spreadsheet|table|form|quiz|exam|selection|chat|conversation|thread|post|comments?)\b(?!\s+(?:of|in|for)\s+(?:a|the)\s+(?:world|war))"
    r"|\b(?:summari[sz]e|explain|translate|read|rewrite|fix|describe|solve|answer)\s+(?:this|that|these|it)\b|\bthis\s*[?.!]*$|\bon\s+(?:my|the)\s+(?:screen|display|monitor|desktop)\b|\bin\s+front\s+of\s+me\b|\b(?:here|selected|highlighted|clipboard)\b"
    r"|\bmy\s+(?:\w+\s+)?(?:screen|calendar|notes?|e-?mails?|inbox|messages?|texts?|files?|folders?|downloads?|desktop|documents?|reminders?|clipboard|tabs?|homework|essay|spreadsheet|photos?)\b"
    r"|\b(?:question|problem|exercise)\s+(?:number\s+)?\d+\b",
    re.I,
)
# Asked of the model itself, though it begins like an order.
_WORDS = re.compile(
    r"^(?:(?:write|make|create|compose|come\s+up\s+with|think\s+of|give|draft|generate|tell|suggest|recommend|list|name|brainstorm)\s+(?:me\s+|up\s+)?(?:(?:a|an|some|one|two|three|four|five|six|ten|\d+|the)\s+)?(?:\w+\s+){0,3}?"
    r"(?:haikus?|poems?|jokes?|riddles?|rhymes?|limericks?|stor(?:y|ies)|ideas?|names?|sentences?|slogans?|titles?|examples?|synonyms?|captions?|facts?|recipes?|tips|reasons?|gases|countries|words?|quotes?|lyrics|song)\b"
    r"|(?:translate|define|explain|describe|compare|convert|calculate|solve|spell|teach|list|name|give|suggest|recommend|about|tell\s+me)\b)",
    re.I,
)
_INTO = re.compile(r"\b(?:in|into|to|with|as)\s+(?:a\s+|an\s+|the\s+|my\s+)?(?:new\s+)?(?:word|(?:google\s+)?docs?|document|notes?|pages|powerpoint|excel|sheets|slides|spreadsheet|file|e-?mail|message)\b", re.I)
_QUESTION = re.compile(r"^(?:who|what|when|where|which|why|how|whose|whom|is|are|was|were|does|do|did|can|could|will|would|has|have|should|am)(?:'?s|'?re|'?d)?\b", re.I)


@dataclass(frozen=True)
class Local:
    rest: str = ""
    kind: str = "question"  # question | work | again | always

    @property
    def work(self) -> bool:
        return self.kind == "work"


def _clean(rest: str) -> str:
    return re.sub(r"\s+", " ", rest).strip(" ,;:.!\u2013\u2014-").strip()


def _without(text: str) -> tuple[str, bool] | None:
    """(the request without the order, whether that forbids and no more). None when nobody gave such an order."""
    lead = lookup_asks._LEAD.match(text)
    said = text[lead.end() :] if lead else text  # "can you", "hey"
    if m := _LET.match(said):
        rest = said[m.end() :]
        if m[0].rstrip().endswith((",", ".", ":", ";", "?", "!", "-")) or not rest or _BEGINS.match(rest) or re.match(r"about\b", rest, re.I) or _WORDS.match(rest):
            return rest, False
    if m := _MIDDLE.match(said):
        return said[m.end() :], False
    if m := _FIRST.match(said):
        rest, paused = said[m.end() :], bool(re.search(r"[,.:;!?\u2013\u2014-]\s*$", m[0]))
        clear = re.match(_CLEAR, said, re.I) is not None
        if _NO_LINE.match(said) and _TO_MEND.search(rest):
            return None
        # "Offline who wrote Hamlet", "stay offline and tell me ...", but not "offline games".
        asks = _QUESTION.match(rest) or re.match(r"(?:and|just|but)\s+(?:just\s+)?(?:tell|answer|explain|say)\b", rest, re.I)
        if not rest or paused or asks or clear and (_BEGINS.match(rest) or _WORDS.match(rest) or lookup_asks._ORDER.match(rest)):
            only = not clear and re.match(rf"^{_SOFT}(?:do\s+not|don'?t|never|no)\b", said, re.I) is not None
            return re.sub(rf"^{_THEN}", "", rest, flags=re.I), only
    for rx in (_LAST_PAUSED, _LAST, _LAST_KNOW):
        if not (m := rx.search(said)) or not m.start():
            continue
        rest = said[: m.start()]
        about_ai = _ABOUT_AI.search(rest) and not _EXPLAINS.match(rest)
        if rx is _LAST_PAUSED and re.match(rf"{_GAP}|\s+(?:and|but|please|just)\s", m[0], re.I) and not (m[0].lstrip()[:1].isalpha() and about_ai):
            mark = re.match(r"\s*([?])", m[0])
            return rest + (mark[1] if mark else ""), False
        if rx is _LAST and not about_ai or rx is _LAST_KNOW and not _STORED.search(rest) and _QUESTION.match(_TELL.sub("", rest)):
            return rest, False
    return None


def asked(text: str) -> Local | None:
    text = " ".join(text.replace("\u2019", "'").split())
    if not text or len(text) > 1500 or _NEGATED.search(text) or _USES_LOOKUP.search(text):
        return None
    if _SWITCH.match(text):
        return Local(kind="always")
    if (found := _without(text)) is None or len(text.split()) < 2:  # "offline"
        return None
    rest, only_forbids = found
    twice = _without(_clean(rest)) if rest else None  # "use your own knowledge, don't look it up"
    if twice is not None:
        rest = twice[0]
    rest = _ANSWERS.sub("", re.sub(rf"^{_THEN}", "", rest.strip(), flags=re.I))
    rest = _clean(rest)
    if _NOTHING.match(rest):
        return None if only_forbids and not rest else Local(kind="again")  # "don't look it up": nothing is asked for
    if _SAYS_WHERE.search(rest):
        return None  # "use local AI and search Google for ...": they name the place themselves
    if _HERE.search(rest):
        return Local(_TELL.sub("", rest), "work")
    plain = _LOOK_VERB.sub("", _TELL.sub("", rest))
    if _INTO.search(plain) and lookup_asks._ORDER.match(plain):
        return Local(rest, "work")
    if _QUESTION.match(plain) or _WORDS.match(plain) or rest.endswith("?") or not lookup_asks._ORDER.match(plain):
        return Local(re.sub(r"^tell me (?=about\b)", "", plain, flags=re.I))
    return Local(rest, "work")


# ------------------------------------------------------------------ what memory is worth
# Of this very day: no model has it. What is newest, who holds an office and what things cost it can have, only old.
_SLOW = re.compile(r"\b(?:the\s+)?(?:latest|newest|most\s+recent|prices?|costs?|on\s+sale|this\s+year|last\s+year)\b", re.I)
_LIVE = re.compile(r"\b(?:stock|share|bitcoin|crypto\w*|gas|gold|oil|ticket|flight)\s+prices?\b|\bprices?\s+(?:of|for)\s+(?:bitcoin|gas|gold|oil|stocks?)\b|\b(?:right\s+now|today|tonight|tomorrow|yesterday|currently\s+playing)\b", re.I)
_LIVE_WORDS = re.compile(r"\b(?:weather|forecast|news|headlines|scores?|prices?|showtimes?|traffic)\b", re.I)
_DAY = re.compile(r"\b(?:today|tonight|tomorrow|this\s+(?:week|weekend|month|season)|right\s+now)\b", re.I)
_CLOCK = re.compile(r"^(?:what(?:'s| is)?\s+)?(?:the\s+)?(?:current\s+)?(?:time|date|day|month|year)(?:\s+(?:it\s+is|is\s+it|is\s+today|is\s+it\s+today|today|right\s+now|now))*\W*$|^what\s+(?:day|date|time|year|month)\s+is\s+(?:it|today)\b", re.I)
_DRIFTS = re.compile(
    r"\b(?:population|how many people live|gdp|net worth|richest|wealthiest|minimum wage|(?:interest|tax|inflation|unemployment) rates?|subscribers|followers|best[- ]selling|tallest building|(?:world |the )records?|most (?:popular|followed|subscribed|expensive|viewed|watched))\b"
    r"|\bwho(?:'s| is| are)? (?:the )?(?:king|queen|pope|head|leader|owner|boss|monarch|chairman|speaker)\b|\bwho (?:runs|leads|owns|heads)\b",
    re.I,
)
_YEAR = re.compile(r"\b(?:1\d{3}|20[01]\d|202[0-4])s?\b")


def of_the_clock(question: str) -> bool:
    """What this Mac itself knows: the time and the date."""
    return bool(_CLOCK.match(question.strip()))


def words_wanted(question: str) -> bool:
    """A text of the model's own (a joke, a translation, ideas), and no fact that it could have wrong."""
    if re.match(r"(?:tell|give|sing)\s+(?:me|us)\s+(?:a|an|another|some|one)\s+(?:\w+\s+){0,2}(?:jokes?|riddles?|stor(?:y|ies)|poems?|puns?|haikus?|limericks?|ideas?|tips?|compliments?)\b", question, re.I):
        return True
    return bool(_WORDS.match(question)) and not _QUESTION.match(question) and not re.match(r"(?:explain|describe|define|about|tell\s+me|list|name)\b", question, re.I)


def only_today(question: str) -> bool:
    """Weather, news, scores, what a share costs: nobody has it in memory."""
    if of_the_clock(question):
        return False
    if words_wanted(question) or re.search(r"\b(?:best|top|good|most)\b", question, re.I) and not _LIVE_WORDS.search(question):
        question = _DAY.sub(" ", question)  # "a movie for tonight", "the best phone right now"
    return bool(_LIVE.search(question)) and lookup_asks.current(question) or known.only_online(_SLOW.sub(" ", question))


def can_change(question: str) -> bool:
    """Right when the model learned it, and perhaps not any more: an office, a price, the newest of something."""
    if of_the_clock(question) or words_wanted(question) or _YEAR.search(question):
        return False
    return lookup_asks.current(question) or from_memory.looked_up(question) or bool(_DRIFTS.search(question))


def the_question(said: str) -> str:
    """The question in an earlier request, without "look up" or this order; "" when it was none."""
    before, said = said, lookup.without_the_order(lookup_asks.uses(said) or said)
    if (found := asked(said)) is not None:
        said = found.rest
    said = _TELL.sub("", lookup_asks.plain(said))
    ordered = lookup_asks.asked(before) and not re.search(r"\b(?:my|our)\b", said, re.I)  # "look up the weather in Chicago"
    return said if said and not _HERE.search(said) and (ordered or _QUESTION.match(said) or _WORDS.match(said) or lookup_asks.current(said)) else ""
