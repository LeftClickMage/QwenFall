"""21 December, 21:40 and 21:41: "Use Gemini to solve the answer on my left side"
was no question for Gemini; and B was selected on Boilerexams while the 4B said
A, so the exam ended with "I could not select it"."""

import asyncio
from io import BytesIO

import pytest
from PIL import Image, ImageDraw

from qwenfall.brain import exam as ex
from qwenfall.types import Frame
from test_dec20_evening import Page, button

W, H = 1568, 1018
WINDOWS = [[0, 35, 782, 983], [785, 35, 783, 983]]
FIELD = dict(role="AXTextArea", title="", placeholder="Ask Gemini", x=940, y=920, w=500, h=40, enabled=True)
AT = {"A": (111, 545), "B": (111, 906)}
# As Safari lists them: the whole box, cut off at the bottom of the screen, and the letter in its circle.
BOXES = [button("A Graph", 75, 376, 680, 340), button("B Graph", 75, 737, 680, 278)]
LETTERS = [button(c, x - 8, y - 14, 16, 28, role="AXStaticText") for c, (x, y) in AT.items()]


def screen(selected="", chat=0, light=False, up=0):
    page, line, fill = (
        ((255, 255, 255), (60, 60, 60), (207, 185, 145)) if light else ((27, 27, 27), (170, 180, 190), (207, 185, 145))
    )
    im = Image.new("RGB", (W, H), page)
    draw = ImageDraw.Draw(im)
    for c, (x, y) in AT.items():
        draw.ellipse(
            (x - 21, y - up - 21, x + 21, y - up + 21), outline=line, width=3, fill=fill if c == selected else page
        )
        draw.line((x - 5, y - up - 8, x + 5, y - up + 8), fill=(0, 0, 0) if c == selected else line, width=3)
    draw.rectangle((900, 850, 900 + chat, 990), fill=(230, 230, 230))
    b = BytesIO()
    im.save(b, "JPEG", quality=80)
    return Frame(b.getvalue(), W, H, 1.0, seq=1)


@pytest.mark.parametrize("light", [False, True])
@pytest.mark.parametrize("selected", ["", "A", "B"])
def test_the_circle_with_a_colour_is_the_selected_one(selected, light):
    assert [c for c, at in AT.items() if ex.filled(screen(selected, light=light), at)] == list(selected)


def test_what_cannot_be_told():
    assert ex.filled(Frame(b"", W, H, 1.0), (111, 545)) is None
    assert ex.filled(screen(), (1, 1)) is None


def choosing(monkeypatch, letter="B", controls=(*BOXES, *LETTERS)):
    asked = []

    async def picked(*_a):
        asked.append(1)
        return "A"  # what the 4B says whatever is selected

    monkeypatch.setattr(ex, "picked", picked)
    page = Page("Solve every question using Gemini on the right", controls=[FIELD, *controls])
    page.frame, page.app_windows = screen(), lambda: WINDOWS
    return page, ex.Exam(12, False, number=5, via="Gemini", letter=letter, stage="choose"), asked


def test_the_run_of_21_41(monkeypatch):
    page, e, asked = choosing(monkeypatch)
    line = asyncio.run(page._exam_choose(e, page.frame))
    assert line.startswith("click 71 890") and e.clicked[1:] == AT["B"]  # the circle, not the middle of the cut-off box
    page.frame = screen("B")
    assert asyncio.run(page._exam_choose(e, page.frame)) is None
    assert e.stage == "next" and e.done[0][:2] == (5, "B") and not asked


def test_a_selected_before_is_no_reason_to_believe_the_4b(monkeypatch):
    """Nothing is selected and A is wanted: the 4B says A."""
    page, e, asked = choosing(monkeypatch, letter="A")
    e.fills = True
    asyncio.run(page._exam_choose(e, page.frame))
    e.tries = 2  # past the first look, which wants a change
    e.clicked = (page.frame, *AT["A"])
    assert asyncio.run(page._exam_choose(e, page.frame)).startswith("scroll") and e.stage == "choose" and not asked


