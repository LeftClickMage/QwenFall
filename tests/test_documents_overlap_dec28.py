"""The same documents with less waiting: the writer's model is loaded while the pages are read, the results are fetched before they
are put in order, the table of a report is asked for while the sections are still in the model's cache, and the abstract of a paper is
asked for in the conversation of its conclusion."""

import asyncio

import test_reports_dec27 as reports
import test_research_paper_dec26 as papers
from tantis.brain import page_fetch, research_paper as rp
from test_pages_at_once_dec28 import FACTS, pages


class Loads:
    """A model on this Mac, as far as loading goes."""

    vendor = "ollama"

    def __init__(self):
        self.asked = []

    async def stream(self, messages, *, images=(), tools=(), max_tokens=800):
        self.asked.append((messages[-1].content, max_tokens))
        yield "ok"


def _gathering(screen, model, monkeypatch):
    """Up to the results that were put in order; what had been loaded by then."""
    screen.paper.solver, before = model, []

    async def order(_provider, _task, links):
        before.append(list(model.asked))
        return links

    monkeypatch.setattr(page_fetch.web, "in_order", order)

    async def go():
        for _ in range(3):  # the search, the fold, the results
            await screen._paper_step()
            if before:
                break
        if screen.paper.warming is not None:
            await screen.paper.warming

    asyncio.run(go())
    return before


def test_the_writer_is_loaded_once_the_results_are_in_order(monkeypatch):
    """Not before: a question to another model waits as long as Ollama loads this one."""
    model = Loads()
    assert _gathering(papers.Screen([f"s{i}.example" for i in range(20)]), model, monkeypatch) == [[]]
    assert model.asked == [("ok", 1)]


def test_only_a_model_on_this_mac_is_loaded_so(monkeypatch):
    model = Loads()
    model.vendor = "openai-compatible"
    screen = papers.Screen([f"s{i}.example" for i in range(20)])
    _gathering(screen, model, monkeypatch)
    assert model.asked == [] and screen.paper.warming is None


def test_the_results_are_fetched_before_they_are_put_in_order(monkeypatch):
    screen = papers.Screen([f"s{i}.example" for i in range(20)])
    screen.paper.pages = pages({f"https://s{i}.example/lamp": FACTS for i in range(20)})
    started = []

    async def order(_provider, _task, links):
        started.append(len(screen.paper.pages.jobs))
        return links

    monkeypatch.setattr(page_fetch.web, "in_order", order)

    async def go():
        for _ in range(3):  # the search, the fold, the results
            await screen._paper_step()
            if started:
                break
        await screen.paper.pages.close()

    asyncio.run(go())
    assert started == [5]  # all five that the search found


def test_the_table_is_asked_for_before_the_checks():
    class Model(reports.Model):
        def __init__(self):
            super().__init__()
            self.order = []

        async def stream(self, messages, **kw):
            self.order.append(messages[-1].content[:14])
            async for x in super().stream(messages, **kw):
                yield x

    model = Model()
    got, _ = reports.made("report", model)
    assert got.table and model.order.index("A report about") < model.order.index("Each statement")


def test_the_abstract_is_asked_for_in_the_conversation_of_the_conclusion():
    class Model(papers.Model):
        def __init__(self):
            super().__init__([])
            self.talks = []

        async def stream(self, messages, **kw):
            self.talks.append(list(messages))
            async for x in super().stream(messages, **kw):
                yield x

    model = Model()
    asyncio.run(rp.write_paper(model, papers.SUBJECT, "", papers.pages(), papers.TODAY, lambda: False))
    ends = [t for t in model.talks if t[0].content.startswith("This is a research paper")]
    assert [len(t) for t in ends] == [1, 3] and ends[1][0] == ends[0][0] and ends[1][-1].content.startswith(rp.ABSTRACT_NEXT)
