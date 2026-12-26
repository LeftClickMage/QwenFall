"""25 December: under the form of an application stood the newsletter of the company, and its first button is called
"Continue". It was taken for the button that goes on with the application: the user was asked for the "work email" of the
newsletter, it was typed there, and "Continue" was pressed twice. The people and the companies are made up."""

import asyncio

import pytest

from test_apply_dec24 import SAM, no_waiting  # noqa: F401
from test_apply_whole_page_dec24 import OFFICES, TALL, LongForm
from test_sheet_dec22 import control, text

from qwenfall import details
from qwenfall.brain import apply

CONSENT = "Receive marketing communication from Clearwater House (including via automated systems) regarding product updates, industry news, and event invitations. You can"


def footer(y, button="Continue", box="Enter work email", over="Get industry insights and updates from Clearwater", under=CONSENT):
    return [control("AXLink", "Support plans", 100, y), text(over, 100, y + 100, 400, 16), control("AXTextField", box, 100, y + 120, 430, 48, value=""), control("AXButton", button, 545, y + 120, 130, 48),
            text(under, 100, y + 190, 560, 36), control("AXLink", "Privacy Policy", 520, y + 210), control("AXPopUpButton", "United States. Choose your country", 100, y + 300, 200, 30, value="")]  # fmt: skip


class WithNewsletter(LongForm):
    tall = TALL + 700

    def __init__(self, may_send=True, last="Submit application", button="Continue", **kw):
        self.may_send, self.last, self.button, self.names = may_send, last, button, []
        super().__init__(**kw)
        self.ticked = set(OFFICES[1:])  # nothing to do near the end: the last button is not on the screen yet
        self.refresh()
        if not may_send:
            self.form_details = {**self.form_details, **NOT_SENT}

    def all(self):
        out = super().all()
        if self.sent:
            return out
        out[-1]["title"] = self.last
        return out + [{**el, "y": el["y"] - self.at} for el in footer(TALL + 100, self.button)]

    def pressed(self, hit):
        self.names.append(hit["title"])
        if hit["title"] == self.last:
            self.sent = True
        else:
            super().pressed(hit)


NOT_SENT = {details.SENDS: "No"}


@pytest.mark.parametrize("whole", [True, False])
@pytest.mark.parametrize("button", ["Continue", "Sign up", "Subscribe", "Submit", "Next"])
def test_the_newsletter_under_the_form_is_left_alone(button, whole):
    page = WithNewsletter(button=button, whole=whole, City="Fort Wayne")
    asyncio.run(page.go())
    assert page.sent and page.values["City"] == "Lakewood"
    assert not {button, "Enter work email", "United States. Choose your country"} & set(page.names)
    assert not any("work email" in line for line in page.did)


def test_the_page_is_left_at_the_last_button():
    """The user sends it: the button stands on the screen then, and the page never went down to the newsletter."""
    page = WithNewsletter(may_send=False, City="Fort Wayne")
    asyncio.run(page.go())
    assert any("Submit application" in line and "is yours" in line for line in page.did) and not page.sent
    assert next(0 < el["y"] < 900 for el in page.all() if el.get("title") == "Submit application")
    assert not any("work email" in line for line in page.did)


@pytest.mark.parametrize("last", ["Save and Continue", "Next"])
def test_on_a_page_that_is_not_the_last_one(last):
    page = WithNewsletter(last=last, button="Sign up")
    asyncio.run(page.go())
    assert page.sent and "Sign up" not in page.names and "Enter work email" not in page.names


HERE = [control("AXTextField", "First Name", 100, 200, 300), control("AXTextField", "Email", 100, 300, 300), control("AXButton", "Submit application", 100, 500, 200, 40)]


def left(controls):
    return [x["title"] for x in apply.without_newsletter(controls) if x["role"] != "AXStaticText"]


def test_what_is_no_part_of_the_form():
    assert left(HERE + footer(700)) == ["First Name", "Email", "Submit application", "Support plans", "Privacy Policy"]
    assert left(footer(100, "Sign up"))[:1] == ["Support plans"] and "Sign up" not in left(footer(100, "Sign up"))  # the form is scrolled away
    lower = [{**el, "y": el["y"] + 14} if el.get("title") == "Continue" else el for el in footer(100)]  # not quite in one line
    assert "Continue" not in left(lower) and "Enter work email" not in left(lower)
    under = [text("Join our newsletter", 100, 700), control("AXTextField", "Email", 100, 730, 300), control("AXButton", "Submit", 100, 775, 120)]
    assert left(HERE + under) == ["First Name", "Email", "Submit application"]


def test_what_is_one():
    # A question about mails in the form itself, with the last button under it.
    asks = [*HERE[:2], text("I would like to receive marketing emails and updates", 124, 345, 400), control("AXCheckBox", "I would like to receive marketing emails", 100, 345, 16, 16), {**HERE[2], "y": 380}]
    assert left(asks) == [x["title"] for x in asks if x["role"] != "AXStaticText"]
    # A button that stands still at the top, over all of the form.
    top = [{**HERE[2], "y": 60}, *HERE[:2], control("AXTextField", "City", 100, 400)]
    assert left(top) == [x["title"] for x in top]
    # More to answer under a button, which the page wants.
    more = [*HERE, control("AXTextField", "Signature", 100, 600, 300, required=True)]
    assert left(more) == [x["title"] for x in more]
    # A code that was sent by mail, with its button beside it.
    code = [text("Enter the code we sent you", 100, 170), control("AXTextField", "Code", 100, 200, 300), control("AXButton", "Continue", 420, 200)]
    assert left(code) == ["Code", "Continue"]
    # "I am a person", under the last button.
    human = [*HERE, control("AXCheckBox", "I'm not a robot", 100, 600, 20, 20)]
    assert left(human) == [x["title"] for x in human]


def test_the_column_of_simplify_is_no_part_of_the_page():
    """It stands still while the page moves, so its boxes may be lower than the last button."""
    column = [control("AXButton", n, 1100 + 100 * i, 100, 90) for i, n in enumerate(("Autofill", "Resume Score", "Profile"))] + [control("AXTextField", "Search", 1100, 650, 300)]
    assert left(HERE + column) == [x["title"] for x in HERE + column]
