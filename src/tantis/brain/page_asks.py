"""What is asked about the page or document in front, answered from its text: "summarize this page", "how long can they hold their
breath according to this article", "find the word whiskers on this page".

29 December, live in Zen: the summary was of the part on the screen (11 s, and one line of it was wrong), the question scrolled ten
times and gave up, and the word was "Found: Freddie Mercury". The text of the whole page can be had from the app in front, so nothing is
scrolled and no picture is read. Every sentence of an answer is checked against that text (lookup.checked_answer).

  asked(text)                    what it is, or None: something else, or about a video, a button or an exam
  answer(provider, ask, texts)   the words for the user, "" when the page has too little text
"""

import re
from dataclasses import dataclass

from ..wordings import without_ums
from . import noted
from .sources import stems
from .look import _ask
from .lookup import checked_answer

MOST = 9000  # letters of the page that go to the small model at once
PARTS = 3  # of a long page, one after another, until one has the answer

_NOUN = r"(?:web\s?page|page|article|web\s?site|site|blog\s+post|blog|post|story|document|doc|pdf|e-?mail|paper|text|recipe|essay|letter|report|study|section|passage|content|piece|review|write-?up|news\s+(?:story|report|article)|reading|material|manual|guide|chapter|book|paragraph|tab|screen)s?"
_WHICH = r"(?:(?:open|current|whole|entire|full|web|news|wikipedia|online|long|particular|specific|same|first|last|second|next|main|written|short|research|lengthy|huge|giant)\s+)*"
_ON = r"(?:\s+(?:here|right\s+here|that\s+is\s+open|that's\s+open|open(?:\s+right\s+now)?|(?:that\s+)?i(?:'m|\s+am)\s+(?:on|reading|viewing|looking\s+at)|i\s+have\s+open|in\s+front\s+of\s+me|on\s+(?:my|the)\s+screen|right\s+now))?"
_PAGE = rf"(?:(?:this|the|that|my|these)\s+{_WHICH}{_NOUN}{_ON})"
_THIS = rf"(?:(?:all\s+(?:of\s+)?)?(?:{_PAGE}|(?:this|that|the)\s+(?:whole\s+)?(?:thing|stuff|one)(?:\s+here)?{_ON}|this(?:\s+(?:for\s+me|here))?|it(?:\s+all)?|everything(?:\s+here)?|what\s+(?:i(?:'m|\s+am)\s+(?:reading|looking\s+at|viewing)|(?:is|it\s+says)\s+(?:on\s+)?(?:here|{_PAGE}))|what's\s+(?:on\s+)?(?:here|{_PAGE})|(?:the\s+)?(?:content|text|information|info|main\s+(?:stuff|idea|parts?))s?\s+(?:here|(?:of|on|in|from)\s+(?:{_PAGE}|this|here))|here))"
# Spoken before it, and nothing of what is wanted.
_LEAD = re.compile(
    r"^(?:(?:um+|uh+|er+|so|like|well|wait|okay|ok|hey|yo|alright|now|and|please|just|quickly|briefly|quick|actually|tantis|bro|dude|man|sorry|oh|hmm|kindly|go\s+ahead\s+and|real\s+quick)\b[\s,]*"
    r"|(?:can|could|would|will)\s+(?:you|u|ya)\s+(?:mind\s+|be\s+able\s+to\s+|possibly\s+|maybe\s+|just\s+|please\s+|like\s+)*|(?:is\s+it\s+possible|are\s+you\s+able|would\s+it\s+be\s+possible)\s+(?:for\s+you\s+)?to\s+"
    r"|i(?:'d|\s+would)?\s+(?:want|need|like|love)\s+(?:for\s+)?(?:you\s+)?to\s+|i(?:'d|\s+would)?\s+(?:want|need|like)\s+(?=(?:a|an|the)\b)|help\s+me\s+(?:to\s+)?|let's\s+|can\s+i\s+(?:get|have|see)\s+|let\s+me\s+(?:get|have|see)\s+)+", re.I
)
_TAIL = re.compile(r"[\s,]*\b(?:please|for\s+me|thanks|thank\s+you|real\s+quick|quickly|if\s+(?:you\s+can|possible|that's\s+ok(?:ay)?)|anyway|though|then|right\s+now|bro|dude|man|if\s+it\s+(?:says|does)(?:\s+so)?|at\s+all|exactly)$", re.I)
_TELL = r"(?:(?:(?:tell|show|give)\s+me|telling\s+me|let\s+me\s+know|letting\s+me\s+know|explain(?:ing)?|clarify(?:ing)?|describe|find\s+out|figure\s+out|check|checking|see|seeing|verify|confirm|look|identify|say|find(?=\s+(?:if|whether)))(?:\s+(?:to\s+me|for\s+me|and\s+(?:tell\s+me|see|let\s+me\s+know)))?)"
_KIND = r"(?:summary|overview|rundown|run-?through|gist|recap|tl;?\s?dr|main\s+(?:points?|ideas?|takeaways?|topics?|themes?|messages?|arguments?|parts?|stuff)|key\s+(?:points?|ideas?|takeaways?|facts?|details?|parts?)|highlights?|takeaways?|(?:short|quick|simple|brief)\s+version|essence|cliff\s?notes|(?:big|general|basic|main|core)\s+(?:ideas?|picture|deal|subject|contents?|topic)|lowdown|vibes?|bottom\s+line|primary\s+(?:arguments?|points?)|bullet\s+points|breakdown|synopsis|core\s+(?:message|idea)|(?:most\s+)?important\s+(?:parts?|points?|stuff|things?|bits?))"
_HOW = r"(?P<how>[\s,]+(?:(?:in|into|to|as|with|using|for|but|keep(?:ing)?|make|making|like|so|under|at)\s+.{1,70}|(?:very|really|super)\s+\w+|(?:simply|briefly|shortly|quickly)))?"
_SUM = r"(?:summari[sz](?:e|ing)|sum(?:ming)?\s+up|recap(?:ping)?|condens(?:e|ing)|shorten(?:ing)?|boil(?:ing)?\s+down|break(?:ing)?\s+down|wrap\s+up|outline|digest|simplify|skim|distill|summary)"
_SUMMARY = [
    re.compile(rf"{_SUM}\s+{_THIS}{_HOW}", re.I),
    re.compile(rf"(?:sum|wrap|break|boil)\s+(?:this|it|{_PAGE})\s+(?:up|down){_HOW}", re.I),
    re.compile(rf"summari[sz](?:e|ing)(?=[\s,]+(?:in|into|using|with|as|briefly|simply|quickly|very)\b){_HOW}", re.I),
    re.compile(rf"(?:use|using|in|with)\s+(?P<how>.{{3,40}}?)\s+(?:to\s+)?{_SUM}(?:\s+{_THIS})?", re.I),
    re.compile(rf"(?:(?:give|get|write|make|show|read|tell|provide|create|list|pull\s+out|extract|find|identify|explain|what(?:'s|\s+is|\s+are|\s+were)|{_TELL})\s+)?(?:me\s+)?(?:with\s+)?(?:what\s+)?(?:(?:a|an|the|some|just|all|any)\s+)*(?:(?!of\b|about\b|on\b)[\w-]+\s+){{0,4}}?{_KIND}(?:\s+(?:is|are))?(?:\s+(?:of|from|in|on|about|for|behind)\s+{_THIS}|\s+here)?{_HOW}", re.I),
    re.compile(rf"(?:{_TELL}\s+)?what(?:'s|\s+is)?\s+{_THIS}\s+(?:(?:is|are|all|mainly|mostly|really|actually|even|basically|just|generally|trying\s+to)\s+)*(?:about|saying|talking\s+about|discussing|on\s+about|say|explaining|covering|covers|says|discusses){_HOW}", re.I),
    re.compile(rf"(?:{_TELL}\s+)?what\s+does\s+{_THIS}\s+(?:even\s+|actually\s+|mainly\s+)?(?:say|talk\s+about|cover|tell\s+me|discuss)|what\s+(?:am\s+i\s+(?:reading|looking\s+at)|did\s+i\s+just\s+read)", re.I),
    re.compile(rf"(?:explain|describe)\s+{_PAGE}(?=[\s,]+(?:to\s+me|in|like|simply|briefly|using|with|as|so)\b|$){_HOW}", re.I),
    re.compile(rf"(?:what(?:'s|\s+is)?\s+the\s+point|the\s+point)\s+of\s+{_PAGE}", re.I),
    re.compile(rf"(?:explain|describe)\s+{_THIS}\s+(?P<how>in\s+(?:about\s+)?(?:\w+\s+)?(?:sentences?|bullet\s+points|bullets|lines|words))", re.I),
    re.compile(rf"(?P<how>(?:\w+|a\s+few)\s+(?:sentences|bullet\s+points|bullets|lines))\s+(?:summarizing|about|on|for)\s+{_PAGE}", re.I),
    re.compile(rf"what(?:'s|\s+is)\s+{_THIS}\s+supposed\s+to\s+be\s+about", re.I),
    re.compile(rf"tl;?\s?dr(?:\s+(?:of\s+)?{_THIS})?", re.I),
]  # fmt: skip
_TELLS = r"(?:say|mention|explain|tell|list|talk|discuss|describe|include|specify|state|cover|address|define|provide|claim|argue|conclude|recommend|suggest|explore|refer|give|bring\s+up|touch\s+on|contain|have|show|note|indicate|compare|report|think|warn|name|cite)(?:s|es|ing)?"
_ASKS = r"(?:who|whose|what|when|which|why|how|where|is|are|was|were|does|do|did|can|could|has|have|had|will|should|if|whether)(?:'s|'re)?\b"
_AT = rf"(?:according\s+to|on|in|from|based\s+on|per|within|of|by)\s+(?:{_PAGE}|here\b)"
_QUESTION = [
    re.compile(rf"(?:{_TELL}\s+)?(?:when|who|where|what\s+(?:day|date|year)|what(?:'s|\s+is)\s+the\s+date|the\s+date|by\s+whom)\s+(?:(?:was|is|were|did|wrote|published|made|posted)\s+)?{_PAGE}(?:\s+(?:was|is|were|been|last|first|get|got|published|written|updated|posted|made|created|from|by|come|out|at|on))*", re.I),
    re.compile(rf"(?:{_TELL}\s+)?(?:who(?:'s|\s+is|\s+was|\s+are)?|the)\s+(?:the\s+)?(?:authors?|writers?|publishers?)(?:\s+(?:of|is|behind|for)(?:\s+{_THIS})?)?", re.I),
    re.compile(rf"(?:{_SUM}|{_TELL})\s+what\s+(?:{_PAGE}|this|it)\s+{_TELLS}\s+(?:about|on|regarding)\s+.{{2,150}}", re.I),
    re.compile(rf"(?:{_TELL}\s+)?(?:(?:if|whether)\s+)?(?:is|are)?\s*(?:there\s+(?:is\s+|are\s+)?)?(?:any|some|a)\s*(?:thing|mentions?|info(?:rmation)?|details?|words?|section|part|parts|sections|paragraph|talk|discussion|references?|data|facts?|numbers|statistics|note)?\s+(?:(?:in|on)\s+(?:{_PAGE}|here)\s+)?(?:about|of|on|regarding|discussing|covering|explaining|to)\s+.{{2,150}}", re.I),
    re.compile(rf"(?:{_TELL}\s+)?{_ASKS}.{{3,200}}?[\s,]+(?:{_AT})(?:\s+.{{1,60}})?", re.I),
    re.compile(rf"(?:according\s+to|based\s+on|from|in|per|on)\s+{_PAGE}[\s,]+{_ASKS}.{{4,200}}", re.I),
    re.compile(rf"(?:{_TELL}\s+)?(?:if|whether|what|where|how|why|who|when|which|does|do|did|is)\s+(?:.{{0,40}}?\s)?(?:{_PAGE}|this|it|the\s+(?:author|writer))\s+(?:(?:actually|even|also|ever|really|specifically|explicitly)\s+)*{_TELLS}\b.{{0,200}}", re.I),
    re.compile(rf"what(?:'s|\s+is|\s+are|\s+was)?\s+(?:{_PAGE}|it|this|the\s+author)\s+(?:is\s+)?{_TELLS}\b.{{3,200}}", re.I),
    re.compile(rf"(?:is|are)\s+(?:{_PAGE}|it|this)\s+(?:saying|claiming|suggesting|telling|arguing)\b.{{3,200}}", re.I),
    re.compile(rf"(?:is|are|was|were)\s+(?:there\s+)?.{{3,120}}\s(?:mentioned|listed|stated|given|provided|included|discussed|explained|described|covered|noted|specified)(?:\s+(?:{_AT}|here|anywhere|somewhere))?", re.I),
    re.compile(rf"(?:what|who|when|which|where|how\s+(?:much|many))\b.{{3,120}}\s(?:mentioned|listed|stated|given|discussed|described|specified)(?:\s+(?:{_AT}|here))?", re.I),
    re.compile(rf"(?:read|check|look\s+(?:at|through)|search|scan)\s+{_PAGE}\s+(?:and|to)\s+(?:tell\s+me|find\s+out|see|let\s+me\s+know)\s+{_ASKS}.{{4,200}}", re.I),
    re.compile(rf"(?:{_TELL}|find|list|name|pull\s+(?:out|up)|extract|get|give)\s+(?:me\s+)?(?:the|all|any|every|each)\s+.{{3,120}}?\s(?:(?:mentioned|presented|listed|given|discussed|used|described|stated|provided)\s+)?(?:on|in|from|of|by)\s+{_PAGE}", re.I),
]  # fmt: skip
# To be seen, pressed or solved there, not read; or done somewhere else.
_SAYS = re.compile(r"\b(?:say|says|mentions?|talks?|discuss(?:es)?|covers?|explains?|discussing)\b|\bmention\s+of\b|\b(?:in|on)\s+here\b|\banything\b", re.I)
_SEEN = re.compile(
    r"\b(?:buttons?|links?|menus?|icons?|click|press|scroll|tap|pictures?|images?|photos?|videos?|colou?rs?|fonts?|forms?|fields?|box(?:es)?|quiz|exam|tests?|questions?|ads?|footers?|logo|sign\s+(?:in|up)|log\s+in|download|cart|checkout|typos?|spelling|grammar|comments?|charts?|graphs?|diagrams?|figure|map|channel|playlist|song|movie|e-?mails|inbox|meeting|chat|messages?)\b"
    r"|\b(?:how|where|what)\s+(?:do|can|should|would|could)\s+i\b|^(?:is|are)\s+there\b(?!.*\b(?:mentioned|provided|listed|given|included|article|text|document|report|study|here|about|mention|page)\b)|\bmy\s+(?:computer|mac|files?|folder|desktop|downloads)\b", re.I
)
_QUOTED = r"[\"\u201c'\u2018](?P<q>[^\"\u201d]{1,60}?)[\"\u201d'\u2019]"
_WORD = r"(?:(?:the|a|any|every|each)\s+)?(?:(?:exact|specific|single)\s+)?(?:words?|phrases?|term|text|name|string|keyword)"
_NAMED = rf"(?:{_WORD}\s+(?:(?:of|for|called|that\s+says|saying)\s+(?=[\"\u201c'\u2018]))?(?:{_QUOTED}|(?P<w>.+?))|{_QUOTED.replace('?P<q>', '?P<q2>')})"
_IS_AT = r"(?:\s+(?:(?:is|are|was|gets?|being)\s+)?(?:mentioned|appears?|appearing|used|written|located|found|shows?\s+up|showing\s+up|comes?\s+up|occurs?|said|exists?|there|hiding|listed|stands?|is|at))*"
_WHERE = rf"(?:\s+(?:(?:anywhere|somewhere|everywhere)\s+)?(?:(?:on|in|within|inside|across|throughout|from)\s+(?:{_PAGE}|this|here|it)|here|anywhere|somewhere|at\s+all))*"
_LOOK = r"(?:find|search(?:ing)?(?:\s+(?:for|up))?|look\s+up|pick\s+out|look(?:ing)?\s+for|locate|locating|highlight|spot|point\s+out|pinpoint|track\s+down|show\s+me|scroll\s+to|jump\s+to|go\s+to|take\s+me\s+to|seek(?:\s+out)?|detect|identify|check\s+for|scan\s+for|hunt\s+(?:down|for)|look)"
_COUNT = r"(?:how\s+(?:many\s+times|often|frequently)|(?:the\s+)?(?:number|count|total)\s+of\s+(?:times|occurrences|instances)(?:\s+of)?)"
_FIND = [
    re.compile(rf"(?:{_TELL}\s+)?{_LOOK}\s+(?:me\s+)?(?:(?:where|if|whether|every\s+(?:time|place|instance\s+of|mention\s+of|occurrence\s+of|spot)|all\s+(?:the\s+)?(?:places|spots|instances|occurrences|mentions)(?:\s+(?:where|of))?|the\s+(?:part|place|spot|location|locations|section|line)s?(?:\s+(?:where|with|that\s+(?:says|has)|of))?|(?:the\s+)?(?:instances|occurrences|mentions)\s+of)\s+)*(?:(?:it|{_PAGE})\s+(?:says?|mentions?|has)\s+)?{_NAMED}{_IS_AT}{_WHERE}", re.I),
    re.compile(rf"(?:{_LOOK}\s+)?(?:the\s+(?:part|place|spot|line)\s+)?where\s+(?:(?:it|{_PAGE})\s+(?:says?|mentions?|has)|(?:does|do)\s+(?:it|{_PAGE})\s+(?:say|mention))\s+(?:(?:{_WORD}\s+)?(?:{_QUOTED}|(?P<w>.+?))){_WHERE}", re.I),
    re.compile(rf"(?:{_TELL}\s+)?where(?:'s|\s+is|\s+are|\s+does|\s+did)?\s+{_NAMED}{_IS_AT}{_WHERE}", re.I),
    re.compile(rf"(?:search|check|scan|look\s+(?:in|through|on|over)|go\s+through)\s+{_PAGE}\s+for\s+(?:{_WORD}\s+)?(?:{_QUOTED}|(?P<w>.+))", re.I),
    re.compile(r"(?:do\s+(?:a\s+)?)?(?:cmd|command|control|ctrl)[\s+-]*f\s+(?:for\s+)?(?P<w>.+)", re.I),
    re.compile(rf"(?:{_TELL}\s+)?(?:if\s+|whether\s+)?(?:(?:does|is|are|do|has)\s+)?(?:there\s+)?{_NAMED}(?:\s+(?:is|are|mentioned|appears?|occurs?|exists?|used|shows?\s+up|comes?\s+up|there|written|included|present|in\s+there))+{_WHERE}", re.I),
    re.compile(rf"(?:does|is|are|do)\s+(?:there\s+)?{_NAMED}(?:\s+(?:on|in|within)\s+(?:{_PAGE}|this|here|it)|\s+(?:in\s+)?here)", re.I),
    re.compile(rf"(?:(?:{_TELL}|find|count)\s+)?{_COUNT}\s+(?:(?:does|do|is|can|did|are|you|it|there|{_PAGE}|the\s+author|i|see|find|say|says|has|have|was)\s+)*(?:{_NAMED}|(?P<w3>[\w'-]+)(?=\s+(?:is|appears?|shows?|comes?|gets?|occurs?|mentioned)\b)){_IS_AT}{_WHERE}", re.I),
    re.compile(rf"count\s+(?:up\s+)?(?:{_COUNT}\s+)?(?:how\s+many\s+)?(?:(?:the|all|every)\s+)*(?:(?:instances?|occurrences?|times|mentions?|uses?)\s+(?:of\s+)?)?{_NAMED}{_IS_AT}{_WHERE}", re.I),
]  # fmt: skip

