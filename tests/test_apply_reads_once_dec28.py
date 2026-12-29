"""28 December: each box of a long application was read three and four times over with nothing done in between, and the
wheel was turned by 0 and 3 pixels for a box that stood where it should. Everything here is made up."""

import asyncio

from test_apply_dec24 import no_waiting  # noqa: F401
from test_apply_whole_page_dec24 import LongForm
from test_sheet_dec22 import H, control, text

from tantis.brain import apply

REST = apply.Application.rest  # `no_waiting` puts another in its place



def reading(page):
    """The script on this page, and a list that grows with every time the client is asked for the controls."""
    asked, old = [], page.whole_page

    async def whole_page(frame):
        asked.append(frame)
        return await old(frame)

    page.whole_page = whole_page
    app = apply.Application(page, page.apply_left)

    async def do(*lines):
        app.changed_since += 1
        for line in lines:
            page.do(line)

    app.do = do
    return app, asked


def test_a_page_is_read_once_until_something_is_done():
    page = LongForm()
    app, asked = reading(page)

    async def go():
        first = await app.look()
        assert await app.look() is first and len(asked) == 1
        await REST(app, 0.2)  # the page may have changed by itself
        assert await app.look() is not first and len(asked) == 2
        await app.do(page._click(250, 215, page.frame, "First Name"))
        await app.look()
        assert len(asked) == 3
        await app.read()  # `read` always asks
        assert len(asked) == 4

    asyncio.run(go())


def test_a_reading_grows_old_by_itself():
    page = LongForm()
    app, asked = reading(page)

    async def go():
        await app.look()
        count, frame, when, seen = app.last_read
        app.last_read = count, frame, when - apply.FRESH_S - 0.1, seen
        await app.look()

    asyncio.run(go())
    assert len(asked) == 2


def test_a_box_put_right_costs_few_readings():
    page = LongForm(City="Fort Wayne")
    old, asked = page.all_of_it, []

    async def all_of_it(frame):
        asked.append(frame)
        return await old(frame)

    page.whole_page = all_of_it
    asyncio.run(page.go())
    assert page.sent and page.values["City"] == "Lakewood"
    assert len(asked) <= 14  # it was 21


class Essay(LongForm):
    """A box to write in, taller than the room that is wanted under it."""

    def all(self):
        return [*super().all(), control("AXTextArea", "Essay", 700, int(0.3 * H) - self.at, 300, 560, value="")]


def test_the_wheel_is_not_turned_by_nothing():
    page = Essay()
    app, _ = reading(page)

    async def go():
        await app.read()
        return await app.bring(next(x for x in page.all() if x.get("title") == "Essay"), 0)

    assert asyncio.run(go()) is not None
    assert not [line for line in page.did if line.startswith("scroll")]


def test_what_showed_the_page_standing_still_is_read_no_second_time():
    page = LongForm()
    app, asked = reading(page)

    async def go():
        await app.wheel(300)
        turned = len(asked)
        seen = await app.read()
        assert len(asked) == turned and any(text(f.label, 0, 0) for f in seen.fields)
        await app.read()
        assert len(asked) == turned + 1

    asyncio.run(go())
