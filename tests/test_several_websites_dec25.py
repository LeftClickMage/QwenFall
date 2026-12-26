"""25 December, 20:55: "Can you research about camera apertures, open up a few websites, read them, summarize it, and then put
that into a new note?" opened one website, a list of old lenses. Twenty seconds later a definition from a few websites, with
quotes, was written without opening any."""

import asyncio
from types import SimpleNamespace

import pytest

from qwenfall.brain import sources, steps
from qwenfall.commands import NORM1000, parse_line
from qwenfall.types import Frame

SAID = "Can you research about camera apertures, open up a few websites, read them, summarize it, and then put that into a new note?"
QUOTES = "Can you find the definition of an aperture on a few websites? Quote those websites in a summary and then put that information in a new note."


@pytest.mark.parametrize(
    ("said", "n"),
    [(SAID, 3), (QUOTES, 3), ("Research sourdough bread on three websites and give me a summary", 3), ("Look up how vaccines work, use multiple sources", 3), ("Find two articles about coral reefs and summarize them", 2),
     ("What is a black hole? Check several websites", 3), ("Research and use websites. What makes a hamburger healthy?", 3), ("Research the moon landing with 5 different sources", 5), ("Look up photosynthesis on 9 websites", 5),
     ("Research about poisonous frogs and then give me a summary.", 0), ("What are some good websites to learn piano?", 3), ("Summarize this page", 0), ("Read these pages of my book", 0), ("Close the other pages", 0),
     ("Find me a few YouTube videos about frogs", 0), ("Open my websites", 0), ("How many pages of the report are left?", 0), ("Scroll down a few pages", 0), ("Look up the weather", 0)],
)  # fmt: skip
def test_how_many_websites(said, n):
    assert sources.wants_several(said) == n


@pytest.mark.parametrize("said", [SAID, QUOTES, "Research sourdough bread on three websites and give me a summary"])
def test_the_search_is_made_by_code_and_pages_are_opened(said):
    assert steps.starts_with_search(said) and steps.opens_pages(said)


@pytest.mark.parametrize(
    ("words", "searched"),
    [("camera aperture websites", "camera aperture"), ("research camera apertures", "camera apertures"), ("aperture definition", "aperture definition"), ("information about coral reefs", "coral reefs"),
     ("cancer research center Boston", "cancer research center Boston"), ("website", "website"), ("Research sourdough bread on three websites", "sourdough bread"), ("definition of aperture on websites", "definition of aperture"), ("sources of vitamin D", "vitamin D")],
)  # fmt: skip
def test_only_the_subject_is_searched(words, searched):
    assert sources.subject_only(words) == searched


def link(title, url, y):
    return dict(role="AXLink", title=title, url=url, x=200, y=y, w=500, h=30, enabled=True)


