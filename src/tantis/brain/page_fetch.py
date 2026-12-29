"""The pages of a document, asked for all at once while the browser is still on the first: brain/research_paper.py.

28 December: one after the other, each page was opened, waited for and read, 3 to 6 s apiece. A plain request for the same
pages took 0.1 to 1.6 s for six together. Of 71 pages of earlier documents it brought a good text for 40; where the page's
scripts (a hidden web view) brought one too, the sentences were the same (median 100%, 88% at the tenth percentile). A page
that does not answer, forbids it in its robots.txt, or says little this way is opened in the browser as before.
"""

from __future__ import annotations

import asyncio

from . import noted, sources as web
from .products import _allowed, fetch, web_client
from .text_lists import read

WAIT_S = 6.0  # for one page: after that the browser is quicker than more waiting
MOST_BYTES = 4_000_000
LEAST_WORDS = 250  # a teaser before a wall says less


class Pages:
    """start(urls) as soon as the results are read; get(url, subject) when it is the page's turn."""

    def __init__(self):
        self.jobs: dict[str, asyncio.Task] = {}
        self.client = None

    async def fetch(self, url: str) -> tuple[list[str], str] | None:
        """The pieces of text of the page and its last address; None when it is not to be had this way."""
        if self.client is None:
            self.client = web_client()
        try:
            async with asyncio.timeout(WAIT_S):
                if not await _allowed(self.client, url):
                    return None
                raw, at = await fetch(self.client, url, MOST_BYTES)
                if not raw:
                    return None
                page = await asyncio.to_thread(read, raw.decode("utf-8", "replace"), at)
        except Exception:
            return None  # also out of time: the browser reads it
        return [t for t, _ in page.pieces], at

    def start(self, urls: list[str]) -> None:
        for url in urls:
            if url not in self.jobs:
                self.jobs[url] = asyncio.ensure_future(self.fetch(url))

    async def get(self, url: str, subject: str, most: int = 0) -> tuple[list[str], list[str]] | None:
        """(all its pieces of text, the sentences about `subject`), when they are good enough to write from. `most`: letters of those."""
        job = self.jobs.get(url)
        got = await job if job is not None else None
        if got is None:
            return None
        texts = got[0]
        said = noted.substance(texts, subject, most).splitlines()
        if sum(len(s.split()) for s in said) < LEAST_WORDS or web.tells_little(said):
            return None
        return texts, said

    async def close(self) -> None:
        for job in self.jobs.values():
            job.cancel()
        await asyncio.gather(*self.jobs.values(), return_exceptions=True)
        self.jobs.clear()
        if self.client is not None:
            await self.client.aclose()
            self.client = None
