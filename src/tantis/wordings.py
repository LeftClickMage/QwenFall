"""Other words for what Tantis can already do: "take the captions off" is
"turn off captions", "crank it up all the way" is "volume 100%".

Every ability has rules that read a request (instant.py, skips.py,
brain/video_asks.py, brain/videos.py). A wording that none of them knew went to
the model, which looks at the screen and takes 5 to 60 s. Here such a wording
becomes one that the rules know, so an ability is written once and its
wordings are kept apart from it. Only a whole request counts, never a part of
one: "tell Sam to pause the video" stays as it is. tests/data/wordings.txt has
the wordings that have to work, and requests that must not be taken for one.
"""

from __future__ import annotations

import re

MAX_CHARS = 160
_BEFORE = re.compile(
    r"^(?:(?:(?:hey|ok|okay)\s+)?(?:siri|google|alexa|computer)\s*[,.!]\s*|(?:hey|ok|okay|alright|so|now|then|and|just|please|yo|yeah|yep|bro|dude|man|bruh|uh+|um+|quickly|actually|excuse\s+me|sorry|hi|hello|oh+|oops|whoops|wait|hold\s+on|hang\s+on)[\s,]+"
    r"|(?:can|could|would|will)\s+(?:you|we|i)\s+(?:please\s+|just\s+|go\s+ahead\s+and\s+)*(?=\S)"
    r"|(?:i\s+(?:want|need)|i'd\s+like|i\s+would\s+like)\s+(?:you\s+)?to\s+|let's\s+|let\s+us\s+|(?:let\s+me|help\s+me|i\s+wanna|you\s+can)\s+"
    r"|go\s+ahead\s+and\s+|try\s+to\s+|try\s+and\s+|find\s+and\s+(?=open\b)"
    r"|(?:would|will|could)\s+you\s+be\s+(?:so\s+)?(?:kind|nice|good)\s+(?:enough\s+)?(?:as\s+)?to\s+|(?:is\s+(?:it\s+possible|there\s+(?:a|any)\s+way)|find\s+a\s+way|be\s+so\s+kind\s+as|i\s+(?:am|'m)\s+trying|i'm\s+trying)\s+(?:for\s+you\s+)?to\s+"
    r"|(?:i\s+(?:was|am)\s+wondering\s+if|do\s+you\s+think|i(?:'d|\s+would)\s+(?:appreciate\s+it|be\s+grateful)\s+if|if\s+you\s+(?:don't|wouldn't|do\s+not)\s+mind,?)\s+(?:(?:you|we)\s+(?:can|could|would)\s+)?)+",
    re.I,
)
# "Would you mind turning off the captions": the verb as it is said without that
_MIND = re.compile(r"^(?:(?:please|hey|hi|um|uh)[\s,]+)*(?:would|do)\s+you\s+mind\s+(?P<v>[a-z]+?)ing\b", re.I)
_DOUBLED = re.compile(r"(?:tt|pp|nn|gg|bb|dd|mm|rr)$")
_NO_E = ("clos", "mut", "tak", "minimiz", "minimis", "mak", "hid", "resum", "sav", "paus", "remov", "mov", "writ", "typ", "chang", "summariz", "restor", "reduc", "increas", "decreas", "silenc", "activat", "enabl", "disabl", "giv", "plac", "resiz", "relocat", "locat", "arrang", "maximiz", "maximis", "replicat", "duplicat", "navigat", "brows", "leav", "exercis", "continu", "toggl", "revers", "advanc", "eras", "stor", "delet", "renam", "creat", "shar", "generat", "prepar", "compos", "compil", "outlin", "provid", "describ", "includ", "combin", "compar", "structur", "shap", "updat", "translat", "execut", "complet", "schedul", "captur")
# What is looked at, said on top: "this page I am looking at", "this window that is open"
_THE_ONE = re.compile(r"\s+(?:(?:that|which)\s+)?(?:(?:i\s+am|i'm|we're|we\s+are)\s+(?:currently\s+)?(?:looking\s+at|on|seeing|viewing|reading|watching|using)|(?:is|are)\s+(?:currently\s+)?(?:open|showing|up|(?:on|in\s+front\s+of)\s+(?:my|the|me)(?:\s+(?:computer\s+)?screen)?)|(?:i\s+have|i've\s+got)\s+open)(?:\s+(?:right\s+)?now)?$", re.I)
# "The little window" is another one than the window in front: a small video, perhaps (23 December).
_LITTLE = re.compile(r"\b(this|that|the|my)\s+(?:little(?!\s+window)|current|whole)\s+(?=(?:web\s*)?(?:page|tab|window|app|application|program|document|video|site|website)\b)", re.I)


def _verb(stem: str) -> str:
    low = stem.lower()
    ends_so = re.search(r"[a-z]{2}(?:[lmcgnrtdu]at|[pt]ur|[^aeiou][st]or|gnor|plor)$", low) and low not in ("treat", "defeat", "format", "monitor", "retreat", "threat")  # "calculating"
    return stem + "e" if low in _NO_E or low in ("us", "past", "stor") or ends_so or re.search(r"[^cvz][cvz]$", low) else stem[:-1] if _DOUBLED.search(low) and low not in ("add", "pull") else stem


_AFTER = re.compile(
    r"(?:[\s,]+(?:please|for\s+me|real\s+quick|really\s+quick|quickly|right\s+now|now|(?:thanks|thank\s+you)(?:\s+(?:so|very)\s+much|\s+a\s+lot)?|bro|dude|man|bruh|my\s+guy|if\s+you\s+(?:can|could|would|please|(?:don't|wouldn't|do\s+not|would\s+not)\s+mind)|if\s+(?:that's|that\s+is|it's)\s+(?:ok|okay|all\s*right|possible)|so\s+(?:that\s+)?i\s+(?:can|could)\s+(?!not\b)\S.*|on\s+(?:my|this|the)\s+(?:computer|mac|laptop)|real\s+fast|quick|asap|for\s+(?:a|one)\s+(?:sec|second|minute|moment|bit)|or\s+(?:something|whatever|so)))+$",
    re.I,
)


# Words that are to stay as they were said: "type um, hello", "write a note that says ...".
_KEEPS = re.compile(r"\b(?:type|typing|write|says?|saying|dictate|spell|text|message|reply|respond|email|e-mail|notes?(?=\s+(?:that|saying|about|to|for|with|down|called|titled)\b|\s*:)|reminder|remember|translate|caption it|titled?|quote|post|tweet|comment)\b|[\"\u201c\u201d\n]", re.I)
_UM = r"(?:u+h+m*|u+m+|e+r+m+|e+rm*|h+m+|mm+|ah+)"
_FILLER = rf"(?:{_UM}|like|you know|i mean|i guess|basically|or whatever|or something)"
_GAP = r"(?:\s*(?:,|\.{2,}|\u2026|\u2014|--)\s*)"
_FILLS = [
    re.compile(rf"^\W*(?:(?:{_UM}|(?:so|and|but|okay|ok|yeah)\s+like|like|you know|i mean|basically|so|okay|ok|well|yeah|yo|hey|alright)(?:{_GAP}|\s+(?={_UM}\b))|{_UM}\s+)+", re.I),  # at the start: "like, scroll down"
    re.compile(rf"(?:{_GAP}{_FILLER})+(?:{_GAP}|\W*$)|{_GAP}{_UM}\s+|\s+{_UM}(?:{_GAP}|\s+|\W*$)", re.I),  # set off by commas, or no word at all
]
# "Can you like, mute it", "skip ahead like ten seconds" (23 December): no comma sets this "like" apart. Never "make it look like",
# "can you like this video" (that one is to be liked) or "play Just Like, Heaven".
_LIKE = re.compile(
    r"(?P<a>(?:\b(?:can|could|will|would)\s+you(?:\s+just)?|^\W*(?:just|so|please)))\s+like(?:\s*,(?!\s*(?:this|that|the|it|his|her|their|my|a)\b)\s*|\s+(?=(?:pause|play|resume|skip|go|turn|mute|unmute|scroll|open|close|set|put|make|speed|slow|rewind|restart|start|stop|zoom|reload|refresh|switch|quit|search|look\s+up|pull\s+up|take|show)\s+\S))"
    r"|(?P<c>\b(?:to|at))\s+like\s*,?\s+(?=(?:\d[\d.:]*x?|(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|fifteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)(?:[\s-](?:one|two|three|four|five|six|seven|eight|nine))?|half|max|(?:double|normal|regular|half|quarter|twice\s+the)\s+speed)\W*$)"
    r"|(?P<b>\b(?:ahead|back|backwards?|forwards?|skip(?:ping)?|rewind|go|to|by|for|at|in|up|down))\s+like\s*,?\s+(?=(?:\d|(?:a|an|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty|thirty|forty|fifty|sixty|ninety|half)\b(?!\s+of\b))[\w\s.:-]{0,24}\b(?:seconds?|secs?|minutes?|mins?|hours?|percent|half|times|speed)\b)",
    re.I,
)
_TWICE = re.compile(r"\b([a-z']+(?:\s+[a-z']+){0,3})(?:\s*(?:,|\.{2,}|\u2026|\u2014|--)\s*)\1\b", re.I)  # "the... the page", "scroll, scroll down"
# A name can be doubled too: "play New York, New York" looked for "New York" (23 December).
_NAMED_TWICE = re.compile(r"\b(?:[Pp]lay|[Ww]atch|[Ss]earch|[Ff]ind|[Gg]oogle|[Ll]ook(?:ing)?\s+(?:up|for)|[Pp]ut\s+on)\b.*?\b([A-Z][\w']*(?:\s+[A-Z][\w']*){0,3}),\s*\1\b(?!')")
_DOTS = re.compile(r"\s*(?:\.{2,}|\u2026)\s*(?=\S)")
_SPOKEN_SITE = re.compile(r"\b(?!(?:the|an) )([a-z0-9-]{2,}) dot (com|org|net|edu|io|gov|tv|ai|co|app|dev|me|us|uk)\b", re.I)
_MISHEARD = [(re.compile(rx, re.I), right) for rx, right in ((r"\bcapshuns?\b|\bcap shuns\b", "captions"), (r"\b(?:you|u) ?tube\b", "YouTube"), (r"\bvidjos?\b|\bvidya\b", "video"), (r"\bg ?mail\b", "Gmail"),
    # A card or a camera, letter by letter: "the x q d card", "f s seven"
    (r"\b(?:x|ex)[ .-]?(?:q|cue|queue)[ .-]?d\b", "XQD"), (r"\bf[ .-]?s[ .-]?(?:7|seven)\b", "FS7"), (r"\bs[ .-]?x[ .-]?s\b(?= card)", "SxS"), (r"\b(?:s d|esdee|s\.d\.)(?= card)", "SD"), (r"\bc ?f ?express\b", "CFexpress"))]


_CALLED = re.compile(r"^\W*(?:(?:hey|hi|ok|okay|yo)\s+(?:siri|alexa|google|computer|mac|macbook|cortana|assistant|bixby)\b[\s,.!:]*|(?:siri|alexa|cortana|computer)\s*[,.!:]\s*)|,\s*(?:siri|alexa|computer)\s*(?=[.!?]*\s*$)", re.I)


_FIGURES = "zero one two three four five six seven eight nine".split()
_POINT = re.compile(rf"\b({'|'.join(_FIGURES)})\s+point\s+((?:{'|'.join(_FIGURES)})(?:[\s-]+(?:{'|'.join(_FIGURES)}))*)\b", re.I)
_COURTEOUS = re.compile(
    r"^(?:please[\s,]+)?(?:(?:would|will|could|can)\s+you\s+(?:please\s+)?(?:be\s+(?:so\s+)?(?:kind|nice|good)\s+(?:enough\s+)?(?:as\s+)?to\s+|be\s+able\s+to\s+|(?:kindly|possibly|maybe|perhaps)\s+|(?=mind\s+[a-z]+ing\b))|would\s+it\s+be\s+possible\s+(?:for\s+you\s+)?to\s+|is\s+it\s+possible\s+for\s+you\s+to\s+|i(?:'d|\s+would)\s+(?:really\s+)?(?:like|love|want|need)\s+(?:for\s+)?you\s+to\s+|i\s+(?:need|want)\s+you\s+to\s+"
    r"|i\s+(?:was|am)\s+wondering\s+if\s+you\s+(?:can|could)\s+|do\s+you\s+think\s+you\s+(?:can|could)\s+|i(?:'d|\s+would)\s+(?:appreciate\s+it|be\s+grateful)\s+if\s+you\s+(?:can|could|would)\s+|if\s+you\s+(?:don't|wouldn't|do\s+not|would\s+not)\s+mind[\s,]+)(?:please\s+)?", re.I)
