"""Questions about the YouTube video that is open: a summary, "what does he say
about ...", "skip to the part where ...".

20 December: asked to summarize a video, the 4B wrote down what it saw in one
picture of it. Gemini has the whole video behind YouTube's own Ask button, so
it is asked first; without that button the transcript goes to the model on this
Mac. The steps on the page are in steps.py (`_about_video`); here is what the
user wants, and what the page's text says.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from statistics import median

from .. import wordings
from ..brain import ask_panel
from ..instant import _PLEASE_SUFFIX, _POLITE
from ..types import Frame
from .in_short import without_cards
from .look import _ask, _or_nothing
from .prompt import _OLD_NOTE, _WRITES

TO_GEMINI = "summarize video in a concise way"  # the owner's words
PART_CHARS = 9000  # about 2300 tokens: fits a small model's context with room to answer
PARTS = 10  # about an hour and a half of talking; of a longer video, parts spread over all of it
PART_TIMEOUT_S = 45.0

_SUM = (
    r"(?:summari[sz]e|summary|sum\s+(?:(?:it|this|that|(?:the|this)\s+video)\s+)?up|recap|tl;?\s?dr|gist|takeaways?"
    r"|(?:key|main)\s+(?:points?|ideas?|takeaways?))"
)
_SUMS = re.compile(rf"\b{_SUM}\b", re.I)
_THIS_VIDEO = re.compile(
    r"\b(?:this|the|that|his|her|their|my|current)\s+(?:\w+\s+){0,2}?(?:video|clip|vid|podcast|episode|lecture|talk|interview|stream)\b",
    re.I,
)
# Something else is meant.
_OTHER = re.compile(
    r"\b(?:page|article|website|site|e-?mails?|pdf|documents?|docs?|files?|folders?|chat|conversation|messages?|comments?|book|paper|screen|selection|selected)\b",
    re.I,
)
_FINDS = re.compile(
    r"\b(?:find|search|look\s+(?:up|for)|pull\s+up|bring\s+up|open|play|watch|put\s+on|show\s+me)\b", re.I
)
_THEN_SUMS = re.compile(
    rf"(?:\band\b|\bthen\b|[,.;])\s*(?:(?:then|and|please|can you|could you|also)\s+)*(?:(?:give|tell|write|make|get|show)\s+(?:me\s+)?)?(?:(?:a|an|the|it)\s+)?(?:\w+\s+)?{_SUM}\b",
    re.I,
)
_WHO = r"(?:he|she|they|it|the\s+(?:guy|man|woman|person|speaker|host|narrator|teacher|creator|youtuber|video))"
_SAID = re.compile(
    rf"\b(?:what|when|where|why|how|who|does|did|do)\b.{{0,40}}?\b{_WHO}\b\s+(?:\w+\s+){{0,2}}?(?:say|says|said|mention|mentions|mentioned|talk|talks|talking|explain|explains|explained|recommend|recommends|think|thinks)\b",
    re.I,
)
_QUESTION = re.compile(
    r"^(?:what|what's|whats|when|where|why|how|who|who's|which|is|are|was|were|does|do|did|tell\s+me|explain|describe|find\s+out)\b",
    re.I,
)
_ABOUT = re.compile(r"^what(?:'s|s|\s+is)\s+(?:this|it)(?:\s+(?:video|one))?\s+(?:all\s+)?about$", re.I)
_PART = re.compile(
    r"^(?:skip|jump|go|seek|scrub|fast[\s-]?forward|rewind|find|(?:take|bring)\s+(?:me|it|us)|show\s+me|play)\s+(?:(?:ahead|forwards?|back|me)\s+)?(?:to\s+)?(?:the\s+)?"
    r"(?:(?:part|bit|section|moment|point|place|scene|chapter|spot)\s+(?P<what>(?:where|when|about|with|on|in\s+which|that|of)\b.+)|(?P<bare>(?:where|when)\b.+))$",
    re.I,
)  # 20 December: "skip to where Mr. Beast talks about the cameras" has no "part"
# "Skip to what he is sorry about" (21 December, 22:10: the 4B only scrolled). Not "go to what ...", nor "skip to what's next".
_PART_WHAT = re.compile(
    r"^(?:skip|jump|seek|scrub|fast[\s-]?forward|rewind)\s+(?:(?:ahead|forwards?|back|me)\s+)?to\s+(?P<what>(?:what|why|how|who)\b(?!(?:'s|\s+is|\s+comes)\s+(?:next|new|after)\b).+)$",
    re.I,
)
# "Skip to the secret code at the end of the video" (23 December: the 4B scrolled, then searched YouTube for "secret code").
# Not what the player has a button for, a time, or a place on the page.
_PART_THING = re.compile(
    r"^(?P<verb>skip|jump|seek|scrub|fast[\s-]?forward|rewind|go|(?:take|bring|get)\s+(?:me|it|us))\s+(?:(?:ahead|forwards?|back|me|right|straight|all\s+the\s+way)\s+)*to\s+"
    r"(?P<what>(?:the|his|her|their|that|this|a|an|any|some|when|[\w.-]+(?:\s[\w.-]+)?'s?)\s+\S.*)$",
    re.I,
)
_IN_IT = re.compile(r"\s*,?\s*\b(?:in|of|on|from)\s+(?:the|this|that|his|her|their)\s+(?:\w+\s+)?(?:video|clip|vid|podcast|episode|interview|stream)\b", re.I)
_AT_THE_END = re.compile(r"\b(?:at|near|towards?|by|right\s+at)\s+(?:the\s+)?(?:very\s+)?end\b", re.I)
_NO_THING = re.compile(
    r"^(?:(?:the|a|an|that|this|his|her|their|my)\s+)?(?:very\s+)?(?:(?:next|previous|prior|following|other|last|first|second|third|top|newest|latest)\s+(?:\w+\s+)?(?:one|video|vid|clip|song|track|short|episode|result|tab|page|slide|ad|email|message|window|app|line|chapter)s?\b"
    r"|(?:next|previous|beginning|start|end|ending|middle|top|bottom|half\s*way(?:\s+point)?|ads?|adverts?|commercials?|video|song|track|page|tab|window|app|website|site|settings|description|channel|playlist|queue|cent(?:er|re)|opening|final\s+(?:part|section|minutes?|seconds?)|middle\s+(?:part|section)|mid\s?-?point|(?:first|last|opening|closing)\s+(?:part|section)|chapter\s+\w+|home\s*page|library|store|desktop|folder|file|\d[\d:.]*)\b(?!\s+(?:where|when|about|scene|part|read|speech)))",
    re.I,
)
_TIMES = re.compile(r"\b(?:seconds|minutes?|mins?|secs?|(?:a|one|half)\s+(?:second|hour)|percent)\b", re.I)
_AND_THEN = re.compile(r"\b(?:and|then)\s+(?:then\s+|please\s+)*(?:open|write|copy|send|tell|pause|play|turn|mute|unmute|set|make|put|type|save|search|close|summari[sz]e|give|show|click|press|scroll|go|text|email)\b", re.I)
_BARE_SUM = re.compile(
    rf"^(?:(?:give|tell|write|make|get)\s+(?:me\s+)?)?(?:(?:a|an|the)\s+)?(?:\w+\s+)?{_SUM}(?:\s+(?:of\s+)?(?:it|this|that|everything|all\s+of\s+(?:it|this)|for\s+me))*$",
    re.I,
)
# "On the YouTube video on my screen, how much ...": the screen is where the video is.
_ON_SCREEN = re.compile(r"\s*,?\s*\b(?:on|in)\s+(?:my|the|this)\s+screen(?:\s+(?:right\s+)?now)?\b\s*,?", re.I)
_IN_VIDEO = re.compile(
    r"^(?:(?:on|in|about|from|for)\s+(?:the|this|that)\s+(?:youtube\s+)?(?:video|clip|vid)(?:\s+(?:that's|that\s+is|i'm|i\s+am)\s+(?:open|playing|watching))?)\s*[,:]?\s+",
    re.I,
)
# Somebody in the video, or the thing it is about: "how much did he buy the camera for?"
# Asked while a video is open (steps.py), that is a question about the video.
_PERSON = re.compile(
    r"\b(?:he|she|they|him|his|her|hers|them|their|he's|she's|they're|the\s+(?:guy|man|woman|person|speaker|host|narrator|creator|youtuber))\b",
    re.I,
)
_LEAD = re.compile(r"^(?:find\s+out|let\s+me\s+know)\s+", re.I)
_INTO_NOTE = re.compile(r"[\s,.]*\b(?:and|then)\b(?:(?!\b(?:and|then)\b).)*\bnotes?\b.*$", re.I | re.S)


# "... and send it to Nora". The steps for a video write to nobody, so they have to say so (23 December: the summary
# came, and of the sending not a word).
_TO_WHOM = r"(?P<who>(?!(?:me|myself|us|my\s+notes?|(?:the|a)\s+notes?)\b)(?:(?:my|our|the|his|her|their)\s+(?:\w+\s+)?)?[^\W\d_][\w'-]*(?:\s+(?-i:[A-Z])[\w'-]*)*)"
_SEND = r"(?:send|text|message|forward|share|post|e-?mail|dm|i?message|whats ?app)"
_THE_SUM = rf"(?:(?:a|an|the|your)\s+)?(?:(?:short|quick|brief|little)\s+)?(?:it|that|this|them|answer|result|{_SUM})\b"
_SENDS = (
    re.compile(rf"(?:[\s,;.]+(?:and|then)\b)+\s*(?:(?:also|please|then)\s+)*{_SEND}\s+{_THE_SUM}.*?\s(?:to|with|on|in)\s+{_TO_WHOM}.*$", re.I | re.S),
    re.compile(rf"(?:[\s,;.]+(?:and|then)\b)+\s*(?:(?:also|please|then)\s+)*(?:{_SEND}|tell)\s+(?=(?:my\s|(?-i:[A-Z]))){_TO_WHOM}(?:\s+(?:about\s+)?{_THE_SUM})?\W*$", re.I),
)
_SENDS_FIRST = (
    re.compile(rf"^(?:{_SEND}|give)\s+(?=(?:my\s|(?-i:[A-Z]))){_TO_WHOM}\s+(?:a|an|the)\s+(?:\w+\s+)?{_SUM}\b", re.I),
    re.compile(rf"^{_SEND}\s+(?:(?:a|an|the)\s+)?(?:\w+\s+)?{_SUM}\b.*\s(?:to|with)\s+{_TO_WHOM}\W*$", re.I),
)


def sends_to(task: str) -> tuple[str, str]:
    """Who is to get the answer about a video, and the request without that. "" for nobody but the user."""
    said = " ".join(task.replace("\u2019", "'").split())
    for rx in (*_SENDS, *_SENDS_FIRST):
        if m := rx.search(said):
            who = re.sub(r"^(?:my|our)\b", "your", m["who"], flags=re.I)
            return who, said[: m.start()] if rx in _SENDS else said
    return "", said


@dataclass
class VideoAsk:
    kind: str  # summary | question | moment
    question: str  # as Gemini gets it
    note: bool = False
    after: bool = False  # the video has to be found and opened first
    loose: bool = False  # only about the video if one is open: "how much did he pay?"
    stage: str = "start"
    screens: int = 0
    presses: int = 0  # of the Ask button
    shuts: bool = False  # the last of them closed a panel that was open
    opened: int = 0  # presses of the description's "more"
    unfolded: bool = False  # ... and the page says that it is open
    listed: bool = False  # the page has a button for its transcript, on the screen or below it
    tab: bool = False  # the panel's Transcript tab was pressed
    again: bool = False  # "Show transcript" was pressed a second time
    asked: bool = False  # Gemini got the question
    at: int = 0  # the second that Gemini's link was clicked for
    spot: tuple = ()  # where its field was clicked
    tries: int = 0  # clicks on it that did not put the cursor there
    looked: bool = False  # the answer was read from the picture, or the panel said that it has none
    links: list[str] = field(default_factory=list)  # the times that were links in the panel before it
    up: bool = False  # back up once, as the player was not to be seen
    before: list[str] = field(default_factory=list)  # the page's text before it
    buttons: list[str] = field(default_factory=list)  # ... and its buttons
    ask_y: int = 0  # how far down Ask was, in thousandths of the screen
    down: int = 0  # scrolled down to the panel
    downs: int = 0  # ... in so many scrolls
    moved: bool = False  # the page was scrolled on the way to the transcript
    said: list = field(default_factory=list)  # the transcript, once it is read
    ups: int = 0  # scrolls back to the player
    reading: object = None  # the model's answer from the transcript, asked for while the page goes back up
    jumps: int = 0  # scrolls straight to the transcript's button, by where the page says it is
    button_at: int = 10**6  # ... and where that was before the last of them
    thing: str = ""  # "the secret code": looked for word for word first
    late: bool = False  # "at the end of the video": looked for from there
    about: str = ""  # what its maker wrote under it
    sends: str = ""  # who was to get it as well: that is not done, and said
    shown: bool = False  # the address in front is that of a video
    named: bool = False  # the user said to use the Ask panel: nothing else will do
    brings: int = 0  # scrolls that brought Ask's button or field into view, by where the page says it is
    stood: int = 10**6  # where that was before the last of them

    # A command with others around it (video_chain.py), and a fact that the video does not tell (thing_asks.py).
    first: list = field(default_factory=list)  # commands before the skip
    then: list = field(default_factory=list)  # ... and after it
    by: object = None  # the skip by a time, of a kind "chain"
    muted: bool = False  # the player's sound was turned off a moment ago
    naming: object = None  # the panel is asked for the name of the thing of this Fact
    panel_said: str = ""  # what it had said to the question itself
    address: str = ""  # of the video
    found: tuple = ()  # (Fact, name) that is to be looked up in the next turn

    def unsent(self) -> str:
        return f" I did not send it to {self.sends}." if self.sends else ""


_HINT = re.compile(
    r"(?:(?:no|but|hey|ok|okay|actually|well|um|uh|yes|look|see|you know|i think|i see|wait)[\s,.!]+)*"
    r"(?:(?:(?:the|its|a|that|this|your|youtube's)\s+)?(?:(?:video|youtube)(?:'s)?\s+)?transcripts?(?:\s+(?:button|thing|section))?\s+(?:is|are|should\s+be|would\s+be|can\s+be\s+found|must\s+be|will\s+be|might\s+be)\s+(?:right\s+|down\s+|all\s+|actually\s+|usually\s+|probably\s+|always\s+|found\s+|there\s+)*"
    r"(?:in|under|inside|at|below|within|there|near|behind|on)\b.*"
    r"|(?:there(?:'s|\s+is)|it\s+(?:has|does\s+have)|(?:the|this|that)\s+video\s+(?:has|does\s+have)|you\s+(?:can|will|should|could)\s+(?:find|see|get|open)|i\s+can\s+see)\s+(?:(?:a|the|its)\s+)?(?:\w+\s+)?transcripts?\b.*"
    r"|it(?:'s|\s+is)\s+(?:right\s+|down\s+|there\s+)*(?:in|under|inside)\s+(?:the|its)\s+(?:video(?:'s)?\s+)?description\b.*"
    r"|(?:(?:please|just|now|then|so|can\s+you|could\s+you|try\s+to|you\s+have\s+to|you\s+need\s+to)\s+)*(?:look|check|open|expand|unfold|click|press|use|read|get|find|show|see|try|go|pull\s+up)\s+(?:\w+\s+){0,4}?(?:description\b.*\btranscript|transcript\b.*\bdescription)\b.*"
    r"|(?:(?:please|just|now|then|so)\s+)*(?:(?:look|check|search)\s+(?:in|inside|under)|expand|unfold)\s+(?:the|its)\s+(?:video(?:'s)?\s+)?description(?:\s+(?:for\s+it|again|please|box))*)",
    re.I,
)


# Without the word: "it's in the description under more", "check the description though". It counts only in the minutes after
# such a question (`Session.after_video`), so it may be said in few words.
_WHERE_IT_IS = re.compile(
    r"\b(?:in|under|inside|underneath|beneath|within|below|at\s+the\s+(?:bottom|end)\s+of)\s+(?:the|that|its|this|youtube's)\s+(?:\w+(?:'s)?\s+){0,2}?description\b"
    r"|\bmore\s+(?:section|part|tab|button)\s+(?:of|in)\s+(?:the\s+)?(?:video(?:'s)?\s+)?description\b|\bunder\s+more\b|\bdescription\s+(?:has|contains|includes|shows)\s+(?:it|the\s+(?:\w+\s+)?transcript)\b"
    r"|\b(?:check|look\s+(?:at|in|under|inside)|try|click|press|tap|hit|open|expand)\s+(?:on\s+)?(?:the|that|its)\s+(?:\w+\s+){0,3}?description\b"
    r"|\b(?:look|check|it's|it\s+is|is|click|press|tap|hit|try)\s+(?:on\s+|under\s+|inside\s+|behind\s+)*(?:the\s+)?[\"']?(?:show\s+)?more\b[\"']?(?:\s+(?:tab|button|part|section|option|link|first|and\b.*))?$", re.I)


def points_to_transcript(said: str) -> bool:
    """ "The transcript is in the description.": said after a question about the video that found none (25 December). The
    question is then gone through once more."""
    said = " ".join(said.replace("\u2019", "'").split()).strip(" .,!?")
    return len(said) <= 160 and (_HINT.fullmatch(said) is not None or _WHERE_IT_IS.search(said) is not None) and re.search(r"\b(?:copy|note|translate|download|send|save|write|summari[sz]e|skip|links?|codes?|coupon|merch|songs?|product|sponsor|job|website|tell|what|who|when|how|why|meeting|call|zoom|podcast|email|pdf|file)\b", said, re.I) is None


def video_ask(task: str) -> VideoAsk | None:
    """What `task` wants to know about a video. Whether one is open is for the
    page to say: "summarize this" can be about anything."""
    task = ask_panel.without_look_up(task)
    if (what := ask_panel.named(task)) is not None:
        found = (video_ask(what) if what else None) or VideoAsk("question", _asked(re.sub(r"^(?=(?:if|whether|about|the|his|her|this|that|their)\b)", "tell me ", what, flags=re.I)) if what else "")
        found.named, found.after = ask_panel.by_name(task), False
        found.loose = not found.named  # "ask Gemini ...", without a video, is for its website
        return found
    who, rest = sends_to(task)
    found = _video_ask(rest)
    if not found or found.kind == "question" and not found.note:  # a list is asked for as it was said
        listed, note = _list_ask(_PLEASE_SUFFIX.sub("", _POLITE.sub("", " ".join(rest.replace("\u2019", "'").split())).rstrip(" .,!?")))
        if listed and not (found and not note):
            found = VideoAsk("question", listed, note, loose=True)
    if not found and (plain := to_skip(rest)):
        found = _video_ask(plain)
    if not found and (plain := wordings.video_words(rest)):  # in words that these rules do not know
        found = _video_ask(plain)
    if found and found.kind == "moment" and who:
        return _video_ask(task) or _video_ask(wordings.video_words(task) or "")  # "skip to the part where he packs it and sends it to Nora"
    if found:
        found.sends = who
        found.late = found.kind == "moment" and bool(_AT_THE_END.search(rest))
    return found


# "Generate a list of the 10 apps this YouTuber talks about and what they do" (26 December: no question to these rules, so
# the 4B scrolled up and down the page). The Ask panel answers that.
_LISTS = re.compile(
    r"^(?:(?:i\s+(?:want|need|would\s+like)|i'd\s+like|let\s+me\s+(?:see|have|get)|(?:can|could|may)\s+i\s+(?:get|have|see)|(?:(?:generate|make|create|write|type|give|get|compile|build|put|draw|show|prepare|produce|come|pull|bring|tell|provide|do|assemble|collect|gather)(?:\s+(?:up|down|out|together|with|me|us|for\s+me))*))\s+)?"
    r"(?:(?:a|an|the|one|some|my)\s+)?(?:[\w-]+\s+){0,3}?(?:list|listing|rundown|run-down|breakdown|break-down|overview|bullet\s+points?|bullets|table|outline|recap)\s+(?:of|with|for|on|about|that|showing|containing|covering|from)\s+(?P<what>.+)$"
    r"|^(?:list|name|enumerate|itemi[sz]e|(?:write|note|jot|break)\s+down|tell\s+me|give\s+me|show\s+me|get\s+me|go\s+through|run\s+through)(?:\s+(?:out|down|off|me|for\s+me))*\s+(?P<bare>(?:all|each|every|everything|everyone|whatever)\b.+)$"
    r"|^(?:list|name|enumerate|itemi[sz]e)(?:\s+(?:out|down|off|me|for\s+me))*\s+(?P<those>the\b.+)$"
    r"|^(?P<alone>(?:all|each|every)\b.+\band\s+what\s+(?:it|they|each|every)\b.+)$",
    re.I,
)
_TELLS = r"(?:talk|mention|list|cover|show|recommend|review|discuss|name|explain|suggest|feature|use|go|say|bring|present|rank|describe|introduce|demo|test|tr(?:y|ie)|pick|point|give|teach|tell|speak|spoke|said|went|gave|told|showed|brought|taught|made|make|visit|cook|buy|bought|play|rate|compare|change|open|drive|eat|ate|build|built|count)\w*"
_FROM_IT = re.compile(
    rf"\b(?:he|she|they|this\s+(?:guy|man|woman|person|youtuber|creator|channel)|the\s+(?:guy|man|woman|person|speaker|host|narrator|creator|youtuber|presenter))\b(?:'s|'ve|\s+(?:has|have|is|are|was|were|just|also|actually))*\s+{_TELLS}"
    rf"|\b(?:mr|mrs|ms|dr)\.?\s+(?:\S+\s+){{1,4}}?{_TELLS}"
    r"|\b(?:in|from|on|throughout|during|of)\s+(?:(?:this|the|that|his|her|their)\s+)?(?:\w+\s+)?(?:video|clip|vid|podcast|episode|lecture|talk|interview|stream|tutorial)\b|\bthe\s+video\s+\w+s\b",
    re.I,
)
_MENTIONED = re.compile(r"\b(?:mentioned|talked\s+about|covered|featured|discussed|recommended|named|reviewed|brought\s+up|gone\s+over)\b", re.I)
_AND_WHAT = re.compile(r"\b(?:each|every|all)\b.*\b(?:and|with|plus)\b.*\b(?:what\s+(?:it|they|each|every|he|she|one)\b|descriptions?|explanations?)|\band\s+what\s+each\b", re.I)
# A list of something the user has, or that is to be found elsewhere.
_OTHER_LIST = re.compile(
    r"\b(?:playlists?|subscriptions?|tabs?|windows?|reminders?|to-?\s?dos?|tasks?|grocer\w+|shopping|calendar|events?\s+(?:today|tomorrow)|classes|homework|assignments?|downloads?|desktop|contacts?|inbox|bookmarks?|history|watch\s+later|videos\s+(?:by|from|on|about)"
    r"|(?:my|our)\s+(?!youtube|video)\w+|apps?\s+(?:on|installed|i|that\s+i|running|open)\b|research|google|websites?|online|the\s+(?:web|internet)|sources?|wikipedia|exam|quiz|question\s+\d+|notes?\s+app|system\s+settings|photos?|songs?\s+in\s+my|spreadsheet|slides?|presentation|report)\b",
    re.I,
)


_SAYS_FIRST = re.compile(r"^(?:(?:hey|hi|um+|uh+|uhm|er|like|so|okay|ok|and|now|please)\b[\s,]*|(?:i\s+want|i\s+need|i'd\s+like|i\s+would\s+like)\s+you\s+to\s+)+", re.I)
_KEPT = re.compile(r"[\s,.]*\b(?:and|then)\b(?:(?!\b(?:and|then)\b).)*\b(?:put|write|save|add|drop|store|type|paste|copy|keep)\b(?:(?!\b(?:and|then)\b).)*\bnotes?\s*$|\s+(?:in|into|to|on)\s+(?:a\s+(?:new\s+|fresh\s+)?note|(?:my\s+)?notes)\s*$", re.I)
_JUST_IT = re.compile(r"(?:the|this|that)\s+(?:\w+\s+)?(?:video|clip|vid)(?:'s)?(?:\s+(?:description|transcript|comments?|title))?", re.I)


def _list_ask(text: str) -> tuple[str, bool]:
    """The question for a list of what is in the open video, and whether it goes into a note; "" for everything else."""
    asks = re.sub(r"(?<=\bof),\s*(?:like|um+|uh+),\s*|,\s*(?:like|um+|uh+)\s*,", " ", _SAYS_FIRST.sub("", text)).strip(" .,!?")
    note = _KEPT.search(asks) is not None
    asks = " ".join(_KEPT.sub("", asks).split()).strip(" .,!?")
    before = _IN_VIDEO.match(asks)
    m = _LISTS.match(asks[before.end() :].strip() if before else asks)
    if m is None or _OTHER.search(asks) or _OTHER_LIST.search(asks) or re.search(r"\b(?:find|search|look\s+(?:up|for)|open|play|watch)\b.{0,30}\b(?:a|an|some|the)\s+\w*\s*(?:video|vid|clip)\b", asks, re.I):
        return "", False
    if _JUST_IT.fullmatch(m["what"] or ""):
        return "", False  # "a rundown of this video" is a summary
    if not (before or _FROM_IT.search(asks) or _MENTIONED.search(asks) or _AND_WHAT.search(asks)):
        return "", False
    asks = f"Make {asks}" if re.match(r"(?:a|an|the)\s", asks, re.I) else f"List {asks}" if m["alone"] else asks
    return f"{asks[0].upper()}{asks[1:]}. Answer in a concise way.", note


def _video_ask(task: str) -> VideoAsk | None:
    said = " ".join(task.replace("\u2019", "'").split())
    note = bool(_WRITES.search(said) and not _OLD_NOTE.search(said))
    text = _PLEASE_SUFFIX.sub("", _POLITE.sub("", said).rstrip(" .,!?")).strip(" .,!?")
    text = re.sub(r"^(?:and|then|now|so|ok|okay|also|uh|um)[\s,]+", "", text, flags=re.I)
    text = re.sub(r"^(?:(?:can|could|would|will) you|please|go ahead and)\s+", "", text, flags=re.I)
    text = re.sub(r"^(?:(?:uh|um|uhm|er)[\s,]+)+", "", text, flags=re.I)  # "can you uh skip to ..."
    asks = _INTO_NOTE.sub("", text).strip(" .,!?") if note else text
    asks = _ON_SCREEN.sub(" ", asks).strip(" .,!?")
    this = False
    if m := _IN_VIDEO.match(asks):
        asks, this = asks[m.end() :].strip(" .,!?"), True
    if re.fullmatch(r"what(?:'s| is| was) (?:his|her|their) (?:newest|latest|last|most recent|first|oldest) (?:youtube )?(?:video|vid|upload)", asks, re.I):
        return None  # to be found, not a question about the one that is open
    if not asks or len(asks) > 400:
        return None
    if (m := _PART.match(asks)) and not (m["bare"] and _OTHER.search(m["bare"])):  # not "go to where the comments are"
        what = (m["what"] or m["bare"]).strip()
        if re.match(r"(?:of|on|in)\s+(?:the|this|that|my)\s+(?:\w+\s+)?(?:page|article|website|site|e-?mail|pdf|document|doc|file|chat|conversation|book|paper)\b", what, re.I):
            return None  # "go to the part of the page about shipping"
        if re.fullmatch(r"(?:where\s+)?(?:the\s+)?comments?(?:\s+section)?(?:\s+(?:are|is|start|begin)s?)?", what, re.I):
            return None  # that is a place on the page
        return VideoAsk("moment", f"At what time in the video is the part {what}? Reply with only the timestamp.")
    if (m := _PART_WHAT.match(asks)) and not _OTHER.search(m["what"]):
        return VideoAsk(
            "moment", f"At what time in the video is the part about {m['what'].strip()}? Reply with only the timestamp."
        )
    if (m := _PART_THING.match(asks)) and not (note or _AND_THEN.search(asks)):
        what = _IN_IT.sub("", re.split(r"[.,;!?]+\s", m["what"])[0]).strip(" .,!?")  # "…, corner key. Cold red door key": other talk
        here = this or bool(_THIS_VIDEO.search(asks))  # "go to the giveaway": a page has such places too
        if what and not (_NO_THING.match(what) or _OTHER.search(what) or _TIMES.search(what)) and (here or re.match(r"(?:skip|jump|seek|scrub|fast|rewind)", m["verb"], re.I)):
            return VideoAsk("moment", f"At what time in the video is the part with {what}? Reply with only the timestamp.", loose=True, thing=what)
    if _OTHER.search(asks):
        return None
    this = this or bool(_THIS_VIDEO.search(asks))
    if s := _SUMS.search(asks):
        if f := _FINDS.search(asks[: s.start()]):
            # "Find a video about a summary of the Odyssey" asks for no summary.
            then = _THEN_SUMS.search(asks, f.end())
            found = re.search(r"\b(?:videos?|youtube|vids?)\b", asks, re.I)
            return VideoAsk("summary", TO_GEMINI, note, after=True) if then and found else None
        return VideoAsk("summary", TO_GEMINI, note) if this or _BARE_SUM.match(asks) else None
    if _ABOUT.match(asks) or _QUESTION.match(asks) and (this or _SAID.search(asks)):
        return VideoAsk("question", _asked(asks), note)
    if _QUESTION.match(asks) and _PERSON.search(asks) and not re.search(r"\b(?:last\s+night|yesterday|today|tonight|this\s+(?:morning|week|weekend|season|year)|tomorrow)\b", asks, re.I):
        return VideoAsk("question", _asked(asks), note, loose=True)
    return None


_VIDEO = r"(?:(?:the|this|that|my)\s+)?(?:you\s?tube\s+)?(?:video|clip|vid|playback|footage|recording|podcast|episode|stream|timeline|you\s?tube)(?:\s+(?:timeline|player))?"
_WAY = r"(?:\s+(?:ahead|forwards?|back|over|right|straight|directly|quickly|all\s+the\s+way|on|now|fast|immediately|past\s+the\s+\w+))*"
_SKIPS = r"(?:skip|jump|leapfrog|cut|seek|scrub|fast[\s-]?forward|rewind)"
_REACH = r"(?:(?:we|you|it|i)\s+)?(?:reach(?:es)?|gets?\s+to|see|find|hits?|show|reveal)"
_BEFORE_SKIP = re.compile(
    r"^(?:(?:hey|yo|bro|bruh|dude|man|ugh|wait|okay|ok|please|just|quickly|quick|now|go\s+ahead\s+and|(?:can|could|would|will)\s+you(?:\s+be\s+able\s+to)?|would\s+it\s+be\s+(?:okay|ok|possible|alright)(?:\s+for\s+you)?\s+to|is\s+it\s+possible\s+to"
    r"|i\s+(?:need|want)\s+(?:you\s+)?to|i(?:'d|\s+would)\s+like\s+(?:you\s+)?to|let's|let\s+us)\b[\s,.!]*)+",
    re.I,
)
_MINDS = re.compile(r"^.{0,20}?\bwould\s+you\s+mind\s+(skipp|jump|scrubb|seek|fast[\s-]?forward|rewind|mov|advanc|navigat|find|go)ing\s+", re.I)
_AFTER_SKIP = re.compile(r"(?:[\s,]+(?:now|already|please|quick|real\s+quick|quickly|for\s+me|hurry(?:\s+up)?|right\s+now|thanks|thank\s+you))+$", re.I)
_TO_SKIP = [re.compile(rx, re.I) for rx in (
    # "fast-forward the video to the recipe", "move the timeline ahead until we reach the code", "skip ahead until the code appears"
    rf"^(?:make\s+)?(?:{_SKIPS}|advance|move|navigate|push|bring|take|get|fast[\s-]track)?\s*(?:through\s+)?{_VIDEO}(?:\s+(?:go|jump|skip))?{_WAY}\s+(?:to|until|till)\s+(?:{_REACH}\s+)?(?P<what>.+?)(?:\s+(?:appears?|starts?|begins?|comes?\s+(?:up|on)|shows?\s+up))?$",
    rf"^(?:{_SKIPS}|advance)(?:\s+(?:me|it|this|through))?{_WAY}\s+(?:to|until|till|into|for)\s+(?:{_REACH}\s+)?(?P<what>.+?)(?:\s+(?:appears?|starts?|begins?|comes?\s+(?:up|on)|shows?\s+up))?$",
    # "skip the intro and go straight to the recipe"
    rf"^skip\s+(?:\w+\s+){{1,4}}?(?:and\s+)?(?:(?:go|get|jump|move|take\s+me){_WAY}\s+to|find|show\s+me)\s+(?P<what>.+)$",
    # "find the explosion in this video": only when it says so
    rf"^(?:(?:go\s+)?find|locate|search\s+for|show(?:\s+me)?|see|watch|look(?:\s+(?:at|for))?|check(?:\s+out)?|hit|point\s+to|seek|(?:(?:go|head|get|navigate|switch|move|jump|(?:take|bring|direct)\s+me){_WAY}\s+to))\s+(?P<what>.+?)\s+(?:in|from|of)\s+(?:(?:the|this)\s+one|{_VIDEO})$",
)]  # fmt: skip
# What the page or the player has, a time, or a question: no moment of the video.
_PLACE = re.compile(
    r"\b(?:seconds|(?:a|one|each|half)\s+second|minutes?|mins?|secs?|hours?|percent|links?|titles?|names?|likes?|dislikes?|views?|subscribers?|thumbnails?|captions?|subtitles?|transcripts?|quality|resolution|length|duration|speed|volume|sound|settings|options|menu|buttons?|channel|playlist|description|comments?|ads?|adverts?|commercials?|sources?|date|part|parts|moment|place|time|timestamps?|version|size)\b"
    r"|^(?:me|it|him|her|them|us|this|that|one|you|there|here|what|where|when|why|how|who|if|whether|out|all|everything|something|anything|more|some|any|another|other|next|previous|last|full|\d|(?:one|two|three|four|five|six|seven|eight|nine|ten|twenty|thirty|forty|fifty)\b)",
    re.I,
)


def to_skip(text: str) -> str:
    """The same request as "skip to the ...", "" when it is none (the 1,000 wordings of 23 December)."""
    said = " ".join(text.replace("\u2019", "'").split()).strip(" .,!?")
    said = _MINDS.sub(lambda m: {"skipp": "skip", "scrubb": "scrub", "mov": "move", "advanc": "advance", "navigat": "navigate"}.get(m[1].lower(), m[1]) + " ", said)
    said = _AFTER_SKIP.sub("", _BEFORE_SKIP.sub("", wordings.trimmed(_BEFORE_SKIP.sub("", said)))).strip(" .,!?")
    if not said or len(said) > 160:
        return ""
    m = next((m for rx in _TO_SKIP if (m := rx.match(said))), None)
    if m is None:
        return ""
    what = _IN_IT.sub("", m["what"]).strip(" .,!?")
    if _NO_THING.match(what):
        return ""
    if re.match(r"(?:the\s+)?(?:part|moment|bit|scene|section)\s+(?:where|when|about|with)\s", what, re.I):
        return f"skip to {what}"
    what = re.sub(r"(?<=\w\w)\s+(?:part|bit|moment|segment|section|scene|place)$", "", what, flags=re.I)  # "the sponsor part"
    bare = re.sub(r"^(?:the|a|an|that|this|his|her|their|some)\s+", "", what, flags=re.I)
    if not bare or bare.lower() in ("the", "a", "an") or len(bare.split()) > 9 or _PLACE.search(bare) or _NO_THING.match(what) or _OTHER.search(what):
        return ""
    return f"skip to {what}" if bare != what or re.match(r"[\w.-]+(?:\s[\w.-]+)?'s?\s", what) else f"skip to the {what}"


def question_for(said: str) -> VideoAsk:
    """Any question at all, for the Ask panel of the video that is open."""
    return VideoAsk("question", _asked(ask_panel.bare(said)))


def _asked(asks: str) -> str:
    asks = _LEAD.sub("", asks) or asks
    return f"{asks[0].upper()}{asks[1:]}? Answer in a concise way."


# ---------------------------------------------------------------- the page's text
_STAMP = re.compile(r"^(\d{1,2}(?::\d{2}){1,2})$")
_STAMPED = re.compile(r"^(\d{1,2}(?::\d{2}){1,2})\s+(\S.*)$", re.S)
# How a line of the transcript is named for a screen reader: "1 minute, 5 seconds and then we ...".
_SPOKEN = re.compile(r"^(?:(\d+)\s+hours?,?\s*)?(?:(\d+)\s+minutes?,?\s*)?(?:(\d+)\s+seconds?,?\s*)?(\S.*)?$", re.S)


# "5 hours ago" beside a comment. 21 December, 21:43: four comments under a video were read as its
# transcript ("0:00 to 300:00, 4 lines"), and the summary was of the pinned comment.
_AGO = re.compile(r"\W*\d+\s+(?:second|minute|hour)s?\s+ago\b(?:\W*edited\W*)?", re.I)


def stamp(text: str) -> int:
    total = 0
    for part in text.split(":"):
        total = total * 60 + int(part)
    return total


def _timed(texts: list[str]) -> list[tuple[int, str]]:
    """Each line with a time, and the words up to the next time."""
    out: list[tuple[int, list[str]]] = []
    for text in (" ".join(t.split()) for t in texts):
        if _AGO.fullmatch(text):
            if out:
                out[-1][1].extend([""] * 4)  # what follows is a comment
            continue
        if m := _STAMP.match(text):
            out.append((stamp(m[1]), []))
        elif m := _STAMPED.match(text):
            out.append((stamp(m[1]), [m[2]]))
        elif (m := _SPOKEN.match(text)) and any(m.group(1, 2, 3)):
            out.append((int(m[1] or 0) * 3600 + int(m[2] or 0) * 60 + int(m[3] or 0), [m[4]] if m[4] else []))
        elif out and len(out[-1][1]) < 4:
            out[-1][1].append(text)
    return [(t, " ".join(filter(None, words))) for t, words in out]


def transcript(*lists: list[str]) -> list[tuple[int, str]]:
    """The transcript on the page, as (seconds, words); [] without one. Other
    things have times too: the lengths of the videos at the side go up and
    down, and chapters are far apart."""
    best: list[tuple[int, str]] = []
    for texts in lists:
        run: list[tuple[int, str]] = []
        for t, words in [*_timed(texts), (-1, "")]:
            if run and t < run[-1][0]:
                spoken = [r for r in run if r[1]]
                # The length of the first video at the side can follow the last line.
                tail = range(max(1, len(spoken) - 6), len(spoken))
                spoken = spoken[: next((i for i in tail if spoken[i][0] - spoken[i - 1][0] > 120), len(spoken))]
                gaps = [b[0] - a[0] for a, b in zip(spoken, spoken[1:], strict=False)]
                if (
                    len(spoken) >= 4
                    and median(gaps) <= 25
                    and sum(len(w) for _, w in spoken) > sum(len(w) for _, w in best)
                ):
                    best = spoken
                run = []
            run.append((t, words))
    return best


# Only the panel's own lines, whole. 26 December: "The host runs an experiment with ..." passed for its foot, "Reports from ..." for a
# button and "Working from home ..." for a sign that it was at it, so an answer that stood there was not taken.
_FOOT = re.compile(
    r"\W*(?:ask|ask (?:a question|anything|gemini|youtube|about this video)|(?:.{0,40}\b(?:quality|accuracy) may vary\b.{0,60})|(?:this is )?(?:an )?experiment(?:al)?(?: (?:feature|ai|tool))?"
    r"|(?:good|bad) response|copy(?: (?:text|response))?|learn more|share feedback|send(?: feedback)?|report(?: (?:response|abuse|a problem|an issue|this))?)\W*",
    re.I,
)
# Under every answer and over the field: nothing below it is an answer.
_END = re.compile(r"\W*(?:(?:ai|gemini|ask)(?:\W+\w+){0,4}|(?:its |the )?(?:responses|answers))\s+can make mistakes\b.{0,80}", re.I)
_BUSY = re.compile(
    r"\W*(?:gemini (?:is typing|said)|(?:thinking|generating|loading|analy[sz]ing|searching|working|looking|watching|reading|checking)"
    r"(?: (?:it|on it|(?:(?:through|for|at|on|up) )?(?:(?:the|this|your|an?) )?(?:video|transcript|response|answers?|question|request|details)))?)\W*"
    r"|\W*(?:thinking|generating|loading|analy[sz]ing|searching|working|looking|watching|reading|checking)\b.{0,50}(?:\u2026|\.{3})\s*",
    re.I,
)
_FAILED = re.compile(
    r"\W*(?:(?:oops|sorry|hmm)\W+)?(?:something went wrong|an error (?:has )?occurred|(?:please )?try again(?: later)?|(?:i'?m |we'?re )?having (?:trouble|problems)\b"
    r"|(?:i|we|gemini|ask) (?:can(?:'|\u2019)?t|cannot|could(?:n(?:'|\u2019)t| not)) (?:answer|respond|load|connect|help with that|generate)\b|(?:ask|gemini|this feature) is(?:n(?:'|\u2019)t| not) available\b).{0,120}",
    re.I | re.S,
)


def failed(said: str) -> bool:
    """The panel's own word that it has no answer, as after a lost connection."""
    return bool(_FAILED.fullmatch(said))


