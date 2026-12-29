"""What a push-to-talk recording asks for, before anything is planned.

  heard_speech(pcm, rate)   False for silence: nothing is transcribed (or sent
                            to a cloud speech service) for a recording without
                            a single loud enough moment
  clean_transcript(text)    drops the non-speech tags speech-to-text writes for
                            noise ("[BLANK_AUDIO]", "(coughing)", "[gunshot]", "♪"),
                            and writes Tantis where the name was misheard
  is_stop(text)             True when the whole utterance is a stop word
                            ("stop", "arrête", "توقف" ...): the session stops
                            the running task instead of starting a new one

Stop words are whole utterances only, so "stop the timer" stays a task.
"""

from __future__ import annotations

import re
import unicodedata

from ..own_name import OWN_NAME
from .vad import rms_dbfs

# Quieter than this in every 30 ms window: digital or near silence. Far below
# speech from any microphone (about -40 to -15 dBFS), so a quiet speaker
# still gets through; a noisy room does too and is left to the transcript check.
SILENCE_DBFS = -55.0
_WINDOW_S = 0.03


def heard_speech(pcm: bytes, rate: int) -> bool:
    step = max(2, int(rate * _WINDOW_S) * 2)
    return any(rms_dbfs(pcm[i : i + step]) > SILENCE_DBFS for i in range(0, len(pcm), step))


# [BLANK_AUDIO], [ Silence ], (coughs), (music), *laughs*, ♪ ... ♪
_TAGS = re.compile(r"\[[^\]]*\]|\([^)]*\)|\*[^*]*\*|[♪♫]+")


# Speech-to-text does not know the app's name. Parakeet writes it as Tentis, Tontis,
# "Tantus", "Tauntis", "Tempest" and the like (16 voices, 27 December 2026).
# "Tentis" can only be the app. "Tempest", "chances" and "tent is" are words too,
# so they count only where a name belongs: after "hey", before a comma and a
# request, or as the app to quit. "Titus" and "Tanis" are people.
_ONLY_IT = re.compile(r"\b(?:t(?:a|e|o|au|u)nt(?:is|us|iss|ice|ish)|chantis|chantus)\b", re.I)
_SOUNDS_LIKE = (
    r"(?:tantis|tantes|tentes|tempest|tempus|tempish|tadis|dandis|pantish|panthers|taunters|chan(?:ch|c|g)es"
    r"|(?:tent|ten|10|tan|tad|tant|taunt) is)"
)
_HEY = r"(?:hey|ok|okay)[\s,]+"
_BEFORE = r"(?:(?:please|can you|could you)[\s,]+)*"
_REQUEST = (
    r"(?:can you|could you|would you|will you|please|open|quit|close|type|click|press|scroll|go to|find|search|show|tell"
    r"|write|make|turn|set|play|send|start|stop|cancel|help|look up|message|text|read|copy|what|what's|how|why|who|where)\b"
)
_WHERE_A_NAME_BELONGS = re.compile(
    rf"^({_HEY}){_SOUNDS_LIKE}\b(?=\s*(?:[,.!?:]|$)|\s+{_REQUEST})"
    rf"|^(){_SOUNDS_LIKE}(?=\s*[,.:!]\s*(?:{_BEFORE}){_REQUEST})"
    rf"|^((?:can you |could you |please )?(?:quit|quid|quick|restart)\s+){_SOUNDS_LIKE}"
    r"(?=\s*(?:[.!?,]|$)|\s+(?:app|please)\b)",
    re.I,
)


# Short commands as Parakeet wrote them on the owner's Mac (17 to 19 December
# 2026). Only when they are all that was said: in a longer sentence these are words.
_OPENING = (
    r"^(\W*(?:(?:can you|could you|please|okay|ok)[\s,]+)*(?:open|quit|close|go to|pull up|switch to)\s+(?:up\s+)?)"
)
_MISHEARD = [
    (re.compile(_OPENING + r"(?:you too|you two|you tube)(?=\W*$)", re.I), r"\1YouTube"),
    (
        re.compile(
            _OPENING + r"(?:our eye|all right|alright|oh ryan|o'ryan|our ion|or ion|orien|a ryan)(?=\W*$)", re.I
        ),
        r"\1Orion",
    ),
    (re.compile(_OPENING + r"(?:recast|ray cast|re-cast)(?=\W*$)", re.I), r"\1Raycast"),
    (re.compile(r"^\W*(?:cold|scrolled|school|stroll|scold|skull|scroll) (down|up)(?=\W*$)", re.I), r"Scroll \1"),
    (re.compile(r"^\W*(?:he|she|it) skips (?:to |the )(?=.*\b(?:minutes?|seconds?|hours?)\W*$)", re.I), "Skip to "),
]