_THANKS = re.compile(r"(?:[\s,]+(?:please|thank\s+you(?:\s+(?:so|very)\s+much)?|thanks(?:\s+a\s+lot)?|if\s+you\s+(?:please|would|(?:don't|wouldn't|do\s+not|would\s+not)\s+mind)|if\s+(?:that's|that\s+is|it's)\s+(?:ok|okay|all\s*right|possible)))+(?=[.!?]*$)", re.I)


def plain_ask(text: str) -> str:
    """ "Would you be so kind as to open the Finder, if you wouldn't mind?" -> "open the Finder" (22 December)."""
    said = text.replace("\u2019", "'")
    out = _COURTEOUS.sub("", said, count=1)
    if re.search(r"\b(?:tell|ask|send|say|let\s+\w+\s+know|thank|email|invite|post|title|name|called|named|search|look\s+up|play)\b", _THANKS.sub("", out), re.I) and _THANKS.search(out):
        return text  # "tell Anna thank you": that is what she is to be told
    if m := re.match(r"mind\s+([a-z]+?)ing\b", out, re.I) if out != said else None:
        out = _verb(m[1]) + out[m.end() :]
    if _THANKS.search(out) and len(_THANKS.sub("", out).split()) >= 2:
        out = _THANKS.sub("", out)
    out = out.strip()
    return out[0].upper() + out[1:] if out and out != said else text


def without_ums(text: str) -> str:
    """ "Um, set the volume to, like, half" -> "set the volume to half" (22 December: nearly every ability missed such a
    request). "Like" goes only where commas or dots set it apart. Words that are to be written stay as they are."""
    if len(text) > 600:
        return text
    if (called := _CALLED.sub("", text)).strip() and called != text:
        text = called  # "Hey Siri, what is ...": then "what" is not its first word
    if _KEEPS.search(text):
        out = re.sub(rf"^\W*(?:{_UM}\W+)+", "", text, flags=re.I)
        return out if out.strip() else text
    out = text
    for _ in range(3):
        before = out
        out = _FILLS[0].sub("", out)
        out = _FILLS[1].sub(" ", out)
        out = _LIKE.sub(lambda m: f"{m['a'] or m['b'] or m['c']} ", out)
        if not _NAMED_TWICE.search(out):
            out = _TWICE.sub(r"\1", out)
        if out == before:
            break
    out = _SPOKEN_SITE.sub(r"\1.\2", _SPOKEN_SITE.sub(r"\1.\2", _DOTS.sub(" ", out)))  # twice: "bbc dot co dot uk"
    out = _POINT.sub(lambda m: f"{_FIGURES.index(m[1].lower())}.{''.join(str(_FIGURES.index(w)) for w in re.split(r'[^a-z]+', m[2].lower()))}", out)
    out = plain_ask(out)
    for rx, right in _MISHEARD:
        out = rx.sub(right, out)
    out = " ".join(out.split()) if out != text else text
    return out if re.search(r"\w", out) else text


_CHAT_FIRST = re.compile(
    rf"^(?:(?:{_UM}|oh|hey|yo|so|like|ok|okay|wait|well|just|please|now|alright|you know|if (?:you|u) can|(?:can|could|would|will) (?:you|u)|i(?:'ll)? (?:just )?(?:need|want) (?:you|u) to|(?:just )?go ahead and|be (?:able|willing) to|kindly)\b[\s,.]*)+", re.I)  # fmt: skip
_CHAT_LAST = re.compile(r"(?:[\s,.]+(?:for me|(?:right )?here|(?:right |just )?now|please|okay|ok|yeah|real quick(?:ie|ly)?|if (?:you|u) can|or (?:something|whatever)|like|just))+[\s.,!?]*$", re.I)


def casual(text: str) -> str:
    """ "yo so like can u just write a paper on sleep for me real quick" -> "write a paper on sleep": the 1,000 wordings of 26
    December. Only for a rule that found nothing in the words as they are."""
    said = _CHAT_LAST.sub("", _CHAT_FIRST.sub("", " ".join(text.replace("\u2019", "'").split())))
    said = re.sub(r"^(?:mind|consider|help(?:ing)? me(?: out)? by)\s+([a-z]+?)ing\b", lambda m: _verb(m[1]), said, flags=re.I)
    return re.sub(r"\bu\b", "you", said)


# Why it is wanted, behind a whole request: "... so I can laugh", "... for my break". Not "to send to Sam": more to do.
_WHY = re.compile(
    r"[\s,]+(?=(?:so(?: that)? (?:i|we|my|it)|(?:be)?cause|since (?:i|we|it|my|they)|as (?:i|we) (?:am|need|want|have)|while (?:i|we)|during (?:my|our|the)|before (?:i|we|bed|my|the)|if you (?:can|could|want|don't mind))\b"
    r"|for (?:my (?:break|lunch|commute|own|kids?|evening|night|day|morning|trip|class|project|homework|studies|school|collection)|some|a (?:bit|little|quick|good|laugh|break|while)|fun|entertainment|inspiration|background)\b"
    r"|to (?:see (?:what|how|if|why|his|her|their|the|some)|pass|kill|fill|learn|lighten|brighten|liven|cheer|keep (?:me|my|us)|help (?:me|my)|study|stay|relax|unwind|enjoy|laugh|entertain|satisfy|witness"
    r"|start (?:the|my)|end (?:the|my)|change (?:the|my)|get (?:some|me|my|a|inspired)|find out|make (?:me|my)|improve|catch up|understand|have (?:some|a))\b)",
    re.I,
)


# The same for words that are a whole request before it, so that any "to ..." is a reason, but not what is more to do.
_WHY_AT_ALL = re.compile(
    _WHY.pattern + r"|[\s,]+(?=(?:for (?:my|the|this|later|a|an|tonight|today|us)|while|as (?:i|we|a)|to (?!(?:send|e-?mail|text|message|share|post|show|forward|upload|download|print|copy|put|add|give|mail|me|my|this|the|a|an|it|him|her|them)\b)[a-z]+)\b)",
    re.I,
)


def without_reasons(text: str, whole: bool = False) -> list[str]:
    """The request as it is, then without what it is for, the longest first. With "and" or "then" in that, more may be asked.
    `whole`: the rule that reads it takes only a whole request, with no "to" or "for" of its own."""
    ends = [m.start() for m in (_WHY_AT_ALL if whole else _WHY).finditer(text) if m.start() > 0 and not re.search(r"\b(?:and|then)\b", text[m.end() :], re.I)]
    return [text, *(text[:at].rstrip(" ,.") for at in reversed(ends))]


def trimmed(text: str) -> str:
    """The request without "can you", "for me", "real quick" and the like."""
    said = " ".join(text.replace("\u2019", "'").split()).strip(" .,!?")
    said = _MIND.sub(lambda m: _verb(m["v"]), said)
    said = _AFTER.sub("", _BEFORE.sub("", said)).strip(" .,!?")
    said = re.sub(r"^i(?:'d|\s+would)\s+like\s+", "i want ", said, flags=re.I)  # "I'd like captions"
    said = re.sub(r"^(\w+(?:\s\w+)?)(?:[\s,.!]+\1)+$", r"\1", said, flags=re.I)  # "pause pause pause"
    return _LITTLE.sub(r"\1 ", _THE_ONE.sub("", said))


_VID = r"(?:(?:the|this|that|my)\s+)?(?:you\s?tube\s+)?(?:video|vid|clip|movie|playback|stream|episode|podcast|you\s?tube)"
_IT = rf"(?:{_VID}|it|this|that)"
_START = r"(?:the\s+)?(?:very\s+)?(?:beginning|start)(?:\s+of\s+" + _VID + r")?"
_CC = r"(?:(?:the|my|some|any|those|these)\s+)?(?:(?:you\s?tube|video)\s+)?(?:closed\s+)?(?:captions?|captioning|subtitles?|subs|cc)"
_FOR_IT = rf"(?:\s+(?:on|in|for|from|of)\s+{_IT})?"
_THEATER = r"(?:the\s+)?(?:theat(?:er|re)|cinema)\s+(?:mode|view)"
_FULL = r"full\s*-?\s*screen(?:\s+mode)?"
_PAGE = r"(?:(?:the|this|my|that)\s+)?(?:web\s*)?(?:page|screen|site|website)"
_AD = r"(?:(?:the|this|that|these|those)\s+)?(?:(?:sponsor(?:ed)?|you\s?tube|video)\s+)?(?:ads?|adverts?|advertisements?|commercials?)"
_SOUND = r"(?:(?:the|my|this)\s+)?(?:(?:computer|mac|laptop|system)(?:'s)?\s+)?(?:volume|sound|audio)"
_MAC = r"(?:(?:my|the|this)\s+)?(?:computer|mac|macbook|laptop|speakers?)"
_TAB = r"(?:(?:the|this|that|my)\s+)?(?:current\s+)?tab"
_MORE = r"(?:\s+(?:more|further|again|a\s+(?:bit|little)(?:\s+(?:bit|more))?))?"
_TWO = r"(?:2|two|2\.0)(?:\s*x|\s+times)?"

