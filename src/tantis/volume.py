"""The Mac's volume: "volume 7", "volume 70%", "volume half", "volume up a bit".

The owner, 22 December 2026: volume 10, volume 100% and volume full are all the
loudest. So a number up to 10 is a step of ten, and a larger one, or one with
"percent", is a percentage. No model and no picture of the screen is needed:
macOS sets it when asked (about 0.2 s).
"""

from __future__ import annotations

import re
import subprocess

STEP, SMALL_STEP, BIG_STEP = 10, 5, 25  # "volume up", "up a bit", "up a lot"

_LEVELS = {
    100: "full|max|maximum|maxed(?: out)?|highest|loudest|top|all the way(?: up)?|as (?:loud|high) as (?:possible|it goes)|full blast|whole",
    90: "(?:almost|nearly|near) (?:full|max|maximum)|very (?:loud|high)|really (?:loud|high)",
    75: "high|loud|big|large|strong|three[- ]quarters?|medium[- ]high",
    50: "half|half ?way|a half|in[- ]?between|between|middle|mid|medium|normal|moderate|average|regular|okay|ok",
    33: "a third|one third|medium[- ]low",
    25: "small|low|quiet|soft|little|light|a quarter|one quarter|quarter",
    10: "tiny|very (?:small|low|quiet|soft|little)|really (?:small|low|quiet|soft)|min|minimum|lowest|quietest|smallest|barely|whisper|background",
    0: "nothing|none|all the way down",
}  # fmt: skip
_LEVEL = {k: re.compile(v) for k, v in _LEVELS.items()}
_MUTE = re.compile(r"mute|muted|off|silent|silence")
_UNMUTE = re.compile(r"unmute|unmuted|on|back on")

_ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
_VALUE = {w: i for i, w in enumerate(_ONES)} | {w: 20 + 10 * i for i, w in enumerate(_TENS)}
_VALUE |= {"oh": 0, "hundred": 100, "a hundred": 100, "one hundred": 100}
_VALUE |= {f"{t} {o}": _VALUE[t] + i for t in _TENS for i, o in enumerate(_ONES[1:10], 1)}
_HEARD = {"to": 2, "too": 2, "for": 4, "fore": 4, "ate": 8, "won": 1}  # "volume two", as speech may write it
_PERCENT = re.compile(r"\s*(?:%|per ?cent)$")

_WHAT = r"(?:(?:the|my|this|system|computer|computer's|mac|mac's|macbook|speaker|sound|audio) )*(?:volume|sound|audio)(?: level)?"
_PUT = r"(?:set|put|change|make|adjust|bring|take|get|turn|crank|move)"
_SET = re.compile(rf"(?:{_PUT} )?(?P<what>{_WHAT})(?P<rest> .+)")
_LEVEL_FIRST = re.compile(rf"(?:{_PUT} )?(?P<rest>.+?) volume")  # "full volume", "50% volume"
_TO = re.compile(r"(?:(?:all the way )?(?:up |down |back )?to|at|on|is|be|level|about|around) (?:about |around |level |the )?")

_UP, _DOWN = "up|higher|louder", "down|lower|quieter|softer"
_FAR = r"(?P<small>a (?:little|bit|little bit|tiny bit|tad|touch|hair|notch|smidge)|slightly|some)|(?P<big>a lot|way|much|a bunch)"
_BY = r"(?:by )?(?P<by>.+)"
_MOVE = re.compile(rf"(?:(?:{_FAR}) )?(?:(?P<up>{_UP})|{_DOWN})(?: more)?(?: (?:{_FAR.replace('?P<small>', '?P<small2>').replace('?P<big>', '?P<big2>')}|{_BY}))?")
_VERB_FIRST = [
    # "turn up the volume a bit", "raise the volume by 20", "turn it down"
    (re.compile(rf"(?:turn|crank|bring|put) (?P<way>up|down) (?:{_WHAT}|it)(?P<rest> .+)?"), None),
    (re.compile(r"(?:turn|crank|make) (?:it|this|that) (?P<way>up|down|louder|quieter|softer)(?P<rest> .+)?"), None),
    # "Bring that up", "put it down": a page, a file, anything. With a number it is the sound.
    (re.compile(r"(?:bring|put) (?:it|this|that) (?P<way>up|down|louder|quieter|softer)(?P<rest> (?=.*(?:\d|percent|half)).+)"), None),
    (re.compile(rf"(?:raise|increase|boost) {_WHAT}(?P<rest> .+)?"), "up"),
    (re.compile(rf"(?:lower|decrease|reduce|drop) {_WHAT}(?P<rest> .+)?"), "down"),
]  # fmt: skip
_MUTES = re.compile(rf"(?P<un>un)?mute (?:{_WHAT}|(?:the |my |this )?(?:computer|mac|macbook|speakers?))")
_TURNS_OFF = re.compile(rf"(?:turn|switch) (?:(?P<a>on|off) {_WHAT}|{_WHAT} (?P<b>on|off))")


class VolumeError(RuntimeError):
    """It could not be set; the message is for the user."""


def _number(words: str) -> float | None:
    return float(words) if re.fullmatch(r"\d{1,4}(?:\.\d+)?", words) else _VALUE.get(words.replace("-", " "))


