"""24 December, a recording of the owner: a job board puts three steps of its own between the job and the company's site. The
script pressed "Apply now", took the steps for the form, and ended at "Apply", which is the name of the third step. The
company and the person are made up."""

import asyncio

import pytest

from test_apply_dec24 import SAM, no_waiting  # noqa: F401
from test_sheet_dec22 import H, W, Site, control, text

from qwenfall.brain import apply

BOARD, COMPANY = "https://www.internships.com/", "https://clearwaterhouse.wd5.myworkdayjobs.com/jobs/data-ai"
STEPS = ("Resume", "Cover letter", "Apply")


class Board(Site):
    """The job, the three steps with buttons that are grey at first, and the company's own page."""

    def __init__(self, busy=6, stage="job", signed_in=True):
        super().__init__("Apply to this using simplify.", None, None)
        self.form_details, self.apply_on, self.apply_left = dict(SAM), True, None
        self.stage, self.busy, self.left_busy, self.signed_in, self.names = stage, busy, busy, signed_in, []
        self.app_windows = lambda: [[0, 0, W, H]]
        self.page_address = self.address
        self.refresh()

    async def address(self):
        return {"job": BOARD + "engineering/intern-data-ai", "company": COMPANY, "sign in": BOARD + "sign-in"}.get(self.stage, BOARD + "tracker")

    async def _controls_now(self, _frame):
        self.left_busy = max(0, self.left_busy - 1)
        self.refresh()
        return self.shown

    def refresh(self):
        self.draw = lambda _: self.page()
        if hasattr(self, "names"):
            super().refresh()

    def page(self):
        if self.stage == "sign in":
            return [text("Sign in", 100, 120), control("AXTextField", "Email", 100, 200, 300), control("AXTextField", "Password", 100, 280, 300)]
        if self.stage == "company":
            return [text("Intern, Data & AI", 100, 120), text("Clearwater House", 100, 160), control("AXButton", "Apply", 100, 200), text("About us", 100, 300), text("New York, NY", 100, 340), text("Full time", 100, 380)]
        if self.stage == "job":
            return [text("Made-up Board Company", 100, 120), text("Intern, Data & AI", 100, 150), control("AXButton", "Apply now", 100, 200), control("AXButton", "Upload resume", 900, 500)]
        n = int(self.stage)
        ready = self.left_busy == 0
        out = [control("AXTextField", "Search jobs", 80, 100, 200), control("AXTextField", "City", 80, 160, 200), text("Job applications", 80, 220)]
        out += [control("AXButton", s, 760 + 200 * i, 150, 180, layer="dialog") for i, s in enumerate(STEPS)]
        if n == 3:
            return [*out, control("AXButton", "Apply for me", 1000, 840, layer="dialog"), control("AXButton", "Apply manually", 1240, 840, layer="dialog")]
        mine, theirs = (("Continue with base resume", "Continue with tailored resume"), ("Continue without a cover letter", "Continue with drafted cover letter"))[n - 1]
        out += [control("AXButton", "Accept all 6 changes", 1240, 500, layer="dialog")] if ready else []
        return [*out, control("AXButton", mine, 960, 840, 200, layer="dialog") | {"enabled": ready}, control("AXButton", theirs, 1200, 840, 200, layer="dialog") | {"enabled": ready}]

    def pressed(self, hit):
        assert hit["enabled"], f"{hit['title']} is still grey"
        self.names.append(hit["title"])
        self.left_busy = self.busy
        nexts = {"Apply now": "1" if self.signed_in else "sign in", "Continue with base resume": "2", "Continue without a cover letter": "3", "Apply manually": "company"}
        self.stage = nexts.get(hit["title"], self.stage)


def go(page, until="company"):
    app = apply.Application(page, None)

    async def do(*lines):
        for line in lines:
            page.do(line)
        return page.frame

    async def there():
        for _ in range(30):
            seen = await app.read()
            kind = app.kind_of(seen)
            if page.stage == until:
                return kind
            assert kind in ("job", "between", ""), kind
            await (app.pass_on(seen) if kind == "between" else app.start(seen) if kind == "job" else app.rest(1))
        return "never"

    app.do = do
    return asyncio.run(there()), app


@pytest.mark.parametrize("busy", [0, 6, 60])
def test_the_steps_of_the_board_are_passed(busy):
    page = Board(busy)
    kind, _ = go(page)
    assert page.names == ["Apply now", "Continue with base resume", "Continue without a cover letter", "Apply manually"]
    assert kind == "job"  # and from here on as on any page of a company


@pytest.mark.parametrize("stage", ["1", "2", "3"])
def test_it_may_begin_in_the_middle(stage):
    page = Board(stage=stage)
    assert go(page)[0] == "job" and page.names[-1] == "Apply manually" and len(page.names) == 4 - int(stage)


def test_the_company_is_the_one_on_its_own_page():
    page = Board()
    _, app = go(page)
    assert app.left.company == "" and app.left.resume == ""
    app.note_job(asyncio.run(app.read()))
    assert app.left.company == "Clearwater House"


def test_who_is_not_signed_in_is_told_so():
    page = Board(signed_in=False)
    with pytest.raises(apply.Ended) as end:
        go(page)
    assert "sign in" in end.value.said and page.names == ["Apply now"]


def test_a_board_that_never_gets_ready_is_left_alone():
    page = Board(busy=10**6, stage="1")
    with pytest.raises(apply.Ended) as end:
        go(page)
    assert "still busy" in end.value.said and page.names == []


@pytest.mark.parametrize("name", ["Continue with tailored resume", "Continue with drafted cover letter", "Apply for me", "Accept all 6 changes", "Accept", "Continue", "Back"])
def test_what_is_never_pressed_there(name):
    assert not any(rx.fullmatch(name) for rx in (*apply._BETWEEN, apply._BY_HAND, apply._STARTS, apply._MORE_STARTS))


def test_a_grey_button_that_is_not_called_grey():
    """Then a press does nothing, and it is pressed again."""
    page = Board(busy=6)
    pressed = page.pressed

    def sometimes(hit):
        if page.left_busy == 0 or page.stage == "job":
            pressed(hit)

    drawn = page.page
    page.pressed, page.page = sometimes, lambda: [{**el, "enabled": True} for el in drawn()]
    assert go(page)[0] == "job" and page.names == ["Apply now", "Continue with base resume", "Continue without a cover letter", "Apply manually"]


def test_the_colour_of_a_button_is_only_for_these_steps():
    page = Board(stage="1")

    async def whole(_frame):
        return page.page()

    page.whole_page = whole
    page.left_busy = 1
    app = apply.Application(page, None)
    seen = asyncio.run(app.read())
    el = app.between(seen)
    assert el["grey"] is True and "enabled" not in el


def test_manually_on_the_companys_own_page_is_no_step_of_a_board():
    """Workday asks "Autofill with Resume" or "Apply Manually", too."""
    page = Board(stage="company")
    page.page = lambda: [control("AXButton", "Apply Manually", 600, 400, layer="dialog"), control("AXButton", "Autofill with Resume", 600, 340, layer="dialog")]
    page.refresh()
    app = apply.Application(page, None)
    seen = asyncio.run(app.read())
    assert app.between(seen) is None and app.kind_of(seen) == "job"
