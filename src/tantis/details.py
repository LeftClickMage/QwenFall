"""The user's own details for forms (name, address, school ...): a text file
that they write, and what they say ("my GPA is 3.7"). Nothing is ever made up:
22 December, on a made-up Workday page, the small model typed "John" and "Doe".

The file is my-details.txt in the data folder (~/.tantis), one "First name: Sam"
a line. Only code reads it; no model and no log gets it.
"""

from __future__ import annotations

import os
import re
import time
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .in_order import as_listed, by_name, by_number, in_order, nothing, one_answer, one_choice, one_each, takes_yes

FILE = "my-details.txt"
TEMPLATE = """# Your details, for "fill out this form" and "apply to this job".
# Write your answer after the colon. Empty lines are left alone, and Tantis asks.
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
_SITE = r"(?:(?:your|a|an|the|personal|online|professional|own) )*(?:web ?site|web ?page|portfolio|(?<=personal )site|blog|git ?hub)(?: (?:profile|page|site|website))?"
_AT_A_JOB = r"\W+(?:legally|lawfully|here|for (?:any|us|our|the|this)|(?:in|within|at|on) (?!(?:an?|the (?:evenings?|nights?|mornings?|weekends?|office|field|summer|fall|autumn|spring|winter|heat|cold|rain|afternoons?|holidays?)|shifts?|teams?|groups?|person|early|weekends?|holidays?|call|site|confined|high|hot|cold)\b)).*"
KINDS: list[tuple[str, str]] = [
    ("preferred first name", r"prefer(?:red)? (?:first )?name|chosen (?:first )?name|nick ?name|goes by|(?:what )?name (?:do )?you (?:go|prefer to go|would like to go) by|what (?:should|may|can|do) we call you|what (?:name )?would you like (?:us )?to (?:call you|be called)|what do you like to be called"),
    ("middle name", r"middle (?:name|initial)"),
    ("first name", r"(?:legal )?(?:first|given) name(?:s|\(s\))?|forename"),
    ("last name", r"(?:legal )?(?:last|family) name(?:s|\(s\))?|surname"),
    ("full name", r"(?:your |full |legal )*name|signature|full legal name"),
    ("email", r"(?:(?:confirm|retype|re-?type|re-?enter|verify|repeat) (?:your )?|your |personal )?e-?mail(?: address)?"),
    ("phone type", r"(?:phone|device) (?:device )?type|type of phone"),
    ("phone country", r"country (?:phone )?code|phone country.*"),
    ("phone extension", r"(?:phone )?ext(?:ension)?"),
    ("phone", r"(?:mobile|cell|home|contact|your|primary)? ?(?:phone|telephone|cell|mobile)(?: ?number| ?no)?|(?:primary|contact|daytime) (?:contact )?number"),
    ("address 2", r"(?:street )?address(?: line)? ?(?:2|two)|apartment.*|apt.*|suite.*|unit"),
    ("address", r"(?:street |home |mailing |current )?address(?: line)?(?: ?(?:1|one))?|street"),
    ("city", r"(?:city|town)(?: ?/ ?town)?|(?:current )?location(?: ?\(city\))?|(?:what )?city (?:do )?you (?:live|are based) in"
        r"|(?:(?:what|which) (?:is|are) )?(?:your )?(?:current|present|home|residential)(?:ly)?(?: located| residing)? (?:city|(?<!home )town)(?: of residence)?|(?:city|town) of (?:current )?residence|(?:the )?city (?:where|in which) you (?:currently )?(?:live|reside|are located|are based)(?: in)?"
        r"|(?:in )?(?:what|which) (?:city|town) (?:are you|do you)(?: currently| presently| now)? (?:located|based|living|residing|live|reside)(?: in| from)?"),
    ("county", r"county"),
    ("state", r"state(?: ?/ ?(?:province|region|territory)| or province)?|province|region"),
    ("zip code", r"(?:home |current )?(?:zip|postal|post)(?: ?/ ?postal)? ?code|zip|postal"),
    ("country", r"country(?: ?/ ?(?:region|territory))?(?: of residence)?"),
    ("school", r"(?:name of )?(?:your |current )?(?:school|university|college)(?:(?: or | ?/ ?)(?:school|university|college))?(?: ?name)?|school ?/ ?university|institution|(?:what|which) (?:school|university|college)(?: or (?:university|college))? (?:do|are) you (?:currently )?(?:attend|go to|enrolled (?:in|at)|attending|study at).*"),
    ("degree", r"degree(?: type| level)?|level of (?:education|degree)|(?:highest )?(?:level of )?education(?: level)?"),
    ("major", r"(?:your )?(?:major|field of study|area of study|course of study|discipline|concentration)"),
    ("gpa", r"(?:cumulative |overall |current )?(?:gpa|grade point average)(?: ?\(.*\)| (?:out of|on a) .*)?|overall result(?: ?\(gpa\))?"),
    ("graduation date", r"(?:expected |anticipated )?(?:graduation|completion)(?: ?(?:date|year|month))?(?: ?\(.*\))?|(?:to|end date) ?\((?:actual or )?expected\)|when (?:do|will|are|did) you (?:(?:expect(?:ed|ing)?|plan(?:ning)?|hope|hoping|going|anticipate) (?:to |on )?)?(?:graduat\w*|(?:finish|complet|earn|receiv)\w* (?:your |the )?(?:degree|studies|school|college|program)).*|expected graduation"),
    ("linkedin", r"linked ?in(?: (?:profile|url|profile url|page))?"),
    ("github", r"git ?hub(?: (?:profile|url|page|link))*"),
    ("website", r"(?:personal |your )?(?:web ?site|portfolio)(?: ?url| link)?|url"
        rf"|(?!.*\bpassword\b)(?:(?:please )?(?:share|provide|add|include|enter) )?(?:(?:a |the |your )?(?:links?|urls?) (?:to|of|for) )?{_SITE}(?: ?(?:/|,|\bor\b|\band\b|&) ?(?:or )?{_SITE})*(?: \(?(?:urls?|links?)\)?)?"),
    ("how heard", r"how did you (?:hear|find out|learn) (?:about|of).*|(?:job |referral )?source"),
    ("authorized", rf"(?:are you )?(?:legally |currently )*(?:authori[sz]ed|eligible|allowed|permitted) to (?:legally |lawfully )?(?:work|be employed)(?:{_AT_A_JOB})?|(?:are you )?(?:currently )*(?:legally |lawfully )able to work(?:{_AT_A_JOB})?|(?:are you )?able to (?:legally |lawfully )?work (?:in|within) (?:the )?(?:u\.? ?s\b|united|usa|america|country|this country).*|(?:do you )?have the (?:legal )?right to work.*|(?:legal )?right to work.*|work authori[sz]ation(?: status)?"
        r"|can you (?:legally|lawfully) work (?:in|within) (?:the )?(?:u\.? ?s\b|united|usa|america|country|this country).*|(?:do you )?have (?:the )?(?:u\.? ?s\.? |united states |american )?work(?:ing)? rights(?: in the (?:u\.? ?s\b|united|usa).*)?"),
    ("sponsorship", r"(?:do|will|would)?.*\b(?:need|require)s?\b.*\bsponsor(?:ship)?\b.*|need sponsorship|(?:(?:are you )?(?:requesting|seeking) )?(?:an? )?(?:(?:work|immigration|visa) )*sponsorship(?: (?:needed|required|necessary))?|is (?:(?:work|immigration|visa) )*sponsorship ?\W*(?:(?:needed|required|necessary)\b.*)?"
        r"|(?:do|will|would) you (?:now |currently )?(?:need|require) (?:a |an )?(?:(?:work|employment|u\.? ?s\.?) )*visa(?: to (?:work|be employed)(?: (?:in|within) (?:the )?(?:u\.? ?s\b|united|usa|america|country|this country).*)?)?|(?:work )?visa (?:needed|required)"),
    ("previously worked", r"(?:have|were) you (?:ever |previously |formerly )*(?:been )?(?:employed|worked) (?:by|at|with|for) (?:us|our|this|the company)\b.*|(?:have you )?(?:previously|ever|formerly) (?:been employed|worked|work).*|(?:are|were) you (?:a |an )?(?:(?:former|previous|current|past|ever)(?:,? ?(?:or|/|and) ?|,? ))*(?:an )?employee.*|(?:former|previous) employee.*"),
    ("over 18", r"(?:are you )?(?:at least |over )?(?:18|eighteen)(?: years)?.*"),
    ("start date", r"(?:earliest |available |desired |possible |preferred )*start date(?!.*\b(?:current|previous|last|former|recent|past|school|degree|education|program)\b).*|when (?:can|could|would) you (?:be able to |like to )?(?:start|begin).*|when (?:are|will) you (?:be )?(?:available|able|free|ready)(?: to (?:start|begin|join|work).*)?|date available|availability date"),
    ("salary", r"(?:what (?:are|is) your )?(?:desired |expected |target )*(?:hourly |annual |base )*(?:salary|pay|compensation|wage)(?: (?:rate|expectations?|requirements?|range))*(?: ?\(.*\))?|(?:desired |expected )?hourly (?:pay|rate|wage).*"),
    ("current employer", r"(?:who is )?your (?:current or previous|current|most recent) employer|(?:current|most recent) or previous employer|(?:name of )?(?:your )?(?:(?:current|most recent|present|latest|last)(?: (?:or|/|and) (?:most recent|previous|last|former|current))? )?(?:company|employer)(?: name)?"),
    ("gender", r"gender(?: identity)?|sex"),
    ("pronouns", r"(?:your )?(?:preferred |personal |gender )*pronouns?(?: ?\(.*\))?"),
    ("ethnicity", r"race.*|(?:please )?(?:identify|select|indicate|choose) (?:your |the )?(?:race|ethnicity).*|ethnicity.*|hispanic or latino.*|are you hispanic.*"),
    ("veteran", r"(?:protected )?veteran(?: status)?.*|are you a (?:protected )?veteran.*"),
    ("disability", r"disability(?: status)?.*|do you have a disability.*"),
    ("date of birth", r"(?:date of birth|birth ?(?:day|date)|dob)"),
]  # fmt: skip
_KINDS = [(kind, re.compile(rf"\W*(?:what(?:'s| is| are) )?(?:your |the |my )?(?:{rx})\W*", re.I)) for kind, rx in KINDS]
# A model never puts these into a page on its own word: they come from the user.
PERSONAL = {k for k, _ in KINDS} - {"website", "country", "state", "city", "how heard", "degree", "source", "full name"}


STATES = dict(
    x.split(":") for x in (
        "al:alabama ak:alaska az:arizona ar:arkansas ca:california co:colorado ct:connecticut de:delaware fl:florida ga:georgia hi:hawaii id:idaho il:illinois in:indiana ia:iowa ks:kansas ky:kentucky la:louisiana me:maine md:maryland"
        " ma:massachusetts mi:michigan mn:minnesota ms:mississippi mo:missouri mt:montana ne:nebraska nv:nevada nh:new_hampshire nj:new_jersey nm:new_mexico ny:new_york nc:north_carolina nd:north_dakota oh:ohio ok:oklahoma or:oregon"
        " pa:pennsylvania ri:rhode_island sc:south_carolina sd:south_dakota tn:tennessee tx:texas ut:utah vt:vermont va:virginia wa:washington wv:west_virginia wi:wisconsin wy:wyoming dc:district_of_columbia"
    ).split()
)  # fmt: skip


def clean_label(label: str) -> str:
    label = re.sub(r"\s*(?:[*\u2731\uff0a]|\(required\)|\brequired\b|\(optional\)|\boptional\b|\bselect one\b|\bplease select\b|\bchoose(?: one)?\b)\s*", " ", label, flags=re.I)
    return " ".join(label.split()).strip(" :.-")


def kind_of(label: str) -> str:
    """ "Legal First Name*" -> first name; "" for a question of its own."""
    label = clean_label(label)
    kind = next((kind for kind, rx in _KINDS if rx.fullmatch(label)), "")
    return "" if kind and re.search(r"\b(?:high|secondary|middle) school\b", label, re.I) else kind  # "When did you graduate from High School?" is not the graduation


def _words(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in _SMALL]


_OTHERS = set("rising leadership avoid similar current previous former different younger competitor competitors".split())
_TELLING = set("older younger over under graduate undergraduate competitor competitors former current previous previously past different applied worked served employed educational scheduling physical newsletter newsletters updates marketing".split())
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
            plain = clean_label(key).lower()
            if kind_of(key) and _bare(plain):
                out.setdefault(plain, value)  # a whole question is also itself: "Should you require sponsorship, which type?: No"
            out.setdefault(plain if plain in OWN_LINES or plain.startswith(RESUME) else HISPANIC if _HISPANIC.search(plain) else kind_of(key) or plain, value)
    return out


RESUME = "resume"
HISPANIC, _HISPANIC = "are you hispanic or latino", re.compile(r"^(?:(?!.*\b(?:race|ethnicity)\b)|\W*(?:are|do) you\b(?!.*\brace\b)|\W*(?:is your |select your )?ethnicity\b(?=\W*(?:is )?hispanic or latin[oax]\W*$)|\W*is your ethnicity\b).*\b(?:hispanic|latin[oax])\b", re.I)  # a question beside the one for the race
OWN_LINES = ("location",)  # "Lakewood, NJ, USA | Lakewood, New Jersey, United States", for a box that searches places


def ways(value: str) -> list[str]:
    """ "LinkedIn | Other": one answer said in several ways, the best first."""
    return [w for v in value.split(" | ") if (w := v.strip())]


_SOFTWARE = re.compile(r"\b(?:software|data|ai|ml|artificial intelligence|machine learning|cloud|cyber\w*|security|back-?end|front-?end|full-?stack|it|web|computer|programm\w+|devops|automation)\b", re.I)


def resume_for(job: str, details: dict[str, str], asked: str = "") -> str:
    """The resume for this job, by the lines of the file: "Resume: ...", and "Resume for film, video: ...". `asked`: the
    user's request, where they may name one ("with my film resume"). A job that is as much about software gets the plain
    one, except for games, which are software."""
    topics = {k: [w.strip() for w in k.removeprefix(RESUME).strip().removeprefix("for ").split(",") if w.strip()] for k in details if k.startswith(RESUME + " for ")}

    def hits(words: list[str], text: str) -> int:
        return sum(re.search(rf"\b{re.escape(w)}(?:s|r|rs|ing|graphy|grapher|graphic)?\b", text, re.I) is not None for w in words)

    for key, words in topics.items():
        if (m := re.search(r"\b(?:my |the )?([\w ]{3,30}?) (?:resume|r\u00e9sum\u00e9|cv)\b", asked, re.I)) and hits(words, m[1]):
            return details[key]
    software = len(_SOFTWARE.findall(job))
    best = max(((hits(words, job), key) for key, words in topics.items()), default=(0, ""))
    if best[0] and (best[0] > software or best[0] == software and any(w.startswith("game") for w in topics[best[1]])):
        return details[best[1]]
    return details.get(RESUME, "")


SENDS = "send the application when everything is filled in"
OFFICES = "tick every office in"  # states: "New York, New Jersey, Indiana" (brain/choices.offices_in)


def may_send(details: dict[str, str]) -> bool:
    return details.get(SENDS, "").strip().lower().startswith("y")


_KEPT = "# Answers that you gave while Tantis filled in applications:"


def keep(data_dir: str, answers: dict[str, str], offered: dict[str, list[str]] | None = None) -> list[str]:
    """Writes answers into the file, for the next application: {the words of the form: answer}. A line that is there gets
    the new answer; the rest of the file stays as it is. No password and no secret number goes in. Returns what it wrote.
    24 December: "When did you graduate from High School?: 2025" took the place of "Graduation date: May 2029". A whole
    question gets a line of its own, and one of the choices `offered` is another way to say what the file said before."""
    file = make_file(data_dir)
    if file is None or not answers:
        return []
    try:
        lines = file.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return []
    done = []
    for label, value in answers.items():
        name, value = " ".join(clean_label(label).split()), " ".join(value.split())
        if not name or not value or is_secret(name):
            continue
        key, at = kind_of(name) or name.lower(), None
        for i, line in enumerate(lines):
            if not line.strip().startswith("#") and (cut := line.find("?:") + 1 or line.find(":")) > 0:
                has = clean_label(line[:cut]).lower()
                if name.lower() == has or key == kind_of(has) and has not in OWN_LINES and not _bare(name):
                    at = i
                    break
        if at is None:
            if _KEPT not in lines:
                lines += ["", _KEPT]
            # A colon in the question would end it: "Shift: day or night?"
            lines.append(f"{name}: {value}" if ":" not in name else f"{name.replace(':', ' -')}: {value}")
        else:
            cut = lines[at].find("?:") + 1 or lines[at].find(":")
            old, among = ways(lines[at][cut + 1 :]), [o.lower() for o in (offered or {}).get(label, [])]
            others = [w for w in old if w.lower() != value.lower()] if " | " in lines[at] else []
            all_ = [value, *others]  # the new answer first, the other ways stay
            if old and value.lower() in among and not any(w.lower() in among for w in old) and [w.lower() for w in among] != ["yes", "no"]:
                all_ = [*old, value]  # "Spring 2029", picked from a list: May 2029 stays the date
            lines[at] = f"{lines[at][:cut]}: {' | '.join(all_)}"
        done.append(name)
    try:
        new = file.with_suffix(".new")
        new.write_text("\n".join(lines) + "\n", encoding="utf-8")
        new.chmod(0o600)
        new.replace(file.resolve())
    except OSError:
        return []
    return done


APPLIED = "applications.txt"


def note_application(data_dir: str, job: str, company: str, url: str) -> None:
    """One line for each application that was sent: the user's list, and the truth for "have you applied here before?"."""
    file, line = Path(data_dir) / APPLIED, " | ".join([time.strftime("%Y-%m-%d %H:%M"), *(" ".join(x.replace("|", "/").split()) or "-" for x in (job, company, url.split("?")[0]))])
    try:
        new = not file.exists()
        with file.open("a", encoding="utf-8") as f:
            f.write(("# Applications that Tantis has sent: when | job | company | page\n" if new else "") + line + "\n")
        file.chmod(0o600)
    except OSError:
        return