_VIEWS = re.compile(r"[\d.,]+\s?[KMB]?\s+views?\b.{0,40}", re.I)
_UNDER = re.compile(r"\W*(?:\W*(?:show )?(?:more|less)|\u2026|\.{3}|(?:in this video )?transcript|chapters|(?:[\d.,]+[KMB]?\s+)?comments?|sort by|view all|follow along.*|\d)\W*", re.I)


def description(texts: list[str]) -> str:
    """What stands under the video's title, from its views to the comments; "" when it is not there."""
    said = [" ".join(t.split()) for t in texts]
    at = next((i for i, t in enumerate(said) if _VIEWS.fullmatch(t)), None)
    if at is None:
        return ""
    out: list[str] = []
    for t in said[at + 1 : at + 200]:
        if _UNDER.fullmatch(t):
            break
        if t and not (out and out[-1] == t) and not re.fullmatch(r"\d+\s?\w+\s+ago", t):
            out.append(t)
    return " ".join(out)[:2500] if len(" ".join(out)) >= 30 else ""


def _plain(text: str) -> str:
    return " ".join(re.findall(r"[^\W_]+", text.lower()))


def _question_at(texts: list[str], question: str) -> int:
    asked = _plain(question)
    # The panel may show the question cut short, or in other letters: 20 December, a long one was not found.
    return max((i for i, t in enumerate(texts) if (p := _plain(t)) == asked or len(p) >= 24 and (asked.startswith(p) or p.startswith(asked[:60]))), default=-1)


