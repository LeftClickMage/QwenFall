"""The user's own details for forms (name, address, school ...): a text file
that they write, and what they say ("my GPA is 3.7"). Nothing is ever made up:
22 December, on a made-up Workday page, the small model typed "John" and "Doe".

The file is my-details.txt in the data folder (~/.qwenfall), one "First name: Sam"
a line. Only code reads it; no model and no log gets it.
"""

from __future__ import annotations

import re
from pathlib import Path

FILE = "my-details.txt"
TEMPLATE = """# Your details, for "fill out this form" and "apply to this job".
# Write your answer after the colon. Empty lines are left alone, and QwenFall asks.
# This file stays on this Mac. Add any line you like, with the words of the form:
# Are you legally authorized to work in the United States?: Yes

First name:
Last name:
Email:
Phone:
Phone type: Mobile
Address:
City:
State:
Zip code:
Country: United States of America

School:
Degree:
Major:
GPA:
Graduation date:

LinkedIn:
Website:

How did you hear about us:
Legally authorized to work:
Need sponsorship:
Previously worked here: No
"""

# What a form calls it, and what a person does. The first pattern that fits a label wins.
# "Eligible to work in the US", but not "allowed to work weekends", "able to work rotating shifts" (22 December: Yes).
_AT_A_JOB = r"\W+(?:legally|lawfully|here|for (?:any|us|our|the|this)|(?:in|within|at|on) (?!(?:an?|the (?:evenings?|nights?|mornings?|weekends?|office|field|summer|fall|autumn|spring|winter|heat|cold|rain|afternoons?|holidays?)|shifts?|teams?|groups?|person|early|weekends?|holidays?|call|site|confined|high|hot|cold)\b)).*"
KINDS: list[tuple[str, str]] = [
    ("preferred first name", r"prefer(?:red)? (?:first )?name|nick ?name|goes by"),
    ("middle name", r"middle (?:name|initial)"),
    ("first name", r"(?:legal )?(?:first|given) name(?:s|\(s\))?|forename"),
    ("last name", r"(?:legal )?(?:last|family) name(?:s|\(s\))?|surname"),
    ("full name", r"(?:your |full |legal )*name|signature|full legal name"),
    ("email", r"(?:confirm |your )?e-?mail(?: address)?"),
    ("phone type", r"(?:phone|device) (?:device )?type|type of phone"),
    ("phone country", r"country (?:phone )?code|phone country.*"),
    ("phone extension", r"(?:phone )?ext(?:ension)?"),
    ("phone", r"(?:mobile|cell|home|contact|your|primary)? ?(?:phone|telephone|cell|mobile)(?: ?number| ?no)?"),
    ("address 2", r"(?:street )?address(?: line)? ?(?:2|two)|apartment.*|apt.*|suite.*|unit"),
    ("address", r"(?:street |home |mailing |current )?address(?: line)?(?: ?(?:1|one))?|street"),
    ("city", r"(?:city|town)(?: ?/ ?town)?|(?:current )?location(?: ?\(city\))?|(?:what )?city (?:do )?you (?:live|are based) in"),
    ("county", r"county"),
    ("state", r"state(?: ?/ ?(?:province|region|territory)| or province)?|province|region"),
    ("zip code", r"(?:zip|postal|post)(?: ?/ ?postal)? ?code|zip"),
    ("country", r"country(?: ?/ ?(?:region|territory))?(?: of residence)?"),
    ("school", r"(?:name of )?(?:your |current )?(?:school|university|college)(?:(?: or | ?/ ?)(?:school|university|college))?(?: ?name)?|school ?/ ?university|institution|(?:what|which) (?:school|university|college)(?: or (?:university|college))? (?:do|are) you (?:currently )?(?:attend|go to|enrolled (?:in|at)|attending|study at).*"),
    ("degree", r"degree(?: type| level)?|level of (?:education|degree)|(?:highest )?(?:level of )?education(?: level)?"),
    ("major", r"(?:your )?(?:major|field of study|area of study|course of study|discipline|concentration)"),
    ("gpa", r"(?:cumulative |overall |current )?(?:gpa|grade point average)(?: ?\(.*\)| (?:out of|on a) .*)?|overall result(?: ?\(gpa\))?"),
    ("graduation date", r"(?:expected |anticipated )?(?:graduation|completion)(?: ?(?:date|year|month))?(?: ?\(.*\))?|(?:to|end date) ?\((?:actual or )?expected\)|when (?:do|will|are|did) you (?:(?:expect(?:ed|ing)?|plan(?:ning)?|hope|hoping|going|anticipate) (?:to |on )?)?(?:graduat\w*|(?:finish|complet|earn|receiv)\w* (?:your |the )?(?:degree|studies|school|college|program)).*|expected graduation"),
    ("linkedin", r"linked ?in(?: (?:profile|url|profile url|page))?"),
    ("github", r"git ?hub(?: (?:profile|url|page))?"),
    ("website", r"(?:personal |your )?(?:web ?site|portfolio)(?: ?url| link)?|url"),
    ("how heard", r"how did you (?:hear|find out|learn) (?:about|of).*|(?:job |referral )?source"),
    ("authorized", rf"(?:are you )?(?:legally |currently )*(?:authori[sz]ed|eligible|allowed|permitted) to (?:legally |lawfully )?(?:work|be employed)(?:{_AT_A_JOB})?|(?:are you )?(?:currently )*(?:legally |lawfully )able to work(?:{_AT_A_JOB})?|(?:are you )?able to (?:legally |lawfully )?work (?:in|within) (?:the )?(?:u\.? ?s\b|united|usa|america|country|this country).*|(?:do you )?have the (?:legal )?right to work.*|(?:legal )?right to work.*|work authori[sz]ation(?: status)?"),
    ("sponsorship", r"(?:do|will|would)?.*\b(?:need|require)s?\b.*\bsponsor(?:ship)?\b.*|need sponsorship|visa sponsorship|sponsorship"),
    ("previously worked", r"(?:have you )?(?:previously|ever|formerly) (?:been employed|worked|work).*|(?:are|were) you (?:a |an )?(?:(?:former|previous|current|past|ever)(?:,? ?(?:or|/|and) ?|,? ))*(?:an )?employee.*|(?:former|previous) employee.*"),
    ("over 18", r"(?:are you )?(?:at least |over )?(?:18|eighteen)(?: years)?.*"),
    ("start date", r"(?:earliest |available |desired |possible |preferred )*start date.*|when (?:can|could|would) you (?:be able to |like to )?(?:start|begin).*|when (?:are|will) you (?:be )?(?:available|able|free|ready)(?: to (?:start|begin|join|work).*)?|date available|availability date"),
    ("salary", r"(?:what (?:are|is) your )?(?:desired |expected |target )*(?:hourly |annual |base )*(?:salary|pay|compensation|wage)(?: (?:rate|expectations?|requirements?|range))*(?: ?\(.*\))?|(?:desired |expected )?hourly (?:pay|rate|wage).*"),
    ("current employer", r"(?:name of )?(?:your )?(?:(?:current|most recent|present|latest|last)(?: (?:or|/|and) (?:most recent|previous|last|former|current))? )?(?:company|employer)(?: name)?"),
    ("gender", r"gender(?: identity)?|sex"),
    ("pronouns", r"(?:your )?pronouns"),
    ("ethnicity", r"race.*|ethnicity.*|hispanic or latino.*|are you hispanic.*"),
    ("veteran", r"(?:protected )?veteran(?: status)?.*|are you a (?:protected )?veteran.*"),
    ("disability", r"disability(?: status)?.*|do you have a disability.*"),
    ("date of birth", r"(?:date of birth|birth ?(?:day|date)|dob)"),
]  # fmt: skip
_KINDS = [(kind, re.compile(rf"\W*(?:what(?:'s| is) )?(?:your |the |my )?(?:{rx})\W*", re.I)) for kind, rx in KINDS]
# A model never puts these into a page on its own word: they come from the user.
PERSONAL = {k for k, _ in KINDS} - {"website", "country", "state", "city", "how heard", "degree", "source", "full name"}


def clean_label(label: str) -> str:
    label = re.sub(r"\s*(?:\*|\(required\)|\brequired\b|\(optional\)|\boptional\b|\bselect one\b|\bplease select\b|\bchoose(?: one)?\b)\s*", " ", label, flags=re.I)
    return " ".join(label.split()).strip(" :.-")


def kind_of(label: str) -> str:
    """ "Legal First Name*" -> first name; "" for a question of its own."""
    label = clean_label(label)
    return next((kind for kind, rx in _KINDS if rx.fullmatch(label)), "")


def _words(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in _SMALL]


_SMALL = set("a an the of to in for or and is are you your do does will would be this that at on with we our us please now future have has any".split())

