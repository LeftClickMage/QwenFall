"""Does the user want words on screen, or words typed into an app?

Tantis types only when told to. A question, "give me a summary" or "write an
essay about cats" is answered in Tantis's own box; "write it in Notes",
"type ..." or "reply to Anna" is typed. The prompt says so, but small models
still type the answer into whatever app is open, so the loop checks long texts
against the request itself (`Brain._as_answer`)."""

from __future__ import annotations

import asyncio
import re

from ..own_name import OWN_NAME
from ..providers.base import Message

# The user asks for words.
_ASKS = re.compile(
    r"^(?:what|what's|whats|why|how|who|whose|when|where|which|is|are|was|were|does|do|did|should|will|would)\b"
    r"|\bfind out\b(?! if you can)"
    r"|\bfind\b.{0,60}\b(?:most recent|latest|newest|first|last|best[- ]known)\b.{0,30}\b(?:films?|movies?|shorts?|albums?|books?|novels?|songs?|papers?)\b"
    r"|\b(?:tell|give|show|explain|describe|summari[sz]e|summary|solve|calculate|translate|compare|recommend|suggest"
    r"|evaluate|compute|integrate|differentiate|simplify|derive|prove|work out|debug"
    r"|(?:problem|question|exercise) \d+|do (?:number|no\.) ?\d+"
    r"|find (?:the|a|an) (?:\w+ )?(?:value|area|volume|flux|integral|derivative|limit|length|mass|sum|bug|error|mistake)"
    r"|define|(?:name|list) (?:the |all |all the |some |me )?(?:\d+|two|three|four|five|six|seven|eight|nine|ten)|identify"
    r"|overview|rundown|break (?:down|(?:this|it|the \w+) down)"
    r"|answer|essay|poem|story|paragraph|list|ideas?|write|generate|look (?:at|through|up)|read)\b",
    re.I,
)
# The user tells Tantis to put words into an app, or to act after answering.
_PLACE = r"(?:notes?|documents?|docs?|pages?|files?|emails?|e-?mails?|messages?|textedit|word|pages|app|field|box|form|cell|sheet|here|there|chat|doc)"
_TYPES = re.compile(
    r"\b(?:type|types|typed|typing|enter|fill|put|insert|paste|append|replace|rewrite|reply|respond|send|submit|draft"
    r"|jot|note down|write down|write (?:it|that|this) (?:down|up|out)|add|comment|fix|edit|finish|continue"
    r"|open|click|press)\b"
    r"|\b(?:text|message|dm|e-?mail) (?:him|her|them|my|mom|dad)\b"
    r"|\bwrite\s+(?:back|(?:an?|the|my)\s+(?:\w+\s+)?(?:e-?mail|message|reply|letter|note))\b"
    r"|\b(?:make|create|start|new|another|blank)\s+(?:(?:an?|me|the|new|blank)\s+){0,3}(?:note|document|doc|page|file|email|message)\b"
    r"|\b(?:write|make|create|generate|give|save|copy|keep|solve|list|do)\b(?:(?!\bwhat|\bthat's\b|\bwhich\b|\bfrom\b|[.?!;]).)*"
    r"\b(?:in|into|on|onto|to|inside|here)\b(?:\s+\w+){0,3}?\s+" + _PLACE + r"\b"
    r"|\b(?:write|essay|poem|summary|it|that)\s+(?:right\s+)?here\b",
    re.I,
)

_TO_SOMEONE = re.compile(r"\b(?:[Tt]ext|[Mm]essage|DM|[Ee]-?mail) [A-Z][a-z]+\b")
# "How do I open a file?" asks; only what comes after "and" can be an order.
_QUESTION = re.compile(r"^(?:what|what's|whats|why|how|who|whose|when|where|which|is|are|was|were|does|do|did)\b", re.I)


