"""The resume of an application: what is asked for it, and what is no answer to any question of a form.

28 December, the owner: "resume filler failed to delete and replace old resume with new one". The application had asked
"What shall I put for Resume?", the next thing they said was "Apply with simplify.", and that was written down as the file
of their resume. From then on each run said "the file Apply with simplify is not there", and no old resume was taken away.
So: what Tantis takes for a command is never written down, a question for a file takes only a file that is there, and
"replace the old resume with the right one" is done by the code of the application (Application.replace_resume)."""

from __future__ import annotations

import re
from pathlib import Path

from .. import details
from .forms import just_go_on
from .loosely import bare, words

_CV = r"(?:r[e\u00e9]sum[e\u00e9]|cv)(?: file)?"
_LEAD = r"(?:(?:ok|okay|now|please|and|so|then|just|hey|no|wait|actually|can you|could you|would you|will you|i want you to|i need you to|go ahead and|let'?s)[\s,.]+)*"
_END = r"(?:[\s,.]+(?:please|now|for me|thanks|thank you))*"
_ART = r"(?:(?:this|the|that|my|their|your)\s+)?"
_OLD = r"(?:(?:old|current|existing|wrong|other|uploaded|attached|previous)\s+)*"
_NEW = r"(?:(?:current|new|right|correct|other|updated|latest|proper|usual|own|real)\s+)"
_KIND = r"(?:(?:film|video|game|software|engineering|computer|technical|general)\s+(?:and\s+video\s+)?)*"
_HERE = r"(?:\s+(?:here|over here|(?:on|in|to|for|from) (?:this|the) (?:page|application|form|site|website|one|job)))?"
# "the one you're supposed to replace it with", "the resume you should replace", "my new one"
_THE_RIGHT = (rf"(?:(?:my|the|a)\s+)?(?:{_NEW}|{_KIND})*(?:one|{_CV})"
              r"(?:\s+(?:that\s+)?(?:you(?:'re| are)?|it)\s+(?:should|are supposed to|supposed to|is supposed to|meant to|have to)(?:\s+be)?(?:\s+(?:replace\w*|use\w*|upload\w*|attach\w*|put)(?:\s+it)?(?:\s+with)?)?(?:\s+there)?)?")
_PUT = r"(?:upload|attach|add|use|put(?: (?:in|up|on))?)"
_REPLACES = tuple(re.compile(rf"\W*{_LEAD}(?:{p}){_END}[\s.!?]*", re.I) for p in (
    rf"(?:replace|swap|switch|change|exchange)(?: out)? {_ART}{_OLD}{_KIND}{_CV}{_HERE}(?:\s+(?:with|for|to)\s+{_THE_RIGHT})?{_HERE}",
    rf"update {_ART}{_OLD}{_CV}\s+(?:(?:on|in) (?:this|the) (?:page|application|form|site)|(?:with|to)\s+{_THE_RIGHT}{_HERE})",
    rf"(?:replace|swap)(?: out)? (?:this|that|it) with (?:my|the) (?:{_NEW}|{_KIND})*{_CV}{_HERE}",
    rf"{_PUT} (?:my|the) {_NEW}+{_KIND}{_CV}(?:\s+(?:in|up))?(?:\s+instead)?{_HERE}",
    rf"(?:upload|attach|use|put (?:in|up)) my {_KIND}{_CV}(?:\s+instead)?{_HERE}",
    rf"(?:put|upload|attach|use) {_THE_RIGHT} (?:in place of|instead of) (?:(?:the|this|that) )?{_OLD}(?:one|{_CV}){_HERE}",
    rf"(?:delete|remove|take (?:off|out|down|away)) {_ART}(?:(?:old|wrong|previous|existing)\s+)+{_CV}(?:\s+and\s+(?:then\s+)?{_PUT}(?: (?:in|up))? {_THE_RIGHT})?{_HERE}",
    rf"(?:delete|remove|take (?:off|out|down|away)) {_ART}{_OLD}{_CV}\s+and\s+(?:then\s+)?{_PUT}(?: (?:in|up))? {_THE_RIGHT}{_HERE}",
    rf"(?:(?:this|that|it)(?:'s| is) (?:the wrong|not (?:my|the right)) {_CV}|the {_CV} is (?:the )?wrong(?: one)?|(?:you(?:'ve| have)? (?:uploaded|attached|put(?: in)?)|(?:this|that) is) the wrong {_CV}|wrong {_CV})(?:[\s,.]+(?:replace|change|swap|fix) it)?{_HERE}",
    rf"(?:fix|correct) (?:the|my) {_CV}{_HERE.rstrip('?')}",
))