def plain_name(company: str) -> str:
    return re.sub(r"[^a-z0-9]", "", re.sub(r"\b(?:inc|llc|ltd|corp|co|company)\b", "", company.lower()))


def applied_to(data_dir: str) -> set[str]:
    try:
        rows = (Path(data_dir) / APPLIED).read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return set()
    return {n for r in rows if not r.startswith("#") and len(cells := r.split(" | ")) >= 3 and (n := plain_name(cells[2]))}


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
    return _healed(found)


def _healed(found: dict[str, str]) -> dict[str, str]:
    """A line for a resume that names no file at all counts as not there. 28 December: "Apply with simplify" had been
    written down as their resume, over the name of the file. The plain one is then the file that stands beside their
    others and is named like them, when there is just one such file."""
    for key in [k for k in found if k == RESUME or k.startswith(RESUME + " for ")]:
        value = found[key]
        if "/" in value or value.startswith("~") or re.search(r"\.(?:pdf|docx?|rtf|txt|pages|odt)\b", value, re.I):
            continue
        del found[key]
        if key == RESUME and (usual := _beside_the_others(found)):
            found[key] = usual
    return found


def _beside_the_others(found: dict[str, str]) -> str:
    try:
        others = [Path(v).expanduser() for k, v in found.items() if k.startswith(RESUME + " for ")]
        others = [p for p in others if p.is_file()]
        if len(others) < 2 or len({p.parent for p in others}) > 1:
            return ""
        names = [p.name for p in others]
        begin, end = os.path.commonprefix(names), os.path.commonprefix([n[::-1] for n in names])[::-1]
        if len(begin) < 4 or len(end) <= len(others[0].suffix):
            return ""
        same = [p for p in others[0].parent.iterdir() if p.is_file() and p.name.startswith(begin) and p.name.endswith(end) and p.name not in names and not re.search(r"cover|transcript", p.name, re.I)]
        return str(same[0]) if len(same) == 1 else ""
    except OSError:
        return ""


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
_ABROAD = re.compile(_ELSEWHERE.pattern.replace(r"\b(?:in|for|within) (?:the )?", "(?:the )?", 1), re.I)
_WITHOUT = re.compile(r"\b(?:without|not (?:need|require|be in need of)|no need for|won'?t (?:need|require)|don'?t (?:need|require)|do not (?:need|require))\b.{0,60}\b(?:sponsor\w*|visa)\b", re.I)
_MAY_WORK = re.compile(r"\b(?:authori[sz]\w*|eligib\w*|able|allowed|permitted|legal(?:ly)?|right|can you|entitled)\b.*\bwork\b|\bwork authori[sz]ation\b|\bunrestricted\b", re.I)
_LAW = re.compile(r"\b(?:sponsor\w*|visa|authori[sz]\w*|eligib\w*|right to work|work permit|able to work|permitted to work|allowed to work)\b", re.I)


