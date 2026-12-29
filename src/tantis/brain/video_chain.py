"""A video command with other commands before or after it: "skip to the final result and then turn up the volume again".

28 December, the owner: "Skip to the final result and unmute video failed. it didn't even ask the ask bot where the final result
was. asking for just to skip works like it should." Each command is read as if it had been said alone, and code does them one
after the other: the skip through the Ask panel as ever, the others with the player's keys. Only when every part is understood:
"skip to where he explains x and y" is one request.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .. import instant
from ..skips import Skip, skip_request
from . import video_asks as va
from .loosely import bare


@dataclass(frozen=True)
class Command:
    kind: str  # video | volume | louder (the volume up, which is the player's sound when that is muted)
    want: str  # as instant.py has it
    back: bool = False  # "again", "back up": the sound that was there before


@dataclass
class Chain:
    first: list[Command] = field(default_factory=list)
    skip: Skip | None = None  # by a time
    moment: str = ""  # or to a part of the video, for its Ask panel
    then: list[Command] = field(default_factory=list)


_WANTS = frozenset("pause resume mute unmute fullscreen fullscreen_off faster slower restart theater theater_off captions captions_on captions_off".split())
_JOIN = re.compile(r"\s*[,;.]?\s*\b(?:and\s+then|and\s+also|after\s+that|and|then)\b\s*,?\s*|\s*[,;]\s*|\.\s+", re.I)
_EXTRA = re.compile(r"\s*\b(?:again|also|too|as\s+well)\b", re.I)
_CLAUSE = re.compile(r"\b(?:where|when|which|who|while|until|after|before)\b", re.I)
_BOTH_DO = re.compile(r"\b(?:where|when|while|which|who)\b(?! (?:he|she|it|someone|somebody|the guy|the man|the woman)\b)", re.I)
_NOUN = re.compile(r"\W*(?:the\s+)?(?:(?:closed\s+)?captions?|subtitles?)\W*", re.I)  # "on captions and subtitles": no command
_NAMES_IT = re.compile(r"\b(?:video|volume|sound|audio|full\s?screen|unmute|captions|subtitles|theat(?:er|re))\b", re.I)


# The same commands in any words, for a part of a joined request: "crank it", "kill the sound", "pop the subs on". By themselves
# these would be too loose; beside a skip, with a video in front, they mean the player.
_SOUND = r"(?:the |its |that )?(?:sound|audio|volume|noise|loudness|speakers?|music)(?: level| levels)?"
_VID = r"(?: (?:the |this )?(?:video|clip|it|playback|movie|player))?"
_ON = r"(?:turn|switch|put|get|flip|pop|bring|kick|click|toggle|pull|set|throw|have|make|start|activate|enable|display|show|use|add|open)"
_UP = r"(?:turn|crank|bump|boost|raise|increase|hike|pump|jack|amp|push|bring|heighten|lift|put|make|blast|elevate|amplify|swell|scale|step|dial|move|up|kick|give|get|ramp|power|rev|max|pull|set|slide)"
_LOOSE: tuple[tuple[str, re.Pattern], ...] = tuple(
    (want, re.compile(rf"(?:{p})(?: (?:then|too|again|also|now|back|please|there|a bit|a little|a notch|some|more|all the way))*", re.I))
    for want, p in (
        ("unmute", rf"(?:un-?mute|un-?silence|unsuppress|unpause|restore|reactivate|re-?enable|recover|release|free|unlock|bring back|give me|let me hear|activate|enable|open|play|start|trigger|resume|return) (?:{_SOUND}|the mute|mute)"
         rf"|un-?mute(?:d)?{_VID}(?: {_SOUND})?|(?:make|get|have|set|put|keep){_VID} un-?muted?|{_ON} {_SOUND} (?:back )?on|{_ON} (?:back )?on {_SOUND}|{_ON} (?:off )?(?:the )?mute off|{_ON} off (?:the )?mute|(?:take|remove|lift|undo|cancel|end|kill|drop|disable|clear)(?: off)? (?:the |it off )?(?:mute|silence)|(?:take|bring|get){_VID} off (?:of )?mute|let me hear{_VID}|let the (?:sound|audio) (?:play|in|through)|(?:make sure |keep )?(?:it's|it is|its) (?:unmuted|not muted)|unmuted|allow {_SOUND}|un\w+ {_SOUND}|un\w+ (?:the )?(?:mute|player)|(?:break|release|lift) (?:the )?mute|sound (?:back )?on|audio (?:back )?on|volume (?:back )?on|with (?:the )?{_SOUND}(?: on)?"),
        ("louder", rf"{_UP}(?: up)? {_SOUND}(?: (?:up|louder|higher|loud))?|{_UP} (?:it|that) (?:up|louder|higher)|(?:crank|pump|blast|boost|jack) (?:it|that)|{_UP} up(?: {_SOUND}| it)|{_SOUND} (?:up|louder|higher)|louder(?: {_SOUND})?|(?:make|play|get|have){_VID} (?:louder|loud)|(?:go |get )?louder|loud(?:er)? (?:volume|sound|audio)|(?:more|higher) (?:volume|sound)|{_UP}(?: up)? (?:the )?level|let(?: me)? hear it|(?:turn|crank|pump) up"),
        ("mute", rf"(?:mute|silence|quiet|hush|shush){_VID}(?: {_SOUND})?|(?:kill|cut|drop|shut|turn|switch|stop|disable|lose|remove|block|shut off|turn off|cut off|switch off|shut off) (?:off )?(?:the |all )?(?:sound|audio|volume)(?: (?:off|out|completely))?|(?:make|get|have|set|put|keep){_VID} (?:muted|silent|quiet|on mute)|no (?:sound|audio)|(?:hit|press|tap|click) (?:the )?mute(?: button)?|(?:sound|audio|volume) off"),
        ("pause", rf"(?:pause|stop|freeze|halt|hold|break|suspend|park|cease){_VID}(?: (?:there|here|playing|right there|it there|from playing))?|(?:put|keep|make|set){_VID} (?:on )?(?:pause|hold|paused)|(?:stop|pause) (?:playing|watching|there)|stay paused|(?:hit|press|tap|click) (?:the )?(?:pause|stop)(?: button)?"),
        ("fullscreen", rf"(?:(?:go|make|get|toggle|press|tap|click|put|set|open|show|play|watch|view|turn|switch|have|take|expand|bring|hit|blow|do|pop|change|flip|enter|use|enable|activate|maximize|convert|move)(?: (?:the |this )?(?:video|clip|it|player|view|window|screen|display|mode))?(?: (?:to|in|into|on|the|up|up to|as|out to|a))* )?full[\s-]?screen(?: (?:mode|view|it|the video|display|button|on))?|(?:maximi[sz]e|expand|enlarge|fill|blow up|widen){_VID}(?: (?:the )?(?:screen|window|display|view|to fill the screen|up))?|make{_VID} (?:big|bigger|huge|large|larger|fill (?:the|my|up the) (?:whole |entire )?screen)|(?:let it )?(?:fill|take up|cover) (?:the |my )(?:whole |entire )?(?:screen|display)"),
        ("faster", rf"(?:play|run|make|go|get|have|watch|move|keep){_VID}(?: (?:play|go|run|move))?(?: a bit| much)? (?:faster|quicker|quick|fast|speedier|(?:in |at )?(?:a )?(?:high|higher|fast|faster) speed)|(?:speed|hasten|quicken|accelerate|amp|ramp|pick|rev|crank)(?: up)?{_VID}(?: (?:the )?(?:speed|pace|playback|rate|tempo|playback speed))?(?: up)?|(?:increase|raise|boost|bump up|turn up|up|crank up|kick up|crank|turn|bump|pump up) (?:the )?(?:speed|pace|playback|tempo|rate|playback speed|video speed|playback rate)(?: up)?|faster(?: playback)?|double time|fast play(?:back)?"),
        ("captions_on", rf"(?:{_ON}|give me|let me see|i want|apply|include|insert|pull up|bring up|turn up)(?: (?:on|up))? (?:the |some |closed |english )*(?:captions?|subtitles?|subs|cc|captioning)(?: (?:on|up|in|to on|active|visible|enabled))?|(?:captions?|subtitles?|subs|cc) (?:on|up|enabled)|with (?:the )?(?:captions?|subtitles?|subs|cc)(?: on)?"),
    )
)
_RATE = re.compile(r"\b(?:at|to|by|in|on|x|speed|time|rate)?\s?(\d(?:\.\d+)?|one (?:point|and a) (?:five|half|two five|seven five)|double|twice|half)(?:\s?(?:x|times))?\b", re.I)
_RATE_WORDS = set("play run make set watch go put get change adjust turn crank bump boost have switch speed up it the video clip playback at to by in on x times time a an as fast rate pace speeds of level this is with move keep hit start kick use be playing increase raise shift ramp dial faster speeding take do need".split())
_RATES = {"one point five": "1.5", "one and a half": "1.5", "one point two five": "1.25", "one point seven five": "1.75", "double": "2", "twice": "2", "half": "0.5"}


_ING = {f"{stem}{end}": verb for verb, stem in (("skip", "skipp"), ("jump", "jump"), ("go", "go"), ("move", "mov"), ("turn", "turn"), ("rewind", "rewind"), ("play", "play"), ("make", "mak"), ("mute", "mut"), ("unmute", "unmut"), ("pause", "paus"), ("crank", "crank"), ("put", "putt"), ("raise", "rais"), ("switch", "switch"), ("speed", "speed"), ("bring", "bring"), ("set", "sett")) for end in ("ing",)}  # fmt: skip


def loose_command(text: str) -> Command | None:
    said = re.sub(r"^(?:(?:and|then|also|to|now|wait|i want|i need|me|be sure to|make sure to|make sure|get to)\s+)+", "", bare(text))
    if not said or len(said) > 60:
        return None
    if (m := _RATE.search(said)) and said not in ("a half", "half", "double", "twice") and ("speed" in said or "x" in said or "times" in said or m[1] in ("double", "twice", "half") or "." in m[1] or "point" in m[1] or "and a" in m[1]):
        rest = re.findall(r"[a-z]+", said[: m.start()] + " " + said[m.end() :])
        rate = _RATES.get(m[1], m[1])
        if set(rest) <= _RATE_WORDS and re.fullmatch(r"\d(?:\.\d+)?", rate) and 0.25 <= float(rate) <= 3:
            return Command("video", f"speed {rate.rstrip('0').rstrip('.') if '.' in rate else rate}")
    for want, pattern in _LOOSE:
        if pattern.fullmatch(said):
            return Command("louder", "+10", bool(re.search(r"\b(?:again|back)\b", said))) if want == "louder" else Command("video", want)
    return None


# "Go to the end result", "bolt to the part where ...", "head straight to the test": with a video command beside it, a part of the video.
_GOES = r"(?:skip|jump|go|move|head|fast[\s-]?forward|forward|fly|zip|bolt|dash|leap|hop|cut|get|take me|bring me|bring (?:it|the video)|navigate|advance|scrub|slide|rush|race|speed|seek|hustle|dart|hasten|proceed|scoot|shoot|run|push|bypass|switch|scroll|pass|drop|turn|slip|warp|move it|jet|sprint|swing|pop|hurry|travel|shift|progress|continue|cruise|roll|breeze|blast|click|tap|flip|land|spring|play|start|begin|put (?:it|me)|get me|send me|carry (?:it|me)|direct me|launch|set (?:it|the video)|wind|burst|catapult|step|come|transition|return|rewind|back)"
_NO_GOING = r"(?!(?:listen|talk|send|write|explain|compare|add|apply|reply|respond|answer|change|convert|speak|connect|share|email|text|back|due|want|like|need|try|used|how|what|who|why|is|link|save|copy|say|tell|give)\b)[a-z]+"
_GO_TO = re.compile(
    rf"(?:{_GOES}(?: (?:it|me|the video|this|ahead|forward|on|over|right|straight|directly|along|quickly|down|through|past|all the way|up|back|immediately|everything|the clip|the intro|in the video))*(?: (?:to|for|until|till|into|onto|at|from|towards?))|skip|jump|seek|find|locate|show(?: me)?|to|get|pull up|bring up|reach|access|target|hit|see|open|view|display|reveal|watch|i want to see|let me see)"
    rf"(?: (?:the|that|this|her|his|their|a))? (?P<what>.+)|(?:{_NO_GOING}(?: (?:it|me|the video|straight|ahead|over|right|directly|quickly))* to|directly to|straight to)(?: (?:the|that|this|her|his|their|a))? (?P<there>.+)"
    r"|(?P<bare>(?:the )?(?:(?:final|last|end|very)\b.{0,24}|results?|reveal|ending|outcome|end))", re.I)  # fmt: skip
_A_PART = re.compile(
    r"\b(?:results?|outcomes?|end|ending|finale|final|finish(?:ed)?|conclusion|reveal|payoff|climax|part|parts|section|sections|bit|bits|segment|scene|portion|moment|spot|place|point|chapter|stage|phase|test|tests|testing|tested|trial|tasting|tastes?|try|demo|demonstration|verdict|review|battery|recipe|last|product|summary|transformation|unveiling|result's|talk|discussion|clip|shot|step|answer|completed?|taste test)\b"
    r"|^(?:where|when)\b", re.I)  # fmt: skip
_NO_PART = re.compile(
    r"\b(?:next|previous|another|other|new|different|first|second|third|last) (?:video|song|track|clip|episode|one|short|tab|page|ad)\b|\b(?:home|homepage|youtube|channel|google|netflix|spotify|settings|tab|website|browser|desktop|page|folder|app|window|email|inbox|ads?|commercials?|sponsor'?s? name|playlist|history|subscriptions?|comments?|description|search|full ?screen|volume|captions?|subtitles?)\b", re.I)  # fmt: skip


def _part_of_it(text: str) -> str:
    """ "go straight to the final result" as "skip to the final result", which the Ask panel's own rules read (video_asks.py)."""
    said = bare(text)
    said = re.sub(r"^(?:(?:and|then|also|to(?= \w+ to\b)|first)\s+)+", "", said)
    if (m := _GO_TO.fullmatch(said)) is None:
        return ""
    what = re.sub(r"^(?:very |actual )|(?:\s+(?:in|of|on) (?:the|this) (?:video|clip|movie|playback|film))$|\s+(?:then|first|now)$", "", next(filter(None, (m["what"], m["there"], m["bare"]))).strip()).strip()
    what = re.sub(r"^(?:the )|^(?:video|clip|movie)'?s (?=end|final|last|result)", "", what)
    if not what or len(what.split()) > 14 or _NO_PART.search(what) or not _A_PART.search(what):
        return ""
    if re.fullmatch(r"(?:very )?(?:(?:end|last) (?:results?|video|clip)|very end|end|ending|finish|finish line|last|very last bit|final|last|finale|final part|last part|final bit|final scene|final section|last bit|end part|last section|last scene)", what):
        what = "final result"  # the last second of a video shows nothing: what comes out at its end is meant
    asked = f"skip to {what}" if re.match(r"(?:where|when)\b", what) else f"skip to the {what}"
    return asked if _moment(asked) else ""