def stands_there(texts: list[str], question: str) -> bool:
    return _question_at(texts, question) >= 0


def wants_list(question: str) -> bool:
    """Its answer comes in many parts, with pauses, and is long."""
    return bool(re.search(r"\b(?:list|each|every)\b", question, re.I))


def _listed(out: list[str]) -> list[str]:
    """Each entry of a list on a line of its own: after its bullet, or, where the browser leaves that out, a name before
    "(" or ":", when there are three or more of them."""

    def named(i: int) -> bool:
        return 0 < i < len(out) - 1 and len(out[i]) <= 60 and bool(re.search(r"[.:!?]$", out[i - 1]) and re.match(r"[(:]", out[i + 1]))

    names = {i for i in range(len(out)) if named(i)}
    names = names if len(names) >= 3 else set()
    lines, starts = [], False
    for i, text in enumerate(out):
        bare = text.lstrip("\u2022- ")
        if text.startswith("\u2022") and not bare:
            starts = True
            continue
        lines.append("\n- " + bare if starts or text.startswith("\u2022") or i in names else text)
        starts = False
    return lines


def gemini_answer(texts: list[str], question: str, before: list[str]) -> str:
    """What the page says under the question and did not say before it was asked."""
    at = _question_at(texts, question)
    if at < 0:
        return ""
    now = [" ".join(t.split()) for t in texts]
    # Counted: asked a second time, the same question gets the same answer, and that is one more than before.
    old, there, out, known = Counter(" ".join(t.split()) for t in before), Counter(now), [], 0
    for text in now[at + 1 :]:
        if not text or _BUSY.fullmatch(text):
            continue
        if _END.fullmatch(text):
            break
        if _FOOT.fullmatch(text):
            if out:
                break
            continue
        if there[text] <= old[text] and (len(text) > 2 or not out):
            known += 1
            if known >= 3:
                # The rest of the page, also when nothing has come yet: the answer stands right under the question. 28 December:
                # while Gemini was at it, "5M", the views of a suggested video far below, was told as its answer.
                break
            continue
        known = 0
        out.append(text)
        if sum(map(len, out)) > 3000:
            break
    out = without_cards(out)
    said = re.sub(r"\s+([,.;:!?)])", r"\1", " ".join(_listed(out)))
    # Gemini's times are buttons, not text: "(0:12 - 1:40)" reads "( -)".
    said = re.sub(r"\s*\((?:[\s,;\-\u2013\u2014]|and|to)*\)", "", said)
    return re.sub(r" ?\n ?", "\n", said).strip()


