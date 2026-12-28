""" "Would you craft a fresh evaluation of the Tesla Model Y in a Word document because I need it tomorrow" -> "write a evaluation
about the Tesla Model Y in Word": one plain form for the orders that report_asks, research_asks and product_asks read.

27 December: of the wordings that gemma4:26b wrote, those rules knew 55 to 65 of 100. What they missed was not the document or
its topic but everything round them: other verbs, "an outline for", a reason at the end, the topic before the word. This is
asked only when a rule has found nothing, and its answer goes through the same rule again, with all that the rule refuses.
"""

from __future__ import annotations

import re

from .wordings import casual, plain_ask, trimmed, without_ums

MAX_CHARS = 400
_NEW = r"(?:brand[\s-]new|new|fresh|blank|separate|empty|clean)"
_APPS = (("Google Docs", r"google\s+docs?(?:ument)?"), ("Word", r"(?:(?:microsoft|ms)\s+)?word"), ("TextEdit", r"text\s?edit"), ("Notes", r"(?:apple\s+)?notes(?=\s+app\b|\W|$)"), ("Pages", r"(?:apple\s+)?pages"))
_APP = "|".join(f"(?P<{n.replace(' ', '_')}>{rx})" for n, rx in _APPS)
_HOLDS = rf"(?:(?:{_APP})(?:\s+(?:doc(?:ument)?|file|app|format|page))?|(?P<doc>(?:text\s+)?doc(?:ument)?(?:\s+(?:form(?:at)?|file))?))"
_DET = rf"(?:(?:a|an|the|my|one|another|some)\s+)?(?:{_NEW}\s+)*"
_ENDS_WELL = r"(?=\s*(?:[,.;:!?]|$)|\s+(?:about|on|regarding|concerning|covering|explaining|detailing|describing|discussing|of|for|and|then|with|please|thanks?|that|which|because|since|so|as|to|by|while|before|when|if|or|i|it|write|listing|containing|featuring|showing|focus(?:ing|ed)|looking|exploring|examining|analy[sz]ing)\b)"
_PLACE = re.compile(rf"[\s,]*\b(?:in|into|inside(?:\s+of)?|within|to|as|using|on|for|with|via)\s+{_DET}{_HOLDS}(?!\s+(?:usage|count|order|choice|problems?|games?)\b){_ENDS_WELL}", re.I)

