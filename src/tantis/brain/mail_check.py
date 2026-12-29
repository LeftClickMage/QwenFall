"""The mail that confirms an account: which line of the mailbox it is, the link in it, where else to look, and what is said
when the application is to go on after it (apply.py does the pressing).

28 December, the owner: "failed to find this email in my outlook, but it successfully pulled up outlook". It was the first
one of the day, from <tenant>@otp.workday.com, "Verify your candidate account". The tenant had two letters, which counted
for no company's name, and the link stood in the mail as plain text.

In the mailbox nothing is sent, deleted or moved: one message is opened, and a folder that may hold it is looked into once.
"""

from __future__ import annotations

import re
import time
from urllib.parse import urlsplit

from .loosely import bare, words

# The systems that run applications: (the site of the application, where their mail comes from)
_SYSTEMS = tuple(
    (re.compile(rf"(?:^|\.)(?:{site})$"), re.compile(rf"(?:^|\.)(?:{mail})$"))
    for site, mail in (
        (r"myworkdayjobs\.com|myworkdaysite\.com|myworkday\.com|workday\.com", r"otp\.workday\.com|myworkday\.com|workday\.com"),
        (r"greenhouse\.io", r"greenhouse-mail\.io|greenhouse\.io"),
        (r"successfactors\.(?:com|eu)|sapsf\.(?:com|eu)", r"successfactors\.(?:com|eu)|sapsf\.(?:com|eu)"),
        (r"icims\.com", r"icims\.com"),
        (r"lever\.co", r"lever\.co"),
        (r"ashbyhq\.com", r"ashbyhq\.com"),
        (r"smartrecruiters\.com", r"smartrecruiters\.com"),
        (r"taleo\.net|oraclecloud\.com", r"taleo\.net|oraclecloud\.com|oracle\.com"),
        (r"paycomonline\.net|paycom\.com", r"paycom\.com|paycomonline\.(?:com|net)"),
        (r"adp\.com", r"adp\.com"),
        (r"jobvite\.com", r"jobvite\.com"),
        (r"paylocity\.com", r"paylocity\.com"),
        (r"dayforcehcm\.com", r"dayforce(?:hcm)?\.com"),
        (r"bamboohr\.com", r"bamboohr\.com"),
        (r"ultipro\.com|ukg\.(?:com|net)", r"ultipro\.com|ukg\.(?:com|net)"),
        (r"rippling\.com", r"rippling\.com"),
    )
)
_ADDRESS = re.compile(r"([\w.+-]+)@((?:[\w-]+\.)+[a-z]{2,})", re.I)
_CLOCK = r"\b(\d{1,2}):(\d\d)(?: ?([ap])\.?m\b)?"
_OLD = re.compile(r"\b(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*\.?,? \d{1,2}[:/]|\byesterday\b|\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b|\b(?:jan|feb|mar|apr|jun|jul|aug|sep|oct|nov|dec)[a-z]* \d{1,2}\b", re.I)
_JUST_NOW = re.compile(r"\b(?:just now|now|(\d{1,3}) ?min(?:ute)?s?\.? ago)\b", re.I)
_NO_ONE = re.compile(r"noreply|donotreply|notification|^system$|^mailer$")  # a sender that is no company's name
SLACK_MIN = 3  # the clock of a line has no seconds, and the mail's server may be a little off


def received(line: str, since: float, now: float | None = None) -> bool | None:
    """Whether this line came in after `since`. None: it says no time."""
    clock = re.search(_CLOCK, line, re.I)
    # What the mail says in its preview, after the time, is no date of the mail.
    if _OLD.search(line[: clock.end()] if clock else line):
        return False
    now = time.time() if now is None else now
    if clock is None:
        if m := _JUST_NOW.search(line):
            return now - int(m[1] or 0) * 60 >= since - SLACK_MIN * 60
        return None
    at, day = time.localtime(since), 24 * 60
    hour = int(clock[1]) % 12 + (12 if clock[3].lower() == "p" else 0) if clock[3] else int(clock[1])
    return (hour * 60 + int(clock[2]) - at.tm_hour * 60 - at.tm_min + SLACK_MIN) % day < day // 2


