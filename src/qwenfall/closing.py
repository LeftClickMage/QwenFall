"""One window closed, by its own red button: "close this window", "close the
Notes window". The app stays open, and so do its other windows. "Quit this
window" quits the app (instant.py). The owner, 22 December.

  asked(text)          "close", "close notes", "quit"; None when it is about something else
  change(want, front)  closes it, and says what happened

A tab, a page, all windows, or another window than the one in front are not
meant here. The work is done in a process of its own, as in placing.py, and
whether unsaved work is kept is asked by the app, as always.
"""

import json
import os
import re
import subprocess
import sys

from .placing import TIMEOUT_S, PlacingError, _app, _app_in, _by_id, _get, _set, _wait, _window

_CLOSES = re.compile(
    r"\b(?:clos(?:e|es|ed|ing|ure)|shut(?:s|ting|ter|tered)?|dismiss(?:ed|ing)?|exit(?:ed|ing)?|kill(?:ed|ing)?|end(?:ed|ing)?|terminat(?:e|ed|ing)|ax(?:e|ing)|nix|ditch(?:ed|ing)?|trash|x|zap|nuke|dump|toss|scrap|yeet|bounce|smash|crush|chuck|boot"
    r"|banish|vanquish|obliterate|expel|discard(?:ed|ing)?|evaporate|purge|abolish|dismantle|extinguish(?:ed)?|eject|annihilate|eradicate|exterminate|evict|destroy|dispose of|disposing of|eliminate|erase|wipe(?: out)?|oust|vanished|conclude|discontinue|withdraw|withdrawn|seal|delete|deactivate|dissolve|retire|scratch|finish off|take (?:down|away|out)|taken (?:down|away)|do away with|put away|be rid of"
    r"|get(?:ting)? (?:me )?(?:rid|out) of|out of (?:here|my (?:way|face|sight|view))|go(?:es)? away|went away|(?:needs? to|gotta|has to|got to|can|must|should) (?:go|die)|gotten rid of|be gone|gone|disappear(?:ed|s)?|no longer (?:here|there|open|on)|vanish|remove[ds]?|clear(?= .*\baway\b)|drop|lose|wrap up|bye|goodbye|make .* go|off my screen)\b"
)
_QUITS = re.compile(r"\b(?:quit(?:s|ting)?|(?:command|cmd) q)\b")
# Another window, more than one, not now, or a question.
_NOT_THIS = re.compile(
    r"\b(?:don't|dont|do not|not|cannot|won't|never|without|all|every|each|both|any|other|others|another|else|rest|two|three|multiple|several|windows|last|previous|next|first|second|new|left|right|top|bottom|behind|background|small|smaller|big|bigger|little one"
    r"|how|why|what|when|where|which|who|if|unless|until|till|after|before|(?<!at )once|later|except|but|instead|reopen|reopened|restore|tab|tabs|page|pop ?up|popup|dialog|car|room|house|kitchen|bedroom|blinds|curtains?|rain|cold|draft|air|outside"
    r"|minimi[sz]e|hide|move|then|did|does|leave|keep|keeps|stay|crash(?:ed|es)?|in (?:a|an|\d+|five|ten|half) (?:\w+ )?(?:seconds?|secs?|minutes?|min|bit|while|moment|hour)s?)\b"
)
_WORDS = _CLOSES, _QUITS
# Something in or about a window (23 December): "drop this in the window" closed it.
_NOT_CLOSED = re.compile(
    r"\b(?:in|into|onto|inside|through) (?:(?:the|this|that|my) )?(?:\w+ )?window\b|\b(?:end|edge|side|close ?up) of (?:the|this|that|my) window\b"
    r"|\btime window\b|\b(?:press|hit|push|tap) (?:on )?(?:the )?close window\b|\bshould i\b|^have (?:you|i|we) (?:already |just )?(?:closed|shut|quit)\b"
)
_REST = _set(
    "i i'm i'd i've i'll me my we us you your it it's its that's this that the a an one thing to into onto in on at of over up down out off with from so and for by as"
    " can could would will may might should shall must be able possible please kindly just only also too now immediately quickly quick fast asap hurry real really here there right away"
    " is was am oh wait something made presently banishing gracious request behold wants wishes needs should've perhaps guess currently depart easy sharp are been want wanna need needs like love prefer gotta got have having let let's hey yo hi ok okay alright yeah yes bro man dude buddy dear thanks thank much help try maybe actually well"
    " window app application program mac macbook computer laptop screen display desktop system interface workspace view space whole entire active current currently present front frontmost foreground open opened focused"
    " specific particular same very using looking seeing see viewing working done finished through anymore more longer no use used go going ahead get make give take do did doing think believe time moment second sec minute"
    " mind possible wish appreciate it'd great nice good wonderful kind enough favor go completely entirely immediately promptly instantly simply down shall sure necessary cease command hit press button red key keyboard shortcut"
    " assistant siri require request requesting desire hoping hope wondering wonder ask asking finally perform operation action task pray beg bid entreat implore insist command commanded hereby would've presently haste hasten once order demand require requires required requested directly swiftly promptly forthwith facilitate proceed initiate execute trigger ensure see it'll until's cannot function current's session forever good bad thing's sight view existence face way business totally fully literally bruh fam homie bestie yourself mine your's seriously honestly stop time's up finally already stupid damn dang annoying junk mess bit clutter cluttering tidy away stuff bye real quick work lot soon kinda sorta gonna possibly beseech grateful convenience delay care taking arrange attend closure"
)


