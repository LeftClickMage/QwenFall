"""The user's own jobs for the "Work History" of an application: a text file that they write, my-jobs.txt in the data
folder (~/.qwenfall). Each job begins with "Job title:"; the lines under "Description:" are its description. Only code
reads it; no model and no log gets it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from .details import STATES, clean_label, date_part

FILE = "my-jobs.txt"
_NAMES = {
    "job title": "title", "title": "title", "position": "title", "company": "company", "company name": "company", "employer": "company",
    "start": "start", "start date": "start", "from": "start", "end": "end", "end date": "end", "to": "end", "city": "city", "state": "state",
    "country": "country", "description": "description",
}  # fmt: skip
_NOW = re.compile(r"\W*(?:present|current(?:ly)?|now|today|ongoing)\W*", re.I)


@dataclass
class Job:
    title: str = ""
    company: str = ""
    start: str = ""
    end: str = ""
    city: str = ""
    state: str = ""
    country: str = ""
    description: str = ""

    @property
    def current(self) -> bool:
        return _NOW.fullmatch(self.end) is not None

    @property
    def name(self) -> str:
        return " at ".join(x for x in (self.title, self.company) if x)

    @property
    def key(self) -> tuple[str, ...]:
        return plain(self.company), plain(self.title), when(self.start), when(self.end)


def plain(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", s.lower())


def when(said: str) -> str:
    """ "2024-06" for "Jun 2024", "now" for "Present"; "" when it is no month of a year."""
    if _NOW.fullmatch(said):
        return "now"
    year, month = date_part(said, "year"), date_part(said, "month")
    return f"{year}-{month}" if year and month else ""


def read(text: str) -> list[Job]:
    out: list[Job] = []
    into = False  # in the lines of a description
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("#"):
            continue
        q, colon, a = line.partition(":")
        name = _NAMES.get(q.strip().lower(), "") if colon else ""
        if into and name != "title":  # "To: ..." may stand in a description, "Job title:" begins the next one
            if line:
                out[-1].description = f"{out[-1].description}\n{line}".strip()
            continue
        into = False
        if not name:
            continue
        if name == "title" or not out:
            out.append(Job())
        setattr(out[-1], name, a.strip())
        into = name == "description"
    return [j for j in out if j.title and j.company]


def lacks(job: Job) -> str:
    """What no form can do without."""
    return next((said for said, there in (("a start month and year", when(job.start) not in ("", "now")), ("an end month and year, or Present", when(job.end) != "")) if not there), "")


def load(data_dir: str) -> list[Job]:
    if not data_dir:
        return []
    try:
        file = Path(data_dir) / FILE
        if file.is_file() and file.stat().st_size < 200_000:
            return read(file.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        pass
    return []


_BOXES = [
    ("company", r"(?:company|employer|organi[sz]ation|business)(?:'s)?(?: name)?|name of (?:the )?(?:company|employer|organi[sz]ation)"),
    ("title", r"(?:job |position |your )?title|position(?: held)?|role"),
    ("city", r"(?:company |employer |job )?(?:city|town)"),
    ("state", r"(?:company |employer |job )?(?:state|province|region)(?: ?(?:/|or) ?(?:state|province|region))*"),
    ("country", r"(?:company |employer |job )?country(?: ?(?:/|or) ?region)?"),
    ("description", r"(?:job |role |work |position )?(?:description|duties|responsibilities|summary)(?:(?: ?(?:/|&|and|of) ?)(?:job |the )?(?:description|duties|responsibilities|accomplishments|work|job|role))*"),
    ("current", r"current(?:ly)?(?: (?:job|position|employer|role))?|present|(?:i )?(?:am )?(?:still |currently )?(?:work(?:ing)?|employed)(?: here| there| in this role)?(?: currently| now)?|this is my current (?:job|position|role|employer)"),
]  # fmt: skip


def asked(label: str) -> str:
    """Which of these a box of the form for one job wants: "company", "start | year"; "" when it is none."""
    label = clean_label(label).strip()
    # "Work History: City", as the box is called under a heading.
    said = re.sub(r"\s*\((?:year|month|day)\)$", "", label.rsplit(": ", 1)[-1], flags=re.I).strip(" *:").lower()
    if m := re.match(r"(?:job )?(start|end|from|to)(?: date)?\b", said):
        return "start" if m[1] in ("start", "from") else "end"
    return next((k for k, rx in _BOXES if re.fullmatch(rx, said)), "")


def ways(job: Job, what: str, part: str = "") -> list[str]:
    """The ways to write it. `part`: "year" or "month" of a date."""
    if what in ("start", "end"):
        said = getattr(job, what)
        if not when(said) or when(said) == "now":
            return []
        year, month = date_part(said, "year"), date_part(said, "month")
        if part == "year":
            return [year]
        full = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"][int(month) - 1]
        if part == "month":
            return list(dict.fromkeys([full, full[:3], month, str(int(month))]))
        return [f"{month}/{year}", f"{full} {year}", f"{year}-{month}"]
    said = getattr(job, what, "")
    if not said:
        return []
    if what == "state":
        short = next((k for k, v in STATES.items() if said.lower() in (k.lower(), v.replace("_", " ").lower())), "")
        return list(dict.fromkeys([said, *([STATES[short].replace("_", " ").title(), short.upper()] if short else [])]))
    if what == "country" and re.fullmatch(r"(?:the )?(?:u\.?s\.?a?\.?|united states(?: of america)?)", said, re.I):
        return ["United States", "United States of America", "USA", "US"]
    return [said]
