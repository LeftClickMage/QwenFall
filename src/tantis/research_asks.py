""" "Research black holes", "use websites to research black holes", "generate a research paper on black holes in Word".

26 December, the owner: "do both when I say research, and only do websites when I say to use websites", and "if I say generate a
research PAPER on this topic, go all out ... So if I say Word, type it up in Word". Three kinds of request, told apart by their words:

  page    Google's AI answer first, websites after it, a page of detail
  sites   websites alone (brain/sources.py counts them)
  paper   a whole research paper, in the app that is named

Only an order counts, never a word about research: "open my research paper", "find research papers on sleep", "how do I research a
company", "do some research on YouTube" and "research frogs and send it to Sam" are read as before, and so is every plain search.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace

from .doc_orders import restated
from .wordings import casual, plain_ask, trimmed, without_ums

MAX_CHARS = 500


@dataclass(frozen=True)
class Ask:
    kind: str  # page | sites | paper
    subject: str  # "the new iPhone 18 Pro Max"
    into: str = ""  # Notes, Word, Pages, TextEdit, Google Docs; "" when none is named
    note: bool = False  # it is Notes
    here: bool = False  # "this topic": what is on the screen, or what was spoken of last
    written: str = field(default="", compare=False)  # "and type it up": it goes into a document of this kind (report_asks.py)


# -------------------------------------------------------------- where it goes
_DOC = r"(?:\s+(?:doc(?:ument)?|file|app))?"
_APPS = {
    "Google Docs": r"(?:(?:a|my|the)\s+)?(?:new\s+)?google\s+doc(?:s|ument)?",
    "Word": rf"(?:(?:a|the)\s+)?(?:(?:new|blank)\s+)?(?:(?:microsoft|ms)\s+)?word\b(?!\s+(?:order|count|choice|problems?|games?|of)\b){_DOC}",
    "Pages": rf"(?:(?:a|the)\s+)?(?:new\s+)?(?:apple\s+)?pages\b{_DOC}",
    "TextEdit": rf"(?:(?:a|the)\s+)?(?:new\s+)?text\s?edit\b{_DOC}",
    "Notes": r"(?:(?:a|an|my|the|another|apple)\s+)*(?:(?:brand\s+)?(?:new|blank|separate|fresh|apple)\s+)*notes?\b(?:\s+app)?",
}
_APP = "|".join(f"(?P<{name.replace(' ', '_')}>{rx})" for name, rx in _APPS.items())
_FIRST = re.compile(rf"^(?:(?:open|launch|start|pull|go\s+to|use)(?:\s+up)?\s+(?:{_APP})\s*(?:,\s*)?(?:(?:and|then|to)\s+)+|(?:in|into|inside|on|using)\s+(?:{_APP.replace('?P<', '?P<b_')})\s*,?\s+)", re.I)
_PLACE = re.compile(rf"[\s,]*\b(?:in|into|to|onto|on|inside(?:\s+of)?|as|using|with|make|create|start|open|take)\s+(?:{_APP})\b(?!\s+(?:of|from|about)\b)(?:\s+with\s+(?:it|that|(?:all\s+)?(?:the|this|that)\s+\w+)\b)?", re.I)
# "Research how to merge mail in Word": that is what is asked about.
_ABOUT_IT = re.compile(r"^(?:how|why|what|where|when|which|tips|ways|the\s+best\s+way)\b", re.I)


def _named(m: re.Match) -> str:
    return next((k.removeprefix("b_").replace("_", " ") for k, v in m.groupdict().items() if v), "")


# ----------------------------------------------------------- what follows it
_AND = r"(?:\s*[,.;:]\s*(?:(?:and|but|then|also|so|please|now|just)\s+)*|\s+(?:and|then|but)\s+(?:(?:then|also|please|just|now|can\s+you|could\s+you)\s+)*)"
_ITS = r"(?:it|that|this|these|them|me|us|everything|what|whatever|a|an|the|up|down|your|all|some|any|in|into|to|on|with|sure|notes?|back|several|multiple|websites|my|ai|google|gemini)"
_REST = re.compile(
    rf"{_AND}(?:(?:put|save|store|write|type|give|tell|show|make|create|add|explain|quote|cite|paste|take|sum|read|include|jot|list|let|keep|use|using|open|generate|turn|do|fact[\s-]?check|copy|draft|compile|describe|go|get|check|look|find|provide|present|research|stick|drop|throw|send|e-?mail|text|share|post|print|submit)\s+{_ITS}\b"
    r"|(?:summari[sz]\w*|report\s+back|compare\s+(?:it|them|both|the\s+two)|fact[\s-]?check|explain|take\s+notes)\b|(?:with|in)\s+(?:a\s+)?(?:detail|summary|notes?)\b|(?:only|just)\s+use\b).*$",
    re.I | re.S,
)
# Something else is to be done with it, too: that needs the whole planner.
_MORE = re.compile(r"\b(?:send|e-?mail|text|message|share|post|tweet|play|buy|order|call|book|reply|submit|print|remind|tell\s+(?!me\b|us\b)\w+|add\s+(?:it\s+)?to\s+(?:my\s+)?(?:cart|calendar)|spread\s?sheet|slides?|slideshow|presentation|powerpoint|keynote|excel)\b", re.I)

_HOW = re.compile(
    r"[\s,]*\b(?:(?:on|from|in|using|with|via|through)\s+(?:the\s+)?(?:internet|web|google(?:'s)?(?:\s+(?:ai|search|chrome))?(?:\s+(?:overview|mode))?|ai(?:\s+(?:overview|mode))?|gemini|safari|zen|chrome|firefox)|online|in\s+(?:great(?:er)?\s+|full\s+|more\s+|a\s+lot\s+of\s+)?(?:detail|depth)|(?:very\s+|really\s+)?(?:thoroughly|deeply|extensively|carefully|quickly)"
    r"|as\s+\w+\s+as\s+(?:you\s+can|possible)|for\s+(?:my|our|an?|the)\s+(?:[\w-]+\s+){0,3}?(?:class|course|homework|assignment|project|essay|paper|presentation|teacher|professor|test|exam|school|job|work)|for\s+(?:school|class|homework|work|me)|please"
    r"|with\s+(?:(?:lots\s+of|some|many|proper|real|full|in-text|a)\s+)*(?:detail(?:s|ed\s+summary)?|citations?|bibliography|references|sources|summary))\s*$",
    re.I,
)
_THIS = re.compile(
    r"^(?:(?:about|on|more)\s+)*(?:it|this|that|these|those|(?:the\s+)?(?:same|current|last)\s+(?:thing|topic|subject|one)|(?:this|that|these|those)\s+(?:(?:whole|same|specific|particular|exact|entire|current)\s+)*(?:topics?|subjects?|things?|ones?|ideas?|matter|issue|question|stuff|article|page|video|website|site|product|company|person|guy|place|word|term|book|movie|phone|car|item|text|problem|concept|theory)"
    r"|(?:(?:the\s+)?(?:thing|topic|one)\s+|what(?:'s|\s+is|ever\s+is)?\s+|(?:this|that)\s+)?(?:that\s+is\s+|that's\s+)?(?:on|up\s+on)\s+(?:my|the)\s+screen|the\s+topic|(?:this|that|what)\s+(?:i'm|i\s+am|we're)\s+(?:looking\s+at|reading|watching))$",
    re.I,
)
_VIDEOS = re.compile(r"\b(?:on|in|from)\s+(?:you\s?tube|netflix|reddit|amazon|spotify|tiktok|twitter|instagram|wikipedia)\s*$", re.I)


def _clean(subject: str) -> tuple[str, bool]:
    """The subject without how and what for; whether it is "this"."""
    said = subject.strip(" .,;:!?")
    while (cut := _HOW.sub("", said).strip(" .,;:!?")) != said:
        said = cut
    return ("", True) if not said or _THIS.match(said) else (said, False)


# ---------------------------------------------------------------- research ...
_AMOUNT = r"(?:(?:some|a|an|the|bit|little|lot|lots|of|more|deep|deeper|full|thorough|detailed|quick|proper|extensive|in-depth|good|serious|real|further|additional|your|online|background|web|very|really|whole)\s+)*"
_NOTE_OF = re.compile(rf"^(?:make|create|write|start)\s+(?:me\s+)?{_APPS['Notes']}\s+(?:with|of|about)\s+(?={_AMOUNT}research\b)", re.I)
# "Do some research for me. Look up the best places in New Jersey"
_APART = re.compile(rf"^(?:do\s+)?{_AMOUNT}research(?:\s+(?:for\s+(?:me|us)|please|now))*\s*[.?!:,]\s*(?:(?:please|can\s+you|i\s+want\s+to\s+know|i\s+want|look\s+up|look\s+into|find\s+out|find|search\s+for|the\s+(?:topic|subject)\s+is|it's|it\s+is|about|on)\s+)*", re.I)
_WHERE = re.compile(r"^(?:(?:go|get|hop|look)\s+(?:online|on(?:\s+to)?\s+(?:the\s+)?(?:internet|web|google))|use\s+(?:the\s+|google's\s+|google\s+)?(?:ai(?:\s+(?:overview|mode))?|internet|web|google|gemini)|(?:open|launch)\s+(?:up\s+)?(?:safari|zen|chrome|firefox|google|a\s+browser|my\s+browser))\s*,?\s*(?:(?:and|to|then)\s+)+", re.I)
_RESEARCH = re.compile(
    rf"^(?:(?:start|begin|go|go\s+and|start\s+to|begin\s+to|find\s+time\s+to)\s+)?(?:research(?:ing)?|(?:(?:do|doing|conduct|conducting|run|carry\s+out|perform|write|get|find|give|i\s+need|i\s+want|i'd\s+love|need|want|love)\s+(?:me\s+)?{_AMOUNT}research))"
    r"(?!\s+(?:papers?|articles?|assistants?|internships?|projects?|proposals?|positions?|labs?|groups?|cent(?:er|re)s?|stud(?:y|ies)|questions?|methods?|interests?|experience|topics?|jobs?|notes?|teams?|folder|page|tab|section|window|institute|opportunit\w+|department|university|grants?|is|was|has|says)\b)"
    r"(?:\s+(?:about|on|into|for|regarding|concerning|up\s+on|up|of|more(?=\s+(?:about|on|into)\b)|(?:everything|anything|all|info(?:rmation)?|facts|details|whatever\s+you\s+can(?:\s+find)?)(?:\s+(?:there\s+is|you\s+can(?:\s+find)?|to\s+know|to\s+find)){0,3}\s+(?:about|on)))*\s+(?P<what>\S.*)$",
    re.I | re.S,
)

# "Find the research file", "get me the research email from Sam": a thing of that name. "Research file formats" is an order.
_ITS_FILE = re.compile(
    rf"^(?:find|get|give|need|want|i\s+need|i\s+want)\s+(?:me\s+)?(?:(?:my|that|this|our)\s+)?{_AMOUNT}research\s+(?:files?|documents?|docs?|e-?mails?|messages?|pdfs?|spreadsheets?|slides|links?|binder)"
    r"(?=\s*(?:[.,;:?!]|$)|\s+(?:from|about|in|on|for|that|which|the|because|since|so|as|i|we|he|she|they|with|and|to|named|called|please|again)\b)",
    re.I,
)

# ----------------------------------------------------------------- a paper ...
_KIND_OF = r"(?:(?:a|an|the|my|one|another|full|full-on|on|fully|entire|whole|complete|proper|real|really|very|super|long|short|brief|big|good|great|nice|solid|detailed|thorough|exhaustive|full-length|full-scale|long-form|deep-dive|white|in-depth|extensive|comprehensive|well|well-written|written|well-researched|researched|high|quality|professional|formal|academic|scientific|scholarly|college|university|level|college-level|high-school|new|quick|simple|\d+|two|three|four|five|six|seven|eight|nine|ten|twelve|fifteen|twenty|page|pages|word|words|hundred|thousand|\d+-page|\w+-page|\d+-word|mla|apa|chicago|style)[\s,]+)*"
_PAPER_IS = r"(?:research\s+(?:paper|essay|report|study|article|document|overview)|(?:term|academic|scientific|scholarly)\s+paper|(?<!white )paper\s+with\s+(?:(?:some|real|good)\s+)?(?:research|sources))"
_NOT_IT = r"(?!s\b|\s+(?:outline|title|titles|introduction|intro|conclusion|abstract|proposal|topics?|ideas?|template|thesis|plan|draft|summary|bibliography|questions?|folder|binders?|section|is|was)\b)"
_WRITES = r"(?:go\s+all\s+out\s+(?:and|on)\s+)?(?:write|generate|create|make|type|draft|compose|produce|do|give|prepare|put|build|get|construct|develop|formulate|provide|whip|i(?:'ll)?\s+need|i\s+want|need|want|start)(?:\s+(?:up|out|together))?(?:\s+(?:me|us))?(?:\s+(?:up|out|together))?"
_PAPER = re.compile(rf"^{_WRITES}\s+{_KIND_OF}{_PAPER_IS}{_NOT_IT}(?P<rest>.*)$", re.I | re.S)
_INTO_PAPER = re.compile(rf"^(?:turn|make|convert|write|change|expand)(?:\s+up)?\s+(?P<what>.{{1,120}}?)(?:\s+up)?\s+(?:into|as|in\s+the\s+form\s+of)\s+{_KIND_OF}{_PAPER_IS}{_NOT_IT}", re.I | re.S)
_TOPIC = re.compile(r"\b(?:the\s+(?:topic|subject)\s+(?:is|should\s+be|will\s+be)|on|about|regarding|concerning|covering|discussing|exploring|examining|explaining|analy[sz]ing|into|of|for)\s+(?P<what>\S.*)$", re.I | re.S)
# "Write a paper on sleep": without the word research, only what is written on a topic
_BARE_PAPER = re.compile(rf"^(?:write|generate|draft|compose|create|produce|construct|develop|formulate|type)(?:\s+(?:up|out))?(?:\s+(?:me|us))?\s+(?!(?:my|the|paper)\b){_KIND_OF}(?<!white )(?<!white-)paper(?P<rest>\s+(?:on|about|regarding|concerning)\s+(?!(?:my|the|a)\s+(?:desk|table|floor|wall|printer)\b)\S.*)$", re.I | re.S)
_THEN_PAPER = re.compile(rf"\b{_PAPER_IS}{_NOT_IT}", re.I)


def _paper(said: str, into: str) -> Ask | None:
    if m := _INTO_PAPER.match(said):
        subject, here = _clean(m["what"])
        return Ask("paper", subject, into, into == "Notes", here)
    if not (m := _PAPER.match(said) or _BARE_PAPER.match(said)) or re.search(r"[,.;]\s*(?:what|how|should|can|which|where|but)\b", m["rest"], re.I):
        return None
    rest = m["rest"]
    out_of = re.match(r"\s+(?:out\s+of|from)\s+(?P<what>(?:this|that|these|it)\b.*)$", rest, re.I)
    if tail := _REST.search(rest):
        if _MORE.search(tail[0]):
            return None
        rest = rest[: tail.start()]
    while (cut := _HOW.sub("", rest)) != rest:
        rest = cut
    mine = re.search(rf"\b(?:my|the)\b.{{0,60}}{_PAPER_IS}", said[: m.start("rest")], re.I)  # one that there is already
    m = out_of or _TOPIC.search(rest)
    if mine and not m:
        return None
    subject, here = _clean(_without_sites(m["what"]) if m else "")
    return Ask("paper", subject, into, into == "Notes", here)


# ------------------------------------------------------------- only websites
_AI = re.compile(r"\b(?:ai|gemini|google's\s+(?:own\s+)?(?:answer|overview)|chat\s?gpt)\b", re.I)
_ONLY = re.compile(r"\b(?:(?:only|just)\s+(?:(?:from|on|with|use|using|the|look\s+at|check)\s+)*|(?:using|with|from|on)\s+)(?:web\s?sites|web\s?pages)\b(?:\s+only)?|\bweb\s?sites\s+only\b", re.I)
_SOUGHT = re.compile(r"^(?:what|which|where)\b.{0,30}\b(?:web\s?sites|sites|sources)\b|\b(?:web\s?sites|sites|sources|articles|places)\s+(?:like|where|(?:i|we)\s+can|to\s+(?:learn|buy|watch|download|shop))\b|\bhow\s+many\b", re.I)
_LEADS = re.compile(
    r"^(?:(?:and|then|to|please|can|could|you|look|looking|search|searching|check|read|go|find|finding|use|using|open|visit|browse|scan|get|gather|collect|pull|grab|see|quote|cite|compare|summari[sz]e|synthesi[sz]e|explore|consult|examine|investigate|analy[sz]e|review|dig|hit|peep|research|do|some|a\s+bunch\s+of|a\s+lot\s+of|up|out|at|through|over|into|for|from|on|in|about|regarding|concerning|with|across|of|by|via|the\s+web|online|me|tell|give|learn|explain"
    r"|what\s+they\s+say|information|info|facts|details|data|insights|stuff|a\s+summary|summary|overview|findings|results|only|just|but|like|related|talking|covering|discussing|that\s+(?:describe|explain|say))\b[\s,.;:]*)+",
    re.I,
)
# "... to find some quotes", "... and quoting them", "sleep info": how it is to be told
_ENDS = re.compile(
    r"[\s,]+(?:(?:and|to|then|by)\s+(?:(?:then|also|maybe|just|so)\s+)*(?:find|pull|give|provide|extract|summari[sz]e|compile|explain|quot|cit|looking|look|searching|list|grab|understand|get|put|tell|synthesi[sz]e|summari[sz]|provid|pull)\w*\b.*|so\s+(?:that\s+)?(?:i|we)\s+(?:can|could)\b.*|(?:info|information|details|facts|stuff)|and|then|to|so|about|on|from|for|of|by|like|maybe)$",
    re.I | re.S,
)


def _site_words() -> re.Pattern:
    from .brain import sources  # noqa: PLC0415 (the brain is heavy, and only such a request needs it)

    several = sources._SEVERAL.pattern.replace("?P<n>", "?:")
    return re.compile(rf"[\s,]*(?:\b(?:only|just|but|by|and|then|on|from|in|using|use|with|across|at|through|via|check|checking|visit|open|opening|read|reading|look|go|out|up)\s+)*(?:{several}|\b(?:web\s?sites|web\s?pages)\b)(?:\s+only)?", re.I)


def _without_sites(words: str) -> str:
    if not re.search(r"\b(?:sites?|web\s?sites?|pages?|sources?|articles?|places|references|publications|resources)\b", words, re.I):
        return words
    return " ".join(_site_words().sub(" ", words).split())


def _sites(said: str, into: str) -> Ask | None:
    from .brain.sources import wants_several  # noqa: PLC0415

    if _AI.search(said) or _SOUGHT.search(said) or not (wants_several(said) or _ONLY.search(said) and re.search(r"\bresearch|\bfind\b|\blook\b|\bsearch\b", said, re.I)):
        return None
    if _MORE.search(said) or _VIDEOS.search(said):
        return None
    said = " ".join(re.sub(r",?\s*\b(?:u+h+|u+m+)\b,?|,\s*like\s*,", " ", said, flags=re.I).split())
    for part in [p for p in re.split(r"(?<=[.?!;])\s+", said) if p]:
        words = " " + _without_sites(part)
        left = _LEADS.sub("", _REST.sub("", words).strip(" .,;:")).strip(" .,;:") or _LEADS.sub("", words.strip(" .,;:")).strip(" .,;:")
        while (cut := _ENDS.sub("", left).strip(" ,")) != left:
            left = cut
        if left:
            subject, here = _clean(left)
            return Ask("sites", subject, into, into == "Notes", here)
    return Ask("sites", "", into, into == "Notes", True)


# Other names for a paper (the owner's list, 27 December). Most mean little else, so an order with a topic is enough. A study
# or a manuscript may be other things, and needs an app or a document. "White paper" is a report (report_asks.py).
_OTHER_NAMES = r"(?:(?:journal|scholarly|academic)\s+article|(?:scholarly|academic)\s+essay|literature\s+review|dissertation|monograph|treatise|thesis|(?P<weak>study|manuscript))"
_OTHER_PAPER = re.compile(
    rf"^(?!(?:get|find)\b){_WRITES}\s+(?!the\b){_KIND_OF}{_OTHER_NAMES}(?P<doc>\s+doc(?:ument)?\b)?"
    r"(?:\s+(?:for\s+(?:(?:my|our|an?|the)\s+(?:[\w-]+\s+){0,2}?(?:class|course|project|teacher|professor)|school|class)|(?:that\s+is\s+|that's\s+)?\w{1,8}[\s-]pages?(?:\s+long)?))?"
    r"(?P<rest>\s+(?:on|about|of|regarding|concerning|covering|discussing|examining|exploring)\s+\S.*)$",
    re.I | re.S,
)
_LENGTH = re.compile(r"(?<!\bof)(?<!\bthe)(?:(?<![,\s])[,\s]+|(?<=,)\s+)(?:(?:in|about|around|under|at\s+least|roughly)\s+){0,2}(?:\d{1,5}|one|two|three|four|five|six|seven|eight|nine|ten|twenty)[\s-](?:pages?|words|sentences|paragraphs)(?:\s+(?:long|or\s+so))?\s*$", re.I)
_IN_A_DOC = re.compile(r"[\s,]*\b(?:in|into|as)\s+(?:a\s+)?(?:(?:new|blank)\s+)?doc(?:ument)?\b", re.I)


def _other_paper(text: str) -> Ask | None:
    if len(text) > MAX_CHARS or not re.search(r"article|essay|literature|dissertation|monograph|treatise|thesis|study|manuscript", text, re.I):
        return None
    # Runs of punctuation would make the searches below slow.
    said = re.sub(r"([,.;:!?])(?:\s*[,.;:!?])+", r"\1", " ".join(text.replace("\u2019", "'").split()))
    said = trimmed(plain_ask(without_ums(said)))
    into = ""
    if m := _FIRST.match(said):
        into, said = _named(m), said[m.end() :]
    said = trimmed(said)
    places = list(_PLACE.finditer(said))
    if not into and places:
        into = _named(places[-1])
    said = _PLACE.sub("", said)
    document = bool(into or _IN_A_DOC.search(said))
    if not (m := _OTHER_PAPER.match(_IN_A_DOC.sub("", said))) or m["weak"] and not (document or m["doc"]):
        return None
    rest = m["rest"]
    if tail := _REST.search(rest):
        if _MORE.search(tail[0]):
            return None
        rest = rest[: tail.start()]
    if len(rest) > 200:  # no topic is that long
        return None
    while (cut := _LENGTH.sub("", _HOW.sub("", rest)).rstrip(" ,.!?")) != rest:
        rest = cut
    if not (topic := _TOPIC.search(rest)):
        return None
    subject, here = _clean(_without_sites(topic["what"]))
    return Ask("paper", subject, into, into == "Notes", here)


# ----------------------------------------------------------- ... and typed up
_TYPED = re.compile(
    r"(?:\b(?:and|then)\b|[,.;])[\s,]*(?:(?:and|then|also|please|just|can\s+you|could\s+you)\s+)*"
    r"(?:(?:type|write)\s+(?:(?:it|that|this|them|everything|all\s+of\s+(?:it|that))\s+(?:all\s+)?up|up\s+(?:what\s+you\s+(?:find|found|learn)|(?:the|your)\s+(?:results|findings)|it|that))"
    r"|(?:(?:write|type)(?:\s+up)?|make|create|generate|put\s+together|draft)(?:\s+(?:me|us))?\s+(?:a|an)\s+(?:(?:short|brief|quick|detailed|full)\s+)?(?P<kind>report|summary|overview|outline|review)(?:\s+(?:of|on|about)\s+(?:it|that|this|them|what\s+you\s+find|the\s+(?:results|findings)))?"
    r"|put\s+(?:it|that|this|them|everything)\s+(?:all\s+)?in(?:to)?\s+a\s+(?:new\s+)?doc(?:ument)?)"
    r"(?:\s+(?:for\s+(?:me|us)|please))?[\s.!?]*$",
    re.I,
)


def _written(text: str, found: Ask) -> Ask:
    """The same, with the document that it goes into. Not Notes: that note is typed as before."""
    if found.kind == "paper" or found.note or len(text) > MAX_CHARS:
        return found
    said = re.sub(r"([,.;:!?])(?:\s*[,.;:!?])+", r"\1", " ".join(text.replace("\u2019", "'").split()))
    if not (m := _TYPED.search(_PLACE.sub("", said))):
        return found
    kind = (m["kind"] or "report").lower()
    return replace(found, written="summary" if kind == "overview" else kind)


# ------------------------------------------------------------------------ all
def asks(text: str) -> Ask | None:
    """Which kind of research is asked for; None when none is."""
    text = re.sub(r"(?:\s*,){4,}", ",", text)  # a run of commas would make the searches slow
    found, plain = _as_said(text), restated(text)
    other = (_other_paper(plain) or _papers_only(_asks(plain))) if plain and (not found or found.kind == "paper") else None
    if not found or other and found.subject.lower().startswith(f"{other.subject.lower()} "):
        found = other or found  # its topic is without "because I need it for school"
    return _written(text, found) if found else None


def _as_said(text: str) -> Ask | None:
    short = casual(text)
    if found := _other_paper(text) or (_other_paper(short) if short != text else None):
        return found
    return _asks(text) or (_asks(short) if short != text else None)


def _papers_only(found: Ask | None) -> Ask | None:
    return found if found and found.kind == "paper" else None


def _asks(text: str) -> Ask | None:
    if len(text) > MAX_CHARS or not re.search(r"\bresearch|\bpaper\b|\bsites?\b|\bweb\s?(?:sites?|pages?)\b|\bsources\b|\barticles\b|\bpages\b|\bplaces\b|\breferences\b|\bpublications\b|\bresources\b", text, re.I):
        return None
    said = trimmed(plain_ask(without_ums(" ".join(text.replace("\u2019", "'").split()))))
    into = ""
    if m := _FIRST.match(said):
        into, said = _named(m), said[m.end() :]
    if m := _NOTE_OF.match(said):
        into, said = "Notes", said[m.end() :]
    said = _WHERE.sub("", re.sub(r"^(?:like,?|look,|listen,|see,)\s+(?:just\s+)?(?=research|do\b)", "", trimmed(said), flags=re.I))
    places = list(_PLACE.finditer(said))
    if not into and places:
        into = _named(places[-1])
    apart = _PLACE.sub("", said)
    if ask := _paper(apart, into):
        return ask
    if ask := _sites(apart, into):
        return ask
    said = _APART.sub("research ", said)
    if _ITS_FILE.match(said) or not (m := _RESEARCH.match(said)) or re.match(r"(?:and|or|(?:that|which)\s+(?:my|our|i|he|she|they|we|you|was|is|has))\b", m["what"], re.I):
        return None
    what, tail = m["what"], _REST.search(m["what"])
    if tail:
        what = what[: tail.start()]
        if _MORE.search(tail[0]):
            return None
    if (at := _PLACE.search(what)) and (not _ABOUT_IT.match(what) or at["Notes"]):
        what = _PLACE.sub("", what)
    elif at and not (tail and _PLACE.search(tail[0])):
        into = ""
    if _VIDEOS.search(what) or re.search(r"\b(?:on|in|from)\s+you\s?tube\W*$", m[0], re.I) or re.search(r"\s+(?:and|then)\s+(?:send|e-?mail|text|message|share|post|play|buy|order|call|book)\s+(?:it|that|this|them|the|a|to|my)\b|[,.;]\s*(?:open|play|start|should)\b", what, re.I):
        return None
    subject, here = _clean(what)
    kind = "paper" if tail and _THEN_PAPER.search(tail[0]) else "page"
    return Ask(kind, subject, into, into == "Notes", here)


def said_in_full(ask: Ask, topic: str) -> str:
    """ "Research this topic in a new note", with the topic in it."""
    if ask.kind == "paper":
        return f"Generate a research paper on {topic}" + (f" in {ask.into}" if ask.into else "")
    start = "Research" if ask.kind == "page" else "Use websites to research"
    if ask.written:
        then = "type it up" if ask.written == "report" else f"write {'an' if ask.written == 'outline' else 'a'} {ask.written}"
        return f"{start} {topic} and {then}" + (f" in {ask.into}" if ask.into else "")
    return f"{start} {topic}" + ("" if not ask.into else " and put it into a new note" if ask.note else f" and put it into a new {ask.into} document")
