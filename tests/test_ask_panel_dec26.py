"""26 December, YouTube in Safari and Zen: Ask answered "10:33" as a link by the name of "10 minutes, 33 seconds". It was waited for
until the time was up. A click that missed Ask's field sent the question to the page, and a Tab out of it took the page away."""

import asyncio
import time
from types import SimpleNamespace

import pytest

from tantis.brain import steps
from tantis.brain import video_asks as va
from tantis.types import Frame

ASKED = "At what time in the video is the part where he explains the sigmoid function? Reply with only the timestamp."
BUBBLE = {"role": "AXStaticText", "value": ASKED, "x": 1175, "y": 647, "w": 315, "h": 33}
LINK = {"role": "AXLink", "label": "10 minutes, 33 seconds", "title": "10 minutes, 33 seconds", "x": 1138, "y": 728, "w": 35, "h": 17, "url": "https://www.youtube.com/watch?t=633s"}
CHAPTER = {**LINK, "x": 34, "y": 900, "url": "https://www.youtube.com/watch?v=abc&t=67s", "label": "1 minute, 7 seconds"}
VIDEO = {**LINK, "x": 1138, "y": 990, "label": "Gradient descent", "url": "https://www.youtube.com/watch?v=xyz&t=120s"}
FIELD = {"role": "AXTextArea", "title": "Ask a question...", "x": 1128, "y": 924, "w": 386, "h": 35}


def test_the_time_is_a_link():
    assert va.linked_times([VIDEO, CHAPTER, LINK, BUBBLE], ASKED) == ["10:33"]
    assert va.linked_times([{**LINK, "url": "https://www.youtube.com/watch?t=3725s", "label": "1 hour, 2 minutes, 5 seconds"}, BUBBLE], ASKED) == ["1:02:05"]


@pytest.mark.parametrize("page", [[LINK], [CHAPTER, BUBBLE], [VIDEO, BUBBLE], [{**LINK, "y": 300}, BUBBLE], []])
def test_other_links_are_no_answer(page):
    assert va.linked_times(page, ASKED) == []


class Panel(steps.Steps):
    def __init__(self, controls, focus=None):
        self.shown, self.focus, self._screens, self._clicks, self.ran = controls, focus, 0, [], []
        self.frame = Frame(b"", 1568, 1018, 0.0)
        self.ring, self.table = SimpleNamespace(newest=lambda: self.frame), None

    async def controls(self, _frame):
        return self.shown

    async def _controls_now(self, _frame):
        return self.shown

    def _in_text_field(self):
        return False

    def resting_focus(self):
        return self.focus

    def _stopping(self):
        return False

    def frontmost_app(self):
        return "Safari"

    def _log(self, *a, **k):
        pass

    def _windows(self):
        return []


def test_the_link_itself_is_clicked():
    page = Panel([BUBBLE, LINK, FIELD])
    assert asyncio.run(page._time_in_panel(633))[:2] == (1155, 736)
    assert asyncio.run(page._time_in_panel(600)) is None


def test_nothing_is_typed_without_the_cursor(monkeypatch):
    """The field is clicked again where it is now, twice at most; then the transcript is read, and nothing was typed."""

    async def quick(_s):
        return None

    monkeypatch.setattr(steps.asyncio, "sleep", quick)
    clock = iter(range(100000))
    monkeypatch.setattr(steps, "time", SimpleNamespace(monotonic=lambda: float(next(clock))))
    page = Panel([FIELD], {"role": "AXWebArea"})
    page._asks = va.VideoAsk("moment", ASKED, stage="type", spot=(1321, 700))
    page.page_text = None
    lines = [asyncio.run(page._about_video(page.frame, n)) for n in (2, 3)]
    assert all(line.startswith("click ") for line in lines) and page._asks.tries == 2
    assert not asyncio.run(page._about_video(page.frame, 4)).startswith("type") and not page._asks.asked


def test_a_bar_out_of_sight_is_looked_for_before_done_is_said():
    page = Panel([])
    page._skip_due, page._ads_skipped = None, 0
    page._landing = steps.Landing(633, 0, 550, 'done "Skipped to 10:33"', 1119, time.monotonic())
    first = asyncio.run(page._skip_checked(page.frame))
    assert first.startswith("scroll") and " -9000" in first
    page.shown = [{"role": "AXSlider", "title": "Seek slider", "x": 25, "y": 734, "w": 1070, "h": 7, "value": "550 of 1119"}]
    assert asyncio.run(page._skip_checked(page.frame)).startswith("press l")
    page.shown[0]["value"] = "633 of 1119"
    assert asyncio.run(page._skip_checked(page.frame)) == 'done "Skipped to 10:33"'


def bar(at):
    return {"role": "AXSlider", "title": "Seek slider", "x": 25, "y": 734, "w": 1070, "h": 7, "value": f"{at} of 1119"}


