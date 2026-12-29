"""A whole application, with the Simplify add-on's help: "apply to this internship with help from Simplify".

Simplify fills in what it knows; this part waits until it is done, then makes every field say what the user's own file
says (details.py): the right resume, the address, the questions. It goes on page by page and sends the application, if
the file says that it may. What nobody gave an answer for is asked, once: the answer goes into the file.

An account that the site wants is made by Simplify, which also keeps the password: none is ever seen or typed here. The
mail that confirms the account is opened in the user's own mailbox, and only a link to the site of this application is
followed. "Verify you are human" is the user's.

It reads as one script from top to bottom. `do` hands lines to the loop and goes on with the next screen; everything is
read through Accessibility, and no model is asked.
"""

from __future__ import annotations

import asyncio
import re
import sys
import time
from contextlib import suppress
from dataclasses import dataclass, field, replace
from pathlib import Path
from urllib.parse import urlsplit

from .. import details
from ..commands import NORM1000, quote
from ..live.resolve import TEXT_ROLES
from ..types import Frame
from . import anyform, forms, mail_check, sight
from .aim import _usable
from .cards import name_of
from .choices import by_meaning, by_what_they_are, office, offices_in, plain_question, says_itself, wants_office, yes_or_no
from .forms import _AGREES, _BY_HAND, _COMPLAINS, _ONWARDS, _SENDS, _STARTS, Field, Form, _above, _text, other_words, pick_option
from .declare import Declarations
from .history import WorkHistory
from .sheet import _mid, _same_row, _spot, is_on, without_tabs
from .stages import Stages, say_stage

TURNS, LONGEST_S = 1500, 2700.0
AUTOFILL_S, QUIET_S = 150.0, 3.0  # the longest that Simplify may take; how long nothing changes once it is done
TOGETHER = 8  # boxes in one reply
# Never typed together with others: what takes a list, a calendar or a secret, by its words.
_ASIDE = re.compile(r"\b(?:date|mm ?/|yyyy|search|select|location|city|school|university|password|passcode|security code|verification)\b", re.I)
FRESH_S = 0.5  # for so long a reading of the page serves once more, when nothing was done since (`look`)
REVIEW_S = 1.2  # ... on a page that has nothing to fill in, only the last button
STALE_S = 5.0  # ... when its panel still says what it said of the page before: only the fields tell that it is at work
SEEN_DONE_S = 1.5  # ... when it was seen at work, and then said so: that is no "complete" of the page before
PULLS = {"Zen": 0.35, "Firefox": 0.35}  # how far a page goes for one pixel of the wheel; what is measured is kept here
MAIL_S, HUMAN_S = 180.0, 150.0
# How long the open inbox is watched before the other places are looked at, how long each, and when it is loaded anew, once
ELSEWHERE_S, THERE_S, RELOAD_S = 40.0, 6.0, 90.0
PAGES, WALKS, SCREENS = 25, 4, 45
_INPUTS = frozenset({"AXTextField", "AXTextArea", "AXComboBox", "AXCheckBox", "AXRadioButton", "AXPopUpButton", "AXSearchField", "AXSlider"})
_WORKDAY = ("My Information", "My Experience", "Application Questions", "Voluntary Disclosures", "Self Identify", "Review")

# ------------------------------------------------------------------ what the user says
_NAME = r"\bs[iy]m(?:pl[iey]*f(?:y|ies|ied|ie|i)|ply ?f(?:y|i|ie)|ple ?fy|ple ?fi|pli ?fy)\b"
_APPLYING = re.compile(
    r"\b(?:appl(?:y|ying|ication|ications|ied)|submi\w+|fill\w*|complete|finish|do|start|begin|run|used?|using|handle|send|deliver|claim|secure|populate|execute|engage|invoke|deploy|harness|dispatch|transmit|commence|launch|process|knock out|autofill|auto-fill|sign me up|go for|get (?:me )?(?:in|this))\b", re.I)  # fmt: skip
_A_JOB = re.compile(r"\b(?:appl(?:y|ying|ied|ication|ications)|submission|portal|blanks|boxes|details|here|internships?|intern|jobs?|positions?|roles?|openings?|vacanc(?:y|ies)|candidacy|filing|process|fields|data entry|post|co-?op|postings?|forms?|one|this|it|listing|gig|page|program)\b", re.I)
_NOT_THIS = re.compile(
    r"^\W*(?:is|does|was|are)\b|\b(?:what(?:'s| is| does)|who|how (?:do|does|can|to|much)|why|install|uninstall|remove|delete|update|log ?(?:in|out)|sign (?:in|out) (?:to|of|from)|open simplify|simplify (?:the|this|my|that|these|an?) (?:\w+ ){0,2}?"
    r"(?:equation|expression|fraction|text|paragraph|sentence|essay|code|math|problem|answer|email|note|explanation|language|radical|formula|resume|wording|page|article|polynomial)|don'?t (?:apply|use|submit|start|fill)|do not (?:apply|use|submit|start|fill)|without (?:the )?simplify|\b(?:not|never|\w+n'?t) (?:\w+ ){0,2}?(?:apply|use|using|used|run|let|want|need|open|start) (?:the )?simplify|not (?:use|using) simplify|turn (?:on|off)|disable|enable|search|google|look up|cancel|stop)\b", re.I)  # fmt: skip


_ABROAD = re.compile(r"\b(?:canada|ontario|toronto|vancouver|montreal|quebec|mexico city|united kingdom|\bUK\b|london|england|scotland|ireland|dublin|germany|berlin|munich|france|paris|spain|madrid|barcelona|italy|milan|netherlands|amsterdam|belgium|switzerland|zurich|sweden|stockholm|denmark|copenhagen|norway|finland|poland|warsaw|krakow|serbia|belgrade|romania|israel|tel aviv|india|bangalore|bengaluru|hyderabad|mumbai|singapore|hong kong|china|shanghai|beijing|taiwan|taipei|japan|tokyo|korea|seoul|australia|sydney|melbourne|brazil|s[aã]o paulo|argentina|dubai)\b", re.I)
_AT_HOME = re.compile(r"\bunited states\b|\bU\.?S\.?A?\b|, (?:A[KLRZ]|C[AOT]|D[CE]|FL|GA|HI|I[ADLN]|K[SY]|LA|M[ADEINOST]|N[CDEHJMVY]|O[HKR]|PA|RI|S[CD]|T[NX]|UT|V[AT]|W[AIVY])\b|\bnew york\b|\bsan francisco\b")


def with_simplify(task: str) -> bool:
    """ "Apply to this internship with help from Simplify"."""
    said = task.replace("\u2019", "'")
    m = re.search(_NAME, said, re.I)
    if m is None or len(said) > 400 or _NOT_THIS.search(said):
        return False
    if re.fullmatch(r"(?:\W*(?:go ahead and|please|just|now|ok(?:ay)?|can you|could you))*\W*(?:use|run|start)\W*(?:to (?:submit|apply))?(?: (?:here|now|please))*\W*", said[: m.start()] + said[m.end() :], re.I):
        return True
    rest = said[: m.start()] + " " + said[m.end() :]
    return _APPLYING.search(rest) is not None and _A_JOB.search(rest) is not None


def for_a_job(task: str) -> bool:
    """ "Apply to this", "fill out this application", without a word of Simplify."""
    said = " ".join(re.sub(rf"\b(?:without|no|not with|don'?t use|not using) (?:the |any )?(?:help (?:from|of) )?{_NAME}", " ", task.replace("\u2019", "'"), flags=re.I).split())
    return forms.form_request(said) and _NOT_THIS.search(said) is None and re.search(r"\b(?:appl(?:y|ying|ication|ications)|internships?|jobs?|positions?|roles?)\b", said, re.I) is not None


# ------------------------------------------------------------------ the add-on's panel
_TABS = ("Autofill", "Resume Score", "Profile")
_BUSY = re.compile(r"\b(?:scanning this page|autofilling this page|generating answers|detecting questions|creating account|signing in\.|preparing|still running|simplify is autofilling)", re.I)
_DONE = re.compile(r"autofill complete|\bcompleted!|autofill finished|left blank", re.I)
_FILL = re.compile(r"\W*(?:autofill this page|run autofill again|continue filling|autofill (?:application|now)|autofill with simplify)\W*", re.I)
_BEGIN = re.compile(r"\W*(?:start application|continue to apply)\W*", re.I)
_SKILLS = re.compile(r"\W*autofill [1-9]\d* skills?\W*", re.I)  # "Action Needed! Review skills": it waits for a press
_ACCOUNT = re.compile(r"\W*(?:create account (?:&|and) autofill)\W*", re.I)
_ENTER = re.compile(r"\W*(?:sign in (?:&|and) autofill)\W*", re.I)
_LOGGED_OUT = re.compile(r"\b(?:log in to autofill|sign in to simplify|log in to upload)\b", re.I)
_COUNT = re.compile(r"Required\s*\(\s*(\d+)\s*of\s*(\d+)\s*filled\s*\)", re.I)  # each piece may be a text of its own
_ON_PAGE = re.compile(r"\W*(?:generate with ai|autofill with simplify|autofill my application|autofill with \w+|open and autofill with simplify|apply with \w+)\W*", re.I)