_VERB = (
    r"(?:(?:help\s+me\s+(?:out\s+)?(?:to\s+|by\s+)?|assist\s+me\s+(?:in|by|with)\s+|start\s+(?:by\s+)?|begin\s+|go\s+ahead\s+and\s+|try\s+to\s+|be\s+)?"
    r"(?:write|writing|make|making|create|creating|generate|generating|prepare|preparing|produce|producing|compose|composing|draft|drafting|compile|compiling|build|building|type|typing|do|doing|give|gimme|gim+e|whip|put|develop|developing|craft|crafting|fashion|design|construct"
    r"|shape|assemble|devise|render|format|structure|arrange|organi[sz]e|formulate|draw|work|start|begin|set|get|provide|deliver|offer|supply|drop|throw|toss|carve|knock|bang|do\s+me\s+a\s+favor\s+and\s+(?:write|make|create)|crank|cook|spin|pen|author|sketch|map|lay|form|present|furnish|execute|complete|finish|initiate|establish|prep|issue|submit|frame|shoot|hit|come|fetch|hook|spit|cough|jot|scribble|need|want|require|have|use|see|add|insert|place|with"
    r"|i'll\s+need|i'm\s+looking\s+for|looking\s+for)"
    r"(?:\s+(?:up|out|together|on|down|off))?(?:\s+(?:me|us|myself))?(?:\s+(?:up|out|together|on|down|off|with|to\s+have|to\s+get|to\s+see))?)"
)
_LEAD = r"(?:(?:hey|hi|yo|ok(?:ay)?|so|well|alright|please|now|just|actually|maybe|perhaps|possibly|kindly|like|let's\s+see|i\s+was\s+(?:thinking|wondering)|if|i|i'd|i'll|you|we|should|must|need\s+to|have\s+to|got\s+to|gotta|really|would|could|can|will|want\s+you\s+to|need\s+you\s+to|let's|let\s+us|to|go|ahead|and)[\s,]+)*"
_HOW = (
    r"(?:brand[\s-]new|new|fresh|original|short|brief|detailed|quick|full|long|little|good|nice|great|solid|proper|professional|formal|thorough|in-depth|comprehensive|extensive|complete|simple|concise|well[\s-]written|informative|school|whole|really|very|clear|clean|basic"
    r"|high[\s-]quality|quality|helpful|useful|easy|rough|structured|organi[sz]ed|balanced|honest|critical|fair|objective|expert|general|overall|initial|custom|unique|fast|small|big|deep|careful|super|polished|decent|cool|dope|real|academic|scholarly|scientific|college|university|in[\s-]depth|step[\s-]by[\s-]step"
    r"|(?:\w+|\d+)[\s-]page(?:d)?|written|working|logical|broad|high[\s-]level|factual|neutral|unbiased|serious|total|proper)"
)
_PAPER = r"(?:research\s+paper|(?:journal|scholarly|academic|scientific|research)\s+(?:article|paper|essay|study)|literature\s+review|dissertation|monograph|treatise|(?:(?:master's|doctoral|phd)\s+)?thesis|manuscript|study|(?<!white\s)(?<!white-)paper(?=\s+(?:on|about|regarding|concerning|exploring|examining|discussing|covering|describing|explaining|focus(?:ing|ed)|that)\b))"
_TEXT = (
    r"(?:report\s+of\s+(?:the\s+)?findings|report|briefing|write[\s-]?up|white[\s-]?paper|case\s+study|(?:one|1)[\s-]?pager|assessment|evaluation|critique|outline|summary|overview|synopsis|recap|abstract|digest|run[\s-]?down|brief|(?:cheat|fact)[\s-]?sheet|primer"
    r"|account|analysis|review|appraisal|(?:list\s+of\s+)?(?:the\s+)?pros\s+and\s+cons(?:\s+list)?|(?:list\s+of\s+)?(?:the\s+)?strengths\s+and\s+weaknesses|findings|in[\s-]depth\s+look|deep[\s-]?dive|break[\s-]?down)"
)
_NOUN = rf"(?P<noun>{_PAPER}|{_TEXT})(?![\w'-])"
_READY = r"(?:\s+(?:written|made|done|ready|created|drafted|prepared|put\s+together|written\s+up|typed\s+up|for\s+(?:me|us)|please))*"
_LOOKS = r"(?:cover|explain|describe|detail|discusse?|explore|examine|analy[sz]e|summari[sz]e|outline|addresse?|compare|evaluate|assesse?|weigh)s?|(?:looks?|dives?|goes?|digs?)\s+(?:at|into|over)|focus(?:es)?\s+on|talks?\s+about|deals?\s+with|is\s+(?:about|on)"
_ON = (
    rf"(?P<by>on\s+the\s+(?:topic|subject|theme)\s+of|about|on|of|regarding|concerning|covering|discussing|summari[sz]ing|detailing|describing|exploring|examining|explaining|analy[sz]ing|evaluating|assessing|outlining|addressing|investigating|highlighting|focus+(?:ing|ed)\s+on|cent(?:er|re)(?:ed|ing)\s+(?:on|around)|looking\s+(?:at|into)|dealing\s+with|related\s+to|relating\s+to|diving\s+into|into|around|at|for"
    rf"|(?:that|which)\s+(?:{_LOOKS})|to\s+(?:{_LOOKS})|with\s+(?:(?:the|some|all)\s+)?(?:info(?:rmation)?|details|facts)\s+(?:on|about))"
)
_ARTICLE = r"(?:(?:a|an|one|another|some|the(?=\s+(?:pros|strengths)))\s+)?"
_AFTER = re.compile(rf"^{_LEAD}(?:{_VERB}\s+)?{_ARTICLE}(?:{_HOW}[\s,]+)*{_NOUN}{_READY}\s+{_ON}\s+(?P<topic>\S.*)$", re.I)
_BEFORE = re.compile(rf"^{_LEAD}(?:{_VERB}\s+)?{_ARTICLE}(?:{_HOW}[\s,]+)*(?P<topic>\S+(?:\s+\S+){{0,7}}?)\s+{_NOUN}{_READY}\s*(?P<rest>.*)$", re.I)
_HAS_VERB = re.compile(rf"^{_LEAD}{_VERB}\s", re.I)
# "Make a Word document that includes a literature review on ..."
_HOLDER = re.compile(
    rf"^{_LEAD}(?:(?:open|{_VERB})\s+)?{_DET}{_HOLDS}(?:\s+(?:called|titled)\s+\S+)?[\s,]+(?:(?:and|then|please|with|for|of|on|about|containing|featuring|including|to|that|which|is|are|has|have|includes?|contains?|performs?|provides?|gives?|offers?|features?|doing|listing|showing|lists?|shows?|serves\s+as|acts\s+as|as|where\s+you|you)\s+)*(?=(?:{_VERB}\s+)?{_ARTICLE}(?:{_HOW}[\s,]+)*{_NOUN})",
    re.I,
)
# What it is for, behind the topic. With one of _MORE in it there is something else to do.
_WHY = re.compile(
    r"[\s,]+(?:because|(?:just\s+)?in\s+case|since\s+(?:i|we|it|my|the|this|he|she|they|there)|as\s+(?:i|we|it|my|part\s+of|soon|a\s+(?:reference|guide|favor|starting|study))|so\s+(?:that\s+)?(?:i|we|my|it|they|people|everyone)|while\s+(?:i|we|it|the)|before\s+(?:i|we|my|the\s+(?:end|meeting|class|exam))|when\s+you|if\s+you|and\s+make\s+(?:it|sure)|make\s+sure|by\s+(?:tomorrow|tonight|today|monday|tuesday|wednesday|thursday|friday|the\s+end)"
    r"|for\s+(?:me|us|my|our|school|class|work|later|homework|today|tomorrow|tonight|reference|future|personal|review|a\s+(?:class|project|presentation|friend|meeting|test|school|quick|blog|client|paper|talk|better)|an\s+(?:upcoming|exam|assignment|article)|the\s+(?:team|class|meeting|office|boss|project|presentation|exam|students?|kids|board)|this\s+(?:class|project|week))"
    r"|(?<!\bhow)(?<!\bways)(?<!\bway)(?<!\btips)(?<!\bright)(?<!\bable)(?<!\bneed)\s*to\s+(?:use|help|assist|expand|add|fulfill|meet|submit|serve|act|support|keep|read|show|present|understand|study|learn|prepare|get|guide|improve|inform|clarify|start|have|make|give|begin|organi[sz]e|explain|see|better|aid|finish|save|refer|reference|discuss|analy[sz]e|compare|inspire|impress|teach|hand|turn|complete|settle|decide|provide|be|go|convince|document|track|boost|ensure|satisfy|include|pass|review|share\s+at)"
    r"|please|thanks?|thank\s+you|asap|right\s+(?:now|away)|real\s+quick|quickly|when\s+you\s+can|write\s+(?:it|in)|like\s+write)\b.*$",
    re.I,
)
# The same where no app or document stood before it: "a report on using AI to help students" has no reason.
_SURE = re.compile(
    r"[\s,]+(?:because\b(?!\s+of\b)|since\s+(?:i|we|my)\b|as\s+(?:i|we)\s+(?:am|need|want|have|was|will|must|plan|prepare|get|start)\b|as\s+part\s+of\s+(?:my|our)\b|so\s+(?:that\s+)?(?:i|we|my|it|the)\b|for\s+(?:my|our)\b|while\s+i\b|before\s+(?:i|my)\b|if\s+you\b|please\b|by\s+(?:tomorrow|tonight)\b|to\s+(?:ensure|make\s+sure)\b"
    r"|to\s+(?:help|assist|aid|support|prepare|serve\s+as|act\s+as|keep|give|guide|inform|show|teach|get|let|inspire|impress|make|organi[sz]e|improve|finish|complete|include|use|put|feature)\s+(?:me|us|(?:it\s+)?(?:with|in|for)\s+(?:my|our)|my|our)\b).*$",
    re.I,
)
_MARK = "\u00a6"
_MORE = re.compile(r"\b(?:send|e-?mail|text\s+(?:it|to)|message|share\s+(?:it|with)|post\s+(?:it|this|that|on|to|in)|tweet|upload|print|buy|order|play|call|remind|attach)\b", re.I)
_THEIRS = re.compile(r"\b(?:my|mine|our|your|his|her|their|this|that|these|those|here|it|me|us|open|current|existing|last|previous|attached|above|below|today's|yesterday's)\b", re.I)
_SAME_NOUN = re.compile(rf"\b(?:{_PAPER}|{_TEXT})\b", re.I)
_ANY_NOUN = re.compile(r"\b(?:report|briefing|write\w*|white\w*|run[\s-]?down|case|pager|\w*sessment|evaluation|critique|outline|summary|overview|synopsis|recap|abstract|digest|run|brief|sheet|\w*sheet|primer|account|analysis|review|appraisal|pros|strengths|findings|look|dive|deep\w*|break\w*|paper|article|essay|study|dissertation|monograph|treatise|thesis|manuscript)\b", re.I)
_NO_TOPIC = re.compile(
    r"\b(?:bug|weather|expense|credit|traffic|police|lab|book|movie|film|music|album|restaurant|hotel|product|app|peer|code|employee|performance|self|incident|crash|error|progress|sales|daily|weekly|monthly|annual|quarterly|yearly|financial|tax|medical|damage|accident|inspection|audit|class|homework|project|meeting|trip"
    r"|bank|test|exam|game|match|episode|video|page|article|tab|email|message|file|text|chat|screen|status|earnings|google|amazon|yelp|news|morning|user|customer|risk|needs|teacher|student|course|chapter|essay|speech|folder|directory|called|named|titled|label(?:l?ed)?|tag|playlist|event|reminder|calendar|shortcut|desktop|note|notes|list|find|open|read|print|show|send|summarize|edit|shorten|delete|close|and|then|to|in|with|about|on|of|for|write|make|create|start|a|an|the(?=\s+\w+$))\b",
    re.I,
)