_COUNTS = {"one": 1, "a": 1, "two": 2, "three": 3, "five": 5, "ten": 10, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "sixty": 60, "ninety": 90, "half a": 0.5}
_BY_TIME = re.compile(
    rf"(?P<lead>(?:[a-z']+ ){{0,6}}?)(?P<n>\d{{1,3}}|{'|'.join(_COUNTS)})[\s-]?(?P<unit>s|secs?|seconds?|m|mins?|minutes?)?(?P<tail>(?: [a-z']+){{0,6}})", re.I)
_TIME_WORDS = set("skip jump go move head fast forward forwards fly zip hop get take me bring advance scrub slide seek proceed scoot shoot push shift rewind reverse wind back backward backwards ahead further along by the video clip it this in of on up to playback a from here for run leap bump nudge step mark over past progress drop pull turn hit send behind more another skipping going time playhead timeline bar speed play".split())


def _by_time(text: str) -> Skip | None:
    said = re.sub(r"^(?:(?:and|then|also|first|to)\s+)+", "", bare(text))
    if (m := _BY_TIME.fullmatch(said)) is None or not set((m["lead"] + m["tail"]).split()) <= _TIME_WORDS or not (m["lead"] + m["tail"]).strip():
        return None
    n, unit = float(_COUNTS.get(m["n"].lower(), 0) or m["n"]), (m["unit"] or "s").lower()
    if not m["unit"] and not re.search(r"\b(?:skip|jump|rewind|back|ahead|forward)\b", said):
        return None
    if re.search(r"\bto\b(?: the)?\s*$", m["lead"]) and "back" not in said.split() + ["back"] * ("rewind" in said):
        return None  # "go to 30 seconds" is a place, which skip_request reads
    seconds = round(n * (60 if unit.startswith("m") else 1))
    back = re.search(r"\b(?:back|backwards?|rewind|reverse|behind)\b", said) is not None
    return Skip(-seconds if back else seconds, True) if seconds else None


