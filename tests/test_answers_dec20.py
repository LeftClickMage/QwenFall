"""20 December, late afternoon: an answer 1900 characters long that said the same
five sentences twice, a look-up cut at 40 letters, a YouTube video read as the
website, and "the page does not show it" taken for the answer."""

import asyncio
from types import SimpleNamespace

import pytest

from qwenfall.brain import look, steps, unsure
from qwenfall.brain.answers import wants_lookup
from qwenfall.brain.clean import short_answer, tidy
from qwenfall.commands import NORM1000, parse_line
from qwenfall.types import Frame
from qwenfall.websites import google_search

HORSE = (
    "The Greeks gave the Trojan horse to the Trojans by hiding soldiers inside the hollow wooden horse. "
    "They left it outside the city gates as a gift, pretending to have finished the war. "
    "The Trojans brought it into the city."
)
BEACH = (
    HORSE + " The Odyssey movie shows the scene on a beach because the beach is a boundary. "
    "The beach is a liminal space. The beach setting emphasizes the isolation of the Trojans. "
    "The beach also serves as a visual metaphor. The beach also serves as a visual metaphor. "
    "Finally, the beach marks a turning point. The beach is a liminal space."
)


def test_a_follow_up_does_not_write_the_last_answer_again_nor_a_sentence_twice():
    said = tidy(BEACH, HORSE)
    assert said.startswith("The Odyssey movie shows the scene on a beach") and "hollow wooden horse" not in said
    assert said.count("visual metaphor") <= 1 and said.count("liminal") <= 1
    lines = said.split("\n")
    assert len(lines) == 5 and all(line.startswith("- ") for line in lines[1:])  # one sentence, four points


def test_a_short_answer_stays_as_it_is():
    assert tidy(HORSE) == HORSE
    assert tidy("Yes. It is 30.") == "Yes. It is 30."


def test_what_is_laid_out_or_long_on_purpose_keeps_its_length():
    steps_ = "Steps:\n1. Integrate a(t).\n2. Apply v(0).\n3. Integrate v(t).\n4. Apply p(0)."
    assert tidy(steps_) == steps_
    essay = " ".join(f"Sentence number {n} of the essay." for n in range(1, 9))
    assert tidy(essay, short=False) == essay
    assert not short_answer("Write me an essay about Rome") and not short_answer("Solve question 7")
    assert short_answer("How did the Greeks give the Trojan horse to the Trojans?")


@pytest.mark.parametrize(
    "said, looked_up",
    [
        (
            "If they left it outside the city gates, why did the Odyssey movie by Christopher Nolan show it on a beach?",
            True,
        ),
        ("What happens in the new Dune movie?", True),
        ("Who won the 2025 World Series?", True),
        ("What is Nolan's latest film about?", True),
        ("How did the Greeks give the Trojan horse to the Trojans?", False),
        ("What is ambient occlusion?", False),
        ("Open the latest episode", False),  # nothing to answer
    ],
)
def test_recent_things_and_one_film_are_looked_up(said, looked_up):
    assert wants_lookup(said) == looked_up


@pytest.mark.parametrize(
    "said, asked",
    [
        ("How did the Greeks give the Trojan horse to the Trojans?", True),
        ("Who is the CEO of Nvidia?", True),
        ("What is 23 times 17?", False),
        ("What is on my screen?", False),
        ("Write me a poem about rain", False),
        ("Hello there", False),
        ("Why did the Odyssey movie by Christopher Nolan show it on a beach?", False),  # looked up anyway
    ],
)
def test_which_questions_the_model_is_asked_about(said, asked):
    assert unsure.may_be_unsure(said) == asked


class Says:
    brief, name = True, "test"

    def __init__(self, reply):
        self.reply = reply

    async def stream(self, *a, **kw):
        yield self.reply


def test_unsure_means_looked_up():
    assert asyncio.run(unsure.unsure(Says("unsure"), "Who is the CEO of Nvidia?"))
    assert not asyncio.run(unsure.unsure(Says("sure"), "How did the Greeks give the Trojan horse?"))
    assert unsure.to_look_up("Who is the CEO of Nvidia?") == "Who is the CEO of Nvidia? Look it up online."
    assert wants_lookup(unsure.to_look_up("Who is the CEO of Nvidia?"))


def test_the_whole_question_is_searched():
    address = google_search("What is ambient occlusion in computer graphics")
    assert address.endswith("q=What+is+ambient+occlusion+in+computer+graphics")
    long = google_search("word " * 40)
    assert len(long.split("q=")[1].replace("+", " ")) <= 100 and not long.endswith("+")


