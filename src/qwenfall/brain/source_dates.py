"""How old a source is, whether it is a rumour, and whether it is about the thing itself.

26 December: a note on the "new iPhone 18 Pro Max", which was on sale, called it "upcoming". The sources were days old, so age
alone was not it: they were rumours about its sisters (iPhone 18, 18e, Air 2), and the shop's own page counted for nothing.

  published(texts, today, url, snippet)  the date an article was written, or None; never one out of its running text
  is_rumour(text)                        leaks, "is expected to", "upcoming"
  other_model(text, subject)             it speaks of the iPhone 18e, and the iPhone 18 Pro Max was asked for
  out_since(source, today, subject)      it can be bought or was released: the date, `today` when no date is given, else None
  rank(sources, today, subject)          for a thing that changes: itself, facts and the newest first; else as they came
  better_query(subject, today)           words to add to the search, "" for none
  prompt_note(sources, today, subject)   what the model that writes has to know of all this
  stale_words(summary, sources, ...)     "upcoming" in the finished text, where the sources or the calendar say otherwise

A source is anything with `title` and `url`; `quotes`, `texts`, `snippet` and `date` are used where it has them.
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from urllib.parse import unquote, urlsplit

_MONTHS = {m[:3]: i for i, m in enumerate("january february march april may june july august september october november december".split(), 1)}
_MONTH = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
_AGO = {"second": 0, "sec": 0, "minute": 0, "min": 0, "hour": 0, "hr": 0, "day": 1, "week": 7, "wk": 7, "month": 30, "mo": 30, "year": 365, "yr": 365}
_DATE = re.compile(
    rf"\b(?P<m1>{_MONTH})\.?\s+(?P<d1>\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(?P<y1>(?:19|20)\d\d))?\b"
    rf"|\b(?P<d2>\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?(?P<m2>{_MONTH})\.?,?(?:\s+(?P<y2>(?:19|20)\d\d))?\b"
    r"|\b(?P<y3>(?:19|20)\d\d)[-/.](?P<m3>\d{1,2})[-/.](?P<d3>\d{1,2})(?!\d)"
    r"|\b(?P<a4>\d{1,2})(?P<sep>[/.])(?P<b4>\d{1,2})(?P=sep)(?P<y4>(?:19|20)\d\d)\b"
    r"|\b(?P<n>\d{1,3}|an?|one|two|three)\s*(?P<unit>seconds?|secs?|minutes?|mins?|hours?|hrs?|days?|weeks?|wks?|months?|mos?|years?|yrs?)\s+ago\b"
    r"|\b(?P<now>yesterday|today|just now)\b",
    re.I,
)
_WHEN = r"(?:(?:first|originally|last|article|story|page)\s+)?(?:published|updated|posted|modified|reviewed|edited|written|revised|created|date\s+published|publication\s+date|last\s+update)"
_LABEL = re.compile(rf"\b{_WHEN}\b[\s:|\u2013\u2014-]*(?:(?:on|at|by|in)\b[\s:]*)?$", re.I)
_LABELLED = re.compile(rf"^\W*(?:by\s.{{2,60}}?\W+)?{_WHEN}\b.{{0,30}}$", re.I)
# What may stand beside the date of a byline.
_BYLINE = re.compile(
    rf"\b{_WHEN}\b|\b(?:mon|tues?|wed(?:nes)?|thu(?:rs)?|fri|sat(?:ur)?|sun)(?:day)?\b|\b\d{{1,2}}[:.]\d\d(?:[:.]\d\d)?\b|\b[ap]\.?m\b\.?|\b(?:[ECMP][SD]?T|GMT|UTC|BST|CET|IST)\b"
    r"|\b\d+\s*(?:min(?:ute)?s?)\s*(?:read)?\b|\b(?:read|news|date|article|on|at|in)\b|\bby\s+[^,|\u2022\u00b7]{2,60}|[+-]\d\d:?\d\d",
    re.I,
)
_RUNS_ON = re.compile(r"(?:\b(?:on|in|from|since|until|till|of|to|the|was|were|is|and|or|before|after|for|between|around|about|by|as|late|early|than)|[,(\u201c])$", re.I)
_OTHER_DAY = re.compile(r"\b(?:releas\w+|launch\w*|availab\w+|on sale|ships?|shipping|pre-?orders?|born|died|birth\w*|founded|expir\w+|deadline|due|event|starts?|ends?|effect(?:ive)?|in stores|opens?|copyright|joined|member since)\b|\u00a9", re.I)


def _day(y: int, m: int, d: int) -> date | None:
    try:
        return date(y, m, d)
    except ValueError:
        return None


def _date_of(m: re.Match, today: date) -> date | None:
    """None for a day that is still to come, or that no website is as old as."""
    g, day = m.groupdict(), None
    if g["m1"] or g["m2"]:
        month, d, y = _MONTHS[(g["m1"] or g["m2"]).lower()[:3]], int(g["d1"] or g["d2"]), g["y1"] or g["y2"]
        day = _day(int(y) if y else today.year, month, d)
        if day and not y and day > today + timedelta(1):  # "Dec 28", read in January
            day = _day(today.year - 1, month, d)
    elif g["y3"]:
        day = _day(int(g["y3"]), int(g["m3"]), int(g["d3"]))
    elif g["y4"]:
        a, b, y = int(g["a4"]), int(g["b4"]), int(g["y4"])
        day = _day(y, b, a) if g["sep"] == "." or a > 12 else _day(y, a, b)
    elif g["unit"]:
        n = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3}.get(g["n"].lower()) or int(g["n"])
        day = today - timedelta(n * _AGO[g["unit"].lower().rstrip("s") or "s"])
    elif g["now"]:
        day = today - timedelta(g["now"].lower() == "yesterday")
    return day if day and date(1995, 1, 1) <= day <= today + timedelta(1) else None


def _in_address(url: str, today: date) -> tuple[date | None, bool]:
    """(date, it names the day): ".../2026/12/24/leak", ".../2026/dec/24/", "...-2026-12-24", ".../2026/12/"."""
    path = unquote(urlsplit(url).path).lower()
    m = re.search(rf"(?<!\d)((?:19|20)\d\d)[/_-](\d{{1,2}}|{_MONTH})(?:[/_-](\d{{1,2}}))?(?![\w])", path) or re.search(r"(?<!\d)(20\d\d)([01]\d)([0-3]\d)(?!\d)", path)
    if not m:
        return None, False
    month = int(m[2]) if m[2].isdigit() else _MONTHS[m[2][:3]]
    day = _day(int(m[1]), month, int(m[3] or 1))
    return (day, bool(m[3])) if day and date(1995, 1, 1) <= day <= today + timedelta(1) else (None, False)


def _bylines(texts: list[str], today: date) -> tuple[list[date], list[date]]:
    """(those that are called the date of the article, those that stand alone near its top)."""
    said, called, alone, near = [" ".join(t.split()) for t in texts], [], [], None
    for i, line in enumerate(said[:400]):
        if not line or len(line) > 170 or not (m := _DATE.search(line)) or (day := _date_of(m, today)) is None:
            continue
        before, after = said[i - 1] if i else "", said[i + 1] if i + 1 < len(said) else ""
        if _LABEL.search(line[: m.start()]) and (len(line) < 60 or _LABELLED.match(line[: m.start()])) or not line[: m.start()].strip(" :|-") and _LABEL.search(before) and len(before) < 60:
            if near is None or i - near <= 4:  # "Published ...", and "Updated ..." beside it; not those of the articles below
                called.append(day)
                near = i
            continue
        rest = re.sub(r"[\W\d_]+", " ", _BYLINE.sub(" ", _DATE.sub(" ", line))).split()
        if i > 80 or len(rest) > 5 or _OTHER_DAY.search(line) or _OTHER_DAY.search(before[-40:]) and len(before) < 60:
            continue
        if not line[: m.start()].strip() and _RUNS_ON.search(before) or re.match(r"[,.;)]|(?!by\b|at\b|in\b|min)[a-z]", after) and line.endswith(m[0]):
            continue  # a link in the middle of a sentence
        if m["now"] and rest:
            continue
        alone.append(day)
    return called, alone


def published(texts: list[str], today: date, url: str = "", snippet: str = "") -> date | None:
    """When it was written, or brought up to date."""
    called, alone = _bylines(texts, today)
    linked, exact = _in_address(url, today)
    if called and not (linked and max(called) < linked):
        return max(called)
    if linked and exact:
        return linked
    if (m := _DATE.match(" ".join(snippet.split()))) and (day := _date_of(m, today)):  # "Dec 24, 2026 — A leaked photo ..."
        return day
    fits = [d for d in alone if not linked or d >= linked]
    # A newspaper has the day of today over its name.
    return next((d for d in fits if d != today), None) or (fits[0] if fits else None) or linked


# ------------------------------------------------------------------------------------------------ rumour or fact
_RUMOUR = re.compile(
    r"\brumou?r(?:s|ed)?\b|\bleakers?\b|\btipsters?\b|\b(?:new|latest|recent|big|another|fresh|alleged|massive)\s+leaks?\b|\bleaks?\s+(?:shows?|suggests?|reveals?|points?|claims?|hints?|says?|indicates?|confirms?)\b"
    r"|\bleaked\s+(?:\w+\s+){0,3}?(?:images?|photos?|designs?|renders?|specs?|details|dumm(?:y|ies)|info\w*|documents?|cases?|date|online|by|on|ahead)\b|\b(?:design|specs?|launch|price|camera|date|online)\s+leaked\b"
    r"|\breportedly\b|\ballegedly\b|\bupcoming\b|\bdummy\s+(?:unit|model)s?\b|\b(?:is|are|was|were|be|widely|also)\s+(?:\w+ly\s+)?(?:expected|tipped|rumou?red|said|slated|set)\s+to\b|\bexpected\s+to\s+(?:get|feature|launch|come|arrive|debut|be\s+(?:released|announced|unveiled|launched))\b"
    r"|\bwhat\s+to\s+expect\b|\b(?:everything|all|what)\s+we\s+know\s+so\s+far\b|\byet\s+to\s+be\s+(?:announced|released|confirmed)\b|\bahead\s+of\s+(?:its|the|their)\s+(?:launch|release|debut)\b",
    re.I,
)


def is_rumour(text: str) -> bool:
    return bool(_RUMOUR.search(text))


_MORE = "pro max plus ultra mini air lite se fe fold flip slim xl duo elite".split()
_MODEL = re.compile(rf"\b(?P<line>[a-z][a-z-]*[a-z])[\s-]+(?P<n>[a-z]?\d+(?:\.\d+)?)(?P<e>e|a|s|x|t)?(?![\d%\w])(?P<more>(?:[\s-]+(?:{'|'.join(_MORE)})\b)*)", re.I)
# "World War 2" has a number and gets no successor.
_NO_MODEL = re.compile(
    r"(?:war|apollo|chapter|symphony|grade|part|figure|level|step|type|class|top|article|amendment|psalms?|vitamin|omega|area|route|page|question|problem|section|unit|day|number|no|carbon|uranium|week|book|act|lecture|title|formula|age|in|of|the|and|for|to|at|by|than|about"
    r"|covid|formula|sonata|opus|verse|room|gate|highway|interstate|channel|lesson|exercise|" + _MONTH + r")$", re.I)  # fmt: skip


def _models(text: str) -> list[tuple[str, frozenset]]:
    text = re.sub(r"[\u2010-\u2015+]", " ", text)
    return [
        (f"{m['line'].lower()} {m['n']}", frozenset([*m["more"].lower().replace("-", " ").split(), *([m["e"].lower()] if m["e"] else [])]))
        for m in _MODEL.finditer(text)
        if not _NO_MODEL.match(m["line"])
    ]


def other_model(text: str, subject: str) -> bool:
    """Only a sister of the thing is named. "iPhone 18 Pro" passes for the Pro Max: they share their pages."""
    if not (mine := _models(subject)):
        return False
    name, more = mine[0]
    family = [m for n, m in _models(text) if n == name]
    if not family:  # "the iPhone Air 2", "iPhone 17"
        line = name.split()[0]
        return any(n.split()[0] == line for n, _ in _models(text)) or bool(re.search(rf"\b{re.escape(line)}\s+(?:{'|'.join(_MORE)})\s+\d", text, re.I))
    whole = " ".join(w for w in _MORE if w in more)
    if whole and re.search(rf"\b{re.escape(name)}\b.{{0,40}}\b{whole}\b", text, re.I):
        return False  # "iPhone 18 Pro and Pro Max"
    return not any(m & more if more else not m for m in family)


_SHOP = re.compile(r"/(?:shop|store|buy|product|products|dp|p)(?:[/-]|$)|/buy-", re.I)
_NOT_YET = re.compile(r"\b(?:pre-?orders?|coming soon|notify me|not yet|sign up to|wait\s?list)\b", re.I)
_OUT = re.compile(
    r"\b(?:is|are)\s+(?:now\s+|already\s+)?(?:available|on\s+sale|out)\s+(?:now|today|in\s+stores|worldwide|to\s+(?:buy|order))\b|\bnow\s+(?:available|on\s+sale|shipping|out)\b|\b(?:went|gone|been)\s+on\s+sale\b|\b(?:was|were|has\s+been|have\s+been)\s+(?:officially\s+)?(?:released|launched)\b"
    r"|\bin\s+stock\b|\badd\s+to\s+(?:cart|bag)\b|\breviewed\b|\breview:|\breview$|\bafter\s+(?:a|two|three|\d+)\s+(?:weeks?|months?)\s+(?:with|of\s+(?:using|testing))\b",
    re.I,
)
_SINCE = re.compile(
    r"\b(?:released|launched|came\s+out|on\s+sale|available|release\s+date|launch\s+date|general\s+availability|in\s+stores)\b[\s:]*(?:(?:on|since|from|starting|beginning|worldwide|as|of|was|is|it|in)\s+){0,3}(?:(?:mon|tues|wednes|thurs|fri|satur|sun)day,?\s+)?$",
    re.I,
)


def _said(source) -> list[str]:
    return [t for t in (*(getattr(source, "quotes", None) or ()), *(getattr(source, "texts", None) or ()), getattr(source, "snippet", "") or "") if t]


def _written(source, today: date) -> date | None:
    return getattr(source, "date", None) or published(list(getattr(source, "texts", None) or ()), today, source.url, getattr(source, "snippet", "") or "")


def _about_another(source, subject: str) -> bool:
    if other_model(source.title, subject):
        return True
    slug = urlsplit(source.url).path.replace("-", " ").replace("/", " / ")
    return not _models(source.title) and other_model(slug, subject)


def out_since(source, today: date, subject: str = "") -> date | None:
    """The page sells the thing or says that it has come out: since when, `today` when that is not said; else None."""
    said, whole = _said(source), " ".join(_said(source))
    if subject and _about_another(source, subject):
        return None
    found = None
    for text in [source.title, *said]:
        if subject and other_model(text, subject):
            continue
        for m in _DATE.finditer(text):
            if not m["now"] and _SINCE.search(text[: m.start()]) and (m["y1"] or m["y2"] or m["y3"] or m["y4"]) and not is_rumour(text[: m.end()][-160:]) and (day := _date_of(m, today)) and day <= today:
                found = min(found or day, day)
        if not found and _OUT.search(text) and not is_rumour(text) and not _NOT_YET.search(text):
            found = today
    if found is None and _SHOP.search(urlsplit(source.url).path) and not _NOT_YET.search(f"{source.title} {whole}") and not is_rumour(source.title):
        found = today
    return found


# --------------------------------------------------------------------------------------------- what changes with time
_CHANGES = re.compile(
    r"\b(?:new|newest|latest|current(?:ly)?|recent(?:ly)?|today|now|this\s+(?:year|month|week|season)|news|update[sd]?|version|release[sd]?|price|prices|ceo|president|prime\s+minister|governor|mayor|senator|elections?|candidate|bill|laws?(?!\s+(?:school|firm|degree))|tariffs?|ban|lawsuit|trial|war\s+in"
    r"|season|playoffs?|champions?(?:hip)?|world\s+cup|olympics|super\s+bowl|draft|tour|stock|earnings|layoffs|phones?|laptops?|consoles?|iphone|ipad|macbook|galaxy|pixel|playstation|xbox|chatgpt|android|ios|macos|windows|tesla|model\s+[sy3x]|startup|trailer|upcoming|rumou?rs?|leaks?)\b", re.I)  # fmt: skip
_STAYS = re.compile(r"\b(?:\w+'s\s+(?:\w+\s+)?laws?|laws?\s+of|history\s+of|theor(?:y|em)|(?:electric|alternating|direct|ocean)\s+currents?|(?:world|civil|cold)\s+war)\b", re.I)
_PLACE = re.compile(r"\bnew\s+(?:york|zealand|orleans|testament|deal|jersey|mexico|england|guinea|hampshire|delhi)\b", re.I)
_WANTS_RUMOURS = re.compile(r"\b(?:upcoming|rumou?r\w*|leak\w*|expected|next|future|unreleased|coming)\b", re.I)


def changes(subject: str, today: date) -> bool:
    """What is true of it depends on the day: a product, a version, an office, an election, or anything "new"."""
    years = [int(y) for y in re.findall(r"\b((?:1\d|20)\d\d)s?\b", subject)]
    if years and max(years) < today.year - 1:
        return False  # "the 2008 financial crisis"
    if _STAYS.search(subject) and not re.search(r"\b(?:newest|latest|recent)\b", subject, re.I):
        return False
    plain = _PLACE.sub(" ", subject)
    return bool(years and max(years) >= today.year - 1 or _CHANGES.search(plain) or _models(plain))


def rank(sources: list, today: date, subject: str, current: bool | None = None) -> list:
    """`current`: said by who knows better, as for a person ("Jane Doe" looks like "Civil War")."""
    if not (changes(subject, today) if current is None else current):
        return list(sources)
    rumours = bool(_WANTS_RUMOURS.search(subject))

    def key(source):
        out, day = out_since(source, today, subject), _written(source, today)
        rumour = not rumours and not out and is_rumour(" ".join([source.title, re.sub(r"[-/_]", " ", urlsplit(source.url).path), *_said(source)[:3]]))
        age = 200 if day is None else (today - day).days  # without a date: behind those of this half year
        return _about_another(source, subject), rumour, not out, age

    return sorted(sources, key=key)


def better_query(subject: str, today: date) -> str:
    """No filter for the past month: on 26 December that would have brought up more of the rumours."""
    if not changes(subject, today) or _WANTS_RUMOURS.search(subject):
        return ""
    low = subject.lower()
    if _models(subject) and re.search(rf"\b(?:{'|'.join(_MORE)}|phone|iphone|ipad|galaxy|pixel|watch|macbook|console|playstation|xbox|switch|camera|laptop|headphones)\b", low):
        # One thing about it was asked for: no more words.
        return "" if re.search(r"\b(?:price|cost|camera|battery|review|specs?|colou?rs?|screen|size|vs|versus|compare\w*|release|problems?|issues?)\b", low) else "specs release date"
    if re.search(r"\b20\d\d\b", low) or re.search(r"\b(?:today|latest|this\s+(?:week|month))\b", low):
        return ""
    return "latest" if today.month < 3 else str(today.year)  # in January, "2027" would leave out all of December


# ---------------------------------------------------------------------------------------------- for who writes it up
def _long(day: date) -> str:
    return f"{day:%B} {day.day}, {day.year}"


def _host(source) -> str:
    return (urlsplit(source.url).hostname or source.title).removeprefix("www.")


def _outs(sources: list, today: date, subject: str) -> list[tuple[date, object]]:
    return sorted(((day, s) for s in sources if (day := out_since(s, today, subject))), key=lambda row: row[0])


def prompt_note(sources: list, today: date, subject: str = "") -> str:
    lines, what = [f"Today is {_long(today)}. When the sources were written:"], subject or "the subject"
    for s in sources:
        day = _written(s, today)
        kind = (
            f"not about {what} itself, but about another model" if subject and _about_another(s, subject)
            else "shows that it is out already" if out_since(s, today, subject)
            else "rumours and expectations" if is_rumour(" ".join([s.title, *_said(s)[:3]]))
            else ""
        )  # fmt: skip
        lines.append(f"- {_host(s)}: {_long(day) if day else 'date not known'}{f' ({kind})' if kind else ''}")
    if outs := _outs(sources, today, subject):
        dated = [d for d, _ in outs if d < today]
        lines.append(f"{what} is out{f', since {_long(dated[0])}' if dated else ''} ({_host(outs[0][1])}). Never call it upcoming or expected.")
    else:
        lines.append("What an article expected is not still to come when its day has passed. If a newer source says that it is out, write that it is out, with the date. If none does, write what the articles expected and of which month they are, as in \"In March 2026, articles expected ...\".")
    if subject and any(_about_another(s, subject) for s in sources):
        lines.append(f"Say nothing of {what} that a source says of another model.")
    return "\n".join(lines)


_STILL = re.compile(
    r"\bupcoming\b|\bforthcoming\b|\bsoon[\s-]to[\s-]be\b|\b(?:is|are)\s+(?:\w+ly\s+)?(?:expected|rumou?red|set|slated|tipped|said|scheduled|due)\s+to\b|\bexpected\s+(?:to|in|on)\b|\bwill\s+(?:\w+ly\s+)?(?:be\s+(?:released|launched|available|announced|unveiled|introduced|on\s+sale)|launch|debut|arrive|come\s+out|go\s+on\s+sale|feature|have|include|get)\b"
    r"|\bhas(?:n't| not)\s+(?:yet\s+)?(?:been\s+)?(?:released|launched|come\s+out|announced)\b|\byet\s+to\s+(?:be|come|launch)\b|\bcoming\s+soon\b",
    re.I,
)
_SOME_DAY = re.compile(rf"\b(?:(?P<m>{_MONTH})\.?\s+|(?:(?P<s>spring|summer|fall|autumn|winter|early|mid|late)[\s-]+(?:of\s+)?|in\s+|by\s+))(?P<y>20\d\d)\b", re.I)
_REPORTS = re.compile(r"\b(?:in|from|of)\s+(?:early\s+|mid\s+|late\s+)?(?:" + _MONTH + r"\s+)?20\d\d,?\s+(?:\w+\s+){0,3}(?:articles?|reports?|rumou?rs?|sources?|leaks?)\b|\b(?:articles?|reports?|rumou?rs?)\s+(?:from|of|in)\s+(?:" + _MONTH + r"\s+)?20\d\d\b", re.I)


def _passed(sentence: str, today: date) -> bool:
    """It speaks of a day that has gone by as one to come."""
    for m in _DATE.finditer(sentence):
        if (m["y1"] or m["y2"] or m["y3"] or m["y4"]) and (day := _date_of(m, today)) and day < today:
            return True
    for m in _SOME_DAY.finditer(sentence):
        year = int(m["y"])
        month = _MONTHS[m["m"].lower()[:3]] if m["m"] else {"early": 4, "spring": 6, "mid": 8, "summer": 9}.get((m["s"] or "").lower(), 12)
        if (year, month) < (today.year, today.month):
            return True
    return False


def stale_words(summary: str, sources: list, today: date, subject: str = "") -> list[str]:
    """The words, as they stand there, that tell of something as still to come. "In March 2026, reports expected ..." is right."""
    out = bool(_outs(sources, today, subject))
    days = [d for s in sources if (d := _written(s, today))]
    old = bool(days) and len(days) == len(sources) and (today - max(days)).days > 365  # nobody has said so for a year
    found = []
    for sentence in re.split(r"(?<=[.!?])\s+(?=[\"\u201cA-Z\d-])|\n", summary):
        if _REPORTS.search(sentence) or subject and other_model(sentence, subject):
            continue
        if (m := _STILL.search(sentence)) and (out or old or _passed(sentence, today)):
            found += [w[0] for w in _STILL.finditer(sentence)] or [m[0]]
    return list(dict.fromkeys(found))