# (what is said, the same in words that the rules know). The whole request has to match.
_SAME: list[tuple[str, str]] = [
    # a video
    (rf"(?:(?:turn\s+on|enable|activate|use|start|open|switch\s+on|put\s+on|go\s+(?:in)?to|make|put|set|switch|change|have|get)\s+)?(?:(?:the\s+)?you\s?tube(?:'s)?(?:\s+(?:video|player))?)\s+(?:(?:go|be|needs\s+to\s+be|should\s+be|play)\s+)?(?:(?:in|into|to|on)\s+)?{_THEATER}(?:\s+on)?|(?:turn\s+on|enable|activate|use|start|open|switch\s+(?:on|to)|put\s+on|go\s+(?:in)?to)\s+{_THEATER}(?:\s+(?:on|for|in)\s+{_IT})?", "theater mode"),
    (rf"(?:cut|kill|stop|remove|disable|silence|mute|shut\s+off|turn\s+off)\s+(?:the\s+)?(?:sound|audio|noise|volume)\s+(?:on|of|for|in|from)\s+{_VID}|(?:shut|quiet|hush)\s+{_VID}(?:\s+(?:up|now|down\s+completely))|let\s+{_VID}\s+(?:fall|go|be)\s+(?:silent|quiet|mute)", "mute the video"),
    (rf"(?:enable|restore|bring\s+back|give\s+me|put|turn|switch|get)\s+(?:back\s+)?(?:on\s+)?(?:the\s+)?(?:sound|audio)\s+(?:back\s+)?(?:on\s+)?(?:on|of|for|in|to)\s+{_VID}|make\s+{_VID}\s+(?:audible|play\s+(?:the\s+)?sound)|un-?\s?(?:pause|silence|mute)\s+(?:the\s+)?(?:sound|audio)\s+(?:on|of|for|in)\s+{_IT}", "unmute the video"),
    (rf"(?:expand|enlarge|maximi[sz]e|blow\s+up)\s+{_VID}(?:\s+to\s+(?:the\s+)?(?:full|whole)\s+screen)?", "full screen"),
    (rf"(?:play|start|show|watch|run)\s+{_IT}\s+(?:again\s+)?from\s+{_START}\s+(?:again|(?:one|once)\s+more(?:\s+time)?)|(?:reset|set|take|bring)\s+{_VID}\s+(?:back\s+)?to\s+{_START}", "restart the video"),
    (rf"start\s+(?:playing\s+)?{_VID}\s+(?:playing\s+)again|(?:hit|press|click|tap)\s+(?:on\s+)?play\s+(?:on|for)\s+{_IT}|start\s+{_VID}\s+(?:back\s+)?up(?:\s+again)?", "resume the video"),
    (rf"skip\s+{_VID}\s+and\s+(?:go|move|jump|skip)\s+(?:on\s+)?to\s+the\s+next(?:\s+(?:one|video|clip))?|(?:move|go|skip|jump)\s+(?:on\s+|ahead\s+|along\s+)?to\s+the\s+(?:following|next)\s+(?:video|vid|clip)", "next video"),
    (rf"(?:hit|press|click|tap)\s+(?:on\s+)?(?:the\s+)?pause(?:\s+button)?|(?:hold|freeze|halt|stop|pause)\s+(?:playing\s+)?{_VID}|(?:stop\s+playing|pause(?:\s+{_IT})?|(?:video|you\s?tube)\s+pause)", "pause the video"),
    (rf"(?:put|set)\s+{_IT}\s+on\s+pause|make\s+{_IT}\s+(?:stop(?:\s+playing)?|pause)", "pause the video"),
    (rf"(?:hit|press|click|tap)\s+(?:on\s+)?(?:the\s+)?play(?:\s+button)?|(?:un-?\s?pause|resume)(?:\s+{_IT})?|let\s+{_IT}\s+(?:play|continue|keep\s+going)", "resume the video"),
    (rf"(?:carry\s+on|continue|keep|start|resume|go\s+on)\s+(?:playing|watching)(?:\s+{_IT})?(?:\s+again)?|(?:continue|keep\s+playing)\s+{_VID}", "resume the video"),
    (rf"(?:play|start)\s+{_IT}\s+(?:again\s+)?from\s+(?:here|where\s+(?:i|it|we)\s+(?:was|were|stopped|left\s+off|paused))", "resume the video"),
    (rf"mute\s+{_IT}|(?:take|turn|switch|get)\s+(?:the\s+)?(?:sound|audio|volume)\s+off\s+(?:of\s+)?{_VID}|(?:turn|switch)\s+off\s+the\s+(?:sound|audio|volume)\s+(?:of|on|for|in)\s+{_VID}", "mute the video"),
    (rf"(?:turn|switch)\s+{_VID}'s\s+(?:sound|audio|volume)\s+off|make\s+{_VID}\s+(?:silent|quiet|mute)|silence\s+{_VID}|(?:turn|switch)\s+(?:the\s+)?(?:sound|audio)\s+off\s+(?:on|for|in)\s+{_VID}", "mute the video"),
    (rf"unmute\s+{_IT}|(?:take|get|bring)\s+{_IT}\s+off\s+(?:of\s+)?mute", "unmute the video"),
    (rf"(?:turn|put|get|switch|bring|pull)\s+{_CC}\s+(?:back\s+)?(?:on|up){_FOR_IT}|(?:bring|pull)\s+up\s+{_CC}{_FOR_IT}|open\s+{_CC}{_FOR_IT}", "turn on captions"),
    (rf"(?:show(?:\s+me)?|see|have|get|read|display|enable|activate|use|add|start|turn\s+on|put\s+on|switch\s+on|i\s+(?:want|need)|give\s+me|give\s+{_VID})\s+{_CC}{_FOR_IT}|{_CC}\s+(?:back\s+)?on|make\s+{_CC}\s+(?:show(?:\s+up)?|appear|visible)", "turn on captions"),
    (rf"(?:show|see)\s+(?:me\s+)?the\s+words\s+(?:on|of|in|for)\s+{_VID}", "turn on captions"),
    (rf"(?:take|turn|switch|put|get)\s+{_CC}\s+off{_FOR_IT}|(?:take|turn|switch)\s+off\s+{_CC}{_FOR_IT}|(?:remove|hide|disable|deactivate|close|stop|clear|lose|kill|get\s+rid\s+of|no(?:\s+more)?|stop\s+showing)\s+{_CC}{_FOR_IT}", "turn off captions"),
    (rf"i\s+(?:don't|do\s+not)\s+(?:want|need|like)\s+(?:to\s+see\s+)?{_CC}{_FOR_IT}|make\s+{_CC}\s+(?:go\s+away|disappear)|{_CC}\s+(?:off|away)", "turn off captions"),
    (rf"(?:take|get|bring)\s+{_IT}\s+out\s+of\s+{_THEATER}|(?:(?:go|back|get|come)\s+)+out\s+of\s+{_THEATER}|(?:undo|no\s+more|end|exit|leave|quit|stop|close|disable|deactivate|remove|kill|drop|cancel|turn\s+off|switch\s+off|get\s+rid\s+of)\s+(?:(?:the\s+)?you\s?tube(?:'s)?\s+)?{_THEATER}(?:\s+(?:on|for|in)\s+{_IT})?", "exit theater mode"),
    (rf"(?:put|set|switch|change|turn|make|watch|play|open)\s+{_IT}\s+(?:(?:in|into|to|on)\s+)?{_THEATER}|(?:(?:i\s+want|do|set|change\s+to|change|give\s+me|get\s+(?:in|into)|go\s+(?:in|into|to))\s+)?{_THEATER}(?:\s+on)?", "theater mode"),
    (rf"(?:(?:put|set|switch|change|make|turn|open|watch|play)\s+{_IT}\s+)?(?:(?:go|switch|change|get)\s+)?(?:(?:in|into|to)\s+)?(?:the\s+)?{_FULL}(?:\s+{_IT})?|(?:turn\s+on|open|activate|enable|enter|start|use)\s+{_FULL}", "full screen"),
    (rf"(?:get|go|back|come)\s+out\s+of\s+{_FULL}|(?:exit|leave|close|quit|stop|end|turn\s+off|disable)\s+{_FULL}|(?:take|get)\s+{_IT}\s+out\s+of\s+{_FULL}|no\s+more\s+{_FULL}", "exit full screen"),
    (r"(?:(?:play|watch|start|open|click|put\s+on|go\s+to|skip\s+to|jump\s+to|switch\s+to|move\s+(?:on\s+)?to|on\s+to|take\s+me\s+to)\s+)?(?:the\s+)?next\s+(?:you\s?tube\s+)?(?:video|vid|clip)|skip\s+(?:the|this|that)\s+(?:you\s?tube\s+)?(?:video|vid|clip)", "next video"),
    (rf"(?:restart|replay|rewatch)(?:\s+{_IT})?|(?:start|begin)\s+{_IT}\s+(?:over|again)(?:\s+again)?|start\s+(?:over|again)\s+{_VID}|begin\s+{_VID}\s+again", "restart the video"),
    (rf"(?:(?:play|start|watch|begin)\s+(?:{_IT}\s+)?(?:again\s+|over\s+)?from|(?:go|jump|skip|bring\s+(?:it|me)|take\s+(?:it|me))\s+(?:all\s+the\s+way\s+)?(?:back\s+)?to|rewind\s+(?:{_IT}\s+)?(?:all\s+the\s+way\s+)?(?:back\s+)?to)\s+{_START}", "restart the video"),
    (rf"(?:speed\s+(?:up|{_IT}\s+up)|(?:make|play)\s+{_IT}\s+(?:go\s+)?(?:a\s+(?:bit|little)\s+)?faster|(?:play|go)\s+(?:a\s+(?:bit|little)\s+)?faster|(?:a\s+(?:bit|little)\s+)?faster)|(?:increase|raise|turn\s+up)\s+(?:the\s+)?(?:playback\s+|video\s+)?speed", "speed up the video"),
    (rf"(?:slow\s+(?:down|{_IT}\s+down)|(?:make|play)\s+{_IT}\s+(?:go\s+)?(?:a\s+(?:bit|little)\s+)?slower|(?:play|go)\s+(?:a\s+(?:bit|little)\s+)?slower|(?:a\s+(?:bit|little)\s+)?slower)|(?:decrease|lower|reduce|turn\s+down)\s+(?:the\s+)?(?:playback\s+|video\s+)?speed|slow\s+(?:{_IT}\s+down|down\s+{_VID})\s+(?:just\s+)?a\s+(?:bit|little(?:\s+bit)?)", "slow down the video"),
    (rf"double\s+(?:the\s+)?(?:playback\s+|video\s+)?speed(?:\s+of\s+{_IT})?|speed\s+{_IT}\s+up\s+(?:by\s+)?(?:double|two\s+times|twice)|speed\s+up\s+{_IT}\s+(?:by|to)\s+(?:double|{_TWO})(?:\s+speed)?|(?:set|change|put|turn)\s+(?:the\s+)?(?:playback\s+|video\s+)?speed\s+(?:up\s+)?(?:to|at)\s+double|(?:make|have|get|let)\s+{_IT}\s+(?:play|go|run|playing)\s+(?:at|in|on)\s+(?:double(?:\s+speed)?|{_TWO}(?:\s+speed)?)", "play it at 2x"),
    (rf"(?:go|move|scroll)\s+down\s+(?:just\s+)?(?:a\s+(?:little(?:\s+bit)?|bit|tad|touch)|some|slightly)|(?:scroll|move|go)\s+(?:{_PAGE}|this|it)\s+down\s+a\s+(?:bit|little)", "scroll down a bit"),
    (rf"(?:go|move|scroll)\s+up\s+(?:just\s+)?(?:a\s+(?:little(?:\s+bit)?|bit|tad|touch)|some|slightly)|(?:scroll|move|go)\s+(?:{_PAGE}|this|it)\s+up\s+a\s+(?:bit|little)", "scroll up a bit"),
    (r"(?:return|go|head|get|take\s+me|bring\s+me)\s+(?:back\s+)?(?:to\s+)?(?:the\s+)?(?:previous|last|prior)\s+(?:web\s*)?(?:page|site|website|screen)|back\s+(?:one|a)\s+page|(?:one|a)\s+page\s+back|hit\s+(?:the\s+)?back(?:\s+button)?|(?:click|press|tap)\s+(?:the\s+)?back(?:\s+button)?", "go back"),
    (rf"(?:(?:set|change|put|turn)\s+)?(?:the\s+)?(?:playback\s+|video\s+)?speed\s+(?:(?:to|at|up\s+to)\s+)?{_TWO}|(?:put|play|watch|run|speed|set|make)\s+{_IT}\s+(?:up\s+)?(?:(?:on|at|to)\s+{_TWO}(?<!\d)(?<!two)|(?:(?:on|at|to)\s+)?(?:(?:2|two)\s*x|double|{_TWO}\s+speed))(?:\s+(?:the\s+)?speed)?|(?:go|play)\s+(?:at\s+)?(?:2\s*x|double\s+speed)|twice\s+(?:the|as)\s+(?:speed|fast)|double\s+(?:the\s+)?speed", "play it at 2x"),
    (rf"(?:(?:go|put|set|play|make|change|turn)\s+)?(?:(?:{_IT}|the\s+(?:playback\s+)?speed)\s+)?(?:back\s+)?(?:(?:to|at)\s+)?(?:(?:the\s+)?(?:normal|regular|original|default)(?:\s+playback)?(?:\s+speed)|1\s*x(?:\s+speed)?)|(?:set|make|put|change|turn)\s+the\s+(?:playback\s+)?speed\s+(?:back\s+)?(?:to\s+)?(?:normal|regular)|reset\s+the\s+(?:playback\s+)?speed|(?:make|get)\s+the\s+(?:playback\s+)?speed\s+(?:back\s+to\s+)?normal(?:\s+again)?", "normal speed"),
    (rf"(?:skip|close|dismiss|get\s+rid\s+of|get\s+past|get\s+through|go\s+past|remove)\s+{_AD}|(?:press|click|hit|tap)\s+(?:on\s+)?(?:the\s+)?skip(?:\s+ads?)?(?:\s+button)?", "skip the ad"),
    (rf"(?:jump|move|go|get|skip)\s+(?:me\s+)?(?:past|over|through)\s+{_AD}|(?:bypass|ditch|end|stop)\s+{_AD}", "skip the ad"),
    (rf"(?:play|run|show|start|watch)\s+{_IT}\s+(?:over\s+)?again|(?:hit|press|click|tap)\s+(?:the\s+)?replay(?:\s+button)?|(?:play|run|start|show|watch)\s+{_IT}\s+(?:again\s+)?(?:from|at)\s+{_START}(?:\s+again)?|rewind\s+(?:{_IT}\s+)?and\s+(?:play|start)\s+(?:{_IT}\s+)?again", "restart the video"),
    (rf"(?:(?:set|put|get|bring|turn|change)\s+)?(?:the\s+)?(?:playback\s+|video\s+)?speed\s+(?:back\s+)?(?:to\s+|at\s+)?(?:normal|regular|1\s*x)|(?:show|run|play|watch|put|make)\s+{_IT}\s+(?:back\s+)?(?:at|in|to)\s+(?:(?:a|the)\s+)?(?:normal|regular|original)\s+(?:speed|pace|rate)", "normal speed"),
    (rf"(?:play|run|make|show)\s+{_IT}\s+(?:go\s+|play\s+|run\s+)?(?:a\s+(?:bit|little)\s+)?(?:slower|more\s+slowly)|(?:drop|cut|bring\s+down)\s+the\s+(?:playback\s+)?speed(?:\s+(?:on|of)\s+{_IT})?", "slow down the video"),
    (rf"(?:play|run|make|show)\s+{_IT}\s+(?:go\s+|play\s+|run\s+)?(?:a\s+(?:bit|little)\s+)?(?:faster|more\s+quickly)|bump\s+(?:up\s+)?the\s+(?:playback\s+)?speed(?:\s+(?:on|of)\s+{_IT})?", "speed up the video"),
    (rf"(?:hit|toss|throw|kick|get|pop)\s+(?:{_IT}\s+)?(?:in|into|to|on)?\s*{_THEATER}", "theater mode"),
    (rf"(?:kill|ditch|drop|pop\s+out\s+of|break\s+out\s+of|undo|minimi[sz]e)\s+{_FULL}", "exit full screen"),
    (rf"(?:see|have|get|watch|play|put|make)\s+{_IT}\s+(?:in|on|into)\s+(?:the\s+)?{_FULL}|make\s+(?:the|my)\s+screen\s+full|make\s+{_IT}\s+(?:fill|cover|take\s+up)\s+(?:the|my)\s+(?:whole\s+|entire\s+)?screen", "full screen"),
    (r"(?:show(?:\s+me)?|play|give\s+me|watch)\s+the\s+next\s+(?:video|vid|clip|one)(?:\s+(?:on|in)\s+(?:the|my)\s+(?:list|queue|playlist))?|(?:video|vid)\s+next", "next video"),
    (r"(?:hit|press|click|tap)\s+(?:on\s+)?the\s+pause\s+button\s+on\s+the\s+screen|pause\s+(?:this|it)\s+right\s+(?:here|there|now)", "pause the video"),
    (rf"(?:make|play|run|set|have)\s+{_IT}\s+(?:to\s+)?(?:go\s+|play\s+|run\s+)?(?:twice\s+as\s+fast|(?:at|in)\s+(?:double|twice\s+the)\s+speed)", "play it at 2x"),
    (rf"i\s+(?:don't|do\s+not)\s+(?:need|want)\s+(?:the\s+)?{_CC}\s+any\s*more", "turn off captions"),
    (r"(?:make|let)\s+(?:the|my|this)\s+(?:sound|noise|audio)\s+(?:go\s+away|stop)|(?:i\s+(?:want|need)\s+)?(?:it\s+to\s+)?be\s+quiet", "volume mute"),
    (rf"(?:make\s+)?{_SOUND}\s+(?:to\s+)?(?:exactly\s+)?(?:half\s*way|half)|(?:set|put|turn)\s+{_SOUND}\s+to\s+exactly\s+half\s*way", "volume 50%"),
    # the sound of the Mac
    (rf"(?:enable|restore|bring\s+back|give\s+me\s+back|return)\s+{_SOUND}|{_SOUND}\s+(?:back\s+)?on", "unmute the volume"),
    (rf"(?:stop|disable|cut\s+off)\s+(?:all\s+)?(?:of\s+)?{_SOUND}|{_SOUND}\s+off", "volume mute"),
    (rf"(?:bump|boost|raise|increase|up)\s+(?:up\s+)?{_SOUND}(?:\s+up)?(?:\s+a\s+(?:bit|little|notch|tad))?|(?:turn|bump|kick)\s+(?:it|{_SOUND})\s+up\s+a\s+(?:notch|tad|bit|little)", "volume up"),
    (rf"(?:lower|decrease|reduce|drop)\s+{_SOUND}(?:\s+a\s+(?:bit|little|notch|tad))?|(?:turn|bring|take|quiet)\s+(?:it|{_SOUND})\s+down\s+a\s+(?:notch|tad|bit|little)", "volume down"),
    (rf"(?:make|turn|set|put|crank)\s+(?:{_IT}|{_SOUND})\s+(?:up\s+)?(?:all\s+the\s+way\s+up|all\s+the\s+way|as\s+(?:loud|high)\s+as\s+(?:possible|it\s+(?:goes|can(?:\s+go)?)))|max\s+out\s+{_SOUND}|(?:at\s+)?full\s+blast|(?:the\s+)?(?:highest|loudest|max(?:imum)?|full)\s+(?:volume|sound)|crank\s+(?:it|{_SOUND})\s+to\s+(?:the\s+)?max(?:imum)?", "volume 100%"),
    (rf"(?:put|set|have|get|make|turn|bring|leave|i\s+want)?\s*{_SOUND}\s+(?:in|to|at)\s+(?:the\s+)?(?:middle|half\s*way(?:\s+point)?|half)", "volume 50%"),
    (r"i\s+can(?:'t|\s*not)\s+hear\s+(?:it|this|anything|the\s+video|a\s+thing|him|her|them)|(?:it's|this\s+is|that's|it\s+is)\s+too\s+quiet|(?:a\s+)?(?:bit\s+|little\s+)?(?:more|louder)\s+(?:volume|sound)", "volume up"),
    (r"turn\s+(?:up\s+the\s+(?:music|tv|song)|the\s+(?:music|tv|song)\s+up)|(?:sound|audio)\s+up", "volume up"),
    (r"turn\s+(?:down\s+the\s+(?:music|tv|song)|the\s+(?:music|tv|song)\s+down)|(?:sound|audio)\s+down", "volume down"),
    (rf"(?:make|get)\s+(?:{_IT}|{_SOUND})\s+(?:just\s+)?a\s+(?:bit|little(?:\s+bit)?)\s+louder|(?:just\s+)?a\s+(?:bit|little(?:\s+bit)?)\s+louder", "volume up a bit"),
    (rf"(?:make|get)\s+(?:{_IT}|{_SOUND})\s+(?:just\s+)?a\s+(?:bit|little(?:\s+bit)?)\s+(?:quieter|softer|less\s+loud|lower)|(?:just\s+)?a\s+(?:bit|little(?:\s+bit)?)\s+(?:quieter|softer|less\s+loud)", "volume down a bit"),
    (rf"(?:make\s+(?:{_IT}|{_SOUND})\s+)?(?:way|much|a\s+lot)\s+louder", "volume up a lot"),
    (rf"(?:make\s+(?:{_IT}|{_SOUND})\s+)?(?:way|much|a\s+lot)\s+(?:quieter|softer)", "volume down a lot"),
    (rf"shut\s+off\s+{_SOUND}|mute\s+all\s+(?:the\s+)?(?:sound|audio|noise)|make\s+it\s+silent", "volume mute"),
    (r"(?:not\s+(?:so|that|as)|less)\s+loud", "volume down"),
    (rf"(?:pump|crank|turn|jack)\s+(?:up\s+(?:{_SOUND}|it)|(?:{_SOUND}|it)\s+up)|(?:bring|push)\s+(?:up\s+{_SOUND}|{_SOUND}\s+up)|(?:make|get)\s+(?:{_IT}|{_SOUND})\s+(?:a\s+(?:bit|little)\s+)?louder|(?:a\s+(?:bit|little)\s+)?louder|crank\s+{_SOUND}", "volume up"),
    (r"(?:it's|this\s+is|that's|it\s+is|the\s+(?:video|volume|sound)\s+is)\s+(?:way\s+)?too\s+loud|(?:a\s+)?(?:bit\s+|little\s+)?(?:less|quieter)\s+(?:volume|sound)", "volume down"),
    (rf"turn\s+(?:down\s+(?:{_SOUND}|it)|(?:{_SOUND}|it)\s+down)|(?:bring|take)\s+(?:down\s+{_SOUND}|{_SOUND}\s+down)|(?:make|get)\s+(?:{_IT}|{_SOUND})\s+(?:a\s+(?:bit|little)\s+)?(?:quieter|softer|less\s+loud|lower)|(?:a\s+(?:bit|little)\s+)?(?:quieter|softer)", "volume down"),
    (rf"(?:mute|silence|shut\s+up)\s+(?:{_MAC}|{_SOUND}|everything)|(?:no|kill|cut)\s+(?:{_SOUND})|(?:turn|switch)\s+(?:off\s+{_SOUND}|{_SOUND}\s+off)", "volume mute"),
    (rf"unmute\s+(?:{_MAC}|{_SOUND}|everything)|(?:turn|switch)\s+(?:on\s+{_SOUND}|{_SOUND}\s+(?:back\s+)?on)", "unmute the volume"),
    # the page
    (rf"(?:head|race|zip|drop|shoot)\s+(?:all\s+the\s+way\s+)?(?:down\s+)?to\s+the\s+(?:bottom|end)(?:\s+of\s+{_PAGE})?|(?:hit|reach|find|show\s+me)\s+the\s+(?:bottom|end)\s+of\s+{_PAGE}", "scroll to the bottom"),
    (rf"(?:head|race|zip|shoot)\s+(?:all\s+the\s+way\s+)?(?:back\s+)?(?:up\s+)?to\s+the\s+(?:top|start)(?:\s+of\s+{_PAGE})?|(?:hit|reach|show\s+me)\s+the\s+top\s+of\s+{_PAGE}", "scroll to the top"),
    (rf"(?:move|scroll|go|slide|pull|bring)\s+(?:{_PAGE}|the\s+view|this(?:\s+document)?|it)\s+(?:way\s+)?down\s+(?:a\s+(?:lot|bunch|ton)|a\s+whole\s+lot|way\s+(?:more|further))|go\s+(?:way\s+)?down\s+a\s+lot", "scroll down a lot"),
    (r"(?:scroll|go)\s+way\s+down", "scroll down a lot"),
    (r"(?:scroll|go)\s+way\s+up", "scroll up a lot"),
    (r"scroll\s+(?:a\s+(?:little(?:\s+bit)?|bit)|one\s+notch)\s+down|scroll\s+down\s+(?:one|a)\s+notch", "scroll down a bit"),
    (r"scroll\s+(?:a\s+(?:little(?:\s+bit)?|bit)|one\s+notch)\s+up|scroll\s+up\s+(?:one|a)\s+notch", "scroll up a bit"),
    (r"scroll\s+half\s+a\s+(?:page|screen)\s+down", "scroll down half a page"),
    (r"scroll\s+half\s+a\s+(?:page|screen)\s+up", "scroll up half a page"),
    (rf"(?:move|scroll|slide|go|pull|bring)\s+(?:down\s+)?(?:the\s+view|this\s+document|{_PAGE})(?:\s+down)?(?:\s+(?:a\s+(?:little(?:\s+bit)?|bit)))?(?<!page)(?<!view)(?<!document)(?<!site)(?<!screen)|(?:see|show\s+me)\s+(?:what\s+is|what's|more)\s+(?:further\s+)?(?:down|below)(?:\s+(?:on\s+)?(?:the|this)\s+(?:page|screen))?", "scroll down"),
    (rf"(?:move|scroll|bring|take|slide)\s+(?:{_PAGE}|this|it)\s+(?:back\s+)?(?:up\s+)?to\s+the\s+(?:very\s+)?top", "scroll to the top"),
    (rf"make\s+{_PAGE}\s+(?:reload|refresh)", "reload"),
    (rf"(?:save|put|add|keep|store)\s+{_PAGE}\s+(?:(?:in|to|as|with|among)\s+)?(?:my\s+|the\s+|a\s+)?(?:book\s?marks?|favou?rites)|mark\s+{_PAGE}\s+as\s+a\s+book\s?mark|book\s?mark\s+(?:it|this|that)", "bookmark this page"),
    (rf"(?:put|set|bring|take|make)\s+the\s+zoom\s+(?:back\s+|go\s+back\s+)+to\s+(?:the\s+way\s+it\s+was|(?:the\s+)?(?:start(?:ing\s+position)?|normal|default|original(?:\s+size)?))|reset\s+the\s+zoom\s+so\b.*|(?:go\s+)?back\s+to\s+(?:the\s+)?(?:original|normal|actual)\s+(?:size|zoom)(?:\s+of\s+{_PAGE})?", "reset the zoom"),
    (r"(?:open|get|give\s+me|start)\s+(?:me\s+)?a\s+(?:new\s+)?window\s+(?:that|which)\s+(?:is|stays)\s+private|(?:open|get|give\s+me|start)\s+(?:me\s+)?a\s+(?:new\s+)?window\s+(?:that|which)\s+(?:doesn't|does\s+not|won't)\s+(?:save|keep|remember)\s+(?:my\s+)?history", "open a private window"),
    (r"hide\s+(?:this|the)\s+(?:program|app|application|thing)", "hide this app"),
    (r"make\s+(?:a\s+)?copy\s+of\s+(?:this|that)(?:\s+text)?", "copy this"),
    (r"make\s+(?:everything|the\s+picture|the\s+page|things)(?:\s+on\s+(?:the|my)\s+screen)?\s+(?:look\s+)?(?:much\s+|a\s+(?:lot|bit)\s+)?(?:bigger|larger)|zoom\s+in\s+on\s+what\s+i(?:'m|\s+am)\s+(?:seeing|looking\s+at|reading)", "zoom in"),
    (r"(?:hit\s+)?scroll\s+(?:back\s+)?upwards?|move\s+up(?:\s+the\s+page)?|scroll\s+up\s+fast", "scroll up"),
    (r"(?:hit\s+)?scroll\s+downwards?|move\s+down(?:\s+the\s+page)?|scroll\s+down\s+fast", "scroll down"),
    (r"(?:show(?:\s+me)?|select|pick|hit|head\s+(?:over\s+)?to|flip\s+to|get(?:\s+me)?(?:\s+to)?|open|take\s+me\s+to|bring\s+up)\s+the\s+next\s+tab(?:\s+over)?", "next tab"),
    (r"(?:show(?:\s+me)?|select|pick|hit|head\s+(?:back\s+)?to|flip\s+(?:back\s+)?to|get(?:\s+me)?(?:\s+(?:back\s+)?to)?|open|take\s+me\s+(?:back\s+)?to|bring\s+up)\s+the\s+(?:previous|prev|prior)\s+tab", "previous tab"),
    (r"(?:hide|tuck\s+away|put\s+away)\s+(?:this|the|that|my)(?:\s+current)?\s+window|(?:shrink|send)\s+(?:this|the)\s+window\s+(?:down|away)?\s*(?:(?:in)?to\s+the\s+dock)?|(?:put|get|move)\s+(?:this|the)\s+window\s+out\s+of\s+(?:the|my)\s+way", "minimize this window"),
    (r"(?:hit|tap|push|click|smash|use|send|just|press)\s+(?:the\s+)?(?:enter|return)(?:\s+(?:key|button))?|(?:enter|return)\s+key", "press enter"),
    (r"(?:hit|tap|push|click|smash|use|just|press)\s+(?:the\s+)?(?:escape|esc)(?:\s+(?:key|button))?|(?:escape|esc)\s+key", "press escape"),
    (r"(?:hit|tap|push|click|press)\s+(?:the\s+)?(?:space|space\s*bar)(?:\s+(?:key|button))?", "press space"),
    (r"(?:hit|tap|push|click|press)\s+(?:the\s+)?tab(?:\s+(?:key|button))", "press tab"),
    (rf"(?:go|scroll|jump|take\s+me|bring\s+me|get|move)\s+(?:all\s+the\s+way\s+)?(?:back\s+)?(?:up\s+)?to\s+the\s+(?:very\s+)?top(?:\s+of\s+{_PAGE})?|(?:go|scroll)\s+(?:back\s+)?all\s+the\s+way\s+(?:back\s+)?up|(?:back\s+to\s+(?:the\s+)?)?top\s+of\s+(?:the\s+|this\s+)?page|back\s+to\s+(?:the\s+)?top", "scroll to the top"),
    (rf"(?:go|scroll|jump|take\s+me|bring\s+me|get|move)\s+(?:all\s+the\s+way\s+)?(?:down\s+)?to\s+the\s+(?:very\s+)?(?:bottom|end)(?:\s+of\s+{_PAGE})?|(?:go|scroll)\s+all\s+the\s+way\s+down|bottom\s+of\s+(?:the\s+|this\s+)?page", "scroll to the bottom"),
    (rf"(?:scroll|move|go)(?:\s+(?:{_PAGE}|this|it))?\s+(?:further\s+)?down(?:\s+(?:on\s+)?{_PAGE})?(?:\s+(?:more|further|some\s+more))?|scroll(?:\s+(?:further|lower|on))?|go\s+lower|page\s+down|scroll\s+down\s+a\s+page|keep\s+(?:on\s+)?scrolling\s+down", "scroll down"),
    (rf"(?:scroll|move|go)(?:\s+(?:{_PAGE}|this|it))?\s+(?:further\s+|back\s+)?up(?:\s+(?:on\s+)?{_PAGE})?(?:\s+(?:more|further|some\s+more))?|scroll\s+higher|go\s+higher|page\s+up|scroll\s+up\s+a\s+page|keep\s+(?:on\s+)?scrolling\s+up", "scroll up"),
    (r"(?:(?:go|switch|move|change|jump|skip)\s+)?(?:to\s+)?(?:the\s+)?(?:next|right)\s+tab|(?:(?:go|switch|move)\s+to\s+)?(?:the\s+)?tab\s+(?:to|on)\s+the\s+right|(?:go|move|switch)\s+(?:over\s+)?(?:one|a)\s+tab(?:\s+(?:over|to\s+the\s+right|right|forward))?|(?:switch|change)\s+tabs?", "next tab"),
    (r"(?:(?:go|switch|move|change|jump|skip)\s+)?(?:back\s+)?(?:to\s+)?(?:the\s+)?(?:previous|prev|last|left)\s+tab|(?:(?:go|switch|move)\s+to\s+)?(?:the\s+)?tab\s+(?:to|on)\s+the\s+left|(?:go\s+|move\s+)?back\s+(?:one|a)\s+tab|(?:go|move)\s+(?:one|a)\s+tab\s+(?:back|left|to\s+the\s+left)", "previous tab"),
    (r"(?:(?:open(?:\s+up)?|make|create|start|give|get|add|i\s+(?:want|need))\s+(?:me\s+)?)?(?:a\s+|an\s+)?(?:(?:brand\s+)?new|another|fresh|blank|empty)\s+(?:browser\s+)?tab|add\s+a\s+tab", "new tab"),
    (rf"(?:shut|kill|exit|x\s+out(?:\s+of)?|get\s+(?:rid|out)\s+of|close(?:\s+out)?(?:\s+of)?)\s+(?!the\s+(?:last|closed)){_TAB}", "close this tab"),
    (r"(?:open|re-?open|restore|bring\s+back|get\s+back|get)\s+(?:(?:the|that|my|a)\s+)?(?:last\s+)?(?:tab|page)\s+(?:that\s+)?(?:i|we)\s+(?:just\s+|last\s+)?closed|(?:get|bring|give)\s+(?:me\s+)?(?:my|the|that)\s+(?:last\s+|closed\s+)?tab\s+back|undo\s+(?:close|closing)\s+(?:the\s+)?tab", "reopen the last tab"),
    (r"(?:(?:go|navigate|take\s+me|click|press|hit|page|get)\s+)?back(?:\s+(?:one|a)(?:\s+page)?)?|(?:go\s+(?:back\s+)?to\s+)?(?:the\s+)?previous\s+page|go\s+back\s+to\s+the\s+last\s+page|(?:press|click|hit)\s+(?:on\s+)?the\s+back\s+button", "go back"),
    (r"(?:go|navigate|take\s+me|click|press|hit)\s+forward(?:\s+(?:one|a)(?:\s+page)?)?|forward\s+(?:one|a)\s+page|(?:press|click|hit)\s+(?:on\s+)?the\s+forward\s+button", "go forward"),
    (r"(?:refresh|reload)(?:\s+(?:(?:the|this|my|that)\s+)?(?:web\s*)?(?:page|site|website|browser|tab|it|this|that))?|(?:press|click|hit|tap)\s+(?:on\s+)?(?:the\s+)?(?:refresh|reload)(?:\s+button)?", "reload"),
    (rf"zoom(?:\s+(?:{_PAGE}|it|this))?\s+in{_MORE}(?:\s+on\s+(?:{_PAGE}|this|it))?|(?:enlarge|magnify)\s+{_PAGE}|(?:make|get)\s+(?:{_PAGE}|(?:the\s+)?(?:text|words|letters|font|everything))\s+(?:a\s+(?:bit|little)\s+)?(?:bigger|larger)|(?:bigger|larger)\s+(?:text|font|words)|(?:increase|raise)\s+the\s+zoom", "zoom in"),
    (rf"zoom(?:\s+(?:{_PAGE}|it|this))?\s+out{_MORE}(?:\s+(?:on|of)\s+(?:{_PAGE}|this|it))?|shrink\s+{_PAGE}|(?:make|get)\s+(?:{_PAGE}|(?:the\s+)?(?:text|words|letters|font|everything))\s+(?:a\s+(?:bit|little)\s+)?smaller|smaller\s+(?:text|font|words)|(?:decrease|reduce|lower)\s+the\s+zoom", "zoom out"),
    (r"(?:press|hit|click|do|make)\s+(?:an?\s+|the\s+)?undo|undo\s+(?:the\s+last\s+(?:thing|change|step)|what\s+i\s+(?:just\s+)?did|my\s+(?:last\s+)?(?:change|mistake|edit))|take\s+(?:that|it)\s+back", "undo"),
    (rf"(?:find|search)\s+(?:something\s+)?(?:on|in|through)\s+{_PAGE}|(?:open|bring\s+up|pull\s+up|show)\s+(?:the\s+)?(?:find|search)(?:\s+bar)?\s+(?:on|in|for)\s+{_PAGE}|(?:command|control|cmd|ctrl)\s*\+?\s*f", "find on this page"),
    (r"(?:(?:make|create|start|open(?:\s+up)?|add|begin|write)\s+(?:me\s+)?)?(?:a\s+|another\s+)?(?:(?:brand\s+)?new|blank|empty|fresh)\s+(?:blank\s+|empty\s+)?note(?:\s+(?:in|on)\s+(?:the\s+|my\s+)?notes(?:\s+app)?)?", "make a new note"),
]  # fmt: skip
_RULES = [(re.compile(rf"(?:{rx})", re.I), plain) for rx, plain in _SAME]