_SAID = re.compile(
    r"\bmy (?P<k>(?:[\w-]+ ){0,3}?[\w-]+) (?:is|are|=|will be|was) (?:called |at |in )?(?P<v>[^,;]+?)(?=\s*(?:$|[,;]|\.(?:\s|$)|\band (?:my|i|the|then|fill|apply)\b|\bbut\b|\bso (?:fill|apply)\b))",
    re.I,
)
_I_AM = [
    ("full name", re.compile(r"\bmy name(?:'s| is) (?P<v>[A-Z][\w'-]+(?: [A-Z][\w'-]+){1,3})")),
    ("school", re.compile(r"\bi (?:go to|study at|attend) (?P<v>[A-Z][\w' -]+?)(?=\s*(?:$|[,;.]|\band\b))", re.I)),
    ("major", re.compile(r"\bi(?:'m| am) (?:studying|majoring in|a (?=\w+ major))(?P<v>[\w &-]+?)(?: major)?(?=\s*(?:$|[,;.]|\band\b|\bat\b))", re.I)),
    ("graduation date", re.compile(r"\bi(?:'ll| will)? graduate (?:in |on )?(?P<v>[\w ,/]+?)(?=\s*(?:$|[;.]|\band\b))", re.I)),
    ("sponsorship", re.compile(r"\bi (?:(?P<v>do not|don'?t|do|will|won'?t|will not) )?(?:need|require) (?:a |any )?(?:visa )?sponsor(?:ship)?\b|(?P<none>^\W*no (?:visa )?sponsorship\b)", re.I)),
    ("authorized", re.compile(r"\bi(?:'m| am) (?P<v>not )?(?:legally )?(?:authorized|allowed|eligible) to work\b", re.I)),
    ("start date", re.compile(r"\bi(?: can|'m able to| am able to| could| would|'d)(?: like to| be able to)? start (?:on |in |by |around )?(?P<v>(?:\d|january|february|march|april|may|june|july|august|september|october|november|december|as soon as|immediately|right away|next|mid|early|late|the)[\w ,/]*?)(?=\s*(?:$|[;.]|\band\b))", re.I)),
    ("how heard", re.compile(r"\bi (?:heard about|found) (?:this|it|them|the job|you|you guys) (?:on|through|from|at|via) (?P<v>[\w ]+?)(?=\s*(?:$|[,;.]|\band\b))", re.I)),
]  # fmt: skip


def said(text: str) -> dict[str, str]:
    """ "My GPA is 3.7 and my phone number is 555 0100" -> {gpa: 3.7, phone: 555 0100}."""
    text = " ".join(text.replace("\u2019", "'").split())
    out: dict[str, str] = {}
    for kind, rx in _I_AM:
        if m := rx.search(text):
            v = (m["v"] or "").strip()
            if kind == "sponsorship":
                v = "No" if m["none"] or re.search(r"n'?t\b|not\b|dont", v, re.I) else "Yes"
            elif kind == "authorized":
                v = "No" if v else "Yes"
            out[kind] = v
    for m in _SAID.finditer(text):
        kind = kind_of(m["k"])
        if kind and kind not in out:
            out[kind] = re.split(r",? and (?=.*\d)", m["v"])[0].strip() if "name" in kind else m["v"].strip()
    return out


def read(text: str) -> dict[str, str]:
    """The lines of the file: {kind, or the words of the form in lower case: value}."""
    out: dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        cut = line.find("?:") + 1 or line.find(":")
        key, value = line[:cut].strip(), line[cut + 1 :].strip()
        if cut > 0 and value:
            out.setdefault(kind_of(key) or clean_label(key).lower(), value)
    return out


def path(data_dir: str) -> Path:
    return Path(data_dir) / FILE


