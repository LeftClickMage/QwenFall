"""A window that ends above the bottom of the screen. 23 December: a page goes on below its window, a click there went to
the app behind it, and scrolls measured by the screen went past what had not been read."""

import asyncio
import re
from types import SimpleNamespace

import pytest

from qwenfall.brain import steps
from qwenfall.brain.cards import name_of
from qwenfall.types import Frame

W, H = 1568, 1018
FULL, SHORT = [0, 37, W, H - 37], [17, 52, 870, 697]


class Brain(steps.Steps):
    def __init__(self, *windows, controls=(), text=None):
        self.frame = Frame(b"", W, H, 0.0)
        self.ring = SimpleNamespace(newest=lambda: self.frame)
        self.wins, self.controls = [list(w) for w in windows], list(controls)
        self.page_text = text

    def _windows(self):
        return self.wins

    async def _controls_now(self, _frame):
        return self.controls


def dy(line):
    return int(line.split()[-1])


def test_a_scroll_is_as_long_as_the_window_is_tall():
    assert Brain(FULL)._stride(800) == 800 and Brain()._stride(800) == 800
    short = Brain(SHORT)._stride(800)
    assert 600 <= short < 700 and Brain(SHORT)._stride(-800) == -short
    # of the two windows of a split screen, the lower one
    assert Brain(FULL, SHORT)._stride(800) == short


def test_a_scroll_lands_in_the_window():
    for win in (SHORT, [700, 300, 800, 500], FULL):
        _, x, y, _, d = Brain(win)._mid_scroll(600).split()
        x, y = int(x) * W / 1000, int(y) * H / 1000
        assert win[0] < x < win[0] + win[2] and win[1] < y < win[1] + win[3], win
        assert 0 < int(d) <= 600
    assert Brain()._mid_scroll(600) == "scroll 500 500 0 600"


def test_the_page_ends_with_its_window():
    b = Brain(SHORT)
    assert b._seen(b.frame) == (52, 749) and Brain(FULL)._seen(b.frame) == (37, H)
    assert Brain()._seen(b.frame) == (0, H)
    assert Brain([0, 0, W, 60])._seen(b.frame) == (0, H)  # a bar is no page
    assert b._seen(b.frame, (0, 100, 500, 400)) == (100, 500)


def choices(last):
    """A to `last`, 60 px apart, from y=560."""
    return [{"role": "AXRadioButton", "title": f"{c}. {n}", "x": 60, "y": 560 + 60 * i, "w": 300, "h": 24}
            for i, (c, n) in enumerate(zip("ABCD", ("Oxygen", "Neon", "Iron", "Zinc"), strict=True)) if c <= last]  # fmt: skip


@pytest.mark.parametrize(("win", "below"), [(SHORT, True), (FULL, False)])
def test_choices_cut_off_by_the_window_go_on_below(win, below):
    # C at y=692: in a window that ends at 749 there is no room for D; on the full screen C was the last
    b = Brain(win, controls=choices("C"))
    b._no_submit_shown = lambda *_a: asyncio.sleep(0, True)
    shown = asyncio.run(b._choices_shown(None, b.frame))
    assert sorted(shown) == ["A", "B", "C"]
    assert asyncio.run(b._goes_on_below(None, b.frame)) is below


def test_no_scroll_in_the_loop_ignores_the_window():
    from pathlib import Path

    import qwenfall.brain.loop as loop

    assert not re.findall(r'return f?"scroll 500 500', Path(loop.__file__).read_text())


def screen(shift, win=(5, 40, 600, 560), blank=False):
    """A dark page with a few lines in a window; the rest of the screen is another app's, and does not change."""
    from io import BytesIO

    from PIL import Image, ImageDraw

    im = Image.new("RGB", (W, H), "#dddddd")
    d = ImageDraw.Draw(im)
    for y in range(20, H, 40):
        d.text((900, y), "Another app has much to say here, and always the same", fill="black")
    x, top, w, h = win
    page = Image.new("RGB", (w, h), "#1b1b1b")
    for i in range(0 if blank else 12):
        ImageDraw.Draw(page).rectangle((30, 120 * i - shift, w - 40, 120 * i - shift + 60), outline="#666666", fill="#24272a")
    im.paste(page, (x, top))
    out = BytesIO()
    im.save(out, "JPEG", quality=90)
    return Frame(out.getvalue(), W, H, 0.0)


def test_a_small_window_that_was_scrolled_is_another_picture():
    from qwenfall.brain.look import blank_page

    win = [5, 40, 600, 560]
    a, b = screen(0), screen(50)
    small = Brain(win)
    assert small._on_view(a) == tuple(win) and Brain(FULL)._on_view(a) is None and Brain()._on_view(a) is None
    assert steps.same_picture(a, b) and not small._same_picture(a, b) and not small._same_page(a, b)
    assert small._same_picture(a, screen(0)) and small._same_page(a, screen(0))
    empty = screen(0, blank=True)
    assert blank_page(empty, small._on_view(empty)) and not blank_page(a, small._on_view(a))
    # two windows side by side are the whole screen, as before
    assert Brain([0, 0, 780, H], [790, 0, 778, H])._on_view(a) is None