def command(text: str) -> Command | None:
    said = _EXTRA.sub("", text).strip(" .,!?")
    said = re.sub(r"\b(play|make|put)\s+it\s+(?=faster|slower)", r"\1 ", said, flags=re.I)
    said = re.sub(r"^(?:(?:and|then|also|please|can\s+you|could\s+you)\b[\s,]*)+", "", said, flags=re.I)
    if not said or len(said) > 80:
        return None
    back = bool(re.search(r"\b(?:again|back)\b", text, re.I))
    found = None
    for words in (said, re.sub(r"\bback\s+(?=up\b)|(?<=\bup)\s+back\b", "", said, flags=re.I), f"{said} the video"):
        found = instant.match(words, platform="macos", app="Safari")
        if found is not None and found.kind in ("video", "volume"):
            break
    if found is None:
        return None
    if found.kind == "volume":
        return Command("louder" if found.text.startswith("+") or found.text == "unmute" else "volume", found.text, back)
    if found.text in _WANTS or found.text.startswith("speed "):
        return Command("video", found.text, back)
    return None


def _moment(text: str) -> bool:
    found = va.video_ask(text)
    return found is not None and found.kind == "moment" and not (found.after or found.note or found.sends or found.named)


def read(text: str) -> Chain | None:
    """The commands of `text`, None unless there are two or more and each one is understood."""
    return _read(text) or _read_loosely(text)