def of_the_law(label: str, details: dict[str, str]) -> str | None:
    """The answer to a question about work permits and sponsorship, worked out from the two that the user gave: may they work,
    do they need a sponsor. "" when these two do not settle it, None when it asks for neither or is asked the usual way.
    22 December: "authorized to work in Canada?" got the Yes for the user's own country, and "I will not require
    sponsorship" got No."""
    text = re.sub(r"\b(?:in|for|to|from) which\b", "where", " ".join(label.replace("\u2019", "'").split()), flags=re.I)
    if not _LAW.search(text):
        return None
    text = re.sub(r"\bany (?:type|kind|form|sort) of\b", "any", text, flags=re.I)  # "any type of visa sponsorship" does not ask which (iCapital)
    if details.get("sponsorship", "").lower().startswith("n"):
        text = re.sub(r"\? *if (?:yes|so)\b.*$", "?", text, flags=re.I)  # "... sponsorship? If yes, please explain."
    may, needs = (details.get(k, "").strip().lower()[:3] for k in ("authorized", "sponsorship"))
    home = details.get("country", "").strip().lower()
    if m := _ELSEWHERE.search(text):
        there = re.sub(r"^(?:in|for|within) (?:the )?", "", m[0].lower())
        if there != home or re.search(_US, text, re.I):
            return ""
    if re.search(r"\bor\b[^?]*\b(?:need|require|sponsor)", text, re.I) and re.search(r"\b(?:authori[sz]|eligib|allowed|permitted|able)", text.lower().split(" or ")[0]):
        return ""  # "authorized, or will you need sponsorship?": yes to which?
    if needs == "no" and re.search(r"\b(?:if|should) you (?:will |do |would |ever )?(?:need|require)\b[^?]*\bsponsor", text, re.I) and re.search(r"\b(?:which|what|type|kind|specify|list|note)\b", text, re.I):
        return "N/A"  # "If you will need sponsorship, which type?"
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
    if re.search(r"\bunrestricted\b|\b(?:for|with) any (?:u\.? ?s\.? )?employer\b", text, re.I):
        return "Yes" if may == "yes" and needs == "no" else ""
    return None


_ASKS_MORE = re.compile(r"\b(?:similar|different|another|other|industry|agency|compet\w+|clients?|appl(?:y|ied)|interview\w*|related|relative|family|contract\w*|consult\w*|vendor|temp|referred|friends?)\b", re.I)


def _bare(question: str) -> str:
    """A whole question without the hints in brackets; "" for a short label, where they matter: "Address (line 2)"."""
    said = " ".join(re.findall(r"[a-z0-9']+", re.sub(r"\([^)]*\)", " ", question.lower())))
    return said if said.count(" ") >= 5 else ""