def load(data_dir: str, memory: str = "") -> dict[str, str]:
    """The file, and what "Remember that my ..." kept."""
    found: dict[str, str] = {}
    for part in re.split(r"[|\n]", memory.split("Stated preferences:", 1)[1]) if "Stated preferences:" in memory else []:
        found |= said(re.sub(r"^\s*(?:remember (?:that )?)?", "", part))
    try:
        file = path(data_dir)
        if file.is_file() and file.stat().st_size < 100_000:
            found |= read(file.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        pass
    return found


def make_file(data_dir: str) -> Path | None:
    """The file with its empty lines, when there is none yet."""
    file = path(data_dir)
    try:
        if not file.exists():
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(TEMPLATE, encoding="utf-8")
            file.chmod(0o600)
        return file
    except OSError:
        return None


_US = r"(?:the )?(?:u\.?s\.?a?\b\.?|united states(?: of america)?)"
_ELSEWHERE = re.compile(
    r"\b(?:in|for|within) (?:the )?(?:canada|mexico|united kingdom|u\.?k\b|great britain|england|scotland|ireland|germany|france|spain|italy|portugal|netherlands|belgium|switzerland|austria|sweden|norway|denmark|finland|poland|czech\w*|hungary|romania|greece|turkey"
    r"|europe\w*|e\.?u\b|eea|schengen|australia|new zealand|japan|south korea|korea|china|hong kong|taiwan|singapore|malaysia|thailand|vietnam|philippines|indonesia|india|pakistan|israel|u\.?a\.?e\b|united arab emirates|dubai|saudi arabia|qatar|egypt|nigeria|kenya|south africa|brazil|argentina|chile|colombia|peru)\b", re.I)  # fmt: skip
_WITHOUT = re.compile(r"\b(?:without|not (?:need|require|be in need of)|no need for|won'?t (?:need|require)|don'?t (?:need|require)|do not (?:need|require))\b.{0,60}\b(?:sponsor\w*|visa)\b", re.I)
_MAY_WORK = re.compile(r"\b(?:authori[sz]\w*|eligib\w*|able|allowed|permitted|legal(?:ly)?|right|can you|entitled)\b.*\bwork\b|\bwork authori[sz]ation\b|\bunrestricted\b", re.I)
_LAW = re.compile(r"\b(?:sponsor\w*|visa|authori[sz]\w*|eligib\w*|right to work|work permit|able to work|permitted to work|allowed to work)\b", re.I)


def of_the_law(label: str, details: dict[str, str]) -> str | None:
    """The answer to a question about work permits and sponsorship, worked out from the two that the user gave: may they work,
    do they need a sponsor. "" when these two do not settle it, None when it asks for neither or is asked the usual way.
    22 December: "authorized to work in Canada?" got the Yes for the user's own country, and "I will not require
    sponsorship" got No."""
    text = " ".join(label.replace("\u2019", "'").split())
    if not _LAW.search(text):
        return None
    may, needs = (details.get(k, "").strip().lower()[:3] for k in ("authorized", "sponsorship"))
    home = details.get("country", "").strip().lower()
    if m := _ELSEWHERE.search(text):
        there = re.sub(r"^(?:in|for|within) (?:the )?", "", m[0].lower())
        if there != home or re.search(_US, text, re.I):
            return ""
    if re.search(r"\bor\b[^?]*\b(?:need|require|sponsor)", text, re.I) and re.search(r"\b(?:authori[sz]|eligib|allowed|permitted|able)", text.lower().split(" or ")[0]):
        return ""  # "authorized, or will you need sponsorship?": yes to which?
    if re.search(r"\b(?:citizen|permanent resident|green card|itar|u\.?s\.? person|clearance|which|what|type of|status|explain|describe|if (?:yes|no|so)|expir\w*)\b", text, re.I) and re.search(r"\b(?:citizen|permanent resident|green card|itar|person|clearance|which|what|type of|explain|describe|if (?:yes|no|so)|expir\w*)\b", text, re.I):
        return ""
    if re.search(r"\bun(?:able|authori[sz]ed)\b|\bnot (?:able|authori[sz]ed|eligible|allowed|permitted)\b", text, re.I):
        if _WITHOUT.search(text) and needs in ("no", "yes") and may:
            return "No" if needs == "no" and may == "yes" else "Yes"
        return ""
    if _WITHOUT.search(text):
        if needs == "no" and (may == "yes" or not _MAY_WORK.search(text)):
            return "Yes"
        return "No" if needs == "yes" or may == "no" else ""
    if re.search(r"\bunrestricted\b", text, re.I):
        return "Yes" if may == "yes" and needs == "no" else ""
    return None


_ASKS_MORE = re.compile(r"\b(?:appl(?:y|ied)|interview\w*|related|relative|family|contract\w*|consult\w*|vendor|temp|referred|friends?)\b", re.I)


def value_for(label: str, details: dict[str, str]) -> str:
    """What the user wrote or said for this field; "" when they did not."""
    kind, name = kind_of(label), clean_label(label).lower()
    if name in details:
        return details[name]
    if (settled := of_the_law(label, details)) is not None:
        return settled
    if kind == "previously worked" and _ASKS_MORE.search(label):
        return ""  # "have you worked for us or applied before": they only said the first
    whole, part = in_parts(label)
    if part:
        return date_part(value_for(whole, details), part)
    if kind == "phone" and re.search(r"\b(?:home|land ?line)\b", label, re.I) and re.search(r"mobile|cell", details.get("phone type", ""), re.I):
        return ""  # they said that it is a mobile
    if kind in details:
        return details[kind]
    full = details.get("full name", "").split()
    if kind == "full name" and details.get("first name") and details.get("last name"):
        return f"{details['first name']} {details['last name']}"
    if len(full) >= 2 and kind in ("first name", "last name"):
        return full[0] if kind == "first name" else full[-1]
    if kind:
        return ""
    want = set(_words(name))
    best = ("", 0.0)
    for key, value in details.items():
        has = set(_words(key))
        if len(has) >= 2 and want:
            share = len(has & want) / len(has | want)
            if share > best[1]:
                best = (value, share)
    return best[0] if best[1] >= 0.6 else ""


_MONTHS = "january february march april may june july august september october november december".split()
_DATES = ("graduation date", "start date", "date of birth")
_MONTH_SAID = re.compile(rf"\b(?:{'|'.join(_MONTHS)}|\d{{1,2}}/\d{{1,4}})\b", re.I)
_PART = re.compile(r"^(?P<of>.*?) ?[|] ?(?P<part>month|day|year)$", re.I)
_PART_NAMED = re.compile(r"^(?:(?P<a>.+?)(?: date)? \(?(?P<p>month|day|year)\)?|(?P<q>month|day|year)(?: of)? (?P<b>.+))$", re.I)
_YEAR_ASKED = re.compile(r"^(?:in )?(?:what|which) (?P<p>year|month) (?:do|will|are|did) you (?:expect(?:ed)? to |plan(?:ning)? to |going to )*graduat\w*.*$", re.I)


def in_parts(label: str) -> tuple[str, str]:
    """ "Start Date | month", "Graduation Year": the date that it is a piece of, and which piece."""
    label = clean_label(label)
    if m := _PART.match(label):
        return m["of"], m["part"].lower()
    if m := _YEAR_ASKED.match(label):
        return "graduation date", m["p"].lower()
    if m := _PART_NAMED.match(label):
        whole = m["a"] or m["b"]
        for w in (f"{whole} date", whole):
            if kind_of(w) in _DATES:
                return w, (m["p"] or m["q"]).lower()
    return "", ""


def date_part(value: str, part: str) -> str:
    """The month (05), day or year of "05/2028", "May 2028", "May 18, 2027", "2027-05-18". Nothing is made up:
    "June 1" has no year."""
    low, month, day, year = value.lower(), "", "", ""
    if m := re.search(r"\b(\d{4})-(\d{1,2})(?:-(\d{1,2}))?\b", low):
        year, month, day = m[1], m[2], m[3] or ""
    elif m := re.search(r"\b(\d{1,2})/(\d{1,2})/(\d{4}|\d{2})\b", low):
        month, day, year = m[1], m[2], m[3]
    elif m := re.search(r"\b(\d{1,2})/(\d{4})\b", low):
        month, year = m[1], m[2]
    elif m := re.search(r"\b(\d{1,2})/(\d{1,2})\b", low):
        month, day = m[1], m[2]
    else:
        if m := re.search(rf"\b({'|'.join(n[:3] for n in _MONTHS)})[a-z]*\b", low):
            month = str([n[:3] for n in _MONTHS].index(m[1]) + 1)
            day = (d := re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\b(?!\d)", low)) and d[1] or ""
        year = (y := re.search(r"\b((?:19|20)\d\d)\b", low)) and y[1] or ""
    if month and not 1 <= int(month) <= 12:
        return ""
    if len(year) == 2:
        year = "20" + year if int(year) < 50 else "19" + year
    return {"month": month.zfill(2) if month else "", "day": day.zfill(2) if day else "", "year": year}[part]


_FORMAT = re.compile(r"\b(?:(?P<my>mm ?[/.-] ?y{2,4})|(?P<mdy>mm ?[/.-] ?dd ?[/.-] ?y{2,4})|(?P<ymd>yyyy ?- ?mm ?- ?dd)|(?P<y>yyyy))\b", re.I)


def in_format(value: str, hint: str) -> str:
    """A date the way that the field asks for it: "May 2028" is 05/2028 under "(MM/YYYY)". "" when it lacks a piece."""
    m = _FORMAT.search(hint)
    if not m or not any(date_part(value, p) for p in ("month", "year")):
        return value
    month, day, year = (date_part(value, p) for p in ("month", "day", "year"))
    parts = {"my": (month, year), "mdy": (month, day, year), "ymd": (year, month, day), "y": (year,)}[m.lastgroup]
    return ("-" if m.lastgroup == "ymd" else "/").join(parts) if all(parts) else ""


def month_names(value: str) -> list[str]:
    """How a list may write the month 05: May, 5, "05 - May"."""
    n = int(value) if value.isdigit() and 1 <= int(value) <= 12 else 0
    if not n:
        return []
    name = _MONTHS[n - 1].capitalize()
    return [name, name[:3], str(n), f"{n:02} - {name}", f"{n} - {name}", f"{name} ({n:02})", f"{n:02} {name}", f"{name[:3]} {n:02}"]


def not_theirs(label: str, text: str, task: str, details: dict[str, str]) -> bool:
    """A model wants to type a name, a number or an address of the user that they never gave."""
    kind = kind_of(label)
    if kind not in PERSONAL or not text.strip():
        return False
    if kind in _DATES and re.search(r"\d", text) and _MONTH_SAID.search(task):
        return False  # "June 1" said, and "06" typed
    heard = re.sub(r"[\W_]+", "", " ".join([task, *details.values()]).lower())
    return re.sub(r"[\W_]+", "", text.lower()) not in heard


# ---------------------------------------------------------------- answers to what a form left open

_PUTS = r"(?:(?:i'?m|i was|i am) thinking(?: of| about)?|i'?d like(?! to\b)|i want(?! to\b)|the answer is|put|say|write|enter|type|use|set|answer|select|choose|pick|mark|make (?:it|that)|go with|fill in|it'?s|is|are|would be|should be|will be|=|:)"
_TONGUES = "english|spanish|french|german|mandarin|cantonese|chinese|japanese|korean|hindi|urdu|arabic|portuguese|italian|russian|vietnamese|tagalog|polish|turkish|farsi|persian|hebrew|greek|dutch|swedish|bengali|punjabi|tamil|telugu|swahili|ukrainian|asl"
_STATES_IT = [  # the verb says which question it is for
    ("hours available per week", re.compile(r"^i(?:'m| am| can| could|'d be)? ?(?:be )?(?:available|free|good|work|do|doing|down)(?: for| to work| to do)? (?:about |around |like |up to )?(?P<v>\d{1,2})(?= hours).*$", re.I)),
    ("languages", re.compile(r"^i (?:can )?speak (?P<v>.+)$", re.I)),
    ("preferred name", re.compile(r"^(?:[Ii] go by|(?:[Jj]ust |[Pp]lease )?[Cc]all me|(?:[Pp]eople|[Ee]veryone|(?:[Mm]y )?[Ff]riends) (?:just )?calls? me) (?P<v>[A-Z][\w'-]*(?: [A-Z][\w'-]*)?)(?: instead)?$")),
    ("referral referred", re.compile(r"^(?P<v>[A-Z][\w.'-]*(?: [A-Z][\w.'-]*){0,3}) (?:(?:has|had|was the one who|is who|is the one who) )?(?:referred|recommended) me\b.*$")),
    ("referral referred", re.compile(r"^[Ii](?:'m| am| was| got) (?:referred|recommended) by (?P<v>[A-Z][\w.'-]*(?: [A-Z][\w.'-]*){0,3})\b.{0,20}$")),
    ("current employer", re.compile(r"^[Ii](?:'m| am)? (?:currently |now )?(?:work(?:ing)?|employed)? ?(?:at|for) (?P<v>[A-Z](?:(?!,? (?:and|but) [a-z]|[,;] [a-z]).)*)$")),
    ("location", re.compile(r"^[Ii](?:'d| would|'m| am)? ?(?:prefer|like|love|looking|hoping|want|wanna)?(?:ring)?(?: to (?:be|work|live|stay))?(?: located| based)? in (?P<v>[A-Z](?:(?!,? (?:and|but) [a-z]|[,;] [a-z]).)*)$")),
]  # fmt: skip
_REPLIES = [re.compile(p, re.I) for p in (
    rf"^for (?:the |my |that |this )?(?P<l>.+?)(?:\s*,\s*|\s+)(?:(?:just|you can|please|i'd|i want|i'll)\s+)*{_PUTS}\s+(?:(?:down|in|as|to|that it'?s)\s+)?(?P<v>.+)$",
    r"^(?:(?:just|you can|please|can you|then|ok|okay|and)\s+)*(?:put|say|write|enter|type|use|answer|select|choose|pick|mark|go with|fill in)\s+(?:down |in )?(?P<v>.+?)\s+(?:for|under|in|on|to|as|next to)\s+(?:the |my |that |this )?(?P<l>.+)$",
    r"^(?:(?:just|please|then|ok|okay|and)\s+)*(?:set|make|change)\s+(?:the |my )?(?P<l>.+?)\s+(?:to|as)\s+(?P<v>.+)$",
    r"^(?P<v>yes|yeah|yep|no|nope)\W+(?:to|for|on)\s+(?:the |my |that |this )?(?P<l>.+)$",
    r"^(?:(?:and|well|so|oh|also)\s+)*(?:my\s+|the\s+)?(?P<l>.+?)(?:\s+(?:is|are|would be|should be|will be)|\s*:|'s)\s+(?P<v>.+)$",
    r"^(?:.{0,60}?\b(?:a|an|my|the)\s+)?(?P<l>.+?)\s+of\s+(?P<v>\$?\d.*)$",
    r"^i(?:'ve| have)(?: got| had)?\s+(?P<v>(?:about |over |almost )?\d+\+?(?: (?=years?|months?))?(?:years?|months?)?)\s+(?P<l>(?:years? )?(?:of )?.+)$",
    r"^(?P<l>(?!(?:i|it|that|this|well|so|oh|um|hell|like|yes|no)\b)[a-z][\w' ]{2,40}?)[,:]? (?P<v>yes|no)$",
    r"^(?P<l>(?!(?:i|it|that|about|like|for)\b)[a-z][\w' +#]{1,30}?)[,:]? (?P<v>\d+\+? years?)$",
)]  # fmt: skip
_YES = re.compile(r"^(?:yes|yeah|yep|yup|sure|correct|of course|absolutely|true|definitely)\b", re.I)
_NO = re.compile(r"^(?:no|nope|nah|negative|false)\b", re.I)
_ABOUT_ME = re.compile(r"\b(?:i(?:'m| am|'d| would| can| could|'ll| will| do| have|'ve)?)\b", re.I)
_DENIES = re.compile(r"\b(?:not|n't|never|unable|no longer|refuse|unwilling|(?:select|put|say|choose|pick|mark|answer|click|that'?s an?|be an?|is an?|it'?s) no|can'?t|cannot|won'?t|don'?t|wouldn'?t|haven'?t|isn'?t|dont|cant|wont)\b", re.I)
_YES_NO = re.compile(r"^\W*(?:are|do|does|did|have|has|will|would|can|could|is|were)\b", re.I)
_VALUE = re.compile(r"^\W*(?:\$?\d[\w ,./$-]*|\$.*|https?://\S+|(?:www\.)?[\w-]+(?:\.[\w-]+)+(?:/\S*)?|[\w.+-]+@\S+|(?:january|february|march|april|may|june|july|august|september|october|november|december)\b.{0,16}|as soon as possible|immediately|right away|asap)\W*$", re.I)
SKIPS = re.compile(
    r"^\W*(?:(?:ok|okay|just|please|you can|then|no|nah|and|now)[\s,]+)*(?:skip\b|leave\b.{0,30}\b(?:blank|empty|out|alone|open)\b|ignore\b|never ?mind\b|(?:go|keep going|continue|carry on|move on|proceed)\b.{0,12}\b(?:without|anyway|regardless)\b|(?:i )?(?:don'?t|do not) (?:have|need|want|care)\b|(?:it |that )?does(?:n'?t| not) matter\b|not (?:needed|applicable)\b|n/?a\b)", re.I)  # fmt: skip


# What a form asks about the person and leaves to them. Only their own words answer it, and only for the question that they are about.
DECLINED = "I do not wish to answer"
_ASKED_OF_ALL = {
    "gender": (r"gender|sex", r"(?P<v>male|man|guy|boy|female|woman|girl|non-?binary)"),
    "ethnicity": (r"race|ethnicity|ethnic(?: group| background)?|hispanic question", r"(?P<v>white|caucasian|black|african[- ]american|black or african[- ]american|asian|hispanic|latin[oax]|hispanic or latino|native american|american indian|pacific islander|native hawaiian|mixed(?: race)?|two or more(?: races)?|multiracial)"),
    "veteran": (r"(?:protected )?veteran(?: status| question| one)?", r"(?:(?P<no>not|never|no)\b.{0,20}?(?:veteran|served|military|army)\b.*|(?P<yes>a )?(?:protected )?veteran)"),
    "disability": (r"disability(?: status| question| one)?", r"(?:(?P<no>(?:do not|don'?t) have|no|not) .{0,14}?disab(?:ility|ilities|led)|(?P<yes>(?:do )?have) a disability|disabled)"),
    "pronouns": (r"pronouns", r"(?P<v>he ?/ ?him(?: ?/ ?his)?|she ?/ ?her(?: ?/ ?hers)?|they ?/ ?them(?: ?/ ?theirs)?)"),
}  # fmt: skip
_ITS_WORD = {"man": "Male", "guy": "Male", "boy": "Male", "woman": "Female", "girl": "Female", "caucasian": "White", "mixed": "Two or more races", "mixed race": "Two or more races", "multiracial": "Two or more races", "two or more": "Two or more races"}
_RATHER_NOT = re.compile(r"\b(?:rather not|prefer not|(?:do not|don'?t) (?:wish|want|care) to|decline|no answer|not (?:to )?(?:say|answer|disclose))\b", re.I)
_SAYS_IT = r"^\W*(?:(?:yes|no|well|so|and|just|please|oh|um)[\s,]+)*(?:i'?m|i am|i|i identify as|my (?:{n})(?: is|'s| are)|(?:for |the )?(?:the |my )?(?:{n})(?:[\s,]+(?:it'?s|is|i'?m|i am|say|put|answer|choose|select|pick|use|would be|are|one))*|it'?s|say|put|choose|select|pick|use)?[\s,:]*(?:have )?(?:an? )?{v}(?:\s+(?:person|for (?:the |my )?(?:{n})(?: question| one)?|please|thanks))*\W*$"


def about_self(text: str, open_: dict[str, list[str]]) -> dict[str, str]:
    """ "Male", "I'm not a veteran", "I'd rather not say my race", "decline all of those": by the question it is about."""
    kinds = {q: k for q in open_ if (k := kind_of(q)) in _ASKED_OF_ALL}
    text = text.replace("\u2019", "'")
    if not kinds or len(text.split()) > 14:
        return {}
    if _RATHER_NOT.search(text) and not re.search(r"\b(?:relocat|sponsor|work|travel|start|submit)", text, re.I):
        named = {q for q, k in kinds.items() if re.search(rf"\b(?:{_ASKED_OF_ALL[k][0]})\b", text, re.I)}
        if named or re.search(r"\b(?:all|any|every|each|both|those|these|them|rest)\b", text, re.I) or len(kinds) == len(open_) == 1:
            return dict.fromkeys(named or kinds, DECLINED)
        return {}
    for q, k in kinds.items():
        if list(kinds.values()).count(k) > 1:
            continue
        n, v = _ASKED_OF_ALL[k]
        whole = _SAYS_IT.replace("{n}", n).replace("{v}", v)
        if (m := re.match(whole, text, re.I)) is None:
            continue
        got = m.groupdict()
        if got.get("v"):
            said_ = " ".join(got["v"].split())
            value = _ITS_WORD.get(said_.lower(), said_ if k == "pronouns" else said_[0].upper() + said_[1:].lower())
        elif got.get("no"):
            value = "No"
        elif k == "veteran" and re.search("protected", q, re.I) and not re.search("protected", text, re.I):
            continue  # a veteran need not be a protected one: they know which
        else:
            value = "Yes"
        lines = [o for o in open_[q] if bool(_DENIES.search(o)) == (value == "No") and not _RATHER_NOT.search(o)]
        if value in ("Yes", "No") and len(open_[q]) > 1 and value not in open_[q] and len(lines) == 1:
            value = lines[0]
        return {q: value}
    return {}


LATER = (*_ASKED_OF_ALL, "current employer")
_WORKS_AT = re.compile(r"^\W*(?:i(?:'m| am)? (?:currently |now )?(?:work(?:ing)?|employed) (?:at|for)|my (?:current |most recent )?employer(?: is|'s)) (?P<v>[A-Z][\w&.' -]{1,40}?)(?: (?:right )?now| at the moment)?\W*$")


def about_me(text: str, open_: dict[str, list[str]]) -> dict[str, str]:
    """The same, said before a page asks it ("I'm male", on the first of four): {kind: answer}, kept for that page."""
    if any(kind_of(q) in ("first name", "last name", "full name", "preferred first name", "middle name") for q in open_) and len(text.split()) == 1:
        return {}  # "White" may be the name
    names = {k: k for k in _ASKED_OF_ALL if not any(kind_of(q) == k for q in open_)}
    out: dict[str, str] = {}
    for part in _CUT.split(" ".join(text.replace("\u2019", "'").split())):
        got = about_self(part.strip(" ,.;"), {k: [] for k in names})
        if got.get("veteran") == "Yes" and "protected" not in part.lower():
            got = {}
        out |= got
        if (m := _WORKS_AT.match(part.replace("I ", "i ", 1).replace("I'", "i'", 1).replace("My", "my", 1))) and not any(kind_of(q) == "current employer" for q in open_):
            out["current employer"] = m["v"].strip(" .")
    return out


_LOOSE = re.compile(
    r"\W*(?:(?:well|so|um|uh|oh|and|ok|okay)[\s,]+)*(?:i(?:'m|'ve|'d|'ll)?\b(?! (?:need|want|have|would like|'?d like|wanna|gotta|got) (?:to|you)\b)(?! (?:can'?t|cannot|don'?t) (?:hear|see|find)\b)"
    r"|my\b|because\b|yes\b|yeah\b|yep\b|no\b|nope\b|(?:put|write|enter|say|answer|select|choose)\b.+\b(?:for|as|under)\b|for (?:the|my|that)\b)",
    re.I,
)
# 22 December: "the contact is Jo Park and Dana Cole", two people for one name. The model typed both, made up a month to
# start in, and went for the button that sends. A name or a number that is told is an answer; "the music is too loud" is not.
_TELLS = re.compile(r"\W*(?:(?i:well|so|um|uh|oh|and|ok|okay)[\s,]+)*(?i:the|their|his|her|its|it|that|they|he|she)\b(?: [\w'-]+){0,5}?(?:'s| is| are| was| would be| will be)\b(?=.*(?:\d| [A-Z][a-z])).*")
_BARE = re.compile(r"\W*(?:[A-Z][\w'.-]+(?: (?:and |& )?[A-Z][\w'.-]+){1,5}|\$?\d[\w $/.,'-]{0,40}|(?:January|February|March|April|May|June|July|August|September|October|November|December) \d[\w ,]{0,12})\W*")


def loose_answer(text: str) -> bool:
    """Words that answer something, and ask for nothing: "I work at Northwind", "because I like it", "yes"."""
    text = text.replace("\u2019", "'")
    if len(text.split()) > 40 or "?" in text or _command(text):
        return False
    return any(rx.match(text) for rx in (_LOOSE, _TELLS)) or _BARE.fullmatch(text) is not None


def _stems(text: str) -> set[str]:
    return {w[:5] for w in _words(re.sub(r"\beighteen\b", "18", text, flags=re.I)) if len(w) > 1 or w.isdigit()}


_SAYS_LITTLE = {"name", "names", "numbe", "date", "statu", "quest", "field"}


def _asked(words: str, open_: dict[str, list[str]]) -> tuple[str, float]:
    """The one open question that these words name, and how well; "" for none, or two alike."""
    want, kind = _stems(words), "over 18" if re.fullmatch(r"\W*(?:the |my )?age(?: one| question| thing| requirement| box| part)?\W*", words, re.I) else kind_of(words)
    # "The referral name": one word of "Preferred Name" and one of "Who referred you?", and "name" is the one that says little.
    scores = {q: (3 if kind and kind_of(q) == kind else 0) + sum(0.5 if w in _SAYS_LITTLE else 1 for w in want & _stems(q)) for q in open_}
    best = max(scores.values(), default=0)
    hits = [q for q, n in scores.items() if n == best]
    best -= 0.3 * len(want - _stems(hits[0])) if best else 0  # words of the answer do not belong to it
    return (hits[0], best) if best > 0 and len(hits) == 1 and (len(open_) == 1 or max(scores.values()) >= 1) and (best >= 2.5 or best >= len(want) / 4) else ("", 0)


_LOOKS = [  # a value that says by itself what it is
    ("linkedin", re.compile(r"\S*linkedin\.com/\S+", re.I)), ("github", re.compile(r"\S*github\.com/\S+", re.I)), ("email", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")),
    ("website", re.compile(r"(?:https?://)?(?:www\.)?(?!\S*(?:linkedin|github)\.com)[a-z][\w-]*(?:\.[\w-]+)*\.[a-z]{2,}(?:/\S*)?", re.I)),
    ("languages", re.compile(rf"(?:{_TONGUES})(?:(?:,? and |,? |,? & |,? plus )(?:(?:a )?(?:little|bit|some) (?:bit )?(?:of )?)?(?:{_TONGUES}))*", re.I)),
    ("salary", re.compile(r"\$\s?\d[\d,.]*k?(?: ?(?:/|per|an?) ?(?:hour|hr|year|month))?|\d[\d,.]*k? ?(?:dollars|bucks)?(?: ?(?:/|per|an) ?(?:hour|hr)| a year)|\d[\d,.]*k? ?(?:dollars|bucks)|\d{2,3},?000|\d{2,3}k|\d{5,6}", re.I)),
    ("start date", re.compile(r"(?:january|february|march|april|may|june|july|august|september|october|november|december) \d{1,2}(?:st|nd|rd|th)?(?:,? \d{4})?|\d{1,2}/\d{1,2}(?:/\d{2,4})?", re.I)),
]  # fmt: skip


def _by_its_look(part: str, open_: dict[str, list[str]], out: dict[str, str]) -> tuple[str, str] | None:
    """ "samrivers.example.com" is the website; "I do not wish to answer" is a line of only one list."""
    bare = re.sub(r"^\W*(?:(?:it'?s|it is|that'?s|i'?m|i am|put|say|use|write|enter|type|make it|just|like|yes|no|i guess|probably|maybe|around|about|on)[\s,]+)+", "", part, flags=re.I).strip(" .,!?\"")
    bare = re.sub(r"[\s,]*(?:please|i guess|thanks|you know)$", "", bare, flags=re.I)
    lined = [(q, o) for q, names in open_.items() if q not in out for o in names if o.lower() not in ("yes", "no") and (o.lower() == bare.lower() or len(o) > 12 and re.sub(r"^i am ", "", o.lower()) in (whole := re.sub(r"\bi'm\b", "i am", part, flags=re.I).lower()) and (o.lower().startswith("i am ") or o.lower() in whole) and not (_DENIES.search(whole) and not _DENIES.search(o)))]
    if len(lined) == 1:
        return lined[0]
    for kind, rx in _LOOKS:
        m = rx.fullmatch(bare) or (rx.search(bare) if len(bare.split()) <= 9 and (kind != "salary" or re.search(r"\$|dollars|bucks|hour", bare, re.I)) and not (kind == "start date" and re.search(r"\b(?:graduat|born|birth)", bare, re.I)) else None)
        if m and len(qs := [q for q in open_ if (kind_of(q) == kind or kind == "languages" and re.search(r"\blanguages?\b", q, re.I)) and q not in out]) == 1:
            return qs[0], m[0].strip()
    return None


def _fits(value: str, question: str, options: list[str]) -> str:
    value = re.sub(r"^(?:that |to |as )\s*", "", value.strip(" .,!?\"'"), flags=re.I)
    value = re.sub(r"^(?:(?:just|like|hit me with|gimme|give me|let'?s (?:go with|say|do)|call it|(?:i )?guess|(?:i(?:'d| would) )?(?:say|want|go with)(?! to\b)|i(?:'m| was) (?:thinking|looking for|lookin'? for)|maybe|probably|i think|please|use|put|yo)[\s,]+)+|[\s,]+(?:i guess|please|you know|thanks|straight up|and|then|in that box|would be (?:great|good|fine))$", "", value, flags=re.I).strip(" .,!?\"'")
    if options or _YES_NO.match(question):
        if _YES.match(value):
            return "Yes"
        if _NO.match(value):
            return "No"
        if not options:
            return ""  # "40" is no answer to "Can you work 40 hours per week?"
        if options:
            hits = [o for o in options if len(value) > 2 and (value.lower() in o.lower() or o.lower() in value.lower())]
            exact = [o for o in options if o.lower() == value.lower()]
            return exact[0] if exact else hits[0] if len(hits) == 1 else ""
    return value


def _ways(part: str):
    """Every way to split it in what is asked and what is answered, the likeliest first."""
    for i, rx in enumerate(_REPLIES):
        if i != 1:
            if m := rx.match(part):
                asked = m["l"]
                if re.search(r"\b(?:years?|months?)$", m["v"], re.I):
                    asked = f"years {asked}"
                if len(re.findall(r"\b(?:and|my)\b", asked, re.I)) < 2:  # else it runs over an answer before it
                    yield asked, m["v"]
        elif m := rx.match(part):  # "choose I do not wish to answer for gender": the last "for" first
            whole = part[m.start("v") :]
            for cut in reversed(list(re.finditer(r"\s+(?:for|under|in|on|to|as|next to)\s+(?:the |my |that |this )?", whole, re.I))):
                yield whole[cut.end() :], whole[: cut.start()]


def _one(part: str, open_: dict[str, list[str]], needed: list[str], inner: bool) -> tuple[str, str] | None:
    """(the question, the answer) of a part of a sentence. `inner`: beside another answer, where the verb may be left out."""
    part = re.sub(r"^\W*(?:(?:and|then|also|oh|so|well|ok|okay|i guess|i think|maybe|please|um|uh|like|yo|hey|nah(?=,)|alright)[\s,]+)+|[\s,]*\b(?:and|then|also|please|i guess|thanks|thank you|you know)\W*$", "", part.strip(" ,.;"), flags=re.I).strip(" ,.;")
    if not part:
        return None
    if (own := about_self(part, open_)) and len(own) == 1:
        return next(iter(own.items()))
    ways = [(n, v, q) for asked, answer in _ways(part) for q, n in [_asked(asked, open_)] if q and (v := _fits(answer, q, open_[q]))]
    for asked, rx in _STATES_IT if not ways else ():
        if m := rx.match(part):
            if asked.startswith("hours") and any(re.search(rf"\b{m['v']} hours\b", q, re.I) for q in _yes_nos(open_)):
                continue  # "I can work 40 hours per week" is the yes to "Can you work 40 hours per week?"
            q, n = _asked(asked, open_)
            if q and (v := _fits(m["v"], q, open_[q])):
                ways.append((n, v, q))
    if not ways and inner and (m := re.match(r"^(?P<v>\S.{0,60}?)\s+(?:for|as)\s+(?:the |my |that )?(?P<l>.{2,60})$", part, re.I)):
        q, n = _asked(m["l"], open_)
        if q and (v := _fits(m["v"], q, open_[q])):
            ways.append((n, v, q))
    if not ways and inner and (m := re.match(r"^(?:my|the)\s+(?P<l>.{2,60}?)\s+to\s+(?P<v>.+)$", part, re.I)):
        q, n = _asked(m["l"], open_)
        if q and (v := _fits(m["v"], q, open_[q])):
            ways.append((n, v, q))
    if not ways and (m := re.match(r"^for\s+(?:the |my |that )?(?P<w>.+?)(?:\s+(?:would be|is|sounds|works)\s+(?:great|good|fine|perfect|ideal|best))?$", part, re.I)):
        words = m["w"].split()
        for k in range(1, min(len(words), 9)):  # "for the preferred location, Indianapolis"
            q, n = _asked(" ".join(words[:k]).strip(","), open_)
            if q and not _stems(words[k]) & _stems(q) and (v := _fits(" ".join(words[k:]), q, open_[q])) and plausible(q, v):
                ways.append((n + (0.5 if words[k - 1].endswith(",") else 0), v, q))
    ways = [w for w in ways if plausible(w[2], w[1])]
    if ways:
        _, v, q = max(ways, key=lambda w: w[0])
        return q, v
    if found := _by_its_look(part, open_, {}):
        return found
    ask = _yes_nos(open_)
    if ask and (_YES.match(part) or _NO.match(part) or _ABOUT_ME.search(part)):
        rest = re.sub(r"^(?:yes|yeah|yep|yup|sure|no|nope|nah)\b[\s,]*|\b(?:please|sir|thanks|thank you)\b|,?\s*so (?:yes|no)$", "", part, flags=re.I).strip(" ,.")
        rest = re.sub(r"\b(?:(?:do not|don'?t|wouldn'?t|would not|really|actually|kind of) )*(?:want|like|wish|care|love|prefer) to\b|\brather not\b", "", rest, flags=re.I)
        if _stems(rest):
            q = _asked(rest, ask)[0]
        else:
            q = needed[0] if len(needed) == 1 and needed[0] in ask else next(iter(ask)) if len(ask) == 1 else ""
        counts = set(re.findall(r"\d+", q))
        if q and counts and (heard := set(re.findall(r"\d+", part))) and not heard & counts:
            q = ""  # "I'm available for 20 hours" is no yes to "Can you work 40 hours per week?"
        if q and (_stems(rest) & _stems(q) or not _stems(rest) and (_YES.match(part) or _NO.match(part) or re.fullmatch(r"i (?:am|do|can|have|will|would)(?: not|n't)?", part, re.I))):
            if kind_of(q) == "veteran" and "protected" in q.lower() and re.search(r"\bveteran", part, re.I) and "protected" not in part.lower() and not _DENIES.search(part):
                return None  # a veteran need not be a protected one: they know which
            denied = _NO.match(part) or not _YES.match(part) and (_DENIES.search(part) or re.search(r"\b(?:under|below|younger|less than|not yet)\b", part, re.I))
            return q, "No" if denied else "Yes"
    only = needed[0] if len(needed) == 1 else next(iter(open_)) if len(open_) == 1 else ""
    bare = re.sub(r"^(?:(?:it'?s|it is|that'?s|put|say|use|write|enter|type|make it|just)\s+)+", "", part, flags=re.I)
    if only and _VALUE.match(bare) and (v := _fits(bare, only, open_[only])) and plausible(only, v):
        return only, v
    # "40." with one question that wants a number, "Northwind" with one that wants a name
    v = _fits(bare, "", [])
    fit = [q for q in open_ if not open_[q] and not _YES_NO.match(q) and not _WANTS_WORDS.search(q) and not _SECRET.search(q) and plausible(q, v)]
    if len(fit) == 1 and re.match(r"\W*(?:[A-Z]|\$?\d)", v) and len(v.split()) <= 4 and (kind_of(fit[0]) or re.search(_TYPED, fit[0], re.I)) and not _command(v) and not re.match(r"(?:i|my|the|for|yes|no|not|nah|yeah|never)\b", v, re.I):
        return fit[0], v
    # "I like building robots": a sentence of their own, for the one question that wants one
    essays = [q for q in open_ if not open_[q] and _WANTS_WORDS.search(q)]
    if len(essays) == 1 and len(part.split()) >= 5 and re.search(r"\b(?:because|want|wanna|like|love|enjoy\w*|interest\w*|passion\w*|learn\w*|excit\w*|always|dream|help|build\w*|gain|grow\w*)\b", part, re.I) and re.match(r"(?:i|i'm|i've|i'd|because|to|it'?s because)\b", part, re.I) and not _command(part) and not any(kind_of(q) and _stems(part) & _stems(q) for q in open_):
        return essays[0], part
    return None


_TYPED = r"\b(?:phone|years?|hours?|how (?:many|much)|number of|percentage|names?|company|employer|location|languages?|city|title|manager|date)\b"
_DATED = re.compile(r"\d|\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)|as soon|asap|immediately|right away|now|next|summer|fall|spring|winter|tomorrow", re.I)


def plausible(question: str, value: str) -> bool:
    """Whether that can be an answer to it at all: "Northwind" is no start date, "2 years" no place."""
    low, kind = value.lower().strip(), kind_of(question)
    if not low or low in ("like", "um", "uh", "great", "fine", "good", "that", "it", "this", "so", "well", "ok", "okay"):
        return False
    if kind in _ASKED_OF_ALL and kind not in ("veteran", "disability") and not about_self(value, {question: []}):
        return bool(_RATHER_NOT.search(value)) or re.search(r"\b(?:yes|no|other|another|self|identif|trans|queer|agender|fluid|middle eastern|arab|indigenous|latin|indian|alaska)", low) is not None
    if _YES_NO.match(question) or _WANTS_WORDS.search(question):
        return True
    for unit in ("year", "hour", "month", "week"):
        if re.search(rf"\d\W*{unit}s?\b", low) and not re.search(rf"\b{unit}|\bexperience\b|\bduration\b|\blong\b" + (r"|\b(?:salary|pay|rate|wage|compensation)" if unit in ("year", "hour") else ""), question, re.I):
            return False  # "3 years" is no number of hours
    looks = next((k for k, rx in _LOOKS if k in ("linkedin", "github", "email", "website") and rx.fullmatch(value)), "")
    if kind in ("linkedin", "github", "website", "email"):
        return looks == kind or kind != "email" and " " not in value and not looks and ("." in value or "/" in value)
    if looks:
        return False
    if kind in ("start date", "graduation date", "date of birth") or re.search(r"\b(?:date|when)\b", question, re.I):
        return bool(_DATED.search(value)) and len(value.split()) <= 8
    if kind == "phone" or re.search(r"\b(?:phone|telephone|mobile|fax)\b", question, re.I):
        return len(re.findall(r"\d", value)) >= 7
    if kind == "salary" and re.search(r"\bhour", question, re.I) and re.fullmatch(r"\$?\d{4,}", low):
        return False  # "1234" for an hourly pay
    if len(re.findall(r"\d", value)) > 9 and kind in ("salary", "gpa", "zip code"):
        return False
    if kind in ("salary", "gpa", "zip code") or re.search(r"\b(?:years?|hours?|how (?:many|much)|number of|percentage)\b", question, re.I):
        return bool(re.search(r"\d|\b(?:none|zero|one|two|three|four|five|six|seven|eight|nine|ten|twenty|thirty|forty|negotiable|open|flexible)\b", low)) and len(value.split()) <= 8
    if _TWO_PEOPLE.fullmatch(value.strip()) and re.search(r"name\b|\bwho\b", question, re.I) and not re.search(r"\b(?:company|employer|school|university|college|organi[sz]ation|firm)\b", question, re.I):
        return False  # two people, and one name asked for
    if kind in ("first name", "last name", "full name", "preferred first name", "middle name", "school", "major", "city", "state", "country", "degree") or re.search(r"\b(?:names?|company|employer|location|languages?|city|title|manager)\b", question, re.I):
        return not re.search(r"\d", value) and len(value.split()) <= 8 and not re.match(r"(?:i|i'm|put|yes|no)\b", low)
    return True


_TWO_PEOPLE = re.compile(r"[A-Z][\w'-]+(?: [A-Z][\w'-]+){0,2} (?:and|&) [A-Z][\w'-]+(?: [A-Z][\w'-]+){0,2}")
_WANTS_WORDS = re.compile(r"\b(?:why|tell us|describe|explain|what (?:interests|makes|excites|motivates|attracts)|how would you|cover letter|about yourself|in your own words)\b", re.I)


def _command(text: str) -> bool:
    return re.match(r"\W*(?:i (?:want|need|would like|'?d like) (?:you|to (?:go|open|see|watch|search|find|stop|look))|(?:can|could) you|open|go|search|play|stop|click|scroll|close|make|create|find|show|turn|volume|pause|send|look|read|check|delete|move|copy|add|remind|what|who|how|when|where|why|is|are|do|does|submit|sign|log|text|call(?! me\b)|next|back|mute|skip|minimize|full ?screen)\b", text, re.I) is not None


def _yes_nos(open_: dict[str, list[str]]) -> dict[str, list[str]]:
    return {q: o for q, o in open_.items() if _YES_NO.match(q) and (not o or sum(bool(_YES.match(x) or _NO.match(x)) for x in o) >= 2)}


_CUT = re.compile(r",?\s+(?:and|then|also|plus)(?:\s+(?:then|also))?\s+|[,;]\s+|[.!]\s+", re.I)


def _all(text: str, open_: dict[str, list[str]], needed: list[str], inner: bool = False, depth: int = 0) -> dict[str, str]:
    """Cut in two only where each side answers a question of its own: "I like robots and I grew up around machines" is
    one answer. Of all ways to cut it, the one with the most answers and the fewest words left over."""
    whole = _one(text, open_, needed, inner)
    best = {whole[0]: whole[1]} if whole else {}
    clear: dict[str, str] = {}
    for m in list(_CUT.finditer(text))[-6:] if depth < 4 else []:
        left, right = text[: m.start()], text[m.end() :]
        if re.search(r"(?:^|[,;.]|\band)\W*(?:yes|yeah|yep|sure|no|nope|nah)\W*$", left, re.I) and re.match(r"(?:i|it|that|i'm|i'd)\b", right, re.I):
            continue  # "Nah, I'm not a veteran" is one answer
        if _command(right) or _command(left):
            continue  # "No, stop"
        if re.search(r"\b[A-Z][a-z]+$", left) and re.match(r"[A-Z][a-z]+\b", right) and m[0].strip().lower() == "and" and not re.search(r"\d", right) and any(re.search(r"\blanguages?|names?|skills?\b", q, re.I) for q in open_):
            continue  # "English and Spanish", but "Sammy and Unit 4" are two
        b = _one(right, open_, needed, True)
        if b is None:
            if len(left.split()) <= 12 and (a := _one(left, open_, needed, True)):
                clear = clear or {a[0]: a[1]}
            continue
        said_for = re.search(r"[\s,]*(?:\b(?:and|then|also)\s+)*\bfor\s+(?:the |my |that )?([\w' ]{3,40})\W*$", left, re.I)
        if said_for and _asked(said_for[1], open_)[0] == b[0]:
            left = left[: said_for.start()]  # "English, and then for the salary | $28"
        rest = _all(left, {q: o for q, o in open_.items() if q != b[0]}, [q for q in needed if q != b[0]], True, depth + 1)
        if rest:
            both = {**rest, b[0]: b[1]}
            if (len(both), -_left_over(text, both)) > (len(best), -_left_over(text, best)):
                best = both
        elif len(right.split()) <= 12 and not _WANTS_WORDS.search(b[0]):
            clear = {b[0]: b[1]}
    return best or clear  # `clear`: "Jo Park, and yes"


def _left_over(text: str, found: dict[str, str]) -> int:
    known = _stems(" ".join([*found, *found.values()]))
    strays = sum(len(_stems(v) & _stems(other)) for q, v in found.items() for other in found if other != q)  # "20 and my languages spoken"
    return sum(w[:5] not in known for w in _words(text)) + 3 * strays


_ONES = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())}
_TENS = {w: 20 + 10 * i for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())}
_DIGIT = "|".join(list(_ONES)[:10]) + "|oh"
_UNIT, _BIG = "|".join(list(_ONES)[1:10]), "|".join(list(_ONES)[10:])
_TEN = rf"(?:{'|'.join(_TENS)})(?:[ -](?:{_UNIT}))?"