def new_times(buttons: list[str], before: list[str]) -> list[str]:
    """The times that came as buttons with the answer, in order: Gemini's
    "1:14" is a button that jumps there, so it is not in the page's text."""
    old, out = Counter(before), []
    for name in buttons:
        name = " ".join(name.split())
        if old[name] > 0:
            old[name] -= 1
        elif len(name) <= 40 and first_time(name) is not None:
            out.append(name)
    return out


# "1 minute" has no seconds: 26 December, of "1:00 - 1:23" only the end was seen, and the video went there.
_SPOKEN_TIME = re.compile(r"(?=.*\d)\W*(?:\d+ hours?\b\W*)?(?:\d+ minutes?\b\W*)?(?:\d+ seconds?\b\W*)?|\W*\d{1,2}(?::\d{2}){1,2}\W*", re.I)
_LINK_TIME = re.compile(r"[?&]t=(\d+)s?(?:&|#|$)")


def link_time(el: dict) -> int | None:
    """The second that a link by the name of a time leads to."""
    m = _LINK_TIME.search(str(el.get("url") or "")) if el.get("role") == "AXLink" else None
    return int(m[1]) if m and _SPOKEN_TIME.fullmatch(str(el.get("label") or el.get("title") or "")) else None


_HEAD = re.compile(r"\W*ask about this video\W*", re.I)


