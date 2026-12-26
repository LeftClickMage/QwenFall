"""Which of a form's choices says what the user said, where the words differ: "May 2029" is "Spring 2029", "2029 or later"
and "December 2028 - August 2029"; a GPA of 3.8 is "3.6 - 4.0". Built on 24 December from the forms of 119 internships.
What does not settle it gets None, and the user is asked."""

from __future__ import annotations

import re

from .. import details

_SEASONS = {"winter": (12, 1, 2), "spring": (1, 2, 3, 4, 5), "summer": (6, 7, 8), "fall": (9, 10, 11, 12), "autumn": (9, 10, 11, 12)}
_MONTHS = [m[:3] for m in details._MONTHS]
_WHEN = re.compile(rf"\b(?P<season>{'|'.join(_SEASONS)})\b|\b(?P<month>{'|'.join(_MONTHS)}|sept)[a-z]*\b\.?|\b(?P<m>\d{{1,2}})/(?P<y>\d{{4}})\b|\b(?P<year>(?:19|20)\d\d)\b", re.I)
_LATER, _EARLIER = r"\b(?:or later|or after|and later|onwards?|and beyond)\b|\d{4}\s*\+", r"\b(?:or earlier|or before|and earlier)\b"
_AFTER, _BEFORE = r"\b(?:later than|after|beyond)\b", r"\b(?:earlier than|before|prior to)\b"
_FIRST, _LAST = 12 * 1990, 12 * 2100


def months(name: str) -> set[int]:
    """The months that a choice stands for, counted from year 0: "May/June 2028", "2029 or later", "Fall 2026"."""
    items: list[list] = []  # [months of the year, year, where it ends]
    for m in _WHEN.finditer(name):
        if m["m"]:
            items.append([(int(m["m"]),), int(m["y"]), m.end()])
        elif m["year"]:
            open_ = [i for i in items if i[1] is None]
            for i in open_:
                i[1] = int(m["year"])
            if not open_:
                items.append([tuple(range(1, 13)), int(m["year"]), m.end()])
        else:
            items.append([_SEASONS[m["season"].lower()] if m["season"] else (_MONTHS.index(m["month"].lower()[:3]) + 1,), None, m.end()])
    if not items or any(year is None or not all(1 <= x <= 12 for x in of) for of, year, _ in items):
        return set()
    out = {12 * year + x for of, year, _ in items for x in of}
    if len(items) == 2 and re.search(r"[-\u2013\u2014]|\b(?:to|through|until|and)\b", name[items[0][2] :]) or len(items) == 2 and re.search(r"[a-z]\s*[-\u2013\u2014]\s*[a-z]", name, re.I):
        out = set(range(min(out), max(out) + 1))
    if re.search(_LATER, name, re.I):
        return set(range(min(out), _LAST))
    if re.search(_EARLIER, name, re.I):
        return set(range(_FIRST, max(out) + 1))
    if re.search(_AFTER, name, re.I):
        return set(range(max(out) + 1, _LAST))
    if re.search(_BEFORE, name, re.I):
        return set(range(_FIRST, min(out)))
    return out


def _date(ways: list[str], names: list[str]) -> int | None:
    """The narrowest time that holds the user's month; "Other" when there are only other times."""
    month, year = (next((p for w in ways if (p := details.date_part(w, part))), "") for part in ("month", "year"))
    if not year:
        return None
    at, spans = 12 * int(year) + int(month or 5), [months(n) for n in names]
    if sum(map(bool, spans)) < min(2, len(names)):
        return None
    if not month and any(0 < len(s & set(range(12 * int(year) + 1, 12 * int(year) + 13))) < 12 for s in spans):
        return None  # "Spring 2029" or "Fall 2029", of someone who said only the year
    hits = sorted((len(s), i) for i, s in enumerate(spans) if at in s)
    if hits:
        return hits[0][1] if len(hits) == 1 or hits[0][0] < hits[1][0] else None
    others = [i for i, n in enumerate(names) if re.match(r"\W*(?:other|none of the above)\b", n, re.I)]
    return others[0] if len(others) == 1 else None


def _month_alone(ways: list[str], names: list[str]) -> int | None:
    month = next((p for w in ways if (p := details.date_part(w, "month"))), "")
    if not month or sum(n.strip().lower()[:3] in _MONTHS and " " not in n.strip() for n in names) < 3:
        return None
    return next((i for i, n in enumerate(names) if n.strip().lower()[:3] == _MONTHS[int(month) - 1]), None)