# The same in any words and any order (loosely.py). Everything said has to be in these lists: a sentence with "skills", "folder",
# "letter" or "video" in it is about something else.
_SWAPS = set("replace replacing swap swapping switch switching substitute substituting trade trading exchange exchanging overwrite overwriting sub swapped replaced switched".split())
_CHANGES = set("update updating change changing modify fix fixing correct refresh".split())  # also said of what is written in it
_TAKES = set("delete deleting remove removing rid toss nix ditch drop scrap erase trash clear pull dump lose throw discard wipe kill scrub omit".split())
_PUTS = set("upload uploading attach attaching add adding put putting use using insert submit place include load drop supply provide plug stick select choose pick".split())
_CVS = set("resume resumes cv cvs vitae".split())
_FILES = set("file files document documents doc docs attachment attachments one version pdf copy upload".split())
_OURS = set("new newer newest current right correct real actual latest updated proper recent revised fresh mine better different other another".split())
_WRONG = set("wrong incorrect mistake".split())
_ON_IT = set("attached uploaded submitted application app form page site website portal posting".split())
_AROUND = set(
    "old older previous existing outdated original last bad curriculum my your the a an this that it its these there here in on to of from by for with and then instead rather than place i i'm i've i'd we need needs want have has got is are isn't was not be been being which"
    " currently now but because already up out over off away back again thing accidentally accident messed realized think noticed see looks made sent put own file's that's it's there's get getting took let me job job's profile account wait first will do done should all since as spot supposed instead most sure make ensure hold shown displayed showing provided providing screen up-to-date date finished final completely currently ones way only seem seems looks look think thought meant mean grab before after me found had used into something else thx take taking man onto application's".split()
)
_KNOWN = _SWAPS | _CHANGES | _TAKES | _PUTS | _CVS | _FILES | _OURS | _WRONG | _ON_IT | _AROUND
_ASKS_ABOUT = re.compile(r"^(?:which|what|why|how|when|where|who|is|are|was|were|did|does|do|should|has|have you|am|any)\b|\b(?:don'?t|do not|never|without|no need)\b")


def _replaces_loosely(said: str) -> bool:
    plain = bare(said)
    if not plain or len(said.split()) > 32 or _ASKS_ABOUT.search(plain):
        return False
    had = words(plain)
    has = set(had)
    if any(w not in _KNOWN and not w.endswith("ly") for w in has):
        return False
    if not has & _CVS and not (has & (_FILES - {"one", "version", "copy", "upload"}) and has & (_ON_IT | _WRONG)):  # not "swap this page with the one after it"
        return False
    there = bool(has & _ON_IT or has & {"here", "there", "screen", "shown", "displayed"})
    instead = "instead" in has or "rather" in has or bool(re.search(r"\bin (?:its |the )?(?:place|spot)\b", plain))
    if has & _SWAPS:
        return True
    if (has & _TAKES or re.search(r"\btak(?:e|ing) (?:off|out|down|away)\b|\btak(?:e|ing)\b.{1,30}\b(?:off|out|down|away)\b", plain)) and has & _PUTS:
        return True
    if has & _WRONG:
        return True
    if has & _CHANGES:  # "update my resume" may mean its text
        return there and not re.search(r"\bfor (?:this|the|that|my) (?:application|job|site|page)\b(?!.*\bwith\b)", plain) or bool(re.search(r"\b(?:with|to|by|using) (?:my |the |this |a )*(?:new\w*|current|latest|updated|right|correct|actual|real|recent|other|one|file|version)\b(?! (?:job|jobs|position|profile|account))", plain))
    if instead and has & {"uploaded", "attached", "submitted", "one"}:
        return True  # "make sure my current resume is uploaded instead of the old one"
    return bool(has & _PUTS) and (instead or bool(has & (_OURS - {"right", "current", "other"})))


def asks_to_replace(text: str) -> bool:
    """ "Replace the old resume with my new one", "upload my current resume instead": about the file on a form, and not
    about what is written in a resume, nor about a video that is to resume."""
    said = " ".join(str(text).replace("\u2019", "'").split())
    return len(said) <= 200 and (any(p.fullmatch(said) for p in _REPLACES) or _replaces_loosely(said))