def at(since: float) -> str:
    return time.strftime("%-I:%M %p", time.localtime(since))


def of_this_site(line: str, site: str, nobody: re.Pattern) -> bool:
    """A sender in this line is the site's own, or the system that runs it writing in this company's name: of
    <tenant>.wd5.myworkdayjobs.com it is <tenant>@otp.workday.com. An address with another company's name never is; one that
    names nobody ("no-reply") only while it is unread."""
    u = urlsplit(site if "//" in site else "//" + site)
    host = (u.hostname or "").lower()
    plain = lambda t: re.sub(r"[^a-z0-9]", "", t.lower())  # noqa: E731
    ours = {p for p in map(plain, (host.split(".")[0], *u.path.strip("/").split("/")[:3])) if p and not nobody.search(p)}
    for local, domain in _ADDRESS.findall(line):
        local, domain = plain(local), domain.lower()
        if not (domain.split(".")[-2:] == host.split(".")[-2:] or any(at.search(host) and mail.search(domain) for at, mail in _SYSTEMS)):
            continue
        if local in ours or (nobody.search(local) or _NO_ONE.search(local)) and re.search(r"\bunread\b", line, re.I):
            return True
    return False


def without_strangers(line: str, site: str) -> str:
    """The line without the names in front of foreign addresses: acme at evil.example is not Acme, while jobs at acme.com is.
    Only where it is known which addresses the system behind the site writes from."""
    host = (urlsplit(site if "//" in site else "//" + site).hostname or "").lower()
    from_it = [mail for at, mail in _SYSTEMS if at.search(host)]
    if not from_it:
        return line
    return _ADDRESS.sub(lambda m: m[0] if any(mail.search(m[2].lower()) for mail in from_it) else m[2], line)


def written_link(controls: list[dict], fits) -> str:
    """A link that stands in the mail as plain text, over one line or several: the first address that `fits`."""
    texts = [el for el in controls if el.get("role") in ("AXStaticText", "AXTextArea", "AXGroup") and all(isinstance(el.get(k), int) for k in ("x", "y", "w", "h"))]
    texts.sort(key=lambda el: (el["y"], el["x"]))
    said = lambda el: str(el.get("value") or el.get("title") or el.get("label") or "")  # noqa: E731
    more = re.compile(r"[\w\-.~:/?#\[\]@!$&'()*+,;=%]+")
    for i, el in enumerate(texts):
        for start in re.finditer(r"https://", said(el)):
            url, ended, cut = "", False, False
            for piece in said(el)[start.start() :].split("\n"):
                if not (m := more.match(piece.strip())):
                    ended = True
                    break
                url += m[0]
                if m[0] != piece.strip():
                    ended = True  # words follow it on its line
                    cut = piece.strip()[len(m[0]) :].startswith("\u2026")
                    break
            last = el
            for below in texts[i + 1 :]:  # the next lines of a long address
                if ended or below["y"] - last["y"] - last["h"] > 14:
                    break
                if below["y"] < last["y"] + last["h"] - 4 or abs(below["x"] - el["x"]) > 40:
                    continue
                first = said(below).strip().split("\n")[0]
                word = first.split(" ")[0]
                if not (more.fullmatch(word) and re.search(r"[/%?=&_]", word)) or word.startswith("http"):
                    break
                url, last, ended = url + word, below, word != first
            url = url.rstrip(".,;)]'")
            if not cut and fits(url):
                return url
    return ""


# ------------------------------------------------------------------ where else it may be, each looked at once
_COUNT = r"(?:\W+(?:selected|unread|folder|items?|\d+))*"
_PLACES = {
    "other": re.compile(rf"other{_COUNT}", re.I),
    "junk": re.compile(rf"(?:junk(?: e-?mail)?|spam){_COUNT}", re.I),
    "jobs": re.compile(rf"(?:jobs?|careers?|internships?|applications?){_COUNT}", re.I),  # a rule may put it there
    "inbox": re.compile(rf"inbox{_COUNT}", re.I),
}