# "A new text in Pages with the pros and cons of ..."
_PIECE = re.compile(rf"\b(?:a|an)\s+(?:{_HOW}\s+)*(?:text|file|entry|piece(?:\s+of\s+(?:content|text|writing))?|set)\s+(?:(?:of|with|on|about|for|featuring|listing|detailing|covering|containing|(?:that|which)\s+(?:outlines|lists|has|gives|details))\s+)(?=(?:the\s+)?{_NOUN.replace('?P<noun>', '?:')})", re.I)
_LAST = re.compile(rf"(?:,\s*|\s+(?=(?-i:Word|Pages|TextEdit|Google|word\s+doc|google\s+doc)))(?:(?:{_APP})(?:\s+(?:doc(?:ument)?|file))?|(?P<doc>doc(?:ument)?))$", re.I)
# "A text listing Tesla Model Y pros and cons"
_PIECE_BEFORE = re.compile(rf"^((?:{_LEAD}{_VERB}\s+)?)(?:an?\s+)?(?:{_HOW}\s+)*(?:text|entry|version)\s+(?:of|with|on|about|listing|detailing)\s+(?:the\s+)?(?=(?:\S+\s+){{1,7}}(?:pros\s+and\s+cons|findings)$)", re.I)
_FRONT = re.compile(rf"^(?:{_LEAD}{_VERB}\s+)?{_DET}(?=(?-i:Word|Pages|TextEdit|Google|google|doc)){_HOLDS}\s*[:,]?\s+(?=\S.*\b(?:{_PAPER}|{_TEXT})$)", re.I)
_A_TEXT = re.compile(r"^(?:(?:a|an|the|some)\s+)?(?:[\w-]+\s+){0,2}(?:post|plan|paper|essay|article|book|novel|story|speech|talk|presentation|letter|e-?mail|lesson|website|video|script|blog|report|meeting|document|doc|text|proposal|project|chapter|thesis)(?:\s+(?:about|on)\b.*)?$", re.I)