_NOW = re.compile(r"\bright (?:now|away|here|there|this (?:second|instant|minute|moment))\b")
_WISH = re.compile(
    r"\b(?:(?:it )?(?:would|'d|might|could|will) be (?:so |very |really |much )?(?:nice|great|good|better|best|helpful|lovely|wonderful|ideal|awesome|cool|perfect|appreciated)(?: (?:if|to have))?|(?:i'd|i would|we'd) (?:really |much )?(?:prefer|like|love|appreciate)(?: it)?(?: if)?"
    r"|i (?:wonder|was wondering|am wondering) if|if only|(?:i would|i'd|would) be (?:happy|glad|grateful|thankful)(?: if)?|if (?:you|we) (?:can|could|would)|i suppose|it is time (?:for|to)|it's time (?:for|to)|time (?:for|to))\b"
)
# Why it is to be closed: whatever is said there, it asks for nothing.
_WHY = re.compile(
    r"[\s,]+(?:because|since|cause|cuz|'cause|as (?:i|it|we|this)\b|now that|seeing (?:as|that)|given that|so (?:that )?(?:i|we) (?:can|could|have|don't)\b|to (?:clear|free|see|save|make|clean|tidy|get back|focus|avoid|reduce|give me|declutter)\b|for i\b|in order to\b)(?:(?!\b(?:please|kindly|can you|could you)\b).)*$"
)
_WHY_FIRST = re.compile(
    r"^(?:because|since|as|now that|seeing (?:as|that)|given that|i'm|i am|i've|i have|this|that|it's|it is|the|my|we're|we are)\b[^,;.]*(?:[,;.]\s*(?:so\s+)?|\s+so\s+)(?=(?:(?:please|just|kindly|can you|could you|would you|will you|go ahead and|let's|i want you to|i need you to)\s+)*[a-z]+ (?:[a-z]+ ){0,3}?(?:window|it)\b)"
)


def asked(text: str, is_app=lambda name: False, browsing: bool = False) -> str | None:
    """ "close" or "quit" for the window in front, "close notes" for that app's. It has to say "window"; every word that
    this file does not know sends the request on."""
    if len(text) > 200:
        return None
    low = " ".join(text.lower().replace("’", "'").split()).strip(" .!?")
    first = _WHY_FIRST.match(low)
    if first and "window" in first[0] and _NOT_THIS.search(_NOW.sub(" ", first[0])):
        return None  # "the window on the left is in my way, so close it"
    if first and "window" in low[first.end() :]:
        low = low[first.end() :]
    elif first and re.search(r"\bwindow\b", first[0]) and not re.search(r"\bopen (?:a|another)\b", first[0]):
        named = re.search(r"(?:this|that|the|my) (?:[a-z]+ ){0,3}?window", first[0])
        low = re.sub(r"\bit\b", named[0], low[first.end() :], count=1) if named else low  # "this window is in my way, so close it"
    if re.search(r"\bwindow\b", _WHY.sub("", low)):
        low = _WHY.sub("", low)
    s = " ".join(re.sub(r"[^a-z0-9' ]+|\b(?:u+m+|u+h+|er+m*|ah+|hmm+)\b", " ", low).split())
    s = re.sub(r"\b(?:would you mind(?: if you)?|do you mind(?: if you)?|if (?:you )?(?:don't|wouldn't|do not|would not) mind|if (?:you )?(?:can|could|would|please|that's (?:ok|okay|alright|possible|fine)|it's (?:ok|okay|possible)|possible|you will)|i don't need|i do not need|i no longer need|(?:is |it's )?no longer (?:needed|necessary|required|useful|in use)|don't need|not using|not needed)\b", " ", _NOW.sub(" ", _WISH.sub(" ", s)))
    s = re.sub(r"^clothes (?=(?:this|the|that|my|\w+) window\b)", "close ", s)  # as it is heard
    s = re.sub(r"(?<=[a-z]s)'(?= )", "", s)  # "Notes' window"
    if len(re.findall(r"\bwindow\b", s)) not in (1, 2) or _NOT_THIS.search(s) or _NOT_CLOSED.search(s):
        return None
    quits = bool(_QUITS.search(s))
    if not quits and not _CLOSES.search(s):
        return None
    if browsing:
        s = re.sub(r"\b(?:web |internet )?browser(?='?s? window)", " ", s)
    if re.match(r"(?:is|are|do(?! me\b| be\b| (?:close|shut|quit|dismiss)\b)|does|has)\b", s) or re.search(r"\bclosed window\b|\b(?:the|a|that|my) shut window\b|^(?:oh |wait )?(?:(?:the|my|this|that|a) )?(?:\w+ )?window (?:just |has |got |is |was )?(?:already )?(?:closed|shut|gone|disappeared|vanished)\b(?! please)", s) or re.search(r"(?<!the )(?<!my )(?<!this )(?<!that )(?<!currently )(?<!presently )(?<!an )\bopen(?:ed)?\b(?! (?:window|in front|on (?:my|the) screen|right now|now|here|$))", s) and not re.search(r"\bwindow (?:that |which |that's )?(?:i have |is |i've got |i've )?(?:currently )?open(?:ed)?\b", s):
        return None  # a question; "the closed window"; "open ..." as what is to be done
    for rx in _WORDS:
        s = rx.sub(" ", s)
    name, words = _app_in(s.split(), is_app)
    if name in ("settings", "preferences"):
        return None  # those of the app in front, perhaps
    if name is None or any(w not in _REST for w in words):
        return None
    if quits:
        return "quit" if not name else f"quit {name}"
    return f"close {name}".strip()


