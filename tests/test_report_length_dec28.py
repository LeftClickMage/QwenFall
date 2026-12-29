"""28 December, the owner: "why are the reports only 1 page long? I feel like reports should be larger than summaries, no?"

A report has two to four pages when the web says enough, as many as are asked for, and says why when it is short. All about the
moss lamp of the paper's tests: neither it nor its pages exist."""

import asyncio
import re
from types import SimpleNamespace

import pytest

import test_paper_wiring_dec26 as wiring
import test_reports_dec27 as reports
import test_research_paper_dec26 as papers
from tantis import report_asks as ra
from tantis.brain import more_pages, noted, page_fetch, reports as rr, research_paper as rp, sources as web


def write(size=0, sources=None, model=None, **more):
    model, said = model or reports.Model(), []
    got = asyncio.run(rr.write_report(model, "report", papers.SUBJECT, "", sources or papers.pages(), papers.TODAY, lambda: False, said.append, size=size, **more))
    return got, said, model


# ------------------------------------------------------------------ how long it is
def test_a_report_is_much_longer_than_a_summary():
    got, _, model = write()
    summary, _ = reports.made("summary")
    assert 800 <= got.words <= 1600 and got.words > 3 * summary.words and got.note == ""
    assert "Plan five sections" in next(p for p in model.asked if p.startswith("You plan"))
    text = reports.everything(got)
    assert not re.search(r"1874|Quillfeather|copper|88,000", text)  # longer, and still nothing that no page says
    lines = [rp._CITE.sub("", x) for s in got.sections for x in rp.sentences(" ".join(s.paragraphs))]
    assert len(lines) == len(set(lines))


@pytest.mark.parametrize(("asked", "least", "most"), [(330, 230, 420), (760, 560, 900), (2050, 1300, 2400)])
def test_the_length_that_was_asked_for(asked, least, most):
    got, _, _ = write(asked)
    assert least <= got.words <= most


def test_more_than_any_page_is_not_promised():
    assert write(90_000)[0].words <= 1.2 * rr.LARGEST and write(20)[0].words >= 100


def test_a_short_one_is_not_refused():
    """200 words are too few for a usual report, not for one of half a page."""
    few = [(*p[:4], p[4][:7]) for p in papers.pages(3)]
    got, _, _ = write(215, few)
    assert got.words >= 100


def test_cut_to_fit_from_the_longest():
    long, short = rp.Section("A", [" ".join(["One fact stands here in ten words, no more [1]."] * 20)] * 2), rp.Section("B", ["Two facts stand here [2]."])
    rr._cut([long, short], 200)
    assert rp._count(long.paragraphs) + rp._count(short.paragraphs) <= 224 and short.paragraphs == ["Two facts stand here [2]."] and long.paragraphs[-1].endswith("[1].")


@pytest.mark.parametrize(("said", "subject", "want"), [
    ("Write a report on jazz", "jazz", 0), ("Write a two-page report on jazz", "jazz", 760), ("Write a 3 page report on jazz in Word", "jazz", 1190),
    ("Write a 2 to 3 page report about jazz", "jazz", 975), ("Write a one-page report on jazz", "jazz", 330), ("Write a report on jazz, half a page", "jazz", 215),
    ("Write a 1,500-word report on jazz", "jazz", 1500), ("Write a report on jazz in 800 words", "jazz", 800), ("Write a five hundred word report about jazz", "jazz", 500),
    ("Write a short report on jazz", "jazz", 400), ("Write a detailed report on jazz", "jazz", 1720), ("Write a report on short stories", "short stories", 0),
    ("Write a report on the one page rule", "the one page rule", 0), ("Write a report about long covid", "long covid", 0), ("Write a report on World War 2", "World War 2", 0),
])  # fmt: skip
def test_the_length_in_the_users_words(said, subject, want):
    assert ra.asked_words(said, subject) == want