# Words that ask for nothing to be done. 17 December: "This is a test." made
# the 4B type the pointer's position into the app in front and press return.
_CHAT = re.compile(
    r"(?:(?:this|that|it)(?: is|'s)|just)? ?(?:a |another |only a |just a )?test(?:ing)?(?: (?:test(?:ing)?|1|one|2|two|3|three|123|one two three))*"
    r"|(?:hi|hello|hey|hiya|yo|sup|howdy|good (?:morning|afternoon|evening|night))(?: there| again)?"
    r"|(?:ok(?:ay)?|cool|nice|great|awesome|perfect|got it|i see|alright|all right|good|sounds good)(?:,? (?:thanks?|thank you|cool|nice))?"
    r"|(?:thanks?|thank you|ty|cheers)(?: (?:so|very) much| a lot| again)?|(?:good|nice|great) job|well done"
    r"|never ?mind|nvm|forget (?:it|that)|bye|goodbye|good ?bye|see you(?: later)?|later|lol|haha+|hmm+"
    r"|how are you(?: doing)?(?: today)?|how(?:'s| is) it going|what'?s up|wh?at'?s good"
    r"|(?:are|r) (?:you|u) (?:there|listening|awake|working|on)|can (?:you|u) hear me|do you hear me|(?:you|u) there"
    r"|(?:i'?m|i am) (?:just )?testing(?: you| this| it)?",
    re.I,
)


def is_chat(task: str) -> bool:
    """ "This is a test.", "hi", "thanks": the user talks, and nothing is to be done."""
    text = re.sub(r"[.!?,…]+", " ", task.strip())
    text = re.sub(
        rf"^(?:(?:hey|ok|okay|oh|so|um|uh|well|{OWN_NAME})\s+)+",
        "",
        text.strip(),
        flags=re.I,
    )
    text = re.sub(rf"\s+(?:{OWN_NAME}|buddy|man|dude)$", "", text.strip(), flags=re.I)
    if re.fullmatch(rf"(?:hey |hi |hello )?{OWN_NAME}", text.strip(), flags=re.I):
        return True  # only its name
    return bool(_CHAT.fullmatch(re.sub(r"\s+", " ", text).strip()))


# "Which open movie came out in 2010": a kind of thing, not something to open.
_OPEN_KIND = re.compile(
    r"\bopen[- ](?=(?:movies?|films?|source|world|air|water|access|mic|beta|championships?)\b)(?<!\bto open[- ])(?<!^open[- ])",
    re.I,
)


def wants_answer(task: str) -> bool:
    """True when `task` asks for words and does not say to type them anywhere.
    False when unsure, and for other languages: the model decides then."""
    # "Can you", "please" and the like say nothing about which of the two it is.
    text = re.sub(
        rf"^(?:(?:hey|ok|okay|please|can you|could you|would you|will you|{OWN_NAME})[\s,]+)+",
        "",
        task.strip(),
        flags=re.I,
    )
    text = _OPEN_KIND.sub("", text)
    if not _ASKS.search(text):
        return False
    orders = " ".join(re.split(r"\b(?:and|then)\b|[.?!;]", text)[1:]) if _QUESTION.match(text) else text
    return not (_TYPES.search(orders) or _TO_SOMEONE.search(orders))


# Words that point at something on this Mac, on the web, or that changes from
# day to day: then the answer may take clicks and typing to find.
_LOOKS_AT = re.compile(
    r"\b(?:my|mine|our|ours|this|these|those|here|screen|page|site|website|tab|window|app|apps|file|files|folder"
    r"|calendar|mail|e-?mails?|inbox|messages?|notes?|reminders?|documents?|docs?|pdf|spreadsheet|web|online|internet"
    r"|search|google|look (?:it |that )?up|find|check|latest|newest|recent|today|tonight|tomorrow|yesterday|now"
    r"|current(?:ly)?|price|prices|cost|weather|forecast|news|score|scores|stocks?|url|link|youtube|wikipedia"
    r"|selected|highlight(?:ed|s)?|the text|clipboard|photos?|pictures?|images?|videos?|open|opened|type|typed|paste"
    r"|buttons?|controls?|fields?|box|boxes|menus?|icons?|choices?|options?|settings?|cursor|mouse|it|that|above|below)\b",
    re.I,
)
# A request for words, said plainly: a wh-question, or something to write or explain.
_KNOWS = re.compile(
    r"^(?:(?:hey|ok|okay|please|so|can you|could you|would you|will you)[\s,]+)*(?:who|what|when|where|why|how|which)\b"
    r"|\b(?:essay|poem|story|joke|haiku|explain|describe|define|definition|translate|tell me about"
    r"|(?:write|give) (?:me )?(?:a|an)\b)",
    re.I,
)


