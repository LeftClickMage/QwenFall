"""21 December, 19:44, a calculus practice exam through Gemini:
question 5 (five contour maps to choose from) went to Gemini as "A) B) C) D) E)",
question 4 was copied as question 3 from the chat's window, and after one scroll a
Submit that was not on the screen was clicked in Gemini's window."""

import asyncio
from io import BytesIO

import pytest
from PIL import Image, ImageDraw

from qwenfall.brain import exam as ex
from qwenfall.brain import steps
from qwenfall.types import Frame
from test_dec20_evening import Page, button

FIELD = dict(role="AXTextArea", title="", placeholder="Ask Gemini", x=1000, y=820, w=400, h=40, enabled=True)
TWO_WINDOWS = [[720, 0, 720, 900], [0, 0, 720, 900]]  # Gemini's in front, the exam's behind
CONTOURS = "Suppose z = f(x, y) = cos x. Choose the correct contour map (level curves of f):"
LIMITS = "Consider the following two limits: A) I. does not exist, II. 0 B) I. does not exist, II. does not exist C) I. 0, II. 0"
PLAIN = "Find f'(1), where v(t) = <t, t^2, t^3>. A) 6 B) 14 C) 28 D) 12 E) 24"


@pytest.mark.parametrize(
    ("copied", "picture", "words"),
    [
        (f"{CONTOURS} A) B) C) D) E)", True, CONTOURS),  # as it was sent
        (f"{CONTOURS} A) [picture] B) [picture]", True, CONTOURS),
        ("Which curve is r(t)? A) [picture] B) [picture", True, "Which curve is r(t)?"),  # the last one cut off
        ("Which surface is it? A) a cone B) [picture] C) a plane", True, "Which surface is it? A) a cone C) a plane"),
        ("Find the area. A) 3 B) 4 C)", True, "Find the area. A) 3 B) 4"),  # below the screen
        (LIMITS, False, LIMITS),  # "I." is no label
        (PLAIN, False, PLAIN),
        ("If F(A) = 2, what is F(B) + 1? A) 3 B) 4", False, "If F(A) = 2, what is F(B) + 1? A) 3 B) 4"),
    ],
)
def test_choices_without_words_are_pictures(copied, picture, words):
    assert ex.needs_picture(copied) is picture and ex.only_words(copied) == words


@pytest.mark.parametrize(
    ("said", "clean"),
    [("Find a. A) 1 B) -1>", "Find a. A) 1 B) -1"), ("Find v. A) <1, 2> B) <3, 4>", "Find v. A) <1, 2> B) <3, 4>")],
)
def test_the_last_bracket_of_the_form_goes_a_vector_stays(said, clean):
    assert ex.clean_copy(said) == clean


def screen(line=300, right=(200, 0, 0)) -> Frame:
    """The exam at the left, dark with one line of text at `line`; the chat at the right."""
    im = Image.new("RGB", (1440, 900), (28, 28, 28))
    d = ImageDraw.Draw(im)
    d.rectangle((720, 0, 1440, 900), fill=right)
    d.rectangle((40, line, 600, line + 14), fill=(230, 230, 230))
    b = BytesIO()
    im.save(b, "JPEG", quality=90)
    return Frame(b.getvalue(), 1440, 900, 1.0, seq=1)


def test_a_part_of_the_screen():
    part = ex.cut(screen(), (0, 0, 720, 900))
    with Image.open(BytesIO(part.jpeg)) as im:
        assert (part.width, part.height) == im.size == (720, 900)
        assert max(im.getpixel((700, 100))) < 60  # nothing of the chat
    assert ex.cut(Frame(b"", 1440, 900, 1.0), (0, 0, 720, 900)) is None


def test_whether_the_exam_moved_does_not_count_the_chat():
    exam = (0, 0, 720, 900)
    assert ex.moved(screen(300), screen(500), exam)
    assert not ex.moved(screen(300), screen(300), exam)
    assert not ex.moved(screen(300), screen(300, right=(0, 200, 0)), exam)
    assert ex.moved(screen(300), screen(300, right=(0, 200, 0)))


# The five graphs ------------------------------------------------------------
def relaying(monkeypatch, copied, controls, task="Solve every question using Gemini on the right"):
    seen = []

    async def copy(_provider, frame, seconds=120.0):
        seen.append(frame)
        return copied

    monkeypatch.setattr(ex, "copy_question", copy)
    page = Page(task, controls=[FIELD, *controls])
    page.app_windows = lambda: TWO_WINDOWS
    page.frame = screen(300)

    async def wait_for(_until, seconds):
        await asyncio.sleep(0)

    page.ring.wait_for = wait_for
    return page, ex.Exam(12, True, number=5, via="Gemini"), seen