def _number(words: str) -> int:
    return sum(_TENS.get(w, 0) + _ONES.get(w, 0) for w in re.split(r"[ -]", words.lower()))


def in_digits(text: str) -> str:
    """ "twenty four bucks" -> "24 bucks", "three point seven" -> "3.7", a phone number that was said digit by digit.
    "That one" and "one of them" stay."""

    def digits(words: str) -> str:
        return "".join("0" if w == "oh" else str(_ONES[w]) for w in re.findall(r"[a-z]+", words.lower()))

    text = re.sub(r"\b(last|first) four\b", r"\1 4", text, flags=re.I)
    text = re.sub(rf"\b(?:{_DIGIT})(?:[ ,-]+(?:{_DIGIT})){{3,}}\b", lambda m: digits(m[0]), text, flags=re.I)
    text = re.sub(rf"\b({_TEN}|{_BIG}|{_UNIT}|zero) point ((?:{_DIGIT})(?: (?:{_DIGIT}))*)\b", lambda m: f"{_number(m[1])}.{digits(m[2])}", text, flags=re.I)
    text = re.sub(rf"\b({_TEN}|{_BIG}|{_UNIT}) (hundred|thousand|grand)\b(?! and\b)", lambda m: str(_number(m[1]) * (100 if m[2].lower() == "hundred" else 1000)), text, flags=re.I)
    text = re.sub(rf"(?<!hundred and )\b(?:{_TEN}|{_BIG})\b", lambda m: str(_number(m[0])), text, flags=re.I)
    return re.sub(rf"\b(?:{_UNIT})(?= (?:years?|months?|weeks?|hours?|bucks|dollars)\b)", lambda m: str(_ONES[m[0].lower()]), text, flags=re.I)