def _held(m: re.Match) -> str:
    return next((n for n, _ in _APPS if m[n.replace(" ", "_")]), "a document")


def _more_to_do(why: str) -> bool:
    """ "To send to Sam" is one more thing to do; "because I have to send it in" is only why."""
    return bool(_MORE.search(why)) and not re.match(r"[\s,]*(?:because|since|as)\b", why, re.I)


def _without(said: str, place: re.Match) -> str:
    """The order without "in Word". When only a reason follows ("... in Word because I need it"), a mark says where that begins."""
    after = said[place.end() :].lstrip(" ,")
    if re.match(rf"(?:(?:and|then|to|also)\s+)+{_MORE.pattern}", after, re.I):
        return f"{said[: place.start()]}{_MARK}{after}"  # "in Word to email to Sam": more to do
    return f"{said[: place.start()]}{_MARK if (why := _WHY.match(' ' + after)) and why.end() == len(after) + 1 else ' '}{after}".strip()


def _plain(text: str) -> str:
    said = " ".join(re.sub(r"([,.;:!?])(?:\s*[,.;:!?])+", r"\1", text.replace("\u2019", "'")).split())
    said = re.sub(r"\b(?:u+h+|u+m+|erm+|er)\b[,.]?\s*", "", without_ums(said), flags=re.I)
    said = re.sub(r"\b(about|on|of|for|a|an|the|like)\s*,\s*(?=\w)", r"\1 ", said, flags=re.I)  # "about, um, sleep"
    said = re.sub(r"^let's\s+see[\s,]+|,\s*(?:like|you\s+know)\s*,", " ", said, flags=re.I).strip()
    said = re.sub(r"^(?:like|you\s+know)[\s,]+|\b(can|could|you|me|to|just|a|for|on|about|need|want)\s+(?:like|just\s+like),?\s+(?=\w)", lambda m: f"{m[1]} " if m[1] else "", said, flags=re.I)
    return re.sub(r"^out\s+with\s+", "write ", trimmed(plain_ask(casual(said))), flags=re.I)  # "help me out with an outline"


