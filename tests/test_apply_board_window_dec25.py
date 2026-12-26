"""25 December, the job board of an investor: "Apply now" opened a window over the page, which the browser does not call a
window. "Apply now" behind it was pressed again, which closed it, and so on, ten times. The companies here are made up."""

import asyncio
from types import SimpleNamespace

import pytest

from test_apply_dec24 import SAM, no_waiting  # noqa: F401
from test_sheet_dec22 import H, W, Site, control, text

from qwenfall.brain import apply

BOARD, COMPANY = "https://jobs.northwind-ventures.example/companies/clearwater/jobs/1", "https://clearwater.example.com/apply"
NO_THANKS, YES = "No thanks, take me to the application form", "Submit and go to application"


class Investor(Site):
    def __init__(self, says=NO_THANKS, role="AXLink", **marked):
        super().__init__("Apply with Simplify", None, None)
        self.cfg = SimpleNamespace(dry_run=False, guide=False, max_turns=5, max_seconds=60.0)
        self.form_details, self.apply_on, self.apply_left = dict(SAM), True, None
        self.stage, self.says, self.role, self.marked, self.names = "job", says, role, marked, []
        self.app_windows, self.page_address = lambda: [[0, 0, W, H]], self.address
        self.refresh()

    async def address(self):
        return COMPANY if self.stage in ("form", "sent") else BOARD

    async def _controls_now(self, _frame):
        self.refresh()
        return self.shown

    def refresh(self):
        self.draw = lambda _: self.page()
        if hasattr(self, "names"):
            super().refresh()

    def page(self):
        if self.stage == "sent":
            return [text("Thank you for applying!", 100, 200, 400, 40)]
        if self.stage == "form":
            return [text("Data Intern", 100, 120), text("First Name", 100, 178, 300, 16), control("AXTextField", "First Name", 100, 200, 300, 30, value="Sam", required=True),
                    text("City", 100, 258, 300, 16), control("AXTextField", "City", 100, 280, 300, 30, value="Lakewood", required=True), control("AXButton", "Submit application", 100, 700, 200, 40)]  # fmt: skip
        out = [text("Data Intern", 100, 760), text("Clearwater", 100, 790), control("AXButton", "Apply now", 1000, 800, 115, 35)]
        if self.stage == "window":
            window = [text("You're about to go to Clearwater's website", 500, 200), text("Your LinkedIn profile URL", 500, 380), text("Required", 700, 380), control("AXTextField", "http://www.linkedin.com/in/...", 500, 410, 400, value=""),
                    control("AXButton", YES, 500, 480, 400), *([control(self.role, self.says, 520, 580, 360)] if self.says else [])]  # fmt: skip
            out += [{**el, **self.marked} for el in window]
        return out

    def pressed(self, hit):
        self.names.append(hit["title"])
        if hit["title"] == "Apply now":
            self.stage = "window" if self.stage == "job" else "job"  # a press beside the window closes it
        elif hit["title"] == self.says:
            self.stage = "form"
        elif hit["title"] == "Submit application":
            self.stage = "sent"

    async def go(self):
        for turn in range(1, 200):
            lines = await self._work_apply(self.frame, turn)
            for line in lines.split("\n"):
                if line.startswith(("answer", "say", "done")):
                    self.did.append(line)
                elif line and not line.startswith(("scroll", "press")):
                    self.do(line)
            if not lines or self._form is not None and self._form.stage == "over":
                break
        return next(x for x in self.did if x.startswith("answer"))


@pytest.mark.parametrize(("says", "role"), [(NO_THANKS, "AXLink"), ("Skip and continue to application", "AXButton"), ("Continue to company site", "AXLink")])
def test_through_the_window_to_the_companys_form(says, role):
    p = Investor(says, role)
    said = asyncio.run(p.go())
    assert p.names == ["Apply now", says, "Submit application"] and "is sent" in said


def test_a_window_that_says_it_is_one():
    p = Investor(layer="dialog")
    assert "is sent" in asyncio.run(p.go()) and p.names == ["Apply now", NO_THANKS, "Submit application"]


def test_a_button_that_leads_nowhere_is_pressed_three_times_at_most():
    p = Investor(says="")
    said = asyncio.run(p.go())
    assert p.names.count("Apply now") <= 3 and YES not in p.names and "is sent" not in said


@pytest.mark.parametrize(
    ("name", "on"),
    [(NO_THANKS, True), ("No, thanks. Take me to the application", True), ("Skip for now and continue to application", True), ("No thanks, continue", True), ("Continue to the company\u2019s website", True), ("Go to application", True),
     ("Proceed to employer site", True), ("Skip this and apply", True), (YES, False), ("Submit", False), ("No thanks", False), ("Skip", False), ("Skip to main content", False), ("Go to homepage", False), ("Not now", False),
     ("Continue", False), ("Join talent network", False), ("Continue to payment", False), ("Skip this question", False), ("Continue with tailored resume", False)],
)  # fmt: skip
def test_what_leads_to_the_form(name, on):
    assert (apply._TO_FORM.fullmatch(name.replace("\u2019", "'")) is not None) is on
