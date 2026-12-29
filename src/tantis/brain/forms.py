"""Filling in a form with the user's own details: "apply to this internship",
"fill out this page". Code reads the fields from the page's controls and types
what the user wrote down or said (details.py). What they never gave stays empty
and is named at the end. It goes from page to page with Next or Save and
Continue, and never presses what sends the form: that is the user's.

Not touched, ever: passwords, sign-in pages, boxes that agree to something,
files to attach, questions that nobody gave an answer for.
"""

from __future__ import annotations

import asyncio
import re
import time
from contextlib import suppress
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from .. import details
from ..commands import quote
from ..types import Frame
from .aim import _usable
from .cards import name_of
from .look import _ask
from .sheet import _mid, _same_row, _spot, is_on, list_lines
from .stages import Stages

NUMBER = "AXIncrementor"  # a box for a number, or a piece of a date
BOXES = ("AXTextField", "AXTextArea", "AXComboBox", NUMBER)
POPUPS = ("AXPopUpButton", "AXMenuButton")
PAGES = 12
TURNS, LONGEST_S = 120, 600.0
SCREENS = 40

_FORM = r"(?:form|application|page|section|fields?|blanks|info(?:rmation)?|details|sign[- ]?up|registration|questionnaire|survey)"
_JOB = r"(?:job|internship|intern(?: role)?|position|role|opening|co-?op|posting|application|one|company|program|scholarship)"
_MINE = r"(?:my|the saved|all my) (?:[\w-]+ ){0,2}?(?:info(?:rmation)?|details|data|profile|stuff|bio|deets|answers|credentials|basics|background)"
_APPLIES = re.compile(
    rf"\bapply(?:ing)?\b(?: me)? (?:to|for|at|on)\s+(?:this|the|that|it|here|my|these|an?)\b|\bapply(?:ing)? (?:for me|here|now)\b|^\W*(?:please |just )?apply\W*$"
    rf"|\b(?:fill(?:ing)?|complete|finish|do|continue|go on with|work on|help me with|get through|submit) (?:out |in |up |me |with )*(?:this|the|my|that|all (?:of )?the|these|an?|every)\s+(?:[\w-]+\s+){{0,5}}?(?:{_FORM})\b"
    rf"|\bfill (?:this|it|that|everything|all of (?:this|it)) (?:out|in)\b|\bfill (?:out|in) (?:this|it|that|everything|all of (?:this|it)|my (?:info|details))\b|\b(?:put|enter|type) (?:in )?my (?:info(?:rmation)?|details)\b"
    rf"|\b(?:do|finish|start|continue) (?:this|the|my) (?:[\w-]+ ){{0,4}}?(?:job |internship )?application\b"
    # 22 December, wordings from the local model: "populate this form with my info", "plug my info into this Workday thing",
    # "use my saved info to finish this", "put my personal data in here", "autofill this page".
    rf"|\b(?:populate|auto-? ?(?:fill|populate|complete)|input|load|insert|enter|put|plug|dump|drop|scrape|pop|paste|type|add|sync|run|use|grab|take|hit up|magic|throw|slap|get|execute|automate|zap|smash|toss|stick|jam|shove|knock out|fill|finish|complete)\b[^.;]{{0,60}}?\b{_MINE}\b(?=[^.;]*\b(?:this|here|it|these|those|the|on (?:the|my) screen)\b)"
    rf"|\b(?:populate|auto-? ?(?:fill|populate|complete)|automate|draft|fill(?: in| out| up)?|proceed with|carry on with|keep (?:going|working) (?:on|with)|hammer out|knock out|wrap up|power through|get through) (?:all (?:of )?)?(?:this|the|my|these)\s+(?:[\w-]+\s+){{0,5}}?(?:{_FORM}|app|entry)\b"
    r"|\b(?:populate|auto-? ?(?:fill|populate|complete)) (?:this|it|everything|all)\b|\bfill(?:ing)? (?:this|my|it|the) (?:[\w-]+ )?app(?:lication)? (?:out|in)\b|\b(?:finish|do|fill (?:out|in)) (?:this|my|the) (?:[\w-]+ ){0,2}app\b(?! store)"
    r"|\b(?:finish|do|complete|fill (?:out|in))(?: off| up)? (?:the )?rest of (?:this|the|my) (?:[\w-]+ ){0,2}app(?:lication)?\b(?! store)|\bfill (?:this|the) (?:[\w-]+ ){0,3}(?:thing|stuff|page|form|one|app|application) (?:out|in)\b|\b(?:plug|put|fill) everything in for this (?:[\w-]+ )?(?:job|internship|position|role)\b",
    re.I,
)
_NOT_FORM = re.compile(
    r"\b(?:apply (?:the |a |an )?(?:filter|effect|preset|lut|changes?|style|theme|settings?|update|discount|coupon|code|formula|patch|transition|grade|color)|cover letter|essay|e-?mail|letter|can i (?:still )?apply|do i|did i|is it|spreadsheet|sheet|excel|formula|cells?|column|shape|bucket|write (?:me )?(?:a|an|the)\b(?! (?:answer|name))|folder|(?<!on )(?<!my )files?|find (?:me )?(?:a|an|some)|search|look (?:up|for)|google|youtube|video|quiz|exam|test|homework|exercises?|problems?|questions?(?! (?:on|in|of) (?:this|the|my) (?:job |internship )?(?:form|application))|worksheet|should i|how (?:do|can|to)|what(?:'s| is| are)|when|why)\b",
    re.I,
)
_STARTS = re.compile(r"\W*(?:easy apply|quick apply|apply(?: now| here| online| for (?:this )?(?:job|position|internship)(?: online| now| today)?)?|start (?:my |your )?application|continue (?:to )?(?:my |your |the )?application|begin(?: application)?)\W*", re.I)
_BY_HAND = re.compile(r"\W*(?:apply manually|enter (?:it )?manually|fill (?:out|in) manually|manual(?:ly)?(?: entry)?)\W*", re.I)
_ONWARDS = re.compile(r"\W*(?:save (?:and|&) (?:continue|next)|continue(?: to (?:my |your |the )?application)?|next(?: (?:step|page|section))?|save & continue|proceed|go to next(?: \w+)?|submit profile|save (?:and|&) proceed|continue applying)\W*", re.I)
_SENDS = re.compile(r"\W*(?:submit(?: (?:my |your |the )?(?:application|form|now))?|send(?: application)?|finish(?: application)?|apply|complete(?: application)?|(?:agree|accept|certify) (?:and|&) submit|sign (?:and|&) submit|register|create account|sign up)\W*", re.I)
_SIGN_IN = re.compile(r"\W*(?:sign in|log ?in|create account|sign in with .*|forgot (?:your )?password\??)\W*", re.I)
_REQUIRED = re.compile(r"[*\u2731\uff0a]|\brequired\b", re.I)
_STARS = ("*", "\u2731", "\uff0a")
_CROSSES = ("\u00d7", "\u2715", "\u2716")  # the mark that takes back what was picked is no choice
# 28 December: "No Selection" begins with "No": an empty list passed for the answer No, and was left empty.
_EMPTY = re.compile(r"\W*(?:select(?: one| an? \w+|\.\.\.)?|please select|choose(?: one| an? \w+)?|none selected|no selection|nothing selected|not specified|make (?:a|your) selection|--+|)\W*", re.I)
_LINE = re.compile(r"\s*([-=~*\u2013\u2014])\1{11,}\s*")
_AGREES = re.compile(r"\b(?:agree|consent|terms|conditions|certify|acknowledge|authorize|privacy|accurate|understand|accept|signature)\b", re.I)
_SIGNS = re.compile(r"\bsignature\b(?! (?:date|style))|\b(?:e-?)?sign(?:ed)? (?:here|below|by|your name)\b", re.I)
_COMPLAINS = re.compile(r"\b(?:errors?|is required|are required|required field|invalid|not valid|enter a valid|must (?:be|have|enter|select|answer)|please (?:enter|select|answer|correct|fix|fill|complete|provide)|can'?t be (?:blank|empty)|cannot be (?:blank|empty)|missing)\b", re.I)
_ATTACH = re.compile(r"\W*(?:select files?|choose files?|upload(?: (?:a |your )?(?:file|resume|cv|resume/cv))?|attach(?: \w+)?|browse)\W*", re.I)
_SEARCHES = re.compile(r"\b(?:search|address and search|find in page)\b", re.I)


# What is to be written in it, said along with the order: "Fill this out. My name is ..., my email is ..., I want the large one".
_FACT = r"(?:my|our|the|his|her|their)\s+(?!best\b)[\w'-]+(?:\s+[\w'-]+){0,4}?\s+(?:is|are|was|will\s+be|should\s+be)\b|(?:it's|its|i'm|i\s+am|i\s+(?:want|need|like|love|live|work|go|bring|have|prefer|would|heard|can|will|don't|do\s+not|speak|study)|i'd|i've|i'll|name|first\s+name|last\s+name|e-?mail|phone|address)\b"
_FACTS = re.compile(rf"(?:[.:;,!?]\s*|\s[-\u2013\u2014]\s+|\s+(?:and|with|using|as|say(?:ing)?|where|that)\s+)(?:(?:and|so|also|then|use|put|say|write|with|the|these|for|okay|um|uh)[\s,]+)*(?={_FACT})", re.I)


def split_facts(task: str) -> tuple[str, str]:
    """(the order, what they dictate for the form); the second is "" when nothing is dictated. 29 December: "fill out this form.
    My name is ..., my email is ... Don't send it" was no form at all, for the word e-mail in it. The model did it by eye,
    missed a box, and pressed Return, which sent it."""
    said = " ".join(task.replace("\u2019", "'").split())
    order, colon, facts = said.partition(": ")
    if colon and 2 <= len(order.split()) <= 14 and len(facts.split()) >= 3 and (form_request(order) or may_be_form(order)):
        return order.strip(), facts.strip()  # "fill out this form: favorite vegetable is leeks, a small plot, and ..."
    m = _FACTS.search(said)
    order, facts = (said[: m.start()].strip(), said[m.end() :].strip()) if m else (said, "")
    return (order, facts) if len(order.split()) >= 2 and len(facts.split()) >= 3 else (said, "")