def restated(text: str) -> str:
    """The order in one plain form; "" when it is none for a new text about a topic."""
    if len(text) > MAX_CHARS or not _ANY_NOUN.search(text):
        return ""
    said, place = _plain(text), ""
    if m := _HOLDER.match(said):
        place, said = _held(m), said[m.end() :]
        said = said if _HAS_VERB.match(said) else f"write {said}"
    for m in list(_PLACE.finditer(said))[::-1]:
        place, said = place if place and place != "a document" else _held(m), _without(said, m)
    if not place and (m := _LAST.search(said)):
        place, said = _held(m), said[: m.start()]
    if not place and (m := _FRONT.match(said)):  # "Create Word black holes digest"
        place, said = _held(m), f"write {said[m.end() :]}"
    if not place and not _HAS_VERB.match(said) and not re.match(r"(?:an?\s+(?:\w+\s+)?outline\b|new\b.*\boutline$)", said, re.I):
        return ""  # "summary of black holes" may be anything; "summary of black holes in Word" is to be written
    if m := re.search(rf"\b(?:{_PAPER}|{_TEXT})(\s+doc(?:ument)?)$", said, re.I):  # "a heat pump evaluation document"
        place, said = place or "a document", said[: m.start(1)]
    said = _PIECE.sub("a ", said)
    said = re.sub(rf"(\b(?:{_TEXT}))\s+(?:text|topic)$", r"\1", said, flags=re.I)  # "a Tesla pros and cons text"
    said = _PIECE_BEFORE.sub(r"\1a ", said)
    m = _AFTER.match(said)
    if m:
        topic, by = m["topic"], m["by"].lower()
        if by in ("for", "into", "at", "around") and m["noun"].lower() != "outline" and (re.search(r"\s(?:on|about|regarding)\s", topic) or not place and re.match(r"(?:report|briefing|write|white)", m["noun"], re.I)):
            return ""  # "a report for the board on sales"
        if m["noun"].lower() == "account" and (by in ("for", "into", "at", "around") or by == "on" and not place):
            return ""  # "an account for Sam", "an account on Netflix"
    elif (m := _BEFORE.match(said)) and not _NO_TOPIC.search(re.sub(r"\bhistory\s+of\b", "history", m["topic"], flags=re.I)) and not _SAME_NOUN.search(m["topic"]):
        topic = m["topic"]
        if m["rest"] and _WHY.sub("", " " + m["rest"]).strip() or len(topic.split()) < 2 and not re.search(r"[A-Z\d]|s$", topic):
            return ""
    else:
        return ""
    topic, _, after = topic.partition(_MARK)
    if _more_to_do(after) or (why := _SURE.search(topic)) and _more_to_do(why[0]):
        return ""
    topic = re.sub(r"\s+(?:written|made|done|created|drafted|prepared)(?:\s+up)?$", "", topic[: why.start()] if why else topic, flags=re.I)
    topic = topic.strip(" ,.;:!?")
    if len(topic) < 2 or _THEIRS.search(topic) or _MORE.search(said[: m.start("noun")]) or len(topic.split()) > 18:
        return ""
    if _A_TEXT.match(topic) or not place and re.match(rf"{_PAPER}$", m["noun"], re.I) and re.match(rf"{_LEAD}(?:get|fetch|see|use|have|show|need|want)\b", said, re.I):
        return ""  # "an outline for a blog post" has no topic; "get me a journal article" is one that there is
    noun = re.sub(r"^list\s+of\s+(?:the\s+)?", "", " ".join(m["noun"].lower().split()))
    noun = "findings" if noun.startswith("report of") else noun.removeprefix("the ")
    return f"write a {noun} about {topic}{f' in {place}' if place else ''}"