_ORDER = re.compile(
    rf"\W*{_LEAD}(?:go on|go ahead|continue|keep going|carry on|proceed|stop(?: it| that| now)?|cancel(?: it| that)?|never ?mind|pause|hold on|quit|"
    r"(?:try|do|run)(?: it| that| this)? (?:again|once more)|start (?:over|again)|"
    r"(?:fill|finish|complete|submit|send|start|continue|redo|do)(?: (?:out|in|up|with))? (?:(?:this|the|that|my) (?:application|form|page|one|rest)|it|the rest)|"
    r"apply(?: (?:to|for|with|on))?(?: (?:this|the|that))?(?: (?:application|job|internship|position|role|one|form|page))?(?: (?:for me|here))?|"
    r"(?:log|sign) ?in|"
    r"(?:open(?: up)?|close) (?:the|my|this|that) .{1,60}|scroll (?:up|down|to)\b.{0,40}|click (?:on )?(?:the )?.{1,40}|go (?:back|to (?:the|my) .{1,40})|switch to .{1,40}"
    rf"){_END}[\s.!?]*", re.I)  # fmt: skip
_STARTS_AN_APPLICATION = re.compile(rf"\W*{_LEAD}(?:apply|fill|finish|complete|submit|use|run|start|autofill|auto-fill|continue)\b", re.I)


def is_command(text: str) -> bool:
    """Something for Tantis to do, and no answer to a question of a form. "Apply" inside a sentence stays an answer."""
    from .apply import for_a_job, with_simplify  # which imports this module

    said = " ".join(str(text).replace("\u2019", "'").split())
    if not said or len(said) > 200:
        return False
    if asks_to_replace(said) or _ORDER.fullmatch(said) or just_go_on(said):
        return True
    return len(said.split()) <= 15 and _STARTS_AN_APPLICATION.match(said) is not None and (with_simplify(said) or for_a_job(said))


_FILE_ASKED = re.compile(r"\W*(?:(?:upload|attach|your|my|the|a|an)\s+)*(?:r[e\u00e9]sum[e\u00e9](?: ?/ ?cv)?|cv(?: ?/ ?r[e\u00e9]sum[e\u00e9])?|curriculum vitae|cover letter|(?:(?:unofficial|official|academic)\s+)?transcripts?)(?:\s+(?:file|upload|attachment))?(?:\s*\([^)]*\))?\W*", re.I)
_A_FILE = re.compile(r"\.(?:pdf|docx?|rtf|txt|pages|odt|png|jpe?g)\b", re.I)
_PLACES = ("Downloads", "Documents", "Desktop")  # where a file that is only named is looked for


def asks_for_file(question: str) -> bool:
    name = details.clean_label(str(question)).strip()
    return name.lower().startswith(details.RESUME + " for ") or _FILE_ASKED.fullmatch(name) is not None


def file_named(value: str) -> str:
    """The file that an answer names, when it is there: a path, or a name found in the usual folders. Else ""."""
    said = str(value).strip().strip("\"'\u201c\u201d").strip()
    if not said or len(said) > 300:
        return ""
    try:
        for tried in (said, said.rstrip(" .!")):
            if Path(tried).expanduser().is_file() and ("/" in tried or "~" in tried):
                return tried
        plain = lambda s: re.sub(r"[^a-z0-9]+", "", s.lower())  # noqa: E731
        heard, found = plain(said), []
        for folder in _PLACES:
            for file in (Path.home() / folder).glob("*"):
                if not _A_FILE.fullmatch(file.suffix) or not file.is_file():
                    continue
                whole, stem = plain(file.name), plain(file.stem)
                if len(stem) >= 6 and (stem in heard or heard == whole):
                    found.append((len(stem), f"~/{folder}/{file.name}"))
        return max(found)[1] if found else ""
    except (OSError, ValueError):
        return ""


def answers(replies: dict[str, str]) -> dict[str, str]:
    """Of what was taken for answers ({question: answer}), what may be kept and written down."""
    out = {}
    for question, value in replies.items():
        if value == details.DECLINED:
            out[question] = value
        elif is_command(value):
            continue
        elif not asks_for_file(question):
            out[question] = value
        elif found := file_named(value):
            out[question] = found
        elif "letter" in question.lower() and len(value.split()) >= 20:
            out[question] = value  # a box for the letter itself
    return out