_LABELS = re.compile(
    r"\b(?:(?:first|last|full|middle|nick|user)\s?names?|names?|e-?mail(?:\s+address)?|(?:phone|telephone|mobile|cell)(?:\s+number)?|number|address|street|city|town|state|country|zip(?:\s?code)?|postal\s+code|size|date(?:\s+of\s+birth)?|birthday|birth\s?date"
    r"|age|gender|occupation|job(?:\s+title)?|profession|company|school|major|nationality|reason(?:\s+for\s+\w+)?|arrival(?:\s+(?:time|date))?|departure(?:\s+(?:time|date))?|quantity|guests?|fav(?:ou?rite|e)?(?:\s+(?!is\b|as\b|for\b)\w+)?|hobby|interests?|website|comments?|username|allerg\w+|diet\w*|password)\b",
    re.I,
)
_AN_ADDRESS, _A_NUMBER = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+|\b\w+\s+at\s+\w+\s+dot\s+\w+\b", re.I), re.compile(r"\b(?:\(?\d{3}\)?[ -]?)?\d{3}[ -]\d{4}\b")
_ELSEWHERE = re.compile(
    r"\b(?:write|send|text|message|draft|compose|reply|respond|call|remind|schedule|invite|forward)\s+(?!it\b|this\b|that\b|the\s+form|yet\b|anything|now\b|for\b)(?:an?|the|my|to|him|her|them|[A-Z])|\b(?:e-?mail)\s+(?:to|the|my|him|her|them|[A-Z]\w+\s+(?:that|about|and))\b"
    r"|\b(?:contacts?|calendar|reminders?|events?|meeting|appointment|spreadsheet|cells?|columns?|rows?|table|letter|essay|note|notes|list|folder|files?|search|look\s+up|find|open|show|google|who|what|when|where|why|how|is\s+there|does|did)\b", re.I,
)  # fmt: skip
_PUTS = re.compile(r"\b(?:put|enter|input|type|fill|add|use|set|provide|say|write|register|sign|create|apply|submit|send|go\s+with|insert|include|give|select|pick|choose|make)\b", re.I)


def dictates(task: str) -> bool:
    """Only what is to go into the fields: "name is Beatrice, beatrice@example.com, city Paris, but don't submit it". A form only when a page
    with such fields is in front, and only that is filled in."""
    said = " ".join(task.replace("\u2019", "'").split())
    if len(said) > 700 or said.endswith("?") and not re.match(r"\W*(?:(?:um|uh|okay|so|hey|please)\W+)*(?:can|could|would|will)\b", said, re.I):
        return False
    bare = _AN_ADDRESS.sub(" ", re.sub(r"\b(?:do\s+not|don'?t|without|not\s+to|wait\s+to|before\s+i)\b.*$", " ", said, flags=re.I))
    if _ELSEWHERE.search(bare):
        return False
    labels = {m[0].lower().split()[0] for m in _LABELS.finditer(bare)}
    given = len(labels | ({"email"} if _AN_ADDRESS.search(said) else set()) | ({"phone"} if _A_NUMBER.search(said) else set()))
    return given >= 2 or given == 1 and len(_PUTS.findall(bare)) > 0 and re.search(r"\b(?:as|is|to\s+be|field|box|@)\b|@|\bnames?\s+\w", said, re.I) is not None


def form_request(task: str) -> bool:
    """ "Apply to this internship for me", "fill out this form"."""
    said, facts = split_facts(task)
    return len(said) <= 700 and len(facts) <= 1500 and _APPLIES.search(said) is not None and _NOT_FORM.search(said) is None


_FILLERS = "um uh yo hey bro dude man like so just please ok okay well and then can could would you u i i'd need want to real quick fast now right here lol ya know kinda guess think maybe".split()
_VAGUE = set(
    "finish finishing keep going go on ahead continue the rest this that it of out up in for me my with don't dont stop there do doing next bit portion part parts page pages step steps fill filling enter entering info carry work working"
    " entry through complete what's whats left moving move forward process proceed until till til you're youre done all everything wrap from where we i left off were be what is still empty missing blanks blank fields field boxes whole thing stuff screen off page\'s everything\'s".split()
) | set(_FILLERS)
_GOES = re.compile(r"\b(?:finish\w*|keep|continue|fill\w*|complete|carry on|proceed|don'?t stop|(?:the|what'?s) (?:rest|left)|go (?:on|ahead|through)|wrap)\b", re.I)


_FILLS = re.compile(r"\b(?:fill\w*|populat\w+|input\w*|insert\w*|enter\w*|transfer\w*|complet\w+|finish\w*|automat\w+|auto-?\w+|map\w*|extract\w*|appl(?:y|ying)|put\w*|plug\w*|typ(?:e|ing)|add\w*|copy\w*|use|using|handle|take care|do|doing|work(?:ing)?|help\w*|assist\w*|continue|continuing|proceed\w*|go|going|submit\w*|finali[sz]\w+|perform\w*|move forward|execut\w+)\b", re.I)
_THINGS = re.compile(r"\b(?:forms?|applications?|portal|questionnaire|survey|fields?|blanks|sections?|registration|enrol\w+|paperwork|pending on (?:this|the) (?:page|screen)|sign-?up|internship|job|position|workday|handshake|greenhouse|my (?:[\w-]+ ){0,4}?(?:info\w*|details|data|particulars|credentials|background|profile|history|deets))\b", re.I)


def just_go_on(task: str) -> bool:
    """ "I guess finish up here then", "do the rest": nothing in it but that."""
    words = re.findall(r"[a-z']+", task.lower().replace("\u2019", "'"))
    return 1 < len(words) <= 25 and all(w in _VAGUE for w in words) and _GOES.search(task) is not None


def may_be_form(task: str) -> bool:
    """ "Finish this for me", "do the rest", or a long and polite sentence with a form in it: a form only when a page
    that asks who somebody is, is on the screen."""
    said = split_facts(task)[0]
    if len(said) <= 500 and _FILLS.search(said) and _THINGS.search(said) and not _NOT_FORM.search(said) and "?" not in re.sub(r"^\W*(?:(?:um|uh|hey|yo|so|like)\W+)*(?:can|could|would|will|may i|is it possible|if|please|i)\b.*\?\W*$", "", said, flags=re.I):
        return True
    return just_go_on(task) or dictates(task)


@dataclass
class Field:
    label: str
    kind: str  # text, popup, radio, check
    el: dict
    value: str = ""
    required: bool = False
    options: list[tuple[str, dict]] = field(default_factory=list)
    whole: str = ""  # the name of the date that this is a piece of
    asks: str = ""  # what it asks for, where its label alone does not say it
    hint: str = ""  # "MM/DD/YYYY"
    cut: bool = False  # only the beginning of the text over it is known
    others: bool = False  # about a reference, an employer, a school: only what was said for this very field
    searches: bool = False  # Workday: words, Return, and then one of the results; words alone are thrown away
    known: dict[str, str] = field(default_factory=dict, repr=False)  # what else the user has said: a citizen needs no visa

    @property
    def key(self) -> str:
        return f"{self.kind}|{details.clean_label(self.label).lower()}"

    @property
    def name(self) -> str:
        return details.clean_label(self.whole or self.label)

    def answer(self, known: dict[str, str]) -> str:
        """What the user gave for it, the way that it wants it."""
        if self.others:  # "Experience: Zip Code" shares two words of three with the user's own "zip code"
            whole, part = details.in_parts(self.asks or self.label)
            value = known.get(details.clean_label(whole or self.label).lower(), "")
            value = details.date_part(value, part) if value and part else value
        else:
            value = details.value_for(self.asks or self.label, known)
        return details.in_format(value, self.hint) if self.kind == "text" and value else value

    def lacks(self, known: dict[str, str]) -> str:
        """Why there is no answer, when the user gave a part of it."""
        if self.others:
            return ""
        given = details.value_for(self.asks.split("|")[0] if self.whole else self.asks or self.label, known)
        return f"it wants the full date, and you gave {quote(given)}" if given and not self.answer(known) else ""


def _text(el: dict) -> str:
    return " ".join(str(el.get("value") or el.get("title") or "").split())


def _is_choice(text: dict, controls: list[dict]) -> bool:
    """The "No" beside a button to pick: 22 December, it passed for the question of the group to the right of it."""
    return any(o.get("role") in ("AXRadioButton", "AXCheckBox") and _same_row(o, text) and -4 <= text["x"] - o["x"] - o["w"] < 30 for o in controls)


def _above(el: dict, texts: list[dict], controls: list[dict] = ()) -> str:
    """The words right above a field, or beside it on the left. Not over another field of `controls`: they are
    that one's (22 December: "No", for the sponsorship above it, was typed into the box for the salary)."""
    between = [o for o in controls if o is not el and o["x"] < el["x"] + el["w"] and o["x"] + o["w"] > el["x"] and _mid(o)[1] < el["y"]]
    best, near, at = "", 70, 0
    # The cheap tests of place go first: a whole page has hundreds of lines, and each field asks all of them.
    for t in texts:
        gap = el["y"] - (t["y"] + t["h"])
        if -4 <= gap < near and t["x"] < el["x"] + min(el["w"], 260) and t["x"] + t["w"] > el["x"] - 30 and _text(t) not in _STARS and not any(_mid(o)[1] > _mid(t)[1] and not _same_row(o, t) for o in between):
            best, near, at = _text(t), gap, t["x"]
    left = [t for t in texts if t["x"] + t["w"] <= el["x"] + 4 and el["x"] - t["x"] - t["w"] < 520 and _same_row(t, el) and _text(t) not in _STARS and not _is_choice(t, controls)]
    beside = [o for o in controls if o is not el and _same_row(o, el) and o["x"] < el["x"]]
    left = [t for t in left if el["x"] - t["x"] - t["w"] < 240 or not any(t["x"] < o["x"] for o in beside)]
    if left and (not best or abs(at - el["x"]) > 30 or near > 14):  # a table: its label is in the row, not above
        t = max(left, key=lambda t: t["x"])
        star = any(0 <= s["x"] - t["x"] - t["w"] < 12 and _same_row(s, el) and _text(s) in _STARS for s in texts)
        return _text(t) + (" *" if star else "")
    if best:
        star = next((True for t in texts if 0 <= el["y"] - t["y"] - t["h"] < 60 and _text(t) in _STARS), False)
        return best + (" *" if star and "*" not in best else "")
    return ""