_LOOSE = re.compile(rf"(?:find|search\s+for|look\s+for|look\s+up|locate|highlight|search|jump\s+to)\s+(?:me\s+)?(?P<w>\S+(?:\s\S+){{0,3}}?)\s+(?:on|in|within|inside)\s+{_PAGE}", re.I)


@dataclass(frozen=True)
class PageAsk:
    kind: str  # summary, question, find
    what: str = ""  # the question, the word, or how the summary is to be
    loose: bool = False  # "the refund policy": perhaps not its very words, and then it is looked for by eye
    named: bool = False  # it names the page or the article; else "this", or nothing: on a page with a video it is of that


_THEN = re.compile(
    r"\b(?:and|then)\s+(?:then\s+)?(?:open|send|e-?mail|text|save|click|type|put|write|paste|post|look|make|create|move|copy|play|share|read\s+it|add|export|print|upload|draft|translate|post|store|convert|drop|turn|stick|forward|message|attach|download)\b"
    r"|^(?:open|send|save|click|type|put|paste|go\s+back|copy|google|play|translate|(?:write|draft|compose)(?!\s+(?:me\s+)?(?:up\s+)?(?:a|an|the)\s+(?:[\w-]+\s+){0,4}(?:summary|overview|recap|rundown|synopsis)))\b|\b(?:look\s+it\s+up|google|on\s+the\s+(?:web|internet)|online|to\s+(?:my|the)\s+(?:notes?|clipboard|calendar)|(?:in|into)\s+(?:a|my|the|word|google)\s*(?:new\s+)?(?:notes?|docs?|word|e-?mail|text\s*edit|pages|file|slack|clipboard))\b", re.I,
)  # fmt: skip