_ENGINE = r"(?:the\s+)?(?P<s>google|you\s?tube|amazon|reddit|wikipedia)(?:\s+(?:website|site|app))?"
_LOOKS_ON = re.compile(
    rf"(?:search|check|look\s+(?:on|in|through)|go\s+(?:on\s+|on)?to)\s+{_ENGINE}\s+(?:(?:and|to)\s+(?:find\s+(?:out\s+)?|search\s+(?:for\s+)?|look\s+(?:up|for)\s+)|for\s+)(?:(?:a|some)\s+(?:videos?|information|info)\s+(?:on|about)\s+)?(?P<w>.+)",
    re.I,
)
_LOOKS_FOR = re.compile(
    rf"(?:i(?:'m|\s+am)\s+looking\s+for|(?:find|get|show)(?:\s+me)?|look(?:\s+(?:up|for))?)\s+(?:(?:some\s+|any\s+)?(?:information|info|stuff|things)\s+on\s+{_ENGINE}\s+(?:about|on|for)\s+(?P<w>.+)|(?P<w2>.+?)\s+on\s+{_ENGINE.replace('?P<s>', '?P<s2>')})", re.I)


_DOWNLOADS = re.compile(r"(?:show(?:\s+me)?|see|list|open)\s+(?:(?:the\s+)?list\s+of\s+)?(?:the\s+|my\s+|all\s+the\s+)?(?:files|things|stuff|downloads)\s+(?:that\s+)?(?:(?:i(?:'ve|\s+have)?|have\s+been|were)\s+(?:just\s+)?downloaded(?:\s+to\s+(?:this|my|the)\s+(?:computer|mac|laptop))?)|(?:see|show(?:\s+me)?)\s+(?:what(?:'s|\s+is)\s+in\s+)?my\s+downloads(?:\s+folder)?", re.I)