_PIECE = re.compile(r"\W*(?:(?P<month>month|mm)|(?P<day>day|dd)|(?P<year>year|yyyy|yy))(?: ?\((?:mm|dd|yy(?:yy)?)\))?\W*", re.I)
_ENDS = re.compile(r"\W*(?:to|end|end date|until|completed?)(?: ?\(.*\))?\W*", re.I)
_AT_WORK = re.compile(r"\b(?:company|employer|job title|position held|role description|work experience)\b", re.I)


def _pieces(out: list[Field], texts: list[dict], ours: list[dict]) -> list[Field]:
    """Month, day and year in boxes of their own are one question: "Graduation Date | month". And "To" is the
    graduation where the fields before it are about the school."""
    # Not "Current", the name of a switch between "End Date" and its lists.
    ticks = [o for o in ours if o.get("role") == "AXCheckBox"]
    # Such a switch takes clicks far beyond its knob, so its name may begin inside of it (25 December, 18:55: the end of a job
    # was called "Current (year)", and stayed empty).
    of_tick = lambda t: _is_choice(t, ticks) or any(_same_row(o, t) and o["x"] <= t["x"] < o["x"] + o["w"] + 30 for o in ticks)  # noqa: E731
    names = [t for t in texts if not _PIECE.fullmatch(_text(t)) and re.search(r"[a-z]", _text(t), re.I) and not of_tick(t)]
    section, row = "", None  # the first piece of this row
    for f in out:
        m = _PIECE.fullmatch(details.clean_label(f.label)) if f.kind in ("text", "popup") else None
        if m is None:
            row = None
            kind = details.kind_of(f.label)
            section = "school" if kind in ("school", "degree", "major", "gpa") else "work" if _AT_WORK.search(f.label) else section
            if section == "school" and _ENDS.fullmatch(details.clean_label(f.label)):
                f.asks = "graduation date"
            continue
        if row is None or not _same_row(row.el, f.el) or f.el["x"] <= row.el["x"]:
            over = _above(f.el, names, [o for o in ours if o.get("role") != "AXCheckBox" and not _same_row(o, f.el)])
            row = Field(over, "row", f.el, required="*" in over or f.required)
        if not row.label:
            continue
        f.whole = details.clean_label(row.label)
        f.required = f.required or row.required
        about = "graduation date" if section == "school" and _ENDS.fullmatch(f.whole) else f.whole
        f.label, f.asks = f"{f.whole} ({m.lastgroup})", f"{about} | {m.lastgroup}"
        row.el = {**row.el, "x": f.el["x"]}
    return out


_NTH = r"(?: ?(?:#|no\.? ?)?\d{1,2}| ?\(.*\))?"
_ABOUT_JOBS = rf"(?:(?:work|job|professional|employment|relevant|previous|prior|volunteer|internship)(?: work)? (?:experiences?|history|information|positions?)|experience|employment|employers?|(?:previous|former|past|current|most recent) (?:employers?|employment|jobs?|positions?)){_NTH}"
_ABOUT_SCHOOLS = rf"(?:education(?:al)?(?: (?:background|history|information|experience|details))?|(?:schools?|colleges?|universit(?:y|ies))(?: (?:information|attended|details))?){_NTH}"
_ABOUT_OTHERS = (
    rf"(?:(?:professional|personal|employment|character|academic|business)? ?references?|emergency contacts?|(?:direct |previous |current )?(?:supervisor|manager)|parents?(?: ?(?:/|or|and) ?(?:legal )?guardians?)?|(?:legal )?guardian|next of kin|spouse|dependents?"
    rf"|(?:faculty|academic) advis[oe]r|recommend(?:er|ation)s?|referr(?:er|al)|high school|secondary (?:school|education))(?: (?:information|details|contact(?: information)?|education))?{_NTH}"
)
_ABOUT_THEM = r"(?:my |your )?(?:(?:personal|contact|basic|candidate|applicant|general|additional|other|profile) (?:information|info|details|questions)|legal name|about you|(?<=my )(?:experience|information)|application questions|(?:voluntary|self)[- ].*|eligibility.*|work authori[sz]ation|skills.*|languages|websites?.*|on the web|web presence|online (?:presence|profiles)|message to .*|documents|attachments|links?.*|social (?:network|media).*|links|resume.*|r\u00e9sum\u00e9.*|demographic.*|equal .*|availability|certifications?.*)"
_HEADINGS = {kind: re.compile(rf"\W*(?:{rx})\W*", re.I) for kind, rx in (("others", _ABOUT_OTHERS), ("jobs", _ABOUT_JOBS), ("schools", _ABOUT_SCHOOLS), ("them", _ABOUT_THEM))}
_PLACE_KINDS = {"address", "address 2", "city", "county", "state", "zip code", "country", "phone", "phone type", "phone country", "phone extension", "email", "full name", "first name", "last name", "start date", "website"}
_NOT_THEIRS = {"jobs": _PLACE_KINDS | {"salary", "graduation date"}, "schools": _PLACE_KINDS}


def _headings(texts: list[dict], fields: list[Field]) -> list[tuple[int, str, str]]:
    """(where, its words, whom it is about) of every heading: "Reference 1", "Work Experience", "Contact Information".
    Not the name of a field, and not the steps of the application, which stand in one row or at the side."""
    labels = {details.clean_label(f.whole or f.label).lower() for f in fields}
    # Where the names stand beside the boxes, the headings are over the names.
    left = min((*(f.el["x"] for f in fields), *(t["x"] for t in texts if details.clean_label(_text(t)).lower() in labels)), default=0)
    out = []
    for t in texts:
        said = details.clean_label(_text(t))
        kind = next((k for k, rx in _HEADINGS.items() if rx.fullmatch(said)), "") if 3 < len(said) <= 60 else ""
        if not kind or said.lower() in labels or not left - 80 <= t["x"] <= left + 240:
            continue
        if any(o is not t and _same_row(o, t) and re.search(r"[a-z]{3}", _text(o), re.I) for o in texts):
            continue
        out.append((t["y"], said, kind))
    return sorted(out)


def by_section(fields: list[Field], heads: list[tuple[int, str, str]], before: tuple[str, str] = ("", "")) -> None:
    """ "Phone" under "Reference 1" is not the user's: it is called "Reference 1: Phone" from here on, and stays open
    until they say it. `before`: the heading that has gone off the top of the screen."""
    for f in fields:
        said, about = next(((s, k) for y, s, k in reversed(heads) if y < f.el["y"]), before)
        if about in ("", "them") or f.kind == "check" or re.search(r"\byou(?:r|rs)?\b", f.label, re.I):
            continue
        name = f.asks.split("|")[0] if f.asks else f.whole or f.label
        # "Start Year" of a job is a piece of its own date, not of the day the user can start.
        asked = details.kind_of(name) or details.kind_of(details.in_parts(name)[0])
        if about == "others" or asked in _NOT_THEIRS[about]:
            if about == "schools" and asked == "graduation date":
                continue
            f.asks = f"{said}: {f.asks or f.label}"
            f.whole = f"{said}: {f.whole}" if f.whole else ""
            f.label = f"{said}: {f.label}"
            f.others = True


def _clears(button: dict, text: dict) -> bool:
    """The little x that takes back what was picked: "Remove LinkedIn"."""
    name = name_of({**button, "value": ""}).lower()
    near = _same_row(button, text) and -4 <= button["x"] - text["x"] - text["w"] < 40
    return near and (name in ("x", "\u00d7", "\u2715", "clear", "remove", "delete") or re.search(r"\b(?:remove|clear|delete)\b", name) is not None and _text(text).lower() in name)


_ANNOUNCED = re.compile(r"(option (.+), selected\.|(?:option .+, deselected|\d+ results? available.*|.+, \d+ of \d+)\.?)", re.I)


def _picked(el: dict, texts: list[dict], label: str) -> str:
    """The text in a list's box that is not its label."""
    asked = details.clean_label(label).lower()
    if el["w"] < 40:  # Greenhouse's country beside the phone number: a box of 4 pixels, then the flag, then "+" and "1", each a text of its own
        near = sorted((t for t in texts if el["y"] - 2 <= _mid(t)[1] <= el["y"] + el["h"] + 2 and -2 <= t["x"] - el["x"] < 60 and t.get("layer") not in ("menu", "popover")), key=lambda t: t["x"])
        if near and re.fullmatch(r"\+ ?\d{0,4}", _text(near[0])):
            return "".join(_text(t) for t in near if re.fullmatch(r"\+? ?\d{0,4}", _text(t)))
    for t in texts:
        if el["y"] - 26 <= _mid(t)[1] <= el["y"] + el["h"] + 4 and el["x"] - 30 <= t["x"] < el["x"] + el["w"] and t.get("layer") not in ("menu", "popover"):
            said = _text(t)
            if m := _ANNOUNCED.fullmatch(said):  # for screen readers, and in the page until the box is left
                if m[2]:
                    return m[2]
                continue
            low = details.clean_label(said).lower()
            inside = el["y"] - 2 <= _mid(t)[1] <= el["y"] + el["h"] + 2 and t["x"] >= el["x"] - 2  # "Machine Learning", picked for "Which of these (Machine Learning, ...)?"
            if said not in _STARS and said not in _CROSSES and low != asked and not (len(low) > 14 and low in asked and not inside):
                return said
    return ""


_CHOOSE = re.compile(r"\W*(?:please )?(?:select|choose|pick)(?: (?:one|an? (?:option|answer|value|item)|from (?:the )?list))?\W*", re.I)
_DOES = re.compile(r"\W*(?:add|attach|upload|browse|select files?|choose files?|save|submit|send|next|back|cancel|continue|close|collapse|expand|show|hide|view|edit|delete|remove|clear|apply|autofill|locate|open|"
                   r"report|settings|sign|log|create|search|refine|generate|tailor|copy|download|print|share|toggle|calendar|help|learn|more|menu|start|review|preview|find|try|get|use|skip|retry|job details)\b", re.I)  # fmt: skip