@pytest.mark.parametrize(("said", "size"), [("Write a report on black holes in Word", 0), ("Write a two-page report on black holes in Word", 760), ("Write a 1,500 word report about black holes", 1500), ("Write a short summary of black holes in Word", 0)])
def test_from_the_request_to_the_length(monkeypatch, said, size):
    got, _, b = wiring.check(monkeypatch, said)
    assert got and b.paper.subject == "black holes" and b.paper.size == size


# ------------------------------------------------------------------ what it is written from
def test_more_is_read_of_a_page_for_a_report_only():
    assert rp.PaperWork("x", kind="report").letters == (web.LONG,)
    assert all(rp.PaperWork("x", kind=k).letters == () for k in ("summary", "outline", "review", "research paper"))
    page = papers.pages(1, lines=150)[0][4]
    usual, long = (len(noted.substance(page, papers.SUBJECT, *most)) for most in ((), (web.LONG,)))
    assert usual <= web.READ_CHARS + 900 and 1.8 * usual < long <= web.LONG + 900


@pytest.mark.parametrize(("subject", "title", "line", "about"), [
    ("the history of jazz", "Louis Armstrong", "Jazz came up the river with him.", True),  # nothing of a history
    ("Orla Quennell", "Orla Quennell, painter", "She painted lamps.", True),
    ("Orla Quennell", "Who is your favorite?", "Orla was the best figure of the whole series.", False),  # the same first name
    ("Orla Quennell", "People", "Orla Quentin and Ada Quennell work at the desk.", True),  # both words in one sentence: gpt-oss is asked
    ("Orla Quennell", "People", "Orla sings.\nThe Quennell bridge is old.", False),
    ("solid-state batteries for electric cars", "Batteries", "Solid electrolytes make cars lighter.", True),
    ("solid-state batteries for electric cars", "Cars", "The new cars are red.", False),
])  # fmt: skip
def test_what_is_about_the_subject(subject, title, line, about):
    assert rp.is_about(subject, title, line.split("\n")) is about


def page(host, title, *lines):
    return host, title, f"https://{host}/a", None, list(lines)


def test_pages_about_somebody_else_are_not_written_from():
    w = rp.PaperWork("Orla Quennell", kind="report")
    good, other = page("a.example", "Orla Quennell", "She painted."), page("b.example", "A series", "Orla is its best figure.")
    assert not w.takes(other) and w.takes(good) and w.other == 1 and w.others == [other]
    assert rp.PaperWork("Orla Quennell", kind="summary").takes(other)  # the other kinds are as they were


def test_a_name_that_was_heard_wrong_still_gets_a_report():
    w = rp.PaperWork("Orla Kwenel", kind="report")
    rows = [page(f"{i}.example", "Orla Quennell", "She painted.") for i in range(rp.STRANGE + 1)]
    assert [w.takes(r) for r in rows] == [False] * rp.STRANGE + [True] and w.read == rows[: rp.STRANGE] and not w.other


class Named(reports.Model):
    """Says which pages are about another one of that name."""

    def __init__(self, answer):
        super().__init__()
        self.answer = answer

    async def stream(self, messages, *, images=(), tools=(), max_tokens=800):
        if messages[-1].content.startswith("Someone asked for a report"):
            self.asked.append(messages[-1].content)
            yield self.answer
            return
        async for x in super().stream(messages, max_tokens=max_tokens):
            yield x


def writer(model, subject="Velora", sources=None):
    return rr._Reporter("report", model, subject, "", rp._pages(sources or papers.pages()), papers.TODAY, lambda: False, None)