_SECRET = re.compile(r"\b(?:ssn|social security|passport|bank|routing|account number|card number|cvv|licen[sc]e number|driver'?s licen[sc]e|password|passcode|pin|tax id|national id)\b", re.I)


def is_secret(question: str) -> bool:
    """A field for a number that is not to be said aloud or kept in a file."""
    return _SECRET.search(question) is not None and not _YES_NO.match(question)


def amount(question: str, value: str) -> str:
    """ "24 bucks an hour" is typed as "24" where the question says "hourly", else as "$24 per hour"."""
    m = re.fullmatch(r"(?:about |around |like |at least )?\$?\s?(\d[\d,.]*k?)(?: ?(?:bucks|dollars))?(?: ?(?:/|per|an?) ?(hour|hr|year|month))?", value.strip(), re.I)
    if kind_of(question) != "salary" or not m or value.strip().startswith("$"):
        return value
    each = {"hr": "hour"}.get((m[2] or "").lower(), (m[2] or "").lower())
    asked = "hour" if re.search(r"\bhour", question, re.I) else "year" if re.search(r"\b(?:annual|year)", question, re.I) else ""
    return m[1] if not each or each == asked else f"${m[1]} per {each}"


def _may_fill(question: str, value: str, text: str) -> bool:
    """A number that is private goes in only when the user names it, and only whole: 22 December, "555 010 7777"
    was typed under "Last 4 digits of SSN", because that was the only field left."""
    if not _SECRET.search(question) or _YES_NO.match(question):
        return True
    n, last = len(re.findall(r"\d", value)), re.search(r"\blast (\d|four)\b", question, re.I)
    named = _SECRET.search(text) is not None or last is not None and re.search(r"\blast (?:4|four)\b", text, re.I) is not None
    return named and (n == (4 if last[1].lower() == "four" else int(last[1])) if last else n != 0)