def asks_for_downloads(text: str) -> bool:
    """ "Show me the list of things I have downloaded": the Downloads folder."""
    return len(text) <= MAX_CHARS and _DOWNLOADS.fullmatch(trimmed(text)) is not None


def quick(text: str) -> str:
    """The quick command that `text` asks for in other words, as instant.py
    knows it; "" when it is none of them."""
    said = trimmed(text) if len(text) <= MAX_CHARS else ""
    if not said or '"' in said or "\n" in text.strip():
        return ""
    if m := _LOOKS_ON.fullmatch(said) or _LOOKS_FOR.fullmatch(said):
        got = m.groupdict()
        site, words = got.get("s") or got["s2"], got["w"] or got["w2"]
        if not re.search(r"[,;?!]|\b(?:and|then|this|that|it|my|new|newest|latest|video|videos)\b", words, re.I):
            return f"search {site.replace(' ', '')} for {words}"
    return next((plain for rx, plain in _RULES if rx.fullmatch(said)), "")


# ------------------------------------------------------------ opening things
_OPENS = re.compile(
    r"(?:(?P<sure>launch|open(?:\s+up)?|fire\s+up|start(?:\s+up)?|boot\s+up)|(?P<maybe>pull\s+up|bring\s+up|go\s+(?:back\s+)?(?:on\s+|over\s+)?to|go\s+on|get\s+on|hop\s+(?:on(?:to)?|in(?:to)?|over\s+to)|jump\s+(?:to|into|over\s+to|in)|hit\s+up|get\s+(?:me\s+)?into|switch\s+(?:over\s+)?to"
    r"|take\s+me\s+(?:back\s+)?to|get\s+me\s+to|bring\s+me\s+to|navigate\s+to|head\s+(?:over\s+)?to|visit|run|load(?:\s+up)?|show(?:\s+me)?|get|put\s+(?:on|up)?|use))"
    r"\s+(?:the\s+|my\s+)?(?P<name>[^,;:?!]+?)(?:\s+(?P<kind>app|application|program|browser|website|web\s*site|site|home\s*page|home|main\s+page))?(?:\s+(?:open|up))?",
    re.I,
)
_NAME_FIRST = re.compile(r"(?:the\s+)?(?P<name>[^,;:?!]+?)(?:\s+(?P<kind>app|website|home\s*page))?\s+(?:open|up)|(?P<home>\S+)\s+home\s*page", re.I)


