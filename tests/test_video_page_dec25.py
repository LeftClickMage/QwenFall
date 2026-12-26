"""25 December, 20:46 to 20:54, on videos in theater mode: the description was never opened and the page gone through six
times for a transcript; after a skip that Gemini told of, the page stayed below the player; and an Ask panel that was just
opened passed for closed, so that it was pressed shut. Made-up videos."""

import asyncio

import pytest

from qwenfall.brain import steps
from qwenfall.commands import parse_line
from qwenfall.skips import pressed
from test_video_asks import LINES, Model, Page, el


class Theater(Page):
    """The player fills the screen; the row with Like is below it, and the description below that. `y`: where a thing is on
    the page, at the top of which the closed side menu has a "Show more" of its own."""

    _player_shows = steps.Steps._player_shows

    def __init__(self, task, model, misses=0, menu=True, **kw):
        super().__init__(task, model, **kw)
        self.misses, self.menu, self.open, self.pressed, self.at = misses, menu, False, [], 2

    def _windows(self):
        return [[0, 40, 1440, 860]]

    def all(self):
        out = [{**el("", 20, 850, "AXSlider", value=f"{self.at} of 843"), "w": 1400}, el("Theater mode (t)", 800, 860)]
        out += [{**el("Show more", 130, 560), "w": 60}] if self.menu else []
        out += [el("Subscribe to Nora Films", 300, 960), el("Dislike this video", 600, 960), el("Share", 680, 960)]
        out += [el("Ask", 760, 960)] if self.ask else []
        long = 900 if self.open else 0
        out += [el("Show less" if self.open else "...more", 420, 1080 + long)]
        out += [el("Show transcript", 100, 1700)] if self.open and self.has_transcript else []
        return [*out, el("Show more", 100, 1500 + long), el("Show less", 100, 5000)][: None if self.depth > 900 else -1]

    async def controls(self, frame):
        return [{**o, "y": o["y"] - self.depth} for o in self.all() if o["y"] - self.depth + o["h"] > 0 and o["y"] - self.depth < 900]

    async def page_text(self):
        return (["Title", *LINES] if self.state == "lines" else ["Title"]), [o["title"] for o in self.all() if o["title"] and o["y"] < 5000]

    def act(self, cmd, line):
        if cmd.verb == "press":  # the bar follows the keys
            self.at = 0 if line == "press 0" else self.at + pressed([line])
        if cmd.verb != "click":
            return super().act(cmd, line)
        x, y = (round(int(v) * s / 1000) for v, s in zip(line.split()[1:3], (1440, 900), strict=True))
        hit = next((o for o in self.all() if o["x"] <= x <= o["x"] + o["w"] and o["y"] <= y + self.depth <= o["y"] + o["h"]), None)
        name = hit["title"] if hit else "the video"
        self.pressed.append((name, hit and hit["y"]))
        if name == "...more":
            self.misses, self.open = self.misses - 1, self.misses <= 0
        elif name == "Show transcript":
            self.state = "lines"


@pytest.mark.parametrize("menu", [True, False])
@pytest.mark.parametrize("misses", [0, 1])
def test_the_description_is_opened_and_it_is_seen_that_it_opened(menu, misses):
    page = Theater("Can you skip to where he talks about the battery?", Model("1:04"), menu=menu, misses=misses)
    assert asyncio.run(page.go()) == 'done "Skipped to 1:04"', page.ran
    assert page.pressed == [("...more", 1080)] * (1 + misses) + [("Show transcript", 1700)]
    downs = [r for r in page.ran if r.startswith("scroll") and int(r.split()[4]) > 0]
    assert len(downs) <= 2 and page.depth == 0


def test_an_open_description_without_a_transcript_ends_soon():
    page = Theater("Can you skip to where he talks about the battery?", Model("1:04"), has_transcript=False)
    assert asyncio.run(page.go()) == 'done "answered"' and "no transcript" in page.ran[-2]
    downs = [r for r in page.ran if r.startswith("scroll") and int(r.split()[4]) > 0]
    assert [n for n, _ in page.pressed] == ["...more"] and len(downs) <= 2 and page.depth == 0


class Panel(Theater):
    """The Ask panel stands below the player, beside the row with Like. Its ready questions reach under its field."""

    def __init__(self, *a, field=True, foot=False, moves=0, **kw):
        super().__init__(*a, ask="row", **kw)
        self.field, self.foot, self.moves, self.asked_ready, self.stars = field, foot, moves, False, 0

    def all(self):
        out = super().all()
        if self.state in ("panel", "answered"):
            out += [{**el("", 1000, 1310, "AXStaticText", value="Ask about this video"), "w": 146, "h": 21}]
            out += [{**el("Summarize the video", 1000, 1400), "w": 380, "h": 60}, {**el("Recommend related content", 1000, 1340), "w": 380, "h": 50}]
            if self.field:
                out += [{**el("", 1010, 1410, "AXTextField", placeholder="Ask a question..."), "w": 360, "h": 30}]
        return out

    async def page_text(self):
        texts, buttons = await Theater.page_text(self)
        if self.state == "answered":
            return ["Title", self.question, "At 3:10 he opens the box.", "AI can make mistakes"], buttons
        return [*texts, *(["AI can make mistakes"] if self.foot and self.state == "panel" else [])], buttons

    def act(self, cmd, line):
        if cmd.verb == "click":
            x, y = (round(int(v) * s / 1000) for v, s in zip(line.split()[1:3], (1440, 900), strict=True))
            if '"Ask"' in line:
                self.stars += 1
                self.state = "page" if self.state == "panel" else "panel"
                self.depth += self.moves  # the page goes to the panel by itself
                return
            if "Ask a question" in line:
                assert 1410 <= y + self.depth <= 1440
                return
            if "Summarize the video" in line:
                self.asked_ready, self.question, self.state = True, "Summarize the video", "answered"
                return
        super().act(cmd, line)


@pytest.mark.parametrize("foot", [True, False])
@pytest.mark.parametrize("moves", [0, 600])
def test_the_open_panel_is_seen_and_asked(foot, moves):
    page = Panel("Summarize this video.", Model("no"), foot=foot, moves=moves)
    assert asyncio.run(page.go()) == f'done "{steps.GEMINI_SUMMED}"', page.ran
    assert page.stars == 1 and page.question == "summarize video in a concise way" and not page.asked_ready


def test_without_a_field_its_ready_question_is_pressed():
    page = Panel("Summarize this video.", Model("no"), field=False)
    assert asyncio.run(page.go()) == f'done "{steps.GEMINI_SUMMED}"', page.ran
    assert page.asked_ready and page.stars == 1


@pytest.mark.parametrize("moves", [0, 600])
def test_after_gemini_told_the_time_the_player_is_in_sight(moves):
    page = Panel("Skip to the part where he opens the box", Model("no"), moves=moves)
    page._video_bar = lambda *a, **k: asyncio.sleep(0)  # no bar to read: the keys are trusted
    assert asyncio.run(page.go()) == 'done "Skipped to 3:10"', page.ran
    assert page.depth == 0 and page.stars == 1


def test_the_line_up_can_be_read():
    page = Theater("Skip to where he laughs", Model("no"))
    assert parse_line(page._to_the_top(False)).args["dy"] == -9000