# Questions of applications that every company words its own way: (what it asks for, how it is said, what makes it
# another question). 24 December: "Do you hold U.S. citizenship?" was not known to be "Are you a U.S. citizen?".
_HERE = r"(?:\b(?:this|the|our) (?:company|firm|organi[sz]ation|employer)\b|\bhere\b|\b(?:for|to|with|by|at) us\b|\bour (?:team|staff)\b)"
_TOPICS = [
    (name, re.compile(rx, re.I), re.compile(no, re.I))
    for name, rx, no in (
        ("citizen", r"\bu\.? ?s\.? citizenship\b|\bcitizen of the (?:u\.? ?s|united states)|^citizenship status: u\.?s\.? citizen$|\b(?:u\.? ?s\.?a?\.?|united states|american)\b.{0,20}\bcitizen(?:ship)?\b|\bcitizen(?:ship)? (?:of|in) the (?:u\.? ?s|united states)", r"\b(?:visa|or|and|which|what|type|status|if|permanent|national|dual|country|naturali[sz]\w*|birth|born|when)\b"),
        ("onsite", r"\b(?:can|able|ability|capacity|willing\w*|comfortable|will)\b.*\b(?:in-office|report to the office|from (?:the|our) office)\b|\b(?:can|able|ability|willing\w*|comfortable|meet|commit|agree|available|availability)\b.*\b(?:on-?site|in[- ]person|in (?:the|our) office|physical presence|location requirements?)\b", r"\b(?:\d+ (?:consecutive )?weeks|number|duration|months)\b|\b(?:how many|which|what|when|relocat\w*|travel|if|remote\w*|weekends?|or)\b|(?-i:\b(?:in|at|near) (?:the )?(?!Person)[A-Z][a-z]+)"),
        ("relatives", rf"\bknow (?:anyone|anybody|someone)\b.*\b(?:work\w*|employed)\b.*{_HERE}|\b(?:relatives?|family(?: members?)?|associates|acquaintances)\b.*\bour (?:payroll|workforce)\b|(?=.*{_HERE}).*\b(?:relatives?|family|friends?|related|spouse)\b.*\b(?:work\w*|employ\w*)\b|(?=.*{_HERE}).*\brelated to (?:anyone|any|someone)\b|\b(?:relatives?|family|friends?|related|familial|ties|relationships?|connections?)\b.*\b(?:current employees?|(?:our|existing|current) (?:staff|employees|personnel))\b", r"\b(?:has been|have been)\b|^\W*who\b|\b(?:which|what|names?|if|government|official|refer\w*|competitors?|clients?|vendors?|former|formerly|past|previously)\b"),
        ("applied here", rf"\bapplied to work (?:at|for|with) (?:this|our) company\b|\bcandidate for a (?:position|role|job) (?:at|with|in) (?:this|our) company\b|\bever applied for employment\b.*{_HERE}|\b(?:previous|prior|past) applications? with us\b|\b(?:previous|prior|past) applications?\b.*{_HERE}|\bbeen an applicant\b.*\b(?:our|this) (?:company|firm|organi[sz]ation)\b|^(?:prior|previous|past|former) (?:job )?appl(?:ication|icant)s?(?: (?:history|status|(?:to|with) (?:this|the|our) \w+))?\W*$|\b(?:appl(?:y|ied)|submitted (?:an? |your )?application)\b.*{_HERE}", r"\b(?:when|which|what|if|interview\w*|(?<!to )work\w*|employ\w*|why|how)\b"),
        ("armed forces", r"\bposition within the (?:u\.?s\.?|united states) armed forces\b|\bmilitary service background\b|\b(?:prior|previous|past|any) military service\b|^military service(?:\W+yes ?/ ?no)?$|\b(?:served?|serving|member|been)\b.*\b(?:armed forces|military)\b", r"\b(?:spouse|if|which|what|(?<!any )branch|employed|contractor|currently|discharg\w*|status|protected|reserves?|guard|or)\b"),
        ("discharged", r"\bdischarge\b.*\bnot an? honorable\b|\bdischarge\b.*\b(?:was|were) not honorabl\w+|\bother than (?:an )?honorable discharge\b|\bother than honorabl\w+\b|\bdishonorabl\w+ discharged?\b", r"\b(?:if yes|explain|which|when)\b"),
        ("texts", r"\b(?:text (?:messages?|notifications|alerts)|sms(?: alerts| updates)?)\b.*\b(?:during|throughout|concerning|related to|about|regarding) (?:the|your|my) (?:hiring process|recruitment process|application|candidacy)\b|\b(?:consent|agree) to receive (?:automated )?(?:sms|text)\b.*\b(?:candidacy|recruitment progress|application)\b|\b(?:consent|opt[- ]in)\b.*\b(?:text (?:messages?|communications?)|sms)\b.*\b(?:my|your|this|job) application\b|^(?:yes, )?(?:please )?(?:send me|i (?:would like|want|agree) to (?:get|receive)|consent to receiv\w+|would you like to receive|authori[sz]e) (?:text (?:messages?|alerts|updates)|sms)\b.*\b(?:my|your|this) (?:candidacy|application|role)\b|\b(?:(?:may|can|could) we|is it (?:ok(?:ay)?|all ?right|fine) (?:if we|for us)|(?:ok(?:ay)?|comfortable) with us)\b.*\b(?:text(?:s|ing)?|text messages?|sms)\b|^i (?:agree|consent) to (?:receiv\w+|get) (?:text messages?|texts|sms)\b.*\bappl|^(?:text message|sms) (?:updates|notifications|messages) (?:for|about|on) (?:my|your|this) application\b", r"\b(?:future|openings|jobs|opportunities|newsletters?|job updates|alerts|offers|news|market\w*|promot\w*|third)\b"),
        ("years", r"\b(?:years?|yrs)\b.*\b(?:experience|(?:position|role|field))\b|\bexperience\b.*\b(?:years|yrs)\b", r"\b(?:leadership|management|senior|with|using|current|different|managing|manag\w*|leading|supervis\w*|age|old|school|college|grad\w*|when|which year|other|if|least|minimum|more than|over|have at|programming|coding|design\w*|sales|customer|teaching|driving)\b|\b(?:in|of) (?!(?:an? |the |this |your |any )?(?:(?:similar|related|relevant|comparable|specific|prior|previous|professional|total|same|work\w*|job|role|position|field|industry|applied) ?)+)\w+(?! years?\b)(?<!experience)(?<!years)\W*$|(?-i:\w [A-Z][\w+#]+)"),
        ("proof", r"\b(?:valid )?(?:proof|documents?|documentation|papers)\b.*\bto work in the (?:u\.? ?s|united states)|\b(?:proof|documents?|documentation|evidence)\b.*\b(?:authori[sz]ation|eligib\w+|right|authori[sz]ed)\b.*\bwork\b|\b(?:proof|documents?|documentation|evidence)\b.*\bwork (?:authori[sz]ation|eligibility)\b", r"\b(?:minors?|under|which|what|if|type)\b"),
        ("working papers", r"\bunder (?:the )?(?:age )?(?:of )?(?:18|eighteen)\b.*\b(?:papers|permits?|authori[sz]ation)\b|\b(?:papers|permits?)\b.*\bunder (?:the )?(?:age )?(?:of )?(?:18|eighteen)\b|\b(?:under (?:18|the age of 18|eighteen)|minor)\b.*\bwork(?:ing)? (?:papers|permits?)\b|\bwork(?:ing)? (?:papers|permits?)\b.*\b(?:under (?:18|the age of 18|eighteen)|minor)\b", r"$^"),
        ("rising", r"\b(?:rising|entering)\b.*\bjunior\b.*\bsenior\b|\b(?:rising|entering)\b.*\bsenior\b.*\bjunior\b", r"\b(?:sophomore|freshman|which|high school|graduate|when|what)\b"),
        ("previously worked", rf"\b(?:are you|do you)\b.*\b(?:current(?:ly)?)\b.*\b(?:employed|employee|work|contractor)\b.*{_HERE}|\b(?:have you|were you|are you|do you|did you)\b.*\b(?:work(?:ed)?|been employed|employed|provided services|engaged)\b.*{_HERE}.*\b(?:capacity|employee|intern|contractor|consultant|before|past|time)\b|\b(?:employed|engaged)\b.*{_HERE}.*\b(?:past|before|previously)\b|\b(?:held a position|been a staff member) (?:within|with|at|in) (?:this|our) \w+|^are you a returning employee$|\bheld any (?:prior|previous) (?:positions?|jobs?|roles?) (?:within|with|at|in) (?:this|our) \w+|^are you a (?:former|previous) employee$|\bprior tenure\b.*{_HERE}|\b(?:previously|ever|formerly|before)\b.*\b(?:held an? (?:position|job|role) (?:within|with|at|in) (?:this|our) \w+|(?:been )?on our payroll)\b|\b(?:prior|previous(?:ly)?|former(?:ly)?|past)\b.*\b(?:employ\w*|work\w*)\b.*{_HERE}|\b(?:have you|did you)\b.*\b(?:participated|taken part|took part|interned|completed)\b.*\bintern\w*\b.*{_HERE}", r"\b(?:compet\w*|clients?|appl(?:y|ied|ication\w*)|relatives?|family|friends?|names?|which|what|when|how many years|if|tencent|affiliated? with|government|why|vendors?|refer\w*|similar|dates?|remote\w*|supervisor\w*)\b"),
        ("discharge type", r"\bdischarge\w*\b.*\b(?:status|type)\b|\btype of (?:military )?discharge\b", r"\b(?:date|water|hospital|patient\w*)\b"),
        ("shift", r"\b(?:schedule|hours)\b.*\bday ?/ ?night\b|^availability \(?day ?(?:/|,|or|and) ?night\)?|\btime ?slots?\b.*\bday\b.*\bnight\b|\b(?:shifts?)\b.*\b(?:availab\w*|prefer\w*|work)\b|\b(?:availab\w*|prefer\w*|which|what)\b.*\bshifts?\b", r"\b(?:avoid|not|never|unable|cannot|can't|assigned|current\w*|previous\w*|if|differential|weekend|how many)\b"),
        ("start date", r"^available (?:to start (?:on|from)|start(?:ing)? date)$|^availability to start$|\b(?:commencement|availability|earliest (?:possible )?start(?:ing)?) date\b|^available (?:to start )?from$|^earliest availability$|\b(?:earliest|soonest|when|what date|which date|date|how soon)\b.*\b(?:(?:start|begin|commence|join)(?: (?:work(?:ing)?|this|the|your|a|our|us|on|in|if|date)\b.*)?$|(?:start|begin|join|available|availability)\b(?!.*\b(?:until|through|end)\b))", r"\b(?:full-time|full time|permanent|offered|sponsor\w*|visa|immigration|authori[sz]\w*)\b|\b(?:class(?:es)?|semester|school|graduat\w*|college|degree|previous|last|former|current|employed|end|interview\w*|hear|learn|application|expir\w*|birth|experience|hours|days|did)\b"),
        ("authorized", r"\b(?:authori[sz]ed|authori[sz]ation|eligib\w+|right|permitted|allowed)\b.*\bwork\b|\bwork (?:authori[sz]ation|eligibility)\b", r"\b(?:minors?|papers|permits?|proof|documents?|documentation|evidence|sponsor\w*|(?<!in )(?<!for )(?<!to )which|what|type|status|visa|if|expir\w*|permanent\w*|or|other|any employer|weekends?|nights?|remote\w*|from home|overtime|shifts?|hours|state|clearance|citizen\w*|verif\w*|e-verify)\b|(?-i:\b(?:in|at|for|within) (?:the )?(?!U\.? ?S|United States|America)[A-Z])"),
        ("over 18", r"\blegal (?:working )?age\b|\b(?:18|eighteen)\b.*\b(?:years?|age|older|over|above)\b|\b(?:age|over|above|least|older than)\b.*\b(?:18|eighteen)\b", r"\b(?:assist|siblings|under|younger|below|less|if|or not|papers|permits?|months?|hours|days|weeks|(?:19|2\d|1[0-7])|parent\w*|guardian|experience|school|drive\w*|license)\b"),
        ("how heard", r"\bsource through which you (?:learned|heard)\b|\bwhere did you first (?:encounter|come across)\b|^source of (?:referral|application)(?: or advertisement)?$|\bhow you were (?:first )?(?:made aware|referred|informed)\b|^source of discovery$|\bhow (?:did|have) you (?:first |initially |originally )?(?:hear|heard|learn\w*|find|found|become|became|discover\w*|come across|came across)\b|\bhow you (?:first )?(?:heard|learned|found|became aware|discovered)\b|\bwhere did you (?:first )?(?:hear|find|learn|see)\b|^(?:source of (?:this |your |the |job )*(?:application|referral|lead)|(?:application|recruitment|job) source)$", r"\b(?:if|who|name|else|result\w*|interview|problem|solution|way|programming|cod\w+|skills?|passion|interest\w*)\b"),
        ("salary", r"\b(?:desired?|expect\w*|anticipated?|target|preferred|requested|seeking|looking for|requirements?)\b.*\b(?:pay|salary|compensation|wages?|hourly rate|rate of pay)\b|\b(?:pay|salary|compensation|wages?|hourly rate)\b.*\b(?:expect\w*|requirements?|desired?|seeking|looking for)\b", r"\b(?:current|currently|previous|last|accept\w*|comfortable|ok|okay|is|agree|meet|if|benefits?|sign\w*|bonus\w*|why|negotiable|flexible|within|aligned?|history|frequency|equity|stock|overtime|aware|understand)\b(?!.{0,3}your)"),
        ("gender", r"\b(?:gender|sex)\b", r"\b(?:transgender|pronouns?|birth|orientation|same|non-?conforming|discriminat\w*|equal\w*|policy|if|interview\w*|different|reassign\w*|describe|stud\w*|race|regardless|without)\b"),
        ("ethnicity", r"\b(?:races?|racial)\b|\bethnicit(?:y|ies)\b.*\b(?:identify|describes?)\b|\b(?:identify|describes?)\b.*\bethnicit(?:y|ies)\b", r"\b(?:hispanic|latin[oax]|discriminat\w*|equal\w*|if|policy|horse|car|run|two or more|gender|regardless|without|other|second)\b"),
        ("veteran", r"\bveteran\b", r"\b(?:disabilit\w+|spouse|if|disabled|type|categor\w*|which|discharge\w*|when|preference|family|dependent|benefits?|campaign|describe|recently)\b"),
        ("disability", r"\bdisabilit(?:y|ies)\b|\bdisability status\b|\bphysical or mental impairments?\b", r"\b(?:or a|accommodat\w*|if|type|which|describe|explain|how|child|veterans?|benefits?|insurance|file|paid|leave|experience|work with|learning|nature|discriminat\w*|regardless|without|affect\w*|prevent\w*|limit\w*)\b"),
        ("graduation date", r"\b(?:expected|anticipated) graduation (?:timeline|time)\b|\b(?:year|when)\b.*\bfinish\w* your (?:university |college )?studies\b|\bdate of (?:completion|graduation)\b.*\b(?:program|degree|studies)\b|\b(?:expected|anticipated) graduation (?:term|semester|date)\b|\b(?:graduation|completion|conferral|conferred)\b.*\b(?:dates?|year|month)\b|\b(?:date|year|month|when)\b.*\b(?:graduat\w+|conferr\w+|(?:complet\w+|earn|finish|receive)\b.*\b(?:degree|studies))\b|\bdegree completion\b", r"\b(?:master'?s?|ph\.?d|mba|doctora\w+)\b|\b(?:start\w*|began|begin|if|projects?|high school|courses?|internships?|training|background|previous|last|after|before|since)\b"),
        ("major", r"^(?:academic|degree) (?:discipline|field|subject)$|^subject of study$|\b(?:primary )?area of (?:academic )?speciali[sz]ation\b|^degree subject$|\byour major (?:during|for|in|at)\b|^(?:what (?:is|was) your |select your |your |please |list your |intended |declared |academic |college |primary |current |degree |university |undergraduate )*major(?: (?:field of study|area of study|field|subject|name|of study))?\W*$|\b(?:field|area|course) of (?:study|concentration)\W*$", r"\b(?:describe|ms|phd|sentences)\b|\b(?:minor|second\w*|other|double|chang\w*|high school|if|previous|why)\b"),
        ("gpa", r"\bgpa\b|\bgrade point average\b", r"\b(?:percentage|percent|high-school)\b|\b(?:major|high school|minimum|least|above|below|gpa scale|(?:what|which) scale|meet|have|if|less|semester|last|require\w*|higher|greater|term|transfer|average gpa|why)\b|(?<!to a )(?<!on a )\b\d"),
        ("school", r"^(?:academic|educational) institution$|^(?:school|university|college|institution) attended$|\b(?:institution|school|place) of (?:enrollment|study)\b|^(?:current |your |the )*(?:school|university|college|institution)(?: name)?(?: (?:currently )?(?:attending|enrolled in))?$|\binstitution\b.*\b(?:currently )?(?:attending|enrolled in|attend)\b|^name of (?:your )?(?:current )?(?:school|college|university|institution)\W*$|\beducational institution\b.*\benrolled\b|\b(?:names?|current|currently|which|what|present|attend\w*)\b(?!.*\b(?:made|proud|built|project)\b).{0,40}\b(?:school|university|college|(?:educational |academic )institution)\b", r"\b(?:sign|agreement|spanish|french)\b|\b(?:pre-college|canada|pursuing)\b|^(?:are you|do you|will you)\b|\b(?:high school|secondary|if|years?|city|location|located|major|degree|address|other|previous\w*|last|gpa|when|starts?|end|graduat\w*|type|prefer\w*|country|state|phone|recommend\w*|teacher|advis\w*|professor|courses?|class|level|grade|activities|clubs?|did you)\b"),
        ("preferred work location", r"\bpreferred (?:work ?site|office)\b|^(?:office|site|work ?site) preferences?$|\boffice locations? (?:you are|are you) applying (?:for|to)\b|^(?:office |work |job )?location preferences?$|\bpreferred place of work\b|\b(?:prefer\w*|desired|which|where|choose|select)\b.*\b(?:(?:office|work(?:ing)?|job) )?(?:locations?|offices?)\b|\bwhere (?:would|do) you (?:like|want|prefer|wish) to (?:work|be based)\b", r"\b(?:sponsor\w*|attend\w*|require\w*|country)\b|\b(?:remote\w*|hybrid|relocat\w*|current\w*|live|living|reside\w*|if|why|based from|hear|days|how many|school|interview|home|travel|other|not|previous\w*|schedul\w*)\b"),
        ("degree", r"\b(?:what|which|type of|level of)\b.*\b(?:degree|level of (?:study|education))\b.*\b(?:pursuing|seeking|working towards?|enrolled|studying|obtaining|earning)\b|^(?:current )?degree (?:being )?(?:pursued|sought)$|\bpursuing a bachelor'?s?,? .*\bdegree\b", r"\b(?:major|date|when|gpa|subject|field|graduat\w+|other|second)\b"),
        ("enrolled", r"\b(?:are you|do you)\b.*\b(?:enrolled|attending|a (?:current |full-time )?student|pursuing)\b.*\b(?:universit\w+|colleges?|school|programs?|degree|institution|student)\b", r"\bf-?1\b|\b(?:cpt|opt|visa|status|competition|plan|planning|after|higher|event|conference|final year|canada|full[- ]time employ\w*|which|what|when|if|high school|online|law|medical)\b"),
        ("school", r"^(?:which|what) (?:university|college|school) (?:do|are|do ?/ ?did) you (?:currently )?attend(?:ing)?\W*$", r"$^"),
        ("degree", r"^(?:what|which) (?:education level|level of education|degree level) are you (?:currently )?(?:pursuing|working towards?|enrolled in|completing|in)\W*$", r"$^"),
        ("preferred first name", r"^do you (?:have|use|go by) an? (?:preferred|chosen|different) (?:first )?name\b.*\b(?:indicate|list|provide|what|enter|share|specify|write|tell us)\b", r"\bpronouns?\b"),
        ("full address", r"^(?:legal|residential) address$|^(?:street )?address,? city,? state,?(?: and| &)? zip(?: ?code)?$|\b(?:full|complete|entire)\b.{0,20}\b(?<!e-mail )(?<!email )address\b", r"\b(?:e-?mail|web|url|supervisor|employer|company|school|previous)\b"),
        ("location", r"\bcity\b.{0,12}\bstate\b.*\b(?:resid\w+|live|living|located|based)\b|\bwhere (?:do|are) you (?:currently |presently )?(?:live|living|reside|located|based)\b|^(?:please select )?(?:your )?current location$|^(?:(?:what (?:is|are)|please (?:enter|provide|list)) )?(?:your )?(?:current |home |present )?(?:city|town)(?:,? (?:and|&) |, ?| ?/ ?)state(?:(?:,? (?:and|&) |, ?| ?/ ?)country)?(?: of residence)?$", r"\b(?:office|job|prefer\w*|relocat\w*|school|work)\b"),
        ("country", r"\bcountry\b.*\b(?:based|resid\w+|located|live|living)\b|\bcurrent(?:ly)? located country\b|\bcountry of residence\b", r"\b(?:citizen\w*|job|office|role|position|authori[sz]\w*|visa|sponsor\w*|if|permanent|previous\w*)\b"),
        ("state", r"^(?:what is )?(?:your )?current state$|\bstate\b.*\b(?:resid\w+|live|living|located)\b", r"\b(?:city|if|whether|job|school|office|previous\w*|please state)\b"),
        ("relocate", r"\brelocat\w+\b", r"\b(?:assistance|support|package|when|why|where|which|cost|own|if)\b"),
        ("full time", r"\b(?:available|able|commit)\b.*\b(?:full[- ]time|40 hours)\b", r"\b(?:permanent|after|graduat\w*|when|(?<!summer )(?<!summer of )20\d\d|on-?site|in[- ]person|6[- ]month|offered|contract|canada)\b"),
        ("government official", r"\b(?:are|were|have) you\b.*\bgovernment official\b", r"\b(?:relative|related|family|spouse)\b"),
        ("official's relative", r"\b(?:relative|related|family)\b.*\bgovernment official\b", r"$^"),
        ("non-compete", r"\bnon-?(?:compete|competition|solicit\w*)\b", r"\b(?:comments|if|describe|explain)\b"),
        ("interviewed here", rf"\binterviewed\b.*{_HERE}", r"\b(?:when|which|if|applied)\b"),
        ("offers", r"\b(?:offers?|deadlines?)\b.*\b(?:deadlines?|aware|outstanding|other (?:firms|companies))\b|\boutstanding offers?\b|\bin process with other companies\b", r"\b(?:if|please (?:share|list)|when|which)\b"),
        ("essential functions", r"\bessential functions\b", r"\b(?:describe|if|which)\b"),
        ("future opportunities", r"\b(?:considered|contact\w*|kept)\b.*\bfuture (?:opportunit\w+|openings|roles|jobs|positions)\b", r"$^"),
        ("current title", r"^(?:what is your )?(?:current|most recent|current or (?:previous|most recent)) (?:job )?(?:title|position|role)$", r"$^"),
        ("say the name", r"\b(?:pronounce|pronunciation)\b.*\bname\b|\bname\b.*\bpronunciation\b", r"$^"),
        ("visa status", r"\b(?:visa|immigration) status\b", r"\b(?:sponsor\w*|employment visa|if|h-?1b)\b"),
        ("referred by", r"\bemployee refer you\b.*\bnames?\b|\b(?:name|who|identify|individual|person)\b.*\b(?:recommended|directed|referred) you\b|^(?:employee )?referral name$|\b(?:name|who)\b.*\brefer(?:red|ring|ral)\b|\brefer(?:red|ral)\b.*\b(?:names?|who)\b", r"\b(?:referred to as|be referred to)\b|\bhow did you\b(?!.*\bname\b)|\bphone\b|\be-?mail\b|\btitle\b"),
    )
]  # fmt: skip
_TURNED = re.compile(r"\b(?:not|never|un(?:able|willing)|without|cannot|can't|won't|don't|aren't|haven't)\b", re.I)


