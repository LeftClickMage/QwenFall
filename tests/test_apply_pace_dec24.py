"""24 December: where an application lost its time although nothing was wrong. In the 13:42 run the page was turned four times
to get to the resume, as a pixel of the wheel moves Zen's page by a third of one. Everything here is made up."""

import asyncio
from types import SimpleNamespace

import pytest

from test_apply_dec24 import no_waiting  # noqa: F401
from test_apply_whole_page_dec24 import TALL, LongForm
from test_sheet_dec22 import H, W, control, text

from qwenfall.brain import apply


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    monkeypatch.setattr(apply, "PULLS", {"Zen": 0.35})


def jumper(wheel, at=0, browser="Somebrowser"):
    page = LongForm(wheel=wheel)
    page.at, page.frontmost_app = at, lambda: browser
    page.refresh()
    app = apply.Application(page, page.apply_left)

    async def do(*lines):
        for line in lines:
            page.do(line)

    app.do = do

    def to(title):
        page.did = []

        async def there():
            await app.read()
            return await app.bring(next(x for x in page.all() if x.get("title") == title), 0)

        assert asyncio.run(there()) is not None
        return len(page.did)

    return to


def test_what_the_wheel_is_worth_is_measured_and_kept():
    to = jumper(0.35, at=TALL - H)
    assert to("Last Name") <= 3  # it was four, and would have been the same the next time
    assert to("Made-up question 18") == 1
    assert jumper(0.35, at=TALL - H)("Last Name") == 1  # the next application, too


def test_for_zen_it_is_known():
    assert jumper(0.35, at=TALL - H, browser="Zen")("Last Name") == 1


def test_a_turn_that_the_end_of_the_page_cut_short_measures_nothing():
    to = jumper(1.0)
    to("Submit application")  # it cannot go as far as was asked
    assert apply.PULLS.get("Somebrowser", 1.0) == pytest.approx(1.0, abs=0.05)
    assert to("Made-up question 8") == 1


def panel(said, busy=False):
    tabs = [control("AXButton", t, 1060 + 110 * i, 200, 100, 30) for i, t in enumerate(("Autofill", "Resume Score", "Profile"))]
    return [*tabs, text(said, 1060, 300, 200, 20)]


@pytest.mark.parametrize(("says", "least", "most"), [
    (["Autofilling this page"] * 6 + ["Autofill complete!"], 1.4, 3.2),  # it was seen at work
    (["Autofill complete!"], 6.5, 9.0),  # of the page before, perhaps
])  # fmt: skip
def test_how_long_a_finished_page_is_watched(says, least, most):
    now, told = [0.0], []
    page = LongForm()

    async def read_all(_frame):
        told.append(now[0])
        said = says[min(len(told) - 1, len(says) - 1)]
        return [*page.all(), *panel(said)]

    page.whole_page = read_all
    app = apply.Application(page, page.apply_left)
    app.left.simplify, app.pages = True, 1

    async def rest(seconds):
        now[0] += seconds
        if len(told) < len(says):
            page.values["City"] = f"typed {len(told)}"

    app.rest = rest
    clock = SimpleNamespace(monotonic=lambda: now[0], time=lambda: now[0])
    old, apply.time = apply.time, clock
    try:
        asyncio.run(app.simplify(asyncio.run(app.read())))
    finally:
        apply.time = old
    done = now[0] - told[min(len(says) - 1, len(told) - 1)]
    assert least <= done <= most


@pytest.mark.parametrize(("shows", "least", "most"), [
    ([text("Review", 100, 100, 90, 24)], 1.2, 2.5),
    ([text("Review", 100, 100, 90, 24), control("AXTextField", "Signature", 100, 700, 300, 30, value="", required=True)], 6.5, 9.0),  # it may still be filled in
    ([text("Application Questions", 100, 100, 90, 24)], 6.5, 9.0),  # its questions may not be there yet
])  # fmt: skip
def test_the_review_at_the_end_is_not_watched_for_long(shows, least, most):
    now = [0.0]
    page = LongForm()

    async def read_all(_frame):
        return [*shows, control("AXButton", "Submit", 700, 760, 120, 36), *panel("Autofill complete!")]

    page.whole_page = read_all
    app = apply.Application(page, page.apply_left)
    app.left.simplify, app.pages = True, 1

    async def rest(seconds):
        now[0] += seconds

    app.rest = rest
    old, apply.time = apply.time, SimpleNamespace(monotonic=lambda: now[0], time=lambda: now[0])
    try:
        asyncio.run(app.simplify(asyncio.run(app.read())))
    finally:
        apply.time = old
    assert least <= now[0] <= most


def test_a_list_of_places_is_not_looked_at_for_long_before_the_typing():
    waits = []
    page = LongForm()
    app = apply.Application(page, page.apply_left)

    async def lines(f, ways, before, seconds):
        waits.append(seconds)
        return 0, [text(ways[0], 100, 400)]

    async def nothing(*_a, **_k):
        return SimpleNamespace(width=W, height=H)

    async def same(f, *_a):
        f.value = "Lakewood, New Jersey, United States"
        return f

    async def in_sight(f, ways, was, i, shown):
        return i, shown

    app.lines, app.click, app.do, app.again, app.in_sight = lines, nothing, nothing, same, in_sight
    seen = apply.Page(SimpleNamespace(width=W, height=H), [], [], apply.Panel(), "")
    for label, ways in (("Location (City)", ["Lakewood, New Jersey, United States"]), ("Degree", ["Bachelor's Degree"])):
        f = apply.Field(label, "popup", control("AXComboBox", label, 100, 300, 400), "", searches=label != "Degree")
        asyncio.run(app.choose(f, ways, seen))
    assert waits == [0.5, 1.6]
