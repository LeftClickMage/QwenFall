"""25 December: an application of eight steps, laid over the page of the job in a page of its own, on a site where Simplify
does nothing. "Apply Now" shone through from behind and was pressed four times; asked again without a word of Simplify, the
older way typed two lines, passed over the list of countries and turned the page to its end. Everything here is made up."""

import asyncio
import re
from types import SimpleNamespace

import pytest

from test_apply_dec24 import SAM, no_waiting  # noqa: F401
from test_sheet_dec22 import H, W, Site, control, text

from qwenfall import details
from qwenfall.brain import apply, forms

URL = "https://jobs.example.com/jobs/10203040-summer-intern-data-engineering"
TITLE = "Summer Intern, Data Engineering in Lakewood, NJ - Clearwater House \u2014 Little Zen"
COUNTRIES, STATES = ["Canada", "Mexico", "United States"], ["Indiana", "New Jersey", "New York"]
NOTE = "In order to access the Online Application Process, please read the Privacy and Terms of Use"
LISTS = {"Country": COUNTRIES, "State": STATES, "Are you legally authorized to work in the United States?": ["Yes", "No"]}


class Over(Site):
    def __init__(self, resume, stage=0, slow=6, task="Apply to this application", note=NOTE, moves_on=True, **known):
        super().__init__(task, None, None)
        self.cfg = SimpleNamespace(dry_run=False, guide=False, max_turns=5, max_seconds=60.0)
        self.form_details = dict(SAM) | {"country": "USA", "state": "NJ", "address": "12 Maple St", "zip code": "07001", "email": "sam.rivers@example.com", "resume": str(resume), details.TERMS: "Yes"} | known
        self.apply_on, self.apply_plain, self.apply_left = True, True, None
        self.stage, self.slow, self.note, self.moves_on = stage, slow, note, moves_on
        self.at = self.reads = self.opened_at = 0
        self.names, self.open_list, self.picker, self.line, self.file = [], "", False, None, ""
        self.values = {}
        self.app_windows, self.page_address, self.app_title = lambda: [[0, 0, W, H]], self.address, lambda: TITLE
        self.whole_page = self.all_of_it
        self.refresh()

    async def address(self):
        return URL + ("#start" if self.opened_at or self.stage else "")

    async def all_of_it(self, _frame):
        self.reads += 1
        if self.opened_at and not self.stage and self.reads - self.opened_at > self.slow:
            self.stage = 1  # it takes a while to load
        self.refresh()
        return [dict(el) for el in self.shown]

    def refresh(self):
        self.draw = lambda _: self.all()
        if hasattr(self, "names"):
            super().refresh()

    def all(self):
        job = [text("Summer Intern, Data Engineering", 170, 156, 804, 93), text("Location: Lakewood, NJ", 170, 303, 200), control("AXLink", "Apply Now", 929, 296, 157, 44),
               text("Interested candidates should apply to this job by clicking on the button", 170, 700, 860), control("AXLink", "Join Our Talent Network", 1110, 900, 288, 44)]  # fmt: skip
        if not self.stage:
            return job
        lines = [control("AXMenuItem", n, 560, 300 + 24 * i, 300, 24, layer="menu") for i, n in enumerate(LISTS.get(self.open_list, []))]
        sheet = []
        if self.picker:
            sheet = [control("AXButton", "Cancel", 700, 800, layer="sheet"), control("AXButton", "Open", 840, 800, layer="sheet")]
            if self.line is not None:
                sheet.append(dict(role="AXTextField", id="PathTextField", value=self.line[:120], x=500, y=300, w=300, h=24, layer="sheet"))
        return [*lines, *sheet, *job, *({**el, "y": el["y"] - self.at, "over": True} for el in self.step())]

    def step(self):
        head = [control("AXButton", "", 1000, 67, 34, 34, label="Close"), text("SUMMER INTERN, DATA ENGINEERING", 576, 182, 415, 14), text(f"STEP {min(self.stage, 5)} OF 5", 541, 216, 85, 14)]
        later = lambda y: [control("AXButton", "CONTINUE LATER", 540, y, 487, 32), control("AXButton", "CANCEL", 540, y + 46, 487, 32)]  # noqa: E731
        if self.stage == 1:
            return [*head, text(self.note, 540, 300, 470, 70), text("What the site says of itself", 540, 700, 470, 200), control("AXButton", "I ACCEPT", 540, 1247, 487, 32), *later(1293), control("AXButton", "I DO NOT ACCEPT", 540, 1400, 487, 32)]
        if self.stage == 2:
            shown = [text(self.file, 588, 480, 300, 16)] if self.file else []
            return [*head, text("First you\u2019ll need to upload a Resume / CV.", 540, 383, 239, 13), *shown, control("AXButton", "UPLOAD A RESUME/CV", 588, 515, 425, 52), text("UPLOAD A RESUME/CV", 750, 534, 129, 15),
                    control("AXButton", "UPLOAD FROM DROPBOX", 588, 567, 425, 52), text("UPLOAD FROM DROPBOX", 744, 586, 141, 15), *([control("AXButton", "CONTINUE", 540, 680, 487, 32)] if self.file else []), *later(724)]  # fmt: skip
        if self.stage == 6:
            return [text("Thank you for applying!", 600, 200, 400, 40)]
        asks = {3: ["First Name", "Last Name", "Address", "City", "Country", "State", "Zip Code", "Phone"], 4: ["Are you legally authorized to work in the United States?"], 5: ["Email"]}[self.stage]
        out = list(head)
        for i, q in enumerate(asks):
            y = 320 + 90 * i
            empty = f"Select {q}" if q in ("Country", "State") else "Select" if q in LISTS else ""
            out += [text(q, 540, y - 22, 400, 16), control("AXPopUpButton" if q in LISTS else "AXTextField", q, 540, y, 487, 34, value=self.values.get(q, empty), required=True)]
        y = 320 + 90 * len(asks)
        return [*out, control("AXButton", "SUBMIT" if self.stage == 5 else "CONTINUE", 540, y, 487, 32), *later(y + 46)]

    def pressed(self, hit):
        name = hit.get("title") or hit.get("label")
        self.names.append(name)
        if hit["role"] == "AXMenuItem":
            self.values[self.open_list], self.open_list = name, ""
        elif name == "Apply Now":
            self.opened_at = self.opened_at or self.reads or 1
        elif name == "I ACCEPT":
            self.go_to(2)
        elif name == "UPLOAD A RESUME/CV":
            self.picker = True
        elif name in ("CONTINUE", "SUBMIT"):
            self.go_to(self.stage + 1)
        elif name in LISTS:
            self.open_list = name
        else:
            self.focus = name

    def go_to(self, stage):
        self.stage, self.at = stage, 0

    def do(self, line):
        verb, _, rest = line.partition(" ")
        if verb == "scroll":
            self.did.append(line)
            self.at = max(0, min(900, self.at + int(line.split()[4])))
        elif verb == "press" and self.picker:
            if rest == "cmd+shift+g":
                self.line = "/somewhere/else"
            elif rest == "return" and self.line is not None:
                self.file, self.line = self.line.split("/")[-1], None
            elif rest == "return":
                self.picker = False
                if self.moves_on:
                    self.go_to(3)
        elif verb == "press" and rest == "escape":
            self.open_list = ""
        elif verb == "type" and self.picker:
            self.line = rest.strip('"')
        elif verb == "click":
            # What is on top takes the press: a line of a list, a window for files, the application, and then the job.
            x, y = (round(int(v) * s / 1000) for v, s in zip(rest.split()[:2], (W, H), strict=True))
            on = [el for el in self.shown if el["role"] != "AXStaticText" and el["x"] - 2 <= x <= el["x"] + el["w"] + 2 and el["y"] - 2 <= y <= el["y"] + el["h"] + 2]
            self.did.append(line)
            self.pressed(max(on, key=lambda el: (bool(el.get("layer")), bool(el.get("over")))))
            if self.picker and self.pressed and on[0].get("title") == "Open":
                self.do("press return")
        elif verb != "press":
            return super().do(line)
        self.refresh()
        return None

    async def go(self):
        for turn in range(1, 400):
            lines = await self._work_apply(self.frame, turn)
            for line in lines.split("\n"):
                if line.startswith(("answer", "say", "done")):
                    self.did.append(line)
                elif line and not line.startswith("wait"):
                    self.do(line)
            if not lines or self._form is not None and self._form.stage == "over":
                break
        return next((x for x in self.did if x.startswith("answer")), "")