# "Please indicate if you have ...", "I certify that I am 18 or older": the question without its politeness.
_POLITE = [
    (re.compile(r"^(?:please |kindly )?(?:(?:indicate|specify|confirm|provide|select|disclose|enter|share|tell us|let us know|list|note|state|identify|choose|say)(?= (?:if|whether|that|your?|how|the|any|all|an?|i|what|which|when)\b)|(?:please|kindly) (?:indicate|specify|confirm|provide|select|disclose|enter|share|list|note|state|identify|choose))(?: (?:if|whether|that)\b)? ", re.I), ""),
    (re.compile(r"^i (?:hereby )?(?:certify|confirm|attest|declare|affirm|verify) (?:that )?i am\b", re.I), "are you"),
    (re.compile(r"^i am\b", re.I), "are you"),
    (re.compile(r"^you are\b", re.I), "are you"),
]


def _plainly(question: str) -> str:
    said = " ".join(clean_label(question).replace("\u2019", "'").split())
    said = re.sub(r"^(?:to|in accordance with|in order to|for|as part of|under|per|due to|because) [^?,]{4,120}, (?=\w+ \w+ \w+)", "", said, flags=re.I)  # "To comply with federal law, ..."
    said = re.sub(r"^if you are (?:currently )?(?:enrolled|a student|studying)\b[^,?]{0,60}, ", "", said, flags=re.I)
    if (note := re.match(r"([^(]{4,120}?)\W*\((?:optional|not required|voluntary|this information|for |required|data provided)[^)]*\)\W*$", said, re.I)) is not None:
        said = note[1]
    for rx, new in _POLITE:
        said = rx.sub(new, said, count=1)
    return said


def topic_of(question: str) -> str:
    whole = _topic(question)
    head = question.split("?")[0]
    if (last := re.search(r"(?<=[.!] )(?:are|do|have|will|is) you\b[^.?!]{12,}\?\W*$", question, re.I)) and (asks := _topic(last[0])) and asks != whole and asks != "authorized":
        return asks  # "This role is for students of a school. Are you currently enrolled in a school?"
    return whole or (_topic(head) if len(head) > 20 and len(question) - len(head) > 12 else "")  # "... in any capacity? This includes, but is not limited to ..."


def _topic(question: str) -> str:
    said = _plainly(question)
    said = re.sub(r"[.?!,;] *if (?:not|no|none|you (?:do|did|have|were) not)\b.*$", "", said, flags=re.I)  # "... If not, type N/A"
    if len(said) > 260 or _TURNED.search(said):
        return ""
    return next((name for name, rx, no in _TOPICS if rx.search(said) and not no.search(said)), "")


CONSENT_ASKED = "Agree to privacy notices and terms, and confirm that my answers are true"
CONSENT = CONSENT_ASKED.lower()
TERMS_ASKED = "Press I accept for the privacy notice and the terms of use of an application site"
TERMS = TERMS_ASKED.lower()
_CONSENT = re.compile(r"\b(?:privacy|personal (?:data|information)|data protection|terms|notice at collection|true (?:and|,)|accurate|correct and complete|complete and correct|misrepresentations?|e-?verify)\b", re.I)
_SAYS_SO = re.compile(r"\b(?:acknowledg\w*|agree\w*|accept|certify|confirm|attest|consent|understand|read|review)\b", re.I)
_OWN_WORD = re.compile(
    r"\b(?:arbitrat\w*|non-?compete|background check|drug|(?-i:AI)|artificial|text messages?|sms|market\w*|future|newsletters?|credit|waive\w*|relocat\w*|hours|on-?site|remote|sponsor\w*|sanction\w*|export|citizen\w*|official"
    r"|relationships?|relatives?|assessments?|agreement from)\b", re.I)  # fmt: skip


_SKIPS_IT = re.compile(
    r"\W*(?:(?:ok|okay|just|please|you can|no|nah|then|and|uh|um|let'?s)[\s,]+)*(?:(?:skip|ignore|pass on|leave(?= \w))\b(?: (?:it|that|this|them|those|these|both|all(?: of (?:them|it|those))?|(?:that|this|the) (?:one|question|field)|(?:those|these|the) (?:ones|questions|fields)))?"
    r"(?: (?:blank|empty|out|open|alone))?|(?:pass|next question))(?:[\s,]+(?:please|for now|then|(?:and )?(?:go on|continue|keep going|move on|submit(?: it)?|send it)))*\W*", re.I)  # fmt: skip


def skips_question(text: str) -> bool:
    """ "Skip it", "leave that one blank and go on", said to the question of a form; not "skip the ad"."""
    return _SKIPS_IT.fullmatch(text.replace("\u2019", "'")) is not None