def _number(value: str, names: list[str]) -> int | None:
    """3.8 among "3.6 - 4.0", "3.0 or under", "3.5+"."""
    m = re.search(r"\d(?:\.\d+)?", value)
    if m is None or names and all("%" in n for n in names):
        return None
    v, hits = float(m[0]), []
    for i, n in enumerate(names):
        if "%" in n:
            continue  # "3.6 or above (out of 4.0)", and "70-79% (Canadian Institutions)" for others
        bare = re.sub(r"\(.*?\)|out of \d(?:\.\d+)?", "", n)
        num = [float(x) for x in re.findall(r"\d(?:\.\d+)?", bare)]
        if len(num) == 2 and num[0] <= v <= num[1]:
            hits.append((num[1] - num[0], i))
        elif len(num) == 1 and re.search(r"\b(?:above|higher|over|more|greater|at least)\b|\+", bare, re.I) and v >= num[0]:
            hits.append((10 - num[0], i))
        elif len(num) == 1 and re.search(r"\b(?:below|under|lower|less)\b", bare, re.I) and v <= num[0]:
            hits.append((10 + num[0], i))
    return min(hits)[1] if hits else None


_CITIZEN = re.compile(r"^\W*(?:\(?\w\)|\d+[.)])?\W*(?:yes\W+)?(?:i am |i'm )?(?:an? )?(?:u\.? ?s\.? |united states |american )(?:citizen|person)\b", re.I)
_FREE = re.compile(r"\bany employer\b|\bwithout\b.{0,40}\bsponsor|\bno (?:sponsor|restriction)|\bunrestricted\b|\bnot (?:now )?(?:need|require)\b.{0,60}\bsponsor|\bpermanently\b", re.I)
_BOUND = re.compile(r"\b(?:will|may|would|do|i|and|but) (?:\w+ ){0,3}?(?:need|require)\b.{0,60}\bsponsor|\bcurrent employer\b|\bnot (?:legally )?(?:authori[sz]ed|eligible)\b", re.I)


def _law(label: str, known: dict[str, str], names: list[str]) -> int | None:
    """ "I am authorized to work in the U.S. for any employer", "U.S. citizen or national": of someone who is, and needs no sponsor."""
    if not re.search(r"\b(?:authori[sz]\w*|sponsor\w*|visa|citizen\w*|eligib\w*|export|immigration)\b", label, re.I) or details._ELSEWHERE.search(label) or details.topic_of(label) == "enrolled":
        return None
    citizen = next((v for k, v in known.items() if details.topic_of(k) == "citizen"), "")
    if citizen.lower().startswith("y"):
        hits = [i for i, n in enumerate(names) if _CITIZEN.search(n) and not re.search(r"\bnon-?citizen", n, re.I)]
        if hits:
            return hits[0] if len(hits) == 1 else None
    if known.get("authorized", "").lower().startswith("y") and known.get("sponsorship", "").lower().startswith("n"):
        hits = [i for i, n in enumerate(names) if _FREE.search(n) and not (_BOUND.search(n) and not re.search(r"\bnot\b|\bwithout\b", n, re.I)) and not re.search(r"\bnot (?:legally )?(?:authori[sz]ed|eligible)\b", n, re.I)]
        return hits[0] if len(hits) == 1 else None
    return None


def _sentence(value: str, names: list[str]) -> int | None:
    """No is "I have never worked here", Yes is "I acknowledge", where only one of the choices says so."""
    no = [i for i, n in enumerate(names) if re.match(r"\W*(?:no\b|never\b|not\b|none\b|i(?:'ve| have) (?:not|never)\b|i(?:'m| am) not\b|i (?:do|did|will|was) not\b|i don'?t\b|i haven'?t\b)", n, re.I)]
    if value == "no":
        return no[0] if len(no) == 1 else None
    yes = [i for i, n in enumerate(names) if i not in no and re.match(r"\W*(?:yes\b|i (?:am|have|do|will|agree|acknowledge|accept|confirm|consent|understand|certify)\b|agree\b|acknowledged?\b|accept\b|consent\b|confirm(?:ed)?\b)", n, re.I)]
    return yes[0] if len(yes) == 1 and len(yes) + len(no) >= len(names) - 1 else None