def linked_times(controls: list[dict], question: str, foot: int = 10**6, before: list[str] | tuple = ()) -> list[str]:
    """The times under the question in Ask's panel, in order. 26 December: "10:33" was a link there by the name of "10 minutes,
    33 seconds", neither text nor a button, and the answer was waited for until the time was up. `foot`: where the panel's
    field is; a chapter's link below it is no answer."""
    asked = _plain(question)

    def is_it(el):
        p = _plain(str(el.get("value") or ""))
        return el.get("role") == "AXStaticText" and len(p) >= 12 and (p == asked or len(p) >= 24 and asked.startswith(p))

    bubble = max((el for el in controls if is_it(el)), key=lambda el: el["y"], default=None)
    # A long answer moves the question out of sight: then all of the panel that shows, and only what is new there.
    head = next((el for el in controls if el.get("role") in ("AXStaticText", "AXHeading") and _HEAD.fullmatch(str(el.get("value") or el.get("title") or ""))), None)
    if bubble is None and (head is None or foot == 10**6):
        return []
    old = Counter(before if bubble is None else ())
    start = bubble or {**head, "w": 330}
    out = []
    rows, top = [], None  # line by line: two links of one line may stand a pixel apart
    for el in sorted(controls, key=lambda el: el["y"]):
        if link_time(el) is not None:
            top = el["y"] if top is None or el["y"] - top > 8 else top
            rows.append((top, el["x"], el))
    for _, _, el in sorted(rows, key=lambda r: r[:2]):
        at = link_time(el)
        # Under the question and in its column: the description has such links, too.
        if at is not None and start["y"] < el["y"] < foot and start["x"] - 120 < el["x"] < start["x"] + start["w"]:
            h, rest = divmod(at, 3600)
            name = f"{h}:{rest // 60:02d}:{rest % 60:02d}" if h else f"{rest // 60}:{rest % 60:02d}"
            if old[name] > 0:
                old[name] -= 1
            else:
                out.append(name)
    return out


