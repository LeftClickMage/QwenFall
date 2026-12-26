"""24 December, 14:53: a Workday form was left with Indiana as the state, under a city in New Jersey. Its lists are buttons
that say everything in their name ("State Indiana Required"), and nothing stands inside them. The people are made up."""

import asyncio

import pytest

from test_apply_dec24 import no_waiting  # noqa: F401
from test_sheet_dec22 import H, W, control, text

from qwenfall.brain import apply, forms


def button(asked, named, y=400, w=299, inside="", key="label"):
    el = control("AXButton", "", 310, y, w, 35)
    el.pop("title", None)
    return [text(asked, 310, y - 19, 90, 14), {**el, key: named}, *([text(inside, 318, y + 10, 60, 14)] if inside else [])]


@pytest.mark.parametrize("inside", [False, True])
@pytest.mark.parametrize(("asked", "named", "value", "required"), [
    ("State", "State Indiana Required", "Indiana", True),
    ("Country", "Country United States of America Required", "United States of America", True),
    ("How Did You Hear About Us?", "How Did You Hear About Us? Saw on personal LinkedIn feed Required", "Saw on personal LinkedIn feed", True),
    ("State", "State Select One Required", "", True),
    ("Degree", "Degree Bachelor's Degree", "Bachelor's Degree", False),
    ("Suffix*", "Suffix Select One", "", True),
])  # fmt: skip
def test_a_list_that_says_everything_in_its_name(asked, named, value, required, inside):
    stands = (value or "Select One") if inside else ""
    (f,) = forms.read_fields(button(asked, named, inside=stands), W, H)
    assert (f.kind, f.value, f.required, bool(f.el.get("own_list"))) == ("popup", value, required, True)


@pytest.mark.parametrize(("asked", "named", "key"), [
    ("Resume", "Upload resume", "label"), ("Settings", "Settings", "label"), ("Work Experience", "Add Work Experience", "label"),
    ("State", "Statement of work", "label"), ("State", "State Indiana Required", "title"),
])  # fmt: skip
def test_other_buttons_are_no_lists(asked, named, key):
    assert forms.read_fields(button(asked, named, key=key), W, H) == []


def test_the_state_is_set_right_before_the_page_goes_on():
    """The state alone is wrong: nothing but it is touched, and only then "Save and Continue" is pressed."""
    from test_apply_whole_page_dec24 import LongForm

    class Workday(LongForm):
        state, listed = "Indiana", False

        def all(self):
            y = 320 - self.at
            out = [*button("Country", "Country United States Required", y), *button("State", f"State {self.state} Required", y + 100)]
            box = {**control("AXCheckBox", "I have a preferred name", 307, y + 200, 21, 21, value="0"), "group": "Legal Name"}
            out += [text("Legal Name", 310, y + 160, 93, 21), box, control("AXButton", "Save and Continue", 900, y + 300, 133, 35)]
            if self.listed:
                out += [{**text(n, 320, y + 145 + 30 * i, 120, 16), "layer": "popover"} for i, n in enumerate(("Indiana", "New Jersey", "New York"))]
            return out

    page = Workday()
    app = apply.Application(page, page.apply_left)
    touched = []

    async def bring(el, lower, f=None):
        touched.append(f.name)
        page.state = "New Jersey"  # as `choose` does it, which has its own tests
        return f

    async def field(f, seen):
        return None

    app.bring, app.field = bring, field
    assert asyncio.run(app.by_survey()) is True
    assert touched == ["State"]


def test_a_box_alone_under_legal_name_is_a_box():
    box = {**control("AXCheckBox", "I have a preferred name", 307, 400, 21, 21, value="0"), "group": "Legal Name"}
    page = [text("Legal Name", 310, 200, 93, 21), text("I have a preferred name", 340, 402, 140, 14), box]
    (f,) = apply.grouped(forms.read_fields(page, W, H), page)
    assert (f.kind, f.label) == ("check", "I have a preferred name")


def notice(layer="popover"):
    """As Zen shows it, at the place where it stood."""
    out = [text("Update available", 44, 98, 92, 14), text("Dismiss", 240, 168, 42, 14), control("AXButton", "Dismiss", 230, 161, 63, 28), control("AXButton", "Download", 297, 161, 75, 28)]
    return [{**el, "layer": layer} for el in out]


def test_the_update_notice_of_the_browser_is_put_away_first():
    from test_apply_whole_page_dec24 import LongForm

    class Zen(LongForm):
        waits = True

        def all(self):
            return [*super().all(), *(notice() if self.waits else [])]

        def pressed(self, hit):
            assert hit["title"] != "Download"
            if hit["title"] == "Dismiss":
                self.waits = False
                self.refresh()
            else:
                super().pressed(hit)

    page = Zen()
    app = apply.Application(page, page.apply_left)

    async def do(*lines):
        for line in lines:
            page.do(line)

    app.do = do
    read = asyncio.run(app.read())
    assert not page.waits and app.notices == 1 and read.fields
    asyncio.run(app.read())
    assert app.notices == 1


def test_other_notices_stay():
    assert apply.update_notice(notice(layer="")) is None  # words on the page itself
    assert apply.update_notice([el for el in notice() if el.get("title") != "Dismiss"]) is None  # never "Download"
    assert apply.update_notice([el for el in notice() if el.get("value") != "Update available"]) is None
    assert apply.update_notice(notice())["title"] == "Dismiss"


def test_a_linkedin_that_simplify_put_stays_and_an_empty_list_gets_other():
    """The owner: "changed to Other even though it was set to LinkedIn originally"."""
    asked, ways = "How Did You Hear About Us?", ["LinkedIn", "Other"]
    lines = ["Agency", "Current Worker", "Employee Referral", "Indeed", "Other", "Saw on personal LinkedIn feed"]
    assert apply.agrees(forms.Field(asked, "popup", {}, "Saw on personal LinkedIn feed"), ways)
    assert apply.pick(forms.Field(asked, "popup", {}, ""), ways, lines) == 4


@pytest.mark.parametrize("deaf", [0, 1])
def test_a_list_that_did_not_open_is_pressed_again(deaf):
    """The question had just come up below the last answer, and the first press opened nothing."""
    from test_apply_whole_page_dec24 import LongForm

    asked, lines = "Which of these fits your situation?", ["I have a permit for a while", "I may work here for good"]

    class Sleepy(LongForm):
        picked, listed, presses = "Select One", False, 0

        def all(self):
            out = button(asked, f"{asked} {self.picked} Required", 320 - self.at)
            return out + ([control("AXMenuItem", n, 312, 360 + 30 * i - self.at, 290, 28) for i, n in enumerate(["Select One", *lines])] if self.listed else [])

        def pressed(self, hit):
            if hit["role"] == "AXButton":
                self.presses += 1
                self.listed = self.presses > deaf and not self.listed
            else:
                self.picked, self.listed = hit["title"], False

    page = Sleepy()
    app = apply.Application(page, page.apply_left)

    async def do(*said):
        for line in said:
            if line.startswith("press"):
                page.did.append(line)
            else:
                page.do(line)

    app.do = do

    async def go():
        seen = await app.read()
        return await app.choose(seen.fields[0], [lines[1]], seen)

    assert asyncio.run(go()) is True
    assert page.picked == lines[1] and page.presses == deaf + 1 and not any(line.startswith("press") for line in page.did)