# "message Sarah", "text Mom that...", "send a message to Sarah": a chat with
# one person. Not mail, which has a To field to type into.
_TITLE = r"(?:(?:uncle|aunt|auntie|aunty|grandma|grandpa|cousin|coach|professor|prof|doctor|dr|mr|mrs|ms|miss)\b\.?\s+(?=[^\W\d_]))"
_NAME = rf"((?:{_TITLE})?[^\W\d_]+(?:[-'][^\W\d_]+)*)(?![^\W\d_])"
_CHAT_TO = re.compile(
    r"\b(?P<how>i?message|text(?: back)?|dm|whats ?app|send (?:a |an )?(?:i?message|text|dm) to|reply to|write to|chat with|tell)"
    rf"\s+(?:to\s+)?(?:my\s+(?=(?:mom|dad|mum|grandma|grandpa)\b))?{_NAME}",
    re.I,
)
# "Send Nora a message", "say hi to Nora in Messages", "ask Nora if she is coming".
_CHAT_TOO = (
    re.compile(rf"\b(?P<how>send|shoot|drop|write|give)\s+(?:my\s+(?=(?:mom|dad|mum|grandma|grandpa)\b))?{_NAME}(?:\s+(?-i:[A-Z])[^\W\d_]+)?\s+(?:an?|another)\s+(?:\w+\s+)?(?:i?message|text|dm)\b", re.I),
    re.compile(rf"\b(?P<how>say|send|write)\b[^.;?!]{{1,120}}?\bto\s+{_NAME}\s+(?:in|on|via|over|through)\s+(?:my\s+|the\s+)?(?:i?messages?|text|whats ?app)\b", re.I),
    re.compile(rf"\b(?P<how>ask)\s+{_NAME}\s+(?:if|whether|to|for|about|what|when|where|how|why|who|which)\b", re.I),
)
# Typed without a capital: only where nothing else can stand.
_CHAT_TO_SMALL = re.compile(
    r"\W*(?:(?:hey|ok|okay|please|can you|could you|would you|will you|um|uh)[\s,]+)*(?:i?message|text|dm|send (?:a )?(?:message|text|dm) to)\s+([a-z]{3,})\s+(?:that|saying)\b.*",
    re.S,
)
# Who is told something, but by typing into their own app or page.
_ASSISTANTS = set("siri alexa google chatgpt gpt gemini claude copilot grok perplexity deepseek meta mistral poe codex cursor kimi qwen reddit youtube spotify".split())
_AND_MORE = re.compile(r"(?:(?:\s*,\s*(?:and\s+)?|\s+and\s+|\s*&\s*)[A-Z][^\W\d_]+(?![^\W\d_]|'))+(?!\s+(?:is|are|was|were|will|have|has|had|can|said|says|want|wants|just|both|also)\b)")
_BY_MAIL = re.compile(r"\b(?:by|via|in|through|on|using|over|with|from|an?)\s+(?:my\s+|the\s+)?e?-?mails?\b(?!\s+(?:address|saying|you|me|her|him|them)\b)", re.I)
_MAIL = re.compile(r"\be?-?mails?\b", re.I)
# "Jordan just sent me a message", "what Jordan wants", "Jordan in my messages app":
# the reply goes to that person. 18 December: "Sure, I'll help you with that."
# was typed into whichever chat was open.
_FROM_THEM = re.compile(
    r"\b((?:[A-Z][a-z]+(?![a-z])(?:[ ]?(?:\d|[A-Z]\w*))*))\s+(?:(?:just|has|had|also)\s+)*"
    r"(?:(?:sent|texted|messaged|asked|told|wrote(?: to)?|dmed|dm'?d|pinged)\s+(?:me|us)\b|(?:wants?|needs?|said|says|asked|is asking)\b"
    r"|(?:in|on|from)\s+(?:my|the)\s+(?:i?messages?|texts?|chats?|dms?)\b)"
)
_REPLIES = re.compile(r"\b(?:send|reply|respond|answer|tell|text|message|write)\b", re.I)
# "Message the three little lambs": a group by its name.
_GROUP_TO = re.compile(
    r"\b(?:message|text|dm|send (?:a |an )?(?:message|text|dm) to|reply to|write to)\s+(?:to\s+)?the\s+"
    r"((?:[\w'&-]+\s+){0,4}?[\w'&-]+?)(?:\s+(?:group ?chat|group|chat))?"
    r"(?=\s+(?:that|saying|and|to|if|whether|about|on|in|asking|telling)\b|\s*[,.:;?!\"]|\s*$)",
    re.I,
)
_NAMED_GROUP = re.compile(
    r"\b(?:message|text|dm|to|in|reply in|write in)\s+(?:the|my|our)\s+((?:[\w'&-]+\s+){0,5}?[\w'&-]+)\s+group(?:\s*chat)?\b",
    re.I,
)
_NOT_A_GROUP = re.compile(
    r"\b(?:app|box|field|window|button|person|guy|one|message|text|last|first|latest|same|answer|note|page)\b", re.I
)
_NUMBER_WORDS = {
    w: str(n) for n, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve".split())
}