@pytest.mark.parametrize(("at", "ends"), [(633, True), (640, True), (3, False)])
def test_a_clicked_link_is_checked(monkeypatch, at, ends):
    async def quick(_s):
        return None

    monkeypatch.setattr(steps.asyncio, "sleep", quick)
    page = Panel([bar(at)])
    page._asks, page._skip_due, page._ads_skipped = va.VideoAsk("moment", ASKED, stage="landed", at=633), None, 0
    clock = iter(range(1000))
    monkeypatch.setattr(steps, "time", SimpleNamespace(monotonic=lambda: float(next(clock))))
    line = asyncio.run(page._about_video(page.frame, 3))
    assert (line == 'done "Skipped to 10:33"') is ends and (ends or "press 0" in line)


def test_a_bar_that_stands_still_is_not_corrected_twice():
    page = Panel([bar(550)])
    page._skip_due, page._ads_skipped = None, 0
    page._landing = steps.Landing(632, 0, 550, 'done "Skipped to 10:32"', 1119, time.monotonic())
    assert asyncio.run(page._skip_checked(page.frame)).startswith("press l x8")
    assert asyncio.run(page._skip_checked(page.frame)) == 'done "Skipped to 10:32"'


def test_the_split_label_of_the_panel_is_no_answer():
    assert va.gemini_answer(["Ask about this video", ASKED, "AI can make mistakes, so double-check it. ", "Learn more", "Ask ", "Gemini"], ASKED, ["Gemini"]) == ""


def test_what_the_page_says_of_gemini_is_no_answer():
    assert va.gemini_answer([ASKED, "Gemini is typing"], ASKED, []) == ""
    assert va.gemini_answer([ASKED, "Gemini said", "Around the middle."], ASKED, []) == "Around the middle."


def test_the_field_is_clicked_when_it_stands_still(monkeypatch):
    async def quick(_s):
        return None

    monkeypatch.setattr(steps.asyncio, "sleep", quick)
    page, ys = Panel([FIELD]), iter([1000, 980, 942, 942, 942, 942])

    async def slides(_frame):
        return [{**FIELD, "y": next(ys)}]

    page._controls_now = page.controls = slides
    assert asyncio.run(page._at_rest(steps._ASK_FIELD))[1] == 942 + 17


def test_nothing_is_typed_on_another_page():
    page = Panel([FIELD])
    page._in_text_field = lambda: True  # Gemini's own box

    async def address():
        return "https://gemini.google.com/app"

    page._read_page = address
    page._asks = va.VideoAsk("moment", ASKED, stage="type", spot=(1321, 941))
    line = asyncio.run(page._about_video(page.frame, 3))
    assert line.startswith("say ") and "typed nothing" in line and page._asks.stage == "over"


def link(name, second, x, y=728):
    return {**LINK, "label": name, "title": name, "url": f"https://www.youtube.com/watch?t={second}s", "x": x, "y": y}


@pytest.mark.parametrize(("name", "second", "is_one"), [("1 minute", 60, True), ("2 hours", 7200, True), ("1 hour, 5 minutes", 3900, True), ("45 seconds", 45, True), ("1:00", 60, True), ("", 60, False), ("-", 60, False), ("10 minutes of rain", 60, False)])
def test_a_time_without_seconds(name, second, is_one):
    assert (va.link_time(link(name, second, 1138)) == second) is is_one


@pytest.mark.parametrize("lower", [0, 1])
def test_a_part_from_one_time_to_another_begins_at_the_first(lower):
    """26 December, the owner: "it pressed the 1:23 instead of the 1:00"."""
    page = [BUBBLE, FIELD, link("1 minute, 23 seconds", 83, 1180), link("1 minute", 60, 1138, 728 + lower)]
    assert va.linked_times(page, ASKED) == ["1:00", "1:23"]
    assert va.first_time(" ".join(va.linked_times(page, ASKED))) == 60
    assert asyncio.run(Panel(page)._time_in_panel(60))[:2] == (1155, 736 + lower)


# 26 December, the afternoon: what stood in the panel was not taken, or something else was -------------------------------
FOOT = "AI can make mistakes, so double-check it."
COSTS = "At what time in the video is the part where he talks about how much a transistor costs? Reply with only the timestamp."


def reading(monkeypatch, controls, read, kind="summary", question=va.TO_GEMINI, stage="read", **more):
    """The panel after the question was sent. `read`: the page's text, by the seconds since then."""
    now, pictures, real = [0.0], [], asyncio.sleep

    async def passes(seconds):
        now[0] += seconds
        await real(0)

    async def picture(*_a):
        pictures.append(now[0])
        return ""

    async def text():
        now[0] += 0.05
        return read(now[0]) if callable(read) else (read, [])

    async def shows():
        return True

    monkeypatch.setattr(steps, "asyncio", SimpleNamespace(sleep=passes))
    monkeypatch.setattr(steps, "time", SimpleNamespace(monotonic=lambda: now[0]))
    monkeypatch.setattr(va, "read_answer", picture)
    page = Panel(controls)
    page.provider = page._reading = page._skip_due = page._landing = None
    page._ads_skipped, page._bar_awake, page._fresh_step, page._player_shows, page.page_text = 0, False, lambda: None, shows, text
    page._asks = va.VideoAsk(kind, question, stage=stage, asked=True, spot=(1321, 941), **more)
    page.now, page.pictures = now, pictures
    return page


def turn(page):
    return asyncio.run(page._about_video(page.frame, 5))