def _plain(text: str) -> str:
    said = re.sub(r",(?!\d)", " ", without_ums(text.replace("\u2019", "'")))
    said = " ".join(re.sub(r"(?:(?<=^)|(?<=\s))(?:um+|uh+|er+)(?=\s|$)", " ", said, flags=re.I).split()).strip(" .?!")
    said = re.sub(r"\blike\s+(?=(?:where|the|how|what|is|if|in|find|of|on|about|a|any(?:thing)?)\b)", "", said, flags=re.I)
    for _ in range(4):
        said = _TAIL.sub("", _LEAD.sub("", said)).strip(" ,.?!")
    return said


def _word_of(m: re.Match) -> str:
    got = {k: v for k, v in m.groupdict().items() if v}
    word = (got.get("q") or got.get("q2") or got.get("w3") or got.get("w") or "").strip(" \"'\u201c\u201d\u2018.,?!")
    word = re.sub(r"^(?:like|um|uh)[\s,]+", "", word, flags=re.I)
    quoted = "q" in got or "q2" in got
    if not 0 < len(word) <= 60 or len(word.split()) > 7 or not quoted and re.match(r"(?:it|this|that|them|here|for|to|of|i|count|document|doc|file|from|in|on|which|who|means?)\b", word, re.I):
        return ""
    if not quoted and re.search(r"\b(?:mean(?:s|ing)?|spell(?:ed|ing)?|in\s+(?:spanish|french|german|english|latin|italian|japanese)|synonym|definition|pronounced?|come\s+from|originat\w+)\b", word, re.I):
        return ""
    return word