def _plain(text: str) -> str:
    """ "Three Little Lambs 🐑" -> "3 little lambs"."""
    return " ".join(_NUMBER_WORDS.get(w, w) for w in re.findall(r"[a-z0-9]+", text.lower()))


_NOT_A_NAME = {
    "messages",
    "me",
    "him",
    "her",
    "them",
    "us",
    "everyone",
    "someone",
    "the",
    "my",
    "a",
    "an",
    "back",
    "that",
    "this",
    "it",
    "what",
    "how",
    "why",
    "when",
    "where",
    "who",
    "which",
    "if",
    "whether",
    "about",
    "you",
    "tantis",
}


def same_name(heard: str, seen: str) -> bool:
    """ "Taran" heard for "Tarun" on screen: one letter off still counts."""
    a, b = heard.lower(), seen.lower()
    # A whole word: 23 December, "Dan" was found in "Jordan", and "Al" in "Alice".
    if re.search(rf"(?<![^\W\d_]){re.escape(a)}(?![^\W\d_])", b) or _plain(heard) and f" {_plain(heard)} " in f" {_plain(seen)} ":
        return True
    if " " in a:  # a group: most of its words, in order
        words = [w for w in _plain(heard).split() if w not in {"the", "a", "and", "of"}]
        return len(words) > 1 and " ".join(words[-2:]) in _plain(seen)
    return len(a) >= 4 and any(_sounds_alike(a, w) for w in re.findall(r"[^\W\d_]+", b))


def _sounds_alike(a: str, b: str) -> bool:
    """ "Taran" and "Tarun", "Marc" and "Mark"; not "Mark" and "Mary", nor "Nora" and "Dora"."""
    other = [{x, y} for x, y in zip(a, b) if x != y]
    return len(a) == len(b) and (not other or len(other) == 1 and any(other[0] <= set(like) for like in ("aeiouy", "ckq", "sz", "vw", "jg")))


_GROUP = re.compile(r",|&|\band\b|\+\s*\d|\b(?:others?|people|group)\b", re.I)


def is_group(name: str) -> bool:
    """ "Mom, Dad & Nora": the name of a conversation with more than one person."""
    return _GROUP.search(name) is not None


def is_their_chat(who: str, seen: str) -> bool:
    """Whether the conversation called `seen` is the one with `who`. 22 December: "Mom, Dad, and Nora" is not Nora's."""
    if not is_group(who):
        words = who.split()  # "Jordan Reed" is "Jordan Miles Reed" too, but not "Jordan Jones"
        return not is_group(seen) and (same_name(who, seen) or len(words) > 1 and all(same_name(w, seen) for w in words))
    a, b = ({w for w in _plain(n).split() if w not in {"the", "and", "a"}} for n in (who, seen))
    # Nobody more than was named: "Jordan, Casey & Sam" is not the one with Jordan and Casey.
    many = [len([n for n in re.split(r",|&|\band\b", name, flags=re.I) if n.strip()]) for name in (who, seen)]
    return a == b or a <= b and many[0] == many[1]


_LET_KNOW = re.compile(r"\blet\s+([A-Z][a-z]+|mom|dad|mum|grandma|grandpa)\s+know\b", re.I)


def _names(m: re.Match, task: str) -> str:
    """The person of a match of `_CHAT_TO` and the like; "" when that is nobody's name."""
    at = m.re.groupindex.get("how", 0) + 1
    name, how = m[at], m["how"].lower() if at > 1 else ""
    if name.lower().endswith("'s"):
        # "Reply to Nora's message", but not "tell Mom's friend".
        if not re.match(r"\s+(?:\w+\s+)?(?:i?message|text|question|dm)\b", task[m.end(at) :], re.I):
            return ""
        name = name[:-2]
    last = name.split()[-1]
    if name.lower() in {"mom", "dad", "mum", "grandma", "grandpa"}:
        return name
    if last.lower() in _NOT_A_NAME | _STARTS | _NOBODY or not last[0].isupper():
        return ""
    if last.lower() in _ASSISTANTS and not re.match(r"i?message|text|dm|send", how):
        return ""
    more = _AND_MORE.match(task, m.end(at))
    if more and re.search(r"\band\b|&", more[0]) and not {w.lower() for w in re.findall(r"[^\W\d_]+", more[0])} - {"and"} & (_NOT_A_NAME | _STARTS | _NOBODY):
        return name + more[0]  # 23 December: "text Nora and Jordan" went to Nora alone
    return name