def _read_loosely(text: str) -> Chain | None:
    """The same in any words. Each part has to be understood, one has to go somewhere, and the rest are the player's."""
    said = bare(re.sub(r"[,;.!?]+(?=\s|$)", " then ", text.replace("\u2019", "'")))
    said = re.sub(r"\b[a-z]+ing\b", lambda m: _ING.get(m[0], m[0]), said)
    if len(said) > 200:
        return None
    parts = [p.strip() for p in re.split(r"\b(?:and|then|after that|also|plus|while|with(?= (?:the )?(?:sound|audio|volume|captions?|subtitles?|subs)))\b|&", said) if p.strip() and p.strip() not in ("wait", "now", "quick", "first", "next")]
    if parts and loose_command(parts[-1]) is None and (m := re.fullmatch(r"(.+?) ((?:at|in) (?:\d(?:\.\d+)?\s?x?|double|twice|half|one (?:point|and a))\b.{0,20})", parts[-1])):
        parts[-1:] = [m[1], m[2]]  # "skip to the tasting at 1.5 speed"
    if not 2 <= len(parts) <= 4:
        return None
    chain = Chain()
    for part in parts:
        after = said[: said.rfind(part)].rstrip()
        if chain.moment and after.endswith(" and") and not after.endswith("then and") and (_NOUN.fullmatch(part) or _BOTH_DO.search(chain.moment) and not _NAMES_IT.search(part)):
            return None  # "the part where you can pause and mute"; "where he tests it and pause" is a command: he would "pauses"
        if (found := loose_command(part) or command(part)) is not None:
            (chain.then if chain.skip or chain.moment else chain.first).append(found)
        elif chain.skip or chain.moment:
            return None
        elif skip := skip_request(part) or _by_time(part):
            chain.skip = skip
        elif moment := part if _moment(part) else _part_of_it(part):
            chain.moment = moment
        else:
            return None
    return chain if (chain.skip or chain.moment) and (chain.first or chain.then) else None