RESULTS = [
    link("Sponsored Cheap lenses here", "https://shop.example.com/aclk?x=1", 100),
    link("Images", "https://www.google.com/search?tbm=isch", 120),
    link("Old Lens Mounts and Apertures | Lenspedia https://lenspedia.example \u203a mounts", "https://lenspedia.example/mounts", 200),
    link("What Is Aperture? | Fotoschool https://www.fotoschool.example \u203a guide", "https://www.fotoschool.example/guide", 300),
    link("More from the school", "https://www.fotoschool.example/other", 340),
    link("Aperture explained - YouTube", "https://www.youtube.com/watch?v=abc", 400),
    link("Aperture - Wikipedia", "https://en.wikipedia.org/wiki/Aperture", 900),
    link("Understanding Aperture - Camera Notes", "https://cameranotes.example/aperture", 1400),
    link("Aperture basics for beginners", "https://basics.example/a", 1900),
]
FILL = "This is a paragraph about something that has little to do with it, and it goes on for a while so that the page is full of text. " * 3
TEXTS = {
    "https://lenspedia.example/mounts": ["Lens mounts", "Minolta Rokkor", "Nikon Nikkor F", FILL],
    "https://www.fotoschool.example/guide": ["Menu", "What is aperture", "Aperture is the opening in a lens", "through which light passes to enter the camera.", FILL],
    "https://en.wikipedia.org/wiki/Aperture": ["Aperture", "In optics, the", "aperture", "of an optical system is a hole that primarily limits light.", FILL],
    "https://cameranotes.example/aperture": ["Aperture is measured in f-stops, and a low number means a wide opening.", FILL],
    "https://basics.example/a": ["Aperture is one of three parts of exposure in every camera.", FILL],
}
TEXTS = {url: [*texts[:-1], f"{url.split('/')[2]}: {texts[-1]}"] for url, texts in TEXTS.items()}  # no two pages say the same
COPIED = {
    "Old Lens": "none",
    "What Is Aperture?": "Aperture is the opening in a lens through which light passes to enter the camera.",
    "Wikipedia": '- "In optics, the aperture of an optical system is a hole that primarily limits light."\nAn aperture is a kind of door for light in every camera.',
    "Camera Notes": "Aperture is measured in f-stops, and a low number means a wide opening.",
    "basics": "Aperture is one of three parts of exposure in every camera.",
}


class Browser(steps.Steps):
    def __init__(self, task, texts=TEXTS):
        self.task, self.provider, self.eyes, self.table, self.space = task, SimpleNamespace(brief=True), object(), None, NORM1000
        self.cfg = SimpleNamespace(dry_run=False, guide=False, max_seconds=300)
        self.at, self.texts, self.ran, self.hints = "https://www.google.com/search?q=camera+aperture", texts, [], []
        self.ring = SimpleNamespace(newest=lambda: Frame(b"", 1440, 900, 1.0), changes=1)
        self.clock, self._started = SimpleNamespace(now=lambda: self.time), 0.0
        self.time, self.gate = 5.0, SimpleNamespace(confirmations=False)
        self._ran, self._ran_changes = [parse_line('open "https://www.google.com/search?q=camera+aperture"')], [0]
        self._result, self._page_answer, self._screens, self._clicks, self._reading = None, "", 0, [], None
        self._searched = "camera aperture"
        self.page_text, self.whole_page, self.page_address = self.read, self.links, self.address

    async def read(self):
        return ["Tab one", "Tab two", *self.texts.get(self.at, [])], []

    async def links(self, _frame):
        return RESULTS

    async def address(self):
        return self.at

    def frontmost_app(self):
        return "Zen"

    def _stopping(self):
        return False

    def _log(self, *_a, **_k):
        pass

    async def go(self):
        for _ in range(12):
            written = await self._research(self.ring.newest())
            self.ran += written.split("\n")
            if not written or not written.startswith('open "http'):
                return written
            self.at = parse_line(written).args["text"]


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(steps, "blank_page", lambda *_: False)
    monkeypatch.setattr(sources, "LOAD_S", 1.2)

    async def nothing(*_a, **_k):
        return ""

    async def ask(_provider, prompt, _frame, *_a, **_k):
        if "Reply with only their numbers" in prompt:
            return "1, 2, 3, 4"
        if prompt.startswith("These sentences are"):
            return "The aperture is the opening in a lens that lets light in."
        return next((said for title, said in COPIED.items() if f'page "{title}' in prompt or title in prompt.split("---")[0]), "none")

    monkeypatch.setattr(steps, "answer_from_page", nothing)
    monkeypatch.setattr(steps, "_ask", nothing)
    monkeypatch.setattr(sources, "_ask", ask)


def opened(page):
    return [parse_line(r).args["text"] for r in page.ran if r.startswith('open "http')]


