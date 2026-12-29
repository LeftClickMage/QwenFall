"""A Hidden Lookup about one thing that has a name: only what the web says of that thing counts.

28 December: for "How much does the Teris 26ft (8m) manual telescopic crane cost" Google's page had ten offers of building cranes
("an average price of $9,850") and not one line about this one; DuckDuckGo had its price on the first. lookup.py reads Google's
page for a fact and does not ask whose price it is, so a wrong one would have been told as that of the thing in the video.

  keys(name)     what a line has to have to be about it: the maker and the model, not "26ft" or "crane"
  about(lines)   the lines that name it, with those right under them
"""

from __future__ import annotations

import asyncio
import contextlib
import re
from collections.abc import Callable
from datetime import date
from urllib.parse import quote_plus

from . import lookup, products
from .thing_asks import names_a_price

_SIZE = re.compile(r"\d+(?:[.,]\d+)?(?:ft|feet|foot|m|mm|cm|in|inch|inches|kg|lbs?|g|oz|k|w|wh|mah|v|hz|gb|tb|mp|p|x)", re.I)
UNDER = 3  # lines under one that names it: its address and what the page says of it
PAGES = 3
PAGE_UNDER = 6  # ... on a page that is about it


def keys(name: str) -> tuple[list[str], list[str]]:
    """(the words of a name, the numbers in it): "DJI Ronin RS 4 Pro" -> DJI, Ronin, RS, Pro and 4."""
    words, numbers = [], []
    for w in re.findall(r"[A-Za-z0-9][\w./+-]*", re.sub(r"\([^)]*\)", " ", name)):
        if _SIZE.fullmatch(w):
            continue
        if w.isdigit():
            if words:
                numbers.append(w)
        elif w[0].isupper() or any(c.isdigit() for c in w):
            words.append(w.lower())
    return words, numbers


def says(line: str, name: str) -> bool:
    """This line is about the thing: most of its name is in it, with every number and every word that has one ("RS 4" is not
    "RS 3", and "FX3" is "FX-3" but not "FX30")."""
    words, numbers = keys(name)
    plain = line.lower()

    def there(w: str) -> bool:
        letters = r"[\s-]?".join(map(re.escape, re.sub(r"[^a-z0-9]", "", w))) if any(c.isdigit() for c in w) else re.escape(w)
        return re.search(rf"(?<![a-z0-9]){letters}(?![a-z0-9])", plain) is not None

    exact = [*numbers, *(w for w in words if any(c.isdigit() for c in w))]
    return bool(words) and all(map(there, exact)) and sum(map(there, words)) >= 0.6 * len(words)


def about(lines: list[str], name: str, others: set[str] = frozenset(), under: int = UNDER) -> list[str]:
    """The lines that name it, each with those under it, up to the title of something else (`others`: the titles of a page of
    results)."""
    out, left = [], 0
    for line in lines:
        if says(line, name):
            left = under
        elif left and line not in others:
            left -= 1
        else:
            left = 0
            continue
        out.append(line)
    return out


async def _read(question: str, links: list[tuple[str, str]], fetch: Callable) -> list[tuple[str, str, str]]:
    """(title, address, text) of these pages, those that answer in time. A shop's page may be short: a price is one line."""

    async def one(title: str, url: str) -> tuple[str, str, str] | None:
        with contextlib.suppress(TimeoutError):
            async with asyncio.timeout(lookup.FETCH_S):
                page_html, at, how = await fetch(url)
                if how == "ok":
                    named, text = await asyncio.to_thread(lookup.source_text, page_html, at, question)
                    return (named or title, at, text) if text else None
        return None

    return [page for page in await asyncio.gather(*(one(*link) for link in links)) if page]


async def look_up(question: str, name: str, page_source: Callable, provider, *, priced: bool = False, fetch: Callable | None = None, today: date | None = None, progress: Callable | None = None) -> lookup.Looked:
    """The answer from lines about this thing alone. DuckDuckGo first, which gives the addresses of shops and makers."""
    today, why = today or date.today(), ""

    async def say(words: str) -> None:
        if progress is not None:
            await progress(words)

    async def written(text: str) -> str:
        if not text or priced and not names_a_price(text):
            return ""
        await say("Writing the answer")
        answer, _ = await lookup.write_answer(provider, question, text[: 2 * lookup.FOUND_CHARS], False, False, today)
        return answer if answer and (not priced or names_a_price(answer)) else ""

    for site, engine in (("DuckDuckGo", lookup.DUCK), ("Google", lookup.GOOGLE)):
        await say("Searching")
        lines, links, none = await lookup._search(page_source, engine, question)
        why = why or none
        if answer := await written(lookup.whole("\n".join(about(lines, name, {title for title, _ in links})))):
            return lookup.Looked(answer=answer, sources=[(site, engine + quote_plus(question))])
        if not (mine := [link for link in links if says(link[0], name) and not lookup._is_redirect(link[1])]):
            continue
        await say("Reading the pages")
        if fetch is not None:
            pages = await _read(question, mine[:PAGES], fetch)
        else:
            async with products.web_client() as client:
                pages = await _read(question, mine[:PAGES], lambda url, client=client: lookup.fetch_page(client, url))
        if not any(names_a_price(body) for _, _, body in pages) if priced else not pages:  # the hidden page runs a shop's scripts
            if got := await page_source(mine[0][1]):
                title, body = lookup.source_text(got[0], got[1], question)
                pages += [(title or mine[0][0], got[1], body)] if body else []
        for title, url, body in pages:
            if answer := await written("\n".join(about([title, *body.split("\n")], name, under=PAGE_UNDER))):
                return lookup.Looked(answer=answer, sources=[(title, url)])
    return lookup.Looked(why=why if why == "robot check" else "nothing found")