def _read(text: str) -> Chain | None:
    said = " ".join(text.replace("\u2019", "'").split()).strip(" .,!?")
    if len(said) > 250:
        return None
    cuts = [(0, 0), *((m.start(), m.end()) for m in _JOIN.finditer(said)), (len(said), len(said))]
    if len(cuts) < 3:
        return None
    parts = [(cuts[i][1], cuts[i + 1][0]) for i in range(len(cuts) - 1)]
    found = [command(said[a:b]) for a, b in parts]
    head = 0
    while head < len(parts) and found[head]:
        head += 1
    tail = len(parts)
    while tail > head and found[tail - 1]:
        tail -= 1
    chain = Chain(first=found[:head], then=found[tail:])
    if head == len(parts):
        chain.first, chain.then = [], found
        return chain if len({(c.kind, c.want) for c in found}) > 1 else None  # "I can't hear it, turn it up" is one
    middle = said[parts[head][0] : parts[tail - 1][1]]
    if not chain.first and not chain.then:
        return None
    if skip := skip_request(middle):
        chain.skip = skip
        return chain
    if not _moment(middle):
        return None
    # "the part where he opens the box and plays it": joined by a bare "and" to a clause, only what names the video is a command.
    for i, at in ((head - 1, head) if head else (None, None), (tail, tail) if tail < len(parts) else (None, None)):
        if i is None:
            continue
        joint = said[cuts[at][0] : cuts[at][1]].strip().lower()
        words = said[parts[i][0] : parts[i][1]]
        if joint == "and" and (_NOUN.fullmatch(words) or _CLAUSE.search(middle) and not _NAMES_IT.search(words)):
            return None
    chain.moment = middle
    return chain