def test_the_page_does_not_say_it_is_no_answer():
    page = Frame(b"", 100, 100, 0.0)
    for reply, kept in [
        ("The page does not show what ambient occlusion is.", False),
        ("This video doesn't mention it.", False),
        ("It does not have a fixed value: it depends on the scene.", True),
        ("Ambient occlusion darkens creases and corners where light is blocked.", True),
    ]:
        assert bool(asyncio.run(look.answer_from_page(Says(reply), page, "What is ambient occlusion?"))) == kept, reply


class Browser(steps.Steps):
    """Google's results; the first result is a YouTube video, the second a website."""

    def __init__(self, task):
        self.task, self.provider, self.eyes, self.table, self.space = task, Says(""), object(), None, NORM1000
        self.cfg = SimpleNamespace(dry_run=False, guide=False)
        self.frames = {name: Frame(b"", 1440, 900, float(i)) for i, name in enumerate(("results", "video", "site"))}
        self.page, self.ran, self.hints = "results", [], []
        self.ring = SimpleNamespace(
            newest=lambda: self.frames[self.page], changes=1
        )  # the results came after the search
        self._ran = [parse_line('open "https://www.google.com/search?q=ambient+occlusion"')]
        self._ran_changes, self._result, self._page_answer = [0], None, ""
        self._screens, self._clicks = 0, []

    def frontmost_app(self):
        return "Orion"

    def _stopping(self):
        return False

    def _log(self, *a, **kw):
        pass

    async def _controls_now(self, frame):
        return []

    async def _new_frame(self, before, seconds, same=None):
        return self.ring.newest()

    async def _named(self, names, roles=None, beside=None):
        return (100, 100, "Pause (k)") if self.page == "video" and names is steps._VIDEO_PAGE else None

    async def go(self):
        for _ in range(12):
            written = await self._research(self.ring.newest())
            for line in written.split("\n"):
                self.ran.append(line)
                if line.startswith(("answer", "done")):
                    continue
                if line.startswith("click"):
                    self.page = "video" if "Video" in line else "site"
                elif line == "press cmd+[":
                    self.page = "results"
            if written.startswith("answer") or not written:
                return written


def test_research_skips_a_video_and_reads_a_website(monkeypatch):
    async def ask(_provider, prompt, frame, *a, **kw):
        return (
            "Ambient Occlusion Explained - YouTube Video\nAmbient occlusion - Wikipedia"
            if prompt.startswith("The user asked")
            else ""
        )

    async def reads(_provider, frame, _task, _before=""):
        return "Ambient occlusion darkens creases where light is blocked." if frame.t == 2.0 else ""

    async def find(_eyes, _name, _frame):
        return (200, 300)

    monkeypatch.setattr(steps, "_ask", ask)
    monkeypatch.setattr(steps, "answer_from_page", reads)
    monkeypatch.setattr(steps, "find", find)
    monkeypatch.setattr(steps, "blank_page", lambda *_: False)
    monkeypatch.setattr(steps, "same_page", lambda a, b, *_: a is b)
    page = Browser("Can you research about what ambient occlusion is and then generate a summary?")
    end = asyncio.run(page.go())
    assert end.startswith('answer "Ambient occlusion darkens creases')
    clicks = [r for r in page.ran if r.startswith("click")]
    assert "YouTube" in clicks[0] and "Wikipedia" in clicks[1] and "press cmd+[" in page.ran


def test_research_that_finds_nothing_answers_from_what_it_knows(monkeypatch):
    """20 December, 17:51: "research about hamburgers and then give me a summary" ended with nothing."""

    async def ask(_provider, prompt, frame, *a, **kw):
        if prompt.startswith("The user asked"):
            return "none"
        return (
            "A hamburger is a patty of ground meat in a bun.\n- Often beef\n- Served with toppings"
            if "from what you know" in prompt
            else ""
        )

    async def reads(*a, **kw):
        return ""

    monkeypatch.setattr(steps, "_ask", ask)
    monkeypatch.setattr(steps, "answer_from_page", reads)
    monkeypatch.setattr(steps, "blank_page", lambda *_: False)
    page = Browser("Can you research about hamburgers and then give me a summary?")
    end = asyncio.run(page.go())
    assert end.startswith('answer "A hamburger is a patty') and steps.KNOWN_NOTE in end


def test_research_said_as_an_order_is_researched():
    """20 December, 19:56: "Research and use websites. What makes a hamburger healthy?" was left to the model."""
    assert steps.asks_the_web("Research and use websites. What makes a hamburger healthy?")
    assert steps.starts_with_search("Research and use websites. What makes a hamburger healthy?")
    assert steps.asks_the_web("Can you research about hamburgers and then give me a summary?")


