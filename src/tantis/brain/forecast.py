"""The weather of another day than today. Google's card, all that its page says without scripts, holds today alone, and the
results under it are of other towns: "what's the weather tomorrow" found nothing (28 December). The card does name the town,
and the National Weather Service, a public office, has the days to come for it in words, free and without a key. Places in
the United States only; for others there is no text, and the result page is used as before."""

from __future__ import annotations

import re
from datetime import date, timedelta
from urllib.parse import quote

from . import text_lists

URL = "https://forecast.weather.gov/zipcity.php?inputstring="
_DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
_ASKS = re.compile(r"\b(?:weather|forecast|temperature|rain\w*|snow\w*|umbrella|jacket|degrees|hot|cold|warm|sunny|windy|storm\w*)\b", re.I)
_LATER = re.compile(r"\b(?:tomorrow|weekend|(?:this|next|coming|rest of the) week|(?:mon|tues|wednes|thurs|fri|satur|sun)days?|(?:next|coming) (?:few|\w+) days|\d+[- ]days?)\b", re.I)
# "Springfield, IL 62701 / Weather", "Chicago, IL": how the card names the town.
_PLACE = re.compile(r"([A-Z][\w .'’-]{1,40}, [A-Z]{2})(?: (\d{5}))?(?: / Weather)?")


def wanted(question: str) -> bool:
    return bool(_ASKS.search(question) and _LATER.search(question))


def place(lines: list[str]) -> str:
    """The town of the weather card at the top of the result page: its zip code, else "Chicago, IL"."""
    if not any("°" in t for t in lines[:12]):
        return ""
    for t in lines[:4]:
        if m := _PLACE.fullmatch(t):
            return m[2] or m[1]
    return ""


def _which(question: str, today: date) -> list[str] | None:
    """The days asked for, by name; None for all of them."""
    q = question.lower()
    days = [d for d in _DAYS if re.search(rf"\b{d.lower()}s?\b", q)]
    if "tomorrow" in q:
        after = 2 if "day after tomorrow" in q else 1
        days.append(_DAYS[(today + timedelta(days=after)).weekday()])
    if "weekend" in q:
        days += ["Saturday", "Sunday"]
    return days or None


def text(page_html: str, url: str, question: str, today: date) -> str:
    """The forecast's own sentences for the days asked for; "" when the page has none."""
    pieces = [" ".join(t.split()) for t, _ in text_lists.read(page_html, url).pieces]
    at = next((i for i, t in enumerate(pieces) if t == "Detailed Forecast"), None)
    if at is None:
        return ""
    town = next((" ".join(t.split()) for t in re.findall(r"CityName=([\w+%.'-]+)", url)), "").replace("+", " ")
    days, rows, seen = _which(question, today), [], 0
    for name, said in zip(pieces[at + 1 :], pieces[at + 2 :]):
        day = name.removesuffix(" Night")
        if day not in _DAYS or not said.endswith("."):
            continue
        seen += 1
        # A week on, the same name comes again: only the next one is meant.
        if (days is None or day in days) and not any(r.startswith(f"{name}: ") for r in rows):
            rows.append(f"{name}: {said}")
    return "\n".join([f"Forecast{' for ' + town if town else ''} (National Weather Service)", *rows]) if rows and seen >= 2 else ""


async def fetch(get, where: str, question: str, today: date) -> tuple[str, str]:
    """(the text, its address) by `get(url)` -> (page, address, how); ("", "") when it has no such place."""
    page_html, at, how = await get(URL + quote(where))
    return (said, at) if how == "ok" and (said := text(page_html, at, question, today)) else ("", "")