def chat_with(task: str) -> str:
    """Who a message is for, when the task names one person: "Sarah"."""
    task = task.replace("\u2019", "'")
    if mail := _MAIL.search(task):
        # "Text Nora my email address" is no mail: it speaks of one after the name.
        said = _CHAT_TO.search(task)
        if (
            said is None or mail.start() < said.end() or said["how"].lower().startswith("reply") or not _names(said, task)
            or _BY_MAIL.search(task)
        ):  # fmt: skip
            return ""
    if (m := _NAMED_GROUP.search(task)) and not _NOT_A_GROUP.search(m[1]):
        return m[1]  # "the Jordan and Casey group chat", not Jordan
    for m in (*_CHAT_TO.finditer(task), *_LET_KNOW.finditer(task), *(m for rx in _CHAT_TOO for m in rx.finditer(task))):
        if name := _names(m, task):
            return name
    if (m := _CHAT_TO_SMALL.fullmatch(task)) and m[1] not in _NOT_A_NAME | _STARTS | _NOBODY:
        return m[1]
    if (
        (m := _GROUP_TO.search(task))
        and not _NOT_A_GROUP.search(m[1])
        and not re.search(r"\bmessages?\s+the\b.*\bapp\b", task, re.I)
    ):
        return m[1]
    if _REPLIES.search(task):
        for m in _FROM_THEM.finditer(task):
            for name in re.findall(r"[A-Z][a-z]+", m[1]):  # "So Jordan REED" is Jordan
                if name.lower() not in _NOT_A_NAME | _STARTS:
                    return name
    return ""


# Capitalized only because they start a sentence, or no person.
_STARTS = {
    "he", "she", "they", "we", "i", "so", "can", "could", "please", "someone", "somebody", "everybody", "nobody", "and", "but",
    "google", "apple", "messages", "notes", "safari", "orion", "zen", "chrome", "mail", "also", "then", "check", "look",
}  # fmt: skip

_NOBODY = set(
    "everybody people anyone anybody all app box back your our his their its for with do today tonight tomorrow support customer them text message group chat finder music discord slack"
    " whatsapp instagram telegram messenger".split()
)