@pytest.mark.parametrize(("answer", "left", "who"), [
    ("OTHER: 2, 5 | the moss lamp from Orlo", [1, 3, 4, 6, 7, 8], "the moss lamp from Orlo"), ("**OTHER:** [3] | a lamp", [1, 2, 4, 5, 6, 7, 8], "a lamp"),
    ("NONE", list(range(1, 9)), ""), ("", list(range(1, 9)), ""), ("OTHER: 1, 2, 3, 4, 5 | a ship", list(range(1, 9)), ""),  # most of them cannot be the others
])  # fmt: skip
def test_two_of_the_same_name(answer, left, who):
    w = writer(Named(answer))
    asyncio.run(w.only_one())
    assert [p.n for p in w.pages] == left and w.who == who and w.other == 8 - len(left) and sorted(w.judge.by_n) == left
    assert (who in w._about()) if who else w._about() == ""


def test_a_long_subject_is_not_asked_about():
    w = writer(Named("OTHER: 2 | x"), "solid-state batteries for electric cars")
    asyncio.run(w.only_one())
    assert not w.solver.asked and len(w.pages) == 8


# ------------------------------------------------------------------ more pages for a thin section
def results(*hosts):
    rows = [(h, "Ships" if "ship" in h else "The Velora moss lamp") for h in hosts]
    return "<html><body>" + "".join(f'<div class="result"><h2 class="result__title"><a class="result__a" href="https://{h}/a">{title}, {h}</a></h2></div>' for h, title in rows) + "</body></html>"


def fetched(by_host):
    p = page_fetch.Pages()

    async def fetch(url):
        return (by_host[url.split("/")[2]], url) if url.split("/")[2] in by_host else None

    p.fetch = fetch
    return p


def find(source, by_host, known=()):
    return asyncio.run(more_pages.find(papers.SUBJECT, f"{papers.SUBJECT} hinge", source, set(known), fetched(by_host)))


LAMP = ["The Velora moss lamp stands on a hinge of brass that was made by hand in the town of Orlo.", *papers.pages(1)[0][4][2:]]
SHIP = [f"The harbour of Orlo had {n} ships in the year 19{n} and every one of them carried wood to the south." for n in range(20, 50)]


def test_pages_for_a_section_come_from_a_hidden_search():
    asked = []

    async def source(url):
        asked.append(url)
        return results("old.example", "gone.example", "ship.example", "one.example", "two.example", "three.example"), url

    got = find(source, {h: SHIP if h == "ship.example" else LAMP for h in ("old.example", "ship.example", "one.example", "two.example", "three.example")}, known={"old.example"})
    assert len(asked) == 1 and "hinge" in asked[0]
    assert [r[0] for r in got] == ["one.example", "two.example"] and all(len(r) == 5 and "hinge" in " ".join(r[4]) for r in got)


@pytest.mark.parametrize("source", [None, "refused", "broken", "slow"])
def test_no_pages_are_no_fault(source, monkeypatch):
    monkeypatch.setattr(more_pages, "SEARCH_S", 0.05)

    async def page_source(url):
        if source == "broken":
            raise RuntimeError("closed")
        if source == "slow":
            await asyncio.sleep(5)
        return ("<html><body>Unusual traffic from your computer network. Are you a robot?</body></html>", url) if source == "refused" else None

    assert find(page_source, {}) == []


def test_a_thin_section_is_looked_up_once(monkeypatch):
    asked = []

    async def look(subject, words, source, known, pages=None):
        asked.append((words, known))
        return [page("new.example", "The hinge of the Velora moss lamp", *papers.pages(12)[11][4])]

    monkeypatch.setattr(more_pages, "find", look)
    few = [(*p[:4], p[4][:9]) for p in papers.pages(4)]
    before, _, _ = write(sources=few)
    assert not asked  # without the app's hidden page nothing is searched
    got, said, _ = write(sources=few, source=lambda url: None)
    assert 1 <= len(asked) <= 3 and all(w.startswith(papers.SUBJECT) for w, _ in asked) and asked[0][1] == {p[0] for p in few}
    assert got.words > before.words and "Looking for more pages" in said and any(r.host == "new.example" for r in got.references)
    assert {int(n) for n in re.findall(r"\[(\d+)\]", reports.everything(got))} == {r.n for r in got.references}