def change(want: str, front: str = "") -> str:
    """Close it, in the app that `want` names or else in `front`; what to tell the user."""
    name = want.partition(" ")[2]
    try:
        done = subprocess.run([sys.executable, "-m", "qwenfall.closing", name, front], capture_output=True, text=True, timeout=TIMEOUT_S)
        said = json.loads(done.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        raise PlacingError("The window could not be closed. Try again.") from None
    if not said["ok"]:
        raise PlacingError(said["say"])
    return said["say"]


# ---------------------------------------------------------------- in the process of its own


_PANELS = ("AXDialog", "AXSystemDialog", "AXFloatingWindow", "AXSystemFloatingWindow")


def _seen(pid: int) -> bool:
    """Whether the app shows a window on this desktop; yes when macOS does not say."""
    import Quartz

    seen = Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements, 0)
    return not seen or any(w.get("kCGWindowOwnerPID") == pid for w in seen)


def _in_use(el, called: str):
    """The window that is in front of the user. With the settings of Safari there, its pages behind them are not meant (23 December)."""
    window = _get(el, "AXFocusedWindow")
    if window is None or _get(window, "AXSubrole") not in _PANELS or _by_id(window, "unpip") is not None or _get(window, "AXMinimized"):
        return _window(el)
    if _get(window, "AXCloseButton") is None and _get(window, "AXSubrole") in ("AXDialog", "AXSystemDialog"):
        raise PlacingError(f"{called} is asking you something. Answer it first.")
    return window if _get(window, "AXCloseButton") is not None else _window(el)


def _running(pid: int) -> bool:
    try:
        os.kill(pid, 0)  # asks only whether it is there
    except ProcessLookupError:
        return False
    except OSError:
        pass
    return True


def main(name: str = "", front: str = "") -> str:
    import AppKit  # noqa: F401  (loads what the apps need)
    import ApplicationServices as AS

    if not AS.AXIsProcessTrusted():
        raise PlacingError("Allow Accessibility for QwenFall first: Settings > Permissions.")
    app = _app(name, front)
    called = app.localizedName() or "The app"
    el = AS.AXUIElementCreateApplication(app.processIdentifier())
    AS.AXUIElementSetMessagingTimeout(el, 3)
    pid = app.processIdentifier()
    window = _in_use(el, called) if name or _seen(pid) else None  # one on another desktop is not "this window"
    if window is None:
        raise PlacingError(f"{called} has no open window to close.")

    def asks():
        return any(_get(c, "AXRole") == "AXSheet" for c in _get(window, "AXChildren") or [])

    if asks():
        raise PlacingError(f"{called} is asking you something in that window. Answer it first.")
    button = _get(window, "AXCloseButton")
    if button is None or _get(button, "AXEnabled") is False:
        raise PlacingError(f"This {called} window has no button to close it.")

    def there():
        err, windows = AS.AXUIElementCopyAttributeValue(el, "AXWindows", None)
        if err == -25204:  # no answer: it asks about unsaved work, or it is gone
            return _running(pid)
        return any(w == window for w in windows or [])

    AS.AXUIElementPerformAction(button, "AXPress")
    if _wait(lambda: not there(), 1.5):
        return f"Closed the {called} window"
    if asks():
        return f"{called} asks something first. That is yours to answer"  # unsaved work
    raise PlacingError(f"{called} did not close its window. It may be asking you something.")


if __name__ == "__main__":
    try:
        out = {"ok": True, "say": main(*sys.argv[1:3])}
    except PlacingError as exc:
        out = {"ok": False, "say": str(exc)}
    print(json.dumps(out))