def arrived(page, e):
    """The next look: the chat's field has moved up for the picture in it."""
    field = page.shown[0]
    page.shown = [dict(field, y=field["y"] - 20), *page.shown[1:]]
    return asyncio.run(page._exam_picture(e, page.frame)).split("\n")


UP = [button("A", 60, 300, 40, 40), button("B", 60, 700, 40, 40), button("Expand Navigation", 200, 200)]
DOWN = [
    button("D", 60, 200, 40, 40),
    button("E", 60, 500, 40, 40),
    button("Scratchpad", 300, 800),
    button("Submit", 600, 800),
]


def test_every_screen_of_the_graphs_goes_to_gemini_then_the_question(monkeypatch):
    page, e, seen = relaying(monkeypatch, f"{CONTOURS} A) [picture] B) [picture]", UP)
    first = asyncio.run(page._exam_relay(e, page.frame)).split("\n")
    assert (seen[0].width, seen[0].height) == (720, 900)  # the 4B does not see the chat
    assert (
        first[0] == "copy 0 0 500 1000" and first[1].startswith("click ") and first[2:] == ["press cmd+v", "wait 2500"]
    )
    assert arrived(page, e) == ["scroll 250 500 0 800"] and e.stage == "picture"  # nothing is asked yet
    page.frame, page.shown = screen(500), [FIELD, *DOWN]
    second = asyncio.run(page._exam_picture(e, page.frame)).split("\n")
    assert second[0] == "copy 0 0 500 1000" and second[2] == "press cmd+v"
    last = arrived(page, e)
    assert last[1] == f'type "{CONTOURS}{ex.figure_line(2)}{ex.ASK_LINE}"' and last[2] == "press return"
    assert last[3] == "scroll 250 500 0 -800" and (e.stage, e.scrolled) == ("wait", 0)  # back up to the choices


def test_the_same_screen_is_not_sent_twice(monkeypatch):
    """The app lists no Submit, and the page is at its end."""
    page, e, _ = relaying(monkeypatch, f"{CONTOURS} A) B) C) D) E)", UP)
    asyncio.run(page._exam_relay(e, page.frame))
    arrived(page, e)
    lines = asyncio.run(page._exam_picture(e, page.frame)).split("\n")
    assert (
        not any(line.startswith("copy") or "cmd+v" in line for line in lines)
        and lines[1].startswith("type ")
        and e.pictures == 1
    )


def test_never_more_than_five(monkeypatch):
    page, e, _ = relaying(monkeypatch, f"{CONTOURS} A) B) C) D) E)", UP)
    asyncio.run(page._exam_relay(e, page.frame))
    for i in range(1, 9):
        arrived(page, e)
        page.frame = screen(300 + 40 * i)
        if e.stage != "picture":
            break
        asyncio.run(page._exam_picture(e, page.frame))
    assert e.pictures == steps.EXAM_SCREENS and e.stage == "wait"


def test_a_question_in_words_that_goes_on_below_is_copied_from_all_its_screens(monkeypatch):
    """The owner, 22 December: with only text in the question, no screenshot goes to Gemini."""
    page, e, seen = relaying(monkeypatch, "Find a. A) 1 B) 2 C)", UP)  # the screen ends at C
    assert asyncio.run(page._exam_relay(e, page.frame)) == "scroll 250 500 0 800" and (e.stage, e.scrolled) == ("read", 800)
    page.frame, page.shown = screen(500), [FIELD, *DOWN]
    lines = asyncio.run(page._exam_relay(e, page.frame)).split("\n")
    assert not any(x.startswith("copy") or "cmd+v" in x for x in lines) and lines[1].startswith('type "Find a.')
    assert [type(f) for f in seen] == [Frame, list] and len(seen[1]) == 2
    assert lines[-1] == "scroll 250 500 0 -800" and (e.stage, e.pictures) == ("wait", 0)


def test_at_the_end_of_the_page_the_copy_is_used_as_it_is(monkeypatch):
    page, e, seen = relaying(monkeypatch, PLAIN, UP)
    asyncio.run(page._exam_relay(e, page.frame))
    lines = asyncio.run(page._exam_relay(e, page.frame)).split("\n")
    assert lines[1] == f'type "{PLAIN}{ex.ASK_LINE}"' and len(seen) == 1


def test_a_figure_further_down_the_screenshots_begin_at_the_top(monkeypatch):
    page, e, _ = relaying(monkeypatch, "Which one is it? A) 1 B) 2", UP)
    asyncio.run(page._exam_relay(e, page.frame))
    page, _, _ = relaying(monkeypatch, "Which one is it? A) 1 B) 2 C) [picture]", DOWN)
    page.frame = screen(500)
    assert asyncio.run(page._exam_relay(e, page.frame)) == "scroll 250 500 0 -800" and (e.stage, e.scrolled) == ("picture", 0)
    page.frame = screen(300)
    assert asyncio.run(page._exam_picture(e, page.frame)).startswith("copy ")