_CLOSES = re.compile(
    r"(?:close|shut|kill|end|get\s+(?:me\s+)?out\s+of|stop\s+running)(?:\s+(?:down|out\s+of|out|off))?\s+(?:the\s+|my\s+)?(?!of\s)(?P<name>[^,;:?!]+?)(?:\s+(?:app|application|down))?",
    re.I,
)


def closes(text: str) -> str:
    """The name in "close Messages", "shut down Spotify"; "" when it is no such request."""
    m = _CLOSES.fullmatch(trimmed(text)) if len(text) <= MAX_CHARS else None
    return m["name"] if m else ""


def opens(text: str) -> tuple[str, bool] | None:
    """(what is to be opened, whether the verb can only mean that), for "fire up Safari", "get me to YouTube"."""
    said = trimmed(text) if len(text) <= MAX_CHARS else ""
    if m := _OPENS.fullmatch(said):
        return m["name"].strip(), m["sure"] is not None
    if m := _NAME_FIRST.fullmatch(said):
        return (m["name"] or m["home"]).strip(), False
    return None


# ------------------------------------------------------------ YouTube
_FINDS = r"(?:look(?:ing)?(?:\s+up|\s+for)?|search(?:\s+(?:up|for))?|find(?:\s+me)?|google|pull\s+up|bring\s+up|show\s+me|get\s+me|type(?:\s+in)?|hit(?:\s+up)?)"
_ON_YT = r"(?:on|in|into|from)\s+(?:the\s+)?you\s?tube(?:\s+search(?:\s+(?:bar|box))?)?"
_SEARCHES = [
    re.compile(rf"{_FINDS}\s+(?P<words>.+?)\s+{_ON_YT}", re.I),
    re.compile(r"(?:(?:do|make|run)\s+a\s+)?you\s?tube\s+search(?:\s+for)?\s+(?P<words>.+)", re.I),
    re.compile(r"(?:put|type|enter|write)\s+(?P<words>.+?)\s+(?:in|into)\s+(?:the\s+)?you\s?tube(?:'s)?(?:\s+search(?:\s+(?:bar|box))?)?", re.I),
    re.compile(rf"(?:go\s+(?:on|to|on\s+to)|open(?:\s+up)?|pull\s+up|get\s+on)\s+you\s?tube\s*,?\s+(?:and\s+)?(?:then\s+)?{_FINDS}\s+(?P<words>.+)", re.I),
    re.compile(r"you\s?tube\s+(?P<words>.+?)\s+search", re.I),
    re.compile(r"(?:hit(?:\s+up)?|check|try)\s+you\s?tube\s+for\s+(?P<words>.+)", re.I),
]  # fmt: skip


def youtube_search(text: str) -> str:
    """ "Search YouTube for cat videos" for "put cat videos in the YouTube search"."""
    said = trimmed(text) if len(text) <= MAX_CHARS else ""
    m = next((m for rx in _SEARCHES if (m := rx.fullmatch(said))), None)
    if m is None or re.search(r"[?!,;]|\b(?:and|then|this|that|my|new|newest|latest|first|last|most|oldest|video|vid)\b", m["words"], re.I):
        return ""
    return f"search YouTube for {m['words']}"


_MINUTE = r"(?:\d{1,3}|[a-z]+(?:[\s-][a-z]+)?)"
_SKIPS: list[tuple[re.Pattern, str]] = [
    (re.compile(rf"(?:play|start|watch|begin|put|set|continue)\s+(?:{_IT}\s+)?(?:from|at|on)\s+(?:the\s+)?(?P<t>.+?)(?:\s+(?:in|on))?", re.I), "skip to {t}"),
    (re.compile(rf"(?:go|skip|jump|move|take\s+me|bring\s+me)\s+to\s+(?:the\s+)?minute\s+(?P<t>{_MINUTE})", re.I), "skip to {t} minutes"),
    (re.compile(rf"(?:skip|move|fast[\s-]?forward|forward|seek|bring|take)\s+(?:{_IT}\s+)?to\s+(?P<t>.+)", re.I), "skip to {t}"),
    (re.compile(r"(?:go|take\s+me|bring\s+me|get\s+me)\s+to\s+(?P<t>.+?)\s+in(?:to\s+(?:it|the\s+video))?", re.I), "skip to {t}"),
    (re.compile(rf"(?:forward|advance|move\s+(?:up|on))\s+(?:{_IT}\s+)?(?:by\s+)?(?P<t>.+)|skip\s+(?:over\s+)?the\s+next\s+(?P<t2>.+)|(?P<t3>.+?)\s+(?:forward|ahead)", re.I), "skip ahead {t}"),
    (re.compile(rf"(?:back\s+up|back|rewind|take\s+{_IT}\s+back|go\s+backwards?|skip\s+backwards?|move\s+{_IT}\s+back)\s+(?:{_IT}\s+)?(?:by\s+)?(?P<t>.+)|(?P<t2>.+?)\s+back(?:wards?)?", re.I), "go back {t}"),
    (re.compile(rf"(?:replay|repeat|rewatch|play|show\s+me|run\s+back|play\s+back|watch)\s+(?:the\s+|that\s+|those\s+)?(?:last|previous|past)\s+(?P<t>.+?)(?:\s+(?:again|over|back|of\s+{_IT}))*", re.I), "go back {t}"),
]  # fmt: skip


def skips(text: str) -> list[str]:
    """The same skip in words that skips.py knows, if it is one: that file reads the time."""
    said = trimmed(text) if len(text) <= MAX_CHARS else ""
    said = re.sub(r"\bhalf\s+a\s+minute\b", "30 seconds", said, flags=re.I)
    said = re.sub(r"\ba\s+couple\s+(?:of\s+)?(?=(?:minutes|seconds)\b)", "2 ", said, flags=re.I)
    # "Go back a bit", "skip ahead a few seconds": one press of the key
    said = re.sub(r"(?<=\s)a\s+(?:few\s+(?:more\s+)?seconds|(?:little|tiny)\s+bit|bit|little)$", "10 seconds", said, flags=re.I)
    said = re.sub(r"\ba\s+few\s+minutes\b", "3 minutes", said, flags=re.I)
    out = [said] if said else []
    for rx, plain in _SKIPS:
        if m := rx.fullmatch(said):
            out.append(plain.format(t=next(v for v in m.groups() if v)))
    return out


_TELL = r"(?:(?:give|tell|make|write|get|show)\s+(?:me\s+)?)?"
_THIS = r"(?:this|the)\s+(?:you\s?tube\s+)?(?:video|vid|clip)"
_SUMMARY = re.compile(
    rf"{_TELL}(?:what\s+(?:is|happens\s+in)\s+{_THIS}(?:\s+about)?|what\s+{_THIS}\s+is\s+(?:all\s+)?about|what\s+happens\s+in\s+{_THIS}|what(?:'s|\s+is)\s+{_THIS}\s+(?:all\s+)?about|what\s+does\s+{_THIS}\s+say)"
    rf"|(?:break\s+down|run\s+me\s+through|walk\s+me\s+through|explain|go\s+over|sum\s+up)\s+{_THIS}|break\s+{_THIS}\s+down|run\s+through\s+{_THIS}"
    rf"|{_TELL}(?:(?:a|the)\s+)?(?:(?:quick|short|brief)\s+)?(?:overview|rundown|breakdown|outline|summary|recap|gist|main\s+points?|key\s+points?|main\s+ideas?)\s+(?:of|for|from)\s+{_THIS}"
    r"|give\s+me\s+(?:a|the)\s+(?:(?:quick|short|brief)\s+)?(?:summary|recap|rundown)",
    re.I,
)
_TALK = r"(?:talks?|speaks?|talked|mentions?|says|explains?|goes\s+over|discuss(?:es)?|shows?|gets?\s+to|starts?|reviews?)"
_WHO = r"(?:he|she|they|it|the\s+(?:guy|man|woman|person|host|speaker|narrator|youtuber|creator))"
_MOMENT = re.compile(
    rf"(?:when|where|at\s+what\s+(?:point|time)|what\s+(?:part|time))\s+(?:in\s+{_THIS}\s+)?(?:does|do|did|is|are)\s+(?P<who>{_WHO})\s+(?P<asked>(?:talk|speak|mention|say|explain|go\s+over|discuss|show|get\s+to|start|review)(?:ing)?\b.+)"
    rf"|(?:go|skip|jump|move|get|bring\s+me|take\s+me|fast[\s-]?forward|play|find|show\s+me|seek)\s+(?:ahead\s+|forward\s+)?(?:to\s+)?(?:(?:the\s+)?(?:part|bit|section|point|spot|moment)\s+)?(?:where|when)\s+(?P<they>{_WHO}\s+{_TALK}\b.*)"
    r"|(?:go|skip|jump|move|get|bring\s+me|take\s+me|fast[\s-]?forward)\s+(?:ahead\s+|forward\s+)?to\s+(?:the\s+)?(?P<part>.+?)\s+(?:part|section|bit)"
    r"|(?:skip|jump|fast[\s-]?forward)\s+(?:ahead\s+|forward\s+)?to\s+(?:him|her|them)\s+(?P<ing>(?:talk|speak|mention|say|explain|discuss|show|play|review|do|mak)ing\b.+)",
    re.I,
)  # fmt: skip
_NOT_A_PART = re.compile(r"^(?:next|last|first|second|third|previous|other|comments?|search|top|bottom|main|question|answer|login|sign.*|settings|\d+.*)$", re.I)


