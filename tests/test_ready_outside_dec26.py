"""26 December, Zen: "Summarize this video" with an earlier question in Ask's panel. The panel's own "Summarize the video" was
scrolled out of it and still listed, over the player. It was clicked there, nothing was asked, and the transcript was read."""

import asyncio
from types import SimpleNamespace

import pytest

from qwenfall.brain import steps
from qwenfall.brain import video_asks as va
from test_ask_panel_dec26 import Panel

EARLIER = "At what time in the video is the part where he talks about the case?"
HEAD = {"role": "AXStaticText", "value": "Ask about this video", "x": 1138, "y": 611, "w": 146, "h": 21}
READY = {"role": "AXButton", "title": "Summarize the video", "x": 1132, "y": 306, "w": 414, "h": 49}
FIELD = {"role": "AXTextArea", "title": "Ask a question...", "x": 1132, "y": 926, "w": 386, "h": 35}


def page_with(monkeypatch, controls):
    async def quick(_s):
        return None

    monkeypatch.setattr(steps.asyncio, "sleep", quick)
    clock = iter(range(100000))
    monkeypatch.setattr(steps, "time", SimpleNamespace(monotonic=lambda: next(clock) / 10))
    page = Panel([el for el in controls if el["y"] < 1018])

    async def text():
        return ["Title", "Ask about this video", EARLIER, "AI can make mistakes"], ["Summarize the video"]

    page.page_text = text
    page._asks = va.VideoAsk("summary", va.TO_GEMINI, stage="panel", presses=1, downs=1, down=657)
    return page


@pytest.mark.parametrize("lower", [100, 200, 300, 400])
def test_the_ready_question_over_the_player_is_not_clicked(monkeypatch, lower):
    page = page_with(monkeypatch, [{**el, "y": el["y"] + lower} for el in (HEAD, READY, FIELD)])
    assert asyncio.run(page._about_video(page.frame, 3)).startswith("scroll") and page._asks.stage == "panel"
    page.shown = [HEAD, READY, FIELD]
    line = asyncio.run(page._about_video(page.frame, 4))
    assert line.startswith("click ") and "Ask a question" in line and page._asks.stage == "type"


def test_the_ready_question_in_the_panel_is_clicked(monkeypatch):
    page = page_with(monkeypatch, [HEAD, {**READY, "y": 660}])
    line = asyncio.run(page._about_video(page.frame, 3))
    assert line.startswith("click ") and "Summarize the video" in line and page._asks.stage == "read"