def short(text: str, limit: int) -> str:
    """Cut at the end of a sentence."""
    if len(text) <= limit:
        return text
    cut = text[:limit]
    end = max(cut.rfind(". "), cut.rfind("\n"), cut.rfind("! "), cut.rfind("? "))
    return cut[: end + 1].rstrip() if end > limit // 2 else cut.rsplit(" ", 1)[0] + " ..."


def first_time(text: str) -> int | None:
    m = re.search(r"(?<![\d:])\d{1,2}(?::\d{2}){1,2}(?![\d:])", text)
    return stamp(m[0]) if m else None


# --------------------------------------------------- the transcript, on this Mac
SUMMARY_PROMPT = """This is the transcript of a YouTube video:
<transcript>
{text}
</transcript>
Summarize the video in a concise way: first one sentence that says what it is about, then at most five short lines that begin with "- ", with the main points in order. Use only what is said there. Reply with only the summary."""
PART_PROMPT = """This is part {n} of {of} of the transcript of a YouTube video:
<transcript>
{text}
</transcript>
{want} Use only what is said there. Reply with only that, in at most four short sentences. If this part has nothing for it, reply none."""
MERGE_PROMPT = """These are notes on the parts of one YouTube video, in order:
{text}

{want} Use only these notes. Reply with only that."""
QUESTION_PROMPT = """This is the transcript of a YouTube video:
<transcript>
{text}
</transcript>
{want} Use only what is said there. Reply with only the answer, in one to three sentences. If it is not said there, reply none."""
# Asked to write down "what there is for it", the 4B made up headphones that nobody had mentioned (20 December, a test).
PART_QUESTION_PROMPT = """This is part of the transcript of a YouTube video:
<transcript>
{text}
</transcript>
Question about the video: {want}
Is the thing the question asks about named in this part? If it is not, reply with only: none. If it is, reply with only what is said about it, in one or two sentences, with the exact names and numbers."""
MOMENT_PROMPT = """These are lines of the transcript of a YouTube video, each with its time:
{text}

{want} If it is in these lines, reply with only the time of the line where it begins. If it is not, reply none."""
_SUM_UP = 'Summarize the video in a concise way: first one sentence that says what it is about, then at most five short lines that begin with "- ", with the main points in order.'