def place(controls: list[dict], which: str, width: int, name_of) -> dict | None:
    """The tab "Other" beside "Focused", or a folder in the left column. Never a button of the toolbar: 28 December, the
    word "junk" of "Report junk" was pressed, in the owner's mailbox."""
    named = [(el, name_of(el).strip()) for el in controls if isinstance(el.get("x"), int) and el.get("w", 0) > 0]
    if which == "other" and not any(re.fullmatch(rf"focused{_COUNT}", n, re.I) for _, n in named):
        return None
    for el, name in sorted(named, key=lambda t: (t[0].get("role") not in ("AXRow", "AXCell"), t[0].get("y", 0))):
        if not _PLACES[which].fullmatch(name):
            continue
        role, x = el.get("role"), el["x"] + el["w"] / 2
        if which == "other":
            if role in ("AXRadioButton", "AXButton", "AXStaticText"):
                return el
        elif x < 0.25 * width and role in ("AXRow", "AXCell", "AXButton", "AXLink", "AXStaticText"):
            # "Junk" alone as a mere text or button is the word under "Report junk"; a folder is a row of the column.
            if re.fullmatch(r"junk", name, re.I) and role in ("AXStaticText", "AXButton"):
                continue
            return el
    return None


# ------------------------------------------------------------------ "I've opened the email. Go on."
_DID = re.compile(
    r"(?:\W*(?:ok(?:ay)?|now|yes|alright|so|and|um+|uh+)\b)*\W*(?:"
    r"(?:i(?:'ve| have)? (?:just |already |now )?(?:opened|found|got) (?:the |that |your |my )?(?:e-?mail|mail|message)"
    r"|(?:the |that )?(?:e-?mail|mail|message)(?:'s| is) (?:now )?(?:open(?:ed)?|here|there)(?: now)?"
    r"|(?P<done>i(?:'ve| have)? (?:just |already |now )?(?:verified(?: (?:it|my (?:e-?mail|account)|the (?:e-?mail|account)))?|confirmed (?:it|my (?:e-?mail|account)|the (?:e-?mail|account))|(?:clicked|pressed|opened) (?:on )?the (?:verification |confirmation )?link)"
    r"|(?:it|the account|my account|the e-?mail)(?:'s| is)(?: now)? (?:verified|confirmed|activated)))"
    r")(?:\W*(?:so|and|now|then|you can|please)\b)*(?:\W*(?:go on|go ahead|continue|keep going|carry on|proceed|finish(?: it)?))?(?:\W*(?:please|now|with (?:it|the application)))*\W*",
    re.I,
)