def _hear_command(text: str) -> str:
    for heard, meant in _MISHEARD:
        text, n = heard.subn(meant, text)
        if n:
            break
    return text


def _hear_name(text: str) -> str:
    text = re.sub(r"^\W*quit+[ae]nt[ei]s(?=\W*$)", "Quit Tantis", text, flags=re.I)
    text = _ONLY_IT.sub("Tantis", text)
    return _WHERE_A_NAME_BELONGS.sub(lambda m: next((g for g in m.groups() if g), "") + "Tantis", text)


# Said twice while looking for the words: "Pull up the pull up the correct
# video", "And and open it" (19 December). Not words that are meant twice.
_TWICE = re.compile(r"\b((?:[\w']+\s+){1,4}[\w']+)(?:[\s,.]+)\1\b", re.I)
_WORD_TWICE = re.compile(r"\b(and|the|to|a|an|of|in|on|can|could|you|i|it|is|my|then|for|with)(?:[\s,]+\1)+\b", re.I)
_COUNTS = re.compile(r"\d|[+*/=]|\b(?:plus|minus|times|divided|percent|zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|twenty|thirty|forty|fifty|hundred|thousand)\b", re.I)
_AS_IS = re.compile(r"\b(?:type|write|spell|exactly|say|word for word)\b|[\"“”]", re.I)
# Names that speech-to-text hears as other letters.
_HEARD_AS = [
    (re.compile(r"\b(?<!a )(?<!the )([Ll])ook-?up(?= \w)"), r"\1ook up"),
    (re.compile(r"\b(?:I\.?M\.?[TD]\.?[BPV]|I\.?M\.?B\.?D|I M D B|I'?m D ?B)\b(?!\w)"), "IMDb"),
]


# "ECE 2K2" is ECE 20002 at Stanford, where every course number has five digits.
_COURSE = re.compile(r"\b([A-Z]{2,4})[ -]?([1-6])\s?[Kk]\s?(\d{1,3})\b")


def heard_once(text: str) -> str:
    """Without the words that were said twice by accident. Dictated text stays."""
    if _AS_IS.search(text):
        return text

    def one(m: re.Match) -> str:
        words = m[1].lower().split()
        if _COUNTS.search(m[1]) or m[1].istitle() and m.start():
            return m[0]  # "2 plus 2 plus 2", "a flight to New York, New York"
        return m[1] if len(set(words)) > 1 else m[0]  # "ha ha ha ha", "bye bye bye bye"

    return _WORD_TWICE.sub(lambda m: m[1], _TWICE.sub(one, text))


def _hear_names(text: str) -> str:
    if _AS_IS.search(text):
        return text
    text = _COURSE.sub(lambda m: f"{m[1]} {m[2]}{m[3].zfill(4)}", text)
    for heard, meant in _HEARD_AS:
        text = heard.sub(meant, text)
    return text


def clean_transcript(text: str) -> str:
    """The spoken words only; "" when the transcript holds nothing but noise tags."""
    words = _TAGS.sub(" ", text or "")
    if not any(unicodedata.category(ch)[0] in "LN" for ch in words):
        return ""
    return _hear_command(_hear_names(heard_once(_hear_name(" ".join(words.split())))))


def _norm(text: str) -> str:
    """Lower case, no punctuation except ' and -, no combining marks (Arabic
    short vowels, decomposed accents), single spaces."""
    s = unicodedata.normalize("NFD", text.replace("’", "'").lower())
    s = "".join(
        " " if unicodedata.category(ch)[0] == "P" and ch not in "'-" else ch
        for ch in s
        if unicodedata.category(ch) != "Mn"
    )
    return " ".join(s.split()).strip(" '-")