def _country(label: str, known: dict[str, str], names: list[str]) -> int | None:
    """A list of countries under "Current location"."""
    if not re.search(r"\b(?:location|located|reside\w*|residence|live|living|based|country)\b", label, re.I) or re.search(r"\b(?:prefer\w*|citizen\w*|office|relocat\w*|job|position)\b", label, re.I):
        return None
    home = known.get("country", "").lower()
    if not re.search(r"united states|\busa?\b|america", home):
        return next((i for i, n in enumerate(names) if home and n.strip().lower() == home), None)
    hits = [i for i, n in enumerate(names) if re.match(r"\W*(?:the )?(?:united states|u\.?s\.?a?\b)(?!.*\b(?:minor|virgin)\b)", n, re.I)]
    # "US - New Hampshire" may be the only line of its kind that a long list shows at the moment.
    named = [i for i in hits if re.search(r"(?:united states(?: of america)?|\bu\.?s\.?a?\.?)\s*[-\u2013\u2014:,(]+\s*[a-z]{2}", names[i], re.I)]
    if len(hits) > 1 or named:
        state = known.get("state", "").lower()
        mine = [i for i in named if state and re.search(rf"\b{re.escape(state)}\b", names[i], re.I)]
        hits = mine or [i for i in hits if i not in named or re.search(r"[(,]\s*(?:usa?|u\.s\.a?\.?)\W*$", names[i], re.I)]
    return hits[0] if len(hits) == 1 else None


_SHORT = {"new york": "nyc|new york city|ny|manhattan", "san francisco": "sf|san francisco bay area|bay area", "los angeles": "la", "washington": "dc|washington dc"}
_OFFICE = r"(?:\W+(?:offices?|hq|headquarters?|headquartered|city|usa?|u\.s\.?a?|united states(?: of america)?|hybrid|on-?site|in[- ]person|metro(?: area)?|area|{state}))*\W*"


def wants_office(label: str) -> bool:
    """Where they want to work, asked in a company's own words: "We have offices in San Francisco and New York City, and we'd
    love to know where you'd most like to be based", "First location preference"."""
    if details.topic_of(label) == "preferred work location":
        return True
    return bool(re.search(r"\b(?:based|offices?|locations?|work from|intend to work)\b", label, re.I)) and not re.search(
        r"\b(?:other|another|second|third|not|relocat\w*|current\w*|any|live|living|reside\w*|visited|school|campus)\b|\bare you (?:now )?(?:based|located)\b", label, re.I
    )


def office(ways: list[str], names: list[str]) -> int | None:
    """The office in the user's city: "New York office", "NYC", "New York, NY (HQ)" for "New York, NY"."""
    for w in ways:
        city, _, rest = (p.strip().lower() for p in w.partition(","))
        rest = rest.split(",")[0].strip()
        long = details.STATES.get(rest, "").replace("_", " ") or rest
        state = "|".join(re.escape(x) for x in {rest, long, *(k for k, v in details.STATES.items() if v.replace("_", " ") == long)} if x) or "$^"
        rx = re.compile(rf"\W*(?:the |our )?(?:{re.escape(city)}|{_SHORT.get(city, '$^')}){_OFFICE.format(state=state)}", re.I)
        hits = [i for i, n in enumerate(names) if rx.fullmatch(n.strip())]
        if len(hits) == 1:
            return hits[0]
    return None


_CITIES = {"nyc": "ny", "new york city": "ny", "manhattan": "ny", "brooklyn": "ny", "queens": "ny", "long island city": "ny", "jersey city": "nj", "newark": "nj", "hoboken": "nj",
           "princeton": "nj", "indianapolis": "in", "west lafayette": "in", "fort wayne": "in", "south bend": "in"}  # fmt: skip
_AT_HOME = re.compile(r"\b(?:current\w*|live|living|reside\w*|residen\w+|school|campus|university|born|permanent address)\b", re.I)


def state_of(name: str) -> str:
    """ "Jersey City, NJ" and "New Jersey" are "nj", "NYC office" is "ny", "Indiana, PA" is "pa". "" for what names no state."""
    parts = [re.sub(r"\b(?:the|our|offices?|hq|headquarters?|metro|area|hybrid|on-?site)\b", "", p, flags=re.I).strip(" .*") for p in re.split(r"[,()/|;]|\s[-\u2013\u2014]\s", name)]
    long = {v.replace("_", " "): k for k, v in details.STATES.items()}
    for p in reversed(parts):
        if re.fullmatch(r"[A-Z]{2}", p) and p.lower() in details.STATES:
            return p.lower()
        if p.lower() in long:
            return long[p.lower()]
    return next((_CITIES[p.lower()] for p in parts if p.lower() in _CITIES), "")


