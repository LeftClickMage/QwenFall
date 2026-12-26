"""24 December, a real Workday form in Zen: the browser's own list of saved addresses hung over the next box, the click for
that box took an address, and the whole form was filled anew. And "new" came too slowly for the list of states.
The people and the addresses here are made up; the layout is what Zen shows."""

import asyncio

import pytest

from test_apply_dec24 import script
from test_sheet_dec22 import control, text

from qwenfall import commands
from qwenfall.brain import apply
from qwenfall.brain.forms import Field

POPUP = [
    text("Lakewood", 415, 386, 49, 13, layer="menu"), text("14 Harbor Ln", 415, 399, 63, 13, layer="menu"),
    text("Manage addresses", 396, 431, 93, 13, layer="menu"),
]  # fmt: skip
SITES = [text("14 Harbor Ln, Lakewood, NJ", 396, 386, 200, 13, layer="menu"), text("14 Harbor Ln, Lakeside, IL", 396, 410, 200, 13, layer="menu")]


def test_the_browsers_own_list_is_told_from_the_lists_of_a_page():
    assert apply.browsers_own([control("AXTextField", "City", 384, 343), *POPUP]) == POPUP
    assert apply.browsers_own([control("AXTextField", "City", 384, 343), *SITES]) == []
    assert apply.browsers_own([text("Manage addresses", 396, 431, 93, 13)]) == []  # a line of the page itself


def hands(app):
    did = []

    async def do(*lines):
        did.extend(lines)
        assert all(commands.parse_line(line) for line in lines)

    app.do, app.b._click, app.frame = do, lambda x, y, frame, name: f'click {x} {y} "{name}"', lambda: None
    return did


def test_it_is_put_away_before_the_next_click_and_escape_is_not_pressed_without_it():
    app = script()
    did = hands(app)
    asyncio.run(app.click(control("AXButton", "State", 100, 300)))
    assert not any("escape" in line for line in did)  # it would close a form that stands in a window of its own
    app.hangs = POPUP
    asyncio.run(app.click(control("AXButton", "State", 100, 300)))
    assert did[-2] == "press escape" and did[-1].startswith("click") and app.hangs == []


@pytest.mark.parametrize(("label", "role", "tab"), [("City", "AXTextField", True), ("First Name", "AXTextField", True), ("Why us?", "AXTextArea", False)])
def test_a_box_is_left_with_tab_so_that_nothing_opens_later(label, role, tab):
    app = script()
    did, f = hands(app), Field(label, "text", control(role, label, 100, 300, value="Springfield"), "Springfield", options=[])

    async def again(*_a):
        return Field(label, "text", f.el, "Rivers", options=[])

    app.again = again
    assert asyncio.run(app.write(f, ["Rivers"], apply.Page(None, [], [], apply.Panel()))) is True
    assert (did[-1] == "press tab") is tab and 'type "Rivers"' in did


def test_the_letters_of_a_state_go_in_one_press():
    app = script()
    did, f = hands(app), Field("State", "popup", control("AXButton", "State Illinois Required", 100, 300, own_list=True), "Illinois", options=[])
    states = [text(n, 110, 340 + 28 * i, 90, 14) for i, n in enumerate(["Nevada", "New Hampshire", "New Jersey", "New Mexico"])]

    async def lines(*_a):
        return (2, states) if any("n+e+w" in x for x in did) else (None, [text("Alabama", 110, 340, 90, 14)])

    async def same(_f, _w, _was, i, shown):
        return i, shown

    async def again(*_a):
        return Field("State", "popup", f.el, "New Jersey", options=[])

    app.lines, app.in_sight, app.again = lines, same, again
    assert asyncio.run(app.choose(f, ["New Jersey"], apply.Page(None, [], [], apply.Panel()))) is True
    assert [x for x in did if x.startswith("press")] == ["press n+e+w"] and "New Jersey" in did[-1]
    assert commands.parse_line("press n+e+w").args["keys"] == ["n", "e", "w"]


def test_a_list_that_stands_too_far_down_is_turned_up():
    app, names, at, turns = script(), [f"State {i:02}" for i in range(50)], [40], []

    def shown():
        return [text(n, 110, 340 + 28 * i, 90, 14) for i, n in enumerate(names[at[0] : at[0] + 8])]

    async def turn(_el, dy):
        turns.append(dy)
        at[0] = max(0, min(42, at[0] + round(dy * app.worth / 28)))

    async def lines(_f, ways, _b, _s):
        now = shown()
        return next((i for i, el in enumerate(now) if el["value"] == ways[0]), None), now

    async def nothing(*_a):
        pass

    app.turn, app.lines, app.rest, app.wheel_is_free = turn, lines, nothing, nothing
    i, now = asyncio.run(app.turn_list(None, ["State 30"], [], shown()))
    assert now[i]["value"] == "State 30" and len(turns) <= 4 and all(dy < 0 for dy in turns)