_SMALL = frozenset(
    "a an the this that these those is are was were be been do does did has have had can could will would should may might must i you he she it we they me him her us them my your his its our their"
    " what which who whom whose when where why how many much of in on at to for from by with about as and or but if so than then there here not no yes video clip vid part time name named called"
    " say says said tell tells talk talks mention mentions get gets got go goes use used show shows make makes answer concise way please just any some".split()
)
_WORD = re.compile(r"[^\W_]+(?:'[a-z]+)?", re.I)


def phrases(text: str) -> list[list[str]]:
    """Two or more words that say something, side by side: "secret code" and "corner key" in "what is the secret code for the corner key?"."""
    runs: list[list[str]] = [[]]
    for w in _WORD.findall(text.lower()):
        word = w.removesuffix("'s")
        if word in _SMALL or word.isdigit():
            runs.append([])
        else:
            runs[-1].append(word)
    return [r for r in runs if len(r) >= 2]


def spoken(said: list[tuple[int, str]], phrase: list[str]) -> list[int]:
    """The lines (by number) in which these words begin, side by side; they may run on into the next line."""
    want = [w.rstrip("s") for w in phrase]
    words = [(n, w.lower().removesuffix("'s").rstrip("s")) for n, (_, line) in enumerate(said) for w in _WORD.findall(re.sub(r"\[[^\]]*\]", " ", line))]
    hits = [words[i][0] for i in range(len(words) - len(want) + 1) if all(words[i + k][1] == want[k] for k in range(len(want)))]
    return sorted(set(hits))