def level(words: str) -> int | None:
    """ "7", "70%", "seventy percent", "half" -> 70, 70, 70, 50. More than all of it counts as unread."""
    words = re.sub(r"^(?:the|a|its) (?=max|min|full|high|low|loud|quiet|small|half|medium)", "", words.strip())
    if m := re.fullmatch(r"between (.+?) and (.+)", words):
        a, b = level(m[1]), level(m[2])
        return None if a is None or b is None else round((a + b) / 2)
    if m := re.fullmatch(r"(.+?)(?: out of |/)(?:10|ten|100|a hundred|one hundred)", words):
        n = _number(m[1])
        of = 100 if words.endswith(("100", "hundred")) else 10
        return round(n * 100 / of) if n is not None and n <= of else None
    percent = _PERCENT.search(words)
    n = _number(words[: percent.start()] if percent else words)
    if n is not None:
        n = n if percent or n > 10 else n * 10
        return round(n) if n <= 100 else None
    if percent:
        return None
    return next((k for k, rx in _LEVEL.items() if rx.fullmatch(words)), None)


def _moved(words: str) -> str | None:
    """ "up", "down a lot", "up by 20" -> "+10", "-25", "+20"."""
    m = _MOVE.fullmatch(words)
    if m is None:
        return None
    by = BIG_STEP if m["big"] or m["big2"] else SMALL_STEP if m["small"] or m["small2"] else STEP
    if m["by"]:
        percent = _PERCENT.search(m["by"])
        n = _number(m["by"][: percent.start()] if percent else m["by"])
        if n is None or not 0 < n <= 100:
            return None
        by = round(n * 10 if n < 5 and not percent else n)  # "by 2": two steps; "by 10" is not all of it
    return f"{'+' if m['up'] else '-'}{by}"


def asked(text: str) -> str | None:
    """What a request does to the volume: "=70", "+10", "-5", "mute", "unmute";
    None when it is about something else."""
    s = re.sub(r"[\s,:]+", " ", text.lower().replace("’", "'")).strip(" .!-")
    s = re.sub(r"\bvolume ?- ?", "volume ", s)
    s = re.sub(r"\bjust (?=a |slightly)", "", s)
    s = re.sub(r"^((?:turn|crank|bring) it) (?:way|a lot) (up|down)$", r"\1 \2 a lot", s)
    s = re.sub(r"^((?:turn|crank|bring|put) it) all the way (up|down)$", r"\1 \2 all the way", s)
    if s in ("louder", "quieter"):
        return _moved(s)
    if m := _MUTES.fullmatch(s):
        return "unmute" if m["un"] else "mute"
    if m := _TURNS_OFF.fullmatch(s):
        return "unmute" if "on" in (m["a"], m["b"]) else "mute"
    for rx, way in _VERB_FIRST:
        if m := rx.fullmatch(s):
            rest = (m["rest"] or "").strip()
            if to := re.fullmatch(r"(?:all the way )?to (?:volume )?(.+?)(?: volume)?", rest):
                if to[1] in ("11", "eleven"):
                    return "=100"  # "turn it up to eleven"
                if (n := level(to[1])) is not None:
                    return f"={n}"
            way = way or m["way"]
            if rest == "all the way":
                return "=100" if way in ("up", "louder") else "=0"
            return _moved(f"{way} {rest}".strip())
    if m := _SET.fullmatch(s):
        rest = m["rest"].strip()
        if not m["what"].endswith(("volume", "volume level")) and not s.startswith(("set ", "turn ", "put ")):
            return None  # "sound good", "audio low" are not said about it for sure
        if _MUTE.fullmatch(rest):
            return "mute"
        if _UNMUTE.fullmatch(rest):
            return "unmute"
        if move := _moved(rest):
            return move
        if rest in _HEARD:
            return f"={_HEARD[rest] * 10}"
        n = level(rest)
        if n is None and (to := _TO.match(rest)):
            n = _HEARD[rest[to.end() :]] * 10 if rest[to.end() :] in _HEARD else level(rest[to.end() :])
        if n is None and (after := re.match(r"(?:up|down) (?:to )?(?=\S)", rest)):  # "volume down small"
            n = level(rest[after.end() :])
        return None if n is None else f"={n}"
    # "set it to volume 10", "turn it up to max volume"
    if (m := re.fullmatch(rf"{_PUT} (?:it|this|that)(?: up| down)?(?: all the way)? (?:to|at) (?:volume (?P<a>.+)|(?P<b>.+) volume)", s)) and (n := level(m["a"] or m["b"])) is not None:
        return f"={n}"
    if (m := _LEVEL_FIRST.fullmatch(s)) and (n := level(m["rest"])) is not None:
        return f"={n}"
    return None


# The level is read again: a monitor or TV on HDMI may have none that macOS can set.
_SCRIPT = """set was to get volume settings
set v to output volume of was
if v is missing value then return "none"
{change}
set now to get volume settings
return (output volume of now as text) & " " & (output muted of now as text)"""


def script(want: str) -> str:
    if want in ("mute", "unmute"):
        change = f"set volume output muted {'true' if want == 'mute' else 'false'}"
    elif want[0] == "=":
        change = f"set volume output volume {int(want[1:])} without output muted"
    else:
        change = (
            f"set v to v + ({int(want)})\nif v > 100 then set v to 100\nif v < 0 then set v to 0\n"
            "set volume output volume v without output muted"
        )
    return _SCRIPT.format(change=change)


def change(want: str) -> str:
    """Do it; what to tell the user, with the level as macOS has it afterwards."""
    try:
        done = subprocess.run(["/usr/bin/osascript", "-e", script(want)], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        raise VolumeError("The volume could not be changed. Try again.") from None
    said = done.stdout.strip()
    if said == "none":
        raise VolumeError("This speaker has no volume that macOS can set. Use the buttons on it, or on the monitor.")
    m = re.fullmatch(r"(\d+) (true|false)", said)
    if done.returncode or m is None:
        raise VolumeError("The volume could not be changed. Try again.")
    if m[2] == "true":
        return "Muted"
    return f"Volume {m[1]}%"