_THAT_ONE = re.compile(r"^\W*(?:(?:ok|okay|so|and|well)[\s,]+)*(?:for|in|on|to|under)?\s*(?:that|this|it|the (?P<n>first|second|third|last))(?: (?:one|question|box|field|blank|part))?[\s,:]+(?:(?:just|you can|please|i'd|i'll|i would)\s+)*(?:say|put|write|type|enter|use|answer|it'?s|is|go with)\b\s*:?\s*(?P<v>.+)$", re.I)


def _by_law(out: dict[str, str], text: str, open_: dict[str, list[str]]) -> dict[str, str]:
    """ "I'm authorized to work in the US" says nothing about Canada, and "I need sponsorship" is a No to "authorized to
    work without sponsorship?"."""
    kept, bare = {}, re.fullmatch(r"\W*(?:yes|yeah|yep|yup|no|nope|nah)(?: please| thanks)?\W*", text, re.I)
    asked = {clean_label(q).lower(): q for q in open_}
    facts = said(text)
    for k, v in out.items():
        q = asked.get(k, k)
        if bare or v not in ("Yes", "No") or not _LAW.search(q):
            kept[k] = v
        elif m := _ELSEWHERE.search(q):
            if re.sub(r"^(?:in|for|within) (?:the )?", "", m[0].lower()) in text.lower():
                kept[k] = v
        elif _WITHOUT.search(q):
            if needs := facts.get("sponsorship"):
                kept[k] = of_the_law(q, {"authorized": "Yes", "sponsorship": needs}) or v
            elif re.search(r"\bsponsor|\bvisa", text, re.I) or re.match(r"\W*(?:for|yes|no|put|say|select|answer)\b", text, re.I) and "authorized" not in facts:
                kept[k] = v
        else:
            kept[k] = v
    if needs := facts.get("sponsorship"):
        for k, q in asked.items():
            if k not in kept and _WITHOUT.search(q) and _LAW.search(q) and (v := of_the_law(q, {"authorized": "Yes", "sponsorship": needs})):
                kept[k] = v
    return kept