def asked(text: str) -> PageAsk | None:
    if len(text) > 300 or "\n" in text.strip():
        return None
    said = _plain(text)
    if _THEN.search(said) or re.search(r"\bmy\s+(?:e-?mails?|inbox|messages)\b", said, re.I):
        return None  # more is to be done with it, or somewhere else
    named = re.search(rf"\b{_PAGE}\b", said, re.I) is not None
    for rx in _FIND:
        if (m := rx.fullmatch(said)) and (word := _word_of(m)):
            return PageAsk("find", word, named=named)
    for rx in _SUMMARY:
        if m := rx.fullmatch(said):
            how = (m.groupdict().get("how") or "").strip(" ,")
            if re.match(r"(?:to|and)\s+(?:find|see|tell|check|learn|know)\b|for\s+(?:what|how|when|who|any)\b", how, re.I):
                return PageAsk("question", said[0].upper() + said[1:] + "?", named=named)
            return None if re.search(r"\b(?:videos?|meeting|chat|thread|e-?mails|messages|conversation|(?:in|into|to)\s+(?:\w+\s+)?(?:notes?|docs?|word|pages))\b", said, re.I) else PageAsk("summary", how, named=named)
    if not _SEEN.search(said):
        if (m := _LOOSE.fullmatch(said)) and not re.search(r"\b(?:that|who|which|and|or|to|with)\b", m["w"], re.I):
            return PageAsk("find", re.sub(r"^(?:like|the|a|an|any|some)\s+", "", m["w"], flags=re.I), True, named)
        for rx in _QUESTION:
            if rx.fullmatch(said):
                return PageAsk("question", said[0].upper() + said[1:] + "?", named=named)
    return None