class PopupBrowser(Browser):
    """The website has a newsletter box over it until it is closed."""

    def __init__(self, task, boxed=True):
        super().__init__(task)
        self.popup, self.boxed = True, boxed

    async def _controls_now(self, frame):
        if self.page == "site" and self.popup:
            layer = "dialog" if self.boxed else None
            return [
                dict(role="AXButton", title="Subscribe", x=700, y=500, w=120, h=40, enabled=True, layer=layer),
                dict(role="AXButton", title="No thanks", x=700, y=560, w=120, h=40, enabled=True, layer=layer),
                dict(role="AXButton", title="Close menu", x=20, y=20, w=40, h=40, enabled=True),
            ]
        return []

    async def go(self):
        for _ in range(14):
            written = await self._research(self.ring.newest())
            for line in written.split("\n"):
                self.ran.append(line)
                if '"No thanks"' in line or "escape" in line:
                    self.popup = False
                elif line.startswith("click"):
                    self.page = "video" if "Video" in line else "site"
                elif line == "press cmd+[":
                    self.page = "results"
            if written.startswith("answer") or not written:
                return written


@pytest.mark.parametrize("boxed", [True, False])
def test_a_popup_over_the_page_is_closed_and_the_page_read(monkeypatch, boxed):
    """20 December, 19:56: a newsletter sign-up hid the article, and the 4B scrolled under it and gave up."""
    page = None

    async def ask(_provider, prompt, frame, *a, **kw):
        if prompt.startswith("The user asked"):
            return "Is a Hamburger Healthy? - Harvard Health"
        if prompt.startswith("Do not write commands now. Answer one question about the screenshot: is a pop-up over"):
            return "yes" if page.popup else "no"
        return ""

    async def reads(_provider, frame, _task, _before=""):
        return (
            "Lean meat, a whole-grain bun and vegetables make it healthier."
            if frame.t == 2.0 and not page.popup
            else ""
        )

    async def find(_eyes, _name, _frame):
        return (200, 300)

    monkeypatch.setattr(steps, "_ask", ask)
    monkeypatch.setattr(look, "_ask", ask)
    monkeypatch.setattr(steps, "answer_from_page", reads)
    monkeypatch.setattr(steps, "find", find)
    monkeypatch.setattr(steps, "blank_page", lambda *_: False)
    monkeypatch.setattr(steps, "same_page", lambda a, b, *_: a is b)
    page = PopupBrowser("Research and use websites. What makes a hamburger healthy?", boxed=boxed)
    end = asyncio.run(page.go())
    assert end.startswith('answer "Lean meat') and any('"No thanks"' in r for r in page.ran)
    assert not any("Close menu" in r or "Subscribe" in r for r in page.ran)


@pytest.mark.parametrize(
    "name",
    [
        "No thanks, I don't want tips",
        "Continue in browser",
        "Stay on this site",
        "Close chat",
        "Continue without supporting us",
        "Block",
    ],
)
def test_more_names_close_a_popup_inside_its_box(name):
    """20 December, the pop-up bench: these were left open, and Escape did nothing."""
    assert steps.CLOSES.fullmatch(name) or steps.CLOSES_IN_BOX.fullmatch(name)


@pytest.mark.parametrize(
    "name", ["Close look at sodium", "Close-up gallery", "Continue reading", "Subscribe", "Accept all", "Open the app"]
)
def test_page_controls_are_not_taken_for_a_popup_close(name):
    assert not steps.CLOSES.fullmatch(name)
    assert name.startswith("Close") or not steps.CLOSES_IN_BOX.fullmatch(name)


def test_a_close_that_closes_nothing_is_not_clicked_again(monkeypatch):
    """20 December, the bench: a price card in the article was taken for a pop-up and its No thanks clicked twice."""

    async def ask(_provider, prompt, frame, *a, **kw):
        return "yes"

    monkeypatch.setattr(look, "_ask", ask)
    page = PopupBrowser("What makes a hamburger healthy?", boxed=False)
    page.page = "site"
    r = steps.Result(None)
    frame = page.ring.newest()
    first = asyncio.run(page._close_popup(frame, r, looked=True))
    assert '"No thanks"' in first
    assert asyncio.run(page._close_popup(frame, r, looked=True)) == ""


def test_escape_is_pressed_once_for_a_wall(monkeypatch):
    """A paywall has no way out: Escape once, then the page is left as it is."""
    page = PopupBrowser("What makes a hamburger healthy?", boxed=True)
    page.page = "site"

    async def controls(frame):
        return [dict(role="AXButton", title="Subscribe", x=700, y=500, w=120, h=40, enabled=True, layer="dialog")]

    page._controls_now = controls
    r = steps.Result(None)
    frame = page.ring.newest()
    assert asyncio.run(page._close_popup(frame, r, looked=False)) == "press escape"
    assert asyncio.run(page._close_popup(frame, r, looked=False)) == ""