def replies(text: str, open_: dict[str, list[str]], needed: list[str] = ()) -> dict[str, str]:
    """What the user says for questions that a form left open ({question: what it offers}):
    "put 25 an hour for the salary", "yes to relocating", "I'm over 18", or "$25" when one question is left."""
    text = " ".join(text.replace("\u2019", "'").replace("\u201c", '"').replace("\u201d", '"').split()).strip()
    text = in_digits(text)
    text = re.sub(r"(?:(?<=^)|(?<=,)|(?<=\s))\s*\b(?:um|uh|uhm|er|like|you know)(?=,),", "", text, flags=re.I).strip(" ,")
    if open_ and (m := _THAT_ONE.match(text)):
        place, names = (m["n"] or "").lower(), list(open_)
        q = names[{"first": 0, "second": 1, "third": 2, "last": -1}[place]] if place and (place != "third" or len(names) > 2) and len(names) > 1 else needed[0] if len(needed) == 1 else names[0] if len(names) == 1 else ""
        if q and (v := _fits(m["v"], q, open_[q])) and plausible(q, v) and _may_fill(q, v, text):
            return {clean_label(q).lower(): amount(q, v)}
    if len(own := about_self(text, open_)) > 1:
        return {clean_label(q).lower(): v for q, v in own.items()}
    if not open_ or len(text) > 700 or _command(text):
        return {}
    return _by_law({clean_label(q).lower(): amount(q, v) for q, v in _all(text, open_, list(needed)).items() if _may_fill(q, v, text)}, text, open_)