# ------------------------------------------------------------------ when there is too little
@pytest.mark.parametrize(("size", "other", "pages", "got", "want", "late", "said"), [
    (0, 0, 8, 1100, 1200, False, ""), (0, 0, 8, 730, 1200, False, ""), (760, 0, 8, 600, 760, False, ""),
    (0, 6, 2, 300, 1200, False, "It is shorter than usual: only 2 of the 8 pages I read were about it."),
    (0, 0, 3, 300, 1200, False, "It is shorter than usual: I found only 3 pages about it."),
    (2050, 1, 8, 900, 2050, False, "It is shorter than you asked for: the 8 pages said little more that I could confirm."),
    (0, 0, 8, 400, 1200, True, "It is shorter than usual: the time for writing was over."),
])  # fmt: skip
def test_why_it_is_short(size, other, pages, got, want, late, said):
    w = writer(reports.Model(), sources=papers.pages(pages))
    w.size, w.other = size, other
    assert w._why_short(got, want, late) == said


def test_the_reason_is_the_last_that_is_said(monkeypatch):
    put = []
    monkeypatch.setattr(rp, "place", lambda app, got: put.append(got) or "The report is open in Word.")
    few = [(*p[:4], p[4][:9]) for p in papers.pages(3)]

    def finished(kind, **more):
        return asyncio.run(rp.finish(rp.PaperWork(papers.SUBJECT, "Word", kind=kind, **more), reports.Model(), papers.TODAY, lambda: False))

    assert finished("report", read=few, other=4) == "The report is open in Word. It is shorter than usual: only 3 of the 7 pages I read were about it."
    assert finished("report", read=papers.pages()) == "The report is open in Word."
    assert finished("summary", read=papers.pages()) == "The report is open in Word."
    assert "shorter than" not in reports.everything(put[0])  # to the user, not in the document


class Strange(papers.Screen):
    """Pages that never name the lamp by its name."""

    async def _page_sentences(self, *most):
        assert most == (web.LONG,)
        return await super()._page_sentences()


@pytest.mark.parametrize(("found", "read"), [(3, 3), (20, rp.WANT)])
def test_only_pages_about_others_are_better_than_none(monkeypatch, found, read):
    async def same(_provider, _task, links):
        return links

    async def nothing(_s):
        return None

    monkeypatch.setattr(rp.web, "in_order", same)
    monkeypatch.setattr(rp, "asyncio", SimpleNamespace(**{**vars(asyncio), "sleep": nothing}))
    screen = Strange([f"s{i}.example" for i in range(found)], kind="report")
    assert screen.go()[-1].startswith("done") and len(screen.paper.read) == read and screen.paper.other == 0


def test_the_time_is_what_it_was():
    assert rr.SECONDS == {"report": 720.0, "summary": 360.0, "outline": 360.0, "review": 360.0} and rr.CLOSE_S < 200
    assert rp.PaperWork("x", kind="summary").want == 5 and rp.PaperWork("x", kind="report").want == rp.WANT


def test_a_plan_that_names_too_little_still_fills_the_length():
    class Lazy(reports.Model):
        def plan(self, *_):
            return "TITLE: The Lamp\n1. Housing and Lens | housing, lens"

    got, _, _ = write(model=Lazy())
    assert len(got.sections) >= 4 and got.words >= 800


def test_what_is_written_again_keeps_closer_to_the_pages():
    few = [(*p[:4], p[4][:9]) for p in papers.pages(4)]
    parts = [p for p in write(sources=few)[2].asked if p.startswith(("You write one section", "Now write the section"))]
    first = [p for p in parts if rp.ONE_MORE not in p][:4]
    assert not any(rr.CLOSER in p for p in first) and any(rr.CLOSER in p for p in parts)
    assert all(rr.CLOSER in p for p in parts if rp.ONE_MORE in p)