def asks_consent(label: str, options: list[str]) -> bool:
    """ "I have read the privacy notice", "I certify that the above is true": the same in every application, so it is asked
    once. What signs away more, or says something about the user, is a question of its own."""
    text = " ".join(label.split())
    if _OWN_WORD.search(text) or len(options) > 3 or re.match(r"\W*(?:if|why|how|what|when)\b", text, re.I):
        return False
    return _CONSENT.search(text) is not None and _SAYS_SO.search(text + " " + " ".join(options)) is not None


def asks_to_work_there(label: str) -> bool:
    return _LAW.search(label) is not None and re.search(rf"\b{_US}", label, re.I) is None


_TERM = re.compile(r"\b(spring|fall|autumn)\b(?: (?:semester|term|quarter))?(?: of)?,? ?(20\d\d)\b", re.I)
_STANDING = re.compile(r"\b(?:school year|year (?:in|of) (?:school|college|study|university)|class (?:standing|year|level)|academic (?:year|standing|level)|grade level)\b", re.I)
_BY_YEARS_LEFT = (("Senior", "4th year", "Fourth year"), ("Junior", "3rd year", "Third year"), ("Sophomore", "2nd year", "Second year"), ("Freshman", "1st year", "First year"))


def school_year(label: str, details: dict[str, str]) -> list[str]:
    """ "What will be your school year during the Fall 2027 semester?": it follows from the month of the graduation, and must
    go with the year in which they began. [] when it does not follow."""
    terms = {(m[1].lower(), m[2]) for m in _TERM.finditer(label)}
    if len(terms) != 1 or not _STANDING.search(label) or re.search(r"\bgraduat\w*|\bhigh school\b|\bbegin|\bstart(?:ed)?\b(?! ?ing)", label, re.I) or not re.search(r"\bbachelor|\bundergrad|^b\.?[sa]?\b", details.get("degree", ""), re.I):
        return []
    (term, year), = terms
    out = details.get("graduation date", "")
    month, last = date_part(out, "month"), date_part(out, "year")
    if not month or not last:
        return []
    ends = int(last) + (int(month) > 8)  # the school year that a December graduation is in ends in the next year
    then = int(year) + (term != "spring")
    left = ends - then
    began = re.search(r"\b20\d\d\b", details.get("school start year", ""))
    if not 0 <= left <= 3 or began and then - int(began[0]) != 4 - left:
        return []
    return list(_BY_YEARS_LEFT[left])


_HIGHER = r"(?:master'?s?|ph\.?d\.?|mba|doctora\w*|(?:post-?)?graduate (?:program\w*|degree|school|stud\w+|level|course\w*))"


def _enrolled(name: str, details: dict[str, str]) -> str:
    """A student until the date of their graduation. "A Master's program?" is a No while they study for a Bachelor's."""
    if not details.get("school"):
        return ""
    higher = re.search(r"\b(?:master'?s?|ph\.?d|mba|doctora\w*|graduate)\b", name) and not re.search(r"\b(?:undergraduate|bachelor'?s?|bs|ba|b\.s)\b", name)
    if higher and (not re.search(rf"\b{_HIGHER}", name) or not _YES_NO.match(name) or re.search(rf"\bnot\b|\bor\b(?!(?: \w+){{0,2}} {_HIGHER})", name)):
        return ""  # "enrolled, or a graduate of ...?"
    if higher and not re.match(r"\W*(?:bachelor|undergrad|b\.?s|b\.?a)", details.get("degree", ""), re.I):
        return ""
    until = details.get("graduation date", "")
    year, month = date_part(until, "year"), date_part(until, "month")
    return ("No" if higher else "Yes") if year and month and (int(year), int(month)) > time.localtime()[:2] else ""


_MONTHS = "january february march april may june july august september october november december".split()
_WHEN = rf"(?:(?P<{{0}}m>{'|'.join(_MONTHS)}|spring|summer|fall|autumn) ?(?:of )?,? ?)?(?P<{{0}}y>20\d\d)?"


def _graduates_then(label: str, details: dict[str, str]) -> str:
    """ "Will you graduate between December 2027 and June 2028?", from the date in the file."""
    name = _plainly(label).lower()
    if not re.match(r"(?:will|are|do|is) (?:you|your)\b", name) or not re.search(r"\bgraduat(?:e|ing|ion)\b", name) or re.search(r"\b(?:master\w*|ph\.?d|mba|high school|not|or (?:have|are|do))\b", name):
        return ""
    year, month = (date_part(details.get("graduation date", ""), p) for p in ("year", "month"))
    m = re.search(r"\b(?:between|from) " + _WHEN.format("a") + r" ?(?:and|to|through|until|-|\u2013|\u2014) ?" + _WHEN.format("b") + r"\b", name) if year and month else None
    if m is None or not m["by"] or not m["ay"] and not m["am"]:
        return ""
    first = {"spring": 1, "summer": 5, "fall": 8, "autumn": 8} | {n: i for i, n in enumerate(_MONTHS, 1)}
    last = first | {"spring": 6, "summer": 8, "fall": 12, "autumn": 12}
    begin, end = (int(m["ay"] or m["by"]), first.get(m["am"], 1)), (int(m["by"]), last.get(m["bm"], 12))
    return "" if begin > end else "Yes" if begin <= (int(year), int(month)) <= end else "No"


def _asked_at_the_end(label: str) -> str:
    """Half a page about the law, and then "If hired, are you legally authorized to work in the United States?": that question.
    Only the usual ones, and only when no other country is named before it."""
    text = " ".join(label.replace("\u2019", "'").split())
    m = re.fullmatch(r"([^?]+[.:!] )([A-Z][^?.:!]{12,240}(?:U\.S\.[^?.:!]{0,120})?\?)\W*", text)
    if m is None or (topic_of(m[2]) or kind_of(m[2])) not in ("authorized", "sponsorship", "over 18", "citizen") and not re.search(r"\b(?:authori[sz]ed to work|sponsorship)\b", m[2], re.I):
        return ""
    return "" if any(not re.search(_US, e[0], re.I) for e in _ELSEWHERE.finditer(m[1])) else m[2]


def _lives_in(label: str, details: dict[str, str]) -> str:
    """ "Do you live in New York or California?": only when all the places are states, and theirs is in the file."""
    m = re.fullmatch(r"(?:are|do) you (?:currently |presently )?(?:live|reside|living|residing|based|located|a resident)(?: (?:in|of))+ (?:the states? of )?([\w ,/.]+?)\W*", _plainly(label), re.I)
    states = {v.replace("_", " ") for v in STATES.values()}
    home = details.get("state", "").split("|")[0].strip().lower()
    home = STATES.get(home, home).replace("_", " ")
    places = [p.strip().lower() for p in re.split(r",| or | and |/", m[1]) if p.strip()] if m else []
    us = {"united states", "us", "usa", "u.s", "u.s.", "u.s.a", "united states of america"}
    if places and us & {p.removeprefix("the ") for p in places} and details.get("country", "").split("|")[0].strip().lower() in us:
        return "Yes"
    if places and details.get("country", "").split("|")[0].strip().lower() in us and all(_ABROAD.fullmatch(p) for p in places):
        return "No"  # "Are you located in Qatar?"
    return ("Yes" if home in places else "No") if places and home in states and all(p in states for p in places) else ""


_STEM = re.compile(r"\b(?:\w*engineering|comput\w+|software|mathematics|math|statistics|physics|chemistry|biology|data science|information (?:systems|technology)|robotics|cyber\w*)\b", re.I)