def _by_its_place(el: dict, texts: list[dict], over: dict, inside: list[dict]) -> dict:
    """24 December, 16:41: the questions of a real Workday application are lists whose name is only what is picked, "Select
    One Required" or "No", with the question right over them. None of seventeen was seen as a question, and seven whose
    answers were in the user's file stayed empty."""
    said = re.sub(r"\s*\brequired\W*$", "", str(el.get("label") or ""), flags=re.I).strip()
    empty = _CHOOSE.fullmatch(said or name_of({**el, "value": ""})) is not None
    if not empty and (not said or el.get("title") or inside or el["w"] < 200 or _DOES.match(said) or abs(over["x"] - el["x"]) > 4):
        return el  # a button that does something: "Save", "Add another"
    # The question is the text itself, or a longer one that it hangs under; what an error says about it is none.
    if re.match(r"\W*(?:error\b|the field .+ is required)", _text(over), re.I):
        return el
    must = bool(re.search(r"\brequired\W*$", str(el.get("label") or ""), re.I)) or any(_text(t) in _STARS and _same_row(t, over) and 0 <= t["x"] - over["x"] - over["w"] < 30 for t in texts)
    return {**el, "role": "AXPopUpButton", "title": _text(over), "label": "", "value": "" if empty else said, "own_list": True, "required": must or el.get("required") is True}


def _as_list(el: dict, texts: list[dict]) -> dict:
    """A button that is a drop-down: Workday's are named after the question over them, and show what is picked ("Select
    One"). Zen calls them plain buttons, Safari pop-ups."""
    if el.get("role") != "AXButton" or el["w"] < 110 or not 18 <= el["h"] <= 70:
        return el
    name = name_of({**el, "value": ""}).lower()
    inside = [t for t in texts if el["x"] <= t["x"] < el["x"] + el["w"] and el["y"] - 2 <= _mid(t)[1] <= el["y"] + el["h"] + 2 and re.search(r"\w", _text(t))]
    over = [t for t in texts if 0 <= el["y"] - t["y"] - t["h"] < 24 and abs(t["x"] - el["x"]) < 30]
    if not over or inside and _text(inside[0]).lower() == name:
        return el
    plain = lambda s: re.sub(r"\W+", " ", s.lower()).strip()  # noqa: E731
    asked = plain(_text(max(over, key=lambda t: t["y"])))
    if len(asked) < 3:
        return el
    if not plain(name).startswith(asked[:60]):
        return _by_its_place(el, texts, max(over, key=lambda t: t["y"]), inside)
    if inside:
        return {**el, "role": "AXPopUpButton", "value": _text(inside[0]), "own_list": True}
    # 24 December: on a real page nothing stood inside, "State Indiana Required" was all there was, and Indiana stayed.
    said = re.match(r"\W*" + r"\W+".join(map(re.escape, asked.split())) + r"(?!\w)[\s*:?]*(.*)", str(el.get("label") or ""), re.I | re.S)
    if said is None or not said[1].strip():
        return el
    return {**el, "role": "AXPopUpButton", "value": re.sub(r"\s*\brequired\W*$", "", said[1], flags=re.I).strip(), "own_list": True}


# 28 December: a plain box for a file is one button in the browser, named "Resume * Browse\u2026 No file selected.".
_FILE_BOX = re.compile(r".*?(?:\bBrowse(?:\u2026|\.\.\.)|\bChoose Files?\b)\s*(?P<has>No files? (?:selected|chosen)\.?|[^/]*\.(?:pdf|docx?|rtf|txt|odt|pages|jpe?g|png))\s*", re.I)


# Safari tells less: the button is named after what is in it, "no file selected" or the file, and says the same as value.
_SAFARI_EMPTY = re.compile(r"no files? selected\.?", re.I)
_SAFARI_HAS = re.compile(r"[^/]+\.(?:pdf|docx?|rtf|txt|odt|pages)", re.I)


def file_boxes(controls: list[dict]) -> list[dict]:
    """Each as the button that it is, and the name of the chosen file as a text of the page."""
    out = []
    for el in controls:
        name = " ".join(str(el.get("label") or el.get("title") or "").split()) if el.get("role") == "AXButton" else ""
        if m := _FILE_BOX.fullmatch(name):
            has = m["has"]
        elif _SAFARI_EMPTY.fullmatch(name) or el.get("value") == name and _SAFARI_HAS.fullmatch(name):
            has = name
        else:
            out.append(el)
            continue
        out.append({**el, "title": "Browse\u2026", "label": "", "value": ""})
        if not has.lower().startswith("no "):
            out.append({**el, "role": "AXStaticText", "title": "", "label": "", "value": has})
    return out


def with_lists(controls: list[dict]) -> list[dict]:
    """The same controls, with the lists of a page that look like buttons told as lists and its boxes for files as buttons."""
    controls = file_boxes(controls)
    texts = [el for el in controls if el.get("role") == "AXStaticText" and _text(el) and all(isinstance(el.get(k), int) for k in ("x", "y", "w", "h"))]
    return [_as_list(el, texts) if all(isinstance(el.get(k), int) for k in ("x", "y", "w", "h")) else el for el in controls]


def to_ask(form: Form) -> list[dict]:
    """What the user is to be asked, for a client that shows the choices as buttons."""
    out = []
    for q in form.needed:
        why, choices = form.missing.get(q, ""), [c for c in form.offers.get(q, []) if not _EMPTY.fullmatch(c)]
        if q not in form.missing or details.is_secret(q) or re.fullmatch(r"\W*(?:resume|cv)\W*", q, re.I) or "go on" in why:
            continue  # a file, or something to do on the page: no answer in words helps
        out.append({"question": q[:600], "choices": [c[:300] for c in choices[:14]], **({"note": why[:200]} if why else {})})
    order = list(form.missing)
    return sorted(out, key=lambda a: order.index(a["question"]) if a["question"] in order else 0)[:20]


def _inside(el: dict, texts: list[dict]) -> list[dict]:
    """The texts at the left in a box, or on its upper edge, where the name of a box goes that has something in it."""
    return [t for t in texts if el["x"] <= t["x"] < el["x"] + 0.5 * el["w"] and el["y"] - 8 <= _mid(t)[1] <= el["y"] + el["h"] and t["h"] <= el["h"]]


def _only_asks(value: str, label: str) -> bool:
    """What stands in a list before anything is chosen: "Select Country", "Country *". 25 December: it was taken for the
    answer, and the list of countries was passed over."""
    words = lambda s: re.findall(r"[a-z0-9]+", s.lower())  # noqa: E731
    said, asks = words(value), set(words(details.clean_label(label)))
    if said[:1] == ["please"]:
        said = said[1:]
    if said[:1] and said[0] in ("select", "choose", "pick"):
        return set(said[1:]) <= asks | {"a", "an", "the", "your", "one", "option", "of", "from", "list"}
    return len(asks) > 0 and set(said) == asks


