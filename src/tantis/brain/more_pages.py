"""A few more pages for one section of a report, while it is being written (reports.py).

28 December: a report ended after one page, because the pages of the first search said nothing more on two of its sections. By then
the browser is the user's again. So the app's hidden page looks up the section by its name, and plain requests bring the results,
as in page_fetch.py. A page that refuses, or is about somebody or something else, is left out; none is opened in the browser.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from urllib.parse import quote_plus, urlsplit

from . import lookup, sources as web
from .page_fetch import Pages
from .research_paper import is_about, page_date

SEARCH_S = 20.0  # for all of it: the writing waits for it
TRIED, KEPT = 6, 2  # results that are asked for, and pages that one section gets


def _links(page_html: str, known: set[str]) -> list[tuple[str, str]]:
    """(title, address) of the results that could be read: one of each site, and none that was read already."""
    out, hosts = [], set(known)
    for title, url in lookup.results(page_html):
        parts = urlsplit(url)
        host = (parts.hostname or "").removeprefix("www.")
        if parts.scheme in ("http", "https") and host and host not in hosts and not web._NO_PAGE.search(host) and not parts.path.lower().endswith((".pdf", ".doc", ".docx", ".zip")):
            hosts.add(host)
            out.append((title, url))
    return out[:TRIED]


async def find(subject: str, words: str, source: Callable, known: set[str], pages: Pages | None = None) -> list[tuple]:
    """Pages as `write_report` takes them, for "the subject and the section". `source(url)`: (html, address) from the hidden page.
    `known`: the sites that were read already. [] when nothing comes in time."""
    pages, out = pages or Pages(), []
    try:
        async with asyncio.timeout(SEARCH_S):
            got = await source(lookup.DUCK + quote_plus(words))
            if not got or lookup.refused(got[0], got[1], "\n".join(lookup.page_lines(*got))):
                return []
            links = _links(got[0], known)
            pages.start([url for _, url in links])
            for title, url in links:
                if (read := await pages.get(url, words, web.LONG)) is None or not is_about(subject, title, read[1]):
                    continue
                out.append(((urlsplit(url).hostname or "").removeprefix("www."), title, url, page_date(read[0]), read[1]))
                if len(out) >= KEPT:
                    break
    except asyncio.CancelledError:
        raise
    except Exception:
        pass  # what is there already is written from
    finally:
        await pages.close()
    return out