def offices_in(states: str, label: str, names: list[str]) -> list[int]:
    """The offices in these states ("New York, New Jersey, Indiana"), in the order of the states. Not for where they live."""
    mine = [s for p in re.split(r"[,;|]| and ", states) if (s := state_of(p.strip()))]
    at = [state_of(n) for n in names]
    if len(names) < 2 or _AT_HOME.search(label) or not wants_office(label) and 2 * sum(bool(s) for s in at) < len(names):
        return []
    return [i for s in mine for i, x in enumerate(at) if x == s]


def by_meaning(label: str, ways: list[str], names: list[str], known: dict[str, str]) -> int | None:
    """The choice for an answer that stands in none of them word for word."""
    if not names or not ways:
        return None
    kind, value = details.topic_of(label) or details.kind_of(label), ways[0].strip().lower()
    if kind in ("graduation date", "start date"):
        if kind == "start date" and any(re.search(r"\d{4}.*[-\u2013].*\d{4}", n) for n in names):
            return None  # whole periods to choose from, not a day to begin
        return next((i for i in (_date(ways, names), _month_alone(ways, names)) if i is not None), None)
    if wants_office(label) and re.match(r"[^,]+, ?\w", ways[0]):
        if (i := office(ways, names)) is not None:
            return i
    if re.search(r"\bgpa\b", label, re.I) and re.fullmatch(r"\d\.\d+", value):
        of_four = [i for i, n in enumerate(names) if (m := re.match(r"\W*(\d\.\d+) ?(?:out of|/|on a) ?4(?:\.0+)?\b", n, re.I)) and float(m[1]) == float(value)]
        if len(of_four) == 1:
            return of_four[0]  # "3.8 out of 4.0", beside "3.8 out of 5.0"
    if kind == "gpa":
        return _number(value, names)
    if (i := _law(label, known, names)) is not None:
        return i
    if value in ("yes", "no"):
        return _sentence(value, names)
    if kind == "how heard":
        mine = [i for i, n in enumerate(names) if value and n.lower().startswith(value)]
        return next((i for i in mine if re.search(r"\bjobs?\b", names[i], re.I)), None)
    return _country(label, known, names)


def by_what_they_are(label: str, names: list[str], known: dict[str, str]) -> int | None:
    """ "Citizenship status", "Work authorization": no answer in the file goes by that name, but one choice follows from what is in it."""
    if len(names) == 1:  # "Confirm the season you are applying for": Summer 2027, and nothing else; what agrees to something is the user's
        return None if re.search(r"\b(?:agree\w*|acknowledg\w*|confirm\w*|consent|accept|yes|understand|certify|i)\b", names[0], re.I) else 0
    if wants_office(label) and (i := office(details.ways(known.get("preferred work location", "")), names)) is not None:
        return i
    return _law(label, known, names)


_NO_QUESTION = re.compile(r"\W*(?:please )?(?:check|select|choose|tick|pick|mark) (?:only )?(?:one|an option|the (?:box|option)|1)\b(?: (?:of|from) the (?:boxes|options|following|choices))?(?: (?:boxes|options))?(?: (?:below|that applies(?: to you)?))?\W*", re.I)


def says_itself(label: str, names: list[str]) -> str:
    """ "Please check one of the boxes below": only its choices say what it asks."""
    if len(names) < 2 or _NO_QUESTION.fullmatch(label) is None:
        return ""
    said = " ".join(names)
    return next((q for q, rx in (("Disability status", r"\bdisabilit(?:y|ies)\b"), ("Veteran status", r"\bveterans?\b")) if re.search(rx, said, re.I)), "")


def plain_question(label: str) -> str:
    """ "2) Are you Hispanic or Latino? - A person of Mexican, Puerto Rican ... origin": the question without its number and
    without what explains its words. "" when there is nothing to leave out."""
    text = " ".join(label.split())
    bare = re.sub(r"^\(?(?:\d{1,2}|[a-z])[).:]\s+", "", text, flags=re.I)
    if m := re.match(r"([^?]{8,}\?)\W*\s(?:[-\u2013\u2014(]|note\b|a person\b)", bare, re.I):
        bare = m[1]
    return bare if bare != text else ""


def yes_or_no(label: str, known: dict[str, str]) -> list[str]:
    """ "Are you an active, reserve, retired or separated veteran?" may be answered with "No" alone, and the user's own words
    for it, "I am not a protected veteran", are none of its choices."""
    if not re.search(r"\bare you\b.*\bveteran\b", label, re.I) or re.search(r"\bprotected\b", label, re.I):
        return []
    served = details.value_for("Have you ever served in the U.S. armed forces?", known)
    return ["No"] if re.match(r"no\b", served, re.I) else []