@pytest.fixture
def resume(tmp_path):
    file = tmp_path / "Sam_Rivers.pdf"
    file.write_bytes(b"made up")
    return file


@pytest.mark.parametrize("moves_on", [True, False])
@pytest.mark.parametrize("plain", [True, False])
def test_from_the_page_of_the_job_to_the_end(resume, plain, moves_on):
    page = Over(resume, moves_on=moves_on)
    page.apply_plain = plain  # or "Apply with Simplify", which never comes
    said = asyncio.run(page.go())
    assert "is sent" in said and page.stage == 6, (said, page.names)
    assert page.names.count("Apply Now") == 1 and page.names.count("I ACCEPT") == 1 and page.names.count("UPLOAD A RESUME/CV") == 1
    assert page.values["Country"] == "United States" and page.values["State"] == "New Jersey" and page.values["City"] == "Lakewood"
    assert page.file == "Sam_Rivers.pdf" and not {"CONTINUE LATER", "CANCEL", "Close", "UPLOAD FROM DROPBOX", "Join Our Talent Network"} & set(page.names)


def test_the_last_step_is_theirs(resume):
    page = Over(resume)
    page.form_details[details.SENDS] = "No"
    said = asyncio.run(page.go())
    assert "SUBMIT" in said and "is yours" in said and page.stage == 5 and "SUBMIT" not in page.names


@pytest.mark.parametrize("stage", [1, 2, 3])
def test_it_begins_at_the_step_that_is_open(resume, stage):
    page = Over(resume, stage=stage)
    assert "is sent" in asyncio.run(page.go()) and "Apply Now" not in page.names