def _near(said: list[tuple[int, str]], asked: str) -> str:
    """What is said around the question's own words, "" when they are not said."""
    hits = sorted({n for run in phrases(asked) for pair in zip(run, run[1:], strict=False) for n in spoken(said, list(pair))})
    if not hits or len(hits) > 12:
        return ""
    keep = sorted({k for n in hits for k in range(max(0, n - 2), min(len(said), n + 4))})
    out = ""
    for k in keep:
        out += ("" if not out or k - 1 in keep else "\n(\u2026)\n") + said[k][1] + " "
    return out[:PART_CHARS]


def respelled(text: str, about: str) -> str:
    """A code as its maker wrote it under the video: "ck-ame show" is how the captions heard "CK-GAMESHOW"."""
    for code in dict.fromkeys(re.findall(r"(?<![\w/.@-])(?=[A-Z0-9-]*[A-Z])[A-Z0-9][A-Z0-9-]{4,}(?![\w/.@-])", about)):
        bare = re.sub(r"\W", "", code).lower()
        words = list(re.finditer(r"[\w-]+", text))
        i, out, end = 0, "", 0
        while i < len(words):
            heard = [(re.sub(r"\W", "", "".join(w[0] for w in words[i : i + n])).lower(), n) for n in range(1, 5) if i + n <= len(words)]
            # "the game show" is no "CK-GAMESHOW": it has to begin as the code does.
            best, n = max(((SequenceMatcher(None, h, bare).ratio() if h[:2] == bare[:2] else 0.0, n) for h, n in heard), key=lambda r: (r[0], -r[1]))
            if best >= 0.86:
                out += text[end : words[i].start()] + code
                end = words[i + n - 1].end()
                i += n
            else:
                i += 1
        text = out + text[end:]
    return text


def parts_of(lines: list[str]) -> list[str]:
    out = [""]
    for line in lines:
        if out[-1] and len(out[-1]) + len(line) > PART_CHARS:
            out.append("")
        out[-1] += line
    return out


async def from_transcript(provider, said: list[tuple[int, str]], ask: VideoAsk, stopping=lambda: False) -> str:
    """The answer of the model on this Mac, "" when the transcript has none."""
    if ask.kind == "moment":
        if run := next(iter(phrases(ask.thing)), None):
            # The words themselves, said at one place: no model needed (23 December: it said 0:00 for a code at 31:49).
            at = [said[n][0] for n in spoken(said, run)]
            if at and (ask.late or at[-1] - at[0] <= 90):
                t = next(x for x in at if at[-1] - x <= 90)
                return f"{t // 60}:{t % 60:02}"
        timed = parts_of([f"{t // 60}:{t % 60:02} {w}\n" for t, w in said])
        for part in reversed(timed) if ask.late else timed:
            if stopping():
                return ""
            reply = _or_nothing(
                await _ask(provider, MOMENT_PROMPT.format(text=part, want=ask.question), None, 16, PART_TIMEOUT_S), 40
            )
            at = first_time(reply)
            if at is not None and f"{at // 60}:{at % 60:02} " in part:  # a line it was shown
                return f"{at // 60}:{at % 60:02}"
        return ""
    under = f"\n(Written under the video by its maker, codes and names are spelled right here:) {ask.about}" if ask.about else ""
    if ask.kind == "question" and (near := respelled(_near(said, ask.question), ask.about)):
        want = f"The user asks about the video: {ask.question}"
        prompt = QUESTION_PROMPT.format(text=near + under, want=want)
        if reply := _or_nothing(await _ask(provider, prompt, None, 320, PART_TIMEOUT_S, lines=True), 1600):
            return reply
        if stopping():
            return ""
    parts = parts_of([w + " " for _, w in said])
    some = len(parts) > PARTS
    if some:
        parts = [parts[round(i * (len(parts) - 1) / (PARTS - 1))] for i in range(PARTS)]
    if ask.about and ask.kind == "question":
        # 23 December: a code that he only calls "the code" is written there. Codes, links and names are spelled right there.
        parts = [*parts, under] if len(parts) > 1 else [parts[0] + under]
    want = _SUM_UP if ask.kind == "summary" else f"The user asks about the video: {ask.question}"
    if len(parts) == 1:
        prompt = SUMMARY_PROMPT if ask.kind == "summary" else QUESTION_PROMPT
        return _or_nothing(
            await _ask(provider, prompt.format(text=parts[0], want=want), None, 320, PART_TIMEOUT_S, lines=True), 1600
        )
    notes = []
    asked = ask.question.removesuffix(" Answer in a concise way.")
    for n, part in enumerate(parts, 1):
        if stopping():
            return ""
        if ask.kind == "summary":
            prompt = PART_PROMPT.format(n=n, of=len(parts), text=part, want="Write down what is said in this part.")
        else:
            prompt = PART_QUESTION_PROMPT.format(text=part, want=asked)
        if note := _or_nothing(await _ask(provider, prompt, None, 160, PART_TIMEOUT_S), 900):
            notes.append(f"{len(notes) + 1}. {note}")
    if not notes:
        return ""
    reply = _or_nothing(
        await _ask(
            provider, MERGE_PROMPT.format(text="\n".join(notes), want=want), None, 320, PART_TIMEOUT_S, lines=True
        ),
        1600,
    )
    return f"{reply}\n(From parts of a very long video.)" if reply and some else reply


GEMINI_PROMPT = """The screenshot shows a YouTube page with a panel where the user asked about the video: "{question}" Copy the answer under that question, word for word. Reply with only the answer. If there is no answer yet, reply none."""


async def read_answer(provider, frame: Frame, question: str) -> str:
    """The answer in the panel as the model sees it, when the app cannot read the page."""
    said = _or_nothing(await _ask(provider, GEMINI_PROMPT.format(question=question), frame, 400, 25.0, lines=True), 1600)
    return "\n".join(without_cards([line.strip() for line in said.split("\n") if line.strip()]))