def read_fields(controls: list[dict], width: int, height: int) -> list[Field]:
    """The fields of the form that are on the screen."""
    top = 0.1 * height
    here = [
        el for el in controls
        if all(isinstance(el.get(k), int) for k in ("x", "y", "w", "h")) and 0 <= _mid(el)[0] < width and top <= _mid(el)[1] < height and el.get("layer") not in ("menu", "popover")
    ]  # fmt: skip
    if any(el.get("layer") == "dialog" for el in here):
        here = [el for el in here if el.get("layer") == "dialog" or el.get("role") == "AXStaticText"]
    texts = [el for el in here if el.get("role") == "AXStaticText" and _text(el)]
    here = [_as_list(el, texts) for el in here]
    every, buttons = texts, [el for el in here if el.get("role") == "AXButton"]
    texts = [t for t in every if not any(_clears(b, t) for b in buttons)]  # what was picked, with its x: no label
    ours = [el for el in here if el.get("role") in (*BOXES, *POPUPS, "AXRadioButton", "AXCheckBox")]
    # 25 December: a page writes the name of each box inside it. The list "Country" has no other name, so it was called after the
    # line above it: "City", the name in the box over it. State was Country, and the zip code State.
    names_in = {id(o): {id(t) for t in _inside(o, texts)} for o in ours if o.get("role") in (*BOXES, *POPUPS)}
    out: list[Field] = []
    group: Field | None = None
    for el in here:
        role = el.get("role")
        others = {i for o, ids in names_in.items() if o != id(el) for i in ids}
        free = [t for t in texts if id(t) not in others] if others else texts
        if role == "AXStaticText":
            if group is not None and not any(_text(el) and _text(el) in name for name, _ in group.options):
                group = None
            continue
        named = str(el.get("title") or el.get("label") or "").strip()
        if role in BOXES and _LINE.fullmatch(str(el.get("value") or "")):
            group = None
            continue  # 25 December: a page draws its lines as boxes full of dashes, under "Race/Ethnicity:" and "Veteran Status:"
        if role in BOXES:
            group = None
            label = named or str(el.get("placeholder") or "")
            over = "" if el.get("seen") else _above(el, free, ours)  # sight.py knows its name; what stands above may be the name in another box
            if not over and not el.get("seen") and (tag := next((t for t in every if t not in texts and 0 <= el["y"] - t["y"] - t["h"] < 40 and el["x"] - 30 <= t["x"] < el["x"] + el["w"]), None)):
                over = _above({**el, "y": tag["y"], "h": el["y"] + el["h"] - tag["y"]}, texts, ours)  # what was picked has moved the box down, away from its name
            piece = next((t for t in (named, over, str(el.get("placeholder") or "")) if t and _PIECE.fullmatch(details.clean_label(t))), "")
            if piece:
                label = piece
            elif not label or not details.kind_of(label) and details.kind_of(over):
                label = over or label
            if not label or _SEARCHES.search(label):
                continue
            if role == "AXComboBox":  # a list to search in: what was picked stands beside it as a text
                picked = str(el.get("value") or "").strip() or _picked(el, every, label)
                out.append(Field(label, "popup", el, "" if _EMPTY.fullmatch(picked) else picked, bool(_REQUIRED.search(f"{named} {over} {el.get('placeholder') or ''}"))))
                continue
            if re.fullmatch(r"\W*(?:type to )?search(?: \w+)?\W*", str(el.get("placeholder") or ""), re.I) and not piece:
                out.append(Field(label, "popup", el, _picked(el, every, label), bool(_REQUIRED.search(f"{named} {over}")), searches=True))
                continue
            value = str(el.get("value") or "")
            if role == NUMBER and value.lower() in ("0", "nan"):  # an empty one says 0
                value = ""
            if _PIECE.fullmatch(value) or re.fullmatch(r"[mdy/ .-]{4,}", value, re.I):
                value = ""  # "MM", "MM/DD/YYYY" stands in it
            out.append(Field(label, "text", el, value, bool(_REQUIRED.search(f"{named} {over} {el.get('placeholder') or ''}")), hint=f"{named} {over} {el.get('placeholder') or ''} {el.get('help') or ''}"))
        elif role in POPUPS:
            group = None
            over = "" if el.get("seen") else _above(el, free, ours)
            value = str(el.get("value") or "").strip()
            if not over and not named and not el.get("seen"):
                over = next((_text(t) for t in _inside(el, texts) if _text(t) != value and _text(t) not in _STARS), "")
            # "Year" in the box, under "Start Date": the piece is its name, and the line above it that of the date (`_pieces`).
            if not named and (piece := next((_text(t) for t in _inside(el, texts) if _PIECE.fullmatch(_text(t))), "")):
                over = piece
            # 28 December: the code beside a phone number has its own name, and the words above it are the number's.
            label = named if details.kind_of(named) == "phone country" else over or named
            if not value:  # Workday: "State Select One Required" is all in its name
                value = re.sub(r"\brequired\b|\*", "", named, flags=re.I).strip()
                asked = details.clean_label(over)
                if asked and value.lower().startswith(asked.lower()):
                    value = value[len(asked) :].strip(" *:")
            if _EMPTY.fullmatch(label):
                label = "A list without a name" if label else ""
            if not label:
                continue
            out.append(Field(label, "popup", el, "" if _EMPTY.fullmatch(value) or _PIECE.fullmatch(value) or _only_asks(value, label) else value, bool(_REQUIRED.search(f"{named} {over}"))))
        elif role == "AXRadioButton":
            if group is None or group.kind != "radio":
                over = _above(el, texts, ours)
                group = Field(over or str(el.get("group") or ""), "radio", el, required=bool(_REQUIRED.search(over)))
                out.append(group)
            name = name_of({**el, "value": ""}) or next((_text(t) for t in texts if _same_row(t, el) and 0 <= t["x"] - el["x"] - el["w"] < 40), "")
            group.options.append((name, el))
            if is_on(el):
                group.value = name
        elif role == "AXCheckBox":
            group = None
            inside = el["w"] / 2 if el["w"] > 2 * el["h"] else 0  # a switch: its name may begin inside of what takes the click
            label = name_of({**el, "value": ""}) or next((_text(t) for t in texts if _same_row(t, el) and -inside <= t["x"] - el["x"] - el["w"] < 40), "")
            out.append(Field(label, "check", el, "1" if is_on(el) else "", bool(_REQUIRED.search(label))))
    for f in out:
        if f.kind == "popup" and _EMPTY.fullmatch(f.value) and (chosen := _chips(f, controls)):
            f.value = ", ".join(chosen)
        f.required = f.required or any(el.get("required") is True for el in (f.el, *(el for _, el in f.options)))
    return _pieces([f for f in out if f.kind != "radio" or len(f.options) > 1], texts, ours)


def _places(controls: list[dict]) -> set[tuple]:
    """What stands where on the page: another set of these after a scroll, if there was anything to scroll."""
    return {(name_of({**el, "value": ""}) or _text(el), el["y"]) for el in controls if isinstance(el.get("y"), int) and el.get("layer") not in ("menu", "popover")}


_CHIP = re.compile(r"(?:remove|delete|clear|deselect) (?!all|sel|file|the|this)(?P<a>.{2,})|(?P<b>.{2,}?),? press (?:delete|backspace) to (?:clear|remove).*", re.I)


def _chips(f: Field, controls: list[dict]) -> list[str]:
    """What is chosen already in a box that takes several, each on a small button: "Remove United States of America (+1)"."""
    x, y, w, h = (f.el[k] for k in ("x", "y", "w", "h"))
    out = []
    for el in controls:
        if el.get("role") not in ("AXButton", "AXStaticText", "AXGroup", "AXCell", "AXRow") or not isinstance(el.get("y"), int) or not -8 <= el["y"] + el["h"] // 2 - y <= h + 8 or not x - 420 <= el["x"] <= x + w:
            continue
        if m := _CHIP.fullmatch(_text(el) or name_of(el)):
            out.append((m["a"] or m["b"]).strip())
    return list(dict.fromkeys(out))


def pick_option(want: str, names: list[str]) -> int | None:
    """The one of `names` that is what the user wrote: "United States" is "United States of America"."""

    def plain(s: str) -> str:
        s = re.sub(r"\bi'm\b", "i am", re.sub(r"\b(do|does|did|have|has|am|is|are|was|were|would|could|should)n't\b", r"\1 not", s.lower().replace("\u2019", "'")))
        return " ".join(re.findall(r"[a-z0-9]+", s.replace("'s", "s")))

    w = plain(want)
    all_ = [plain(n) for n in names]
    if not w:
        return None
    if all_.count(w) == 1:
        return all_.index(w)
    for test in (lambda n: n.startswith(w + " "), lambda n: w.startswith(n + " "), lambda n: f" {w} " in f" {n} "):
        hits = [i for i, n in enumerate(all_) if n and test(n) and not _another(w, n)]
        if len(hits) == 1:
            return hits[0]
    return _misspelled(w, all_)


_NEGATES = re.compile(r"\b(?:not|non|never|no|none|neither|nor|without)\b")


def _slip(a: str, b: str) -> bool:
    """One word, spelled wrong by a letter or two: "particpated". Not "graduate" and "undergraduate", "employee" and "employer"."""
    if a == b:
        return True
    if any(c.isdigit() for c in a + b) or min(len(a), len(b)) < 5 or a.endswith(b) or b.endswith(a) or a[:-1] == b[:-1]:
        return False
    return SequenceMatcher(None, a, b).ratio() >= 0.85


def _misspelled(want: str, names: list[str]) -> int | None:
    """The only choice that has every word of a longer answer, a slip of the finger aside. 25 December: "I have never
    particpated in a harbor office internship" was none of the choices, though it stood in the box already."""
    words = want.split()
    if len(words) < 3 or len(want) < 14:
        return None
    hits = [
        i for i, n in enumerate(names)
        if n and all(any(_slip(w, x) for x in n.split()) for w in words)
        and bool(_NEGATES.search(want)) == bool(_NEGATES.search(n)) and re.findall(r"\d+", want) == re.findall(r"\d+", n)
    ]  # fmt: skip
    return hits[0] if len(hits) == 1 else None


def _another(want: str, name: str) -> bool:
    """The words are in it, and it is something else (23 December): "Not Hispanic or Latino" for "Hispanic", "I am not a
    veteran" for "veteran", "West Virginia" for "Virginia" while the list shows only its end."""
    if re.search(r"\b(?:not|non|never)\b", name.split(want)[0]) and not re.search(r"\b(?:not|non|never|no)\b", want):
        return True
    if (m := re.search(r"\b(?:personal|friend|employee|refer\w*|recruiter|colleague|relative)\b", name)) and m[0] not in want:
        return True  # "Saw on personal LinkedIn feed" for "LinkedIn": it asks for that person's name next
    return name.replace(" ", "_") in _STATES.values() or "outlying" in name and "outlying" not in want


_STATES = details.STATES
_DEGREES = {"bachelors": ["bachelor", "bs", "ba", "bsc", "b s", "undergraduate"], "masters": ["master", "ms", "ma", "msc", "graduate"], "associates": ["associate", "aa", "as"], "doctorate": ["phd", "doctor", "doctoral"]}


def other_words(value: str, label: str) -> list[str]:
    """The same said another way: IN is Indiana, BS is Bachelor's, USA is United States of America."""
    if details.in_parts(label)[1] == "month":
        return details.month_names(value)
    kind, low = details.kind_of(label) or details.topic_of(label), " ".join(re.findall(r"[a-z]+", value.lower()))
    if kind == "state" and low in _STATES:
        return [_STATES[low].replace("_", " ")]
    if kind == "state":
        return [k.upper() for k, v in _STATES.items() if v.replace("_", " ") == low]
    if kind in ("country", "phone country") and low in ("us", "usa", "united states", "u s", "america", "u s a", "united states of america"):
        return ["United States of America", "United States", "USA", "US"]
    if value == details.DECLINED:
        return ["I don't wish to answer", "I do not want to answer", "I don't want to answer", "Decline to self identify", "Decline to answer", "Decline", "Prefer not to say", "Prefer not to answer", "Prefer not to disclose", "I prefer not", "Choose not to disclose", "Not specified"]
    if kind == "veteran" and low == "no":
        return ["I am not a protected veteran", "I'm not a protected veteran", "I am not a veteran", "I'm not a veteran", "Not a protected veteran", "Not a veteran"]
    if kind == "disability" and low in ("no", "yes"):
        return ["No, I do not have a disability", "No, I don't have a disability", "I do not have a disability", "I don't have a disability"] if low == "no" else ["Yes, I have a disability", "I have a disability"]
    if re.search(r"\bsize\b", label, re.I) and (value.strip().lower() in details.SIZES or value.strip().upper() in details.SIZES.values()):
        return [details.SIZES.get(value.strip().lower()) or next(k for k, v in details.SIZES.items() if v == value.strip().upper())]
    if kind == "gender" and low in ("male", "female"):
        return ["Man"] if low == "male" else ["Woman"]
    if kind == "ethnicity" and low in ("black", "african american"):
        return ["Black or African American", "African American"]
    if kind == "ethnicity" and low in ("hispanic", "latino", "latina", "latinx"):
        return ["Hispanic or Latino", "Hispanic", "Latino"]
    if kind == "degree":
        return [k for k, v in _DEGREES.items() if low.split(" of ")[0].split(" in ")[0].removesuffix(" degree").removesuffix(" s") in (k, *v)] + ([f"{k}s degree" for k in ("bachelor", "master") if low.startswith(k)]) + (["Undergraduate/Bachelors", "Undergraduate"] if low.startswith("bachelor") else [])
    return []