# In any other words (loosely.py), while an application waits for this mail. The words it may have besides:
_MAIL_WORDS = set(
    "email emails e-mail mail e message one it it's its that that's this the a an my your i i'm i've i'd you you're we we're me in on of from by via through with to for at and so then now already finally since because but here there right"
    " is are was be been has have had got get found find see seeing looking opened open opening up pulled loaded ready visible showing shown displayed located received captured unfolded front screen display view monitor window laptop computer"
    " clicked click pressed tapped hit touched followed used using did done finished completed went visited worked works link links button verification verify verified verifying confirmation confirm confirmed confirming activation activated activate validated authorized approved account account's email's mail's address sorted set good active live everything all"
    " go going ahead on continue continuing proceed proceeding carry keep move moving forward advance next step part steps process application app rest thing things resume start finish finishing press when again back as well let work can may should could tell check if know whether possible able possibly to get job signup sign status identity complete set setup stage task phase what's next along through following under sitting present do your thing going's enabled usable using usage user am after myself sent gone order own end use used checked box via into back click clicks starting clicking moving confirming following appearing loading let's we'll clear way".split()
)
# Not what one does with a link to be verified by it.
_OTHER_DEEDS = set("shared copied emailed replied asked needed wanted failed expired blocked deleted archived closed saved forwarded missed attached printed scheduled planned drafted".split())
_NOT_SO = re.compile(r"\b(?:not|never|no|nothing|without|missing|cannot|\w+n't|cant|didnt|wont|havent|isnt|doesnt|don'?t)\b")
_BY_NOW = r"\b(?:now that|since|because|after (?:i|the|my|click\w*)\b|following|as i(?:'ve)?\b)"
_QUESTION = re.compile(r"^(?:how|what(?!'s next)|where|why|which|who|did|do|does|is|are|has|have you|should|when|check if|tell if|check|tell me)\b")
_LINK_DONE = re.compile(
    r"\b(?:(?!speed|need|feed|embed|proceed|indeed)\w{2,}ed|(?:i|just|already|have) hit|did|done|went through)\b.{0,25}\b(?:link|(?:verify|verification|confirm|confirmation|activate|activation)(?: \w+)? button|verification|confirmation|activation|process)\b"
    r"|\bfollowing (?:the|that) (?:e-?mail )?link\b|\blinks?(?: (?:in|from) (?:the|my|that) e-?mail)?(?: (?:is|was|has|has been|already|now))* (?:clicked|used|done|worked|followed|opened)\b|\b(?:verification|confirmation|activation) (?:is|was|has been)?\s?(?:all )?(?:done|finished|completed?|good|set)\b"
    r"|\b(?:account|it|e-?mail|address|everything|i|i'm|i've|that|that's|it's|account's|all)(?: (?:status|is|are|was|am|have|has|been|got|now|already|finally|all|just|email|my|\w+ly))* (?:verified|confirmed|activated|validated|authorized|approved|sorted|active|enabled|official)\b"
    r"|\b(?:verified|confirmed|activated|validated) (?:it|my|the|everything|that|through|via|by|with|using)\b"
)
_MAIL_OPEN = re.compile(
    r"\b(?:(?:e-?mail|mail|message)(?:'s| is| has| has been| was)?|(?:one|it|that|this)(?:'s| is| has been| was))(?: (?:now|already|all|right|up and|found and|loaded and|up|finally|been))*(?: (?:open|opened|up|here|there|ready|visible|present|active|surfaced|sitting there|loaded|displayed|showing|shown|found|located|pulled up|in front|on (?:my |the )?(?:screen|display|monitor|laptop|computer)|in view))\b"
    r"|(?:^|\b(?:i|i've|i have|i'm|i am|we|we have|that|and|now)\s)(?:\w+ly )?(?:(?!need|want|speed|feed|proceed)\w{2,}ed|found|got|have|see|caught|pulled up|looking at)\b.{0,30}\b(?:e-?mail|mail|message|it|link|confirmation)\b"
)


def _says_loosely(text: str) -> str:
    """ "done", "open" or "" for "email's up, keep going" and "i followed the link so my account is good"."""
    plain = bare(text)
    if not plain or len(plain.split()) > 32 or _NOT_SO.search(plain) or _QUESTION.search(plain) and not re.search(_BY_NOW, plain):
        return ""
    if any(w not in _MAIL_WORDS and (w in _OTHER_DEEDS or not w.endswith(("ed", "ly"))) for w in words(plain)) or re.match(r"(?:get|open|an e-?mail)\b", plain):
        return ""
    return "done" if _LINK_DONE.search(plain) else "open" if _MAIL_OPEN.search(plain) else ""


def says_the_mail(text: str) -> bool:
    """ "I've opened the email. Go on.", "the email is open", "I verified it, go on"."""
    return _DID.fullmatch(text.replace("\u2019", "'")) is not None or _says_loosely(text) != ""


def says_verified(text: str) -> bool:
    m = _DID.fullmatch(text.replace("\u2019", "'"))
    return m is not None and m["done"] is not None or _says_loosely(text) == "done"