# "Play the video", and that it does not play: said in pieces, and every piece has to be one of these (the 1,000 wordings of
# 23 December: "bro, the video's stuck, it should be playing", "could you check why this video isn't starting?").
_P_WHEN = r"(?:\s+(?:right\s+now|now|already|yet|still|again|any\s?more|at\s+all|for\s+me|please|just|currently|correctly|properly|normally|by\s+now|at\s+the\s+moment|immediately|yeah|okay|ok|as\s+it\s+should|up|back\s+up|back))*"
_P_NOUN = r"(?:video|vid|clip|movie|film|playback|stream|episode|podcast|content|footage|media|player|recording)"
_P_SHOWN = r"(?:\s+(?:(?:that|which)(?:'s|\s+is)\s+)?(?:currently\s+)?(?:paused|stopped|open|on\s+(?:the\s+|my\s+)?screen)|\s+(?:that\s+)?(?:i(?:'m|\s+am|\s+was)|we(?:'re|\s+are|\s+were))\s+(?:(?:trying|supposed)\s+to\s+(?:watch|play|be\s+watching)|watching)|\s+instead)"
_P_THE_VID = rf"(?:(?:(?:the|this|that|my|your|a)\s+)?(?:(?:paused|stopped|frozen|open|current|damn|stupid|freaking|whole)\s+)?(?:you\s?tube\s+)?(?:video\s+)?{_P_NOUN}{_P_SHOWN}?|(?:the|that)\s+one{_P_SHOWN})"
_P_THAT_ONE = rf"(?:{_P_THE_VID}|(?:the\s+)?you\s?tube|it|this|that)"
_P_GOES = r"(?:play|start|run|go|resume|move|work|load|begin|continue|respond|mov|resum)(?:n?ing|ed|s)?(?:\s+playing)?"
_P_BE = r"(?:'s|\s+is|\s+was|\s+has(?:\s+been)?|\s+(?:seems|appears|looks)(?:\s+to\s+(?:be|have))?|\s+keeps|\s+got|\s+does|\s+did|\s+just)"
_P_NOT = r"(?:not|isn't|ain't|aren't|won't|doesn't|didn't|don't|can't|cannot|wouldn't|hasn't|never|no|will\s+not|would\s+not|(?:fail(?:s|ed|ing)?|refus(?:es|ed|ing))\s+to)"
_P_HANGS = r"(?:stop(?:ped)?|halted|paused|on\s+pause|stuck|frozen|froze|stalled|idle|inactive|unresponsive|non-?\s?(?:playing|responsive)|stationary|acting\s+up|buffering|lagging|laggy|glitch(?:y|ing)|hung|hanging|broken|bugging\s+out|doing\s+nothing|(?:just\s+)?an?\s+(?:black|blank)\s+screen|sitting\s+(?:there|idle|still))(?:\s+(?:buffering|forever|so\s+hard|playing|loading|working|on\s+(?:loading|pause|(?:a|the)\s+(?:blank|black|loading)\s+screen)))?"
_P_ADVERBS = r"(?:\s+(?:just|still|currently|now|even|suddenly|again|literally|actually|really|so|straight\s+up|being|simply|always|completely|totally|like))*"
_P_BAD = [
    rf"(?:why\s+|how\s+come\s+)?(?P<it>{_P_THAT_ONE}|nothing){_P_BE}?{_P_ADVERBS}\s+(?:{_P_NOT}{_P_ADVERBS}\s+(?:be\s+)?{_P_GOES}(?:\s+{_P_THE_VID})?|{_P_HANGS}){_P_WHEN}",
    rf"why\s+is\s+nothing\s+(?:playing|happening){_P_WHEN}",
    rf"(?:i\s+)?(?:can't|cannot)\s+get\s+(?P<it>{_P_THAT_ONE})\s+to\s+(?:be\s+)?{_P_GOES}{_P_WHEN}",
    rf"(?P<it>{_P_THAT_ONE})\s+(?:doesn't|does\s+not)\s+seem\s+to\s+(?:be\s+)?{_P_GOES}{_P_WHEN}",
    rf"nothing(?:'s|\s+is)\s+playing{_P_WHEN}",
    rf"why\s+(?:is|was|has|does|did|will|would)\s+(?P<it>{_P_THAT_ONE}){_P_ADVERBS}\s+(?:{_P_NOT}\s+{_P_GOES}|{_P_HANGS}){_P_WHEN}",
    rf"why\s+(?:isn't|won't|doesn't|didn't|can't|wouldn't|hasn't)\s+(?P<it>{_P_THAT_ONE}){_P_ADVERBS}\s+(?:be\s+)?{_P_GOES}{_P_WHEN}",
    rf"{_P_NOT}{_P_ADVERBS}\s+(?:play|start){_P_WHEN}",
    rf"(?:still\s+)?not\s+playing(?:\s+{_P_THAT_ONE})?{_P_WHEN}",
    rf"you(?:'re|\s+are)?\s+(?:not|{_P_NOT})\s+(?:play|start)(?:ed|ing)?\s+{_P_THAT_ONE}{_P_WHEN}",
    rf"(?:(?P<it>{_P_THAT_ONE})(?:'s|\s+is)?\s+)?(?:should(?:'ve|\s+have)?|needs?(?:\s+to)?|(?:supposed|meant)\s+to|must|has\s+to|ought\s+to)(?:\s+(?:be|have))?\s+{_P_GOES}{_P_WHEN}",
]
_P_DO_PLAY = [
    rf"(?:play|resume|unpause|begin|activate)\s+(?P<it>{_P_THAT_ONE}){_P_WHEN}",
    rf"(?:start|continue)\s+(?:playing\s+)?(?P<it>{_P_THAT_ONE}){_P_WHEN}",
    rf"run\s+{_P_THE_VID}{_P_WHEN}",
    rf"(?:play|resume|start\s+playing|(?:hit|press|push)\s+play){_P_WHEN}",
    rf"(?:make|let|have|force|get)\s+{_P_THAT_ONE}\s+(?:to\s+)?(?:back\s+to\s+)?(?:be\s+)?(?:play(?:ing)?|start(?:ed)?(?:\s+playing)?|run(?:ning)?|work(?:ing)?|going|moving|go|resume){_P_WHEN}",
    rf"keep\s+{_P_THE_VID}\s+(?:playing|going|running){_P_WHEN}",
    rf"(?:initiate|start|resume|begin)\s+(?:the\s+)?(?:video\s+)?playback{_P_WHEN}",
]
_P_ASIDE = r"(?:help(?:\s+me)?|(?:assist|assisting)(?:\s+me)?|(?:fix|fixing)(?:\s+(?:it|this|that))?|hurry(?:\s+up)?|okay|ok|yeah|yes|please|now|come\s+on|thanks|thank\s+you|nothing(?:'s|\s+is)\s+happening(?:\s+on\s+(?:the|my)\s+screen)?|i\s+need\s+it\s+to(?:\s+be)?|it(?:'s|\s+is)?\s+(?:should\s+be|supposed\s+to(?:\s+be)?)|it\s+should(?:\s+be)?)"
_P_OPENS = re.compile(
    r"^(?:(?:hey|hi|yo|bro|bruh|dude|man|ugh|wait|oh|well|so|um|uh|like|okay|ok|and|but|please|just|kindly|go\s+ahead\s+and|come\s+on|excuse\s+me|pardon\s+me|sorry|help(?!\s+me)|i(?:'m|\s+am)\s+sorry(?:\s+to\s+bother\s+you)?|i\s+apologi[sz]e(?:\s+for\s+(?:the|any)\s+\w+)?"
    r"|(?:can|could|would|will)\s+you(?:\s+(?:mind|be\s+able\s+to|be\s+so\s+kind\s+as\s+to))?|i\s+(?:need|want)\s+you\s+to|i\s+(?:want|need)\s+to|let's"
    r"|(?:help(?:ing)?|assist(?:ing)?)\s+me(?:\s+(?:with|because|to))?|(?:check|checking|look(?:ing)?\s+into|see|seeing|find(?:ing)?\s+out|figur(?:e|ing)\s+out|investigat(?:e|ing)|tell\s+me|explain)(?=\s+(?:why|if|please)\b))\b[\s,.!?]*)+",
    re.I,
)
_P_PIECES = re.compile(r"\s*[,.;:!?\u2026]+\s*|\s+(?:and|because|since|but|even\s+though|though)\s+(?:then\s+)?|\s+(?:when|although)\s+(?=it\s+should)|\s+as\s+(?=it(?:'s|\s+is)\b)", re.I)
_P_ITSELF = re.compile(r"\b(?:play|playing|played|pause|paused|start|started|starting)\b", re.I)


# A piece that asks for something else, or says when: then it is no wish to play the open one.
_P_ELSE = re.compile(
    r"\b(?:open|close|quit|search|look(?:\s+(?:up|for))?|find|pause|stop|skip|next|previous|first|another|other|different|new|write|type|say|says|send|text|tell|reply|message|e-?mail|post|note|remind|save|download|copy|share|scroll|click|press|go|turn|set|mute|volume|louder|bigger"
    r"|full\s?screen|captions?|summari[sz]e|reload|refresh|restart|switch|move|show|put|make|watch\s+(?:a|the|some)|play|if|when|until|after|before|once|unless|don't|not|never|song|music|game|team|about|how|who|where|which)\b",
    re.I,
)
_P_HARMLESS = re.compile(r"i\s+(?:don't|do\s+not)\s+have\s+(?:all\s+day|time)|(?:stop\s+)?(?:sitting|stalling|waiting|wasting)(?:\s+(?:here|there|around|time))?|make\s+(?:it\s+)?play|(?:i(?:'m|\s+am)|i've(?:\s+got)?|i\s+have)\s+(?:trying\s+to\s+(?:play|watch)|watching|having\s+trouble|a\s+(?:you\s?tube\s+)?video\s+open)\b.*|(?:what|what's)\s+(?:is\s+)?(?:up|wrong|going\s+on|should\s+i\s+do|the\s+(?:problem|matter))|do\s+something|stop\s+(?:buffering|the\s+pause)|look\s+into\s+it|why\s+won't\s+it", re.I)


def _pieces(text: str) -> tuple[bool, bool]:
    """(asks to play, says that it does not play): both False when a piece of it asks for something else."""
    said = " ".join(text.replace("\u2019", "'").split()).strip(" .,!?")
    if not said or len(said) > MAX_CHARS:
        return False, False
    said = re.sub(r"^.{0,20}?\bwould\s+you\s+mind\s+(play|unpaus|resum|start|hitt?)ing\b", lambda m: {"unpaus": "resume", "resum": "resume", "hitt": "hit"}.get(m[1].lower(), m[1]), said, flags=re.I)
    asks = bad = other = named = False
    for piece in _P_PIECES.split(said):
        bare = piece.strip()
        cut = _P_OPENS.sub("", bare).strip()
        for so in dict.fromkeys(x for x in (bare, cut, trimmed(bare)) if x):
            if any(re.fullmatch(rx, so, re.I) for rx in _P_DO_PLAY) and not re.fullmatch(r"(?:play|start|run)\b.*(?<!playing)\sagain", so, re.I):  # that is from the start
                asks = True
                named = named or bool(re.search(rf"\b{_P_NOUN}\b", so, re.I))
                break
            if m := next((m for rx in _P_BAD if (m := re.fullmatch(rx, so, re.I))), None):
                # "It's not working", "YouTube is stuck": about anything, unless another piece names the video.
                named = named or bool(re.search(rf"\b{_P_NOUN}\b", so, re.I))
                bad = bad or bool(_P_ITSELF.search(so) or re.search(rf"\b{_P_NOUN}\b", m.groupdict().get("it") or "", re.I))
                break
            if re.fullmatch(_P_ASIDE, so, re.I) or _P_HARMLESS.fullmatch(so):
                break
        else:
            if cut and (_P_ELSE.search(cut) or len(cut.split()) > 12):
                return False, False
            other = other or bool(cut)
    # "Locate the second experiment and play it": "it" is what the other piece names.
    return (asks, bad) if named or not other else (False, False)