def test_it_was_selected_already(monkeypatch):
    page, e, asked = choosing(monkeypatch)
    page.frame = screen("B")
    asyncio.run(page._exam_choose(e, page.frame))
    assert asyncio.run(page._exam_choose(e, page.frame)) is None and e.stage == "next" and not asked


def test_the_chat_beside_it_is_no_change():
    a, b = screen(), screen(chat=300)
    assert ex.changed_near(a, b, 906) and not ex.changed_near(a, b, 906, sides=(51, 782))
    assert ex.changed_near(a, screen("B", chat=300), 906, sides=(51, 782))


def test_after_a_scroll_it_looks_at_the_new_picture(monkeypatch):
    page, e, _ = choosing(monkeypatch)
    e.seen = old = page.frame
    waited = []

    async def new_frame(before, seconds, same=None):
        waited.append(before is old and same(before, before))
        return page.frame

    page._new_frame = new_frame
    asyncio.run(page._exam_choose(e, page.frame))
    assert waited == [True] and e.seen is None


def test_after_scrolling_the_pages_own_list_says_where_it_is(monkeypatch):
    """21:41: after the scroll the old spot was clicked again, by then in another choice."""
    page, e, _ = choosing(monkeypatch, controls=[button("D", 91, 300, 40, 40), button("E", 91, 660, 40, 40)])
    e.tries = 3
    assert asyncio.run(page._exam_choose(e, page.frame)).split()[-1] == "-600"


# 21:40 ----------------------------------------------------------------------
@pytest.mark.parametrize(
    ("task", "asked", "tells", "via"),
    [
        ("Use Gemini to solve the answer on my left side of my screen.", (1, False), True, "Gemini"),
        (
            "Solve the answer on the left side of my screen using Gemini on the right. Pick the right answer, go to the next problem, and do the same. Until the exam is done.",
            (float("inf"), False),
            False,
            "Gemini",
        ),
        ("Solve the answer on the left side of my screen and pick it.", (1, False), False, ""),
        ("Use Gemini to write an answer to this email", None, False, ""),
    ],
)
def test_solve_the_answer_is_the_question(task, asked, tells, via):
    assert (ex.exam_request(task), ex.tells(task), ex.relay_to(task)) == (asked, tells, via)


def test_solve_the_answer_without_a_chat():
    assert ex.on_screen("Solve the answer on the left side of my screen.")


# The way to the next question, without submitting ---------------------------
def going_on(monkeypatch, moves=True):
    async def nothing(*_a, **_kw):
        return ""

    monkeypatch.setattr(ex, "button", nothing)
    monkeypatch.setattr(ex, "moved", lambda *_a: moves)
    page, e, _ = choosing(monkeypatch)
    e.stage, e.done = "next", [(5, "B", "", "", "")]
    return page, e


def test_the_arrow_at_the_top_is_scrolled_to(monkeypatch):
    page, e = going_on(monkeypatch)
    assert asyncio.run(page._exam_next(e, page.frame)).split()[-1] == "-9000"
    page.shown = [*page.shown, button("Next question", 680, 240, 32, 32)]
    assert asyncio.run(page._exam_next(e, page.frame)).startswith("click ") and e.stage == "moved"
    e.next_question(6)
    assert e.ways == 0


def test_else_down_to_the_end_and_then_it_says_so(monkeypatch):
    page, e = going_on(monkeypatch)
    lines = [asyncio.run(page._exam_next(e, page.frame)) for _ in range(6)]
    assert [x.split()[-1] for x in lines[:5]] == [
        "-9000",
        "800",
        "800",
        "800",
        "800",
    ] and "no way to the next one" in lines[5]
    page, e = going_on(monkeypatch, moves=False)  # a page of one screen
    lines = [asyncio.run(page._exam_next(e, page.frame)) for _ in range(3)]
    assert "no way to the next one" in lines[2]