# The user wants it looked up, or an exact fact that a small model makes up
# (18 December: "Engineering 101", "ECE 200" for Stanford's hardest classes).
_LOOK_UP = re.compile(
    r"\b(?:look(?:ing)? (?:(?:it|that|this|them|those|these)(?: \w+){0,3} )?up|look up|google (?:it|that|this|them|for)"
    r"|search (?:for|up|it|that|them|online|google|the (?:web|internet))|find (?:it |that |them |those )?(?:out )?online"
    r"|on (?:the )?(?:web|internet|google|online)|(?<!this )(?<!my )(?<!the )research(?!\s+(?:papers?|articles?|projects?|internships?|proposals?|positions?|labs?|groups?|assistants?|opportunit\w+|stud(?:y|ies)|questions?|topics?|interests?|experience))"
    r"|(?:find out|how many|how much|who|what|when|which)\b.{3,80}\b(?:on|from|according to) (?:imdb|wikipedia|reddit|rotten tomatoes|letterboxd|goodreads|yelp|tripadvisor|espn)"
    r"|find\b.{0,60}\b(?:most recent|latest|newest|first|last|best[- ]known)\b.{0,30}\b(?:films?|movies?|shorts?|albums?|books?|novels?|songs?|papers?)"
    r"|find out (?:how|what|who|when|where|why|which|more|about))\b",
    re.I,
)
_EXACT_FACT = re.compile(
    r"\b(?:exact|actual|official|specific|real|correct)\b.{0,40}\b(?:names?|numbers?|codes?|titles?|dates?|address(?:es)?|prices?"
    r"|hours?|phone|courses?|class(?:es)?|models?|versions?|scores?|quotes?|links?|sources?)\b",
    re.I,
)
# What people think, rankings: not something the model knows for a real place.
_OPINION = re.compile(
    r"\b(?:do people (?:think|say|recommend)|people(?:'s)? (?:think|opinions?|say)|according to (?:reddit|people|students|reviews)"
    r"|(?:hardest|easiest|best|worst|top|most popular|highest[- ]rated|best[- ]rated)\b(?:\s+\w+){0,2}\s+"
    r"(?:class(?:es)?|courses?|majors?|professors?|dorms?|restaurants?|places?|hotels?|schools?|colleges?|stores?|shops?|cafes?|bars?|gyms?))\b",
    re.I,
)
# Newer than a small model knows, or the details of one film or show: 20 December, asked why
# Nolan's "The Odyssey" (2026) shows the horse on a beach, the 4B made up five reasons.
_WORKS = r"(?:movies?|films?|tv shows?|shows?|series|seasons?|episodes?|trailers?|documentar(?:y|ies)|albums?|games?|books?|novels?)"
_RECENT = re.compile(
    rf"\b20(?:2[4-9]|[3-9]\d)\b"
    rf"|\b(?i:new|newest|latest|upcoming|recent|newly released|this year's|last year's)\s+(?:\w+\s+){{0,2}}?(?i:{_WORKS}|phones?|iphones?|models?|versions?|releases?)\b"
    rf"|\b(?i:{_WORKS})\b.{{0,40}}\b(?i:by|from|directed by|starring)\s+[A-Z][\w'.-]+"
    rf"|\b[A-Z][\w.-]+(?:\s+[A-Z][\w.-]+)?'s\s+(?:(?i:new|latest|next|upcoming)\s+)?(?i:{_WORKS})\b"
    rf"|\b(?i:in|of)\s+(?i:the|this|that|his|her|their)\s+(?:[\w'-]+\s+){{0,3}}?(?i:movie|film|show|series|episode|trailer)\b"
    # What changes: who won, who holds a job now, what something costs.
    r"|\b(?i:(?:last|this|next) (?:year|season|month|week)|current(?:ly)?|right now|nowadays|these days|so far|as of now|who won|who is winning|net worth"
    r"|how much (?:does|do|is|are|did) .{1,40}\b(?:cost|worth|charge)|(?:price|cost) of)\b"
)
# What only today's web knows (22 December: "what are the opening hours for Blue Bean Coffee" counted as known).
_CHANGES = re.compile(
    r"\b(?:(?:opening|closing|business|store) hours|hours (?:for|of) (?:the )?[A-Z]|what time (?:does|do|is|are) .{2,60}\b(?:open|close|closed|start|end)s?\b|(?:open|closed) (?:today|tonight|tomorrow|now|right now|on \w+day)"
    r"|weather|forecast|temperature (?:outside|today|tonight|tomorrow|in [A-Z])|(?:going to|gonna|will it|does it) (?:rain|snow)|(?:rain|snow|sunny|cold|hot|warm) (?:today|tonight|tomorrow|outside|this week)"
    r"|headlines?|(?:latest|local|world|today's|breaking|the) news|(?:score|result)s? (?:of|for|from|in) (?:the|last|today)|sports scores?|(?:win|won|lose|lost|beat|playing|play) .{0,40}\b(?:last night|tonight|today|yesterday)"
    r"|price (?:check|of|for|on)|current price|stock price|(?:tickets?|flights?) (?:to|for|cost)|gas prices?|exchange rate|traffic)\b",
    re.I,
)
_ASKS_FOR = re.compile(r"^\W*(?:(?:hey|ok|okay|please|can you|could you|will you|i need|i want)\W+)*(?:check|show|tell|give|get|look|see|search|find|price check|what|how|is|are|will|does|do|did|when|who)\b", re.I)
_OWN = re.compile(r"\b(?:app|my (?:notes?|calendar|mail|e-?mail|messages?|inbox|files?|folder|screen|class|lab|exam|shift)|this (?:page|article|site|chart|graph|table|story|post)|on (?:my|the) screen|text (?:it|him|her|them)|send|message|notes?)\b", re.I)
_HERE = re.compile(
    r"\b(?:screen|this page|the page|my notes?|this document|this file|problem|question \d+|in (?:my|the) (?:code|essay))\b",
    re.I,
)


def wants_lookup(task: str) -> bool:
    """The answer has to come from the web, not from the model's memory."""
    if _HERE.search(task):
        return False
    return bool(
        _LOOK_UP.search(task)
        or _EXACT_FACT.search(task)
        or _OPINION.search(task)
        or _RECENT.search(task)
        and wants_answer(task)
        or _CHANGES.search(task)
        and _ASKS_FOR.search(task)
        and not _OWN.search(task)
    )