def not_playing(text: str) -> bool:
    """ "The video is not playing": what is wrong, no name of a video. 23 December: YouTube was searched for "not playing"."""
    return _pieces(text)[1]


def wants_play(text: str) -> bool:
    """ "Play the video", also with what is wrong said first: goes on with the open one, when there is one."""
    first, _, last = text.strip(" .,!?").partition(",")
    # "The video is not a plan, play the video": what comes before was misheard.
    return any(_pieces(text)) or re.match(rf"(?:{_P_THAT_ONE})(?:'s|\s+is|\s+isn't)\s+not\b", first, re.I) is not None and _pieces(last)[0]


def video_words(text: str) -> str:
    """The question about a video that `text` is, as video_asks.py knows it; "" when it is none."""
    said = trimmed(text) if len(text) <= MAX_CHARS else ""
    if _SUMMARY.fullmatch(said):
        return "summarize this video"
    m = _MOMENT.fullmatch(said)
    if m is None or m["part"] and _NOT_A_PART.match(m["part"]):
        return ""
    if m["asked"]:
        return f"skip to the part where {m['who']} {_third(m['asked'])}"
    if m["they"]:
        return f"skip to the part where {m['they']}"
    return f"skip to the part about {m['part']}" if m["part"] else f"skip to the part where he is {m['ing']}"


def _third(words: str) -> str:
    """ "talk about the price" -> "talks about the price"."""
    verb, _, rest = words.partition(" ")
    if verb.endswith("ing"):
        return f"is {words}"
    return f"{verb}{'es' if verb in ('go', 'discuss') else 's'} {rest}".strip()


# Whose videos, when nobody is named: the channel that is open, or the one of the open video.
_PERSON = r"(?:you\s?tuber|creator|guy|man|woman|person|channel|uploader|streamer|dude|girl|lady)"
_THEIR = rf"(?:(?:his|her|their)|(?:this|that|the)\s+{_PERSON}'?s?'?)"
_THEIR_PAGE = re.compile(
    rf"\b(?:(?:on|in|from|of|by|to)\s+)?(?:{_THEIR}\s+(?:you\s?tube\s+)?(?:channel|page|homepage|profile|videos?\s+page)|(?:this|the)\s+(?:you\s?tube\s+)?channel)\b"
    rf"|\b(?:from|by|of)\s+(?:this|that|the)\s+{_PERSON}\b(?!')|\bof\s+(?:his|hers|theirs)\b",
    re.I,
)
_ONE_OF_THEIRS = re.compile(rf"\b(?:one\s+of\s+)?{_THEIR}\s+(?P<which>(?:(?:most\s+recent|newest|latest|last|new|first|oldest|most\s+(?:popular|viewed)|recent)\s+)?)(?P<video>(?:you\s?tube\s+)?(?:videos?|vids?|uploads?|ones?))\b", re.I)
_POSTED = re.compile(r"\bthe\s+(?P<which>last|latest|newest|first|most\s+recent)\s+(?P<video>video|vid|upload|thing|one)\s+(?:that\s+)?(?:he|she|they|this\s+\w+)\s+(?:has\s+|have\s+)?(?:posted|uploaded|made|put\s+(?:out|up)|released)\b", re.I)


_NAMED = re.compile(
    r"\bthe\s+(?P<which>last|latest|newest|first|most\s+recent)\s+(?:video|vid|upload|thing|one)\s+(?:that\s+)?(?!(?:he|she|they|it|you|i|we|this|that|the|with|on|in|from|by|of|about)\b)(?P<who>\S.{0,38}?)\s+(?:has\s+)?(?:posted|uploaded|made|put\s+(?:out|up)|released)\b"
    r"|\bwhatever\s+(?P<who2>\S.{0,38}?)\s+(?:posted|uploaded|put\s+(?:out|up)|released)\s+(?:last|most\s+recently)\b", re.I)  # fmt: skip
_UPLOAD = re.compile(r"\b((?:most\s+recent|latest|newest|last|first|oldest)\s+)(?:you\s?tube\s+)?uploads?\b", re.I)


def named_video(text: str) -> str:
    """ "MrBeast's last video" for "the last video MrBeast posted"; the same words when there is nothing to change."""
    text = _NAMED.sub(lambda m: f"{m['who'] or m['who2']}'s {m['which'] or 'latest'} video", text)
    return _UPLOAD.sub(r"\1video", text)


# "A YouTube video by Mr Beast, his newest one": who "he" is was said just before.
_BY_NOBODY = rf"(?!(?:(?:the|this|that)\s+(?:same\s+)?{_PERSON}|(?:this|that|these|those|his|her|hers|him|them|their|theirs|he|she|they|my|me|your|you|our|us|its?|an?|some|any|one|youtube)\b(?!\s+(?-i:[A-Z])))\b)"
_BY_WHO = rf"{_BY_NOBODY}(?:the\s+)?(?:(?:mr|mrs|ms|dr|st)\.\s*)?[^\s,.;:?!]+(?:\s+(?!(?:and|then|but|like|preferably|maybe|ideally|specifically|or|his|her|their|the|with|about|on|that|which|who)\b)[^\s,.;:?!]+){{0,4}}?"
_BY_CALLED = r"(?-i:(?!(?:[Yy]ou\s?[Tt]uber|Creator|Streamer|Uploader|Channel|Person|Guy|This|That|The|His|Her|Their|Look|Play|Go|Find|Open|Watch|Show|Get|Put|Pull|Search|Can|Could|Please|Hey|Ok|Okay|Bring|Give|Start|Check|Head|I)\b)(?:(?:Mr|Mrs|Ms|Dr)\.?\s+)?[A-Z][\w&-]*(?:\s+[A-Z\d][\w&-]*){0,3})"
_BY_AGE = r"(?:(?:very\s+)?(?:most\s+recent|newest|latest|last|new|oldest|first)|most\s+(?:popular|viewed|watched|famous))"
_BY_VIDEO = r"(?:videos?|vids?|clips?|uploads?)"
_SAID_BEFORE = re.compile(
    rf"(?P<lead>|.*?\s)(?:(?:an?|any|some|one|the)\s+)?(?:"
    rf"(?:(?:you\s?tube\s+)?{_BY_VIDEO}|something|anything)(?:\s+on\s+you\s?tube)?(?:\s+(?:made|uploaded|posted))?\s+(?P<by>by|from|of)\s+(?:the\s+(?:you\s?tuber|creator|streamer|channel)\s+)?(?P<who>{_BY_WHO})(?:\s+on\s+you\s?tube)?(?P<about>\s+about\s+[^,.;:?!]+?)?"
    rf"|(?P<whos>{_BY_CALLED})(?:'s|(?<=s)')\s+(?:you\s?tube\s+)?(?:{_BY_VIDEO}|channel|page)"
    rf"|(?P<kind>{_BY_CALLED}|mr\.?\s?beast)\s+(?:you\s?tube\s+)?{_BY_VIDEO})"
    r"(?:\s*[,.;:?!\u2013\u2014-]+\s*|\s+(?=(?:and|then|but|like|preferably|maybe|ideally|specifically|or|his|her|their|the)\b))"
    r"(?:(?:and|then|but|or|like|preferably|maybe|ideally|specifically|probably|just|i\s+mean|you\s+know|also|please|make\s+(?:it|sure\s+it's)|(?:i\s+want|it\s+should\s+be|it\s+has\s+to\s+be)(?:\s+it\s+to\s+be)?)[\s,]+)*"
    rf"(?P<verb>(?:(?:can|could)\s+you\s+)?(?:play|watch|open|put\s+on|start|find|show(?:\s+me)?|get(?:\s+me)?|click(?:\s+on)?|pull\s+up|give\s+me)\s+)?(?:me\s+)?"
    rf"(?:(?P<whose>his|her|their)(?:\s+(?:very|absolute))?|the(?:\s+very)?)\s+(?P<which>{_BY_AGE})(?:\s+(?:you\s?tube\s+)?(?P<noun>ones?|{_BY_VIDEO}))?(?=\s*(?:$|[,.;:?!])|\s+(?:and|then|on|about|please|for|if|that|right|now)\b)(?P<rest>.*)",
    re.I | re.S,
)


def by_name(text: str) -> str:
    """ "Look up the newest video by Mr Beast, and play it" for "look up a YouTube video by Mr Beast, his newest one, and play it".
    28 December: "his newest" was read as the newest of the channel on the screen, and that one's was played. The same words
    when nobody is named before "his"."""
    m = _SAID_BEFORE.fullmatch(text.replace("\u2019", "'")) if len(text) <= 300 else None
    if m is None:
        return text
    who = (m["who"] or m["whos"] or m["kind"]).strip()
    if re.fullmatch(r"you\s?tube|safari|zen|chrome", who, re.I):
        return text
    if not m["whose"] and (not m["noun"] or re.search(r"\bfirst\b", m["which"], re.I) or (m["by"] or "").lower() == "of" and who == who.lower()):
        return text  # "a video by Dream and play the first one": of the results. "A video of cats, the newest one"
    lead, verb = m["lead"].strip(), (m["verb"] or "").strip()
    if m["whos"] and verb:
        lead = ""  # "go to MrBeast's channel and play ...": the way there
    rest = re.sub(r"^\s*[.;:?!]\s+(?=(?:and|then)\b)", ", ", m["rest"], flags=re.I)
    rest = re.sub(r"^\s*[.,;:?!]\s+(?=(?:play|watch|open|start)\s+(?:it|that)\b)", ", and ", rest, flags=re.I)
    of = f"the {' '.join(m['which'].split())} video {m['by'] or 'by'} {who}{m['about'] or ''}"
    if verb and lead and not re.search(r"\b(?:play|watch|open|start|put\s+on)\s+(?:it|that)\b", rest, re.I):
        rest = f"{rest.rstrip(' .,!?')} and {verb} it"
    return " ".join(f"{lead or verb} {of}{rest}".split())


def their_video(text: str) -> str:
    """ "Play the newest video on this channel" for "put on his latest upload":
    a video of someone who is not named, only pointed at. "" when it is none."""
    said = trimmed(text) if len(text) <= 300 else ""
    if not re.search(r"\b(?:videos?|vids?|uploads?|ones?|thing)\b", said, re.I):
        return ""
    if m := _POSTED.search(said):
        return f"{said[: m.start()]}the {m['which']} video on this channel{said[m.end() :]}"
    if (m := _ONE_OF_THEIRS.search(said)) and not re.match(r"\s+(?:page|channel|about)\b", said[m.end() :], re.I):
        which = m["which"].strip()
        what = f"the {which} video" if which and which.lower() != "recent" else "a video"
        rest = _THEIR_PAGE.sub("", said[m.end() :])
        return " ".join(f"{said[: m.start()]}{what} on this channel{rest}".split())
    if m := _THEIR_PAGE.search(said):
        # Whose it is right after "video", so that what follows is the age.
        rest = f"{said[: m.start()]} {said[m.end() :]}"
        rest, n = re.subn(r"\b(videos?|vids?|uploads?|one)\b", "video on this channel", rest, count=1, flags=re.I)
        return " ".join(rest.split()) if n else ""
    return ""