@pytest.mark.parametrize(
    ("known", "note", "said"),
    [({details.TERMS: ""}, NOTE, "May I, here and in later applications?"), ({details.TERMS: "No"}, NOTE, "is yours"),
     ({}, NOTE + ". You also agree to binding arbitration.", "arbitration"), ({}, NOTE + ". A background check follows.", "background check")],
)  # fmt: skip
def test_what_is_not_accepted_for_them(resume, known, note, said):
    page = Over(resume, stage=1, note=note, **known)
    assert said in asyncio.run(page.go()) and "I ACCEPT" not in page.names and page.stage == 1


def test_without_a_job_or_a_form_it_is_one_for_the_model(resume):
    page = Over(resume)
    page.all = lambda: [text("News of the day", 100, 200, 400, 40), control("AXLink", "Sports", 100, 300)]
    assert asyncio.run(page._work_apply(page.frame, 1)) == "" and page.apply_on is False and page.cfg.max_turns == 5


def test_a_page_over_the_page_that_is_no_application():
    app = apply.Application(SimpleNamespace(form_details={}, _log=lambda *_, **__: None))
    job = [text("Data Intern", 100, 100), control("AXLink", "Apply Now", 900, 300)]
    cookies = [{**el, "over": True} for el in (text("We use cookies", 500, 300), control("AXButton", "Accept", 500, 400))]
    assert app.on_top(job + cookies) == job + cookies and not app.over
    column = [control("AXButton", t, 1060 + 110 * i, 200, 100, 30) for i, t in enumerate(("Autofill", "Resume Score", "Profile"))]
    form = [{**el, "over": True} for el in (text("STEP 1 OF 8", 500, 300), control("AXButton", "Next", 500, 400))]
    files = [control("AXButton", "Open", 700, 700, layer="sheet")]
    assert app.on_top(files + job + column + form) == files + column + form and app.over


@pytest.mark.parametrize(
    ("value", "label", "empty"),
    [("Select Country", "Country*", True), ("- Select your country -", "Country", True), ("Country *", "Country", True), ("Please select a state", "State", True), ("Choose an option", "Gender", True),
     ("United States", "Country", False), ("Select Comfort", "Employer", False), ("Yes", "Do you agree?", False), ("Indiana", "State", False)],
)  # fmt: skip
def test_what_a_list_says_before_anything_is_chosen(value, label, empty):
    assert forms._only_asks(value, label) is empty
    page = [text(label, 100, 230, 120, 15), control("AXPopUpButton", label, 100, 250, 300, 30, value=value)]
    assert (forms.read_fields(page, W, H)[0].value == "") is empty


@pytest.mark.parametrize(
    ("task", "on"),
    [("Apply to this application.", True), ("Apply to this internship for me", True), ("apply without simplify to this job", True), ("fill out this application", True), ("Apply here", True),
     ("fill out this form", False), ("apply the filter", False), ("cancel this application", False), ("apply this formula to the column", False), ("what is this job", False)],
)  # fmt: skip
def test_who_asks_for_an_application(task, on):
    assert apply.for_a_job(task) is on


def test_the_company_at_the_end_of_the_title():
    assert apply.last_of_title(TITLE) == "Clearwater House" and apply.last_of_title("Data Intern \u2014 Little Zen") == ""
    assert not re.search(r"\d", apply.last_of_title(TITLE))


def names_inside(country="", state=""):
    """The third step as the browser told it: the name stands in the box, and goes to its upper edge when something is in it."""
    out = [text("Contact Details", 544, 331, 108, 16)]
    rows = [("First Name", "Sam"), ("Street Address", ""), ("City", ""), ("Country", country), ("State/Region", state), ("Postal", ""), ("Mobile Phone", "")]
    for i, (q, has) in enumerate(rows):
        y, list_ = 403 + 50 * i, q in ("Country", "State/Region")
        out += [text(q, 566, y - 6 if has else y + 12, 60, 11 if has else 14), {**control("AXPopUpButton" if list_ else "AXTextField", "" if list_ else q, 554, y, 459, 35, required=True), **({"value": has} if has else {})}]
    return out


@pytest.mark.parametrize(("country", "state"), [("", ""), ("United States", ""), ("United States", "New Jersey")])
def test_a_name_that_stands_in_the_box_is_that_of_the_box(country, state):
    got = {f.label: (f.kind, f.value) for f in forms.read_fields(names_inside(country, state), W, H)}
    assert got == {"First Name": ("text", "Sam"), "Street Address": ("text", ""), "City": ("text", ""), "Country": ("popup", country), "State/Region": ("popup", state), "Postal": ("text", ""), "Mobile Phone": ("text", "")}
    assert details.value_for("Postal", {"zip code": "07001"}) == "07001"


def test_what_is_picked_in_a_list_is_not_its_name():
    page = [text("State", 100, 200, 60, 15), control("AXPopUpButton", "", 100, 220, 300, 34), text("Indiana", 110, 230, 60, 15), text("Degree", 100, 270, 60, 15), control("AXPopUpButton", "", 100, 290, 300, 34, value="BS")]
    assert [(f.label, f.kind) for f in forms.read_fields(page, W, H)] == [("State", "popup"), ("Degree", "popup")]