@dataclass
class Form:
    stage: str = "start"
    filled: list[str] = field(default_factory=list)
    kept: int = 0
    missing: dict[str, str] = field(default_factory=dict)  # label: why
    offers: dict[str, list[str]] = field(default_factory=dict)  # label: what there is to choose from
    needed: set[str] = field(default_factory=set)  # ... of a field that the form insists on
    seen: set[str] = field(default_factory=set)
    tried: dict[str, int] = field(default_factory=dict)
    before: Frame | None = None
    open: Field | None = None  # its list is open
    options: list[str] = field(default_factory=list)
    scrolls: int = 0
    pages: int = 0
    ended: bool = False
    waits: int = 0
    started: int = 0
    pressed: list[str] = field(default_factory=list)  # the buttons before the first field
    title: str = ""
    was: set[str] = field(default_factory=set)  # the labels of the page before
    said: set[str] = field(default_factory=set)  # ... and its texts
    placed: set[tuple] = field(default_factory=set)  # where everything stood before it was scrolled
    entered: list[str] = field(default_factory=list)  # the boxes just typed in
    rewound: bool = False  # up to the top once more, for an answer whose field is above
    asked: set[str] = field(default_factory=set)  # the fields that were held against what the user dictated
    ticks: set[str] = field(default_factory=set)  # ... and the boxes that this ticks


# All others are filling it in, also "check": that is a look after each few boxes, and the words would go to and fro.
_STAGES = {"start": "Opening the form", "onwards": "Going to the next page", "arrived": "Going to the next page"}


DICTATED = """A form on the user's screen has these fields:
{questions}

The user says what to write in it: "{text}"

Which fields do they give something for? One line for each of those: <number> | <what to write>. Copy it from the user's words, without "my name is" and the like, and split a full name into first and last name where the form does. For a box to tick, write Yes when what they say agrees with it. Leave out every field that they say nothing about."""


def for_the_list(value: str, field: str) -> str:
    """ "A small plot", for the list "Plot size": "small" is what the list may have."""
    about = {w for w in re.findall(r"[a-z]+", field.lower())} | {"a", "an", "the", "one", "my", "please"}
    kept = [w for w in value.split() if w.lower().strip(",.") not in about]
    return " ".join(kept) if kept and len(value.split()) <= 5 else value


_WHO = re.compile(r"name|mail|phone|mobile|contact|sign|who\b|applicant|person|initial|user|login|account|call you|handle", re.I)


def _words_of(text: str) -> set[str]:
    return set(re.findall(r"[\w.@+-]+", text.casefold()))