def from_knowledge(task: str) -> bool:
    """ "Who's the president of the United States?", "Give me an essay about
    the Great Depression": words the model can write as they are, with nothing
    to click or type on the way (17 December: a click and Return in Notes
    before an essay; typing into the White House page before an answer)."""
    return wants_answer(task) and bool(_KNOWS.search(task)) and not _LOOKS_AT.search(task) and not wants_lookup(task)


_HOW_SHORT = re.compile(r"\b(?:answer|reply)[^.?!]*\bconcise way\b", re.I)  # what Tantis adds to a question for Gemini


def echoes(said: str, task: str) -> bool:
    """`said` is the user's own question and nothing more, so it answers nothing."""
    words = lambda t: re.findall(r"\w+", _HOW_SHORT.sub("", t).lower())  # noqa: E731
    return is_question(task) and len(words(task)) >= 4 and words(said) == words(task)


def is_question(task: str) -> bool:
    """ "When is my dentist appointment?": whatever was done on the way, the user waits for words."""
    return bool(_QUESTION.match(task.strip())) and wants_answer(task)


# Right after an answer, words that can only be about that answer.
_REVISES = re.compile(
    r"^(?:include|exclude|leave out|mention|factor in|account for|take into account|assume"
    r"|expand|elaborate|shorten|simplify|rephrase|reword|recalculate|recheck|double[- ]check|go deeper|more detail"
    r"|redo (?:it|that|the (?:math|calculation|answer))|try (?:it |that )?again|be more|you (?:forgot|missed|left out|did ?n[o']t)"
    r"|(?:that|this|it)(?:'s| is| was) (?:wrong|not right|incorrect|not correct)"
    r"|make (?:it|that|the answer) (?:a (?:bit|little) )?(?:shorter|longer|simpler|clearer|more|less)"
    r"|in (?:simpler|plain|fewer)|add\b.*\b(?:to (?:the|your|that) (?:answer|total|sum|explanation)|as well|too)\b)\b",
    re.I,
)
_ACTS = re.compile(
    r"\b(?:type|enter|fill|insert|paste|send|submit|open|click|press|reply|draft|attach\w*)\b"
    r"|\b(?:in|into|on|onto|to)\b(?:\s+\w+){0,3}?\s+" + _PLACE + r"\b",
    re.I,
)


def asks_to_act(task: str) -> bool:
    """True when a follow-up wants something done with the answer ("put it in my notes")."""
    return bool(_ACTS.search(task) or _TYPES.search(task))


# Something to do or to find, also when it refers to the last task.
_NEW = re.compile(
    r"^(?:(?:hey|ok|okay|no|so|uh|um|and|now|then|also|please|can you|could you|would you|will you|i want (?:you )?to|actually)[\s,]+)*"
    r"(?:go|find|look|search|google|pull|bring|open|show me (?:the|his|her|their|a) \w+|scroll|play|pause|watch|close|switch|return|navigate|take me|visit"
    r"|delete|remove|select|choose|pick|download|save|copy|who|when|where|check|start|stop|skip|next)\b",
    re.I,
)


def asks_for_new(task: str) -> bool:
    """ "Go back to IMDb", "find his latest film", "who directed it": not a change to the last answer."""
    return bool(_NEW.match(task.strip())) and not revises_answer(task)


_SOMEONE = re.compile(
    r"\b(?:he|him|his|she|her|hers|their)\b|\b(?:that|this|the same) (?:movie|film|actor|person|guy|director|channel|artist|band|game|company|place)\b",
    re.I,
)
_A_NAME = re.compile(r"(?<=[a-z,] )(?!I\b|I'|IMDb|YouTube|Google|Tantis|Notes|Safari|Wikipedia)[A-Z][A-Za-z]+")


def points_back(task: str) -> bool:
    """ "his films", with nobody in the request whose films they are."""
    m = _SOMEONE.search(task)
    return m is not None and not _A_NAME.search(task[: m.start()]) and len(task.split()) <= 30


STAND_ALONE = """What a user asked their computer assistant before, oldest first:
{earlier}

Now the user says: "{task}"

Write that last sentence again, with the name of the person or thing instead of the word that points back (his, her, that film). Change nothing else and answer nothing. If you do not know who or what is meant, write the sentence as it is. Reply with the sentence only."""


