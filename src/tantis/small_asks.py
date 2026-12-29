"""Many ways to ask for one key: chapters, the mini player and autoplay of YouTube, songs, the address bar, history, reader
view, printing, screenshots and the lock (28 December: 1,294 wordings by a local model; the first rules read a third of them).

The verb may be nearly any; the thing has to be named exactly and nothing may be left over, so "print two copies", "search my
history for ..." and "lock the note" are not these. Only looked at when no other rule knew the words.
"""

from __future__ import annotations

import re

from .wordings import casual, trimmed

_GO = r"(?:go|goes|skip|jump|move|advance|head|switch|navigate|proceed|step|slide|fast-?\s?forward|get|take\s+me|bring\s+me|send\s+me|push|hop|continue|on)"
_BACK = r"(?:go|skip|jump|move|get|take\s+(?:me|it)|bring\s+(?:me|it)|put\s+it|switch|rewind|return|step|head|hop|navigate|run\s+it)"
_THE = r"(?:(?:the|my|this|that)\s+)?"
_THIS = r"(?:the|this|that|my)"
_ON = r"(?:turn|switch|flip|put|toggle|set|get|keep)"
_BEGIN = r"(?:enable|activate|start|use|engage|trigger|run|open|enter|launch|begin|initiate|apply|do|hit|make|show(?:\s+me)?|bring\s+up|pull\s+up|give\s+me|go\s+(?:in)?to|go|toggle|switch\s+(?:in)?to|change\s+(?:in)?to|set\s+to|turn\s+on|switch\s+on|get\s+(?:in)?to)"
_END = r"(?:exit|leave|close|quit|stop|end|shut(?:\s+(?:off|down))?|kill|cancel|disable|deactivate|dismiss|remove|hide|drop|clear|ditch|discard|turn\s+off|switch\s+off|get\s+rid\s+of|(?:get|go|come)\s+out\s+of|stop\s+(?:showing|using))"

_CHAPTER = r"(?:video\s+)?(?:chapter|section|segment)"
_IN_VIDEO = r"(?:\s+(?:of|in|on)\s+(?:the|this|that|my)\s+(?:you\s?tube\s+)?(?:video|vid|clip))?"
_MINI = r"(?:you\s?tube(?:'s)?\s+)?mini[\s-]?player(?:\s+(?:mode|view|thing|window))?"
_VIDEO = r"(?:(?:the|this|that|my)\s+(?:you\s?tube\s+)?(?:video|vid|clip)|you\s?tube|this|it|that)"
_YT = r"(?:\s+(?:on|for|in)\s+you\s?tube)?"
_AUTO = r"(?:the\s+|that\s+)?(?:you\s?tube(?:'s)?\s+)?auto[\s-]?play(?:\s+(?:feature|setting|option|thing|switch|mode|function|button|toggle))?"
_SONG = r"(?:music\s+)?(?:song|track|tune)"
_TUNES = r"(?:music|song|track|tunes?|spotify(?:\s+(?:music|song|track))?|playback\s+(?:on|in)\s+spotify|apple\s+music)"
_IN_APP = r"(?:\s+(?:on|in)\s+(?:spotify|(?:apple\s+)?music))?"
_AGAIN = r"(?:\s+(?:again|over\s+again|once\s+more|one\s+more\s+time))?"
_BAR = r"(?:(?:address|url|location)\s+(?:bar|field|box)|omnibox)(?:\s+(?:of|in)\s+(?:the|my|this)\s+browser)?"
_CURSOR = r"(?:(?:the|my)\s+)?(?:(?:text\s+)?cursor|focus|caret)"
_HISTORY = r"(?:(?:browser|browsing|web|internet|search|safari|zen)(?:'s)?\s+)?history(?:\s+(?:page|tab|list|thing|window|menu))?(?:\s+(?:up|in\s+(?:the|my|this)\s+browser|(?:of|for)\s+(?:the|my|this)\s+browser))?"
_READER = r"(?:the\s+)?(?:safari(?:'s)?\s+)?read(?:er(?:'s)?|ing)\s+(?:view|mode)(?:\s+mode)?"
_PAGE = r"(?:(?:the|this|my|that)\s+)?(?:(?:current|open|active|whole|entire)\s+)?(?:web\s*)?(?:page|site|website|tab|article|webpage|view|document)"
_WHOLE = r"(?:(?:the|my|this)\s+)?(?:(?:whole|entire|full|complete)\s+)?(?:computer\s+|mac\s+)?(?:screen|display|desktop|monitor)"
_SHOT = r"(?:screen\s?(?:shot|grab|cap(?:ture)?|snap|pic(?:ture)?)|full[\s-]screen\s+(?:shot|grab|snap|pic(?:ture)?|capture|image))"
_TAKE = r"(?:take|grab|capture|snap|snag|get|make|do|create|shoot|give\s+me|hit\s+me\s+with)"
_PART = r"(?:(?:only|just)\s+)?(?:(?:a|an|the|this|that|one)\s+)(?:(?:tiny|specific|certain|small|little|selected|single|particular|custom|exact|chosen)\s+)*(?:area|part|section|portion|bit|piece|region|segment|slice|spot|selection|corner)(?:\s+(?:only|alone|right\s+here|here))?(?:\s+(?:of|on)\s+(?:the|my)\s+(?:screen|display|desktop))?(?:\s+(?:only|alone))?"
_COMPUTER = r"(?:(?:the|my|this|up\s+(?:the|my|this))\s+)?(?:screen|mac|computer|macbook|laptop|pc|device|display|workstation|machine|desktop|session|system)(?:\s+screen)?"