PAGE = [  # role, text, x, y, w, h: a question of 900 px, in the page's own words
    ("AXStaticText", "Question 5", 40, 100, 120, 24),
    ("AXStaticText", "Which planet is closest to the Sun?", 40, 140, 300, 18),
    *[x for i, n in enumerate(("Venus", "Earth", "Mars", "Jupiter", "Mercury")) for x in (
        ("AXRadioButton", f"{'ABCDE'[i]} {n}", 40, 170 + 100 * i, 500, 72),
        ("AXStaticText", "ABCDE"[i], 70, 195 + 100 * i, 12, 20),
        ("AXStaticText", n, 130, 196 + 100 * i, 80, 18))],
    ("AXButton", "Submit", 460, 690, 80, 36),
]  # fmt: skip
BAR = [("AXButton", "Back", 20, 50, 20, 20), ("AXTextField", "exam.example", 100, 50, 300, 20)]


def seen(scroll, top=80, bottom=500):
    """What the app lists of it, in a window from `top` to `bottom`: the last thing may be cut off."""
    out = [dict(role=r, title=t, x=x, y=y, w=w, h=h) for r, t, x, y, w, h in BAR]
    for r, t, x, y, w, h in PAGE:
        y -= scroll
        if y + h > top and y < bottom:
            said = {"value": t} if r == "AXStaticText" else {"title": t, "value": "0"} if r == "AXRadioButton" else {"title": t}
            out.append(dict(role=r, **said, x=x, y=y, w=w, h=min(h, bottom - y)))
    return out


def test_a_question_longer_than_the_window_is_put_together():
    from qwenfall.brain import exam as ex

    texts = [t for r, t, *_ in PAGE if r == "AXStaticText"]
    whole = ex.joined([seen(0), seen(260)])
    assert [el["y"] for el in whole if el.get("title") == "E Mercury"] == [570]
    assert [el["h"] for el in whole if el.get("title", "").startswith("C ")] == [72] and sum(el.get("title") == "Back" for el in whole) == 1
    said = ex.plain_question(whole, (0, 40, 600, 800), texts)
    assert "closest to the Sun?" in said and all(n in said for n in ("A) Venus", "C) Mars", "E) Mercury")), said
    # three parts, and one where the page did not move any further
    three = ex.joined([seen(0), seen(130), seen(290), seen(290)])
    assert sorted((name_of(el), el["y"]) for el in three) == sorted((name_of(el), el["y"]) for el in whole)
    other = [{**el, "title": name_of(el) + "!"} for el in seen(260)]  # nothing in common: read from the pictures
    assert ex.joined([seen(0), other]) == [] and ex.joined([]) == []


def test_one_thing_in_common_is_enough_when_nothing_speaks_against_it():
    from qwenfall.brain import exam as ex

    def radio(name, y):
        return {"role": "AXRadioButton", "title": name, "value": "0", "x": 29, "y": y, "w": 544, "h": 62}

    first = [{"role": "AXStaticText", "value": "A long text", "x": 29, "y": 200, "w": 500, "h": 300}, radio("A 11 cm", 520)]
    assert [el["y"] for el in ex.joined([first, [radio("A 11 cm", 60), radio("B 12 cm", 137)]])] == [200, 520, 597]
    rounded = ex.joined([[*first, radio("B 12 cm", 596)], [radio("A 11 cm", 60), radio("B 12 cm", 137), radio("C 13 cm", 213)]])
    assert len(rounded) == 4 and abs(rounded[-1]["y"] - 673) <= 1  # moved by 460 and by 459
    # two that do not agree: nothing is put together
    assert ex.joined([[*first, radio("B 12 cm", 590)], [radio("A 11 cm", 60), radio("B 12 cm", 137)]]) == []


def test_the_next_question_starts_with_no_screens():
    from qwenfall.brain import exam as ex

    e = ex.Exam.__new__(ex.Exam)
    e.pages, e.scrolled = [seen(0)], 0
    b = Brain(SHORT, controls=seen(0))
    asyncio.run(b._keep_page(e, b.frame))
    assert len(e.pages) == 1  # looked at twice, from the top
    e.scrolled, b.controls = 500, seen(260)
    asyncio.run(b._keep_page(e, b.frame))
    asyncio.run(b._keep_page(e, b.frame))
    assert len(e.pages) == 2
    e.next_question(6)
    assert e.pages == [] and e.shots == [] and e.number == 6