def test_what_ask_says_is_not_in_the_video_is_not_looked_for(monkeypatch):
    """The owner: "if the ask panel says explicitly "not in video" don't go looking through the transcript"."""
    page = reading(monkeypatch, [FIELD], ["Title", COSTS, "The video does not mention how much a transistor costs.", FOOT, "What does the video say about datasheets?"], "moment", COSTS)
    line = turn(page)
    # 28 December: short, the panel has the rest.
    assert line.startswith('answer "That is not in this video, YouTube') and "datasheets" not in line
    assert page._asks.stage == "over" and not page.pictures and page.now[0] < 4


@pytest.mark.parametrize("said", [
    "The host runs an experiment with magnets and explains why they repel.", "Reports from three cities show how the flood began.",
    "Working from home with children.", "Searching for gold is what it is about.",
])  # fmt: skip
def test_an_answer_with_a_word_of_the_panel_is_an_answer(monkeypatch, said):
    page = reading(monkeypatch, [FIELD], ["Title", va.TO_GEMINI, said, FOOT])
    assert turn(page).startswith("done ") and page.answer == said and page.now[0] < 4


def test_the_same_answer_a_second_time(monkeypatch):
    said = "The video explains how a transistor works."
    page = reading(monkeypatch, [FIELD], ["Title", va.TO_GEMINI, said, va.TO_GEMINI, said, FOOT], before=["Title", va.TO_GEMINI, said, FOOT])
    assert turn(page).startswith("done ") and page.answer == said and page.now[0] < 4


@pytest.mark.parametrize("said", [["Looking through the video..."], ["Thinking"], [FOOT, "New video: ten cheap laptops", "Sponsored"]])
def test_what_is_no_answer_is_not_taken(monkeypatch, said):
    page = reading(monkeypatch, [FIELD], ["Title", va.TO_GEMINI, *said, FOOT])
    assert not turn(page).startswith(("done", "answer")) and page._asks.stage == "transcript"


def test_an_error_goes_to_the_transcript_at_once(monkeypatch):
    page = reading(monkeypatch, [FIELD], ["Title", COSTS, "Something went wrong. Please try again.", FOOT], "moment", COSTS)
    turn(page)
    assert page._asks.stage == "transcript" and page.now[0] < 4 and not page.pictures


def test_a_look_that_fails_does_not_end_the_wait(monkeypatch):
    said = "The video explains how a transistor works."
    page = reading(monkeypatch, [FIELD], lambda t: None if 2 < t < 3 else (["Title", va.TO_GEMINI, *([said] if t > 8 else []), FOOT], []))
    assert turn(page).startswith("done ") and page.answer == said


def test_a_chapter_below_the_field_is_no_answer():
    low = link("1 minute, 7 seconds", 67, 1138, 985)
    assert va.linked_times([BUBBLE, FIELD, low], ASKED, FIELD["y"]) == []


def test_a_question_that_went_out_of_sight():
    head = {"role": "AXStaticText", "value": "Ask about this video", "x": 1138, "y": 611, "w": 146, "h": 21}
    page = [link("2 minutes, 33 seconds", 153, 1138, 300), head, link("1 minute", 60, 1138, 660), LINK, FIELD]
    assert va.linked_times(page, ASKED, FIELD["y"], ["1:00"]) == ["10:33"]  # the first is of the transcript over it
    assert va.linked_times(page[2:], ASKED, FIELD["y"]) == []


def test_what_stands_in_the_field_is_replaced(monkeypatch):
    for value, first in (("summarize vid", "press cmd+a"), ("", "type"), ("Ask a question...", "type")):
        page = reading(monkeypatch, [{**FIELD, "value": value}], ["Title"], stage="type")
        page._in_text_field, page.focused_name = lambda: True, lambda: "Ask a question..."
        assert turn(page).startswith(first)


def test_a_field_that_goes_again_is_not_clicked(monkeypatch):
    page, looks = reading(monkeypatch, [], ["Title"], stage="ask"), [0]

    async def once(_frame):
        looks[0] += 1
        return [FIELD] if looks[0] == 1 else []

    page.controls = page._controls_now = once
    assert not turn(page).startswith("click")


def test_done_is_not_said_without_the_player(monkeypatch):
    page = reading(monkeypatch, [], ["Title"], "moment", ASKED, "landed", at=633)
    assert turn(page).startswith("scroll 500 550 0 -9000\nmove ")
    last = turn(page)
    assert last.startswith("say ") and "10:33" in last and "could not see the player" in last


@pytest.mark.parametrize(("name", "types"), [("Ask a question...", True), ("Ask about this video", True), ("", True), ("Search", False), ("Add a comment...", False), ("Search transcript", False), ("Load in progress.", False)])
def test_the_cursor_has_to_be_in_the_field_of_the_panel(monkeypatch, name, types):
    page = reading(monkeypatch, [FIELD], ["Title"], stage="type")
    page._in_text_field, page.focused_name = lambda: True, lambda: name
    page.resting_focus = lambda: {"role": "AXTextField", "title": name}
    line = turn(page)
    assert line.startswith("type" if types else "click ")
