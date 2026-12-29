"""A website about each of several things: "open a website with those two watches", after an answer that named two.

28 December: that went to Google as "those two watches", and a blog post about wearing two watches was opened. The session knows
the names (said_before.py). One page that has all of them is best: the one that the answer was read from, else a result that
names each of them. Without one, each gets a page of its own, in its own tab, and what was not found is said.
"""

from __future__ import annotations

import re

from ..about_page import PageAbout, front_page
from ..websites import of_an_engine
from . import sources
from .cards import stems

EACH = 2  # pages that are opened for one thing, at most


def in_short(name: str) -> str:
    """ "the Juvane Automatic", without its part number."""
    words = name.split()
    few = [w for w in words if len(re.findall(r"\d", w)) < 3]
    return "the " + " ".join(few) if few and len(few) < len(words) else name


def listed(names: list[str], last: str = "and") -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} {last} {names[-1]}"


class SeveralPages:
    about_names = ()  # the things that the request means, by name; set by the session

    async def _pages_for(self, r, names: list[str]):
        """One line for each turn, until it is said what was opened."""
        short = {n: in_short(n) for n in names}
        everything = f"Opened a page about {listed([short[n] for n in names])}"
        usable = [sources.Source(t, u) for t, u in self.about_pages if u.startswith("https://") and not of_an_engine(u) and not front_page(u)]
        usable.sort(key=lambda s: -sum(sources.bears_out(n, s.title, s.url) for n in names))
        found: list[str] = []
        for one in usable[:1]:
            yield await self._open_one(r, [one])
            if len(await self._on_this_page(r, names)) == len(names):
                yield self._over(r, everything)
                return
        yield await self._search_for(PageAbout(" ".join(names)))
        links, why = await self._links_of_results()
        if why:
            yield self._over(r, f"I searched for {listed([short[n] for n in names])}, but {why}, so I opened no page about them")
            return
        for one in [s for s in links if all(sources.bears_out(n, s.title, s.url) for n in names)][:1]:
            yield await self._open_one(r, [one])
            found = await self._on_this_page(r, names)
            if len(found) == len(names):
                yield self._over(r, everything)
                return
        for name in [n for n in names if n not in found]:
            mine = self._pages_of(name, links, r)
            if not mine:
                yield await self._search_for(PageAbout(name))
                mine = self._pages_of(name, (await self._links_of_results())[0], r)
            for one in mine[:EACH]:
                yield await self._open_one(r, [one])
                if await self._on_this_page(r, [name]):
                    found.append(name)
                    break
        self._log("about_several", things=len(names), found=len(found))
        have, missing = [short[n] for n in names if n in found], listed([short[n] for n in names if n not in found] or [""], "or")
        if not have:
            yield self._over(r, f"I found no page that is clearly about {missing}. The results are open")
            return
        yield self._over(r, f"Opened a page for {listed([have[0], *(f'one for {n}' for n in have[1:])])}" + (f". I found none that is clearly about {missing}" if missing else ""))

    def _pages_of(self, name: str, links: list, r) -> list:
        mine = [s for s in links if s.url not in r.tried and sources.bears_out(name, s.title, s.url)]
        return sorted(mine, key=lambda s: -sources.says_most(name, s.title, s.url))

    async def _links_of_results(self) -> tuple[list, str]:
        """(the results, "") of the search that was just made, or what is in the way."""
        await self._does("Looking through the results")
        if why := await self._browser_shows():
            return [], "the page stays blank" if why == "blank" else "the browser did not come to the front"
        if not await self._results_in_front(exact=True):
            return [], "the results did not come up"
        return await self._result_links(), ""

    async def _on_this_page(self, r, names: list[str]) -> list[str]:
        """Which of them the page that was just opened is about."""
        await self._new_frame(r.before, sources.LOAD_S)
        if await self._browser_shows():
            return []
        at = await self._page_that_opened(r)
        return [n for n in names if await self._is_about(at, r, PageAbout(n))]


def same_search(want: str, at: str) -> bool:
    return stems(want) <= stems(at)