async def stand_alone(provider, earlier: list[tuple[str, str]], task: str, timeout: float = 6.0) -> str:
    """`task` with the names that it only points at. The same words when the
    model wrote something else: every new word has to come from before."""
    rows = "\n".join(f'- "{q}" ({a})' for q, a in earlier)
    said = ""
    try:
        async with asyncio.timeout(timeout):
            async for chunk in provider.stream(
                [Message("user", STAND_ALONE.format(earlier=rows, task=task))], max_tokens=80
            ):
                said += chunk
    except Exception:
        return task
    said = said.strip().splitlines()[0].strip().strip('"“”') if said.strip() else ""

    def words(s: str) -> list[str]:
        return re.findall(r"[a-z0-9]+", re.sub(r"['’]s\b", "", s.lower()))

    before, now = words(task), words(said)
    added = [w for w in now if w not in before]
    lost = [w for w in before if w not in now]
    known = set(words(rows))
    if not added or len(added) > 6 or len(lost) > 3 or any(w not in known for w in added):
        return task
    return said


FOLLOW_UP_PROMPT = """Two things a user said to their computer assistant, one right after the other.
First: {question}
Result: {result}
Then: {task}

Is the second a follow-up: does it continue, change, correct or refer to the first or its result? Or is it a new request that makes sense on its own and has nothing to do with the first?
Reply with one word: followup or new"""


# Words that point back at something. A longer request without any makes sense
# on its own, whatever a small model says: a 4B took "find me a chocolate cake
# recipe" for a follow-up to a YouTube search, and then did that one again.
_REFERS = re.compile(
    r"\b(?:it|its|that|this|those|these|them|they|their|he|she|him|her|his|again|also|instead|another|others?|same|more"
    r"|less|else|ones?|first|second|third|next|previous|last|earlier|before|too|now|back|still|answers?|results?|continue"
    r"|finish|keep|steps?|wrong|mistake|mean|meant|why|shorter|longer|simpler|clearer|there|undo|redo|but|and then|so"
    r"|you (?:just |already )?(?:said|wrote|gave|got|did|forgot|missed|made|opened|found|provided|mentioned|recommended|suggested|listed|named|told|showed|picked))\b",
    re.I,
)


# "Summarize this page": the "this" is what is on the screen, and nothing said before. Each such request waited some 0.7 s
# for the small model to say so (28 December 2026).
_ON_SCREEN = re.compile(r"\bthis (?:page|video|web ?page|website|site|tab|window|screen)\b|\bon (?:the|my) screen\b", re.I)
_OF_THE_PAGE = re.compile(r"\bthis (?:page|video|web ?page|website|site|tab)\b", re.I)


def of_the_page(task: str) -> bool:
    """ "Now summarize this page": about what is on the screen, so the answer that was just given is not the thing to change."""
    return bool(_OF_THE_PAGE.search(task)) and not revises_answer(task)


_AND_SO = re.compile(r"\W*(?:and|what about|how about)\b", re.I)  # "and this page?": the question before, of this one


def may_follow_up(task: str) -> bool:
    """False when nothing in `task` can refer to an earlier one."""
    rest = _ON_SCREEN.sub(" ", task)
    if rest != task and not _AND_SO.match(task):
        return bool(_REFERS.search(rest))  # also a short one: it has said what it is about
    return len(task.split()) <= 4 or bool(_REFERS.search(task))


FOLLOWS_UP = "This task follows up on the last of the earlier tasks: go on from its result."


async def follows(provider, question: str, result: str, task: str, timeout: float = 2.5) -> bool | None:
    """Asks the planner's model whether `task` follows up on the one before. None when it does not say."""
    text = ""
    prompt = FOLLOW_UP_PROMPT.format(question=question, result=result, task=task)
    try:
        async with asyncio.timeout(timeout):
            async for chunk in provider.stream([Message("user", prompt)], max_tokens=16):
                text += chunk
    except Exception:  # the task itself reports a model that does not answer
        return None
    word = re.sub(r"[^a-z]", "", text.lower())
    return True if word.startswith("followup") else False if word.startswith("new") else None


def revises_answer(task: str) -> bool:
    """True when `task`, said right after an answer, asks to change that answer
    ("include the four bytes", "you forgot the space") and names nothing to act on."""
    text = re.sub(
        rf"^(?:(?:hey|ok|okay|no|wait|sorry|actually|also|but|and|now|please|can you|could you|would you|will you|{OWN_NAME})[\s,]+)+",
        "",
        task.strip(),
        flags=re.I,
    )
    return bool(_REVISES.search(text)) and not _ACTS.search(text)