class FormSteps(Stages):
    """Part of Brain (loop.py), beside Steps."""

    _form: Form | None = None
    form_details: dict[str, str] | None = None  # set by the session: the file, the memory, what was said
    form_jobs: list = []  # set by the session: the user's own jobs (jobs.py)
    form_asks: list[str] = []  # "yes" may answer each of these
    form_skips = False  # "skip it, go on": the page may refuse, and then says why
    form_goes_on = False  # "go on", after it stopped for something
    form_waits = False  # a form was filled in a moment ago, and what sends it is the user's
    form_answers: dict[str, str] = {}  # what they just said for questions that were left open
    form_lost: list[str] | None = None  # an answer to none of these open questions, as far as anyone can tell
    details_file = ""
    _head_last: tuple[str, str] = ("", "")  # the last heading that was seen, and whom it is about

    async def _fields_now(self, frame: Frame) -> tuple[list[Field], list[dict]]:
        self._reading = None
        controls = await self._whole(await self._controls_now(frame) or [])
        wins = self._windows()
        if len(wins) > 1:
            x, y, w, h = wins[0]
            controls = [el for el in controls if _usable(el) and x <= _mid(el)[0] < x + w and y <= _mid(el)[1] < y + h]
        return await self._fields_of(controls, frame)

    async def _fields_of(self, controls: list[dict], frame: Frame) -> tuple[list[Field], list[dict]]:
        fields = read_fields(controls, frame.width, frame.height)
        texts = [el for el in controls if el.get("role") == "AXStaticText" and _text(el) and all(isinstance(el.get(k), int) for k in ("x", "y", "w", "h")) and 0 <= _mid(el)[1] < frame.height and el.get("layer") not in ("menu", "popover")]
        heads = _headings(texts, fields)
        top = min((h[0] for h in heads), default=frame.height)
        alone = [f for f in fields if f.el["y"] < top and details.kind_of(f.asks.split("|")[0] or f.whole or f.label) in _PLACE_KINDS]
        before = await self._heading_above([t for t in texts if t["y"] >= 0.06 * frame.height]) if alone else ("", "")
        self._head_last = heads[-1][1:] if heads else before
        by_section(fields, heads, before)
        return fields, controls

    async def _heading_above(self, texts: list[dict]) -> tuple[str, str]:
        """The last heading over the first line on the screen, from the text of the whole page: "Reference 1", scrolled away."""
        shown = [_text(t) for t in sorted(texts, key=lambda t: (t["y"], t["x"]))]
        shown = [t for t in shown if len(t) > 1]
        at = tuple(shown[:12])
        if not at:
            return self._head_last  # boxes with their names inside, and no text at all: still the same part
        if self.page_text is None:
            return "", ""
        if at not in self._heads_above:
            read = None
            with suppress(Exception):
                read = await self.page_text()
            every = [" ".join(t.split()) for t in read[0]] if read else []
            every = [t for t in every if len(t) > 1]
            # Lines that the page has in this order, once; else it is not known where the screen begins.
            n = min(3, len(at))
            starts = next((x for k in range(len(at) - n + 1) if len(x := [i for i in range(len(every)) if every[i : i + n] == list(at[k : k + n])]) == 1), [0])
            found = ("", "")
            for said in reversed(every[: starts[0]]):
                words = details.clean_label(said)
                kind = next((k for k, rx in _HEADINGS.items() if rx.fullmatch(words)), "") if 3 < len(words) <= 60 else ""
                if kind and said not in shown and not details.kind_of(words):  # not the steps, which stay; not the name of a field
                    found = (words, kind)
                    break
            self._heads_above[at] = found
        return self._heads_above[at]

    async def _work_form(self, frame: Frame, turn: int) -> str:
        w = self._form
        if w is None and self.form_asks and turn == 1:  # "Yes", and it may answer two questions
            self._form = Form(stage="over")
            self.answer = ""
            ask = "Which one do you mean?" if len(self.form_asks) > 1 else "I did not get your answer to this one. Say it again with its name, such as: put 20 for the pay."
            return f"answer {quote(ask + chr(10) + chr(10).join(f'- {q}' for q in self.form_asks))}\ndone {quote('Which one?')}"
        if w is None and self.form_lost is not None and turn == 1:
            # 22 December: after "I work at Northwind" the model looked at the form and said Yes to "18 or older?" by itself.
            self._form = Form(stage="over")
            self.answer = ""
            ask = "I could not tell which question that answers, so I left the form as it is. Say it with the name of the field, such as: put 20 for the pay."
            return f"answer {quote(ask + chr(10) + chr(10).join(f'- {q}' for q in self.form_lost[:8]))}\ndone {quote('Which question?')}"
        if w is None:
            if turn != 1 or self.form_details is None or not self._leads():
                return ""
            sure = self.form_goes_on or form_request(self.task)
            if not sure and (getattr(self, "exam_left", None) is not None or not may_be_form(self.task)):
                return ""
            fields, controls = await self._fields_now(frame)
            if not sure:
                if sum(bool(details.kind_of(f.label) or _LABELS.search(f.label)) for f in fields) < 2:
                    return ""  # not a page that asks who somebody is
                if dictates(self.task):  # only that: they did not ask for the rest of it
                    self.form_details = details.plain_facts(self.task)
                self.cfg.max_turns += TURNS
                self.cfg.max_seconds = max(self.cfg.max_seconds, LONGEST_S)
            start = self._form_button(controls, _STARTS, frame)
            if not fields and start is None:
                if self.form_goes_on and (sends := self._form_button(controls, _SENDS, frame)) is not None:
                    # 22 December: "I can start June 1", said on the last page. The model typed it somewhere and pressed Submit.
                    self._form = Form(stage="over")
                    self.answer = ""
                    said = f"The field for {', '.join(quote(k) for k in self.form_answers)} is on an earlier page. Go back to it and say: go on. I remember your answer." if self.form_answers else "I see no field here that is still empty."
                    return f"answer {quote(f'{said} The last step, {quote(sends[2])}, is yours.')}\ndone {quote('The form needs you')}"
                return ""  # no form here: the model finds the way
            w = self._form = Form()
            self._log("form", fields=len(fields), known=len(self.form_details))
        if w.stage == "over":
            return ""
        for _ in range(16):
            if self._stopping() or w.stage == "over":
                return ""
            await self._does(_STAGES.get(w.stage, "Filling in the form"))
            line = await getattr(self, f"_form_{w.stage}")(w, self.ring.newest() or frame)
            if line is not None:
                return line
        return self._form_over(w, "I got stuck on this page.")

    def _form_button(self, controls: list[dict], names: re.Pattern, frame: Frame) -> tuple[int, int, str] | None:
        """The lowest one of that name; one in an open dialog first."""
        found = []
        for el in controls:
            name = name_of({**el, "value": ""})
            if el.get("role") not in ("AXButton", "AXLink") or not _usable(el) or not names.fullmatch(name):
                continue
            x, y = _mid(el)
            if 0 < x < frame.width and 0.1 * frame.height < y < frame.height:
                found.append((el.get("layer") == "dialog", y, x, name))
        if not found:
            return None
        _, y, x, name = max(found)
        return x, y, name

    async def _form_start(self, w: Form, frame: Frame) -> str | None:
        """Past "Apply" and "Apply Manually", to the first page of fields."""
        if w.before is not None:
            frame = await self._new_frame(w.before, 4.0, self._same_picture)
            w.before = None
        fields, controls = await self._fields_now(frame)
        if self._form_signs_in(controls):
            return self._form_over(w, "The page wants you to sign in or to make an account. I leave passwords to you. When you are in, say: go on.")
        by_hand = self._form_button(controls, _BY_HAND, frame)
        if by_hand is not None and not fields and by_hand[2] not in w.pressed:  # beside fields it is the resume's
            w.pressed.append(by_hand[2])
            w.before, w.started = frame, w.started + 1
            return self._click(*by_hand[:2], frame, by_hand[2])
        if fields:
            w.stage = "fill"
            return None
        start = self._form_button(controls, _STARTS, frame)
        if start is not None and w.started < 3:
            w.before, w.started = frame, w.started + 1
            return self._click(*start[:2], frame, start[2])
        if w.waits < 4:
            w.waits += 1
            await self.ring.wait_for(lambda g, seq=frame.seq: g.seq > seq, 1.5)
            return None
        return self._form_over(w, "I pressed Apply, but found no form after it.")

    def _form_signs_in(self, controls: list[dict]) -> bool:
        """An e-mail and a password: the password is never in the list of controls, its label is."""
        here = [el for el in controls if el.get("role") in ("AXStaticText", "AXButton", "AXLink")]
        texts = [name_of(el) for el in here]
        return any(re.fullmatch(r"\W*(?:password|verify new password|confirm password)\W*", t, re.I) for t in texts) and any(_SIGN_IN.fullmatch(t) for t in texts)

    async def _form_fill(self, w: Form, frame: Frame) -> str | None:
        """The next field on the screen that has an answer; the others are noted."""
        fields, controls = await self._fields_now(frame)
        await self._form_dictated(w, fields)
        lines: list[str] = []
        for f in fields:
            if f.key in w.seen:
                continue
            if f.kind == "check":
                w.seen.add(f.key)
                if not f.value and f.key in w.ticks:
                    lines.append(self._click(*_mid(f.el), frame, details.clean_label(f.label)))
                    w.filled.append(f.name)
                    if len(lines) >= 8:
                        break
                    continue
                if not f.value and (f.required or _AGREES.search(f.label)):
                    self._form_missing(w, f, "a box that only you can tick")
                continue
            if f.value.strip():
                w.seen.add(f.key)
                w.kept += 1
                continue
            if f.kind == "text" and _SIGNS.search(f.label) and details.clean_label(f.label).lower() not in (self.form_details or {}):
                w.seen.add(f.key)  # 28 December: their name was typed into "Signature"; only when they gave it for this very box
                self._form_missing(w, f, "yours to sign")
                continue
            value = f.answer(self.form_details or {})
            if not value:
                w.seen.add(f.key)
                self._form_missing(w, f, f.lacks(self.form_details or {}))
                continue
            if w.tried.get(f.key, 0) >= (3 if f.kind == "popup" else 2):
                w.seen.add(f.key)
                self._form_missing(w, f, f"I could not enter {quote(value)}")
                continue
            roof, floor = self._seen(frame)
            if f.el["y"] + f.el["h"] > floor - 0.14 * frame.height and not w.ended:
                break  # a bar at the bottom may lie over it: further down first
            if f.kind == "popup":
                if lines:
                    break  # the boxes above it first
                if f.el["y"] > roof + 0.55 * (floor - roof) and not w.ended and (f.searches or w.tried.get(f.key)) and w.scrolls < SCREENS:
                    w.placed = _places(controls)
                    w.before, w.scrolls, w.stage = frame, w.scrolls + 1, "scrolled"  # its list may open below the screen
                    return self._scroll(int(f.el["y"] - roof - 0.3 * (floor - roof)))
                w.tried[f.key] = w.tried.get(f.key, 0) + 1
                w.open, w.stage, w.before, w.waits = f, "pick", frame, 0  # 23 December: the second long list of a page got no letters
                self._list_was = {_spot(el) for el in await self._controls_now(frame) or []}
                return self._click(*_mid(f.el), frame, details.clean_label(f.label))
            w.tried[f.key] = w.tried.get(f.key, 0) + 1
            w.entered.append(f.key)
            if f.kind == "radio":
                names = [n for n, _ in f.options]
                i = next((i for v in (value, *other_words(value, f.asks or f.label)) if (i := pick_option(v, names)) is not None), None)
                if i is None:
                    w.seen.add(f.key)
                    self._form_missing(w, f, f"{quote(value)} is not one of: {', '.join(names)}")
                    continue
                self._fresh_step()
                lines.append(self._click(*_mid(f.options[i][1]), frame, names[i]))
            else:
                lines += [self._click(*_mid(f.el), frame, details.clean_label(f.label)), f"type {quote(value)}"]
                if f.el.get("role") == "AXTextField" and len(value) < 120:
                    lines.append("press tab")  # else the browser's saved addresses hang over the next box, and take its click
            if len(lines) >= (12 if "press tab" in lines else 8):
                break
        if lines:
            self._fresh_step()
            self._placed = True
            w.before, w.stage = frame, "check"
            return "\n".join(lines)
        for el in controls:
            if el.get("role") in ("AXButton", "AXLink") and _ATTACH.fullmatch(name_of(el)) and _usable(el) and "attach" not in w.seen:
                w.seen.add("attach")
                w.missing["Your resume or another file"] = "attach it yourself"
        w.stage = "down"
        return None

    async def _form_dictated(self, w: Form, fields: list[Field]) -> None:
        """What the user said along with the order, for the fields that are on the screen now: the model says which fact is for
        which field, and only words of the user's own are taken (details.dictated)."""
        order, facts = split_facts(self.task)
        if not form_request(order) and not may_be_form(order) or not facts:  # "name is Hugo Frost, email ...": all of it is facts
            facts = self.task if dictates(self.task) else ""
        new = [f for f in fields if f.key not in w.asked and f.key not in w.seen and not f.value.strip() and f.name] if facts else []
        w.asked |= {f.key for f in new}
        plain = details.plain_facts(facts) if new else {}  # "my name is ..., hugo@example.com": read by rule
        if plain:
            self.form_details = {**(self.form_details or {}), **plain}
        new = [f for f in new if f.kind == "check" or not f.answer(plain)]
        new = [f for f in new if f.kind == "check" and not _AGREES.search(f.label) or f.kind != "check" and not details.is_secret(f.label) and not _SIGNS.search(f.label)]
        if not new:
            return
        rows = "\n".join(f"{i}. {f.name}" + (" (a box to tick: Yes or No)" if f.kind == "check" else f" ({' / '.join(n for n, _ in f.options[:8])})" if f.options else "") for i, f in enumerate(new, 1))
        said = await _ask(self.provider, DICTATED.format(questions=rows, text=facts), None, 60 + 30 * len(new), 15.0, lines=True)
        found = details.dictated(said, facts, [(f.asks.split("|")[0].strip() or f.whole or f.label, "check" if f.kind == "check" else "", [n for n, _ in f.options]) for f in new])
        # 29 December: only a name and an address were said, and "Hugo Example" went into "Favorite vegetable".
        theirs = _words_of(" ".join(v for k, v in plain.items() if re.search(r"name|mail|phone", k)))
        found = {i: v for i, v in found.items() if not theirs or not _words_of(v) <= theirs or _WHO.search(f"{new[i].name} {new[i].asks}")}
        self._log("form_dictated", fields=len(new), found=len(found))
        known = self.form_details if self.form_details is not None else {}
        for i, value in found.items():
            if new[i].kind == "check":
                w.ticks |= {new[i].key} if value == "Yes" else set()
            else:
                if new[i].kind == "popup" or new[i].options:
                    value = for_the_list(value, new[i].name)
                for name in {new[i].asks.split("|")[0], new[i].whole or new[i].label}:
                    if name.strip():
                        known[details.clean_label(name).lower()] = value
        self.form_details = known

    def _form_missing(self, w: Form, f: Field, why: str) -> None:
        label = f.name
        if not label:
            return
        w.missing[label] = why or w.missing.get(label, "")
        w.offers[label] = [n for n, _ in f.options]
        if f.required:
            w.needed.add(label)

    async def _form_check(self, w: Form, frame: Frame) -> str | None:
        """What was typed is there. A word in a box changes the picture too little to wait for that: the boxes tell."""
        until, entered = time.monotonic() + 1.0, set(w.entered)
        w.entered = []
        if w.before is not None and not entered:
            frame = await self._new_frame(w.before, 1.0, self._same_picture)
        while True:
            fields, _ = await self._fields_now(frame)
            here = [f for f in fields if f.key in entered]
            if not entered or len(here) == len(entered) and all(f.value.strip() for f in here) or time.monotonic() >= until or self._stopping():
                break
            await asyncio.sleep(0.12)
            frame = self.ring.newest() or frame
        for f in fields:
            if f.key in w.tried and f.key not in w.seen and f.value.strip():
                w.seen.add(f.key)
                want = f.answer(self.form_details or {})
                if f.kind == "popup" and not any(pick_option(v, [f.value]) == 0 for v in (want, *other_words(want, f.asks or f.label))):
                    self._form_missing(w, f, f"it says {quote(f.value)}, and you gave {quote(want)}")
                    continue
                w.filled.append(f.name)
        w.before, w.stage = None, "fill"
        return None

    async def _form_pick(self, w: Form, frame: Frame) -> str | None:
        """The list of a drop-down is open: the line that is the user's answer."""
        f = w.open
        frame = await self._new_frame(w.before, 1.5, self._same_picture)
        self._reading = None
        controls = await self._controls_now(frame) or []
        value = f.answer(self.form_details or {})
        shown = list_lines(controls, f.el, frame.height, self._list_was)
        names = [name_of(el) for el in shown]
        i = next((i for v in (value, *other_words(value, f.asks or f.label)) if (i := pick_option(v, names)) is not None), None)
        w.before = frame
        if i is not None:
            w.stage = "check"
            return self._click(*_mid(shown[i]), frame, names[i])
        w.stage = "fill"
        ways = other_words(value, f.asks or f.label) or [value]
        if details.kind_of(f.label) == "degree" or details.kind_of(f.label) == "state" and len(value) > 2:
            ways = [value, *ways]  # 23 December: "VA" was typed into a list of whole names, and Virginia was "not in it"
        if f.searches and w.waits == 1:
            w.waits, w.stage = 2, "searched"
            return "press return"
        if w.waits < 1:
            w.waits += 1
            w.stage = "typed"  # a long list: its first letters bring the line up
            return f"type {quote(ways[min(w.tried.get(f.key, 1), len(ways)) - 1])}"
        w.waits = 0
        if not shown:  # the list cannot be read: the letters typed have moved to its line, and the check reads the box
            w.stage = "check"
            return "press return"
        if details.kind_of(f.label) == "state" and w.tried.get(f.key, 1) < len(ways):
            self._fresh_step()
            return "press escape"  # and once more with the other way to write it
        w.seen.add(f.key)
        self._form_missing(w, f, f"{quote(value)} is not in its list" + (f": {', '.join(names[:6])}" if 0 < len(names) <= 12 else ""))
        self._fresh_step()
        return "press escape"

    async def _form_searched(self, w: Form, frame: Frame) -> str | None:
        """The results are there after a while. One that fits all alone, some pages pick by themselves."""
        f, frame = w.open, await self._new_frame(w.before, 1.5, self._same_picture)
        value = f.answer(self.form_details or {})
        w.waits, names = 0, []
        for _ in range(7):
            fields, controls = await self._fields_now(frame)
            if any(x.key == f.key and x.value for x in fields):
                w.before, w.stage = None, "check"
                return None
            shown = list_lines(controls, f.el, frame.height, self._list_was)
            names = [name_of(el) for el in shown]
            i = next((i for v in (value, *other_words(value, f.asks or f.label)) if (i := pick_option(v, names)) is not None), None)
            if i is not None:
                w.before, w.stage = frame, "check"
                return self._click(*_mid(shown[i]), frame, names[i])
            if any(re.match(r"\W*no (?:items|results|matches|options)", n, re.I) for n in names):
                break
            await self.ring.wait_for(lambda g, seq=frame.seq: g.seq > seq, 0.7)
            frame = self.ring.newest() or frame
        w.before, w.stage = frame, "fill"
        if w.tried.get(f.key, 0) >= 3 or w.tried.get(f.key, 0) > len(other_words(value, f.asks or f.label)):
            w.seen.add(f.key)
            self._form_missing(w, f, f"{quote(value)} is not in its list" + (f": {', '.join(names[:6])}" if 0 < len(names) <= 12 else ""))
        self._fresh_step()
        return "press escape"

    async def _form_typed(self, w: Form, frame: Frame) -> str | None:
        w.stage = "pick"
        return None

    async def _form_down(self, w: Form, frame: Frame) -> str | None:
        if w.ended or w.scrolls >= SCREENS:
            # 22 December: of two answers in one sentence the one whose field was above was dropped, and nobody said so.
            if self._form_unplaced(w.filled) and not w.rewound and not w.pages and w.scrolls < SCREENS:
                w.rewound, w.ended, w.scrolls, w.before, w.stage = True, False, w.scrolls + 1, frame, "scrolled"
                w.placed = set()
                return self._scroll(-20000)  # its field may be above
            w.stage = "onwards"
            return None
        w.placed = _places((await self._fields_now(frame))[1])
        w.before, w.scrolls, w.stage = frame, w.scrolls + 1, "scrolled"
        return self._scroll(self._stride(560))

    async def _form_scrolled(self, w: Form, frame: Frame) -> str | None:
        # 22 December: a white form is so empty that the next screen of it passed for the same picture, and half of it was
        # left out. What stands where says it better.
        until = time.monotonic() + 1.2
        while True:
            now = _places((await self._fields_now(frame))[1])
            if now and now != w.placed or time.monotonic() >= until or self._stopping():
                break
            await asyncio.sleep(0.15)
            frame = self.ring.newest() or frame
        w.ended = now == w.placed if now and w.placed else bool(w.placed) and self._same_picture(w.before, frame)
        w.stage = "fill"
        return None

    async def _form_onwards(self, w: Form, frame: Frame) -> str | None:
        """To the next page, when nothing that the form insists on is open."""
        fields, controls = await self._fields_now(frame)
        if w.needed and not self.form_skips:
            return self._form_over(w, "")
        hit = self._form_button(controls, _ONWARDS, frame)
        if hit is None or w.pages >= PAGES:
            sends = self._form_button(controls, _SENDS, frame)
            return self._form_over(w, f"The last step, {quote(sends[2])}, is yours: read it over first." if sends else "")
        w.was = {f.key for f in fields}
        w.said = {_text(el) for el in controls if el.get("role") == "AXStaticText"}
        w.before, w.pages, w.stage, w.waits = frame, w.pages + 1, "arrived", 0
        return self._click(*hit[:2], frame, hit[2])

    async def _form_arrived(self, w: Form, frame: Frame) -> str | None:
        frame = await self._new_frame(w.before, 5.0, self._same_picture)
        fields, controls = await self._fields_now(frame)
        texts = [_text(el) for el in controls if el.get("role") == "AXStaticText"]
        if any(re.search(r"\berrors? found\b|\bis required and must\b|\bplease (?:correct|fix)\b", t, re.I) for t in texts):
            said = [m[1].strip() for t in texts if (m := re.search(r"(?:the )?field (.+?) is required", t, re.I))]
            for label in said:
                w.missing.setdefault(details.clean_label(label), "")
            return self._form_over(w, "The page says that something is still missing." if not said else "")
        # A page that refuses may go up to its top and show other fields than before: all of them were looked at already.
        now = {f.key for f in fields}
        if fields and (now == w.was or now <= w.was | w.seen) and not self._form_moved_on(w, texts):
            # 22 December: a page that wanted a number nobody gave got "Save & Continue" ten times.
            if w.waits < 2:
                w.waits += 1
                await self.ring.wait_for(lambda g, seq=frame.seq: g.seq > seq, 1.5)
                return None
            for f in fields:
                if f.required and not f.value.strip() and f.kind != "check":
                    self._form_missing(w, f, w.missing.get(details.clean_label(f.label), ""))
            w.filled = [k for k in w.filled if not any(f.name == k and f.required and not f.value.strip() for f in fields)]
            why = next((t for t in texts if len(t) < 200 and _COMPLAINS.search(t) and t not in w.said), "")
            return self._form_over(w, "The page does not go on" + (f": {quote(why)}" if why else ". Something on it is still missing."))
        if self._form_signs_in(controls):
            return self._form_over(w, "The page wants you to sign in or to make an account. I leave passwords to you. When you are in, say: go on.")
        if not fields and not self._form_button(controls, _ONWARDS, frame) and not self._form_button(controls, _SENDS, frame) and w.waits < 4:
            w.waits += 1
            await self.ring.wait_for(lambda g, seq=frame.seq: g.seq > seq, 1.5)
            return None
        w.seen, w.tried, w.ended, w.scrolls, w.waits = set(), {}, False, 0, 0
        w.stage = "fill"
        return None

    def _form_unplaced(self, names) -> list[str]:
        """What they just said, and none of these fields took."""
        placed = {t for f in names for t in (f.lower(), details.kind_of(f))}
        if {"first name", "last name"} & placed:
            placed.add("full name")  # it went into those two
        return [k for k in self.form_answers if k not in placed]

    def _form_moved_on(self, w: Form, texts: list[str]) -> bool:
        """Two pages with the same fields ("Reference 1", "Reference 2"): another "Step 2 of 4", and no complaint."""
        new = [t for t in texts if t not in w.said]
        return any(re.search(r"\b(?:step|page|section|part)\s*\d", t, re.I) for t in new) and not any(_COMPLAINS.search(t) for t in new)

    def _form_over(self, w: Form, end: str) -> str:
        w.stage = "over"
        rows = []
        if w.filled:
            w.filled = list(dict.fromkeys(w.filled))
            rows.append(f"I filled in {len(w.filled)} field{'s' if len(w.filled) != 1 else ''}: {', '.join(w.filled)}.")
        elif w.kept:
            rows.append("The fields that I have your details for were filled in already.")
        # A Social Security number does not belong in a text file or in what is said aloud.
        secret = [k for k in w.missing if details.is_secret(k) and not w.missing[k]]
        need = [k for k in w.missing if k not in secret and (k in w.needed or w.missing[k])]
        rest = [k for k in w.missing if k not in need and k not in secret]
        if need:
            rows.append("These need you:\n" + "\n".join(f"- {k}" + (f" ({w.missing[k]})" if w.missing[k] else "") for k in need))
        if rest:
            rows.append(f"Left empty, because I have nothing for {'them' if len(rest) != 1 else 'it'}: {', '.join(rest[:12])}.")
        if secret:
            rows.append(f"Type {'these' if len(secret) != 1 else 'this'} in yourself: {', '.join(secret)}.")
        if any(not w.missing[k] for k in (*need, *rest)):
            rows.append(f"Tell me, such as: my phone number is 555 0100. Or write it once in {self.details_file}, and I use it from then on." if self.details_file else "Tell me, such as: my phone number is 555 0100.")
        later = {k: v for k, v in self.form_answers.items() if k in details.LATER and not any(details.kind_of(f) == k for f in w.filled)}
        if later:
            rows.append(f"Not asked here. I keep it for the page that asks: {', '.join(f'{k} ({v})' for k, v in later.items())}.")
        nowhere = [k for k in self._form_unplaced((*w.filled, *w.missing)) if k not in later]
        if nowhere:
            rows.append(f"I see no field here for {' or '.join(quote(k) for k in nowhere[:3])}.")
        if end:
            rows.append(end)
        said = "\n\n".join(rows) or "There was nothing for me to fill in here."
        self.answer = ""
        return f"answer {quote(said)}\ndone {quote(f'Filled in {len(w.filled)} fields' if w.filled else 'The form needs you')}"