# ------------------------------------------------------------------- a list
_WEB = r"(?:on|from|across|over|off|through|via|using|in)\s+(?:the\s+)?(?:web|internet|net)|online"
_SEEKS = (
    r"(?:find|look\s+up|look\s+for|looking\s+for|search(?:\s+up)?(?:\s+(?:the\s+)?(?:web|internet|net|online|google))?(?:\s+for)?|see|scan(?:\s+(?:the\s+)?(?:web|internet))?(?:\s+for)?|browse(?:\s+(?:the\s+)?(?:web|internet))?(?:\s+for)?|list|identify|extract|gather|collect|pull(?:\s+up)?|grab|get|show|give|check(?:\s+(?:the\s+)?(?:web|internet))?(?:\s+for)?|locate|fetch|compile|name|track\s+down|dig\s+up|hunt\s+(?:down|for)|scout\s+(?:for|out)|retrieve|pick\s+out|tell\s+me|dig\s+(?:for|out)|figure\s+out|go\s+find"
    r"|make|create|write|build|generate|prepare|put\s+together|produce|draft|type(?:\s+(?:up|out))?|need|want|record|document|note\s+down|add|put|save|include|enter)"
)
_PUTS = r"(?:put(?:ting)?|list|save|format|record|place|compile|make|create|write|turn|organi[sz]e|drop|type|add|paste|store|enter|copy|export|insert|include|document|export|build|arrange|note|jot|throw|stick|dump|collect|gather|convert|transfer|log|summari[sz]e|start|generate|present|set|prepare|input|keep)"
_LIST = re.compile(
    rf"^{_LEAD}{_SEEKS}(?:\s+(?:me|us|out|up))*\s+(?:{_WEB}\s+(?:for\s+)?)?(?P<things>\S.*?)(?:\s+(?:{_WEB}))?(?:[\s,]+(?:and\s+then|and|then|to|,)\s+(?:then\s+|please\s+|also\s+)?{_PUTS}\b(?P<how>.*))?$", re.I
)
_A_LIST = re.compile(rf"^(?:(?:a|an|the|one)\s+)?(?:(?:{_HOW})\s+)*(?:list(?:ing)?|table|catalog(?:ue)?|roundup)\s+(?:of|with|showing|containing|for|about)\s+", re.I)
_ALL = re.compile(r"^(?:which|what|every(?:\s+single)?|each|all(?:\s+of)?|any|some|the|current|names?\s+of)\s+", re.I)
_TOLD = re.compile(
    r"^(?:facts?|quotes?|articles?|sources|info(?:rmation)?|details?|reasons?|ideas?|tips|ways|steps|web\s?sites?|sites|results?|scores?|news|weather|answers?|questions?|notes?|words?|files?|photos?|pictures?|images?|lyrics|directions|instructions|recipes?|reviews?|statistics|stats|pros|causes|effects|benefits|examples|highlights|points|links?|emails?|tabs?|windows?|apps?|meetings?|events?|reminders?|paragraphs?|sentences?|bullets?|headings?|reports?|summary|summaries|things)\b",
    re.I,
)