SUMMARY = """This is the text of the page the user has open:
---
{text}
---
Summarize it{how}. {shape} Use only what the text says, and copy names and numbers exactly. Write nothing about the page itself, its menus or the user."""
SHAPE = "First one sentence that says what it is about. Then three to six lines that begin with \"- \", each one short sentence with something important."
QUESTION = """This is text from the page the user has open:
---
{text}
---
Question: {question}
Answer it from this text alone, in one or two short sentences, with the names and numbers as they stand there. If the text does not say it, reply with only NONE."""


def times(word: str, texts: list[str]) -> int:
    """How often the page has that word."""
    edge = lambda c: r"\b" if re.match(r"\w", c) else ""  # noqa: E731
    return len(re.findall(edge(word[0]) + re.escape(word) + edge(word[-1]), " ".join(texts), re.I))


def _begins(texts: list[str]) -> str:
    """The first part of the page as it is, and of a long one the first sentences from all over the rest."""
    whole = noted.substance(texts, "", 10**6).splitlines() or _lines(texts)  # a short page may have no long sentence
    text = "\n".join(whole)
    if len(text) <= MOST:
        return text
    out, size, i = [], 0, 0
    while i < len(whole) and size < MOST * 0.6:
        out.append(whole[i])
        size += len(whole[i]) + 1
        i += 1
    rest = whole[i:]
    room = max(1, int(MOST * 0.4 / (sum(map(len, rest)) / len(rest) + 1)))
    return "\n".join([*out, *rest[:: max(1, len(rest) // room)]])[:MOST]


def _lines(texts: list[str]) -> list[str]:
    """The page as it reads: a link in the middle of a sentence is a piece of its own, and belongs to it. Prices and dates stay."""
    out: list[str] = []
    for t in (" ".join(t.split()) for t in texts):
        if out and t and (re.match(r"[a-z,.;:)%]", t) or re.search(r"[a-z,;(]$", out[-1]) and len(out[-1]) > 40):
            out[-1] += ("" if re.match(r"[,.;:)%]", t) else " ") + t
        elif t and (not out or t != out[-1]):
            out.append(t)
    return out


def _parts(texts: list[str], question: str) -> list[str]:
    """What is most about the question first, then the page from its start."""
    lines = _lines(texts)
    whole = "\n".join(lines)
    if len(whole) <= MOST:
        return [whole]
    want, best, size = stems(question), set(), 0
    share = [len(want & stems(line)) for line in lines]
    for i in sorted((i for i, n in enumerate(share) if n), key=lambda i: (-share[i], i)):
        for j in (i, i + 1, i - 1):
            if 0 <= j < len(lines) and j not in best and size < MOST * 0.8:
                best.add(j)
                size += len(lines[j])
    out = ["\n".join(lines[i] for i in sorted(best))[:MOST]] if best else []
    part = ""
    for line in lines:
        if len(part) + len(line) > MOST:
            out.append(part)
            part = ""
        part += line + "\n"
    return [*out, part][:PARTS]


_STATES = r"(?:the|this) (?:provided |given )?(?:text|page|article|passage|document)(?: (?:also|explicitly|specifically|clearly))? (?:states?|says?|mentions?|notes?|explains?|indicates?|describes?|reports?|shows?)"
_LACKS = re.compile(r"\b(?:does not|doesn't|do not|did not|is no|are no|not) (?:\w+ ){0,2}?(?:mention|mentioned|say|state|stated|specify|specified|provide|provided|include|contain|give|given|name|explain|information|details?)\b", re.I)


def _plainer(said: str) -> str:
    """ "The text states that a rain cover is included" says it of the text, and the user asked about the thing; what it says is missing is no answer."""
    kept = [t for t in re.split(r"(?<=[.!?])\s+", said) if not _LACKS.search(t)]
    said = " ".join(kept)
    said = re.sub(r"\b(?:according to|based on) (?:the|this) (?:provided |given )?(?:text|page|article|passage|document),?\s*", "", said, flags=re.I)
    said = re.sub(rf"(^|[.!?]\s+|\bYes, ){_STATES} that\s+", r"\1", said, flags=re.I).strip()
    return said[:1].upper() + said[1:]


_YES_OR_NO = re.compile(r"(?:(?:tell me|let me know|check|see|find out|verify|confirm|look)\s+)?(?:if|whether|does|do|did|is|are|was|were|has|have|any)\b", re.I)
_MENTIONS = re.compile(r"\bmention(?:s|ed)?\s+(?:of\s+)?(?:the\s+|a\s+|an\s+|any\s+)?(?P<x>[\w'-]+(?:\s[\w'-]+){0,2}?)(?:\s+(?:in|on|anywhere|at all)\b.*)?\?*$", re.I)


async def answer(provider, ask: PageAsk, texts: list[str]) -> str:
    if ask.kind == "summary":
        if not (text := _begins(texts)):
            return ""
        said = await _ask(provider, SUMMARY.format(text=text, how=f" {ask.what}" if ask.what else "", shape="" if ask.what else SHAPE), None, 420, 25.0, lines=True)
        said = re.sub(r"^(\W*)(?:the|this) (?:provided |given )?(?:text|page|passage)\b", r"\1This page", said, flags=re.I)
        return checked_answer(said, "\n".join(texts), of_text=True)
    yes_no = _YES_OR_NO.match(ask.what) is not None
    if yes_no and (m := _MENTIONS.search(ask.what)) and (line := next((t for t in _lines(texts) if times(m["x"], [t]) and len(t.split()) > 4), "")):
        return f"Yes. It says: {line if len(line) < 260 else _around(line, m['x'])}"
    parts = _parts(texts, ask.what)
    for text in parts:
        said = await _ask(provider, QUESTION.format(text=text, question=ask.what), None, 160, 15.0, lines=True)
        if yes_no and re.match(r"\W*no\b(?!ne)", said, re.I) and _LACKS.search(said):
            continue  # "No, the text does not mention a boat. It only speaks of boots."
        if told := checked_answer(_plainer(said), f"{text}\n{ask.what}\nYes No", of_text=True):
            return told
    if not parts or not ask.named:
        return ""  # it is looked at
    return "No, this page does not say that." if yes_no else "I read this page, and it does not say. Say \u201clook it up\u201d and I search the web for it."


def _around(line: str, word: str) -> str:
    """The sentence of a long line that has the word."""
    return next((t for t in re.split(r"(?<=[.!?])\s+", line) if times(word, [t])), line)[:400]