def test_choices_that_are_not_listed_and_a_submit_that_is_seen(monkeypatch):
    """22 December: the app listed nothing of the page, so every question seemed to go on below."""
    page, _, _ = submitting(monkeypatch)
    page.shown = [FIELD, *(button(t, 60 + 80 * i, 20) for i, t in enumerate(["Back", "Share", "Downloads"]))]
    assert asyncio.run(page._goes_on_below(None, page.frame, (0, 0, 720, 900))) is False
    page, _, _ = submitting(monkeypatch, there=False)
    page.shown = [FIELD, *(button(t, 60 + 80 * i, 20) for i, t in enumerate(["Back", "Share", "Downloads"]))]
    assert asyncio.run(page._goes_on_below(None, page.frame, (0, 0, 720, 900))) is True


@pytest.mark.parametrize(("text", "cut"), [("Find a. A) 3 B) 4 C)", True), ("Which graph? A) B) C)", False), ("Which graph is it? A) 3 B)", False), ("Find a. A) 3 B) 4", False), ("Pick. A) 3 B) [picture]", False)])  # fmt: skip
def test_a_choice_that_the_screen_cut_off_is_no_picture(text, cut):
    assert ex.cut_off(text) is cut


def test_the_exam_is_the_window_that_is_seen_not_the_widest():
    """22 December: a wider window behind it, and a strip of Gemini in every screenshot."""
    page = Page("Solve every question using Gemini on the right")
    page.app_windows = lambda: [[720, 0, 720, 900], [0, 0, 700, 900], [0, 0, 960, 900]]
    assert page._question_area(page.frame, (1200, 840)) == (0, 0, 700, 900)


def test_the_whole_question_on_the_screen_goes_as_text(monkeypatch):
    page, e, _ = relaying(monkeypatch, LIMITS, [*UP, button("Submit", 600, 800)])
    lines = asyncio.run(page._exam_relay(e, page.frame)).split("\n")
    assert lines[1] == f'type "{LIMITS}{ex.ASK_LINE}"' and len(lines) == 3


def test_a_question_that_cannot_be_copied_goes_as_a_screenshot(monkeypatch):
    page, e, _ = relaying(monkeypatch, "", [*UP, button("Submit", 600, 800)])
    assert asyncio.run(page._exam_relay(e, page.frame)) is None  # once more
    lines = asyncio.run(page._exam_relay(e, page.frame)).split("\n")
    assert lines[0].startswith("copy ") and ex.NO_TEXT in arrived(page, e)[1]


def test_asked_again_the_screenshots_go_again(monkeypatch):
    page, e, seen = relaying(monkeypatch, "", [*UP, button("Submit", 600, 800)])
    e.asked, e.resend, e.figure, e.pictures = CONTOURS, True, True, 3
    lines = asyncio.run(page._exam_relay(e, page.frame)).split("\n")
    assert (
        seen == []
        and lines[0].startswith("copy ")
        and arrived(page, e)[1] == f'type "{CONTOURS}{ex.figure_line(1)}{ex.ASK_LINE}"'
    )


def test_a_wide_exam_window_under_the_chats():
    page = Page("Solve every question using Gemini on the right")
    page.app_windows = lambda: [[900, 0, 540, 900], [0, 0, 1440, 900]]
    assert page._question_area(page.frame, (1200, 840)) == (0, 0, 900, 900)


# The choice, further down ----------------------------------------------------
def test_a_choice_below_the_screen_is_scrolled_to():
    page = Page("Solve every question using Gemini on the right", controls=[FIELD, *UP])
    page.app_windows = lambda: TWO_WINDOWS
    e = ex.Exam(12, True, number=5, via="Gemini", letter="E", stage="choose")
    assert asyncio.run(page._exam_choose(e, page.frame)) == "scroll 250 500 0 600" and (e.scrolled, e.tries) == (600, 0)
    page.shown = [FIELD, *DOWN]
    assert asyncio.run(page._exam_choose(e, page.frame)).startswith("click 56 578")
    e = ex.Exam(12, True, number=5, via="Gemini", letter="B", stage="choose", scrolled=800)
    assert asyncio.run(page._exam_choose(e, page.frame)) == "scroll 250 500 0 -600"


def test_a_choice_at_the_very_bottom_is_brought_up_once():
    page = Page(
        "Solve every question using Gemini on the right",
        controls=[FIELD, button("A", 60, 300, 40, 40), button("B", 60, 850, 40, 40)],
    )
    page.app_windows = lambda: TWO_WINDOWS
    e = ex.Exam(12, True, number=5, via="Gemini", letter="B", stage="choose")
    assert asyncio.run(page._exam_choose(e, page.frame)) == "scroll 250 500 0 600"
    assert asyncio.run(page._exam_choose(e, page.frame)).startswith("click ")  # it moved no further


