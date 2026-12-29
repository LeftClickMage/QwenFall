"""A document's pages are asked for all at once; what says little that way is opened in the browser as before."""

import asyncio

from tantis.brain import page_fetch, sources as web
from tantis.brain.research_paper import PaperSteps, PaperWork

# The real method: conftest puts one that finds nothing in its place for every test.
FETCH = page_fetch.Pages.fetch

FACTS = [f"The canal opened in 19{n:02d} and it has carried the ships of many countries since that year, engineers say." for n in range(10, 34)]


def pages(by_url):
    p = page_fetch.Pages()

    async def fetch(url):
        texts = by_url.get(url)
        return None if texts is None else (texts, url)

    p.fetch = fetch
    return p


async def _get(p, url):
    p.start([url])
    try:
        return await p.get(url, "the Panama Canal")
    finally:
        await p.close()


def test_a_page_with_facts_is_taken():
    texts, said = asyncio.run(_get(pages({"u": ["Home", "Published March 3, 2024", *FACTS]}), "u"))
    assert said[0] == FACTS[0] and "Home" not in said


def test_a_teaser_a_shop_and_a_refusal_are_left_to_the_browser():
    shop = ["Add to cart, free shipping on the canal poster, only $12.99 in our shop today and every day."] * 30
    for by_url in ({"u": FACTS[:3]}, {"u": shop}, {}):
        assert asyncio.run(_get(pages(by_url), "u")) is None


def test_the_robots_rules_are_asked_first(monkeypatch):
    async def forbids(client, url):
        return False

    async def never(client, url, most):
        raise AssertionError("asked although robots.txt says no")

    monkeypatch.setattr(page_fetch, "_allowed", forbids)
    monkeypatch.setattr(page_fetch, "fetch", never)
    assert asyncio.run(FETCH(page_fetch.Pages(), "https://example.org/a")) is None


class Steps(PaperSteps):
    def __init__(self, links, fetched):
        self._sources = web.Sources(5)
        self._sources.left = [web.Source(h, f"https://{h}/a") for h in links]
        self._searched = "the Panama Canal"
        self.told = []
        self.work = PaperWork("the Panama Canal", kind="summary", progress=self.told.append, searches=1)
        self.work.pages = pages({f"https://{h}/a": FACTS for h in fetched})

    def _stopping(self):
        return False


def _read(links, fetched):
    b = Steps(links, fetched)

    async def go():
        b.work.pages.start([x.url for x in b._sources.left])
        await b._paper_fetched(b.work, False)
        await b.work.pages.close()

    asyncio.run(go())
    return b


def test_the_pages_keep_the_order_of_the_results_and_the_first_bad_one_is_for_the_browser():
    b = _read(["one.org", "two.org", "three.org", "four.org"], ["one.org", "two.org", "four.org"])
    assert [r[0] for r in b.work.read] == ["one.org", "two.org"]
    assert [s.host for s in b._sources.left] == ["three.org", "four.org"] and b.work.opened == 2
    assert b.told == ["Reading 1 of 5", "Reading 2 of 5"]


def test_no_more_pages_than_wanted():
    hosts = [f"{n}.org" for n in range(9)]
    b = _read(hosts, hosts)
    assert len(b.work.read) == 5 and len(b._sources.left) == 4


def test_without_it_nothing_changes():
    b = Steps(["one.org"], [])
    b.work.pages = None
    asyncio.run(b._paper_fetched(b.work, False))
    assert b._sources.left and not b.work.read and not b.work.opened


def test_off_unless_the_session_turns_it_on():
    assert PaperWork("x").pages is None


def test_a_document_whose_pages_all_came_opens_none_of_them(monkeypatch):
    """From the search to `done` with only the page of results in the browser."""
    import test_research_paper_dec26 as made

    async def same(_provider, _task, links):
        return links

    monkeypatch.setattr(page_fetch.web, "in_order", same)
    hosts = [f"s{i}.example" for i in range(20)]
    plain = made.Screen(hosts)
    plain.go()
    screen = made.Screen(hosts)
    screen.paper.pages = pages({f"https://{h}/lamp": FACTS for h in hosts})

    async def go():
        out = []
        while len(out) < 40 and (line := await screen._paper_step()):
            out.append(line)
        return out

    lines = asyncio.run(go())
    assert lines[:2] == ['open "https://www.google.com/search?q=the+Velora+moss+lamp"', 'click 5 5 "Show more"']
    assert lines[-1].startswith("done ") and not any(x.startswith('open "https://s') for x in lines)
    assert [r[2] for r in screen.paper.read] == [r[2] for r in plain.paper.read]  # the same pages, in the same order
    assert screen.paper.stage == "over" and not screen.paper.pages.jobs
