"""28 December: less waiting around a video. The button for the transcript is reached in one scroll, the model reads the
transcript while the page goes back up, and a time that the panel made into a link is not waited on. Made-up videos."""

import asyncio
from types import SimpleNamespace

from tantis.brain import steps
from tantis.brain import video_asks as va
from test_video_asks import Model
from test_video_page_dec25 import Theater


class Long(Theater):
    """The description is long: the button is many screens down, and the page says where."""

    def __init__(self, *a, at=4600, **kw):
        super().__init__(*a, **kw)
        self.button = at

    def all(self):
        return [{**o, "y": self.button} if o["title"] == "Show transcript" else o for o in super().all()]

    async def whole_page(self, _frame):
        return [{**o, "y": o["y"] - self.depth} for o in self.all()]


def test_a_button_far_down_is_reached_in_one_scroll():
    page = Long("Can you skip to where he talks about the battery?", Model("1:04"))
    assert asyncio.run(page.go()) == 'done "Skipped to 1:04"', page.ran
    assert [n for n, _ in page.pressed] == ["...more", "Show transcript"]
    downs = [int(r.split()[4]) for r in page.ran if r.startswith("scroll") and int(r.split()[4]) > 0]
    assert len(downs) == 2 and downs[-1] > 3000 and page.depth == 0, page.ran  # one before "more", one to the button


def test_the_model_reads_while_the_page_goes_back_up(monkeypatch):
    seen = []

    def read(_provider, said, v, stopping=None):
        seen.append(len(page.ran))  # how far the task was when it was asked

        async def answer():
            return "1:04"

        return answer()

    monkeypatch.setattr(va, "from_transcript", read)
    page = Long("Can you skip to where he talks about the battery?", Model("1:04"))
    assert asyncio.run(page.go()) == 'done "Skipped to 1:04"', page.ran
    after = next(i for i, r in enumerate(page.ran) if "Show transcript" in r) + 1
    assert seen == [after]  # before the scroll back, and only once


def test_the_field_is_looked_at_before_the_first_wait(monkeypatch):
    slept = []

    async def sleep(s):
        slept.append(s)

    monkeypatch.setattr(steps, "asyncio", SimpleNamespace(sleep=sleep))
    page = Long("x", Model("no"))

    async def named(*_a, **_k):
        return 10, 10, "Ask a question"

    page._named = named
    assert asyncio.run(page._at_rest(steps._ASK_FIELD)) == (10, 10, "Ask a question")
    assert slept == [0.3, 0.3]  # still for as long as before


def test_a_linked_time_is_taken_after_one_more_look(monkeypatch):
    now, question = [0.0], "At what time does he say it?"

    async def sleep(s):
        now[0] += s

    monkeypatch.setattr(steps, "asyncio", SimpleNamespace(sleep=sleep))
    monkeypatch.setattr(steps, "time", SimpleNamespace(monotonic=lambda: now[0]))
    page = Long("x", Model("no"))
    page.provider = SimpleNamespace(brief=False)

    async def text():
        return ["Title", question, "1:14", "AI can make mistakes"], ["Like", "1:14"]

    page.page_text = text
    assert "1:14" in asyncio.run(page._gemini_says(va.VideoAsk("moment", question, stage="read")))
    assert now[0] == 0.5