# Submit, however far down -----------------------------------------------------
def submitting(monkeypatch, named="Submit", spot=(600, 700), there=True):
    looks = []

    async def said(_provider, frame, what):
        looks.append((frame.width, frame.height))
        return named

    async def find(_eyes, _what, frame):
        return spot

    async def reads(*_a):
        return there

    monkeypatch.setattr(ex, "button", said)
    monkeypatch.setattr(steps, "find", find)
    monkeypatch.setattr(ex, "button_there", reads)
    page = Page("Solve every question using Gemini on the right", controls=[FIELD, *UP])
    page.app_windows = lambda: TWO_WINDOWS
    page.frame = screen(300)

    async def wait_for(_until, seconds):
        await asyncio.sleep(0)

    page.ring.wait_for = wait_for
    return page, ex.Exam(12, True, number=5, via="Gemini", letter="A", stage="submit", at=(80, 320)), looks


def test_it_scrolls_on_until_submit_is_there(monkeypatch):
    page, e, looks = submitting(monkeypatch, named="")
    for i in range(3):
        page.frame = screen(300 + 60 * i)
        assert asyncio.run(page._exam_submit(e, page.frame)) == "scroll 250 500 0 800"
    page.frame, page.shown = screen(600), [FIELD, *DOWN]
    assert asyncio.run(page._exam_submit(e, page.frame)) == 'click 458 911 "Submit"' and e.stage == "sent"
    assert looks == [(720, 900)] * 3  # never the chat's window


def test_at_the_end_of_the_page_without_submit_it_says_so(monkeypatch):
    page, e, _ = submitting(monkeypatch, named="")
    asyncio.run(page._exam_submit(e, page.frame))
    assert "found no button to submit it" in asyncio.run(page._exam_submit(e, page.frame))


def test_a_submit_that_is_not_there_is_not_clicked(monkeypatch):
    page, e, _ = submitting(monkeypatch, there=False)
    assert asyncio.run(page._exam_submit(e, page.frame)) == "scroll 250 500 0 800"
    assert any(a == ("exam_no_such_button",) for a, _ in page.events)


def test_a_submit_the_app_does_not_list_is_clicked_where_the_model_sees_it(monkeypatch):
    page, e, _ = submitting(monkeypatch)
    page.app_windows = lambda: [[0, 0, 720, 900], [720, 0, 720, 900]]
    assert asyncio.run(page._exam_submit(e, page.frame)) == 'click 417 778 "Submit"'


def test_a_next_in_the_chats_window_is_not_the_exams():
    page = Page(
        "Solve every question using Gemini on the right",
        controls=[FIELD, button("Next", 1200, 850), button("Next", 600, 700)],
    )
    page.app_windows = lambda: TWO_WINDOWS
    e = ex.Exam(12, True, via="Gemini", stage="next")
    assert asyncio.run(page._exam_next(e, page.frame)) == 'click 458 800 "Next"'


def ask_one(sizes):
    async def ask(_provider, _prompt, frame, _tokens):
        sizes.append((frame.width, frame.height))
        return "Next"

    return ask


def test_the_words_on_the_button_are_read_where_it_was_found(monkeypatch):
    sizes, replies = [], iter(["Submit", "D", "none", ""])

    async def ask(_provider, _prompt, frame, _tokens):
        sizes.append((frame.width, frame.height))
        return next(replies)

    monkeypatch.setattr(ex, "_ask", ask)
    for there in (True, False, False, True):
        assert asyncio.run(ex.button_there(None, screen(), (1439, 899), ex.SUBMITS)) is there
    assert set(sizes) == {(80, 40)}  # the spot stays its middle, also in the corner
    sizes.clear()
    monkeypatch.setattr(ex, "_ask", one := ask_one(sizes))
    assert asyncio.run(ex.button_there(one, screen(), (690, 800), ex.GOES_ON)) and sizes == [(130, 68)]  # not Retry beside it


def test_the_next_question_opened_further_down_is_read_from_its_top(monkeypatch):
    async def none(*_a):
        return None

    page = Page("Solve every question using Gemini on the right", controls=[FIELD])
    page.app_windows = lambda: TWO_WINDOWS
    page.ring.wait_for = none
    monkeypatch.setattr(ex, "question_number", none)
    e = ex.Exam(12, True, number=5, via="Gemini", stage="moved", scrolled=1600, before=page.frame)
    assert asyncio.run(page._exam_moved(e, page.frame)) == "scroll 250 500 0 -2400" and (e.lost, e.scrolled) == (0, 0)