def value_for(label: str, details: dict[str, str]) -> str:
    """What the user wrote or said for this field; "" when they did not."""
    kind, name = kind_of(label), clean_label(label).lower()
    if name in details:
        return details[name]
    if not kind and re.search(r"\?\s*\(|\?\s+(?:if (?:applicable|available|you have one)|please (?:share|provide|include|enter|paste)|optional)\b", label, re.I):  # "What is your legal first name? (As it stands on your passport)"
        kind = kind_of(label.split("?")[0])
    if not kind and re.fullmatch(r".*\bfull legal name\b.*\bas it appears\b.*", name):
        kind = "full name"
    if re.search(r"\bn/?a if you (?:do not|don't|will not) (?:require|need) (?:any |a )?(?:work authori[sz]ation|(?:visa )?sponsorship|(?:a )?visa)\b", name) and details.get("sponsorship", "").lower().startswith("n"):
        return "N/A"
    if re.search(r"\bif you (?:do not|don't|will not) (?:require|need) (?:any |a )?(?:work authori[sz]ation|(?:visa )?sponsorship|visa)\b[^.?]{0,40}\b(?:not applicable|n/a)", name) and details.get("sponsorship", "").lower().startswith("n"):
        return "Not applicable | N/A"
    if (colon := name.replace(":", " -")) in details:
        return details[colon]  # as keep() writes it
    if (bare := _bare(name)) and (same := next((k for k in details if _bare(k) == bare), "")):
        return details[same]  # "... which type (e.g. H1-B, STEM OPT)", "... because of it? (Maximum 300 words)"
    if re.search(r"\?\s+\w", name) and (bare := _bare(name.split("?")[0])) and (same := next((k for k in details if _bare(k) == bare), "")):
        return details[same]  # "Were you other than honorably discharged? A dishonorable discharge is ..."
    if m := re.match(r"(?P<w>undergrad\w*|bachelor\S*|master\S*|doctora\w*|ph\.?d\S*|graduate) gpa\b", name):
        theirs = re.search(r"\bbachelor|\bundergrad|^b\.?s?\b", details.get("degree", ""), re.I) is not None
        if m["w"][0] in "ub":
            return details.get("gpa", "")
        return "Not Applicable | N/A" if theirs and re.search(r"\bnot applicable\b|\bn/a\b", name) else ""
    if re.match(r"are you (?:currently )?(?:majoring|studying|pursuing (?:a|an) (?:degree|major)) in (?:a )?stem\b", name):
        return "Yes" if _STEM.search(details.get("major", "")) else ""
    if (topic := topic_of(label)) == "authorized" and (settled := of_the_law(label, details)) is not None:
        return settled
    if (kind or topic) == "salary" and re.search(r"\b(?:annual\w*|year\w*|month\w*|week\w*|yr)\b", name) and re.fullmatch(r"\D*\d{1,3}(?:\.\d+)?\D*", details.get("salary", "")):
        return ""  # they said what they want for an hour
    if (kind or topic) == "start date" and re.search(r"\b(?:permanent|full[- ]time (?:job|position|employ\w*|offer|role))\b", name) or (kind or topic) == "gpa" and re.search(r"(?<!under)(?<!under-)\bgraduate\b|\bmaster|\bhigh school\b", name):
        return ""  # after their studies, not for the summer
    if (kind or topic) == "graduation date" and re.search(r"\bhigh school\b", name):
        return ""
    if (kind or topic) == "over 18" and re.search(r"\b(?:younger|under|below|less)\b", name):
        return ""
    if re.match(r"(?:were|have) you (?:been )?referred (?:to \w+ \w+ )?by (?:an?|one of our|any)? ?(?:current )?employees?\W*$", _plainly(label), re.I):
        who = value_for("What is the name of the employee who referred you?", details)
        return "No" if re.fullmatch(r"n/?a|none|no|nobody", who.split("|")[0].strip(), re.I) else "Yes" if who else ""
    if len(name) > 260 and (said := _asked_at_the_end(label)):
        return value_for(said, details)
    if there := _lives_in(label, details) or _graduates_then(label, details):
        return there
    if topic == "enrolled" and not any(topic_of(k) == topic for k in details):
        return _enrolled(name, details)
    if re.search(r"\b(?:list|names? of)\b.*\b(?:friends?|family|relatives?)\b.*\bwork\w*\b", name) and (nobody := next((v for k, v in details.items() if topic_of(k) == "relatives"), "")).lower().startswith("n"):
        return "None" if nobody else ""
    if topic == "full address" and all(details.get(k) for k in ("address", "city", "state", "zip code")):
        return f"{details['address']}, {details['city']}, {details['state']} {details['zip code']}"
    if re.search(r"\b(?:[FJM]-?1|OPT|CPT)\b|\b(?:optional|curricular) practical training\b", label) and not re.search(r"\bsponsor|\bvisa status\b", name) and re.match(r"\W*(?:are|do|will|if so,? are|after the opt,? are) you\b", name):
        citizen = next((v for k, v in details.items() if topic_of(k) == "citizen"), "")
        return "No | N/A" if citizen.lower().startswith("y") else ""  # a citizen studies on no visa
    if topic == "visa status" and not any(topic_of(k) == topic for k in details) and next((v for k, v in details.items() if topic_of(k) == "citizen"), "").lower().startswith("y"):
        return "U.S. citizen | N/A | Not applicable"
    if topic == "discharge type":
        served = value_for("Have you ever served in the U.S. armed forces?", details)
        return "N/A | Not applicable | I have not served | None" if served.lower() == "no" else ""
    if topic and (same := next((k for k in details if k == topic or len(k) > 14 and topic_of(k) == topic), "")):
        whole, part = in_parts(label)
        return date_part(details[same], part) if part and topic in _DATES else details[same]
    if HISPANIC in details and _HISPANIC.search(name):
        return details[HISPANIC]
    if kind == "city" and "location" in name and "location" in details:
        return details["location"]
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
    if kind == "phone country":
        return details.get("country", "")  # "+1", of the country where they live
    full = details.get("full name", "").split()
    if kind == "full name" and details.get("first name") and details.get("last name"):
        return f"{details['first name']} {details['last name']}"
    if len(full) >= 2 and kind in ("first name", "last name"):
        return full[0] if kind == "first name" else full[-1]
    if kind:
        return ""
    if (cut := re.match(r"[^:?]{4,60}: (?=\S)(.{4,})$", clean_label(label))) and kind_of(cut[1]):
        return value_for(cut[1], details)  # "Voluntary Self-Identification: What is your gender?"
    want = set(_words(name))
    best = ("", 0.0)
    essay = re.search(r"\b(?:why|describe|explain|tell (?:us|me)|what (?:interests|excites|motivates))\b", name) is not None
    for key, value in details.items():
        if key.startswith(RESUME) or key in (SENDS, OFFICES):
            continue
        has = set(_words(key))
        if len(has) >= 2 and want:
            share = len(has & want) / len(has | want)
            if essay and len(first := _bare(name.split(".")[0])) > 40 and first == _bare(key.split(".")[0]):
                share = 0.8  # it begins with the same sentence, and goes on a little differently
            if len(has) >= 6 and has <= want and share >= 0.35:
                share = 0.7  # the whole of it is in a longer question
            if (essay or len(value) > 120) and share < 0.8:
                continue  # an answer in sentences fits its own question only
            if bool(_TURNED.search(name)) != bool(_TURNED.search(key)) or value.lower() == "no" and re.search(r"\bor\b", name) and not re.search(r"\bor\b", key):
                continue  # "are you not ...?"; and a No to "a citizen?" is none to "a citizen or permanent resident?"
            if (has ^ want) & _OTHERS:
                continue  # "... in your current position" is not "... in the position you are applying for"
            if value.lower() in ("yes", "no") and has != want and (share < 0.8 or (has ^ want) & _TELLING or any(w.isdigit() for w in has ^ want)) and not (len(has) >= 6 and has <= want):
                continue  # "Are you 21 or older?" is not the question for 18
            if share > best[1]:
                best = (value, share)
    return best[0] if best[1] >= 0.6 else ""


_DATES = ("graduation date", "start date", "date of birth")
_MONTH_SAID = re.compile(rf"\b(?:{'|'.join(_MONTHS)}|\d{{1,2}}/\d{{1,4}})\b", re.I)
_PART = re.compile(r"^(?P<of>.*?) ?[|] ?(?P<part>month|day|year)$", re.I)
_PART_NAMED = re.compile(r"^(?:(?P<a>.+?)(?: date)? \(?(?P<p>month|day|year)\)?|(?P<q>month|day|year)(?: of)? (?P<b>.+))$", re.I)
_YEAR_ASKED = re.compile(r"^(?:in )?(?:what|which) (?P<p>year|month) (?:do|will|are|did) you (?:expect(?:ed)? to |plan(?:ning)? to |going to )*graduat\w*.*$", re.I)


def in_parts(label: str) -> tuple[str, str]:
    """ "Start Date | month", "Graduation Year": the date that it is a piece of, and which piece."""
    label = re.sub(r"^(?:(?:what|when)(?:'s| is| will be) |please (?:select|choose|enter|provide|indicate) )(?:your |the )(.*\b(?:month|year|day))\W*$", r"\1", clean_label(label), flags=re.I)
    if m := _PART.match(label):
        return m["of"], m["part"].lower()
    if m := re.fullmatch(r"(?:please )?(?:select |choose |in |what |which |the |enter )*(month|year) (?:that |in which )?(?:you|do you|can you|will you|are you)\b[^.?]{0,30}\b(?:start|begin)\b(?:[^.?]{0,30}\binternship)?\W*", label, re.I):
        return "start date", m[1].lower()  # "Please select the month you will be able to start your internship"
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


def whole_date(value: str) -> str:
    """ "May 15, 2029" as 05/15/2029; "" when the day is not said."""
    month, day, year = (date_part(value, p) for p in ("month", "day", "year"))
    return f"{month}/{day}/{year}" if month and day and year and re.search(r"\d\W+\d+\W+\d{4}|[a-z]\W+\d{1,2}(?:st|nd|rd|th)?\W+\d{4}", value, re.I) else ""


def against_the_file(label: str, value: str, known: dict[str, str]) -> bool:
    """Something about visas, sponsors or the right to work that no rule knows, filled in by Simplify with the opposite of what
    the user's file says. 24 December: "Requesting visa sponsorship? Yes" would have been sent."""
    yes, no = re.match(r"\W*yes\b", value, re.I), re.match(r"\W*no\b", value, re.I)
    if re.search(r"\bsponsor\w*|\bvisa\b", label, re.I) and not re.search(r"\bwithout\b", label, re.I):
        return bool(yes and known.get("sponsorship", "").lower().startswith("n") or no and known.get("sponsorship", "").lower().startswith("y"))
    if re.search(r"\b(?:authori[sz]\w*|eligib\w*|right|legally|permitted|allowed)\b.*\bwork\w*\b", label, re.I) and not re.search(r"\bnot\b|\b(?:canada|u\.?k\.?|united kingdom|europe\w*|ireland|singapore|australia|india)\b", label, re.I):
        return bool(no and known.get("authorized", "").lower().startswith("y"))
    return False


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
    parts = [p.strip() for p in re.split(r"[,;.!]\s+(?:and |then )?", text) if p.strip(" .,;!")]
    if len(parts) > 2 and any(re.fullmatch(r"(?:and )?(?:yes|yeah|yep|no|nope)\W*", p, re.I) for p in parts):
        return not any(_command(p) for p in parts)  # 24 December: "May 20 to August 15, yes, yes, a scheduling tool, and no"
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


def several(value: str, options: list[str]) -> str:
    """ "Python, Java and C++" of a list where more than one may be ticked: all of them, as the list writes them."""
    names = {o.strip().lower(): o.strip() for o in options}
    if value.strip().lower() in names:
        return ""
    parts = [p.strip().lower() for p in re.split(r"\s*(?:,\s*(?:and\b|&)?|;|&|\band\b|\bplus\b(?! plus))\s*", value, flags=re.I) if p.strip()]
    said = list(dict.fromkeys(names.get(p.replace(" plus plus", "++").replace(" sharp", "#"), "") for p in parts))
    return ", ".join(said) if len(said) > 1 and all(said) and not {"yes", "no"} & {x.lower() for x in said} else ""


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
            if some := several(value, options):
                return some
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


_SECRET = re.compile(r"\b(?:ssn|social security|passport|bank (?:account|details|info\w*|numbers?|statements?|name)|(?:your|which|what) bank|iban|routing|account number|card number|cvv|licen[sc]e number|driver'?s licen[sc]e|password|passcode|pin|tax id|national id)\b", re.I)


def behind_safelinks(url: str) -> str:
    """Where a link of a mail really leads: Outlook puts its own address before it."""
    for _ in range(3):
        u = urlsplit(url)
        inner = parse_qs(u.query).get("url", [""])[0] if u.netloc.lower().endswith("safelinks.protection.outlook.com") else ""
        if not inner:
            return url
        url = inner
    return url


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


SIZES = {"extra small": "XS", "small": "S", "medium": "M", "large": "L", "extra large": "XL", "double extra large": "XXL", "triple extra large": "XXXL"}


def _fits_there(words: str, question: str, options: list[str]) -> str:
    """The answer to a question that the user pointed at by its number: "California" is "Costa Mesa, CA (HQ)" of these two."""
    if v := _fits(words, question, options):
        return v
    code = next((k for k, name in STATES.items() if name.replace("_", " ") == words.lower().strip(" .,")), "")
    hits = [o for o in options if code and re.search(rf", {code}\b", o, re.I)]
    return hits[0] if len(hits) == 1 else one_choice(words, options)  # "1501 to 1600", "I don't have an ACT score"


_A_DAY = re.compile(rf"\b(?:(?:{'|'.join(m[:3] for m in _MONTHS)})[a-z]*\.? \d{{1,2}}(?:st|nd|rd|th)?,? \d{{4}}|\d{{1,2}}/\d{{1,2}}/\d{{4}})\b", re.I)