def test_three_websites_are_quoted_and_one_that_does_not_answer_is_left_out():
    page = Browser(SAID)
    end = asyncio.run(page.go())
    assert opened(page) == ["https://lenspedia.example/mounts", "https://www.fotoschool.example/guide", "https://en.wikipedia.org/wiki/Aperture", "https://cameranotes.example/aperture"]
    lines = end.split("\n")
    assert lines[:2] == ['open "Notes"', "press cmd+n"] and lines[-1].startswith("done") and "3 websites" in lines[-1]
    note = "".join(parse_line(line).args["text"] for line in lines if line.startswith("type")).split("\n")
    assert note[:2] == ["Camera aperture", "The aperture is the opening in a lens that lets light in."]
    assert note[2:] == [
        '- "Aperture is the opening in a lens through which light passes to enter the camera." \u2014 Fotoschool (fotoschool.example)',
        '- "In optics, the aperture of an optical system is a hole that primarily limits light." \u2014 Wikipedia (wikipedia.org)',
        '- "Aperture is measured in f-stops, and a low number means a wide opening." \u2014 Camera Notes (cameranotes.example)',
    ]


def test_without_a_note_it_is_an_answer():
    end = asyncio.run(Browser("Research camera apertures on two websites and give me a summary").go())
    assert end.startswith('answer "Camera aperture') and "fotoschool.example" in end and "wikipedia.org" in end and "cameranotes" not in end


def test_a_page_that_never_loads_is_left_out():
    page = Browser(SAID, {k: v for k, v in TEXTS.items() if "wikipedia" not in k})
    end = asyncio.run(page.go())
    assert "wikipedia.org" not in end and "basics.example" in end and "3 websites" in end


def test_no_page_says_it():
    page = Browser("Research camera apertures on a few websites and give me a summary", {})
    end = asyncio.run(page.go())
    assert len(opened(page)) == 5 and end.startswith("answer") and "did not find the answer" in end and "\u201c" not in end


def test_it_ends_in_time_with_what_it_has():
    page = Browser(SAID)
    page.time = 280.0
    assert asyncio.run(page.go()).startswith("answer")  # nothing was read, and nothing is made up


def test_a_sentence_the_model_made_up_is_no_quote():
    page = ["The iris", "opens and closes to let light in, as in an eye."]
    assert sources.really_there("The iris opens and closes to let light in, as in an eye.\nThe iris is a muscle that opens wide at night.", page) == ["The iris opens and closes to let light in, as in an eye."]


def test_the_links_of_the_results():
    links = sources.result_links(RESULTS)
    assert [s.host for s in links] == ["lenspedia.example", "fotoschool.example", "wikipedia.org", "cameranotes.example", "basics.example"]


@pytest.mark.parametrize(("several", "pages"), [(True, 4), (False, 2)])
def test_code_may_open_more_than_two_pages(monkeypatch, several, pages):
    """A model that looks something up is stopped at two; these are opened by code, each once."""
    import brain_host
    from test_brain import make

    brain_host.as_brain_host(monkeypatch, "macos")
    brain, provider, _, _ = make([""], max_turns=12, platform="macos")
    provider.brief = True
    brain._sources = sources.Sources(3) if several else None
    lines = [f'open "https://site{i}.example/a"' for i in range(4)] + ['answer "There."\ndone "answered"']
    ran = []

    async def research(_frame):
        brain._fresh_step()
        return lines.pop(0) if lines else ""

    async def no(*_a, **_k):
        return ""

    brain._research, brain._search_first = research, no
    brain.print = ran.append
    asyncio.run(brain.run("Who won the 2025 World Series? Check several websites"))
    assert sum("enough pages opened" in r for r in ran) == 4 - pages, ran


def test_a_drawn_formula_is_no_quote():
    """26 December, the real page of Wikipedia."""
    from qwenfall.brain.sources import really_there

    formula = "The amount of light is proportional to the area of the entrance pupil, equal to: A r e a = \u03c0 ( D) = \u03c0 ( f N)"
    plain = "The lens aperture is usually specified as an f-number, the ratio of focal length to a - b in f / 2."
    assert really_there(f"{formula}\n{plain}", [formula, plain]) == [plain]