@dataclass
class Panel:
    """Simplify's column at the side of the page."""

    items: list[dict] = field(default_factory=list)

    @property
    def said(self) -> str:
        rows = sorted((el for el in self.items if el.get("role") == "AXStaticText" and _text(el)), key=lambda t: (t["y"] // 8, t["x"]))
        return " ".join(_text(t) for t in rows)

    def button(self, names: re.Pattern) -> dict | None:
        return next((el for el in self.items if el.get("role") in ("AXButton", "AXLink") and _usable(el) and names.fullmatch(name_of({**el, "value": ""}))), None)

    def job(self) -> tuple[str, str]:
        """The job and the company, as its card names them: "Intern, Data & AI", "Clearwater House \u00b7 Posted on ..."."""
        card = self.button(re.compile(r"Job details", re.I))
        rows = sorted((t for t in self.items if card and t.get("role") == "AXStaticText" and _text(t) and card["y"] <= _mid(t)[1] < card["y"] + card["h"]), key=lambda t: (t["y"], t["x"]))
        if len(rows) < 2:  # without that button: "Lumen Capital \u00b7 Confirmed live in the last 24 hours", and the job over it
            said = sorted((t for t in self.items if t.get("role") == "AXStaticText" and _text(t)), key=lambda t: (t["y"], t["x"]))
            i = next((i for i, t in enumerate(said) if re.search(r"\S \u00b7 (?:confirmed|posted|live)\b", _text(t), re.I)), 0)
            return (_text(said[i - 1]).replace("&amp;", "&"), _text(said[i]).split(" \u00b7 ")[0].strip()) if i else ("", "")
        return _text(rows[0]).replace("&amp;", "&"), re.split(r" \u00b7 | \u2022 | - Posted", _text(rows[1]))[0].strip()

    @property
    def done(self) -> bool:
        return _DONE.search(self.said) is not None

    @property
    def busy(self) -> bool:
        return not self.done and _BUSY.search(self.said) is not None

    @property
    def counts(self) -> tuple[int, int] | None:
        m = _COUNT.search(self.said)
        return (int(m[1]), int(m[2])) if m else None


def aside(controls: list[dict]) -> tuple[list[dict], Panel]:
    """The page's controls, and those of the panel. Its tabs in one row say where it is."""
    here = [el for el in controls if all(isinstance(el.get(k), int) for k in ("x", "y", "w", "h"))]
    tabs = {n: el for el in here if el.get("role") in ("AXButton", "AXRadioButton") and (n := re.sub(r"^\W+|\W+$", "", name_of({**el, "value": ""}))) in _TABS}
    if len(tabs) < 2 or len({_mid(el)[1] // 12 for el in tabs.values()}) > 2:
        # Without its panel it still puts its own buttons into the page.
        return [el for el in controls if not (el.get("role") == "AXButton" and re.fullmatch(r"\W*(?:generate with ai|simplify)\W*", name_of({**el, "value": ""}), re.I))], Panel()
    left, top = min(el["x"] for el in tabs.values()) - 24, min(el["y"] for el in tabs.values()) - 90
    inside = lambda el: _mid(el)[0] >= left and _mid(el)[1] >= top and el.get("layer") not in ("menu", "popover")  # noqa: E731
    panel = [el for el in here if inside(el)]
    spots = {id(el) for el in panel}
    return [el for el in controls if id(el) not in spots and not (el.get("role") == "AXButton" and _ON_PAGE.fullmatch(name_of({**el, "value": ""})))], Panel(panel)


# ------------------------------------------------------------------ what a page says
# 25 December: the newsletter at the foot of a company's page has a box for a mail address and the button "Continue". It was
# the lowest button that goes on, so the address was asked for and typed there, and it was pressed.
_NEWS = re.compile(
    r"\bnews ?letters?\b|\b(?:un)?subscrib(?:e|ing)\b|\bmailing list\b|\bmarketing (?:communications?|e-?mails?|messages?)\b|\bstay (?:in the loop|in touch|up[ -]to[ -]date|informed|updated|connected)\b"
    r"|\b(?:insights|news|tips|stories|updates|offers)\b.{0,40}\b(?:from|inbox|insights|updates|news)\b|\bjob alerts?\b", re.I)  # fmt: skip
_IS_LAST = re.compile(r"\b(?:submit|send|finish|complete)\b", re.I)  # not "Apply" or "Sign up", which may begin something


def without_newsletter(controls: list[dict]) -> list[dict]:
    """The controls without those of a newsletter, and without the boxes and "Continue" buttons under the button that sends
    the application. Texts, links and boxes to tick stay: "I'm not a robot" may stand there."""
    here = [el for el in aside(controls)[0] if not el.get("layer") and all(isinstance(el.get(k), int) for k in ("x", "y", "w", "h"))]
    boxes = [el for el in here if el.get("role") in (*forms.BOXES, "AXSearchField", "AXPopUpButton")]
    buttons = [el for el in here if el.get("role") == "AXButton"]
    if not boxes:
        return controls
    called = lambda el: name_of({**el, "value": ""})  # noqa: E731
    news = [el for el in here if el.get("role") == "AXStaticText" and _NEWS.search(_text(el))]
    goes = [el for el in buttons if _ONWARDS.fullmatch(called(el)) or _SENDS.fullmatch(called(el))]
    off: set[int] = set()
    for box in boxes:
        foot = box["y"] + box["h"]
        if box.get("role") == "AXPopUpButton" or not any(-140 < t["y"] - foot < 140 and t["x"] < box["x"] + box["w"] and box["x"] < t["x"] + t["w"] for t in news):
            continue
        beside = [el for el in buttons if el["y"] < foot and box["y"] < el["y"] + el["h"] and -8 <= el["x"] - box["x"] - box["w"] < 60]
        if not beside and any(g["y"] + g["h"] < box["y"] and any(b["y"] < g["y"] for b in boxes) for g in goes):  # after a form that has its own button
            beside = [el for el in buttons if -4 <= el["y"] - foot < 60 and el["x"] < box["x"] + box["w"] and box["x"] < el["x"] + el["w"]]
        if beside:
            off |= {id(box), *map(id, beside)}
    boxes = [el for el in boxes if id(el) not in off]
    last = max((el for el in goes if id(el) not in off and _IS_LAST.search(called(el))), key=lambda el: el["y"], default=None)
    if last is not None:
        end = last["y"] + last["h"]
        under, over = [el for el in boxes if el["y"] >= end], sum(el["y"] < last["y"] for el in boxes)
        if over >= 2 and len(under) <= min(3, over) and not any(el.get("required") or forms._REQUIRED.search(called(el)) for el in under):
            off |= {id(el) for el in (*under, *goes) if el["y"] >= end}
    return [el for el in controls if id(el) not in off] if off else controls


_SENT = re.compile(
    r"\b(?:application (?:was |has been |is )?(?:successfully )?(?:submitted|sent|received|complete)|thank(?:s| you) (?:so much )?for (?:applying|your (?:application|interest in (?:joining|applying))|submitting)|(?:you have |you've )?successfully (?:applied|submitted)"
    r"|(?:we(?:'ve| have)? |has been )received your application|your application (?:has been|was) (?:successfully )?(?:submitted|sent|received)|you(?:'ve| have) applied)\b", re.I)  # fmt: skip
_HUMAN = re.compile(r"^\W*verifying(?: you are human)?\W*$|\b(?:verify (?:that )?you are (?:a )?human|i'?m not a robot|are you (?:a )?human|human verification|security check|press (?:and|&) hold|complete the captcha|select all (?:images|squares))\b", re.I | re.M)
_CONFIRM_MAIL = re.compile(
    r"\b(?:verify your (?:account|e-?mail)|(?:check|confirm) your e-?mail|(?:verification|confirmation|activation) (?:e-?mail|link)|e-?mail (?:has been |was )?sent|sent (?:you )?an? (?:e-?mail|link)|activate your account)\b", re.I)  # fmt: skip
_CODE = re.compile(r"\b(?:verification|security|confirmation|one-?time|\d-(?:digit|character)) code\b|\benter the code\b", re.I)
_ASKS_CODE = re.compile(r"\W*(?:e-?mail|send|get)(?: me)?(?: an?| the| my)?(?: (?:verification|security|confirmation|one-?time|new))? code\W*", re.I)
_CHECKS_CODE = re.compile(r"\W*(?:submit|verify|confirm|check|enter)(?: (?:my |the |your )?(?:verification )?(?:code|e-?mail(?: address)?|account))\W*|\W*(?:verify|confirm)\W*", re.I)
_CODE_MAIL = re.compile(r"\b(?:verification|security|confirmation|one-?time|\d-digit) (?:code|passcode|pin)\b|\bcode\b.{0,30}\bapplication\b|\bverify(?:ing)? your (?:e-?mail|identity)\b|\bcode (?:is|to verify)\b", re.I)
_REFUSED = re.compile(r"\b(?:wrong (?:e-?mail|user ?name) or password|incorrect password|invalid (?:e-?mail|user ?name|password|credentials)|account (?:might be|is|has been) locked)\b", re.I)
_EXISTS = re.compile(r"\b(?:already (?:exists|in use|registered|taken|been used)|account exists)\b", re.I)  # not "Already have an account? Sign In"
# Words of an address that say nothing about whose it is: every company's mail comes from the same address at Workday.
_ANYBODY = re.compile(r"^\d+$|^enus$|^(?:my)?(?:workday|greenhouse|rippling|lever|ashby\w*|icims|smartrecruiters|taleo|oracle\w*|jobvite|successfactors|paycom|paylocity|paychex|dayforce|bamboohr|ultipro)|^(?:jobs?|careers?|apply|application|boards?|external|internal|manually|applymanually|login|signin|candidate|recruiting|hiring|talent|company|intern(?:ship)?s?|students?|localhost|http)$|careers?site$")
_MAKES = re.compile(r"\W*(?:create (?:an )?account|register|sign up)\W*", re.I)
_GOES_IN = re.compile(r"\W*(?:sign ?in|log ?in)\W*", re.I)
_RESEND = re.compile(r"\W*(?:re-?send|send (?:it |the (?:e-?mail|link) )?again|request (?:a )?new)\b.{0,40}", re.I)
_PASSWORD = re.compile(r"\W*(?:password|verify new password|confirm password|new password)\W*", re.I)
_MORE_STARTS = re.compile(r"\W*(?:apply (?:to|for) (?:this )?(?:job|role|position|internship)|apply on company (?:site|website)|i'?m interested|continue with(?: my)? base resume|continue without (?:a )?cover letter|apply manually|start (?:your|my|new)? ?application|autofill with resume)\W*", re.I)
_KEEPS_JOB = re.compile(r"\W*(?:(?:un)?save(?:d)?|bookmark(?:ed)?|favou?rite|like|follow)(?: (?:this )?(?:job|role|position|internship|company))?\W*", re.I)  # on the page of a job
# 24 December, the owner's recording: a board that puts its own steps between the job and the company's site. "Apply now",
# "Continue with base resume", "Continue without a cover letter", "Apply manually", and then Workday in a new tab.
_BOARD = re.compile(r"(?:^|\.)internships\.com$", re.I)
# 25 December, the job board of an investor: "Apply now" opens a window that no part of the page calls one. "Submit and go to
# application" would show the user's profile to 414 companies; the link under it only goes on.
_TO_FORM = re.compile(
    r"\W*(?:(?:no,? ?(?:thanks|thank you)|not now|maybe later|skip(?: (?:this|for now|this step))?)\W*(?:and |just )?)?(?:(?:take|bring|send) me to|(?:go|continue|proceed)(?: straight| directly)? to)(?: the| my)? (?:application(?: (?:form|page|site))?|(?:company|employer)(?:'s)? (?:web)?(?:site|page))\W*"
    r"|\W*(?:no,? ?(?:thanks|thank you)|not now|skip(?: this)?)\W+(?:and |just )?(?:continue|proceed|apply(?: now| directly)?|go)(?: to(?: the| my)? application)?\W*", re.I)  # fmt: skip
_BETWEEN = (
    re.compile(r"\W*continue with(?: my| your)? (?:base|original|own|current) r(?:e|\u00e9)sum(?:e|\u00e9)\W*", re.I),
    re.compile(r"\W*continue without (?:a |the )?(?:drafted )?cover letter\W*", re.I),
    _TO_FORM,
)  # never the tailored resume, the drafted letter or "Apply for me"
PAGE_S = 5  # how long a page without a job or a form may be on its way, before the request goes to the model
BETWEEN_S = 90  # it writes a resume and a letter first, and its buttons are grey for that long
_STEP = re.compile(r"(?:current )?step \d+ of \d+.*", re.I)
# A window with an application laid over the page of the job (`over`), and not one that asks about cookies.
_IN_APPLICATION = re.compile(r"\bstep \d+ of \d+\b|\b(?:your|this|the|job) application\b|\bresume\b|\bcurriculum vitae\b|\bfirst name\b|\bapply(?:ing)? (?:for|to|with)\b", re.I)
_ACCEPTS = re.compile(r"\W*(?:i (?:have read and )?(?:accept|agree)(?: (?:and|&) continue)?|(?:accept|agree)(?: (?:and|&) (?:continue|proceed)| (?:the )?terms)?)\W*", re.I)
_TERMS = re.compile(r"\bprivacy\b|\bterms (?:of (?:use|service)|(?:and|&) conditions)\b", re.I)
# What signs away more than that is asked about by itself (the owner, 24 and 25 December).
_SIGNS_AWAY = re.compile(
    r"\barbitrat\w*|\bclass action|\bwaiv(?:e|er|ing)\b|\bbackground (?:check|investigation|screening)s?\b|\b(?:credit|consumer) (?:check|report)s?\b|\bdrug (?:test|screen)\w*|(?-i:\bAI\b)|\bartificial intelligence\b"
    r"|\btext messag\w*|\bsms\b|\bnon-?compete\b", re.I)  # fmt: skip
_REVIEW = re.compile(r"\W*(?:review(?: (?:application|and submit))?|continue to (?:review|next step)|save|next step)\W*", re.I)
UNATTACHED = "I could not attach it"
_FILE = re.compile(r"[^/\\\n]{1,120}\.(?:pdf|docx?|rtf|txt|pages)\b", re.I)
_RESUME = re.compile(r"\W*(?:(?:upload |attach |your |my |an? )*(?:resume|r\u00e9sum\u00e9|cv|curriculum vitae)\b.{0,24}|drop (?:or select|your resume).*)", re.I)
_OTHER_FILE = re.compile(r"\W*(?:cover letter|transcript|portfolio|writing sample|(?:other|additional|supporting) (?:files?|documents?|attachments?)|photo).{0,24}", re.I)
# 25 December, an Ashby form: "Autofill from resume" with "Upload file" stands over the form, and the place of the resume
# further down. What is put in there shows up below, so it was put in there four times.
_READS_IT = re.compile(r"\bauto-?\s?fill|\bpre-?fill|\bpars(?:e|ing)\b", re.I)
_PUTS_FILE = re.compile(r"\W*(?:select (?:a )?files?|choose (?:a )?files?|upload(?: (?:a |your )?(?:file|resume|r\u00e9sum\u00e9|cv|resume/cv))?|attach(?: (?:a |your )?(?:file|resume|r\u00e9sum\u00e9|cv|resume/cv))?|browse(?: files?)?|add (?:a )?(?:file|resume)|replace(?: (?:file|resume))?|drop or select.*|from device)\W*", re.I)
_TAKES_ANOTHER = re.compile(r"\W*(?:upload|attach) (?:a |your )?(?:cover letter|transcript|portfolio|writing sample|document|attachment|photo)\W*", re.I)
_TAKES_OFF = re.compile(r"\b(?:remove|delete|clear|trash|discard|x)\b|^[\u00d7\u2715\u2716]$", re.I)
_LOADING = re.compile(r"\b(?:parsing|uploading|processing|analy[sz]ing) (?:the |your )?(?:r\u00e9sum\u00e9|resume|file|document)?|\buploading\b", re.I)
_JOB_WORDS = re.compile(r"\b(?:intern(?:ship)?s?|engineer\w*|developer|analyst|assistant|associate|designer|co-?op|specialist|manager|editor|scientist|technician|coordinator|producer|summer 20\d\d)\b", re.I)
_APPLIED = re.compile(r"\bappl(?:y|ied) (?:to|at|with|for|here)\b.*\b(?:before|previously|in the past|already|ever)\b|\b(?:ever|previously|already) applied\b", re.I)
_ABOUT_THEM = re.compile(r"\b(?:why (?:do|are|would|did) you|why (?:us|this|our)|what (?:interests|excites|attracts|draws|motivates|appeals)|what do you know about|interested in (?:working|joining|this|our))\b", re.I)


def last_of_title(title: str) -> str:
    """The company at the end of a title: "Summer Intern in Lakewood, NJ - Clearwater House \u2014 Little Zen"."""
    parts = [p.strip() for p in re.split(r" [-|\u2014\u2013] ", title)]
    parts = [p for p in parts if p and not re.fullmatch(r"(?:Little )?Zen(?: Browser)?|Mozilla Firefox|Firefox|Google Chrome|Safari|Helium|Private Browsing", p)]
    return parts[-1] if len(parts) > 1 and len(parts[-1]) < 70 and not _JOB_WORDS.search(parts[-1]) else ""


def job_title(texts: list[dict], title: str = "") -> str:
    """The name of the job: the largest line on the page that sounds like one, else what the window's title says."""
    lines = [t for t in texts if 4 < len(_text(t)) <= 110 and _JOB_WORDS.search(_text(t)) and t["h"] >= 18]
    best = max(lines, key=lambda t: (t["h"], -t["y"]), default=None)
    return _text(best) if best is not None and best["h"] >= 22 else title if _JOB_WORDS.search(title) else _text(best) if best else title


_AT_THEM = re.compile(
    r"(\b(?:employed|hired|contracted|engaged) (?:by|at|with)|\bappl(?:y|ied) (?:to|at|with|for)|\bwork(?:ed|ing)? (?:for|at)|\binterviewed (?:at|with)|\b(?:relatives?|family(?: members?)?|friends?|anyone|someone) (?:at|in|who works? (?:at|for)|working (?:at|for)))"
    r" (?!this|our|the (?:company|firm)|us\b|any)((?:[A-Z&][\w&.'-]*,? ?){1,6})(?=[ ?.,(]|$)")  # fmt: skip


def in_part(question: str, company: str) -> str:
    """ "The Harbor Office or HOB", of the Harbor Office of Lakewood and Springfield, is this company, too."""
    whole = re.sub(r"^the ", "", company.strip(), flags=re.I)
    short = re.split(r" of | \(|,", whole)[0]
    names = [re.escape(n) for n in dict.fromkeys((whole, short)) if len(n) > 2 and (n == whole or " " in n)]
    return re.sub(rf"\b(?:[Tt]he )?(?:{'|'.join(names)})\b(?:'s)?(?: (?:or|and) [A-Z][\w&.-]+(?=\W*(?:$|[?.*])))?", "this company", question) if names else question


def nameless(question: str, company: str) -> str:
    """ "Have you applied to Clearwater House before?" is "Have you applied to this company before?" in the user's file."""
    question = in_part(question, company)
    out = re.sub(rf"\b{re.escape(company)}\b(?:'s)?", "this company", question, flags=re.I) if len(company) > 2 else question
    return re.sub(r"\bthis company(?:,? (?:inc|llc|ltd|corp|co)\b\.?)?", "this company", _AT_THEM.sub(r"\1 this company ", out), flags=re.I).replace("company  ", "company ").replace("company ?", "company?").strip()


_NOT_WHETHER = re.compile(r"\W*(?:if|when|which|what|how|why|where|who|please (?:list|describe|explain))\b", re.I)
_LATELY = re.compile(r"\b(?:last|past|within|since|recent\w*|this)\b.{0,30}\b(?:days?|weeks?|months?|years?|20\d\d)\b", re.I)


def about_applying(question: str, company: str = "") -> bool:
    """Whether they applied to this company before. No line for all companies can say that. 24 December: "No", from the
    owner's file, at a company that they had applied to."""
    plain = nameless(question, company)
    if _NOT_WHETHER.match(question):
        return False
    return bool(_APPLIED.search(plain) and re.search(rf"{_OF_THEIRS.pattern}|\b(?:position|role|job|opening|internship|program)\b", plain, re.I)) or details.topic_of(plain) == "applied here"


def shifted(before: list[dict], now: list[dict]) -> int | None:
    """How far up the page went between two readings, by what has a name of its own; None when nothing tells."""

    def alone(els: list[dict]) -> dict[tuple, int]:
        out: dict[tuple, int | None] = {}
        for el in els:
            if not el.get("layer") and isinstance(el.get("y"), int) and (name := name_of({**el, "value": ""}) or _text(el)):
                key = (el.get("role"), name, el.get("x"))
                out[key] = None if key in out else el["y"]
        return {k: y for k, y in out.items() if y is not None}

    was, is_ = alone(before), alone(now)
    went = sorted(y - is_[k] for k, y in was.items() if k in is_)
    return went[len(went) // 2] if len(went) >= 3 else None


def yes_to(answer: str) -> bool:
    return _YES.match(answer) is not None


def for_every_company(known: dict[str, str]) -> dict[str, str]:
    """The user's lines without "Have you applied to this company before?": what is meant there is another company each time."""
    return {k: v for k, v in known.items() if k.rstrip().endswith(")") or not (about_applying(k) and nameless(k, "") == k)}


def company_of(slug: str, title: str, texts: list[str]) -> str:
    """The company's name as the page writes it: "lumencapital" of the address is "Lumen Capital"."""
    if m := re.search(r"\bjob application for .+ at (.+?)(?: [-|\u2014\u2013] .*)?$", title, re.I):
        return m[1].strip()
    bare = re.sub(r"[^a-z0-9]", "", slug.lower())
    if bare in ("greenhouse", "lever", "jobs", "careers", "apply", "job", "embed", "boards"):
        bare = ""
    if len(bare) > 2:
        spelled = re.compile(r"(?<![a-z0-9])" + r"[\W_]{0,3}".join(map(re.escape, bare)) + r"(?![a-z0-9])", re.I)
        if m := next((m for t in [title, *texts] if (m := spelled.search(t)) and not re.search(r"https?:|www\.", t)), None):
            return m[0]
    if m := re.search(r" (?:@|at) ([A-Z][\w&.' -]+?)(?: [-|\u2014\u2013] .*)?$", title):
        return m[1].strip()
    return slug.replace("-", " ") if bare else ""


_BLANK = re.compile(r"[\s\u200b-\u200d\u2060\ufeff]+")  # what shows as nothing
_NONE = "\u0000"  # an answer that no line can be: to see what there is
_BELOW = "\u0000ticked below"  # in `taken`: the boxes of this answer stand further down than the question
_FOLLOWS = re.compile(
    r"\W*(?:\[[^\]]{0,80}\] *)?if (?:(?:you(?:'ve| have)? |the |your )?(?:answered|answer|selected|chose|responded|response|said|indicated|marked|replied)(?: (?:is|was|with|to))? )?"
    r"\W*(?P<to>yes|so|no|not|other)\b", re.I)  # fmt: skip
_ELSE_OTHER = re.compile(r"\b(?:select|choose|pick|use|put)\b\W{0,3}other\b.{0,40}\b(?:not|isn't|don't|unlisted)\b|\bnot (?:listed|shown|on the list)\b.{0,40}\b(?:select|choose|pick|use|put)\b\W{0,3}other\b", re.I)
_IF_OTHER = re.compile(r"\bif\b(?!.{0,60}\bother than\b).{0,60}(?:\bother\b|\bnot listed\b).*\b(?:specify|list|write|note|enter|type|provide|name|let us know)\b", re.I)
_NO = re.compile(r"\W*(?:no\b|n/?a\b|none\b|never\b|not applicable\b|i (?:have|am|do|did|was)(?: not|n't| never)\b)", re.I)
_YES = re.compile(r"\W*(?:yes\b|i (?:have|am|do|did|was)\b(?! not| never|n't))", re.I)


def follows(question: str) -> bool:
    return _FOLLOWS.match(question) is not None or _IF_OTHER.search(question) is not None


def drops_out(question: str, before: str) -> bool:
    """ "If yes, please list the entity": nothing to say when the question before it says No."""
    m = _FOLLOWS.match(question.replace("\u2019", "'"))
    if not follows(question) or not before.strip():
        return False
    to = m["to"].lower() if m else "other"
    if to == "other":
        return not re.search(r"\bother\b", before, re.I)
    return (_YES if to in ("no", "not") else _NO).match(before) is not None


def in_short(question: str) -> str:
    """Half a page of legal words before "Are you a citizen of ...?": the user is asked what it asks."""
    if len(question) <= 200:
        return question
    whole = lambda t: re.sub(_DOT, ".", t).strip(" ,;")  # noqa: E731
    parts = [whole(t) for t in re.findall(r"[^.?!]+[.?!]*", _SHORT_FORM.sub(lambda m: m[0].replace(".", _DOT), question))]
    asks = [t for t in parts if len(t) > 15 and (t.endswith("?") or _TELL_US.match(t))]
    cut = lambda t, n: t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + " ..."  # noqa: E731
    if not asks:
        return cut(question, 180)
    return " ".join(asks) if sum(map(len, asks)) <= 260 else cut(asks[0] if _TELL_US.match(asks[0]) else asks[-1], 420)


_DOT = "\u0001"
_SHORT_FORM = re.compile(r"\b(?:[A-Za-z]\.){2,}|\b(?:etc|inc|ltd|co|corp|dept|no|st|vs|approx)\.(?=[\s,;)])|(?<=\d)\.(?=\d)|(?<=\w)\.(?=\w)", re.I)  # "U.S.", "e.g.", "Inc.", "3.5", "example.com"
_TELL_US = re.compile(r"\W*(?:please )?(?:tell us|describe|explain|share|provide|list|give us|write)\b", re.I)


_OF_THEIRS = re.compile(r"\bthis company\b|\b(?:with|to|for|at|by|of) us\b|\bour (?:company|firm|team|products?|employees?|staff|events?)\b|\bhere\b", re.I)


def file_key(question: str, company: str, answer: str = "") -> str:
    """The name of an answer in the user's file: "Why do you want to work here?" has another one for each company, and
    "Yes, I know someone at Lumen" says nothing about the next one. A No counts for all of them until they say otherwise."""
    plain = nameless(question, company)
    theirs = _ABOUT_THEM.search(question) or answer and _OF_THEIRS.search(plain) and not _NO.match(answer)
    return f"{question} ({company})" if theirs and company else plain


def same_file(shown: str, path: str) -> bool:
    plain = lambda s: re.sub(r"[^a-z0-9]+", "", s.lower())  # noqa: E731
    a, b = plain(Path(shown).name), plain(Path(path).name)
    return bool(a) and (a == b or len(a) > 8 and b.startswith(a.removesuffix("pdf")) or "\u2026" in shown and b.startswith(plain(shown.split("\u2026")[0])))


# ------------------------------------------------------------------ whether a field says what the user's file says
_LOOSE = ("school", "degree", "major")
_NEVER_NEEDED = ("phone extension", "middle name", "address 2")  # no page waits for these, unless it says so
_FAULT = re.compile(r"\b(?:is|are) required\b|\brequired field\b|\bmissing entry\b|\bcan(?:no|')t be (?:blank|empty)\b|\b(?:please )?(?:select|choose|enter|pick) (?:an?|one|the|your)\b|\binvalid\b", re.I)
_FAULT_OF = re.compile(r"(?:the )?field (.+?) is required|required field: *(.+)", re.I)
_NAMES_FIELD = re.compile(r"(?:the )?field .+? is required", re.I)
_TYPED = ("full name", "first name", "last name", "address", "phone", "email")  # what is typed, and never ticked


def _tokens(s: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", s.lower().replace("'s", "s")) if w not in ("of", "the", "in", "and", "at", "a")}


def _state(word: str) -> str:
    low = " ".join(word.lower().split())
    return next((k for k, v in forms._STATES.items() if low in (k, v.replace("_", " "))), "")


def place_fits(want: str, shown: str) -> bool:
    """ "Lakewood, NJ, USA" is "Lakewood, New Jersey, United States", and not the one in Ohio."""
    a, b = ([p.strip() for p in s.split(",") if p.strip()] for s in (want, shown))
    if not a or not b or a[0].lower() != b[0].lower():
        return False
    mine, theirs = next((s for p in a[1:] if (s := _state(p))), ""), next((s for p in b[1:] if (s := _state(p))), "")
    return mine == theirs if mine and theirs else len(b) == 1 or not mine


def state_fits(want: str, shown: str) -> bool:
    """"US - New Jersey", or "New Jersey": a list of states and countries under "Current Location"."""
    parts = [p.strip() for p in re.split(r"\s[-\u2013\u2014]\s|,|\(|\)", shown) if p.strip()]
    states = [s for p in parts if (s := _state(p))]
    rest = [p for p in parts if not _state(p)]
    mine = next((s for p in want.split(",")[1:] if (s := _state(p.strip()))), "")
    return bool(mine) and states == [mine] and all(re.fullmatch(r"(?:the )?(?:u\.?s\.?(?:a\.?)?|united states(?: of america)?)", p, re.I) for p in rest)


def state_names(ways: list[str]) -> list[str]:
    """ "New Jersey" for "Lakewood, NJ, USA": the letters that find the line in a list of states."""
    return list(dict.fromkeys(forms._STATES[s].replace("_", " ").title() for w in ways for p in w.split(",")[1:] if (s := _state(p.strip()))))


def _kind(f: Field) -> str:
    return details.kind_of(f.asks.split("|")[0].strip() if f.asks else f.whole or f.label)


def _is_place(f: Field, ways: list[str]) -> bool:
    return _kind(f) == "city" and any("," in w for w in ways)


def every_way(f: Field, ways: list[str]) -> list[str]:
    return list(dict.fromkeys(x for w in ways for x in (w, *other_words(w, f.asks or f.label))))


_LEVEL = re.compile(
    r"\W*(?:(?P<bachelor>bachelor'?s?|b\.? ?(?:s\.?c?|a|eng)\.?)|(?P<master>master'?s?|m\.? ?(?:s\.?c?|a|eng)\.?)|(?P<associate>associate'?s?|a\.? ?(?:a|s)\.?))"
    r"(?: degree)?(?: (?:of|in) (?P<branch>science|arts))?(?: degree)?(?: ?\([\w. ]{1,8}\))?\W*", re.I)  # fmt: skip


def degree_level(said: str) -> tuple[str, str] | None:
    """ "Bachelor", "Bachelors", "B.S.", "Bachelor's Degree": the level, and science or arts where it says so."""
    if (m := _LEVEL.fullmatch(said.replace("\u2019", "'"))) is None:
        return None
    level = next(k for k in ("bachelor", "master", "associate") if m[k])
    short = re.sub(r"[^a-z]", "", m[level].lower())
    return level, (m["branch"] or {"bs": "science", "bsc": "science", "ms": "science", "msc": "science", "as": "science", "ba": "arts", "ma": "arts", "aa": "arts"}.get(short, "")).lower()


def same_level(a: str, b: str) -> bool:
    x, y = degree_level(a), degree_level(b)
    return x is not None and y is not None and x[0] == y[0] and (not x[1] or not y[1] or x[1] == y[1])


def agrees(f: Field, ways: list[str]) -> bool:
    """The field says one of these already, written its own way."""
    value, kind = f.value.strip(), _kind(f)
    if not value:
        return False
    if f.el.get("seen") and f.kind == "text":
        return True  # read from the picture (sight.py), where an l may be an I: what stands there is not typed anew
    if _is_place(f, ways):
        if any(place_fits(w, value) for w in ways):
            return True
        return f.kind == "popup" and (any(state_fits(w, value) for w in ways) or "," not in value and by_meaning(f.asks or f.label, ways, [value], f.known) == 0)
    if kind == "city" and "," in value and (mine := _state(f.known.get("state", ""))) and any((s := _state(p.strip())) and s != mine for p in value.split(",")[1:]):
        return False  # "Lakewood, Ohio" begins like theirs, and is another town
    if kind == "degree" and any(same_level(value, w) for w in ways):
        return True  # 28 December: "Bachelor" is the right one for "Bachelor's Degree"
    digits = re.sub(r"\D", "", value)
    if kind == "phone":
        return any(digits[-10:] == re.sub(r"\D", "", w)[-10:] for w in ways)
    if kind == "phone country" or kind == "country" and re.search(r"\+ ?\d", value):  # "Country" beside a phone number
        other = re.search(r"\bcanada\b|bahamas|barbados|jamaica|dominica|trinidad|virgin islands|puerto rico|guam|minor outlying", value, re.I)  # +1 as well
        return other is None and bool(re.search(r"\+ ?1\b|united states|\bus\b", value, re.I)) if any(re.search(r"united states|\+1|\bus\b", w, re.I) for w in ways) else True
    if kind == "salary":
        return any(digits and digits == re.sub(r"\D", "", w) for w in ways)
    # 24 December, the owner: "changed to Other even though it was set to LinkedIn". "Saw on personal LinkedIn feed", as Simplify
    # put it, stays, though the page then asks whose feed it was. An empty list still gets "Other", which asks for nobody.
    if kind == "how heard" and not re.search(r"\b(?:not|refer\w*|employee|recruiter|friend|colleague|relative|worker)\b", value, re.I):
        if any(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", value, re.I) for w in ways if len(w) > 3 and w.lower() != "other"):
            return True
    if re.search(r"https?:|www\.|\.\w{2,4}(?:/|$)", ways[0]) and " " not in ways[0]:
        bare = lambda s: re.sub(r"^(?:https?:)?/*(?:www\.)?|/+$", "", s.strip().lower())  # noqa: E731
        return any(bare(value) == bare(w) for w in ways)
    if f.kind == "text":
        plain = lambda s: re.sub(r"[^a-z0-9]+", "", s.lower())  # noqa: E731
        if f.hint and any(plain(details.in_format(w, f.hint)) == plain(value) for w in ways):
            return True
        if digits and value.isdigit() and any(w.isdigit() and int(w) == int(value) for w in ways):
            return True  # 5 and 05
        if len(value) >= 110 and any(len(w) > len(value) and plain(w).startswith(plain(value)) for w in ways):
            return True  # only the first 120 letters of what stands in a box are told
        return any(plain(value) == plain(x) or kind in _LOOSE and bool(_tokens(value) & _tokens(x)) for x in every_way(f, ways))
    if kind in _LOOSE and any(len(_tokens(value) & _tokens(x)) >= 1 for x in every_way(f, ways)):
        return True
    if f.kind == "checks":
        return False
    return any(pick_option(x, [value]) == 0 for x in every_way(f, ways)) or by_meaning(f.asks or f.label, ways, [value], f.known) == 0


def pick(f: Field, ways: list[str], names: list[str], whole: bool = True) -> int | None:
    """The line of a list that is the user's answer. By its meaning only when it is all there: "Other" comes last."""
    if _is_place(f, ways):
        fits = [i for i, n in enumerate(names) if any(place_fits(w, n) for w in ways) and "," in n]
        exact = [i for i in fits if any(names[i].lower() == w.lower() for w in ways)]
        if exact or fits or not whole:
            return (exact or fits or [None])[0]
        if (i := next((i for i, n in enumerate(names) if any(state_fits(w, n) for w in ways)), None)) is not None:
            return i
        return by_meaning(f.asks or f.label, ways, names, f.known)  # a list of countries under "Current location"
    i = next((i for x in every_way(f, ways) if (i := pick_option(x, names)) is not None), None)
    if i is None and _kind(f) == "city" and (state := f.known.get("state")):
        # 28 December: "Lakewood" is four lines of a list of places; the one in their state is theirs.
        i = next((i for w in ways if "," not in w for i, n in enumerate(names) if "," in n and place_fits(f"{w}, {state}", n) and any(_state(p) for p in n.split(",")[1:])), None)
    if i is None and whole and _kind(f) == "degree":
        hits = [i for w in ways for i, n in enumerate(names) if same_level(w, n)]
        exact = [i for i in hits for w in ways if degree_level(names[i]) == degree_level(w)]
        if exact or len(set(hits)) == 1:
            return (exact or hits)[0]
    if i is None and whole:
        i = by_meaning(f.asks or f.label, ways, names, f.known)
        if i is not None and len(names) > 9 and re.match(r"\W*other\b", names[i], re.I):
            return None  # a long list shows only a part of itself
    return i


def boxes_to_tick(ways: list[str], names: list[str]) -> list[int] | None:
    """ "Day, Night" among the boxes of one question; None when an answer is none of them."""
    same = lambda a, b: re.sub(r"\W+", " ", a.lower()).strip() == re.sub(r"\W+", " ", b.lower()).strip()  # noqa: E731
    if (whole := next((i for w in ways for i, n in enumerate(names) if same(w, n)), None)) is not None:
        return [whole]
    for w in ways:
        parts = [p for p in re.split(r"\s*(?:,|;| and )\s*", w) if p]
        hit = [pick_option(p, names) for p in parts]
        if len(parts) > 1 and None not in hit:
            return sorted(set(hit))
    whole = one_of(ways, names)
    return None if whole is None else [whole]


_VOLUNTARY = ("gender", "ethnicity", "veteran", "disability")


def declines(f: Field) -> list[str]:
    """28 December, the owner's rule for every site: a voluntary question about gender, race, veteran or disability status
    that their file says nothing of gets "I prefer not to say", where the form offers it, and no other answer."""
    if f.others or f.whole or f.kind not in ("popup", "radio", "checks") or details.kind_of(f.asks or f.label) not in _VOLUNTARY and details.kind_of(plain_question(f.asks or f.label)) not in _VOLUNTARY:
        return []
    return forms.other_words(details.DECLINED, f.asks or f.label)


def before_the_next(f: Field, page: Page, names: list[str]) -> list[str]:
    """28 December, Safari: under "S, M, L, XL" the titles of the next two questions were told as two more lines."""
    under = {said for x in page.fields if x.el.get("y", 0) > f.el.get("y", 0) and len(said := details.clean_label(x.label).lower()) > 14}
    return names[: next((i for i, n in enumerate(names) if details.clean_label(n).lower() in under), len(names))]


def several(said: str) -> bool:
    place = re.compile(rf"[\w .'-]+, *(?:[A-Z]{{2}}|{'|'.join(details.STATES.values()).replace('_', ' ')})\b(?:, *(?:USA?|United States.*))?\W*", re.I)
    parts = re.split(r"\s*(?:,|;| and )\s*(?=\w)", said)
    return len(parts) > 1 and all(len(p.split()) < 5 for p in parts) and not place.fullmatch(said)  # "No, I do not have a disability" is one


def one_of(ways: list[str], names: list[str]) -> int | None:
    """The box that is the whole answer: "English, Spanish" is not "English", though that is how it begins."""
    return next((i for w in ways if (i := pick_option(w, names)) is not None and (not several(w) or several(names[i]))), None)


_ONLY_YES = re.compile(r"\W*(?:yes|true|i agree|agree|i understand|i acknowledge|i confirm)\W*", re.I)


_KEEPS = re.compile(r"\W*manage (?:your )?(?:addresses|contacts?|autofill|payment methods|cards|passwords|logins)(?: and more)?\W*|\W*autofill (?:settings|options|preferences)\W*", re.I)


def browsers_own(controls: list[dict]) -> list[dict]:
    """The lines of the browser's own list of saved addresses. 24 December, 16:17: it hung from "City" over "State", the
    click for State took an address, and Zen filled the whole form anew, with "Sam Rivers" as a first name. It is no answer."""
    over = [el for el in controls if el.get("layer") in ("menu", "popover")]
    return over if any(_KEEPS.fullmatch(_text(el) or name_of(el)) for el in over) else []


def update_notice(controls: list[dict]) -> dict | None:
    """The button that puts away "Update available". 24 December: Zen's notice held its column of tabs open over the page,
    and the click for the box "Day" went to a tab: another page came, and the form lost its answers."""
    over = [el for el in controls if el.get("layer") == "popover"]
    if not any(re.fullmatch(r"(?:an? )?(?:new )?update (?:is )?available\W*", _text(el), re.I) for el in over if el.get("role") == "AXStaticText"):
        return None
    return next((el for el in over if el.get("role") == "AXButton" and _usable(el) and re.fullmatch(r"dismiss|not now|later", name_of({**el, "value": ""}), re.I)), None)


# 28 December, other systems: a banner over the foot of the form took the page for itself, and nothing was filled in.
_COOKIES = re.compile(r"\bcookies\b", re.I)
_NO_COOKIES = re.compile(r"(?:reject|decline|refuse|deny)(?: all)?(?: (?:optional |non-essential )?cookies)?|(?:accept |allow |use )?(?:only )?(?:strictly )?(?:necessary|essential)(?: cookies)?(?: only)?|continue without accepting", re.I)
_EXPIRED = re.compile(r"\b(?:session (?:has )?(?:expired|timed out|ended)|you (?:have been|were) (?:signed|logged) out)\b", re.I)


def cookie_refusal(controls: list[dict]) -> dict | None:
    """The button of a cookie banner that lets the fewest in. One that only accepts is left alone."""
    texts = [el for el in controls if el.get("role") == "AXStaticText" and isinstance(el.get("y"), int) and _COOKIES.search(_text(el))]
    return next((el for el in controls if texts and el.get("role") == "AXButton" and _usable(el) and _NO_COOKIES.fullmatch(name_of({**el, "value": ""}))
                 and any(el.get("layer") == t.get("layer") and -80 < el["y"] - t["y"] < 260 for t in texts)), None)  # fmt: skip


def other_resume(files: list[dict], want: str) -> dict | None:
    """The file to take away: a resume that is not theirs. Beside the right one a transcript may stay."""
    wrong = [t for t in files if not same_file(_text(t), want)]
    wrong = [t for t in wrong if not re.search(r"cover.?letter|transcript", _text(t), re.I)]
    named = next((t for t in wrong if re.search(r"resume|r\u00e9sum\u00e9|curriculum|(?<![a-z])cv(?![a-z])", _text(t), re.I)), None)
    return named or (wrong[0] if len(wrong) == 1 == len(files) else None)


def takes_away(shown: dict, files: list[dict], controls: list[dict]) -> dict | None:
    """The button that takes this file off the page. 24 December, a real Workday form: its bin stands in the middle of
    three lines, 18 pixels under the name, and was not seen. The old resume stayed beside the right one."""
    plain = lambda t: re.sub(r"[^a-z0-9]+", "", t.lower())  # noqa: E731
    mine, others = plain(_text(shown)), [t for t in files if _text(t) != _text(shown)]
    found = []
    for el in controls:
        if el.get("role") not in ("AXButton", "AXLink", "AXImage") or not _usable(el) or el["w"] >= 160 or not -20 <= el["x"] - shown["x"] < 1100:
            continue
        name, down = name_of({**el, "value": ""}), _mid(el)[1] - _mid(shown)[1]
        if any(plain(_text(t)) in plain(name) for t in others):
            continue  # "Delete" of another file
        names_it = _TAKES_OFF.search(name) is not None
        if names_it and mine in plain(name):
            rank = 0
        elif _same_row(el, shown) and (names_it or not name):
            rank = 1 if names_it else 3
        elif 0 < down <= 40 and re.search(r"\b(?:remove|delete|trash)\b", name, re.I) and not any(0 < t["y"] - shown["y"] and abs(_mid(t)[1] - _mid(el)[1]) < down for t in others):
            rank = 2
        elif not name and 0 < down <= 40 and el["w"] <= 48 and el["x"] >= shown["x"] + shown["w"] and not any(0 < t["y"] - shown["y"] <= down + 20 for t in others):
            rank = 4  # a bin without a name, in the middle of a row of several lines
        else:
            continue
        found.append((rank, abs(down), abs(el["x"] - shown["x"] - shown["w"]), len(found), el))
    return min(found)[-1] if found else None


def grouped(fields: list[Field], controls: list[dict]) -> list[Field]:
    """Boxes to tick under one question are one field: "Shift available: Day, Swing, Night"."""
    texts = [el for el in controls if el.get("role") == "AXStaticText" and _text(el) and isinstance(el.get("y"), int)]
    ours = [f.el for f in fields]
    out: list[Field] = []
    run: list[Field] = []

    def close():
        if not run:
            return
        names = {details.clean_label(r.label).lower() for r in run}
        words = [t for t in texts if details.clean_label(_text(t)).lower() not in names]
        over, first = _above(run[0].el, words, []), run[0].el
        if not over and len(run) > 1:  # beside the boxes, a little higher
            beside = [t for t in words if _text(t) not in forms._STARS and t["x"] + t["w"] <= first["x"] and abs(t["y"] - first["y"]) < 34]
            over = _text(max(beside, key=lambda t: t["x"])) if beside else ""
        long = next((t for t in texts if over and _text(t) == over), {})  # a declaration: `value` is only its beginning
        if over and "*" not in over and any(_text(t) in forms._STARS and abs(t["y"] - first["y"]) < 34 and t["x"] < first["x"] for t in texts):
            over += " *"
        if over and "*" not in over and any(re.fullmatch(r"\(required\)", _text(t), re.I) and -14 <= first["y"] - t["y"] - t["h"] < 60 for t in texts):
            over += " *"
        # The question is scrolled out of sight, and these are the boxes that go on under it: the group names it.
        of = first.get("group")
        mates = [el for el in controls if of and el.get("role") == "AXCheckBox" and el.get("group") == of and isinstance(el.get("y"), int)]
        # "I have a preferred name", alone under the heading "Legal Name", is no choice of a name.
        by_itself = len(run) == len(mates) == 1 and details.kind_of(str(of)) in _TYPED
        goes_on = bool(of) and not by_itself and (not over or min(el["y"] for el in mates) < first["y"])  # or some of them are under the browser's bar
        if goes_on:
            over = first["group"] + (" *" if first.get("required") else "")
        if over and (len(run) > 1 or len(mates) > 1 or goes_on):
            on = [r.label for r in run if r.value]
            out.append(Field(over, "checks", run[0].el, ", ".join(on), "*" in over or any(r.required for r in run), [(r.label, r.el) for r in run], hint=_BELOW if goes_on else ""))
        else:
            for r in run:
                r.whole = ""
                r.hint = " ".join(str(long.get("full") or over).split())
                r.cut = not long.get("full") and len(str(long.get("value") or over)) >= 120
                if of and _ONLY_YES.fullmatch(r.label):
                    r.label = of  # "I understand that this position requires me to work on-site": the box says "Yes"
                out.append(r)
        run.clear()

    for f in fields:
        if f.kind != "check":
            close()
            out.append(f)
            continue
        if run and (f.el.get("group") or "") != (run[-1].el.get("group") or ""):
            close()
        if run:
            last = run[-1].el
            between = any(last["y"] + last["h"] + 6 < _mid(t)[1] < f.el["y"] - 6 and details.clean_label(_text(t)).lower() not in {details.clean_label(r.label).lower() for r in (*run, f)} for t in texts if abs(t["x"] - last["x"]) < 260) if f.el["y"] - last["y"] > 60 else False
            if between or f.el["y"] - last["y"] > 130 or _AGREES.search(f.label) and len(f.label) > 40:
                close()
        run.append(f)
    close()
    del ours
    return out


# ------------------------------------------------------------------ the application
@dataclass
class Page:
    frame: Frame
    controls: list[dict]
    fields: list[Field]
    panel: Panel
    url: str = ""

    @property
    def texts(self) -> list[dict]:
        return [el for el in self.controls if el.get("role") == "AXStaticText" and _text(el) and isinstance(el.get("y"), int)]

    @property
    def said(self) -> str:
        return "\n".join(_text(t) for t in self.texts)

    @property
    def human(self) -> bool:
        """It checks whether a person is there, and is not done with that."""
        boxes = "\n".join(name_of({**el, "value": ""}) for el in self.controls if el.get("role") in ("AXCheckBox", "AXButton"))
        return _HUMAN.search(f"{self.said}\n{boxes}") is not None and re.search(r"\bsuccess!", self.said, re.I) is None

    @property
    def look(self) -> tuple:
        """What it is about, without what is typed in it."""
        return tuple(sorted({_text(t)[:60] for t in self.texts}))

    def values(self) -> tuple:
        return tuple((f.label, f.value, f.el["y"]) for f in self.fields)


@dataclass
class Left:
    """What the next run of the same application still knows, while the user is asked something."""

    job: str = ""
    company: str = ""
    resume: str = ""
    applied: str = ""  # whether they applied here before, as they said it during this application
    filled: set[str] = field(default_factory=set)  # the pages that Simplify is done with
    changed: list[str] = field(default_factory=list)
    simplify: bool = True
    account: int = 0
    page: str = ""  # where it was sent
    abroad: bool = False  # the job is in another country than the user
    mailed: float = 0.0
    mails: int = 0  # how many mails of this company were there when one was opened
    mail_site: str = ""  # the page that waits for its mail: "go on" goes on from the mail then
    mail_since: float = 0.0  # when the account was made: an older mail is not the one
    resent: int = 0
    asked: float = 0.0  # when a code was asked for: only a mail that came after it has the right one
    codes: int = 0
    hidden: str = ""  # the site that hides its forms from accessibility: they are read from the picture
    cleared: bool = False  # the jobs that the site made from the resume are gone (history.py)
    jobs_done: bool = False  # and the user's own are in
    signed: list[str] = field(default_factory=list)  # the declarations that were ticked (declare.py)
    blank: dict[str, None] = field(default_factory=dict)  # what was not required and stays empty: named at the end
    named: list[str] = field(default_factory=list)  # those of them that have no box, and got the user's name typed under them


@dataclass
class Tall:
    """A window as tall as its page, to read a form at one look."""

    width: int
    height: int


class Ended(Exception):
    """The script is over: what to say, and what is still open."""

    def __init__(self, said: str, short: str, sent: bool = False):
        super().__init__(short)
        self.said, self.short, self.sent = said, short, sent


class Application(WorkHistory, Declarations):
    """The script. `b` is the brain it is run by."""

    def __init__(self, b, left: Left | None = None):
        self.b = b
        self.known: dict[str, str] = for_every_company(dict(b.form_details or {}))
        self.left = left or Left()
        self.declared = []
        self.jobs = list(getattr(b, "form_jobs", None) or [])
        self.out: asyncio.Future | None = None
        self.back: asyncio.Future | None = None
        self.open: dict[str, tuple[str, list[str], bool]] = {}  # question: (why it is open, what there is to choose from, required)
        self.failed: dict[str, int] = {}
        self.offered: dict[str, list[str]] = {}
        self.taken: dict[tuple[str, str], str] = {}  # the line that was picked for an answer: "Other" for May 2029
        self.by_simplify: dict[str, str] = {}
        self.unread: dict[str, str] = {}  # date boxes that were typed and cannot be read back
        self.seen: set[str] = set()
        self.pressed_blind: dict[str, str] = {}  # of two buttons that do not say which one is down (anyform.py)
        self.touched = False
        self.starts: dict[tuple[str, str], int] = {}  # how often a button that begins the application was pressed
        self.pages = 0
        self.lines_read: set[str] = set()  # every text that this page showed so far

    def end(self, said: str, short: str) -> None:
        raise Ended(said, short)

    stage = ""  # what was last said of it; `_work_apply` says it again in each turn

    async def tells(self, words: str) -> None:
        self.stage = words
        await say_stage(self.b, words)

    def applying(self) -> str:
        """ "Applying to Northwind", by the job when the page does not name the company."""
        if self.left.company:
            return f"Applying to {self.left.company}"
        return f"Applying for {self.left.job}" if self.left.job else "Opening the application"

    def filling(self) -> str:
        step = self.step_name()
        return "Reading the application over" if step == "Review" else f"Filling in \u201c{step}\u201d" if step else "Filling in the application"

    # -------------------------------------------------------------- hands and eyes
    async def do(self, *lines: str) -> Frame:
        """Runs these lines, and comes back with the screen after them."""
        self.back = asyncio.get_running_loop().create_future()
        if self.out is not None and not self.out.done():
            self.out.set_result("\n".join(lines))
        frame = await self.back
        self.changed_since += 1
        if any(line.startswith("scroll") for line in lines):
            self.page_turned = time.monotonic()
        return frame

    async def turn(self, at: dict, dy: int) -> None:
        """The wheel over this element."""
        (x, y), frame = _mid(at), self.frame()
        await self.do(f"scroll {round(x * 1000 / frame.width)} {max(20, min(980, round(y * 1000 / frame.height)))} 0 {dy}")

    async def turn_lines(self, lines: list[dict], way: int = 1) -> None:
        """An open list, on by a little more than half of what it shows, never past a line that was not read."""
        tall = max(el["y"] + el["h"] for el in lines) - min(el["y"] for el in lines)
        self.wheeled = max(60, min(260, round(0.6 * tall)))
        await self.turn(lines[len(lines) // 2], way * round(self.wheeled / self.worth))

    def turned_by(self, before: list[dict], now: list[dict]) -> None:
        """How far the lines went for what was asked. While it glides that is too little, hence no less than 0.4."""
        # Not of a line that the edge cuts. 24 December: "taller than 20" left out all lines of a real Workday list, which
        # are 14, so nothing was learned, and New Jersey took 14 turns.
        whole = 0.75 * sorted(el["h"] for el in before)[len(before) // 2]
        was = {name_of(el): el["y"] for el in before if el["h"] >= whole}
        went = sorted(was[n] - el["y"] for el in now if (n := name_of(el)) in was)
        if went and (d := abs(went[len(went) // 2])) > 10:
            self.worth = max(0.4, min(1.5, self.worth * d / self.wheeled))

    async def move_page(self, f: Field, up: int) -> None:
        """The page, by so many pixels, whatever a line of the wheel is worth there: Zen moves 14 for 40, Safari more."""
        at, part = f.el, 1.0
        for _ in range(3):
            if abs(up) < 30:
                break
            await self.turn(at, round(up / part))
            await self.rest(0.4)
            now = await self.again(f, 0.6)
            for _ in range(5):  # it glides on for a moment
                before = now
                await self.rest(0.15)
                now = await self.again(f, 0.6)
                if now is None or before is not None and now.el["y"] == before.el["y"]:
                    break
            went = at["y"] - now.el["y"] if now is not None else 0
            if went * up <= 0:
                break  # the page is at its end, or the field out of sight
            part, up, at = max(0.25, min(2.0, part * went / up)), up - went, now.el

    def frame(self) -> Frame:
        return self.b.ring.newest()

    async def rest(self, seconds: float) -> None:
        if self.b._stopping():
            raise Ended("", "stopped")
        self.changed_since += 1
        await asyncio.sleep(seconds)

    async def controls(self, frame: Frame) -> list[dict]:
        """What the window shows. When the client can read whole pages, `page_now` has all of the page, and a window for
        files comes without its files."""
        b, self.page_now = self.b, []
        b._reading = None
        self.changed_since += 1
        if getattr(b, "whole_page", None) is None:
            return forms.file_boxes(without_newsletter(await b._controls_now(frame) or []))
        with suppress(Exception):
            # A grey button counts as one, as in the reads without `form`; only `pass_on` waits for its colour.
            self.page_now = [{k: v for k, v in el.items() if k != "enabled"} | {"grey": True} if el.get("enabled") is False and not el.get("layer") == "sheet" else el for el in await b.whole_page(frame) or []]
            self.page_now = forms.file_boxes(without_newsletter(self.on_top(self.page_now)))
        wins = b._windows()
        roof, floor = (max(0, wins[0][1]), min(frame.height, wins[0][1] + wins[0][3])) if wins else (0, frame.height)
        out = []
        for el in self.page_now:
            if el.get("layer") or not all(isinstance(el.get(k), int) for k in ("y", "h")):
                out.append(el)
            elif el["y"] >= 0 and el["y"] + el["h"] > roof + 1 and el["y"] < floor - 1:
                out.append({**el, "h": min(el["h"], floor - el["y"])})
        return out

    page_now: list[dict] = []
    notices = 0
    over = False  # the application stands in a page of its own, laid over the page of the job

    def on_top(self, controls: list[dict]) -> list[dict]:
        """Without the page that an application is laid over. 25 December: "Apply Now" shone through from behind, so it seemed
        to be the page of the job still, and was pressed four times. Windows for files and Simplify's column stay."""
        top = [el for el in controls if el.get("over")]
        self.over = bool(top) and (_IN_APPLICATION.search("\n".join(_text(el) for el in top if el.get("role") == "AXStaticText")) is not None or sum(el.get("role") in _INPUTS for el in top) > 1)
        if not self.over:
            return controls
        column = {id(el) for el in aside(controls)[1].items}
        return [el for el in controls if el.get("over") or el.get("layer") or id(el) in column]

    def step_of(self) -> str:
        """ "Step 2 of 8", as the page says it."""
        return next((t.lower() for t in map(_text, self.page_now) if _STEP.fullmatch(t)), "")

    changed_since = 0  # counts what makes the last reading old: a line that ran, a wait, another look at the controls
    stood: tuple | None = None  # the controls that `wheel` saw stand still, for the reading right after it
    last_read: tuple | None = None  # (the count, the picture, when, the page) of the last reading

    async def look(self) -> Page:
        """The page as `read` gave it, where nothing was done or waited for since: else read now. A long form takes a while
        to be read, and each box was read three or four times over with nothing pressed in between."""
        if self.last_read is not None:
            count, frame, when, page = self.last_read
            if count == self.changed_since and frame is self.frame() and time.monotonic() - when < FRESH_S:
                return page
        return await self.read()

    async def read(self) -> Page:
        """The page as it is now."""
        page = await self.read_anew()
        self.last_read = self.changed_since, self.frame(), time.monotonic(), page
        return page

    async def read_anew(self) -> Page:
        b = self.b
        frame = self.frame()
        if self.stood is not None and self.stood[0] == self.changed_since and self.stood[1] is frame:
            controls = self.stood[2]
        else:
            controls = await self.controls(frame)
        self.stood = None
        if self.notices < 3 and (away := update_notice(controls)) is not None:
            self.notices += 1
            await self.click(away, "Dismiss the browser's update notice")
            await self.rest(0.6)  # the column of tabs slides away
            frame = self.frame()
            controls = await self.controls(frame)
        if (no := cookie_refusal(controls)) is not None:
            if self.out is not None and self.notices < 3:
                self.notices += 1
                await self.click(no, name_of({**no, "value": ""}))
                await self.rest(0.6)
                controls = await self.controls(frame)
            elif no.get("layer"):  # the look before the script starts, where nothing can be pressed: what lies under the banner
                controls = [el for el in controls if el.get("layer") != no["layer"]]
        self.hangs = browsers_own(controls)
        if self.hangs:
            controls = [el for el in controls if el.get("layer") not in ("menu", "popover")]
        if self.picker(Page(frame, controls, [], Panel())):
            # 24 December, 12:54: to find a heading of the form behind it, all text of the window for files was read, with
            # the names of 2,785 files. That took 6 s, in two runs, before the path was typed. Nothing is asked for here.
            return Page(frame, controls, [], Panel(), getattr(b, "_page", "") or "")
        controls = await b._whole(controls)
        wins = b._windows()
        if len(wins) > 1:
            x, y, w, h = wins[0]
            controls = [el for el in controls if el.get("layer") or _usable(el) and x <= _mid(el)[0] < x + w and y <= _mid(el)[1] < y + h]
        page, panel = aside(forms.with_lists(controls))
        form = without_tabs(page, wins[0] if wins else None)
        fields, _ = await b._fields_of(form, frame)
        self.lines_read |= {_text(el) for el in page if el.get("role") == "AXStaticText"}
        fields = anyform.more(grouped(fields, form), form, self.pressed_blind)
        for f in fields:
            f.known = self.known
        self.same_names(fields)
        self.has_panel = self.has_panel or bool(panel.items)
        url = await self.address()
        if self.hides(page, fields, panel, url) and (more := await self.sight(page, panel, urlsplit(url).netloc)):
            page = sorted([*page, *more], key=lambda el: (el.get("layer") in ("dialog", "sheet"), el["y"] if isinstance(el.get("y"), int) else 0))
            self.page_now = [*self.page_now, *more]
            fields, _ = await b._fields_of(without_tabs(page, wins[0] if wins else None), frame)
            fields = anyform.more(grouped(fields, page), page, self.pressed_blind)
            for f in fields:
                f.known = self.known
        return Page(frame, page, fields, panel, url)

    # -------------------------------------------------------------- a form that its site hides
    def hides(self, page: list[dict], fields: list[Field], panel: Panel, url: str) -> bool:
        """Whether there may be a form here that accessibility says nothing of. 25 December: Simplify's panel said "Required (5
        of 5 filled)" of a page whose browser told of no box at all, and the question with the red star stayed open."""
        if getattr(self.b, "page_words", None) is None:
            return False
        if self.left.hidden and self.left.hidden == urlsplit(url).netloc:
            return True
        if fields:
            return False
        look = Page(self.frame(), page, [], panel, url)
        in_window = any(el.get("layer") == "dialog" for el in page)
        return bool(panel.counts and panel.counts[1]) or in_window and self.button(look, _ONWARDS, _SENDS, _CHECKS_CODE) is not None or _CODE.search(look.said) is not None and self.button(look, _CHECKS_CODE) is not None

    seen_of: tuple | None = None  # the picture that was read last, and what was found in it

    async def sight(self, page: list[dict], panel: Panel, host: str) -> list[dict]:
        """The boxes, choices and texts that only the picture shows (sight.py), as controls like the others."""
        known = [el for el in page if el.get("role") != "AXGroup"]
        told = tuple((name_of(el), el.get("x"), el.get("y")) for el in known if el.get("layer") in ("dialog", "sheet"))
        edge = min((el["x"] for el in panel.items), default=1 << 30)
        if self.seen_of is not None and self.seen_of[0] is self.frame().jpeg and self.seen_of[1] == (told, edge):
            return self.seen_of[2]
        words = await self.b.page_words(self.frame())
        frame = self.frame()
        more = await asyncio.to_thread(sight.controls_of, frame.jpeg, words, known, 0, edge - 1) if words else []
        fields = forms.read_fields(more, frame.width, frame.height)
        if more and self.left.hidden != host:
            if not (panel.counts and panel.counts[1] and fields) and not any(f.required or f.kind == "radio" or re.search(r"\bcode\b", f.label, re.I) for f in fields):
                more = []  # a picture, a drawing: no form
            else:
                self.left.hidden = host
                self.b._log("apply_hidden_form", fields=len(fields))
        self.seen_of = frame.jpeg, (told, edge), more
        return more

    async def survey(self) -> tuple[Page, int] | None:
        """The whole form in one look, as if the window were as tall as the page, and how much lower everything stands in it
        than on the screen. None: this client or this page cannot be read like that."""
        b, self.no_survey = self.b, "no whole page"
        if getattr(b, "whole_page", None) is None:
            return None
        now = await self.look()
        if self.left.hidden and self.left.hidden == urlsplit(now.url).netloc:
            self.no_survey = "read from the picture"
            return None  # what is scrolled away is in no picture
        wins = b._windows()
        every = [el for el in self.page_now if all(isinstance(el.get(k), int) for k in ("x", "y", "w", "h"))]
        if not every or any(el.get("layer") in ("dialog", "sheet") for el in every):
            self.no_survey = "a dialog on the page" if every else "no whole page"
            return None
        every = forms.with_lists(await b._whole([el for el in every if not el.get("layer")]))
        if len(wins) > 1:
            every = [el for el in every if wins[0][0] <= _mid(el)[0] < wins[0][0] + wins[0][2]]
        if now.panel.items:  # Simplify's column stands still while the page moves: all that is under its left edge
            edge = min(el["x"] for el in now.panel.items)
            every = [el for el in every if _mid(el)[0] < edge]
        every = [el for el in every if not (el.get("role") == "AXButton" and _ON_PAGE.fullmatch(name_of({**el, "value": ""})))]
        if not every:
            return None
        top, end = min(el["y"] for el in every), max(el["y"] + el["h"] for el in every)
        height = max(now.frame.height, round((end - top) / 0.8))
        lower = round(0.12 * height) - top
        page = [{**el, "y": el["y"] + lower} for el in every]
        frame = Tall(now.frame.width, height)
        fields, _ = await b._fields_of(page, frame)
        fields = anyform.more(grouped(fields, page), page, self.pressed_blind)
        for f in fields:
            f.known = self.known
        self.same_names(fields)
        self.schooling = any(_kind(f) == "school" for f in fields) and not any(re.search(r"\b(?:company|employer|job title)\b", f.label, re.I) for f in fields)
        return Page(frame, page, fields, now.panel, now.url), lower

    no_survey = ""  # why the whole page could not be read the last time: for the log of a walk screen by screen
    schooling = False  # the only dates on this page are those of a school

    async def address(self) -> str:
        with suppress(Exception):
            if self.b.page_address is not None and (url := await self.b.page_address()):
                self.b._page = url
        return getattr(self.b, "_page", "") or ""

    async def until(self, test, seconds: float, every: float = 0.5) -> tuple[bool, Page]:
        """Reads the page until `test` holds."""
        end = time.monotonic() + seconds
        while True:
            page = await self.read()
            if test(page):
                return True, page
            if time.monotonic() >= end:
                return False, page
            await self.rest(every)

    hangs: list[dict] = []  # the browser's own list of addresses, open over the page

    async def close_own(self) -> None:
        """Escape puts it away and leaves what was typed. Only when it was seen: else Escape could close a form in a window."""
        if self.hangs:
            self.b._log("apply_own_list", lines=len(self.hangs))
            await self.do("press escape")
            self.hangs = []

    async def click(self, el: dict, name: str = "", *more: str) -> Frame:
        await self.close_own()
        self.b._log("apply_click", name=(name or name_of(el))[:80])
        return await self.do(self.b._click(*_mid(el), self.frame(), name or name_of(el) or "it"), *more)

    at_end = False

    async def scroll(self, dy: int) -> bool:
        """False: the page was at its end already."""
        before = (await self.look()).controls
        was = forms._places(before)
        await self.do(self.b._scroll(dy))
        end = time.monotonic() + 1.2
        while time.monotonic() < end:
            now = forms._places((await self.read()).controls)
            if now and now != was:
                await self.rest(0.15)  # it glides on for a moment
                return True
            await self.rest(0.12)
        return False

    async def top(self) -> None:
        await self.do(self.b._scroll(-30000))
        await self.rest(0.35)

    # -------------------------------------------------------------- buttons
    def button(self, page: Page, *names: re.Pattern, low: bool = True) -> dict | None:
        found = []
        for el in page.controls:
            name = name_of({**el, "value": ""})
            if el.get("role") not in ("AXButton", "AXLink") or not _usable(el) or not any(rx.fullmatch(name) for rx in names):
                continue
            x, y = _mid(el)
            if 0 < x < page.frame.width and 0.06 * page.frame.height < y < page.frame.height - 4:
                found.append((el.get("layer") == "dialog", y if low else -y, x, el))
        return max(found, key=lambda t: t[:3])[3] if found else None

    # -------------------------------------------------------------- the script
    async def run(self) -> None:
        if getattr(self.b, "resume_only", False):
            await self.replace_resume()
        still, shut = 0, False
        if self.left.mail_site:
            await self.after_the_mail()
        for _ in range(120):
            page = await self.look()
            kind = self.kind_of(page)
            self.b._log("apply_page", kind=kind, fields=len(page.fields), panel=page.panel.said[:120], url=urlsplit(page.url).netloc)
            if self.picker(page):  # left open: a click would go into it
                await self.shut()
                continue
            if any(_EXPIRED.search(_text(el)) for el in page.controls if el.get("layer") in ("dialog", "sheet") and el.get("role") == "AXStaticText"):
                self.end("The site says that your session ran out. Sign in again, then say: go on.", "Signed out")
            if kind == "sent":
                self.over_and_sent()
            if kind == "human":
                await self.human()
            elif kind == "send code":
                await self.send_code(page)
            elif kind == "code":
                await self.code(page)
            elif kind == "mail":
                await self.mail(page)
            elif kind == "account":
                await self.account(page)
            elif kind == "form":
                still = 0
                await self.form(page)
                continue
            elif kind == "between":
                still = 0
                await self.pass_on(page)
                continue
            elif kind == "terms":
                await self.terms()
            elif kind == "jobs":
                still = 0
                await self.work_history()
                continue
            elif kind == "job":
                await self.start(page)
            elif still < 10:
                still += 1
                if still == 3 and not shut and self.left.job and self.open_list(page):
                    # 25 December, 20:39:44: "No application here", right after an answer to one of its questions. A list that
                    # is open hides the rest of such a page from accessibility. Only then: Escape may close an application.
                    shut = True
                    self.b._log("apply_shut_list")
                    await self.do("press escape")
                await self.rest(1.0)
                continue
            else:
                raise Ended("I see no job and no application on this page. Open the page of the internship, and say it again.", "No application here")
            still += 1
            if still > 14:
                raise Ended("I am stuck on this page. Have a look at it, then say: go on.", "Stuck on this page")
        raise Ended("I am stuck on this application. Have a look at it, then say: go on.", "Stuck")

    def open_list(self, page: Page) -> bool:
        """The lines of a list, one right under the other and as wide, are all there is of the page: no box, no button."""
        wins = self.b._windows()
        own = [el for el in without_tabs(page.controls, wins[0] if wins else None) if _usable(el) and _mid(el)[1] > 0.1 * page.frame.height]
        lines = [el for el in own if name_of(el) and (el.get("layer") in ("menu", "popover") or el.get("role") in ("AXMenuItem", "AXStaticText", "AXCell", "AXRow"))]
        if page.fields or not lines or any(el not in lines and el.get("role") in (*_INPUTS, "AXButton", "AXLink") for el in own):
            return False
        lines.sort(key=lambda el: el["y"])
        return any(abs(a["x"] - b["x"]) < 3 and abs(a["w"] - b["w"]) < 3 and -3 <= b["y"] - a["y"] - a["h"] < 0.6 * a["h"] for a, b in zip(lines, lines[1:], strict=False))

    def kind_of(self, page: Page) -> str:
        said = page.said
        if self.between(page) is not None:
            return "between"
        if self.on_board(page):  # its search boxes are no form, and "Apply", the name of its third step, sends nothing
            return "job" if self.button(page, _STARTS, _MORE_STARTS) else ""
        if _SENT.search(said) and not any(f.required and not f.value for f in page.fields) and self.button(page, _SENDS) is None:
            # "Thank you for your interest in joining us" may stand in the description of a job, too.
            if self.pages or not (self.button(page, _STARTS, _MORE_STARTS, _BY_HAND) or page.panel.button(_BEGIN) or page.panel.button(_FILL)):
                return "sent"
        if self.blocked and page.human:
            return "human"
        signs = any(_PASSWORD.fullmatch(details.clean_label(_text(t))) for t in page.texts)
        if _CODE.search(said) and any(f.kind == "text" and not f.value and re.search(r"code", f.label, re.I) for f in page.fields):
            return "code"
        if (_CODE.search(said) or _CONFIRM_MAIL.search(said)) and self.button(page, _ASKS_CODE) is not None:
            return "send code"
        if _CONFIRM_MAIL.search(said) and (signs or len(page.fields) < 3) and time.time() - self.left.mailed > 60:
            return "mail"
        if signs or page.panel.button(_ACCOUNT) or page.panel.button(_ENTER):
            return "account"
        if self.accepts() is not None:
            return "terms"
        if self.lists_jobs(page.fields):
            return "jobs"
        if not self.pages and self.only_starts(page) and (page.panel.button(_BEGIN) or not (page.panel.busy or page.panel.done or page.panel.button(_FILL))):
            return "job"
        if page.panel.busy or page.panel.done or page.panel.button(_FILL):
            return "form"
        if len(page.fields) >= 2 or page.fields and self.button(page, _ONWARDS, _SENDS):
            return "form"
        if self.place_of_resume(page) is not None and not page.panel.button(_BEGIN) and self.button(page, _MORE_STARTS, _BY_HAND) is None and self.button(page, _SENDS):
            return "form"  # a resume and "Apply": that press sends it
        if (self.over or self.step_of()) and (self.place_of_resume(page) is not None or any(
                el.get("role") in _INPUTS or el.get("role") == "AXButton" and any(rx.fullmatch(name_of({**el, "value": ""})) for rx in (_ONWARDS, _SENDS, _REVIEW)) for el in aside(self.page_now)[0])):
            return "form"  # a step that asks for the resume alone, or whose boxes are further down
        if page.panel.button(_BEGIN) or self.button(page, _STARTS, _MORE_STARTS, _BY_HAND):
            return "job"
        if self.button(page, _ONWARDS, _SENDS, _REVIEW) and self.pages:
            return "form"
        return ""

    def accepts(self) -> dict | None:
        """The button that accepts the privacy notice and the terms of use, on a step of the application with nothing else."""
        if not (self.over or self.step_of()):
            return None
        page = [el for el in aside(self.page_now)[0] if not el.get("layer") and all(isinstance(el.get(k), int) for k in ("x", "y", "w", "h"))]
        if any(el.get("role") in _INPUTS for el in page) or not any(_TERMS.search(_text(el)) for el in page if el.get("role") == "AXStaticText"):
            return None
        return next((el for el in page if el.get("role") in ("AXButton", "AXLink") and _usable(el) and _ACCEPTS.fullmatch(name_of({**el, "value": ""}))), None)

    accepted = 0

    async def terms(self) -> None:
        """25 December, the owner: "Accept privacy terms for me". What signs away more is told to them, and left to them."""
        el, step = self.accepts(), self.step_of()
        await self.tells("Reading the terms")
        if el is None:
            return
        name = name_of({**el, "value": ""})
        said = " ".join(_text(t) for t in await self.b._whole(self.page_now) if t.get("role") == "AXStaticText")
        if (more := _SIGNS_AWAY.search(said)) is not None:
            raise Ended(f"This step also speaks of {quote(more[0])}, so {quote(name)} is yours: read it, press it, then say: go on.", "The page needs you")
        may = self.known.get(details.TERMS, "") or self.known.get(details.CONSENT, "")
        if not may:
            self.ask({details.TERMS_ASKED: (f"here it is {quote(name)}. May I, here and in later applications?", ["Yes", "No"], True)})
        self.accepted += 1
        if not may.lower().startswith("y") or self.accepted > 3:
            raise Ended(f"The step with {quote(name)} is yours: press it, then say: go on.", "The page needs you")
        if await self.bring(el, 0) is None or (el := self.accepts()) is None:
            return
        await self.click(el, name)
        await self.until(lambda _: self.accepts() is None or self.step_of() != step, 15, 0.3)
        self.pages += 1
        await self.rest(0.6)

    def only_starts(self, page: Page) -> bool:
        """The page of a job: "Apply" begins the application there, and sends nothing. 24 December, 22:36: beside one box to
        tick ("Save", to keep the job) it was taken for the last button of a form, and left to the user. A form that asks
        for a resume or a consent, and is sent with "Apply", is none: that press is the user's (details.may_send)."""
        if self.place_of_resume(page) is not None and not page.panel.button(_BEGIN):
            return False
        go = self.button(page, _ONWARDS, _SENDS)
        return (go is None or _STARTS.fullmatch(name_of({**go, "value": ""})) is not None) and self.button(page, _STARTS, _MORE_STARTS, _BY_HAND) is not None and not any(
            f.kind != "check" or f.required or not (page.panel.button(_BEGIN) or _KEEPS_JOB.fullmatch(f.name or f.label)) for f in page.fields)

    blocked = False  # the page did not take the last press: only then its "verify you are human" is in the way

    def over_and_sent(self) -> None:
        job = " at ".join(x for x in (self.left.job, self.left.company) if x) or "it"
        rows = [f"Your application for {job} is sent." if job != "it" else "Your application is sent."]
        if self.left.changed:
            names = list(dict.fromkeys(self.left.changed))
            rows.append(f"I corrected or added: {', '.join(names[:25])}.")
        if self.by_simplify:
            rows.append("Answered by Simplify, not from your file:\n" + "\n".join(f"- {k}: {v[:140]}" for k, v in list(self.by_simplify.items())[:12]))
        if self.left.blank:
            rows.append(self.left_empty().strip())
        raise Ended("\n\n".join(rows), "The application is sent", sent=True)

    # -------------------------------------------------------------- from the job to the form
    @staticmethod
    def on_board(page: Page) -> bool:
        return _BOARD.search(urlsplit(page.url).hostname or "") is not None

    def between(self, page: Page) -> dict | None:
        """The button of a board's own steps that leads on to the company's site, also while it is grey."""
        for rx in (*_BETWEEN, *([_BY_HAND] if self.on_board(page) else [])):
            for el in page.controls:
                name = name_of({**el, "value": ""}).replace("\u2019", "'")
                if rx is _TO_FORM and (self.pages or _ONWARDS.fullmatch(name)):
                    continue  # "Continue To Application" under boxes of its own: a form, which is filled in first
                if el.get("role") in ("AXButton", "AXLink") and rx.fullmatch(name) and all(isinstance(el.get(k), int) for k in ("x", "y", "w", "h")):
                    return el
        return None

    passed = 0  # presses in such steps

    async def pass_on(self, page: Page) -> None:
        await self.tells("Going through the job board")
        self.passed += 1
        if self.passed > 30:
            raise Ended("I do not get past the steps of this job board. Go on to the company's own site, then say: go on.", "Stuck on this page")
        if not self.pages:  # what the board's page said about the job: the company's own page says it better
            self.left.job = self.left.company = self.left.resume = self.left.applied = ""
        ready = lambda p: (el := self.between(p)) is None or _usable(el) and not el.get("grey")  # noqa: E731
        ok, page = await self.until(ready, BETWEEN_S)
        if not ok:
            raise Ended("This job board is still busy with its resume or letter. When its button can be pressed, say: go on.", "The page is not ready")
        if (el := self.between(page)) is None:
            return
        name, host = name_of({**el, "value": ""}), urlsplit(page.url).netloc
        if _BY_HAND.fullmatch(name) or _TO_FORM.fullmatch(name.replace("\u2019", "'")):
            await self.tells("Opening the company's own site")
        await self.click(el, name)
        if _BY_HAND.fullmatch(name) or _TO_FORM.fullmatch(name.replace("\u2019", "'")):  # the company's site, in a new tab
            await self.until(lambda p: p.url != "" and urlsplit(p.url).netloc != host and len(p.controls) > 5, 20)
        else:
            await self.until(lambda p: (now := self.between(p)) is None or name_of({**now, "value": ""}) != name, 3)  # not all pages say that a button is grey
        await self.rest(0.4)

    async def start(self, page: Page) -> None:
        if not self.on_board(page):
            self.note_job(page)
        await self.tells(self.applying())
        find = lambda p: self.button(p, _BY_HAND) or self.button(p, _MORE_STARTS) or self.button(p, _STARTS, low=False) or p.panel.button(_BEGIN)  # noqa: E731
        el = find(page)
        bare = lambda url: url.split("#")[0]  # noqa: E731
        at = bare(page.url), name_of(el)
        self.starts[at] = self.starts.get(at, 0) + 1
        if self.starts[at] > 3:  # it was pressed ten times, and every other press closed what the one before had opened
            raise Ended(f"I pressed {quote(at[1])} three times, but no application came up. Open the form yourself, then say: go on.", "The page needs you")
        was, url, windows = page.look, page.url, any(c.get("layer") == "dialog" for c in page.controls)
        await self.click(el)
        for _ in range(3):
            # 25 December, 00:30: Simplify's panel opened between the look and the press, the page became narrower, and
            # "Apply" was missed by 170 pixels. It is still there, and somewhere else: the press went beside it.
            missed = lambda p, at=el: p.url == url and (now := find(p)) is not None and name_of(now) == name_of(at) and max(abs(a - b) for a, b in zip(_mid(now), _mid(at), strict=True)) > 12 and any(c.get("layer") == "dialog" for c in p.controls) == windows  # noqa: E731
            _, page = await self.until(lambda p, missed=missed: missed(p) or p.url != url or p.look != was, 8, 0.3)
            if not missed(page):
                break
            await self.rest(0.5)  # until the panel is open
            page = await self.read()
            if not missed(page):
                break
            el = find(page)
            await self.click(el)
        if page.url != url and bare(page.url) == bare(url) and find(page) is not None:
            # 25 December: only "#start" was added, the application was still on its way, and "Apply Now" was pressed again.
            _, page = await self.until(lambda p: self.over or find(p) is None or len(p.fields) >= 2 or bare(p.url) != bare(url), 15, 0.3)
        if self.on_board(page):
            _, page = await self.until(lambda p: self.between(p) is not None or not self.on_board(p) or self.signed_out(p), 15)
            if self.signed_out(page):
                raise Ended("This job board wants you to sign in first. I leave passwords to you. When you are in, say: go on.", "The page needs you")
        await self.rest(0.6)

    @staticmethod
    def signed_out(page: Page) -> bool:
        return re.search(r"/(?:sign-?(?:in|up)|log-?in|register|auth)\b", urlsplit(page.url).path, re.I) is not None

    def window(self) -> str:
        """The title of the window: "Job Application for Data Intern at Lumen Capital"."""
        title = getattr(self.b, "app_title", None)
        return (title() if callable(title) else "") or ""

    def note_job(self, page: Page) -> None:
        if not self.left.company:
            job, company = page.panel.job()
            self.left.job = job or self.left.job
            path = [p for p in urlsplit(page.url).path.split("/") if p and not re.fullmatch(r"[a-z]{2}(?:-[A-Z]{2})?|jobs?|careers?|apply", p)]
            if re.fullmatch(r"(?:current |all )?(?:openings?|careers?|jobs)", company, re.I):
                company = ""
            host = urlsplit(page.url).netloc.split(":")[0].split(".")
            if "myworkdayjobs" in host:  # its card has the name of the legal entity, and the questions the short one
                shown = " ".join([self.window(), *map(_text, page.texts)])
                m = re.search(r"[\W_]*".join(host[0]), shown, re.I)  # "clearwaterhouse" is Clearwater House
                company = m[0] if m else company or host[0]
            slug = path[0] if path and len(path[0]) > 2 else ""
            if not company and re.search(r"\d{4}", slug) and _JOB_WORDS.search(slug.replace("-", " ")):
                slug, company = "", last_of_title(self.window())  # "/jobs/18570954-summer-intern-engineering": no company
            self.left.company = company or company_of(slug, self.window(), [_text(t) for t in page.texts])
        if not self.left.job:
            self.left.job = job_title([t for t in page.texts if t["y"] < 0.75 * page.frame.height], self.window())
        if not self.pages and not page.fields and re.search(r"united states|\busa?\b|america", self.known.get("country", "united states"), re.I):
            heads = [t for t in map(_text, page.texts) if len(t) < 90]
            self.left.abroad = any(_ABROAD.search(t) for t in heads[:40]) and not any(_AT_HOME.search(t) for t in heads)
        if not self.left.resume or not Path(self.left.resume).expanduser().is_file():
            self.left.resume = details.resume_for(self.left.job, self.known, self.b.task) or self.left.resume

    # -------------------------------------------------------------- Simplify
    def standing(self, page: Page) -> tuple:
        """All that can be filled in or pressed on the whole page, wherever it stands. 24 December, 23:36: Simplify put in
        nine jobs, one under the other. Only the fields on the screen were watched, so the page seemed to be done."""
        edge = min((el["x"] for el in page.panel.items), default=1 << 30)
        rows = tuple((el.get("role"), name_of({**el, "value": ""}), str(el.get("value") or "")) for el in self.page_now
                     if not el.get("layer") and (el.get("role") in _INPUTS or el.get("role") == "AXButton") and isinstance(el.get("x"), int) and el["x"] < edge)  # fmt: skip
        return rows or page.values()

    left_at: tuple | None = None  # how the page stood when Simplify was done with it; None: that was not waited for

    async def settled(self, quiet: float = SEEN_DONE_S, most: float = 120.0) -> bool:
        """Waits while somebody else still fills in the page. True when it did change: what was read before is old."""
        page = await self.read()
        was, since, began, moved = self.standing(page), time.monotonic(), time.monotonic(), False
        while time.monotonic() - began < most and (page.panel.busy or time.monotonic() - since <= (STALE_S if moved else quiet)):
            await self.rest(0.4)
            page = await self.read()
            if (now := self.standing(page)) != was:
                was, since, moved = now, time.monotonic(), True
        self.left_at = was
        self.b._log("apply_settled", seconds=round(time.monotonic() - began, 1), moved=moved)
        return moved

    async def simplify(self, page: Page, again: bool = False) -> Page:
        """Lets it fill in this page, and waits until nothing changes any more. On Workday its panel still says that the
        page before is complete, so the fields themselves are watched too."""
        key = self.page_key(page)
        # Not there on one page, as that one was slow, it may be there on the next.
        if key in self.left.filled and not again or not self.left.simplify and not page.panel.items:
            return page
        if not page.panel.items:
            await self.tells("Waiting for Simplify")
            _, page = await self.until(lambda p: bool(p.panel.items), 15 if self.has_panel else 6)
        if not page.panel.items or _LOGGED_OUT.search(page.panel.said):
            self.left.simplify = bool(page.panel.items)
            self.left.filled.add(key)
            return page
        self.left.simplify = True
        if not again and page.panel.button(_FILL) is not None and not page.panel.busy and await self.been_here():
            self.left.filled.add(key)
            self.left_at = self.standing(page)
            self.b._log("apply_filled_before")
            return page
        await self.tells("Letting Simplify fill it in")
        began, moved, pressed = time.monotonic(), time.monotonic(), 0
        was, filling = (page.panel.said, self.standing(page)), not self.pages  # on a later step "complete" may be the step before
        worked = False
        while time.monotonic() - began < AUTOFILL_S:
            fill = page.panel.button(_FILL)
            if not page.panel.busy and fill is not None and not page.panel.done and pressed < 2 and time.monotonic() - moved > (0.8 if not pressed else 6):
                pressed += 1
                await self.click(fill)
                moved = time.monotonic()
            elif (skills := page.panel.button(_SKILLS)) is not None and time.monotonic() - moved > 1:
                await self.click(skills)  # those of the user's profile that the job asks for, chosen by Simplify
                moved = time.monotonic()
            await self.rest(0.6)
            page = await self.read()
            now = (page.panel.said, self.standing(page))
            worked = worked or bool(page.panel.items) and not page.panel.done and page.panel.busy
            if now != was:
                filling = filling or now[1] != was[1]
                was, moved = now, time.monotonic()
            quiet = time.monotonic() - moved
            if quiet > REVIEW_S and self.pages and not page.panel.busy and self.only_to_send(page):
                break
            stale = not worked and self.pages > 0 and page.panel.said == self.said_before
            if page.panel.done and quiet > (SEEN_DONE_S if worked and filling else STALE_S if stale and filling else QUIET_S if filling else 2.3 * QUIET_S) or not page.panel.done and not page.panel.busy and not page.panel.button(_FILL) and quiet > 6 or quiet > 45:
                break
        self.left.filled.add(key)
        self.left_at = self.standing(page)
        self.b._log("apply_simplify", seconds=round(time.monotonic() - began, 1), counts=page.panel.counts, done=page.panel.done)
        return page

    def only_to_send(self, page: Page) -> bool:
        """The review at the end: the button that sends it, and nothing on the whole page to fill in. 24 December: 12
        seconds were waited there for Simplify."""
        edge = min((el["x"] for el in page.panel.items), default=page.frame.width)
        named = any(re.match(r"\W*(?:current step \d+ of \d+\W*)?review\b", t, re.I) and len(t) < 60 for t in self.all_texts())
        return named and not page.fields and self.button(page, _SENDS) is not None and not any(
            el.get("role") in _INPUTS and not el.get("layer") and isinstance(el.get("x"), int) and el["x"] < edge for el in self.page_now)

    async def at_the_last_step(self) -> bool:
        """Only the button that sends it is left: "Review", or "Submit application", with nothing on the whole page to
        fill in and no place that takes a resume."""
        page = await self.look()
        button = self.button(page, _SENDS)
        if page.fields or button is None and not any(re.match(r"\W*(?:current step \d+ of \d+\W*)?review\b", t, re.I) for t in self.all_texts()):
            return False
        if (seen := await self.survey()) is None:
            return False
        page = seen[0]
        place, button = self.place_of_resume(page), self.button(page, _SENDS)
        if page.fields or button is None or place is not None and place[2]:
            return False
        sends = re.fullmatch(r"\W*submit (?:(?:my|your|the) )?application\W*", name_of({**button, "value": ""}), re.I) is not None
        return self.only_to_send(page) or sends and not any(el.get("role") in _INPUTS and not el.get("layer") for el in aside(self.page_now)[0])

    async def replace_resume(self) -> None:
        """ "Replace the old resume with my new one", with a form in front: the other file is taken away, theirs is put
        there, and nothing else on the page is touched. The owner: this is what it is for, so nothing is asked."""
        page = await self.read()
        self.note_job(page)
        self.left.resume = details.resume_for(self.left.job, self.known, self.b.task) or self.left.resume
        if not self.left.resume:
            self.ask({"Resume": ("I do not know which file is your resume", [], True)})
        want, was = Path(self.left.resume).expanduser(), self.left.simplify
        if not want.is_file():
            self.ask({"Resume": (f"the file {want.name} is not there", [], True)})
        self.left.simplify = False  # asked for by itself: Simplify has nothing to do with it
        self.open, self.failed, self.seen, self.at_end = {}, {}, set(), False
        await self.tells("Replacing the resume")
        try:
            whole = await self.survey() is not None
            if not whole:
                await self.top()
            for _ in range(SCREENS):
                if "resume" in self.seen or "Resume" in self.open or self.b._stopping():
                    break
                if whole:
                    if (seen := await self.survey()) is None:
                        whole = False  # it cannot be read at once any more: screen by screen from here
                        continue
                    page, lower = seen
                    if (at := self.resume_waits(page)) is None or not await self.bring(at, lower):
                        break
                    if not await self.file(await self.look()):
                        break
                elif not await self.file(await self.look()) and not await self.scroll(self.b._stride(680)):
                    break
        finally:
            self.left.simplify = was
        if why := self.open.get("Resume", ("",))[0]:
            self.end(f"I could not replace the resume: {why}.".replace("..", "."), "Resume not replaced")
        if self.attached:
            self.end(f"The resume is replaced: {quote(want.name)} is attached now.", "Resume replaced")
        if "resume" in self.seen:
            self.end(f"Your resume {quote(want.name)} is attached already.", "Resume attached")
        self.end("I see no place for a resume on this page that I can get at.", "Resume not replaced")

    async def been_here(self) -> bool:
        """This page was filled in by an earlier run: the user's own resume is there, and Simplify only ever puts its own.
        25 December: each "Apply with Simplify" on one page filled it in anew, and the resume was swapped again (12 s)."""
        want = self.left.resume
        if not want or (seen := await self.survey()) is None or (place := self.place_of_resume(seen[0])) is None:
            return False
        if not any(same_file(_text(t), want) for t in place[1]) or other_resume(place[1], want) is not None:
            return False
        needed = [f for f in seen[0].fields if f.required]
        return len(needed) >= 2 and 2 * sum(bool(f.value) for f in needed) >= len(needed)

    said_before = ""  # what Simplify's panel said when the page before was left
    has_panel = False  # it was seen during this application

    def step_name(self) -> str:
        """Which step of a Workday form this is. All of them stand in the row at the top; this one is its heading as well."""
        said = [_text(el) for el in self.page_now if el.get("role") == "AXStaticText" and not el.get("layer")]
        twice = [n for n in _WORKDAY if said.count(n) >= 2]
        return twice[0] if len(twice) == 1 and sum(n in said for n in _WORKDAY) >= 3 else ""

    def page_key(self, page: Page) -> str:
        """One name for this page of the application, whatever is typed in it: the address, and the step it is at."""
        u = urlsplit(page.url)
        step = next((t for t in map(_text, page.texts) if re.fullmatch(r"(?:current )?step \d+ of \d+.*", t, re.I)), "")
        heads = [_text(t) for t in page.texts if forms._HEADINGS["them"].fullmatch(details.clean_label(_text(t))) or re.fullmatch(r"my (?:information|experience)|voluntary disclosures|application questions.*|self identify|review", _text(t), re.I)]
        return f"{u.netloc}{u.path}|{step}|{self.step_name() or (heads[-1] if heads and not step else '')}|{self.pages}"

    # -------------------------------------------------------------- one page of the form
    async def form(self, page: Page) -> None:
        self.note_job(page)
        if not self.stage:
            await self.tells(self.applying())
        if await self.at_the_last_step():
            # 28 December: on the last page it asked for the resume once more, and turned the page 30 times.
            self.open = {}
            return await self.onwards()
        page = await self.simplify(page)
        await self.open_school()
        self.read_out = set()
        self.open = {}
        self.failed = {}
        for walk in range(WALKS):
            await self.tells("Checking the answers" if walk else self.filling())
            self.touched = self.unsigned = False
            self.seen = set()
            await self.walk()
            page = await self.read()
            if walk < WALKS - 1 and (page.panel.busy or page.panel.button(_SKILLS)):  # it had only seemed to be done
                await self.simplify(page, again=True)
                self.open, self.failed = {}, {}
            elif not self.touched:
                break
            self.b._log("apply_walk", n=walk + 1)
        if self.left.simplify and self.open.get("Resume", ("",))[0] == UNATTACHED:  # once more, now that all else is done
            await self.settled(QUIET_S)
            for k in ("resume", "resume off", "resume at"):
                self.failed.pop(k, None)
            self.open, self.seen = {}, set()
            await self.walk()
        needs = {k: v for k, v in self.open.items() if v[2]}
        if needs:
            self.ask(needs)
        await self.onwards()

    opened_school: set[str] = frozenset()

    async def open_school(self) -> None:
        """28 December: a section for the school that is empty until "Add" is pressed. Once on a page, when their file has a
        school and the whole page has no box for one."""
        if not self.known.get("school") or (seen := await self.survey()) is None:
            return
        key = self.page_key(seen[0])
        if key in self.opened_school or any(_kind(f) == "school" for f in seen[0].fields) or self.adds_school() is None:
            return
        school = self.known["school"].lower()
        if self.entries() or any(school in _text(el).lower() for el in seen[0].texts):
            return  # the schools are listed already, each with its buttons
        self.opened_school = self.opened_school | {key}
        if await self._press(self.adds_school):
            self.b._log("apply_school_opened")
            self.touched = True
            await self.rest(0.6)

    async def walk(self) -> None:
        """Every field of the page, made to say what it should: all of them are read at once, and the page is moved only to
        those that need something. Screen by screen, from its top to its end, where that cannot be done."""
        if await self.by_survey():
            return
        self.b._log("apply_screen_walk", why=self.no_survey or "a field was lost three times")
        await self.top()
        self.at_end = False
        for _ in range(SCREENS):
            await self.screen()
            if self.at_end or self.b._stopping():
                return
            self.at_end = not await self.scroll(self.stride())

    def stride(self) -> int:
        """How far the wheel goes to the next screen. Zen moves 35 pixels for 100 of it, so 680 was a quarter of a window
        and a page took 27 turns (28 December). Where that is known, two thirds of the window: what is in the last third
        comes by once more."""
        pull = PULLS.get(self.browser())
        if pull is None or pull >= 0.9:
            return self.b._stride(680)
        roof, floor = self.b._seen(self.frame())
        return round(0.65 * (floor - roof) / pull)

    async def by_survey(self) -> bool:
        """24 December: Simplify had filled in all but three boxes, and the page was turned 45 times to look at them. False:
        the rest is for the old way."""
        lost = 0
        for _ in range(150):
            if self.b._stopping():
                return True
            if (seen := await self.survey()) is None:
                return False
            page, lower = seen
            if (at := self.resume_waits(page)) is not None:
                tries = self.failed.get("resume at", 0)
                self.failed["resume at"] = tries + 1
                here = await self.look() if tries < 6 and await self.bring(at, lower) else None
                if here is not None and await self.file(here):
                    continue
                # 28 December, 17:58 and 18:04: "I could not attach it", and nothing had been pressed. The right file may be
                # there by now; or its place is at the lower edge of the window, and the page goes no further.
                if "resume" not in self.seen and tries < 2:
                    await self.rest(0.5)
                    continue
                if "resume" not in self.seen:
                    self.seen.add("resume")
                    self.open.setdefault("Resume", (UNATTACHED, [], True))
                if self.open.get("Resume", ("",))[0] == UNATTACHED:
                    self.why_not_attached(here, tries)
                continue
            todo = None
            for f in page.fields:
                key = self.key(f)
                if key in self.seen:
                    if not self.is_twin(f, page):
                        continue
                    key += "#2"
                elif f.hint == _BELOW and self.met(f):
                    continue
                if self.at_rest(f):  # right as it is, or only to be asked about: nothing is pressed
                    self.seen.add(key)
                    await self.field(f, page)
                    continue
                todo = f, key
                break
            if todo is None:
                return True
            f, key = todo
            here = await self.bring(f.el, lower, f)
            if here is None:
                lost += 1
                self.b._log("apply_lost", label=f.name[:80])
                if lost > 2:
                    return False  # another way to find it: screen by screen
                await self.rest(0.4)
                continue
            if await self.together(f, here):
                continue
            self.seen |= {key, self.key(here)}
            await self.field(here, await self.look())
        return True

    def why_not_attached(self, page: Page | None, tries: int) -> None:
        """One line for the log. 28 December, on a site of SuccessFactors: "I could not attach it", and nothing said why."""
        place = self.place_of_resume(page) if page is not None else None
        _, files, puts = place or (None, [], [])
        said = ", ".join(f"{el.get('role')} {name_of(el)[:30]!r} at {el.get('x')},{el.get('y')}" for el in puts[:4]) or "none"
        where = "found" if place else "not found" if page is not None else "not brought into view"
        print(f"resume not attached: try {tries + 1}, its place {where}, {len(files)} file(s) there, buttons: {said}", file=sys.stderr, flush=True)

    def at_rest(self, f: Field) -> bool:
        """Whether `field` will press nothing for this one."""
        ways = self.ways(f)
        if not f.name:
            return True
        if self.declares(f):
            return not self.signs(f)
        if f.el.get("signature") and not f.value and not self.may_sign().lower().startswith("y"):
            return True  # theirs to type: `field` only writes that down
        if f.kind == "check":
            return not re.match(r"no\b", ways[0], re.I) if f.value and ways else bool(f.value) or not ways
        if not ways and f.options and not f.value.strip():
            # Its choices stand on the page. 24 December: a long page was turned from end to end for each "I currently work
            # here", to press nothing there.
            asks, names = f.asks or f.label, [n for n, _ in f.options]
            return not follows(asks) and by_what_they_are(asks, names, self.known) is None and not self.offices(f, names) and not details.asks_consent(asks, names)
        if not ways:  # an empty one: its choices are looked at, or it follows from the question before
            return bool(f.value.strip()) or (f.kind == "text" or not f.required and not f.options) and not follows(f.asks or f.label)
        if self.failed.get(self.key(f), 0) >= 2 or self.key(f) in self.unread:
            return True
        if (self.key(f), ways[0]) in self.read_out and f.value.strip():
            return True  # its list was read to the end and has no such line: it is asked about, where it stands
        if f.kind == "checks":
            want = self.to_tick(f, ways)
            return self.taken.get((self.key(f), ways[0])) == _BELOW or want is not None and all(is_on(el) == (i in want) for i, (_, el) in enumerate(f.options))
        return self.is_right(f, ways)

    @property
    def pull(self) -> float:
        return PULLS.get(self.browser(), 1.0)

    @pull.setter
    def pull(self, worth: float) -> None:
        PULLS[self.browser()] = worth

    def browser(self) -> str:
        name = getattr(self.b, "frontmost_app", None)
        return (name() if callable(name) else "") or ""

    def at_the_end(self, turned: int, roof: int, floor: int) -> bool:
        """The page stands at its top or its foot after this turn, which may have been cut short there."""
        ys = [(x["y"], x["y"] + x["h"]) for x in self.page_now if not x.get("layer") and all(isinstance(x.get(k), int) for k in ("y", "h"))]
        return not ys or (max(b for _, b in ys) <= floor + 60 if turned > 0 else min(a for a, _ in ys) >= roof - 60)

    async def bring(self, el: dict, lower: int, f: Field | None = None) -> Field | dict | None:
        """Moves the page until this element stands well inside the window, in one go when the wheel is known. The field as
        it is on the screen then; None when it does not get there."""
        name, y = name_of({**el, "value": ""}) or _text(el), el["y"] - lower
        last = max((o["y"] + o["h"] for _, o in f.options), default=el["y"]) - lower if f is not None else y  # a place above the window is no tall one
        tall, was, turned, before = max(el["h"], last - y), y, 0, []
        for go in range(7):
            page = await self.look()
            roof, floor = self.b._seen(page.frame)
            shown = floor - roof
            same = [x for x in self.page_now if not x.get("layer") and isinstance(x.get("y"), int) and (x.get("role") == el.get("role") or el.get("own_list")) and abs(x["x"] - el["x"]) < 8 and (name_of({**x, "value": ""}) or _text(x))[:110] == name[:110]]
            if not same:
                return None
            # Of several with the same name the one that went as far as the page did.
            went = shifted(before, self.page_now) if go else 0
            now = min(same, key=lambda x: abs(x["y"] - (y - (went or 0))))["y"]
            moved = was - now
            if go and abs(moved) > 8 and turned * moved > 0 and (moved / turned > self.pull or not self.at_the_end(turned, roof, floor)):  # the end of the page cuts a long turn short
                self.pull = max(0.1, min(4.0, moved / turned))
            stuck = go > 0 and abs(moved) <= 8
            y = now
            low = 0.62 if f is not None and f.kind == "popup" else 0.8  # room for its list
            # Where a turn would put it, and only too tall for the room that was wanted: to turn the wheel by nothing is a
            # step that moves nothing (-3, 3 and 0 pixels in a form of 28 December).
            there = stuck or abs(now - roof - 0.3 * shown) <= 8
            if now >= roof + 0.14 * shown and (now + min(tall, 0.6 * shown) <= roof + low * shown or there and now + el["h"] < floor - 8):
                if f is None:
                    return el
                near = [x for x in page.fields if abs(x.el["y"] - now) < 12 and abs(x.el["x"] - el["x"]) < 8] or [x for x in page.fields if self.key(x) == self.key(f) and abs(x.el["y"] - now) < 60]
                return near[0] if near else None
            if stuck and go > 2:
                return None
            was, turned, before = now, round((now - roof - 0.3 * shown) / self.pull), self.page_now
            await self.wheel(turned)
        return None

    async def wheel(self, dy: int) -> None:
        """Turns the page, and waits until it stands still."""
        await self.do(self.b._scroll(max(-30000, min(30000, dy))))
        before, end = None, time.monotonic() + 1.5
        while time.monotonic() < end:
            frame = self.frame()
            controls = await self.controls(frame)
            now = [el["y"] for el in self.page_now if isinstance(el.get("y"), int)][:40]
            if now and now == before:
                self.stood = self.changed_since, frame, controls  # the reading that follows need not ask for them once more
                return
            before = now
            await self.rest(0.07)

    def resume_waits(self, page: Page) -> dict | None:
        """The place of the resume in the whole page, when another one is there or none."""
        want = self.left.resume
        if not want or "resume" in self.seen or (place := self.place_of_resume(page)) is None:
            return None
        head, files, puts = place
        if (any(same_file(_text(t), want) for t in files) or self.shows_it(want)) and other_resume(files, want) is None:
            self.seen.add("resume")
            self.open.pop("Resume", None)
            return None
        return min((*files, *puts), key=lambda el: el["y"], default=head)

    # -------------------------------------------------------------- several boxes in one reply
    alone: set[str] = frozenset()  # did not take what was sent with others: one at a time from then on

    def of_a_batch(self, f: Field) -> list[str]:
        """What may go to this box in one reply with others, [] when it is to have its own turn: nothing may open at it
        while it is filled, nothing may hang on it, and what it says must be readable afterwards."""
        el, key, hint = f.el, self.key(f), f"{f.label} {f.hint}"
        if (not f.name or key in self.seen or key in self.alone or key in self.unread or key in self.doubted or self.failed.get(key)
                or f.hint == _BELOW or f.others or el.get("grey") or el.get("seen") or el.get("own_list") or el.get("blind") or el.get("signature") or el.get("layer")):  # fmt: skip
            return []
        asks = f.asks or f.label
        if follows(asks) or _ELSE_OTHER.search(asks.replace("\u2019", "'")) or self.declares(f) or details.asks_consent(asks, [n for n, _ in f.options]):
            return []
        ways = self.ways(f)
        if not ways or (key, ways[0]) in self.read_out or f.kind != "checks" and self.is_right(f, ways):
            return []
        if f.kind == "check":
            return ways if not f.value and re.match(r"y|agree|tick|check|ok|sure", ways[0], re.I) else []
        if f.kind == "radio":
            i = pick(f, ways, [n for n, _ in f.options])
            return ways if i is not None else []
        if f.kind == "checks":
            return ways if not self.goes_on(f) and self.to_tick(f, ways) else []
        # A box to type in: none that suggests (a place, a school, an address), none with a calendar, no code or secret.
        if f.kind != "text" or el.get("role") not in ("AXTextField", "AXTextArea") or _is_place(f, ways) or _kind(f) in ("school", "address"):
            return []
        value = ways[0]
        if "\n" in value or "\t" in value or len(value) >= (500 if el.get("role") == "AXTextArea" else 120) or _ASIDE.search(hint):
            return []
        return [] if details.whole_date(value) or details.date_part(value, "month") and details.date_part(value, "year") else ways

    def to_click(self, f: Field, ways: list[str]) -> list[dict]:
        """What is pressed for it."""
        if f.kind == "radio":
            return [f.options[pick(f, ways, [n for n, _ in f.options])][1]]
        if f.kind == "checks":
            want = self.to_tick(f, ways)
            return [el for i, (_, el) in enumerate(f.options) if is_on(el) != (i in want)]
        return [f.el]

    def in_one_go(self, fields: list[Field], first: Field, lower: int, window: Page) -> list[tuple[Field, list[str]]]:
        """The boxes from `first` on that stand wholly in the window and may be filled together. It ends at the first
        one that needs something of another kind: that may change what comes after it."""
        roof, floor = self.b._seen(window.frame)
        bar = self.button(window, _ONWARDS, _SENDS)
        under = bar["y"] - 12 if bar is not None and bar["y"] > 0.8 * floor else floor - 0.08 * (floor - roof)
        stands = [(el.get("role"), el["x"], el["y"]) for el in self.page_now if not el.get("layer") and all(isinstance(el.get(k), int) for k in ("x", "y"))]

        def placed(el: dict) -> dict | None:
            y = el["y"] - lower
            if y < roof + 0.1 * (floor - roof) or y + el["h"] > under:
                return None
            there = any(role == el.get("role") and abs(x - el["x"]) < 4 and abs(was - y) < 4 for role, x, was in stands)
            return {**el, "y": y} if there else None

        out: list[tuple[Field, list[str]]] = []
        start = next((i for i, x in enumerate(fields) if x is first), None)
        for f in fields[start:] if start is not None else []:
            if self.key(f) in self.seen or self.at_rest(f):
                continue
            ways = self.of_a_batch(f)
            here = replace(f, el=placed(f.el), options=[(n, placed(el)) for n, el in f.options]) if ways else None
            if here is None or here.el is None or any(el is None for _, el in here.options) or len(out) >= TOGETHER:
                break
            out.append((here, ways))
        return out

    @staticmethod
    def held(page: list[dict]) -> dict[tuple, list[dict]]:
        """Everything on the whole page that holds an answer, by what it is called and where in its row it stands."""
        out: dict[tuple, list[dict]] = {}
        for el in sorted((el for el in page if el.get("role") in _INPUTS and not el.get("layer") and all(isinstance(el.get(k), int) for k in ("x", "y", "w", "h"))), key=lambda el: (el["y"], el["x"])):
            name = str(el.get("title") or el.get("label") or "")
            out.setdefault((el["role"], name, el["x"]), []).append(el)
        return out

    async def together(self, f: Field, here: Field) -> bool:
        """Fills this box and those under it that are just as plain in one reply, reads the page once, and checks each as
        by itself. A reply of its own for each cost 2.2 s a box; so did each tick of a row. False: there is only one thing
        to press."""
        if (seen := await self.survey()) is None:  # the page as it stands now: `bring` may have turned it
            return False
        page, lower = seen
        window = await self.look()
        if self.hangs or any(el.get("layer") in ("menu", "popover", "dialog", "sheet") for el in window.controls):
            return False
        key = self.key(f)
        first = next((x for x in page.fields if self.key(x) == key and abs(x.el["y"] - lower - here.el["y"]) < 12), None)
        batch = self.in_one_go(page.fields, first, lower, window) if first is not None else []
        if sum(len(self.to_click(*t)) for t in batch) < 2:
            return False  # one thing to press: its own turn is as quick
        before = self.held(self.page_now)
        # Each box by what it is called and which of that name it is: its place on the page may not be the same afterwards.
        where = {(el["role"], el["x"], el["y"]): (k, i) for k, els in before.items() for i, el in enumerate(els)}
        # From the lowest up: a line that comes or goes under a box ("This field is required") moves only what is done
        # already, and the list that a browser opens under a box never lies over the next one.
        batch.sort(key=lambda t: (max(el["y"] for el in self.to_click(*t)), t[0].el["x"]), reverse=True)
        lines, typed, meant = [], [], {}
        for n, (x, ways) in enumerate(batch):
            label = details.clean_label(x.label)
            if x.kind == "text":
                typed.append(ways[0])
                lines += [self.b._click(*_mid(x.el), self.frame(), label or "it"), *(["press cmd+a"] if x.value else []), f"type {quote(ways[0])}"]
                if n == len(batch) - 1 and x.el.get("role") == "AXTextField":
                    lines.append("press tab")  # out of the last box: nothing of the browser's stays open over the page
            else:
                if x.kind == "radio":
                    self.taken[self.key(x), ways[0]] = x.options[pick(x, ways, [n for n, _ in x.options])][0].strip()
                for el in self.to_click(x, ways):
                    name = next((n for n, o in x.options if o is el), "") or label
                    lines.append(self.b._click(*_mid(el), self.frame(), name or "it"))
            for el in (*self.to_click(x, ways), *(o for _, o in x.options)):
                if at := where.get((el.get("role"), el["x"], el["y"])):
                    meant[at] = ways[0] if x.kind == "text" else None
        self.b._log("apply_together", boxes=len(batch), lines=len(lines))
        await self.do(*lines)
        if self.b._stopping():
            return True
        await self.read()
        after = self.held(self.page_now)

        def find(el: dict) -> dict | None:
            at = where.get((el.get("role"), el["x"], el["y"]))
            there = after.get(at[0], []) if at else []
            if at and len(there) == len(before[at[0]]):
                return there[at[1]]
            return min((o for o in there if abs(o["y"] - el["y"]) < 60), key=lambda o: abs(o["y"] - el["y"]), default=None)

        done: list[str] = []
        for x, ways in batch:
            els = [find(el) for _, el in x.options] if x.options else [find(x.el)]
            if any(el is None for el in els):
                right = False
            elif x.kind == "text":
                got = replace(x, el=els[0], value=str(els[0].get("value") or ""))
                right = agrees(got, ways)
            elif x.kind == "check":
                right = is_on(els[0])
            else:
                got = replace(x, options=[(n, el) for (n, _), el in zip(x.options, els, strict=True)], value=next((n for (n, _), el in zip(x.options, els, strict=True) if is_on(el)), ""))
                right = self.is_right(got, ways) if x.kind == "radio" else [i for i, el in enumerate(els) if is_on(el)] == sorted(self.to_tick(x, ways))
            self.b._log("apply_field", label=x.name[:80], kind=x.kind, ok=right, together=True)
            if right:
                self.seen.add(self.key(x))
                self.touched = True
                done.append(x.name)
                self.open.pop(x.name, None)
            else:
                self.alone = self.alone | {self.key(x)}  # it goes the old way, by itself
        self.left.changed += reversed(done)  # in the order of the page, for what is said of it at the end
        await self.gone_astray(before, after, typed, meant)
        return True

    async def gone_astray(self, before: dict, after: dict, typed: list[str], meant: dict[tuple, str | None]) -> None:
        """Whether a box that nothing was meant for says something new: a page that moved between the reading and the
        typing. Words of ours are taken out again, a tick is taken back; what cannot be is asked about, never sent."""
        bare = lambda v: re.sub(r"[^a-z0-9]", "", str(v or "").lower())  # noqa: E731
        ours = [bare(v) for v in typed]
        astray = []
        for k, els in after.items():
            was = before.get(k, [])
            same = len(was) == len(els)
            ours_here = [v for at, v in meant.items() if at[0] == k]  # for when one of this name came or went
            for i, el in enumerate(els):
                if same and (k, i) in meant or not same and str(el.get("value") or "") in ours_here:
                    continue
                old = was[i] if same else None
                new = str(el.get("value") or "")
                at = k, i  # by its place in its row, which holds when the page is turned
                if old is not None and new == str(old.get("value") or ""):
                    continue
                if el["role"] in ("AXCheckBox", "AXRadioButton"):
                    if old is not None and is_on(old) != is_on(el):
                        astray.append((at, el, old))
                    continue
                # One of ours, alone or after what stood there, cut short by the box or with "+1" before it. Not a line that
                # the site puts together itself ("Sam Rivers" out of the two names).
                said, had = bare(new), bare((old or {}).get("value"))
                if len(said) >= 2 and new not in [str(o.get("value") or "") for o in was] and any(v and (said.endswith(v) and said[: -len(v)] in ("", had, "1") or len(said) >= 3 and v.startswith(said)) for v in ours):
                    astray.append((at, el, old))
        for (k, i), el, old in astray:
            name = k[1] or "a box"
            self.b._log("apply_astray", label=name[:80], role=k[0])
            back = str((old or {}).get("value") or "")
            done = False
            if el["role"] != "AXRadioButton" and el["role"] not in forms.POPUPS and await self.bring(el, 0) is not None:
                await self.read()  # `bring` may have turned the page: where it stands now
                if len(there := self.held(self.page_now).get(k, [])) > i:
                    if el["role"] == "AXCheckBox":
                        await self.click(there[i], name)
                    else:
                        await self.click(there[i], name, "press cmd+a", f"type {quote(back)}" if back else "press delete", "press tab")
                    await self.read()
                    now = self.held(self.page_now).get(k, [])
                    done = len(now) > i and (is_on(now[i]) == is_on(old or {}) if el["role"] == "AXCheckBox" else str(now[i].get("value") or "") == back)
            if not done:
                self.open[f"{details.clean_label(name)} (changed by mistake)"] = (f"it says {quote(str(el.get('value') or '')[:60])}, which was not meant for it. Put it right, then say: go on", [], True)
            self.touched = True

    async def screen(self) -> None:
        """Every field that is on the screen now. After each change the page is read again: it may show new questions."""
        for _ in range(60):
            page = await self.look()
            if await self.file(page):
                continue
            todo = next((f for f in page.fields if self.key(f) not in self.seen and self.reachable(f, page) and not (f.hint == _BELOW and self.met(f))), None)
            if todo is None and (todo := next((f for f in page.fields if self.is_twin(f, page) and self.reachable(f, page)), None)) is not None:
                self.seen.add(self.key(todo) + "#2")
            if todo is None:
                return
            self.seen.add(self.key(todo))
            await self.field(todo, page)

    def is_twin(self, f: Field, page: Page) -> bool:
        """Another empty field with the words of one that is done. 24 December: a form asked "How did you hear about this
        job?" twice, the second was passed over, and the page refused to go on."""
        k = self.key(f)
        if k not in self.seen or k + "#2" in self.seen or f.kind not in ("text", "popup") or f.value.strip() or f.others or f.whole or f.name in self.open:
            return False
        return bool(f.el.get("invalid")) or f.required and any(x is not f and self.key(x) == k and x.value.strip() for x in page.fields)

    def met(self, f: Field) -> bool:
        """The question of these boxes had its turn, further up. A long one is told by how it begins."""
        return any(k.startswith(f.key[:90]) for k in self.seen)

    def key(self, f: Field) -> str:
        return f"{f.key}|{(f.asks or f.whole or '').lower()}"

    def reachable(self, f: Field, page: Page) -> bool:
        roof, floor = self.b._seen(page.frame)
        last = max((o["y"] + o["h"] for _, o in f.options), default=0)
        low = max(f.el["y"] + f.el["h"], last if last - f.el["y"] < 0.5 * (floor - roof) else 0)
        bar = self.button(page, _ONWARDS, _SENDS)
        under = bar["y"] - 12 if bar is not None and bar["y"] > 0.8 * floor else floor - 0.03 * page.frame.height
        return low <= under or self.at_end or low <= floor and f.el["y"] < roof + 0.25 * (floor - roof)

    def ways(self, f: Field) -> list[str]:
        """The user's answer to this field, in all the ways that they gave."""
        if not f.others and (said := says_itself(f.label, [n for n, _ in f.options])):
            return self.ways(replace(f, asks=said, label=said))
        if out := [*self.ways_of(f), *(yes_or_no(f.asks or f.label, self.known) if not f.others else [])]:
            return out
        if (year := details.school_year(f.asks or f.label, self.known)) and f.kind in ("popup", "radio", "text"):
            return year
        plain = plain_question(f.asks or f.label)
        if out := self.ways_of(replace(f, asks=plain)) if plain and not f.others and not f.whole else []:
            return out
        return declines(f)

    def ways_of(self, f: Field) -> list[str]:
        if about_applying(f.asks or f.label, self.left.company):
            return self.applied_before(f.asks or f.label)
        if (own := self.about_them(f)) is not None:
            return own
        known = {k: v for k, v in self.known.items()}
        names = [n for n, _ in f.options]
        if self.left.abroad and details.asks_to_work_there(f.asks or f.label):
            return []  # a job in another country: what the user said is about their own
        if self.schooling and (m := re.fullmatch(r"\W*end date (month|year)\W*", f.label, re.I)) and (day := details.date_part(known.get("graduation date", ""), m[1].lower())):
            return details.month_names(day) if m[1].lower() == "month" else [day]
        if f.kind == "checks" and (all_ := self.offices(f, names)):
            return [names[i] for i in sorted(all_)]
        if details.asks_consent(f.asks or f.label, names):
            return ["Yes", "I agree"] if known.get(details.CONSENT, "").lower().startswith("y") else []
        first = f.answer({k: details.ways(v)[0] if details.ways(v) else v for k, v in known.items()})
        if not first and not f.others and (plain := nameless(f.asks or f.label, self.left.company)) != (f.asks or f.label):
            return details.ways(details.value_for(plain, known)) or self.where(f)
        if not first:
            return self.where(f)
        raw = details.value_for(f.asks or f.label, known) if not f.others else first
        rest = [details.in_format(w, f.hint) if f.kind == "text" else w for w in details.ways(raw)]
        return list(dict.fromkeys([w for w in ([first] if f.whole else rest or [first]) if w]))

    def applied_before(self, question: str) -> list[str]:
        """Yes for good, when they said so at this company or Tantis sent something there. A No is true for this one
        application only: after it, it is a Yes. Not known: [], and they are asked."""
        if self.left.applied:
            return [self.left.applied]
        us = details.plain_name(self.left.company)
        if not us or _LATELY.search(question):
            return []
        if us in getattr(self.b, "applied", ()):
            return ["Yes"]
        ours = re.compile(rf"\b{re.escape(self.left.company)}(?!\w)|\({re.escape(self.left.company)}\)", re.I)
        said = [v for k, v in self.known.items() if ours.search(k) and about_applying(re.sub(r"\([^()]*\)\W*$", "", k), self.left.company)]
        return ["Yes"] if any(_YES.match(v) for v in said) else []

    def where(self, f: Field) -> list[str]:
        """Offices to choose from are asked about in many words: "We work from the office. Please review ..."."""
        names, mine = [n for n, _ in f.options], details.ways(self.known.get("preferred work location") or self.known.get("preferred location") or "")
        if len(names) > 1 and wants_office(f.asks or f.label) and office(mine, names) is not None:
            return mine  # "We have offices in San Francisco and New York City, where would you most like to be based?"
        if (others := self.offices(f, names)) and next((i for w in mine if (i := pick_option(w, names)) is not None), None) is None:
            return [names[others[0]]]  # no New York: then the one in New Jersey
        if len(names) < 2 or not all(re.fullmatch(r"[A-Z][\w .'-]+, ?(?:[A-Z]{2}|[A-Z][a-z]+(?: [A-Z][a-z]+)?)\W*", n) for n in names):
            return []
        return mine

    def offices(self, f: Field, names: list[str]) -> list[int]:
        """24 December, the owner: "always press all of the ones that say NY, NJ, or IN". The states stand in their file."""
        return offices_in(self.known.get(details.OFFICES, ""), f.asks or f.label, names)

    def about_them(self, f: Field) -> list[str] | None:
        """ "Why do you want to work here?" has another answer for each company."""
        said = self.known.get(details.clean_label(f"{f.name} ({self.left.company})" if self.left.company else f.name).lower(), "")
        if not _ABOUT_THEM.search(f.label):
            return [said] if said else None
        return [said] if said else []

    lead: tuple[str, str, str] = ("", "", "")  # the last question that is no "If yes, ...": its key, name and answer

    async def field(self, f: Field, page: Page) -> None:
        if follows(f.asks or f.label):
            return await self.one_field(f, page)
        await self.one_field(f, page)
        if f.name and f.kind != "check":
            self.lead = self.key(f), f.name, f.value.strip() or (self.ways(f) or [""])[0]

    def follow_up(self, f: Field, page: Page, names: list[str]) -> list[str] | None:
        """What "If yes, ..." wants after a No: "N/A". [] while the question before it is open, None when it is one to answer."""
        key, name, said = self.lead
        if not name or not follows(f.asks or f.label):
            return None
        said = next((x.value.strip() for x in page.fields if self.key(x) == key and x.value.strip()), "" if name in self.open else said)
        if f.kind == "text" and _IF_OTHER.search(f.asks or f.label) and re.match(r"\W*other\b", said, re.I) and (mine := next((a for (k, a), line in self.taken.items() if k == key and line == said), "")):
            return [mine]  # "Other" was picked because their school is not in the list: here is its name
        if not said:
            return []
        if not drops_out(f.asks or f.label, said):
            return None
        if f.kind == "text" and not names:
            return ["N/A"]
        none = next((n for n in names if re.match(r"\W*(?:n/?a|not applicable|none|does not apply)\b", n, re.I)), "")
        return [none] if none else ["N/A", "Not applicable"] if not names and f.kind == "popup" else None

    def note_blank(self, fields: list[Field]) -> None:
        """28 December: "Link to your resume or portfolio" stayed empty, and nothing was said of it. A box to tick that
        stays unticked is an answer, and "If yes, ..." after a No asks for nothing."""
        for f in fields:
            if not f.name or f.kind == "check" or f.required or follows(f.asks or f.label) or self.key(f) in self.unread:
                continue
            if f.value.strip():
                self.left.blank.pop(f.name, None)
            elif f.name not in self.left.changed and not self.declares(f) and not self.ways(f):
                self.left.blank[f.name] = None

    def note_blank_files(self, page: Page) -> None:
        """A place for another file (a cover letter, a transcript) that has none: no file of theirs is put there."""
        boxes = [el for el in page.controls if isinstance(el.get("y"), int) and not el.get("layer")]
        takes = [el for el in boxes if el.get("role") in ("AXButton", "AXGroup") and (_PUTS_FILE.fullmatch(n := name_of({**el, "value": ""})) or _TAKES_ANOTHER.fullmatch(n))]
        texts = [el for el in boxes if el.get("role") == "AXStaticText"]
        for head in texts:
            if not _OTHER_FILE.fullmatch(said := _text(head).rstrip(" *:")) or _FILE.search(said):
                continue
            under = [el for el in takes if 0 <= el["y"] - head["y"] <= 120]
            if under and not any(_FILE.search(_text(t)) and head["y"] <= t["y"] <= under[0]["y"] + 120 for t in texts):
                self.left.blank[said] = None

    def left_empty(self) -> str:
        """For the closing message: the names of what stayed empty, a few of them where there are many."""
        names = [quote(n if len(n) <= 60 else n[:60].rsplit(" ", 1)[0] + " ...") for n in self.left.blank]
        if not names:
            return ""
        more = f" and {len(names) - 6} more" if len(names) > 7 else ""
        return f" Left empty, as nothing asks for it and I have no answer: {', '.join(names[:6] if more else names)}{more}."

    async def one_field(self, f: Field, page: Page) -> None:
        name = f.name
        if not name:
            return
        self.note_blank_files(page)  # seen here: the last look at a long page has only its end
        if (said := f.el.get("signature")) and not f.value:
            if not self.may_sign().lower().startswith("y"):
                return self.left_to_sign(said)
            self.left.signed.append(said)
            self.left.named.append(said)
        ways = self.ways(f)
        if f.kind == "check":
            return await self.tick(f, ways)
        if not ways:
            if not f.value.strip():
                self.note_blank([f])
                self.still_open(f, "")
                why, offers, needed = self.open.get(name, ("", [], False))
                if f.kind == "popup" and needed and not offers and not f.searches:
                    offers = await self.offers(f, page)
                    self.open[name] = why, offers, needed
                after = self.follow_up(f, page, offers) if needed and self.failed.get(self.key(f), 0) < 2 else None
                if after is not None:
                    ways = after
                    if not ways:
                        self.open.pop(name, None)  # asked when the one before it says yes
                elif (i := by_what_they_are(f.asks or f.label, offers, self.known)) is not None and not self.left.abroad and self.failed.get(self.key(f), 0) < 2:
                    ways = [offers[i]]  # "Citizenship status": which one follows from what they said
                elif offers and (at := self.offices(f, offers)) and not self.left.abroad and self.failed.get(self.key(f), 0) < 2:
                    ways = [offers[at[0]]]
                elif details.asks_consent(f.asks or f.label, offers) and self.open.pop(name, None):
                    if self.known.get(details.CONSENT, "").lower().startswith("y") and self.failed.get(self.key(f), 0) < 2:
                        ways = ["Yes", "I agree"]  # "Privacy Statement": only its choices said what it is
                    elif details.CONSENT_ASKED not in self.open:
                        self.open[details.CONSENT_ASKED] = f"here it says {quote(name[:160])}. May I, here and in later applications?", ["Yes", "No"], needed
            elif re.search(r"\?|^(?:please|do|are|have|will|can|what|why|how|describe|tell)\b", name, re.I) and not f.others:
                if details.against_the_file(f.asks or f.label, f.value, self.known):
                    self.open[name] = (f"Simplify put {quote(f.value[:60])}, which does not go with your file. What shall it be?", [n for n, _ in f.options], True)
                else:
                    self.by_simplify[name] = f.value
                    self.open.pop(name, None)
            if not ways:
                return
        if self.key(f) in self.unread or f.kind != "checks" and self.is_right(f, ways) or self.taken.get((self.key(f), ways[0])) == _BELOW:
            self.open.pop(name, None)
            return
        if self.failed.get(self.key(f), 0) >= 2 or (self.key(f), ways[0]) in self.read_out:
            if not f.value.strip():
                self.still_open(f, f"{quote(ways[0])} is not one of its choices" if self.offered.get(f.name) else f"I could not enter {quote(ways[0])}")
            else:
                self.wrong(f, ways)
            return
        self.doubted = self.doubted - {self.key(f)}
        right = await {"popup": self.choose, "radio": self.pick_radio, "checks": self.tick_all}.get(f.kind, self.write)(f, ways, page)
        if right is False and f.kind == "popup":
            await self.back_to(f)
        if right is False and f.kind in ("popup", "radio") and _ELSE_OTHER.search((f.asks or f.label).replace("\u2019", "'")) and "other" not in ways[0].lower():
            now = await self.again(f, 0.3) or f  # "Which university are you at? Select Other if not listed"
            right = await (self.choose if f.kind == "popup" else self.pick_radio)(now, ["Other"], await self.read())
            if right:
                self.taken[self.key(f), ways[0]] = "Other"
        self.b._log("apply_field", label=name[:80], kind=f.kind, ok=right)
        if right is None:  # it was right already
            self.open.pop(name, None)
        elif right:
            self.touched = True
            self.left.changed.append(name)
            self.open.pop(name, None)
        else:
            self.failed[self.key(f)] = self.failed.get(self.key(f), 0) + 1
            self.touched = self.touched or self.failed[self.key(f)] < 2
            if not f.value.strip() and ways == declines(f):
                self.failed[self.key(f)] = 2  # it has no "prefer not to say": theirs to answer, where the form insists
                self.still_open(f, "")
                if f.kind == "popup" and self.open[f.name][2] and not self.open[f.name][1]:
                    now = await self.again(f, 0.3) or f
                    self.open[f.name] = ("", await self.offers(now, await self.read()), True)
            elif not f.value.strip():
                self.still_open(f, f"{quote(ways[0])} is not one of its choices" if f.kind != "text" else f"I could not enter {quote(ways[0])}")
                if f.kind == "popup" and self.failed[self.key(f)] > 1 and not f.searches and not _is_place(f, ways):
                    now = await self.again(f, 0.3) or f  # else the user is asked for a choice, and is not told which there are
                    if names := await self.offers(now, await self.read()):
                        self.open[name] = (self.open[name][0], names, self.open[name][2])
            elif self.failed[self.key(f)] > 1:
                self.wrong(f, ways)

    def wrong(self, f: Field, ways: list[str]) -> None:
        """Simplify put something else than the user's answer, and it would not be changed: never sent like that."""
        self.open[f.name] = (f"it says {quote(f.value[:60])}, and I could not change that to {quote(ways[0][:60])}. What shall it be?", [], True)

    async def offers(self, f: Field, page: Page) -> list[str]:
        """What a drop-down has to choose from, for the question to the user. Nothing is picked."""
        if f.name in self.offered:
            return self.offered[f.name]
        await self.click(f.el, details.clean_label(f.label))
        _, shown = await self.lines(f, [_NONE], page.controls, 0.9)
        _, shown = await self.whole_list(f, [_NONE], page.controls, shown)
        lines = self.of_the_list(f, shown)
        if len(lines) > 3:
            names = before_the_next(f, page, await self.to_its_end(f, lines))
            await self.do("press escape")
            await self.rest(0.3)
            await self.back_to(f)
            self.offered[f.name] = names if len(names) <= 14 else []
            return self.offered[f.name]
        await self.do("press escape")
        await self.rest(0.3)
        names = before_the_next(f, page, self.choices(lines))
        self.offered[f.name] = names if 1 <= len(names) <= 14 else []
        return self.offered[f.name]

    def of_the_list(self, f: Field, shown: list[dict]) -> list[dict]:
        """24 December: a list at the foot of the window was moved up, and the questions that came into sight with it were read
        out among its years. So: from where the box is now, and one column (the page's own text has another edge and parent)."""
        if any(el.get("layer") or el.get("role") == "AXMenuItem" for el in shown):
            return shown
        lines = self.beside(self.box[1] if self.box[0] == f.name else f.el, shown)
        of = lambda el: [x for x in lines if abs(x["x"] - el["x"]) < 4 or x.get("ancestor") == el.get("ancestor")]  # noqa: E731
        return max(map(of, lines), key=len, default=[])

    @staticmethod
    def choices(lines: list[dict]) -> list[str]:
        return [n for el in lines if (n := name_of(el)) and not forms._EMPTY.fullmatch(n) and len(n) < 180]

    async def wheel_is_free(self) -> None:
        """Firefox and Zen give the wheel to what it turned last, for 1.5 seconds: right after the page, a list under the
        pointer stays as it is. 24 December: 198 countries ended with Armenia."""
        if (left := self.page_turned + 1.6 - time.monotonic()) > 0:
            await self.rest(left)

    async def to_its_end(self, f: Field, lines: list[dict]) -> list[str]:
        """A list shows eight lines or fewer. 24 December: the user was offered 2021 to 2024, and 2025 was further down.
        At its end the wheel moves the page: the list is told by the lines that were read before."""
        names = self.choices(lines)
        self.worth = 1.0
        await self.wheel_is_free()
        for _ in range(8):
            had, before = len(names), lines
            await self.turn_lines(lines)
            await self.rest(0.35)
            lines = self.goes_with(names, lines[0]["x"], (await self.read()).controls)
            self.turned_by(before, lines)
            names += [n for n in self.choices(lines) if n not in names]
            if len(names) == had or len(names) > 14 or not lines:
                break
        return names

    @staticmethod
    def goes_with(names: list[str], x: int, controls: list[dict]) -> list[dict]:
        """The lines that stand in one row, one under the other, with some that are known."""
        rows = sorted((el for el in controls if el.get("role") in ("AXStaticText", "AXCell", "AXRow", "AXMenuItem") and isinstance(el.get("y"), int) and abs(el["x"] - x) < 4 and name_of(el)), key=lambda el: el["y"])
        owners = [el["ancestor"] for el in rows if name_of(el) in names and el.get("ancestor")]
        if owners:
            rows = [el for el in rows if el.get("ancestor") == max(owners, key=owners.count)]
        runs: list[list[dict]] = []
        for el in rows:
            if runs and el["y"] - runs[-1][-1]["y"] - runs[-1][-1]["h"] < 26:
                runs[-1].append(el)
            else:
                runs.append([el])
        best = max(runs, key=lambda r: sum(name_of(el) in names for el in r), default=[])
        return best if any(name_of(el) in names for el in best) else []

    async def back_to(self, f: Field) -> None:
        """The wheel over a list has moved the page too: the field goes back to its place, so that none after it is passed over."""
        now = await self.again(f, 0.6)
        if now is not None and abs(off := now.el["y"] - f.el["y"]) > 30:
            await self.move_page(now, off)

    worth: float = 1.0  # how far a list goes for one pixel of the wheel
    wheeled: int = 120  # and how many pixels it was turned last
    page_turned: float = -9.0  # when the page was turned under an open list
    box: tuple[str, dict] = ("", {})  # where the box of the list that was read last stood then
    marked: set[str] = set()  # the fields that the page itself calls wrong

    def still_open(self, f: Field, why: str) -> None:
        if any(el.get("invalid") for el in (f.el, *(el for _, el in f.options))):
            self.marked = self.marked | {f.name}
        names = [] if len(f.options) > 9 and self.goes_on(f) else [n for n, _ in f.options]  # "Afghanistan, Albania, Algeria" help nobody
        if f.kind == "popup" and not names:
            names = self.offered.get(f.name, [])  # read before
        self.open[f.name] = (why, names, f.required and not self.b.form_skips)

    async def again(self, f: Field, seconds: float = 1.5, test=None) -> Field | None:
        """The same field, read again, once `test` holds."""
        key, found = self.key(f), None

        def there(p: Page) -> bool:
            nonlocal found
            same = [x for x in p.fields if self.key(x) == key]
            found = min(same, key=lambda x: abs(x.el["y"] - f.el["y"]), default=None)
            return found is not None and (test is None or test(found))

        await self.until(there, seconds, 0.2)
        return found

    async def write(self, f: Field, ways: list[str], page: Page) -> bool:
        """Types into a box, over what is in it."""
        place = _is_place(f, ways)
        value = ways[0].split(",")[0] if place else ways[0]
        if (day := details.whole_date(value)) and (self.failed.get(self.key(f)) or re.search(r"\b(?:pick|choose|select)\b.*\bdate\b", f.hint, re.I)):
            self.taken[self.key(f), ways[0]] = value = day
            ways = [*ways, day]  # a box with a calendar reads 05/15/2029, and not "May 15, 2029"
        # The calendar that opens at the box is a dialog, and hides the form until it is closed.
        calendar = len(value) < 24 and bool(details.date_part(value, "month") and details.date_part(value, "year"))
        was = page.controls
        suggests = place or _kind(f) in ("school", "address")  # by the site itself: read before the box is left
        # Out of the box with Tab: what the browser would offer to a name or a city then never opens over the next box.
        leaves = calendar or not suggests and f.el.get("role") == "AXTextField" and len(value) < 120
        # 28 December: a part of a date ("month" of a date box) takes one key at a time. "06" sent as one went nowhere in Zen, and as the year 2 in Safari.
        keys = list(value) if f.el.get("role") == forms.NUMBER and value.isdigit() and len(value) <= 4 else [value]
        await self.click(f.el, details.clean_label(f.label), *(["press cmd+a"] if f.value else []), *(f"type {quote(k)}" for k in keys), *(["press tab"] if leaves else []))
        if suggests:
            i, shown = await self.lines(f, ways, was, 4.0 if place else 1.0)
            if i is not None:
                await self.click(shown[i], name_of(shown[i]))
            elif place and shown:
                return False
            elif not leaves and f.el.get("role") == "AXTextField" and not place:
                await self.close_own()
                await self.do("press tab")
        now = await self.again(f, 1.5, lambda x: agrees(x, [value, *ways]))
        if now is not None and len(keys) > 1 and str(now.el.get("value")).lower() == "nan":
            self.unread[self.key(f)] = now.name  # Zen says "nan" of a date box before and after: typed, and said to be checked
            return True
        return now is not None and (agrees(now, ways) or not place and agrees(now, [value]) or place and now.value.strip().lower() == value.lower())

    async def lines(self, f: Field, ways: list[str], before: list[dict], seconds: float) -> tuple[int | None, list[dict]]:
        """The lines of the list that opened at this field, as soon as the user's answer is one of them."""
        end, shown, steady, names, looks = time.monotonic() + seconds, [], 0, [], 0
        before = [el for el in before if all(isinstance(el.get(k), int) for k in ("x", "y", "w", "h"))]
        while True:
            was = {_spot(el) for el in before}
            page = await self.read()
            height = page.frame.height
            box = min((el for el in page.controls if el.get("role") != "AXStaticText" and name_of({**el, "value": ""}) == name_of({**f.el, "value": ""}) and abs(el.get("x", -99) - f.el["x"]) < 6), key=lambda el: abs(el["y"] - f.el["y"]), default=f.el)
            # The page moves a little to make room for the list: what moved with the box was there before.
            dx, dy = box["x"] - f.el["x"], box["y"] - f.el["y"]
            self.box = (f.name, box)
            if dx or dy:
                was = was | {_spot({**el, "x": el["x"] + dx + i, "y": el["y"] + dy + j}) for el in before for i in (-1, 0, 1) for j in (-1, 0, 1)}
            inside = lambda el: min(el["y"] + el["h"], box["y"] + box["h"]) - max(el["y"], box["y"]) > 0.4 * min(el["h"], box["h"])  # noqa: E731, B023
            menu = [el for el in page.controls if (el.get("layer") in ("menu", "popover") or el.get("role") == "AXMenuItem") and _spot(el) not in was]
            shown = menu or [
                el for el in page.controls
                if el.get("role") in ("AXStaticText", "AXCell", "AXRow", "AXMenuItem", "AXRadioButton") and _spot(el) not in was and all(isinstance(el.get(k), int) for k in ("x", "y", "w", "h"))
                and el["x"] < box["x"] + max(box["w"], 200) and el["x"] + el["w"] > box["x"] - 40 and not inside(el)
            ]  # fmt: skip
            shown = [el for el in shown if _usable(el) and name_of(el) and 0.04 * height < _mid(el)[1] < height - 4]
            if not menu:
                shown = self.owned(box, shown) or shown
            mine = shown if menu else self.beside(box, shown)
            i = pick(f, ways, [name_of(el) for el in mine], steady > 1)
            if i is not None:
                return i, mine
            shown = [el for el in shown if menu or abs(_mid(el)[1] - _mid(box)[1]) < 0.6 * height or el in mine]
            i = pick(f, ways, [name_of(el) for el in shown], steady > 1)
            if i is not None:
                return i, shown
            steady = steady + 1 if [name_of(el) for el in shown] == names and shown else 0
            names = [name_of(el) for el in shown]
            loads = any(re.search(r"loading|searching", n, re.I) for n in names)
            if time.monotonic() >= end or steady >= 5 and not loads:
                # 25 December: a page of a real site takes 0.6 s to read, so the time was over before a list had been seen four
                # times. "I have never participated in ..." was then no answer to "No", which only its meaning tells.
                if shown and not loads and not steady and looks < 1:
                    looks += 1
                    await self.rest(0.2)
                    continue
                if steady and not loads:
                    for some in (mine, shown):
                        if (i := pick(f, ways, [name_of(el) for el in some])) is not None:
                            return i, some
                return None, shown
            await self.rest(0.2)

    @staticmethod
    def owned(box: dict, shown: list[dict]) -> list[dict]:
        """The lines that the page itself counts to this question, one as wide as the other. 24 December: "Please select all the
        languages" stood between September and October, one pixel beside them, and "London" shone through a list of countries."""
        asks = details.clean_label(name_of({**box, "value": ""})).lower()[:60]
        own = [el for el in shown if asks and details.clean_label(str(el.get("ancestor") or "")).lower().startswith(asks)]
        rows = max(([x for x in own if abs(x["x"] - el["x"]) < 3 and abs(x["w"] - el["w"]) < 3] for el in own), key=len, default=[])
        return rows if len(rows) > 1 or rows and rows[0]["w"] >= 0.9 * box["w"] else []  # "I acknowledge" is all there is to choose

    @staticmethod
    def beside(box: dict, shown: list[dict]) -> list[dict]:
        """The lines that hang together with the box, under it or over it: another list may be open further down."""
        out: list[dict] = []
        for way in (1, -1):
            edge = box["y"] + (box["h"] if way > 0 else 0)
            for el in sorted(shown, key=lambda el: way * el["y"]):
                near = el["y"] - edge if way > 0 else edge - el["y"] - el["h"]
                if -14 <= near <= 26:
                    out.append(el)
                    edge = el["y"] + (el["h"] if way > 0 else 0)
        return sorted(out, key=lambda el: el["y"])

    read_out: set[tuple] = frozenset()  # lists that were read to their end, and do not have the answer

    async def turn_list(self, f: Field, ways: list[str], before: list[dict], shown: list[dict], most: int = 50) -> tuple[int | None, list[dict]]:
        """A long list shows ten lines or so: the wheel over it brings up the others."""
        turned = back = moves = False  # at its end: once more from its top
        self.worth = min(1.0, max(0.45, self.pull))  # what the wheel is worth on a page of this browser, to begin with
        await self.wheel_is_free()
        ends: set[str] = set()  # the lines in sight at the end that was reached first
        had_seen: set[str] = set()  # and those that came by since
        first = [name_of(el).lower() for el in shown]
        way = -1 if len(first) > 3 and first == sorted(first) and ways[0].lower() < first[0] else 1  # by the alphabet it stands higher up
        for _ in range(most):
            if not shown:
                break
            names, had = [name_of(el) for el in shown], shown
            if back:  # 24 December: four lines were all there was, and this turned the page to its top, away from the list
                await self.turn(shown[len(shown) // 2], -20000 if moves else -120)
            else:
                await self.turn_lines(shown, way)
            i, shown = await self.lines(f, ways, before, 0.5)
            if not back:
                self.turned_by(had, shown)
            if i is not None:
                await self.rest(0.3)  # it glides on for a moment
                return await self.lines(f, ways, before, 0.6)
            same = [name_of(el) for el in shown] == names
            if turned:
                had_seen |= {name_of(el) for el in shown}
                if not shown and ends <= had_seen and ends:
                    self.has_no_such_line(f, ways)  # it went out of sight past the lines where it had ended the other way
            if back and not moves:
                if same:
                    break
                moves = True
                continue
            moves = moves or not same
            ended = same and not back
            if ended:
                way = 1
            if ended and turned:
                self.has_no_such_line(f, ways)
                break
            if ended:
                ends = set(names)
            back = ended
            turned = turned or ended
        return None, shown

    def has_no_such_line(self, f: Field, ways: list[str]) -> None:
        """Its list was read from one end to the other and has no such line: the second time it would be the same 20 turns
        (28 December, twice 55 s of one application). Also a list that is searched: the same letters bring the same lines."""
        self.read_out = self.read_out | {(self.key(f), ways[0])}

    def is_right(self, f: Field, ways: list[str]) -> bool:
        """It says the answer, or the line that was picked for that answer when the whole list was there to see:
        "Other", among December 2027 and Summer 2028, does not say by itself that it stands for May 2029."""
        if self.key(f) in self.doubted:
            return False
        return agrees(f, ways) or bool(f.value.strip()) and self.taken.get((self.key(f), ways[0])) == f.value.strip()

    def takes_text(self, f: Field) -> bool:
        """Whether letters can be typed at this open list. 25 December: a list that has only lines called itself a box to type
        in, and got cmd+a, a whole sentence and delete."""
        value = str(f.el.get("value") or "")
        if value and not _BLANK.sub("", value):
            return False  # what such a list says while nothing is picked
        with suppress(Exception):
            focus = self.b.client_focus()
            return not focus or focus.get("role") in TEXT_ROLES
        return True

    async def choose(self, f: Field, ways: list[str], page: Page) -> bool:
        """A drop-down: opened, and the line of the user's answer pressed; letters bring up a line that is not shown."""
        box = f.el.get("role") in forms.BOXES
        was = page.controls
        await self.click(f.el, details.clean_label(f.label))
        i, shown = await self.lines(f, ways, was, 0.5 if box and _is_place(f, ways) else 1.6)  # a list of places is empty until something is typed
        if i is None and not shown and f.el.get("own_list") and (now := await self.again(f, 0.3)) is not None:
            # A question that has just come up below the last answer: the first press opened nothing, and letters do nothing at
            # a closed list. It was left open until the next walk over the page.
            await self.click(now.el, details.clean_label(f.label))
            i, shown = await self.lines(f, ways, was, 1.6)
        if i is None and box and not _is_place(f, ways):
            i, shown = await self.whole_list(f, ways, was, shown)
        lines_only = i is None and box and bool(shown) and not self.takes_text(f)
        if lines_only:
            self.b._log("apply_lines_only", label=f.name[:80], lines=len(shown))
            box = False
        first = self.of_the_list(f, shown) if i is None else []
        if i is None:
            tries = [*(w.split(",")[0] for w in ways), *state_names(ways)] if _is_place(f, ways) else every_way(f, ways)
            if (year := next((y for w in ways if (y := details.date_part(w, "year"))), "")) and not _is_place(f, ways) and by_meaning(f.asks or f.label, ways, [year], f.known) == 0:
                tries.append(year)  # "2029" brings up "January 2029 - July 2029", which "May 2029" does not
            if _kind(f) == "school":  # a list may know the university and not its campus
                tries += [t for w in ways if (t := re.split(r"\s[-\u2013\u2014]\s|,|\(", w)[0].strip()) not in tries]
            if f.el.get("own_list") or lines_only:  # it takes letters one by one, and a space picks the line it is at
                word = re.match(r"[a-z]{0,5}", ways[0], re.I)[0].lower()
                if word:
                    # In one go. 24 December: as three commands the "w" came 0.5 s late, counted as a new word, and the list
                    # went to its end: New Jersey was found after eleven turns.
                    await self.do("press " + "+".join(word))
                    i, shown = await self.lines(f, ways, was, 0.8)
                if i is None:
                    i, shown = await self.turn_list(f, ways, was, self.beside(f.el, shown) or shown)
                tries = []
            for n, word in enumerate(list(dict.fromkeys(tries))[:5]):
                if not box and n and not shown:
                    break
                await self.do(*(["press cmd+a"] if box and (n or f.el.get("value")) else []), f"type {quote(word[:60])}", *(["press return"] if f.searches else []))
                i, shown = await self.lines(f, ways, was, 4.0 if box else 1.2)
                if i is not None:
                    break
                if not box:  # a list of the browser's own: the letters have moved to the line
                    now = await self.again(f, 0.6)
                    if now is not None and agrees(now, ways):
                        return True
                    await self.rest(0.7)  # else the next letters are added to these
            if i is None and not box and not (f.el.get("own_list") or lines_only) and len(shown) >= 5:
                # 28 December, Safari: the words arrive as one key, which moves no list, and only the lines in sight are told.
                i, shown = await self.turn_list(f, ways, was, self.beside(f.el, shown) or shown)
        year = details.date_part(ways[0], "year")
        if i is None and box and year in tries and not any(year in name_of(el) for el in shown):
            for word in ("Not Listed", "Other"):  # the list ends in 2028, and its last line is for the others
                await self.do("press cmd+a", f"type {quote(word)}")
                i, shown = await self.lines(f, [word], was, 1.2)
                if i is not None:
                    self.taken[self.key(f), ways[0]] = name_of(shown[i]).strip()
                    ways = [word, *ways]
                    break
        if i is None and box and tries and len(first) > 3 and not f.searches and not _is_place(f, ways):
            await self.do("press cmd+a", "press delete")  # all of its lines once more, read to the end by the wheel
            _, shown = await self.lines(f, [_NONE], was, 0.6)
            i, shown = await self.turn_list(f, ways, was, self.of_the_list(f, shown), 8)
        if i is None:
            typed = await self.again(f, 0.3) if box else None
            await self.do("press escape")
            now = await self.again(f, 0.6)
            if box and typed is not None and typed.el.get("value") and now is not None and now.el.get("value") == typed.el.get("value"):
                await self.click(now.el, details.clean_label(f.label), "press cmd+a", "press delete", "press escape")  # letters are no choice
                return False
            return now is not None and agrees(now, ways)
        i, shown = await self.in_sight(f, ways, was, i, shown)
        if i is None:
            await self.do("press escape")
            await self.rest(0.3)
            return False
        self.taken[self.key(f), ways[0]] = name_of(shown[i]).strip()
        await self.click(shown[i], name_of(shown[i]))
        now = await self.again(f, 2.0, lambda x: self.is_right(x, ways))
        if now is not None and self.is_right(now, ways):
            return True
        names = {name_of(el) for el in shown}
        still = {name_of(el) for el in (await self.look()).controls} & names
        if len(names) > 1 and len(still) == len(names):  # the list is open yet: the next press would go through it
            await self.do("press escape")
            await self.rest(0.3)
        return False

    async def whole_list(self, f: Field, ways: list[str], was: list[dict], shown: list[dict]) -> tuple[int | None, list[dict]]:
        """At the foot of the window "January, February, March" is all that shows of the months: the page goes up with its list.
        24 December: "May" was typed as "May 2029", found nothing, and was asked for."""
        height = self.frame().height
        last = max(shown, key=lambda el: el["y"], default=None)
        cut = last is not None and (last["y"] + last["h"] >= height - 50 or last["h"] < 0.75 * sorted(el["h"] for el in shown)[len(shown) // 2])
        if not cut or f.el["y"] < 0.45 * height:
            return None, shown
        await self.move_page(f, round(f.el["y"] - 0.3 * height))
        i, now = await self.lines(f, ways, was, 1.0)
        return i, now or shown

    async def in_sight(self, f: Field, ways: list[str], was: list[dict], i: int, shown: list[dict]) -> tuple[int | None, list[dict]]:
        """A line that the edge of the window cuts off cannot be pressed: the page is moved up, with its list.
        24 December: "They / Them" showed by 4 of 31 pixels, the press went nowhere, and the next one hit "He / Him"."""
        for _ in range(3):
            tall, y = sorted(el["h"] for el in shown)[len(shown) // 2], _mid(f.el)[1]
            if shown[i]["h"] >= 0.75 * tall:
                break
            up = shown[i]["y"] < y
            await self.turn(f.el, -240 if up else 240)
            await self.rest(0.4)
            name = name_of(shown[i])
            i, shown = await self.lines(f, ways, was, 1.0)
            # The line that was chosen, where it is now, and never where it was: "3.6 or above" had moved up, and the
            # press hit "70-79%" (24 December).
            i = next((n for n, el in enumerate(shown) if name_of(el) == name), i)
            if i is None:
                break
        return i, shown

    async def pick_radio(self, f: Field, ways: list[str], page: Page) -> bool:
        i = pick(f, ways, [n for n, _ in f.options])
        if i is None:
            return False
        self.taken[self.key(f), ways[0]] = f.options[i][0].strip()
        await self.click(f.options[i][1], f.options[i][0])
        if f.el.get("blind"):
            self.pressed_blind[f.key] = f.options[i][0]
        now = await self.again(f, 1.2, lambda x: self.is_right(x, ways))
        el = f.options[i][1]
        if (now is None or not self.is_right(now, ways)) and el.get("role") == "AXRadioButton" and el["w"] > 1.5 * el["h"]:
            # 28 December, Safari: circle and name are one element, and the middle of "No" is the gap between the two.
            await self.click({**el, "w": el["h"]}, f.options[i][0])
            now = await self.again(f, 1.2, lambda x: self.is_right(x, ways))
        return now is not None and self.is_right(now, ways)

    def to_tick(self, f: Field, ways: list[str]) -> list[int] | None:
        names = [n for n, _ in f.options]
        if at := self.offices(f, names):
            return sorted(at)
        want = boxes_to_tick(ways, names)
        if want is None and not several(ways[0]) and (i := pick(f, ways, names, not self.goes_on(f))) is not None:
            want = [i]  # "Undergraduate/Bachelors", "Asian or Asian American", "NYC office"
        return want

    async def tick_all(self, f: Field, ways: list[str], page: Page) -> bool | None:
        want = self.to_tick(f, ways)
        if want is None:
            return await self.tick_below(f, ways) if self.goes_on(f) else False
        wrong = [i for i, (_, el) in enumerate(f.options) if is_on(el) != (i in want)]
        if not wrong:
            return None
        for i in wrong:
            await self.click(f.options[i][1], f.options[i][0])
        right = lambda x: [n for n, el in x.options if is_on(el)] == [f.options[i][0] for i in want]  # noqa: E731
        now = await self.again(f, 1.2, right)
        return now is not None and right(now)

    def goes_on(self, f: Field) -> bool:
        """Boxes to tick that reach to the foot of the window: there are more of them below."""
        return f.kind == "checks" and len(f.options) > 4 and max(el["y"] + el["h"] for _, el in f.options) > 0.85 * self.b._seen(self.frame())[1]

    async def tick_below(self, f: Field, ways: list[str]) -> bool:
        """40 languages or 197 countries, each with its box: the page is turned until the user's own are found."""
        left, whole = [p for p in re.split(r"\s*(?:,|;| and )\s*", ways[0]) if p], every_way(f, ways)
        at, one = f.options[0][1]["x"], len(left) == 1
        for _ in range(SCREENS):
            page = await self.read()
            boxes = [(name_of(el), el) for el in page.controls if el.get("role") == "AXCheckBox" and _usable(el) and abs(el["x"] - at) < 6]
            if of := f.options[0][1].get("group"):
                boxes = [b for b in boxes if b[1].get("group") == of]
            boxes.sort(key=lambda b: b[1]["y"])
            if not boxes:
                return False
            ends = next((i for i in range(1, len(boxes)) if boxes[i][1]["y"] - boxes[i - 1][1]["y"] > 90), 0)
            boxes = boxes[: ends or None]  # after the gap come the boxes of the next question
            hits = {}
            if (i := one_of(whole, [n for n, _ in boxes])) is not None:
                hits, left = {boxes[i][0]: boxes[i][1]}, []
            elif not one:
                for p in list(left):
                    if (i := pick_option(p, [n for n, _ in boxes])) is not None:
                        hits[boxes[i][0]] = boxes[i][1]
                        left.remove(p)
            for name, el in hits.items():
                if not is_on(el):
                    await self.click(el, name)
                    ok, _ = await self.until(lambda p, n=name: any(name_of(x) == n and is_on(x) for x in p.controls if x.get("role") == "AXCheckBox"), 1.2, 0.2)
                    if not ok:
                        return False
            if not left:
                self.taken[self.key(f), ways[0]] = _BELOW
                return True
            if ends or not await self.scroll(self.b._stride(600)):
                return False
        return False

    async def tick(self, f: Field, ways: list[str]) -> None:
        """One box by itself. A box that agrees to something is ticked only when the user said so once."""
        if self.declares(f) and not f.value:
            if not self.signs(f):
                return self.left_to_them(f)
            ways = ["Yes"]
        if f.value:
            self.open.pop(f.name, None)
            if ways and re.match(r"no\b", ways[0], re.I):  # Simplify ticked what they do not want
                await self.click(f.el, f.label)
                now = await self.again(f, 1.2, lambda x: not x.value)
                if now is not None and not now.value:
                    self.touched = True
                    self.left.changed.append(f.name)
            return
        if ways and re.match(r"y|agree|tick|check|ok|sure", ways[0], re.I):
            await self.click(f.el, f.label)
            now = await self.again(f, 1.2, lambda x: bool(x.value))
            if now is not None and now.value and self.declares(f):
                self.left.signed.append(f.hint)
            if now is not None and now.value:
                self.touched = True
                self.left.changed.append(f.name)
                self.open.pop(f.name, None)
        elif not ways and f.required:
            if details.asks_consent(f.asks or f.label, []):
                self.open.setdefault(details.CONSENT_ASKED, (f"here it says {quote(f.name[:160])}. May I, here and in later applications?", ["Yes", "No"], True))
            else:
                self.open[f.name] = ("a box to tick. May I?", ["Yes", "No"], True)

    # -------------------------------------------------------------- the resume
    def place_of_resume(self, page: Page) -> tuple[dict, list[dict], list[dict]] | None:
        """Its heading, the files that stand under it, and the buttons that take one. A box that only reads a resume to fill
        in the form counts when the whole page has no other place."""
        proper, reader = self.places(page.texts, page.controls)
        if proper is not None or reader is None:
            return proper
        whole = [el for el in aside(self.page_now)[0] if not el.get("layer") and all(isinstance(el.get(k), int) for k in ("x", "y", "w", "h"))]
        texts = [el for el in whole if el.get("role") == "AXStaticText" and _text(el)]
        return reader if self.places(texts, whole)[0] is None else None

    @staticmethod
    def places(texts: list[dict], controls: list[dict]) -> tuple:
        """The first place for a resume, and the first box that only reads one."""
        heads = [t for t in texts if _RESUME.fullmatch(_text(t)) and not _FILE.search(_text(t))]
        ends = [t["y"] for t in texts if _OTHER_FILE.fullmatch(_text(t))]
        every = [t for t in texts if _FILE.search(_text(t))]
        takes = [el for el in controls if el.get("role") in ("AXButton", "AXLink", "AXGroup") and _usable(el) and _PUTS_FILE.fullmatch(name_of({**el, "value": ""}))]
        takes += [t for t in texts if re.match(r"\W*drop or select|\W*drag and drop|\W*drop (?:files|your)", _text(t), re.I)]
        out = [None, None]
        for head in sorted(heads, key=lambda t: t["y"]):
            if not any(head["y"] - 30 <= x["y"] <= head["y"] + 420 for x in (*every, *takes)):
                continue
            reads = any(abs(t["y"] - head["y"]) <= 40 and _READS_IT.search(_text(t)) for t in texts)
            if out[reads] is None:
                end = min((y for y in ends if y > head["y"] + 4), default=head["y"] + 420)
                roof = head["y"] - 30
                out[reads] = head, [t for t in every if roof <= t["y"] < end], [el for el in takes if roof <= el["y"] < end]
        return tuple(out)

    attached = False  # the right file was put in during this application

    def shows_it(self, want: str) -> bool:
        """It was attached, and its name stands somewhere on the page: never put in once more."""
        return self.attached and any(el.get("role") == "AXStaticText" and not el.get("layer") and same_file(_text(el), want) for el in aside(self.page_now)[0])

    async def file(self, page: Page) -> bool:
        """The right resume, when its place is on the screen. True when something was done."""
        want = self.left.resume
        if not want or "resume" in self.seen:
            return False
        path = Path(want).expanduser()
        if (place := self.place_of_resume(page)) is None:
            return False
        _, files, puts = place
        there, shown = any(same_file(_text(t), want) for t in files) or self.shows_it(want), other_resume(files, want)
        if there and shown is None:
            self.seen.add("resume")
            self.open.pop("Resume", None)
            return False
        if not path.is_file():
            self.seen.add("resume")
            self.open["Resume"] = (f"the file {path.name} is not there", [], True)
            return False
        off = takes_away(shown, files, page.controls) if shown is not None else None
        tries = "resume" if off is None else "resume off"  # to take the old one away is no try to attach the right one
        if self.failed.get(tries, 0) >= 3:
            self.seen.add("resume")
            self.open["Resume"] = (self.beside_it(shown) if there else UNATTACHED, [], True)
            return False
        row = min((*files, *puts), key=lambda el: el["y"], default=None)
        # Brought here by `by_survey`, and tried before: there is no next screen. In view is what counts then.
        last = self.at_end or self.failed.get("resume at", 0) > 1 and row is not None and _mid(row)[1] < self.b._seen(page.frame)[1] - 6
        if row is not None and not last and row["y"] + max(row["h"], 14) > self.b._seen(page.frame)[1] - 0.05 * page.frame.height:
            return False  # half under the edge of the window: a click there does nothing. The next screen has it
        if self.left.simplify and (page.panel.busy or self.standing(page) != self.left_at) and await self.settled(2.3 * QUIET_S if self.left_at is None else SEEN_DONE_S):
            return True  # it was still at work: a file put in now is lost, and the button has moved
        self.failed[tries] = self.failed.get(tries, 0) + 1
        if shown is not None:
            if off is not None:
                gone = _text(shown)
                await self.click(off, name_of(off) or "remove the file")
                _, page = await self.until(lambda p: all(_text(t) != gone for t in p.texts), 5)
                sure = self.button(page, re.compile(r"\W*(?:yes|ok|confirm|delete|remove)\W*", re.I))
                if sure is not None and sure.get("layer") == "dialog":
                    await self.click(sure)
                    await self.until(lambda p: all(_text(t) != gone for t in p.texts), 5)
                self.touched = True
                return True
            if there:  # theirs is there: a third one would help nobody
                self.seen.add("resume")
                self.open["Resume"] = (self.beside_it(shown), [], True)
                return False
        if not puts:
            return False
        put = min(puts, key=lambda el: (el.get("role") == "AXStaticText", el["y"], el["x"]))
        was = self.stage
        await self.tells("Uploading the resume")
        if await self.attach(put, path):
            self.touched = self.attached = True
            self.open.pop("Resume", None)  # what an earlier try had left there: 12:54, "I could not attach it", under the right file
            self.left.changed.append("Resume")
            self.seen, self.touched = {"resume"}, False  # the page may have filled in everything anew from it: this walk begins again
            if getattr(self.b, "whole_page", None) is None:
                await self.top()
            else:
                self.touched = True  # and one more look at the end, in case it does so later
        else:
            self.left_at = ()  # look whether the page stands still before the next try
        await self.tells(was)
        return True

    @staticmethod
    def beside_it(old: dict) -> str:
        return f"{quote(_text(old)[:80])} is still there beside yours, and I could not take it away. Remove it, then say: go on"

    async def attach(self, put: dict, path: Path) -> bool:
        """Through the browser's own window for files: its address line takes the path."""
        step = self.step_of()
        done = lambda p: sum("successfully uploaded" in _text(t).lower() for t in p.texts)  # noqa: E731
        had = done(await self.look())
        await self.click(put, name_of(put) or "attach a file")
        opened, page = await self.until(self.picker, 6, 0.3)
        if not opened:
            return False
        line = lambda p: next((el for el in p.controls if el.get("id") == "PathTextField"), None)  # noqa: E731
        offered = lambda p: [el for el in p.controls if el.get("role") == "AXStaticText" and el.get("layer") == "sheet" and same_file(str(el.get("value") or "").replace("/", ":"), path.name)]  # noqa: E731
        # 24 December: a name with a colon in it ("12:22", which Finder shows as 12/22) is never found when it is typed
        # in full; typed up to there, the window offers the files that begin that way.
        typed = str(path.parent / path.name.split(":")[0].rstrip())
        # The line comes up with the path that was last typed there, by anyone: Return is pressed only on this one.
        ours = lambda p: (el := line(p)) is not None and len(v := str(el.get("value") or "")) >= min(len(typed), 100) and v[:100] == typed[:100]  # noqa: E731
        for _ in range(3):
            if line(page) is None:
                await self.do("press cmd+shift+g")
                _, page = await self.until(lambda p: line(p) is not None, 3, 0.2)
            if line(page) is None:
                continue
            await self.do("press cmd+a", f"type {quote(typed)}")
            went_in, page = await self.until(ours, 3, 0.2)
            if not went_in:
                continue
            await self.until(lambda p: bool(offered(p)), 3, 0.2)
            page = await self.read()
            box = line(page)
            rows = [el for el in page.controls if el.get("role") == "AXStaticText" and el.get("layer") == "sheet" and _FILE.search(str(el.get("value") or "")) and box and el["y"] > box["y"]]
            if (hit := next(iter(offered(page)), None)) is not None and rows and min(rows, key=lambda el: el["y"]) is not hit:
                await self.click(hit, path.name)  # another file begins the same way
                await self.rest(0.3)
            for _ in range(3):
                await self.do("press return")
                gone, page = await self.until(lambda p: line(p) is None, 2.5, 0.2)
                if gone:
                    break
            if line(page) is None:
                break
        else:
            await self.shut()
            return False
        await self.rest(0.5)
        for _ in range(3):
            page = await self.read()
            if not self.picker(page):
                break
            go = next((el for el in page.controls if el.get("role") == "AXButton" and name_of({**el, "value": ""}) in ("Open", "Upload", "Choose") and _usable(el)), None)
            await (self.click(go) if go is not None else self.do("press return"))
            await self.until(lambda p: not self.picker(p), 3, 0.3)
        if self.picker(await self.read()):
            await self.shut()
            return False
        # A step that asks for nothing but the resume goes on by itself, and the file's name is seen nowhere.
        there, page = await self.until(lambda p: (any(same_file(_text(t), str(path)) for t in p.texts) or done(p) > had or step and self.step_of() not in ("", step)) and not _LOADING.search(p.said), 40)
        # What the site reads out of the resume, it types into the form: wait until that is over.
        was, since, reads = page.values(), time.monotonic(), False
        while time.monotonic() - since < (2.0 if reads or getattr(self.b, "whole_page", None) is None else 1.0):
            await self.rest(0.25)
            page = await self.read()
            if page.values() != was or _LOADING.search(page.said):
                was, since, reads = page.values(), time.monotonic(), True
        return there

    async def shut(self) -> None:
        """The window for files, and the small one over it that takes a path."""
        for _ in range(4):
            if not self.picker(await self.read()):
                return
            await self.do("press escape")
            await self.rest(0.7)

    @staticmethod
    def picker(page: Page) -> bool:
        if any(el.get("id") == "PathTextField" for el in page.controls):
            return True
        names = {name_of({**el, "value": ""}) for el in page.controls if el.get("role") == "AXButton"}
        return "Cancel" in names and bool(names & {"Open", "Upload", "Choose"}) and any(el.get("layer") in ("dialog", "sheet") for el in page.controls)

    # -------------------------------------------------------------- onwards
    async def onwards(self) -> None:
        def last_of(p: Page) -> dict | None:
            go, sends = self.button(p, _ONWARDS, _REVIEW), self.button(p, _SENDS)
            if go is not None and sends is not None and _MAKES.fullmatch(name_of({**sends, "value": ""})):
                return go  # "Don't have an account yet? Create Account" under "Continue To Application"
            return sends if sends is not None and (go is None or sends["y"] >= go["y"]) else go

        page = await self.look()
        el = last_of(page)
        if el is None and (seen := await self.survey()) is not None and (far := last_of(seen[0])) is not None and await self.bring(far, seen[1]):
            page = await self.read()
            el = last_of(page)
        if el is None:
            await self.scroll(20000)
            _, page = await self.until(lambda p: last_of(p) is not None, 1.5, 0.15)  # it may glide for a second
            el = last_of(page)
        if el is None and self.blocked:  # pressed already: it is on its way
            ok, page = await self.until(lambda p: _SENT.search(p.said) is not None or p.human, 12)
            if ok:
                return
        if el is None:  # 24 December, 15:32: said twice after a few seconds, while the page was on its way
            _, page = await self.until(lambda p: last_of(p) is not None or self.kind_of(p) not in ("form", ""), 8, 0.5)
            if (el := last_of(page)) is None and self.kind_of(page) not in ("form", ""):
                return
        if el is None:
            seen_ = list(dict.fromkeys(n for b in page.controls if b.get("role") == "AXButton" and not b.get("layer") and 2 < len(n := name_of({**b, "value": ""})) < 40))[-5:]
            raise Ended("I filled in this page, but I see no button that goes on. Press it, then say: go on." + (f" (I see: {', '.join(seen_)}.)" if seen_ else ""), "The page needs you")
        name = name_of({**el, "value": ""})
        last = _SENDS.fullmatch(name) is not None
        if last and self.began < 2 and not self.pages and not (page.panel.done or page.panel.button(_FILL)) and self.only_starts(page) and (
                whole := await self.survey()) is not None and self.only_starts(whole[0]):
            self.began += 1
            await self.start(page)  # nothing was filled in, as nothing is asked: the application begins here
            return
        # "Submit Profile" is a step on the systems that have it, but not one to take over a signature or an open declaration.
        ends = last or re.fullmatch(r"\W*submit profile\W*", name, re.I) is not None
        if (here_now := await self.look()) is not None:
            self.note_blank(here_now.fields)
            self.note_blank_files(here_now)
        if ends and self.left.signed:
            raise Ended(self.signed(name) + (f"\n\n{self.left_empty().strip()}" if self.left.blank else ""), "Ready to send")
        if ends and self.unsigned:
            raise Ended(f"Everything is filled in but the declarations, which I left to you, as you said. Tick them if you agree.{self.left_empty()} The last step, {quote(name)}, is yours.", "Ready to send")
        if last and (self.unread or not details.may_send(self.known)):  # a date that was not read back is not sent for them
            out = [quote(n[:60]) for n, (why, _, _) in self.open.items() if why.startswith("I could not enter") or why.endswith("is not one of its choices")]
            done = f"Everything is filled in but {', '.join(out)}, which I could not enter." if out else "Everything is filled in."
            if self.unread:
                done += f" I typed {', '.join(dict.fromkeys(quote(n[:60]) for n in self.unread.values()))}, but cannot read it back on this page: look at it."
            if self.left.blank and not out:
                nothing = not (self.touched or self.pages or self.by_simplify)
                done = ("I filled in nothing yet, as I have none of these answers." if nothing else "I filled in all that I have an answer for.") + done.removeprefix("Everything is filled in.")
            raise Ended(f"{done}{self.left_empty()} The last step, {quote(name)}, is yours: read it over first.", "Ready to send")
        was, url, texts, keys = page.look, page.url, self.lines_read | self.all_texts(), {f.key for f in page.fields}
        self.left.page = url
        step, self.said_before = self.step_name() or self.step_of(), page.panel.said
        await self.tells("Sending the application" if last else "Going to the next page")
        await self.click(el, name)
        self.pages += 1
        self.blocked = True

        def went(p: Page) -> bool:
            if last:  # a button that is grey for a moment is no answer yet
                return _SENT.search(p.said) is not None or p.human or self.complaint(p, texts, True) != "" or len(p.fields) >= 2 and not {f.key for f in p.fields} & keys
            if step and (self.step_name() or self.step_of()) not in ("", step):
                return True
            return _SENT.search(p.said) is not None or p.url != url or self.kind_of(p) in ("code", "send code") or p.look != was and (self.complaint(p, texts) != "" or p.human or self.button(p, re.compile(re.escape(name), re.I)) is None or len(set(p.look) & set(was)) < 0.6 * len(was))

        ok, page = await self.until(went, 30 if last else 20)
        await self.rest(0.8)
        page = await self.read()
        if self.kind_of(page) in ("sent", "human", "code", "send code"):
            return
        stays = page.url == url and keys and len({f.key for f in page.fields} & keys) >= 0.5 * len(keys)
        if last and page.url == url and any(b.get("role") == "AXButton" and name_of({**b, "value": ""}) == name for b in self.page_now):
            stays = True  # wherever the page stands now. 24 December: "Submit Application" was pressed every 16 seconds, without end
        if not keys and page.url == url and page.look == was:
            stays = True  # no box is known here, and everything stands as it stood
        why = self.complaint(page, texts, last)
        if step and (now := self.step_name() or self.step_of()) and now != step:
            stays, why = False, ""  # the next step: a box that Simplify has not come to yet "is required", too
        if not stays and not re.search(r"\berrors?\b|\bis required\b", why, re.I):
            why = ""  # a question of the next step: "Please select your location preference."
        if stays and not why:  # what it complains about may stand at its top
            await self.top()
            page = await self.read()
            why = self.complaint(page, texts)
        if stays and why and not any(el.get("invalid") for f in page.fields for el in (f.el, *(o for _, o in f.options))) and not _NAMES_FIELD.search(page.said):
            # 24 December, 15:34: it was saving, and went on a moment later. The user was asked for a phone extension.
            on, now = await self.until(lambda p: p.url != url or len({f.key for f in p.fields} & keys) < 0.5 * len(keys) and p.fields != [], 8, 0.4)
            if on:
                page, stays, why = now, False, ""
        self.stays = self.stays + 1 if stays else 0
        if self.stays >= (4 if keys else 2):
            raise Ended(f"I pressed {quote(name)}, but the page does not go on. Have a look, then say: go on.", "The page does not go on")
        if why:
            await self.refused(page, why)
        elif not ok:
            if self.failed.get("onwards", 0) >= 2:
                raise Ended(f"I pressed {quote(name)}, but the page stays where it is. Have a look, then say: go on.", "The page does not go on")
            self.failed["onwards"] = self.failed.get("onwards", 0) + 1
        else:
            self.failed.pop("onwards", None)
            self.blocked = False
            self.lines_read = set()

    def all_texts(self) -> set[str]:
        return {_text(el) for el in self.page_now if el.get("role") == "AXStaticText"}

    def complaint(self, page: Page, before: set[str], anywhere: bool = False) -> str:
        """What the page says is wrong, on the screen or `anywhere` on it."""
        said = [*map(_text, page.texts), *(sorted(self.all_texts() - before) if anywhere else [])]
        return next((t for t in said if t not in before and len(t) < 220 and _COMPLAINS.search(t) and not re.search(r"\*\s*(?:indicates|=|denotes)|indicates a required", t, re.I)), "")

    refusals = stays = began = 0
    insists = False  # the user wanted to skip a question, and the page does not let them

    async def refused(self, page: Page, why: str) -> None:
        """The page names what is missing: once more through it, with those as required, then the user is asked."""
        self.refusals += 1
        named = [details.clean_label(m[1]) for t in page.texts if (m := re.search(r"(?:the )?field (.+?) is required", _text(t), re.I))]
        self.doubted = await self.faulted()
        self.b._log("apply_refused", why=why[:160], named=len(named))
        self.pages -= 1
        if self.refusals >= 3:
            rows = named or [why]
            raise Ended("The page does not go on:\n" + "\n".join(f"- {r}" for r in rows[:8]) + "\n\nPut that right, then say: go on.", "The page does not go on")
        self.seen, self.touched, self.failed = set(), False, {}
        self.insists, self.b.form_skips = self.b.form_skips, False  # "skip it" was tried: the page wants an answer
        if page.panel.busy:
            await self.simplify(page, again=True)
        await self.tells("Checking the answers")
        await self.walk()
        short = lambda s: _tokens(details.clean_label(s))  # noqa: E731
        if named and not self.touched and not self.open:
            # 24 December, 16:41: seven lists were named by the page and seen by nobody here. "Save and Continue" was pressed
            # three times more, and the user was told nothing.
            raise Ended("The page wants an answer to these, and I cannot get at them:\n" + "\n".join(f"- {n}" for n in dict.fromkeys(named)) + "\n\nFill them in, then say: go on.", "The page needs you")
        needs = {k: (w, o, True) for k, (w, o, r) in self.open.items() if r or k in self.marked or any(short(n) and (short(n) <= short(k) or short(k) <= short(n)) for n in named)}
        if not needs and not self.touched and self.open:
            needs = {k: (w, o, True) for k, (w, o, _) in self.open.items() if details.kind_of(k) not in _NEVER_NEEDED}
            if not needs:
                raise Ended(f"The page does not go on: {quote(why[:200])} Put that right, then say: go on.", "The page does not go on")
        if needs:
            self.ask(needs)

    doubted: set[str] = frozenset()  # lists whose answer the page does not take, although it stands there

    async def faulted(self) -> set[str]:
        """The lists to type into that the page calls missing, under them or by name. 24 December: a site that was reading
        the resume took back the city that had been picked. Its letters stayed in the box, so it looked right."""
        if (seen := await self.survey()) is None:
            return set()
        page, _ = seen
        texts = [t for t in page.texts if len(_text(t)) < 200 and _FAULT.search(_text(t))]
        out = set()
        for f in page.fields:
            if f.kind != "popup" or f.el.get("role") not in forms.BOXES or not f.value.strip():
                continue
            foot, words = f.el["y"] + f.el["h"], _tokens(details.clean_label(f.name))
            under = any(-4 <= t["y"] - foot < 36 and abs(t["x"] - f.el["x"]) < 60 for t in texts)
            if under or len(words) > 0 and any((m := _FAULT_OF.search(_text(t))) and _tokens(details.clean_label(m[1] or m[2])) == words for t in texts):
                out.add(self.key(f))
        return out

    # -------------------------------------------------------------- questions for the user
    def ask(self, needs: dict[str, tuple[str, list[str], bool]]) -> None:
        rows = []
        for i, (q, (why, offers, _)) in enumerate(needs.items(), 1):
            rows.append(f"{i}. {in_short(q)}" + (f" ({' / '.join(o[:90] for o in offers[:12])})" if offers else "") + (f" - {why}" if why else ""))
        first = in_short(next(iter(needs)))
        many = f"{len(needs)} questions" if len(needs) > 1 else "one question"
        begins = f"The page does not go on without {many}:" if self.insists else f"I need you for {many} of this application:"
        said = begins + "\n\n" + "\n".join(rows) + "\n\nTell me the answer. I write it down for the next time, and go on."
        self.asked = needs
        asks = re.match(r"\W*(?:[a-z]\) *)?(?:are|is|do|does|did|have|has|will|would|can|could|may|were|what|which|why|how|when|where|who)\b", first, re.I)
        raise Ended(said, first if first.endswith("?") else f"{first.rstrip(' .')}?" if asks and not first.endswith("...") else f"What shall I put for {first}?")

    asked: dict[str, tuple[str, list[str], bool]] = {}

    async def human(self) -> None:
        """Some of these checks pass by themselves; the others are the user's. It waits for a while either way."""
        gone = lambda p: not p.human or _SENT.search(p.said) is not None  # noqa: E731
        await self.tells("Waiting for the page to check for a person")
        ok, _ = await self.until(gone, 12, 1.0)
        if not ok:
            await self.tells("Waiting for you to pass the check")
            await self.do('say "The page wants to check that you are a person. Please do that, and I go on by myself."', "wait 200")
            ok, _ = await self.until(gone, HUMAN_S, 1.0)
        if not ok:
            raise Ended("This page wants to check that you are a person. That is yours to do. Do it, then say: go on.", "The page needs you")
        # The page sends the form by itself now, after a moment; if not, its button is pressed once more.
        was = (await self.read()).look
        await self.until(lambda p: _SENT.search(p.said) is not None or len(set(p.look) & set(was)) < 0.5 * len(was), 8)

    # -------------------------------------------------------------- the account
    async def account(self, page: Page) -> None:
        """Simplify makes the account and knows its password; the page's own button is pressed here."""
        yours = "The page wants an account. I leave passwords to you. When you are in, say: go on."
        await self.tells("Signing in to the site")
        self.left.account += 1
        if self.left.account > 8:
            raise Ended("I do not get into the account of this site. Sign in yourself, then say: go on.", "The page needs you")
        if m := _REFUSED.search(page.said):
            raise Ended(f"The site says: {m[0]}. Sign in yourself, then say: go on.", "The page needs you")
        if self.left.mailed and self.left.resent < 2 and (once := self.button(page, _RESEND)) is not None:
            self.left.resent += 1  # the link of the first mail had expired
            was = page.look
            await self.click(once)
            await self.until(lambda p: p.look != was, 8)
            self.left.mailed, self.left.account, self.left.mail_since = 0.0, 1, time.time()
            return await self.mail(await self.read())
        if _EXISTS.search(page.said) and (into := self.button(page, _GOES_IN)) is not None and self.left.account < 4:
            was = page.look
            await self.click(into)  # an account from another application at this company
            await self.until(lambda p: p.look != was and not _EXISTS.search(p.said), 10)
            return
        if not page.panel.items:
            _, page = await self.until(lambda p: bool(p.panel.items), 8)
        if not page.panel.items:
            raise Ended(yours, "The page needs you")
        ok, page = await self.until(lambda p: bool(p.panel.button(_ACCOUNT) or p.panel.button(_ENTER) or p.panel.done), 12)
        makes = page.panel.button(_ACCOUNT)
        el = makes or page.panel.button(_ENTER)
        url = page.url
        if el is None and not page.panel.done:
            raise Ended(yours, "The page needs you")
        if el is not None:
            if makes is not None:
                await self.tells("Making the account")
                self.left.mail_since = time.time()
            await self.click(el)
            gone = lambda p: p.url != url or not any(_PASSWORD.fullmatch(details.clean_label(_text(t))) for t in p.texts)  # noqa: E731
            await self.until(lambda p: p.panel.done or gone(p) or _CONFIRM_MAIL.search(p.said) is not None, 45)
            await self.rest(1.5)
            page = await self.read()
            if gone(page) or _CONFIRM_MAIL.search(page.said):
                return
        # "This site needs you to click its highlighted button yourself." In a short window it is further down.
        for _ in range(6):
            if makes is not None and (box := next((f for f in page.fields if f.kind == "check" and not f.value and self.reachable(f, page) and (f.required or _AGREES.search(f.label))), None)):
                ways = self.ways(box)
                if not ways:
                    self.ask({box.name: ("a box to tick for the account. May I?", ["Yes", "No"], True)})
                await self.click(box.el, box.label)
            go = self.button(page, _MAKES if makes is not None else _GOES_IN)
            field = next((t for t in page.texts if _PASSWORD.fullmatch(details.clean_label(_text(t)))), None)
            if go is not None and not (field is not None and go["y"] < field["y"]):  # "Sign In" at the page's top is not the form's
                was = page.look
                await self.click(go)
                await self.until(lambda p, was=was: p.look != was, 15)
                await self.rest(1.5)
                return
            if not await self.scroll(self.b._stride(400)):
                return await self.rest(1.0)
            page = await self.read()

    # -------------------------------------------------------------- the mail
    async def open_mail(self, wanted: re.Pattern, site: str, since: float, here: bool = False) -> Page:
        """The user's mailbox in a new tab, and in it the newest mail that `wanted` fits. `here`: it is in front already."""
        if not here:
            mailbox = self.known.get("mail page") or self.known.get("mailbox") or "https://outlook.cloud.microsoft/mail/"
            await self.do(f"open {quote(mailbox)}")
            host = urlsplit(mailbox).netloc
            await self.until(lambda p: urlsplit(p.url).netloc == host or "outlook" in p.url, 20)
        began = time.monotonic()
        tried, old = set(), None
        # 28 December: folders were pressed in circles and the page loaded again every 12 s. The inbox that is open is
        # watched; the other places are looked at once, and it is loaded anew once.
        places, at, moved, reloaded, looked_at = ["other", "junk", "jobs"], "", began, False, []
        while time.monotonic() - began < MAIL_S:
            page = await self.read()
            if re.search(r"\b(?:enter password|pick an account|sign in to your account)\b", page.said, re.I):
                raise Ended("Your mailbox wants you to sign in. Do that, open the mail that confirms your account, then say: go on.", "Your mailbox needs you")
            row = sure = self.newest_mail(page, wanted, site)
            if row is None:
                # A line may name the sender as they like: "Workday" for the company's own address at Workday. One that has just
                # come, and after a while any unread one of today, is looked into; its link has to lead to this site.
                fits = [el for el in self.mail_lines(page, wanted) if (self.nobodys(name_of(el)) or self.left.asked and re.search(r"\bunread\b", name_of(el), re.I) and self.came_after(el, page)) and name_of(el) not in tried]
                old = {name_of(el) for el in fits} if old is None else old
                row = next((el for el in fits if name_of(el) not in old or self.left.asked or time.monotonic() - began > 30), None)
            if row is not None and name_of(row) not in tried:
                tried.add(name_of(row))
                self.opened = row
                await self.click(row, name_of(row)[:60])
                codes = _CODE_MAIL if sure or self.left.asked else self.never
                there = lambda p, codes=codes: self.link(p, site) is not None or mail_check.written_link(p.controls, lambda u: self.confirms(u, site)) != "" or codes.search(p.said) is not None  # noqa: E731
                ok, shown = await self.until(there, 12 if sure else 6)
                if ok or sure:
                    return shown
                continue
            now = time.monotonic()
            if now - began > ELSEWHERE_S and now - moved > THERE_S:
                el = None
                while places and el is None:
                    which = places.pop(0)
                    el = mail_check.place(page.controls, which, page.frame.width, name_of)
                if el is not None:
                    looked_at.append({"other": "Other", "junk": "Junk", "jobs": quote(name_of(el).split()[0])}[which])
                    at = which
                elif at and (el := mail_check.place(page.controls, "inbox", page.frame.width, name_of) or self.focused(page)) is not None:
                    at = ""  # back to where new mail comes in
                if el is not None:
                    await self.click(el, name_of(el)[:40])
                    moved = time.monotonic()
                    await self.rest(1.0)
                    continue
            if not at and not reloaded and now - began > RELOAD_S:
                reloaded = True
                await self.do("press cmd+r")
            await self.rest(1.5)
        after = f" that came after {mail_check.at(since)}" if since else ""
        what = "with the code" if wanted is _CODE_MAIL else "about confirming your account"
        also = f", and once in {', '.join(looked_at)}" if looked_at else ""
        raise Ended(f"I watched your inbox{also}, for a mail {what}{after}, and saw none from this application. When it is there, open it, then say: go on.", "The mail has not come")

    def focused(self, page: Page) -> dict | None:
        """The tab beside "Other"."""
        return next((el for el in page.controls if el.get("role") in ("AXRadioButton", "AXButton", "AXStaticText") and re.fullmatch(r"Focused\b.{0,12}", name_of(el))), None)

    never = re.compile(r"(?!)")

    @staticmethod
    def nobodys(line: str) -> bool:
        """An unread mail of today whose line does not say which company it is from."""
        if len(line) < 40 or not re.search(r"\bunread\b", line, re.I) or not re.search(r"\b\d{1,2}:\d\d\b", line):
            return False
        return all(_ANYBODY.search(re.sub(r"[^a-z0-9]", "", who.lower())) or re.search(r"no-?reply|notification", who, re.I) for who in re.findall(r"([\w.+-]+)@", line))

    def mail_lines(self, page: Page, wanted: re.Pattern) -> list[dict]:
        rows = [el for el in page.controls if el.get("role") in ("AXStaticText", "AXRow", "AXCell", "AXButton", "AXGroup", "AXLink") and _usable(el) and wanted.search(name_of(el)) and el["y"] > 0.1 * page.frame.height and el["x"] < 0.62 * page.frame.width]
        return sorted(rows, key=lambda el: el["y"])

    def newest_mail(self, page: Page, wanted: re.Pattern, site: str) -> dict | None:
        """The uppermost line of the list that fits, from this company: "Verify your candidate account", <company>@otp...."""
        who = self.company_words(site)
        rows = self.mail_lines(page, wanted)
        near = lambda el: " ".join(_text(t) for t in page.texts if abs(t["y"] - el["y"]) < 48 and abs(t["x"] - el["x"]) < 300) + " " + name_of(el)  # noqa: E731
        plain = lambda t: re.sub(r"[^a-z0-9]", "", t.lower())  # noqa: E731
        # A line that names its sender itself is taken at its word; only a bare subject is read with what is beside it.
        mine = [el for el in rows if el.get("role") != "AXStaticText" or len(name_of(el)) > 12]
        mine = [el for el in mine if self.came_after(el, page)]
        since = self.left.mail_since if not self.left.asked else 0.0
        if since:  # an account was made just now: an older mail has a link that is used up or another's
            mine = [el for el in mine if mail_check.received(name_of(el), since, time.time()) is not False]
        named = [el for el in mine if any(w in plain(mail_check.without_strangers(name_of(el) if "@" in name_of(el) or len(name_of(el)) > 70 else near(el), site)) for w in who)]
        # 28 December: the system writes in the company's name, <tenant>@otp.workday.com. Such a line says when it came; the
        # list stands left of the open mail.
        since = self.left.asked or since or time.time() - 1800
        for el in mine:
            line = name_of(el)
            if "@" not in line:  # the sender and the time are texts of their own, on the lines of this row
                line += " " + " ".join(_text(t) for t in page.texts if abs(_mid(t)[1] - _mid(el)[1]) < 40 and abs(t["x"] - el["x"]) < 300)
            if el not in named and el["x"] < 0.45 * page.frame.width and mail_check.of_this_site(line, site, _ANYBODY) and mail_check.received(line, since, time.time()):
                named.append(el)
        mine = sorted(named, key=lambda el: el["y"])
        spots: list[dict] = []  # a line of the list, and the texts in it, are one mail
        for el in mine:
            if not spots or el["y"] >= spots[-1]["y"] + max(30, spots[-1]["h"] - 6):
                spots.append(el)
        # Only one that came after a new one was asked for. Outlook may put both into one line, which is then unread again.
        if len(spots) <= self.left.mails and not (spots and re.search(r"\bunread\b", name_of(spots[0]), re.I)):
            return None
        self.found = len(spots)
        return spots[0]

    found = 0
    opened: dict | None = None  # the line of the mail that is open

    def came_after(self, el: dict, page: Page) -> bool:
        """This mail is not older than the code that was asked for: one from yesterday has another code in it."""
        if not self.left.asked:
            return True
        said, clock = name_of(el), r"\b(\d{1,2}):(\d\d)(?: ?([AP])\.?M\b)?"
        if not re.search(clock, said, re.I):
            beside = [t for t in page.texts if abs(_mid(t)[1] - _mid(el)[1]) < 40 and abs(t["x"] - el["x"]) < 420 and re.search(rf"{clock}|\b\d{{1,2}}/\d{{1,2}}\b", _text(t), re.I)]
            said += " " + _text(min(beside, key=lambda t: abs(_mid(t)[1] - _mid(el)[1]))) if beside else ""
        if re.search(r"\b(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*\.?,? \d{1,2}[:/]|\byesterday\b|\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b", said, re.I):
            return False
        if (m := re.search(clock, said, re.I)) is None:
            return True
        at, day = time.localtime(self.left.asked), 24 * 60
        hour = int(m[1]) % 12 + (12 if m[3].upper() == "P" else 0) if m[3] else int(m[1])
        return (hour * 60 + int(m[2]) - at.tm_hour * 60 - at.tm_min + 1) % day < day // 2

    def company_words(self, site: str) -> list[str]:
        """How the sender may write the company: "clearwaterhouse" of clearwaterhouse.wd5.myworkdayjobs.com."""
        u = urlsplit(site if "//" in site else "//" + site)
        parts = [u.netloc.split(".")[0], *(u.path.strip("/").split("/")[:3])]
        out = [re.sub(r"[^a-z0-9]", "", p.lower()) for p in (*parts, self.left.company)]
        return [p for p in dict.fromkeys(out) if len(p) >= 4 and not _ANYBODY.search(p)]

    def confirms(self, url: str, site: str) -> bool:
        """This address leads to the site of this application, to confirm something there."""
        host = urlsplit(site).netloc.lower()
        u = urlsplit(details.behind_safelinks(url))
        h = u.netloc.lower()
        same = h == host or h.split(".")[-2:] == host.split(".")[-2:] and h.split(".")[0] == host.split(".")[0]
        return u.scheme == "https" and same and re.search(r"activat|verif|confirm|token|valid", details.behind_safelinks(url), re.I) is not None

    def link(self, page: Page, site: str) -> dict | None:
        """The link of the mail that leads to the site of this application, and to nowhere else."""
        for el in page.controls:
            if el.get("role") == "AXLink" and _usable(el) and (url := el.get("url")) and self.confirms(url, site):
                return el
        return None

    async def mail(self, page: Page, site: str = "", here: bool = False) -> None:
        """The link that confirms the account. It opens a page of the same site, where it goes on."""
        site = site or page.url
        self.left.mail_site = site
        self.b._log("apply_mail", host=urlsplit(site).netloc)
        await self.tells("Looking for the mail that confirms it")
        shown = await self.open_mail(re.compile(r"\b(?:verify|confirm|activate|validate)\b.{0,40}\b(?:account|e-?mail|address|registration)\b", re.I), site, self.left.mail_since, here)
        if not await self.follow(shown, site):
            raise Ended("I found the mail, but no link in it that leads to the site of this application. Look at it yourself, then say: go on.", "The mail needs you")
        self.left.mails = self.found

    async def follow(self, shown: Page, site: str) -> bool:
        """Opens the link of the mail that is shown. False: it has none that leads to this application."""
        el = self.link(shown, site)
        written = "" if el is not None else mail_check.written_link(shown.controls, lambda u: self.confirms(u, site))
        if el is None and not written:
            return False
        self.left.mailed = time.time()
        host = urlsplit(site).netloc
        await self.tells("Confirming the account")
        if el is not None:
            await self.click(el, "the link that confirms the account")
        else:  # plain text: it is typed into a new tab, whole ("open" takes no address this long); the space keeps the browser from completing it
            await self.do("press cmd+t", "type " + quote(written + " "), "press return")
        ok, _ = await self.until(lambda p: urlsplit(p.url).netloc == host and "mail" not in p.url, 25)
        if not ok:
            raise Ended("I opened the link of the mail, but the site did not come up. Have a look, then say: go on.", "The page needs you")
        await self.rest(2.0)
        self.left.mail_site = ""
        self.left.filled.clear()
        return True

    async def after_the_mail(self) -> None:
        """ "Go on" after it stopped at the mail: from where the user is now. With the mail open, its link is opened."""
        site, page = self.left.mail_site, await self.read()
        verified = mail_check.says_verified(getattr(self.b, "task", "") or "")
        on_site = urlsplit(page.url).netloc == urlsplit(site).netloc
        if not on_site and not verified and await self.follow(page, site):
            return
        if on_site or verified:  # they did it: back to the application, which goes on by itself from here
            self.left.mail_site, self.left.mailed = "", time.time() if verified else self.left.mailed
            self.left.filled.clear()
            if not on_site:
                await self.do("press cmd+t", "type " + quote(site + " "), "press return")
                await self.until(lambda p: urlsplit(p.url).netloc == urlsplit(site).netloc, 25)
                await self.rest(2.0)
            return
        in_mail = re.search(r"outlook|mail\.|/mail\b", page.url) is not None
        await self.mail(page, site, here=in_mail)

    async def send_code(self, page: Page) -> None:
        """ "To verify your email address, we will send a 6-digit code": the button that sends it."""
        await self.tells("Asking for a code by mail")
        self.left.codes += 1
        if self.left.codes > 3:
            raise Ended("The site does not take the codes from your mailbox. Type the code in yourself, then say: go on.", "The page needs you")
        el = self.button(page, _ASKS_CODE)
        self.left.asked = time.time()
        await self.click(el)
        await self.until(lambda p: self.kind_of(p) == "code" or self.button(p, _ASKS_CODE) is None, 15)

    async def code(self, page: Page) -> None:
        """A code sent by mail, typed into its box."""
        yours = Ended("The site sent a code to your mailbox. Type it in, then say: go on.", "The page needs you")
        waits = lambda p: next((f for f in p.fields if f.kind == "text" and re.search(r"code", f.label, re.I) and not f.value), None)  # noqa: E731
        site, self.opened = page.url, None
        long = re.search(r"\b(\d)-digit\b", page.said, re.I)
        await self.tells("Looking for the code in the mail")
        shown = await self.open_mail(_CODE_MAIL, site, self.left.asked)
        found = self.code_in(shown, int(long[1]) if long else 0)
        await self.do("press cmd+w")
        ok, page = await self.until(lambda p: urlsplit(p.url).netloc == urlsplit(site).netloc and waits(p) is not None, 8)
        if not found or not ok:
            raise yours
        box = waits(page)  # where it is now
        await self.tells("Entering the code")
        await self.click(box.el, "code", f"type {quote(found)}")
        await self.rest(0.6)
        press = lambda p: (el := self.button(p, _CHECKS_CODE) or self.button(p, _SENDS, _ONWARDS)) and not el.get("grey") and el or None  # noqa: E731
        ok, page = await self.until(lambda p: press(p) is not None, 4, 0.3)
        if ok:
            await self.click(press(page))
        # The site goes on by itself, and may show the form for a moment before it does.
        busy = lambda p: self.button(p, _CHECKS_CODE) is not None and _CODE.search(p.said) is not None  # noqa: E731
        ok, page = await self.until(lambda p: p.url != site or not busy(p), 15)
        if not ok:
            self.left.asked = 0.0
            raise Ended("I typed the code from your mailbox, but the site does not go on. Have a look, then say: go on.", "The page needs you")
        await self.until(lambda p: p.url != site, 10)
        await self.rest(1.0)

    def code_in(self, shown: Page, long: int) -> str:
        """The code in the open mail; not one from the list of mails beside it, where an older one may be read."""
        row = self.opened
        texts = [t for t in shown.texts if row is None or t["x"] >= row["x"] + row["w"] - 12]
        for said in ("\n".join(map(_text, texts)), shown.said):
            if long:
                near = re.search(rf"\bcode\b[\s\S]{{0,200}}?(?<![\d-])(\d{{{long}}})(?![\d-])", said, re.I) or re.search(rf"(?<![\d-])(\d{{{long}}})(?![\d-])[\s\S]{{0,60}}?\bcode\b", said, re.I)
                if near:
                    return near[1]
            elif m := re.search(r"\bcode\b[^\n]{0,80}?[\s:]+([A-Z0-9]{4,10})\b|(?m:^)\s*([A-Z0-9]{6,10})\s*(?m:$)", said):
                return m[1] or m[2]
        return ""


class ApplySteps(Stages):
    """Part of Brain (loop.py): runs the script above, one bunch of lines at a turn."""

    apply_on = False  # set by the session: this request, or the answer to a question of it
    resume_only = False  # "replace the old resume with my new one": that, and nothing else of the application
    apply_left: Left | None = None  # what the last run of the same application left behind
    apply_sent = False
    apply_plain = False  # the request did not name Simplify: without a job or a form here it is one for the model
    applied: set[str] = frozenset()  # the companies that got an application already (details.applied_to)
    page_address = None  # reads the address of the page in front
    _script: Application | None = None
    _script_task: asyncio.Task | None = None

    def _leads_shared(self) -> bool:
        """`_leads`, but for the table of a shared app."""
        return bool(
            not (self.cfg.dry_run or self.cfg.guide) and getattr(self.provider, "brief", False)
            and self.space == NORM1000 and self.eyes is not None and self.controls is not None
        )  # fmt: skip

    async def _work_apply(self, frame: Frame, turn: int) -> str:
        if not self.apply_on or self._form is not None and self._form.stage == "over":
            return ""
        s = self._script
        if s is None:
            # 28 December, Private mode: the table of the shared app's controls is for the model. The script reads those
            # controls itself, and the client tells none of another app, so it leads there too (run live with Zen).
            if turn != 1 or self.form_details is None or not (self._leads() or self.table is not None and self._leads_shared()):
                return ""
            s = Application(self, self.apply_left)
            if self.resume_only and (seen := await s.survey()) is not None and s.place_of_resume(seen[0]) is None:
                self.apply_on = False  # no form that takes a resume is in front: one for the model
                return ""
            if self.apply_plain:
                await self._does("Looking at the page")
                if self.apply_left is None:
                    s.left.simplify = False  # its column is used when it is there, and not waited for
                # 25 December, 10:42: the page of the job was still coming up, so the model got it, and looked at a blank page.
                for _ in range(PAGE_S * 2):
                    if (kind := s.kind_of(await s.read())) != "" or not self._page or self._stopping():
                        break
                    await asyncio.sleep(0.5)
                if kind == "":
                    self.apply_on, self.cfg.max_seconds = False, min(self.cfg.max_seconds, forms.LONGEST_S)
                    return ""
            self.cfg.max_turns = max(self.cfg.max_turns, TURNS)
            self.cfg.max_seconds = max(self.cfg.max_seconds, LONGEST_S)
            self._script = s
            self.apply_left = s.left
            self._log("apply", known=len(s.known))
        await self._does(s.stage)
        s.out = asyncio.get_running_loop().create_future()
        if self._script_task is None:
            self._script_task = asyncio.ensure_future(s.run())
        elif s.back is not None and not s.back.done():
            s.back.set_result(frame)
        try:
            await asyncio.wait({s.out, self._script_task}, return_when=asyncio.FIRST_COMPLETED)
        except asyncio.CancelledError:
            self._script_task.cancel()
            raise
        if s.out.done():
            self._fresh_step()
            self._placed = True
            return s.out.result()
        end = self._script_task.exception()
        if not isinstance(end, Ended):
            if end is not None:
                self._log("apply_error", error=f"{type(end).__name__}: {end}"[:300])
            end = Ended("Something went wrong with this application. Have a look at the page, then say: go on.", "The page needs you")
        self.apply_sent = end.sent  # before all else: what is sent is written down, and never sent twice
        form = self._form = Form(stage="over")
        form.filled = list(dict.fromkeys(s.left.changed))
        form.missing = {k: v[0] for k, v in s.asked.items()}
        form.offers = {k: v[1] for k, v in s.asked.items()}
        form.needed = set(s.asked)
        form.pages = s.pages
        self.answer = ""
        if not end.said:
            return f"done {quote(end.short)}"
        return f"answer {quote(end.said)}\ndone {quote(end.short)}"