def list_restated(text: str) -> str:
    """ "Look up the Netflix approved cameras and save them as a Word document" -> "find all Netflix approved cameras and put them in
    Word". Only with a document or an app named: without one, "show me the cameras" may be a shop, a page or what is open."""
    if len(text) > MAX_CHARS or not re.search(r"\b(?:docs?|document|word|pages|text\s?edit|notes)\b", text, re.I):
        return ""
    said, place = _plain(text), ""
    if (m := re.match(rf"^{_LEAD}(?:{_VERB}|open)\s+{_DET}{_HOLDS}\s+(?:and\s+|then\s+)*(?:with|of|for|listing|showing|containing|that\s+(?:lists|has|shows|contains|includes)|to\s+list|list|about)\s+", said, re.I)) and not _SAME_NOUN.search(said):
        place, said = _held(m), f"find {said[m.end() :]}"
    for m in list(_PLACE.finditer(said))[::-1]:
        place, said = place if place and place != "a document" else _held(m), _without(said, m)
    if not place and (m := re.search(rf"[\s,]+(?:and|then)\s+(?:then\s+)?(?:make|create|start|open|write|generate|build|prepare)\s+(?:(?:it|them|that|this)\s+(?:into\s+)?)?{_DET}{_HOLDS}\b(?:\s+(?:with|of|from|for|containing|out\s+of)\s+(?:it|them|that|this|(?:all\s+)?(?:the|their)\s+(?:lists?|names?|results?|findings|info(?:rmation)?|movies|cameras|titles?)))?", said, re.I)):
        place, said = _held(m), said[: m.start()]
    if not place and (m := _LAST.search(said)):
        place, said = _held(m), said[: m.start()]
    said, _, after = said.partition(_MARK)
    if _more_to_do(after):
        return ""
    said = _SURE.sub("", said)
    if not place or _MORE.search(said) or not (m := _LIST.match(said)):
        return ""
    if m["how"] and re.search(r"\b(?:and|then)\s+(?!(?:prices?|photos?|pictures?|names?|costs?|their|its|the|a)\b)\w+", m["how"]):
        return ""
    things = re.sub(rf"\s+(?:{_WEB})\b", "", m["things"], flags=re.I).strip(" ,.;:!?")
    if re.match(r"(?:why|how|what|where|when|who|whether|if|about|for|into|up|to|out)\b", things, re.I):
        return ""  # "research why bread rises" is a question
    listed = _A_LIST.match(things)
    if (m2 := re.match(r"(?P<t>.+?)\s+(?:list|table)$", things, re.I)) and not _THEIRS.search(m2["t"]) and " " in m2["t"].strip():
        listed, things = m2, m2["t"]
    things = _A_LIST.sub("", things)
    every = re.match(r"(?:every|each)\b", things, re.I)
    things = re.sub(r"\bthat's\b", "that is", things)
    while (cut := _ALL.sub("", things)) != things:
        things = cut
    head = re.split(r"\s+(?:of|in|from|at|on|that|which|who|for|with|to|are|is|under|over|between|about|and|less|more|cheaper|plus|priced|costing|still|receiving|getting|below|by)\b", things)[0]
    made = re.match(rf"{_LEAD}(?:make|create|write|build|generate|prepare|put|produce|draft|type|need|want|record|document|note|add|save|include|enter|check|see|have)\b", said, re.I)
    if made and place == "Notes" or re.search(r"\b(?:points|ideas|groceries|chores|tasks|to-?dos?|pros|cons|goals|paper|text|content|essay|findings|gifts?|errands|items|expenses|guests|contacts|birthdays|resources|sources|quotes|articles|websites|facts)\b", things, re.I):
        return ""  # their own list, or not a list of things
    if not things or _TOLD.match(things) or _THEIRS.search(re.sub(r"\btheir\b|(?<=\w)\s+that\b(?=\s+\w)", "", things)) or not (every or re.search(r"[a-rt-z]s$|movies|people|series$", head, re.I)) or (_SAME_NOUN.search(head) and not listed):
        return ""
    how = re.sub(r"^\s*(?:them|it|that|the\s+list|this)\b", "", m["how"] or "").strip(" ,.")
    how = f" {how}" if re.search(r"\b(?:photos?|pictures?|prices?|images?|names?|years?)\b", how, re.I) else ""
    return f"find all {things} and put them{how} in {place}"
