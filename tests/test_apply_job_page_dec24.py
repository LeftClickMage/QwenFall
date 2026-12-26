"""24 December, 22:36: on the page of a job the run ended with "The last step, "Apply", is yours". Behind that window stood
the page of a job board, whose box "Save" was read as a field of this page: one field and "Apply" looked like a form. The
jobs, the companies and the pages here are made up."""

import asyncio

import pytest

from test_apply_dec24 import Job, no_waiting  # noqa: F401
from test_sheet_dec22 import control, text

from qwenfall import details
from qwenfall.brain import apply


class Before(Job):
    """The page of a job with more on it, and what is on the page is also read as a whole."""

    def __init__(self, *more, said="", begin=True, may_send=False):
        self.more, self.said, self.begin = more, said, begin
        super().__init__()
        if not may_send:
            self.form_details.pop(details.SENDS)

    async def whole_page(self, _frame):
        return [dict(el) for el in self.page()]

    def page(self):
        out = super().page()
        if self.stage != "job":
            return out
        out = [el for el in out if self.begin or el.get("title") != "Start Application"]
        return [*out, *self.more, *([text(self.said, 1060, 260, 300, 16)] if self.said else [])]


SAVE = control("AXCheckBox", "Save", 700, 700, 35, 35, value="0")
STAY = "Please stay on this page. Keep this page open until autofill is complete."


@pytest.mark.parametrize(
    ("more", "said", "begin"),
    [
        ((SAVE,), STAY, True),
        ((SAVE,), "", False),
        ((), STAY, True),
        ((), "Scanning this page", True),
        ((), "Scanning this page", False),
        ((SAVE,), "Scanning this page", False),
    ],
)
def test_apply_on_the_page_of_a_job_is_pressed(more, said, begin):
    p = Before(*more, said=said, begin=begin)
    told = asyncio.run(p.go())
    assert p.stage == "form" and p.values["First Name"] == "Sam"  # on it went, through the form
    assert "Submit application" in told and "is yours" in told and not p.apply_sent


def test_and_it_is_sent_when_the_user_said_so():
    p = Before(SAVE, said=STAY, may_send=True)
    assert "is sent" in asyncio.run(p.go()) and p.stage == "sent"


CONSENT = control("AXCheckBox", "I agree to the privacy policy", 100, 400, 20, 20, value="1")
RESUME = (
    text("Resume", 100, 300, 80, 16),
    text("Sam_Rivers.pdf", 100, 330, 120, 16),
    control("AXButton", "Upload file", 100, 360, 120, 30),
)


@pytest.mark.parametrize(
    ("more", "said"),
    [
        ((CONSENT,), ""),
        (RESUME, ""),
        (RESUME, "Autofill complete!"),
        (RESUME, "Scanning this page"),
        ((*RESUME, CONSENT), ""),
    ],
)
def test_apply_that_sends_a_short_form_stays_with_the_user(more, said):
    p = Before(*more, said=said, begin=False)
    told = asyncio.run(p.go())
    assert p.stage == "job" and "Apply" in told and "is yours" in told


def test_a_box_that_keeps_the_job_asks_nothing():
    for name in ("Save", "Save job", "Bookmark", "Saved", "Favorite this job"):
        assert apply._KEEPS_JOB.fullmatch(name), name
    for name in ("Save my answers for the next time", "I agree", "Follow the rules of the site"):
        assert not apply._KEEPS_JOB.fullmatch(name), name