_SAID = {
    "chapter_next": rf"(?:{_GO}\s+(?:(?:ahead|forward|on|over|along|straight)\s+)*(?:to\s+)?|play\s+|start\s+)?(?:the\s+)?(?:next|following|upcoming)\s+{_CHAPTER}{_IN_VIDEO}|skip\s+(?:over\s+|past\s+)?(?:this|the|the\s+current)\s+{_CHAPTER}{_IN_VIDEO}|{_GO}\s+(?:ahead|forward)\s+(?:a|one)\s+{_CHAPTER}",
    "chapter_previous": rf"(?:rewind|back|backtrack|back\s+up)\s+(?:a|one)\s+{_CHAPTER}|(?:repeat|restart)\s+(?:the\s+)?(?:previous|last)\s+{_CHAPTER}|(?:{_BACK}\s+(?:(?:back|over)\s+)*(?:to\s+)?|play\s+|replay\s+|redo\s+|back\s+to\s+)?(?:the\s+)?(?:previous|last|prior|preceding|earlier)\s+{_CHAPTER}{_IN_VIDEO}{_AGAIN}|{_BACK}\s+back(?:wards?)?\s+(?:a|one)\s+{_CHAPTER}|(?:go|skip|jump|move)\s+back\s+(?:a|one)\s+{_CHAPTER}|(?:{_BACK}\s+(?:back\s+)?(?:to\s+)?|play\s+)the\s+{_CHAPTER}\s+(?:before(?:\s+(?:this(?:\s+one)?|that))?|(?:that\s+)?(?:we|i)\s+just\s+(?:had|saw|watched))",
    "miniplayer_off": rf"{_END}\s+{_THE}{_MINI}|(?:make|have)\s+{_THE}{_MINI}\s+(?:go\s+away|disappear|close|stop)|(?:get|take|turn|switch|shut)\s+{_THE}{_MINI}\s+(?:off(?:\s+(?:of\s+)?(?:my|the)\s+screen)?|away|out\s+of\s+(?:my|the)\s+way)|(?:get|take|bring)\s+{_VIDEO}\s+out\s+of\s+{_THE}{_MINI}|(?:go\s+|switch\s+)?back\s+(?:to\s+(?:the\s+)?(?:normal|regular|full|big)\s+(?:player|video|view)\s+)?from\s+{_THE}{_MINI}|no\s+(?:more\s+)?{_MINI}",
    "miniplayer": rf"(?:{_BEGIN}|minimi[sz]e\s+to)\s+(?:the\s+|a\s+)?{_MINI}(?:\s+(?:for|on|with)\s+{_VIDEO})?|(?:put|pop|throw|move|shift|slide|transfer|push|bump|float|launch|make|send|play|open|switch|turn|change|shrink|minimi[sz]e|get|set|stick|drop|watch|show|pull|toss|place|have|view|keep)\s+{_VIDEO}\s+(?:(?:go|play|be|open)\s+)?(?:down\s+)?(?:(?:in|into|to|on|as|with)\s+)?(?:the\s+|a\s+|that\s+)?{_MINI}|{_ON}\s+(?:the\s+)?{_MINI}\s+on|(?:the\s+)?{_MINI}(?:\s+on)?",
    "autoplay_off": rf"{_END}\s+{_AUTO}{_YT}|{_ON}\s+{_AUTO}\s+off{_YT}|{_AUTO}\s+off{_YT}|no\s+(?:more\s+)?{_AUTO}{_YT}|(?:make\s+sure|ensure)\s+(?:that\s+)?{_AUTO}\s+is\s+(?:turned\s+|switched\s+)?off{_YT}"
    r"|(?:stop|keep|prevent)\s+you\s?tube\s+from\s+(?:auto[\s-]?play(?:ing)?|automatically\s+playing)(?:\s+(?:the\s+)?(?:next\s+)?(?:videos?|one))?|(?:make\s+(?:it\s+so\s+)?|tell\s+)?you\s?tube\s+(?:to\s+)?(?:doesn't|does\s+not|not|don't)\s+(?:auto[\s-]?play|play\s+the\s+next\s+video\s+automatically)",
    "autoplay_on": rf"(?:{_BEGIN}|switch\s+on|turn\s+on)\s+{_AUTO}{_YT}|{_ON}\s+{_AUTO}\s+(?:back\s+)?on{_YT}|{_AUTO}\s+on{_YT}|(?:make\s+sure|ensure)\s+(?:that\s+)?{_AUTO}\s+is\s+(?:turned\s+|switched\s+)?(?:on|enabled|active){_YT}|(?:i\s+(?:want|need)\s+)?{_AUTO}\s+(?:turned\s+on|enabled|activated){_YT}"
    rf"|(?:set|put|get|make|have|let)\s+you\s?tube\s+(?:to\s+|on\s+)?auto[\s-]?play(?:\s+(?:the\s+)?next\s+videos?)?|get\s+{_AUTO}\s+(?:working|going|running){_YT}",
    "next track": rf"(?:{_GO}\s+(?:(?:ahead|forward|on|onto|over|along|straight|through)\s+)*(?:to\s+)?|play\s+|start\s+|put\s+on\s+|give\s+me\s+|hit\s+)?(?:the\s+)?(?:next|following)\s+(?:{_SONG}|music){_IN_APP}(?:\s+on)?|(?:skip|bypass|pass)\s+(?:over\s+|past\s+)?(?:(?:this|the|that)\s+)?(?:current\s+)?(?:{_SONG}|music){_IN_APP}",
    "previous track": rf"(?:{_BACK}\s+(?:(?:back|over)\s+)*(?:to\s+)?|(?:re)?play\s+|hear\s+|back\s+to\s+|hit\s+|start\s+)?(?:the\s+|that\s+)?(?:previous|last|prior|preceding)\s+{_SONG}{_IN_APP}{_AGAIN}|{_BACK}\s+back\s+(?:a|one)\s+{_SONG}{_IN_APP}|(?:go|skip|jump|move)\s+back\s+(?:a|one)\s+{_SONG}{_IN_APP}|put\s+(?:the|that)\s+(?:previous|last)\s+{_SONG}\s+(?:back\s+)?on{_AGAIN}"
    rf"|(?:(?:{_BACK}\s+(?:back\s+)?(?:to\s+)?)|(?:re)?play\s+)(?:the\s+{_SONG}\s+(?:before\s+(?:this(?:\s+(?:one|{_SONG}))?|that)|(?:that\s+)?just\s+(?:finished|ended|played)|(?:that\s+)?i\s+just\s+heard)|the\s+one\s+before\s+this\s+{_SONG})",
    "pause": rf"(?:pause|stop|halt|freeze|hold(?:\s+up)?)\s+{_THE}{_TUNES}|(?:cut|kill|quiet)\s+{_THE}(?:music|song|track|tunes?)|(?:hit|press|click|tap)\s+(?:the\s+)?pause\s+(?:button\s+)?(?:on|for|in)\s+{_THE}{_TUNES}|(?:put\s+)?{_THE}{_TUNES}\s+on\s+pause|stop\s+playing\s+{_THE}{_TUNES}|(?:turn|shut|switch)\s+(?:off\s+{_THE}(?:music|spotify\s+music)|{_THE}music\s+off)",
    "play": rf"(?:resume|un-?\s?pause|continue)\s+(?:playing\s+)?{_THE}{_TUNES}|(?:hit|press|click|tap)\s+(?:the\s+)?play\s+(?:button\s+)?(?:on|for|in)\s+{_THE}{_TUNES}|(?:get|put|turn|switch|bring)\s+{_THE}{_TUNES}\s+(?:back\s+(?:on|up)|(?:back\s+)?(?:going|playing|running)(?:\s+again)?|on\s+play)|(?:start|play)\s+(?:(?:the|my)\s+)?(?:music|tunes)\s+(?:(?:playing|up|back\s+up)\s+)?again|keep\s+(?:playing\s+{_THE}(?:music|song|track)|{_THE}(?:music|song|track)\s+(?:playing|going))",
    "address_bar": rf"(?:go|jump|move|get|skip|hop)\s+(?:up\s+)?(?:in)?to\s+{_THE}{_BAR}|(?:focus(?:\s+(?:on|in))?|select|highlight|activate|hit|click(?:\s+(?:on|in|into))?|tap|enter)\s+{_THE}{_BAR}|(?:put|place|move|set|get|send|pop|drop|toss|aim|land|shoot|throw|stick|bring|jump|position|shift|slide|take|point|plop|snap)\s+{_CURSOR}\s+(?:back\s+|up\s+|over\s+|right\s+)*(?:(?:in|into|to|on|onto|at|inside)\s+)?{_THE}{_BAR}|put\s+me\s+in\s+{_THE}{_BAR}",
    "history": rf"(?:open(?:\s+up)?|show(?:\s+me)?|view|see|pull\s+up|bring\s+up|go\s+(?:in)?to|check(?:\s+out)?|look\s+at|access|display|launch|get(?:\s+me)?|find|list|visit|retrieve|fetch|reveal|load|take\s+me\s+to|i\s+want|give\s+me|let\s+me\s+see|scroll\s+through|browse)\s+{_THE}{_HISTORY}|pull\s+(?:the|my)\s+(?:(?:browser|browsing|web)\s+)?history\s+up"
    r"|(?:open|show(?:\s+me)?|see)\s+(?:the\s+|a\s+)?(?:list\s+of\s+)?(?:the\s+)?(?:sites|websites|pages)\s+(?:that\s+)?i(?:'ve|\s+have)?\s+(?:visited|been\s+(?:on|to))",
    "reader": rf"(?:{_BEGIN}|{_END})\s+{_READER}(?:\s+(?:on|for)\s+{_PAGE})?|{_ON}\s+{_READER}\s+(?:on|off)|(?:put|flip|switch|turn|change|get|make|set|open|show(?:\s+me)?|view|display|convert|see|read|have|move|throw|pop|bring)\s+(?:{_PAGE}|this|it|that)\s+(?:(?:look\s+like|in|into|to|with|as|on|using)\s+)?{_READER}|{_READER}(?:\s+(?:on|off))?",
    "print": rf"print\s+(?:out\s+)?(?:{_PAGE}|this)(?:\s+out)?|print\s+(?:the|this)\s+(?:current\s+)?screen|print\s+what(?:'s|\s+is|\s+i'm|\s+i\s+am)\s+(?:on\s+(?:my|the)\s+screen|seeing|looking\s+at|viewing)|(?:send|output)\s+{_PAGE}\s+to\s+(?:be\s+)?(?:(?:the|my)\s+)?print(?:er|ed)?|(?:execute|run|open|show|bring\s+up)\s+(?:the\s+)?print\s+(?:command|dialog|window|menu)|(?:get|make)\s+(?:me\s+)?a\s+(?:print(?:out)?|hard\s+copy)\s+of\s+{_PAGE}|(?:hit|press|click)\s+print\s+(?:on|for)\s+(?:{_PAGE}|this)",
    "screenshot_area": rf"(?:screen\s?shot|snip|clip|crop|capture|snap|snag|grab)\s+{_PART}|{_TAKE}\s+(?=.*\b(?:only|just|screen|display|desktop)\b){_PART}|{_TAKE}\s+(?:me\s+)?(?:an?\s+)?(?:quick\s+)?(?:(?:partial|cropped|custom|region|area|selective)\s+)?(?:{_SHOT}|snip(?:pet)?|snap(?:shot)?|clip|pic(?:ture)?|crop|capture|shot|image)\s+(?:of\s+)?{_PART}|{_TAKE}\s+(?:an?\s+)?(?:partial|cropped|selective|custom|region|area|selection)\s+(?:{_SHOT}|shot|capture)|(?:select|pick|choose)\s+(?:an?|the)\s+(?:area|region|part|section)(?:\s+of\s+(?:the|my)\s+screen)?\s+(?:to\s+(?:capture|screen\s?shot|snip)|for\s+a\s+screen\s?shot)|(?:let\s+me\s+)?(?:screen\s?shot|snip|capture)\s+(?:only\s+|just\s+)?(?:a\s+)?(?:selected\s+)?(?:region|area|selection)",
    "screenshot": rf"{_TAKE}\s+(?:(?:a|an|the|another|me\s+a)\s+)?(?:(?:quick|new|full|whole|complete|fast)\s+)*{_SHOT}(?:\s+of\s+(?:{_WHOLE}|everything(?:\s+on\s+(?:the|my)\s+screen)?|(?:the|this)\s+whole\s+(?:thing|view)|(?:this|it)(?:\s+all)?))?|(?:capture|snap(?:\s?shot)?|screen\s?shot|grab|screen\s?grab)\s+(?:{_WHOLE}|everything(?:\s+(?:on|that\s+is\s+on)\s+(?:(?:the|my)\s+)?screen)?|the\s+whole\s+view)|(?:take|snap|grab|get|snag)\s+(?:a|an)\s+(?:quick\s+|full\s+)?(?:pic(?:ture)?|photo|snap(?:shot)?|image|capture)\s+of\s+{_WHOLE}|screen\s?shot(?:\s+(?:this|it|now))?",
    "lock": rf"lock\s+{_COMPUTER}|lock\s+(?:it|this)\s+(?:down|up)|(?:computer|mac|screen|pc)\s+lock|(?:put|turn|activate|enable|trigger|show|go\s+to|bring\s+up|switch\s+to)\s+(?:on\s+)?(?:the\s+|my\s+)?lock\s+screen|secure\s+(?:the|my|this)\s+(?:screen|mac|computer|laptop|workstation|pc)|lock\s+me\s+out",
}  # fmt: skip
_RULES = {name: re.compile(rf"(?:{said})", re.I) for name, said in _SAID.items()}
MUSIC = frozenset({"next track", "previous track", "pause", "play"})
# Questions and wishes for later are not these: "how do I take a screenshot", "when should I lock my computer".
_ASKS = re.compile(r"^\W*(?:how|why|what|when|where|who|which|should|is|are|am|do(?:es)?\s+(?:i|it|you)|did|can\s+i|if|don't|do\s+not|never|remind)\b", re.I)


def kind(text: str) -> str:
    """Which of _SAID the whole request is, or ""."""
    if not 3 < len(text) <= 160 or _ASKS.match(text):
        return ""
    plain = trimmed(casual(text))
    for said in dict.fromkeys((trimmed(text), plain, trimmed(plain))):
        said = " ".join(said.strip(" .,!?").split())
        for name, rx in _RULES.items():
            if rx.fullmatch(said):
                return name
    return ""