def which_one(text: str, open_: dict[str, list[str]], needed: list[str] = ()) -> list[str]:
    """ "Yes", with two questions open that it may answer: those, to ask which."""
    if not re.fullmatch(r"\W*(?:yes|yeah|yep|yup|sure|no|nope|nah|i am|i do|i don'?t|i can|i'm not)\W*(?:please|sir|thanks)?\W*", text, re.I) or len(needed) == 1:
        return []
    ask = list(_yes_nos(open_))
    return ask if len(ask) > 1 else []


def that_one(text: str, answer: str, open_: dict[str, list[str]]) -> dict[str, str]:
    """After "which one?": "the relocation one", "both"."""
    ask = _yes_nos(open_) if answer in ("Yes", "No") else {q: o for q, o in open_.items() if plausible(q, answer) and not _YES_NO.match(q) and not _SECRET.search(q)}
    if not ask:
        return {}
    if re.search(r"\b(?:both|all|each|every)\b", text, re.I):
        return {clean_label(q).lower(): answer for q in ask}
    place = re.search(r"\b(first|second|third|last)\b", text, re.I)
    q = _asked(text, ask)[0] or (list(ask)[{"first": 0, "second": 1, "third": 2, "last": -1}[place[1].lower()]] if place and (place[1].lower() != "third" or len(ask) > 2) else "")
    return {clean_label(q).lower(): answer} if q and len(text) < 100 else {}


def unclear(text: str, open_: dict[str, list[str]]) -> list[str]:
    """A few words that are an answer, and not said what to ("20."): the questions that it may be for."""
    if len(text.split()) > 6 or _command(text) or not asks_model(text, open_) or re.match(r"\W*(?:thank\w*|thx|nice|good|great|perfect|cool|awesome|never ?mind|wait|hold on|hey|hi|hello|wow|lol|ok|okay|done|fine|sorry|oops|cancel)\b", text, re.I):
        return []
    answer = _fits(text, "", [])
    named = re.search(r"(?<=\s)[A-Z][\w&.'-]+|^\W*[\w&'-]+\W*$", text) or len(text.split()) == 2 and not re.search(r"\b(?:it|that|this|up|in|down|out|me|left|on|off|back|next)\b", text, re.I)
    if not named and not re.search(r"\d", text) and not about_self(text, open_):
        return []  # "speed it up", "which ones are left": no name of anybody
    return [q for q in open_ if not _YES_NO.match(q) and not _WANTS_WORDS.search(q) and not _SECRET.search(q) and plausible(q, answer)]


def yes_or_no(text: str) -> str:
    return "No" if _NO.match(text.strip()) or _DENIES.search(text.replace("\u2019", "'")) else "Yes"


REPLY_PROMPT = """A form on the user's screen still has these open questions:
{questions}

The user says: "{text}"

Which of them does the user answer with this, and what is the answer? One line for each: <number> | <answer>. Copy the answer from the user's own words; for a question with Yes or No, write Yes or No. If they answer none of them, or want something else done, write only: none"""


def asks_model(text: str, open_: dict[str, list[str]]) -> bool:
    """Words that may answer an open question in a way that the rules do not read."""
    return bool(open_) and len(text) < 400 and not _command(text) and (bool(_stems(text) & set().union(*(_stems(q) for q in open_))) or len(text.split()) <= 4 or re.match(r"\W*(?:yes|yeah|no|nope|for|put|say|write|answer|i|i'm|i'd|my|it'?s|tell them)\b", text, re.I) is not None or re.match(r"\W*[Tt]he [\w' ]{2,30} (?:is|are) [A-Z\d$]", text) is not None)


def still_open(text: str, open_: dict[str, list[str]], found: dict[str, str]) -> dict[str, list[str]]:
    """The questions to ask the model about: none when the rules read all of it."""
    if found and not _CUT.search(text.strip(" .!?")) or not found and (said(text) or not asks_model(text, open_)):
        return {}
    return {q: o for q, o in open_.items() if clean_label(q).lower() not in found}


def named_by(said_: str, open_: dict[str, list[str]], text: str = "") -> list[str]:
    """The questions that the model took it for, when what it wrote was not in the user's words: to ask, not to guess."""
    if _VALUE.match(text):  # "20", and no question that it fits
        return [q for q in open_ if not open_[q] and not _YES_NO.match(q) and not _SECRET.search(q) and not _WANTS_WORDS.search(q)][:5]
    names = list(open_)
    hits = [names[int(n) - 1] for n, v in re.findall(r"^\W*(\d{1,2})\s*\|\s*(.+?)\s*$", said_, re.M) if 0 < int(n) <= len(names) and v.lower() not in ("none", "n/a", "unknown")]
    hits = list(dict.fromkeys(q for q in hits if not _SECRET.search(q)))
    return hits if len(hits) <= 2 else []  # it took it for everything: for nothing, then


_PEOPLE = re.compile(r"\b(?:names?|manager|supervisor|contact|refer\w*)\b", re.I)
_PHONES = re.compile(r"\b(?:phone|telephone|mobile|cell|fax)\b", re.I)


def _as_well(question: str, value: str, text: str, open_: dict[str, list[str]]) -> bool:
    """A person or a phone number that another open question wants as well, and the user's words do not say which:
    "put Jo Park for the name", with the manager's and the referral's name open. Then ask."""
    for rx in (_PHONES, _PEOPLE):
        alike = [q for q in open_ if not open_[q] and rx.search(q) and not _YES_NO.match(q) and not _WANTS_WORDS.search(q) and plausible(q, value)]
        if question in alike and len(alike) > 1:
            rest = _stems(text) - _stems(value)
            score = {q: len(rest & _stems(q)) for q in alike}
            return any(n >= score[question] for q, n in score.items() if q != question)
    return False


def from_model(said_: str, text: str, open_: dict[str, list[str]], found: dict[str, str] | None = None) -> dict[str, str]:
    """The model's lines, kept only when the answer is in the user's words."""
    out, names, heard = {}, list(open_), set(re.findall(r"[a-z0-9]+", f"{text} {in_digits(text)}".lower()))
    for m in re.finditer(r"^\W*(\d{1,2})\s*\|\s*(.+?)\s*$", said_, re.M):
        n, value = int(m[1]) - 1, m[2].strip(" \"'")
        if not 0 <= n < len(names) or value.lower() in ("none", "n/a", "unknown", ""):
            continue
        q = names[n]
        v = _fits(in_digits(value), q, open_[q])
        if not _may_fill(q, v, text):
            continue
        if found and v not in ("Yes", "No") and (_stems(v) & set().union(*(_stems(o) for o in found)) or not _stems(q) & _stems(text) and not _by_its_look(v, {q: open_[q]}, {}) and len([o for o in names if plausible(o, v) and not _YES_NO.match(o)]) != 1):
            continue  # beside an answer that is clear, only what names its question
        if any(v.lower() in f.lower() or f.lower() in v.lower() for f in (found or {}).values() if f not in ("Yes", "No")):
            continue  # that was the answer to another one
        if len(v.split()) > 6 and not _WANTS_WORDS.search(q):
            continue  # a sentence for "Languages spoken"
        if kind_of(q) in ("salary", "phone", "gpa", "zip code") and not re.search(r"\d", v):
            continue
        looks = next((k for k, rx in _LOOKS if k in ("linkedin", "github", "email", "website") and rx.fullmatch(v)), "")
        if looks and kind_of(q) != looks or not plausible(q, v) or _as_well(q, v, text, open_):
            continue
        if v in ("Yes", "No") and any(f in ("Yes", "No") for f in (found or {}).values()) and len(re.findall(r"\b(?:yes|yeah|yep|no|nope|nah|not)\b", text, re.I)) < 2:
            continue  # that yes was for another one
        if v in ("Yes", "No") and not (_YES.search(text) or _NO.search(text) or re.search(r"\b(?:yes|yeah|yep|no|nope|nah|not|i am|i'm|i can|i do|i have|i will|i'd|i would|i don'?t|can'?t|won'?t)\b", text, re.I)):
            continue
        if (_YES.fullmatch(v) or _NO.fullmatch(v)) and not _YES_NO.match(q) or not looks and any(rx.search(v) for k, rx in _LOOKS if k in ("linkedin", "email", "website") and kind_of(q) != k and not _WANTS_WORDS.search(q)):
            continue
        spoken = set(re.findall(r"[a-z0-9]+", v.lower())) <= heard
        if v == "Yes" and _DENIES.search(text) and not _YES.search(text) and not re.search(r"\b(?:yes|yeah|yep)\b", text, re.I) and len(out) + len(found or {}) == 0:
            v = "No"  # "I am unable to work 40 hours, so please select no"
        if v and (spoken and v not in ("Yes", "No") or v in ("Yes", "No") and _YES_NO.match(q) and (_stems(text) & _stems(q) or len(_yes_nos(open_)) == 1 and (_YES.search(text) or _NO.search(text)))):
            out[clean_label(q).lower()] = amount(q, v)
    used = [v for v in out.values() if v not in ("Yes", "No")]
    out = _by_law(out, text, open_)
    return {k: v for k, v in out.items() if used.count(v) < 2}  # one answer under two questions: not sure of either