_STOP_WORDS = {
    # English
    "stop",
    "stop it",
    "stop now",
    "stop that",
    "stop stop",
    "cancel",
    "cancel that",
    "cancel it",
    "abort",
    "halt",
    "never mind",
    "nevermind",
    "freeze",
    # French
    "arrête",
    "arrete",
    "arrêtez",
    "arretez",
    "arrête-toi",
    "arrête toi",
    "arrête ça",
    "stoppe",
    "annule",
    "annuler",
    # Spanish, Portuguese
    "para",
    "pare",
    "detente",
    "alto",
    "cancela",
    "basta",
    "parar",
    # German
    "stopp",
    "abbrechen",
    "aufhören",
    "hör auf",
    # Arabic (with and without the article and hamza forms)
    "توقف",
    "وقف",
    "قف",
    "أوقف",
    "اوقف",
    "كفى",
    "إلغاء",
    "الغاء",
    "ألغ",
    "الغ",
    # Hindi, Chinese, Japanese, Korean, Russian
    "रुको",
    "बंद करो",
    "रुक जाओ",
    "停",
    "停止",
    "停下",
    "别动",
    "取消",
    "止めて",
    "やめて",
    "ストップ",
    "止まれ",
    "멈춰",
    "그만",
    "정지",
    "стоп",
    "остановись",
    "хватит",
    "отмена",
}
_STOP_WORDS = {_norm(w) for w in _STOP_WORDS}
_POLITE = rf"hey|ok|okay|please|{OWN_NAME}|s'il te plait|por favor|bitte|من فضلك"
_LEAD = re.compile(rf"^(?:(?:{_POLITE})\s+)+")
_TRAIL = re.compile(rf"(?:\s+(?:{_POLITE}))+$")


# "Hold on", "stop the task", "no, stop", said alone. 23 December: said while a question was on screen, they went to
# the model as a new request. The same for push to talk, typed words and Live.
_HALT = re.compile(
    rf"(?:(?:um+|uh+|no|nope|oh|can you|could you|just|{_POLITE})\s+)*"
    r"(?:(?:stop|cancel|abort)(?:\s+(?:it|that|this|everything|(?:the|this|that|my) (?:task|request)"
    r"|(?:what you(?:'re| are) )?doing(?: (?:that|this|it))?|working|typing|scrolling|clicking))?"
    r"|(?:wait|hold on|hang on)(?:\s+(?:a|one) (?:second|sec|minute|moment))?"
    r"|(?:that's |that is )?enough|forget (?:about )?(?:it|that)|don't do (?:that|this|it)|don't)"
    r"(?:\s+(?:please|now|right now|stop|wait))*"
)


# 23 December: "Don't do the quiz", said with nothing running, went to the model, which clicked Submit. Said alone it
# asks for nothing; with "but", "just" or a second part it does.
_FORBIDS = re.compile(
    r"\W*(?:(?:please|no|nope|actually|hey|ok|okay|wait|um+|uh+|oh|and|so|just|tantis)\W+)*"
    r"(?:(?:don['\u2019]?t|do not|never)(?:\s+(?:you\s+)?(?:ever|even|actually|try to|start to|go and))?|let['\u2019]?s not|(?:you\s+)?(?:don['\u2019]?t|do not)\s+(?:need|have)\s+to|(?:there['\u2019]?s\s+)?no need to"
    r"|i\s+(?:don['\u2019]?t|do not)\s+want\s+(?:you\s+)?to)\s+"
    r"(?:do|solve|answer|start|take|finish|complete|submit|send|hand|turn\s+in|click|press|touch|open|close|quit|delete|remove|move|rename|copy|buy|order|pay|type|write|post|reply|scroll|change|fill|select|pick|choose)\b"
    r"(?P<rest>[^,;:.!?]*)[\s.!?]*(?:(?:please|thanks|thank you|ok|okay|yet|now)[\s.!?]*)*", re.I,
)  # fmt: skip
_BUT_DOES = re.compile(r"\b(?:but|just|only|instead|except|then|until|till|unless|before|after|when|while|if|without|rather|other than|and|so)\b", re.I)


def only_forbids(text: str) -> bool:
    """ "Don't do the quiz", "please don't submit it": something not to do, and nothing to do."""
    m = _FORBIDS.fullmatch(text.strip())
    return m is not None and _BUT_DOES.search(m["rest"]) is None


def is_stop(text: str) -> bool:
    s = _norm(clean_transcript(text))
    halts = _HALT.fullmatch(s) is not None and not re.search(r"\bdon't (?:please )?(?:stop|wait)\b", s)  # "don't stop" says go on
    s = _TRAIL.sub("", _LEAD.sub("", s)).strip()
    if halts or s in _STOP_WORDS:
        return True
    # "stop, stop" / "arrête arrête"
    parts = s.split()
    return len(parts) in (2, 3) and len(set(parts)) == 1 and parts[0] in _STOP_WORDS