_YES_TO = re.compile(r"(?:^|(?<=[,.;])|\band)\s*(?P<v>yes|no) (?:to|for) (?P<l>(?:(?!,|;|\. |\band (?:yes|no)\b).)+)", re.I)
_JOB_TITLE = re.compile(r"\W*(?:(?:um|uh|well|so|i'm|i am|it's|i was|an?|the)[\s,]+)*(?P<t>(?!(?:louder|faster|slower|quieter|softer|clearer|bigger|smaller|other|another|either|neither|never|later|over|under|after|lower|higher|better|whatever|want|cancel|answer|enter|remember|computer|assistant)\b\W*$)(?!(?:open|close|play|stop|go|show|tell|call|text|turn)\b)(?:[\w&/-]+ ){0,4}(?:\w+(?:er|or|ist|ant|ian|tern|man|woman)|barista|tutor|lead|head|clerk|chef|cook|coach|host|nurse|aide|staff|associate))\W*(?:please)?\W*", re.I)


def replies(text: str, open_: dict[str, list[str]], needed: list[str] = ()) -> dict[str, str]:
    """What the user says for questions that a form left open: "medium" is the M of XS, S, M, L."""
    text = re.sub(rf"\b((?:{'|'.join(m[:3] for m in _MONTHS)})[a-z]*\.? \d{{1,2}}(?:st|nd|rd|th)?), (?=\d{{4}}\b)", r"\1 ", text, flags=re.I) if len(open_) > 1 else text  # the comma of a date
    found = _heard(text, open_, needed)
    if len(text) > 1500 or _command(text) or re.search(r"\b(?:instead of|rather than|but not|anything but|except|isn't|not sure)\b", text, re.I):
        return found
    for m in _YES_TO.finditer(text) if len(open_) > 1 else ():
        q, _ = _asked(m["l"].strip(), open_)
        if q and takes_yes(q, open_[q]) and clean_label(q).lower() in found and not _SECRET.search(q):  # over what "I am available ..." seemed to say to it
            found[clean_label(q).lower()] = "Yes" if m["v"].lower().startswith("y") else "No"
    for q, named in as_listed(text, open_).items():
        key, whole = clean_label(q).lower(), ", ".join(named)
        now = found.get(key, "")
        if _SECRET.search(q) or now == whole:
            continue
        if now in ("Yes", "No") and len(named) == 1 and (sum(o.lower().startswith(now.lower()) for o in open_[q]) != 1 or not named[0].lower().startswith(now.lower())):
            found[key] = whole  # "Yes - Previous Contractor" was "Yes", and "Undecided" too
        elif now in named and now != whole or re.match(r"\W*none of\b", whole, re.I) or not now and len(named) == 1 or not now and len(open_) == 1 or now and set(re.split(r", ", now)) < set(named) or len(named) == 1 and now in open_[q] and re.search(rf"\b{re.escape(now)}\b", whole, re.I):
            found[key] = whole  # "Python and JAX" was one of the two; "Yes - Previous Contractor" was "Yes"
    return found


def _heard(text: str, open_: dict[str, list[str]], needed: list[str] = ()) -> dict[str, str]:
    bare = re.sub(r"^\W*(?:(?:put|pick|select|choose|say|i(?: usually| normally)? wear|i'?m|it'?s|make it|let'?s (?:say|go with)|go with|probably|just) )*(?:an? |the )?|(?: please| thanks| thank you| one)*\W*$", "", text, flags=re.I).lower()
    if bare and len(hit := [(q, o) for q, offers in open_.items() for o in offers if o.strip().lower() == bare]) == 1 and bare not in ("yes", "no"):
        return {clean_label(hit[0][0]).lower(): hit[0][1].strip()}
    only = needed[0] if len(needed) == 1 and needed[0] in open_ else next(iter(open_)) if len(open_) == 1 else ""
    if only and not _SECRET.search(only):
        text = re.sub(r"^\W*(?:1\.|1\)|number one:?)\s+(?=\S)", "", text)
        if not open_[only] and (kind_of(only) in ("graduation date", "start date") or re.search(r"\bdate\b|^\W*when\b", only, re.I)) and not _command(text) and len(days := _A_DAY.findall(text)) == 1:
            return {clean_label(only).lower(): days[0]}  # "May 15, 2029, and yes": the comma is the date's own
        same = any(o.strip().lower() == text.strip(" .!").lower() for o in open_[only])
        if (same or not _command(text)) and (choice := one_choice(text, open_[only])):
            return {clean_label(only).lower(): choice}
        if not _command(text) and takes_yes(only, open_[only]) and (v := one_answer(text, only, open_[only], plausible)):
            return {clean_label(only).lower(): v}
        if re.search(r"\b(?:title|position|role|occupation)\b", only, re.I) and not open_[only] and not _command(text) and (m := _JOB_TITLE.fullmatch(text)):
            return {clean_label(only).lower(): m["t"] if re.search(r"[A-Z]", m["t"]) else m["t"].title()}
        if nothing(text) and not open_[only] and not SKIPS.match(text) and not _YES_NO.match(only):
            return {clean_label(only).lower(): "None"}
        if _WANTS_WORDS.search(only) and not open_[only] and 60 < len(text) < 4000 and not _command(text) and (len(text) > 160 or loose_answer(text)):
            return {clean_label(only).lower(): re.sub(r"^\W*(?:(?:put|write|say|enter|answer)(?: that| this)?[:,]? )?", "", text).strip()}  # their own words, as they are
    if len(open_) > 1 and len(text) < 3000 and not _command(text):
        by_place = by_number(text, open_, _fits_there) or by_name(text, open_)
        if not by_place and len(_said_for(text, open_, needed)) < len(open_):
            by_place = one_each(text, open_, plausible) or in_order(text, open_, _fits_there, plausible)
        if by_place := {clean_label(q).lower(): amount(q, v) for q, v in by_place.items() if not _SECRET.search(q)}:
            return by_place
    return _said_for(text, open_, needed)


def _said_for(text: str, open_: dict[str, list[str]], needed: list[str]) -> dict[str, str]:
    sized = {q for q, offers in open_.items() if offers and {o.strip().upper() for o in offers} <= {*SIZES.values(), "2XL", "3XL", "XXS", "4XL"}}
    if not sized:
        return _replies(text, open_, needed)
    short = re.sub(r"\b(?:x-?large|xl)\b", "XL", text, flags=re.I)
    for word, sign in sorted(SIZES.items(), key=lambda kv: -len(kv[0])):
        short = re.sub(rf"\b{word.replace(' ', '[ -]')}\b", sign, short, flags=re.I)
    found, words = _replies(short, open_, needed), {v: k for k, v in SIZES.items()}
    keys = {clean_label(q).lower() for q in sized}
    return {q: words.get(v.upper(), v).capitalize() if q in keys else v for q, v in found.items()}


def _replies(text: str, open_: dict[str, list[str]], needed: list[str] = ()) -> dict[str, str]:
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


_MAIL_SAID = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)*\.[a-z]{2,}", re.I)


def plain_facts(text: str) -> dict[str, str]:
    """What can be read off a list of facts without asking anybody: "name is Hugo Frost, hugo@example.com, 555 0122"."""
    out = said(text)
    mails = list(dict.fromkeys(m[0] for m in _MAIL_SAID.finditer(text)))
    if len(mails) == 1:
        out["email"] = mails[0]
    phones = re.findall(r"(?<![\d@])\(?\d{3}\)?[ -]\d{3}[ -]\d{4}\b|(?<!\d)(?<!\d[ -])\d{3}[ -]\d{4}\b", text)
    if len(phones) == 1:
        out.setdefault("phone", phones[0])
    text = _MAIL_SAID.sub(" ", re.sub(r"\b(?:um+|uh+|er+|ah|oh|like)\b,?\s*", "", text, flags=re.I))
    if m := re.search(r"(?<!first )(?<!last )(?<!pet )(?<!company )(?<!middle )(?<!user )(?<!team )(?<!school )(?<!business )\bname(?:'s| is| as|:)? (?P<v>[A-Z][\w'-]+(?: [A-Z][\w'-]+){1,2})\b", text):
        out.setdefault("full name", m["v"])
    for part in ("first", "last"):
        if m := re.search(rf"\b{part} name(?:'s| is| as|:)? (?P<v>[A-Z][\w'-]+)\b|\b(?P<w>[A-Z][\w'-]+) (?:as|for|in|into) (?:the |my )?{part} name\b", text):
            out.setdefault(f"{part} name", m["v"] or m["w"])
    return out


def dictated(said_: str, text: str, asked: list[tuple[str, str, list[str]]]) -> dict[int, str]:
    """The model's lines "<number> | <answer>" for the fields (question, "check" for a box to tick, what it offers) of a form, from
    what the user dictated for it: {place: answer}. Only their own words, and nothing that they did not name for a private field."""
    bare = _MAIL_SAID.sub(" ", text)  # "Example" of hugo@example.com became his last name
    heard, out = set(re.findall(r"[a-z0-9]+", f"{bare} {in_digits(bare)}".lower())), {}
    for m in re.finditer(r"^\W*(\d{1,2})\s*\|\s*(.+?)\s*$", said_, re.M):
        n, value = int(m[1]) - 1, m[2].strip(" \"'")
        if not 0 <= n < len(asked) or n in out or value.lower().strip(".") in ("none", "n/a", "unknown", "not given", "not mentioned", ""):
            continue
        q, kind, offers = asked[n]
        yes_no = value.lower().strip(".") in ("yes", "no")
        if kind == "check":
            # "I bring my own tools" for "I will bring my own tools": it is to be about the same.
            if yes_no and (value.lower().startswith("n") or len(_stems(q) & _stems(text)) >= min(2, len(_stems(q)))):
                out[n] = value.strip(".").capitalize()
            continue
        if not yes_no and not (_MAIL_SAID.fullmatch(value) and value in text) and not set(re.findall(r"[a-z0-9]+", value.lower())) <= heard | {w for o in offers for w in re.findall(r"[a-z0-9]+", o.lower())}:
            continue
        if yes_no and not (_YES_NO.match(q) or any(o.lower().startswith(value.lower()[:2]) for o in offers)) or not _may_fill(q, value, text):
            continue
        if kind_of(q) in ("first name", "last name") and len(value.split()) > 1:
            value = value.split()[0] if kind_of(q) == "first name" else value.split(None, 1)[1]
        if offers or yes_no or plausible(q, value):
            out[n] = amount(q, value.strip(".").capitalize() if yes_no else value)
    return out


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
