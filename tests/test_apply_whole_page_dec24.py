"""24 December, 12:13: Simplify had filled in all but three boxes of a long form, and the page was turned 50 times to look
at them. Now all of the page is read at once and moved only to what is wrong. The people and the companies are made up."""

import asyncio
import re
from types import SimpleNamespace

import pytest

from test_apply_dec24 import SAM, no_waiting, script  # noqa: F401
from test_sheet_dec22 import H, W, Site, control, text

from tantis import details
from tantis.brain import apply, forms
from tantis.brain.choices import offices_in, state_of
from tantis.server.session import Session

STATES = "New York, New Jersey, Indiana"
OFFICE = "We are an office-first culture. Which office would you like to work in?"
OFFICES = ("Greenwich, CT", "New York, NY", "Hoboken, New Jersey", "Fort Wayne, IN")
TALL = 3600


class LongForm(Site):
    """A form four windows long, filled in already, under a window that shows 840 pixels of it."""

    tall = TALL
    asked = ("First Name", "Last Name", "City", *(f"Made-up question {i}" for i in range(24)), "How did you hear about us?")

    def __init__(self, whole=True, wheel=1.0, **wrong):
        super().__init__("Apply to this internship with help from Simplify", None, None)
        self.cfg = SimpleNamespace(dry_run=False, guide=False, max_turns=5, max_seconds=60.0)
        self.form_details, self.apply_on = dict(SAM) | {details.OFFICES: STATES}, True
        self.apply_left = apply.Left(simplify=False, company="Clearwater House")
        self.at, self.wheel, self.sent, self.ticked = 0, wheel, False, set()
        self.values = {q: "as it should be" for q in self.asked} | {"First Name": "Sam", "Last Name": "Rivers", "City": "Lakewood", "How did you hear about us?": "LinkedIn"} | wrong
        self.app_windows = lambda: [[0, 0, W, H]]
        if whole:
            self.whole_page = self.all_of_it
        self.refresh()

    async def all_of_it(self, _frame):
        return self.all()

    def refresh(self):
        self.draw = lambda _: [el for el in self.all() if el["y"] + el["h"] > 0 and el["y"] < H]
        if hasattr(self, "ticked"):
            super().refresh()

    def all(self):
        if self.sent:
            return [text("Thank you for applying!", 100, 200, 400, 40)]
        out = [text("Data Intern", 100, 80, 300, 40)]
        for i, q in enumerate(self.asked):
            out += [text(q, 100, 178 + 100 * i, 300, 16), control("AXTextField", q, 100, 200 + 100 * i, 300, 30, value=self.values[q], required=True)]
        y = 200 + 100 * len(self.asked)
        out.append(text(OFFICE, 100, y, 600, 16))
        for i, n in enumerate(OFFICES):
            out += [control("AXCheckBox", n, 100, y + 30 + 34 * i, 16, 16, value="1" if n in self.ticked else "0", group=OFFICE), text(n, 124, y + 28 + 34 * i, 200, 20)]
        out.append(control("AXButton", "Submit application", 100, TALL - 80, 200, 40))
        return [{**el, "y": el["y"] - self.at} for el in out]

    def pressed(self, hit):
        if hit["role"] == "AXCheckBox":
            self.ticked ^= {hit["title"]}
        elif hit["title"] == "Submit application":
            self.sent = True
        else:
            self.focus = hit["title"]

    def do(self, line):
        if line.startswith("scroll"):
            self.did.append(line)
            self.at = max(0, min(self.tall - H, self.at + round(int(line.split()[4]) * self.wheel)))
            return self.refresh()
        super().do(line)

    async def go(self):
        for turn in range(1, 300):
            lines = await self._work_apply(self.frame, turn)
            for line in lines.split("\n"):
                if line.startswith(("answer", "say", "done")):
                    self.did.append(line)
                elif line and not line.startswith("press"):
                    self.do(line)
            if not lines or self._form is not None and self._form.stage == "over":
                break
        return sum(line.startswith("scroll") for line in self.did)


@pytest.mark.parametrize("wheel", [0.35, 1.0, 1.6])
def test_the_page_goes_only_to_what_is_wrong(wheel):
    page = LongForm(wheel=wheel, City="Fort Wayne")
    turns = asyncio.run(page.go())
    assert page.sent and page.values["City"] == "Lakewood" and page.ticked == set(OFFICES[1:])
    assert turns <= 6
    assert not any(re.match(r"scroll \S+ \S+ 0 -", line) for line in page.did)  # never back to the top


def test_a_box_on_the_screen_is_put_right_without_a_turn():
    page = LongForm(City="Fort Wayne")
    asyncio.run(page.go())
    assert page.did[0].startswith("click") and page.did[1] == 'type "Lakewood"'


def test_an_app_that_reads_only_its_window_goes_screen_by_screen():
    page = LongForm(whole=False, City="Fort Wayne")
    turns = asyncio.run(page.go())
    assert page.sent and page.values["City"] == "Lakewood" and page.ticked == set(OFFICES[1:]) and turns > 6


def test_an_office_that_was_ticked_wrongly_is_taken_off():
    page = LongForm()
    page.ticked = {"Greenwich, CT", "New York, NY"}
    asyncio.run(page.go())
    assert page.ticked == set(OFFICES[1:])


@pytest.mark.parametrize(("name", "state"), [("New York, NY", "ny"), ("NYC office", "ny"), ("Jersey City, NJ", "nj"), ("New Jersey", "nj"), ("Fort Wayne, IN", "in"), ("Indiana, PA", "pa"), ("Remote", ""), ("Working in person", "")])
def test_the_state_of_an_office(name, state):
    assert state_of(name) == state


@pytest.mark.parametrize(("label", "names", "right"), [
    (OFFICE, OFFICES, [1, 2, 3]), ("Preferred work location", ("Stamford, CT", "Boston, MA"), []),
    ("Which state do you live in?", ("New York", "New Jersey", "Indiana"), []),  # where they live is another question
    ("Which languages do you speak?", ("English", "French", "Indian languages"), []),
])  # fmt: skip
def test_the_offices_in_their_states(label, names, right):
    assert sorted(offices_in(STATES, label, list(names))) == right
    assert offices_in("", label, list(names)) == []  # only when their file says so


def test_a_country_code_of_two_texts_is_read_as_one():
    """Zen gave "+" and "1", each for itself, beside a box of 4 pixels: it counted as empty, and was opened again and again."""
    small = control("AXComboBox", "Country", 100, 300, 4, 30)
    assert forms._picked(small, [text("+", 130, 306, 8, 18), text("1", 138, 306, 8, 18), text("Phone", 240, 306, 60, 18)], "Country") == "+1"


def test_what_is_only_said_to_a_screen_reader():
    box = control("AXComboBox", "Location (City)", 100, 300, 400, 30)
    said = text("option Lakewood, New Jersey, United States, selected.", 100, 290, 2, 2)
    assert forms._picked(box, [said], "Location (City)") == "Lakewood, New Jersey, United States"
    assert forms._picked(box, [text("12 results available.", 100, 290, 2, 2)], "Location (City)") == ""


@pytest.mark.parametrize(("question", "answer"), [
    ("Do you require any type of visa sponsorship now or in the future?", "No"),
    ("Do you currently require any type of visa sponsorship?", "No"),
    ("What is your LinkedIn profile URL? If applicable, please share the link.", "https://www.linkedin.com/in/samrivers"),
])  # fmt: skip
def test_wordings_of_that_form(question, answer):
    assert details.value_for(question, SAM | {"linkedin": "https://www.linkedin.com/in/samrivers"}) == answer


@pytest.mark.parametrize(("over", "right"), [(("School*",), ["2029"]), (("School*", "Company name*"), [])])
def test_the_end_of_a_school_is_when_they_graduate(over, right):
    """An "End date" beside a job is another one."""
    app = script()
    app.known = dict(SAM) | {"school": "Harborview State University", "graduation date": "May 2029"}
    app.schooling = len(over) == 1
    assert app.ways(forms.Field("End date year*", "text", control("AXTextField", "End date year", 100, 300), known=app.known)) == right


def test_the_address_is_not_asked_for_over_a_window_for_files():
    """That question took 0.7 s among 2,785 files, and each look at the window stood in line behind it: 7 s."""
    page, asked = LongForm(), []

    async def address():
        asked.append(1)
        return "https://jobs.example.com/"

    async def window(_frame):
        return [control("AXButton", "Cancel", 600, 700, layer="sheet"), control("AXButton", "Open", 700, 700, layer="sheet")]

    page.page_address = address
    app = apply.Application(page, page.apply_left)
    assert asyncio.run(app.read()).url == "https://jobs.example.com/" and len(asked) == 1
    page.whole_page = window
    seen = asyncio.run(app.read())
    assert app.picker(seen) and seen.url == "https://jobs.example.com/" and len(asked) == 1


def test_nothing_of_the_form_is_read_over_a_window_for_files():
    """12:54: the lines on the screen were others with that window open, so the heading over them was looked for in all of
    the text: the names of 2,785 files, 6 s, before Cmd+Shift+G."""
    page, asked = LongForm(), []

    async def everything():
        asked.append(1)
        return [], []

    page.page_text, page._heads_above, page._whole_tries, page._whole_texts = everything, {}, {}, {}
    app = apply.Application(page, page.apply_left)
    asyncio.run(app.read())
    before = len(asked)
    assert before  # the form alone does ask: its first box is a name, with no heading over it
    long = text("This is a question that goes on and on. " * 40, 100, 300)

    async def window(_frame):
        return [*page.all(), long, control("AXButton", "Cancel", 600, 700, layer="sheet"), control("AXButton", "Open", 700, 700, layer="sheet"), text("Sam_Rivers.pdf", 600, 400, layer="sheet")]

    page.whole_page = window
    seen = asyncio.run(app.read())
    assert app.picker(seen) and seen.fields == [] and len(asked) == before


@pytest.mark.parametrize("at", [900, 1800, TALL - H])
def test_what_stands_above_the_window_is_reached(at):
    """Simplify leaves the page at its foot. The place of the resume, 2,740 pixels higher, counted as 2,740 pixels tall, so
    it never seemed to stand well, and the page was turned seven times."""
    page = LongForm()
    page.at = at
    page.refresh()
    app = apply.Application(page, page.apply_left)

    async def do(*lines):
        for line in lines:
            page.do(line)

    app.do = do

    async def there():
        await app.read()
        el = next(x for x in page.all() if x.get("title") == "Last Name")
        return await app.bring(el, 0)

    assert asyncio.run(there()) is not None
    assert len(page.did) == 1 and 60 <= next(x["y"] for x in page.all() if x.get("title") == "Last Name") < H


def test_a_resume_that_went_in_later_is_no_open_question(tmp_path):
    """12:54: the first try had failed, the second put the file in, and the user was still told "I could not attach it"."""
    file = tmp_path / "Sam_Rivers.pdf"
    file.write_bytes(b"made up")
    page = LongForm()
    app = apply.Application(page, page.apply_left)
    app.left.resume = str(file)
    app.open["Resume"] = ("I could not attach it", [], True)
    put = control("AXButton", "Attach", 100, 400)

    async def attach(*_a):
        return True

    app.attach, app.place_of_resume = attach, lambda _: (text("Resume/CV", 100, 370), [], [put])
    seen = apply.Page(SimpleNamespace(width=W, height=H), [put], [], apply.Panel(), "")
    assert asyncio.run(app.file(seen)) is True and app.open == {} and app.left.changed == ["Resume"]


def survey_of_a_resume(tmp_path, y, shows=lambda looks: False):
    """`by_survey` on a page with nothing but the place of the resume, `y` from the top of the window; `shows`: the window
    has the right file, at this look."""
    file = tmp_path / "Sam_Rivers.pdf"
    file.write_bytes(b"made up")
    page = LongForm()
    app = apply.Application(page, page.apply_left)
    app.left.resume, app.left.simplify = str(file), False
    put, name, pressed, looks = control("AXButton", "Attach", 100, y, 80, 30), text("Sam_Rivers.pdf", 100, 300), [], []
    whole = apply.Page(SimpleNamespace(width=W, height=H), [put], [], apply.Panel(), "")
    window = apply.Page(SimpleNamespace(width=W, height=H), [put, name], [], apply.Panel(), "")

    async def survey():
        return whole, 0

    async def bring(*_a):
        return put

    async def read():
        looks.append(1)
        return window if shows(len(looks)) else whole

    async def attach(*_a):
        pressed.append("attach")
        return True

    async def rest(*_a):
        return None

    app.survey, app.bring, app.read, app.attach, app.rest = survey, bring, read, attach, rest
    app.place_of_resume = lambda p: (text("Resume/CV", 100, 270), [name] if p is window else [], [put])
    assert asyncio.run(app.by_survey()) is True
    return pressed, app.open.get("Resume", ("",))[0]


@pytest.mark.parametrize("y", [400, H - 40])
def test_a_place_for_the_resume_at_the_lower_edge_of_the_page_is_used(tmp_path, y):
    """28 December, 17:58 and 18:04: "I could not attach it", and nothing had been pressed. The page went no further."""
    assert survey_of_a_resume(tmp_path, y) == (["attach"], "")


def test_a_resume_that_is_there_by_the_next_look_is_no_failure(tmp_path):
    assert survey_of_a_resume(tmp_path, 400, shows=lambda looks: True) == ([], "")


def test_one_that_is_out_of_reach_is_told_and_nothing_is_pressed(tmp_path, capsys):
    pressed, said = survey_of_a_resume(tmp_path, H + 30)
    assert pressed == [] and said == apply.UNATTACHED and "resume not attached: try 3, its place found" in capsys.readouterr().err


def test_the_whole_page_is_asked_for_in_so_many_words():
    sent = []

    async def request(key, kind, limit, **kw):
        sent.append(kw)
        return {"elements": [control("AXTextField", "City", 100, 2400)], "frame": [W, H], "windows": []}

    s = SimpleNamespace(request=request, frame_guard=None)
    s.ax_query = lambda form=False: Session.ax_query(s, form)
    got = asyncio.run(Session.whole_page(s, SimpleNamespace(width=W, height=H)))
    assert got[0]["y"] == 2400 and sent[0]["form"] is True
    asyncio.run(Session.ax_query(s))
    assert "form" not in sent[1]  # an older app knows no such word
    assert asyncio.run(Session.whole_page(s, SimpleNamespace(width=W, height=H + 1))) is None


class SameNames(LongForm):
    """Three jobs with boxes of the same names, over the rest of the form. 24 December, 17:08: 17 turns of a real page, to
    look at boxes that nothing was pressed in, and to aim at the wrong one of several."""

    JOBS, STEP = 3, 900
    tall = TALL + JOBS * STEP

    def all(self):
        if self.sent:
            return super().all()
        out = [{**el, "y": el["y"] + self.JOBS * self.STEP} for el in super().all()]
        out.append(text("My Information", 100, self.JOBS * self.STEP + 130 - self.at, 220, 30))
        for i in range(self.JOBS):
            y = 100 + i * self.STEP - self.at
            out += [text(f"Work Experience {i + 1}", 100, y, 200, 16), control("AXTextField", "Job Title", 100, y + 60, 300, 30, value="Tester", required=True),
                    control("AXCheckBox", "I currently work here", 100, y + 120, 16, 16, value="0", group=f"Work Experience {i + 1}"), text("I currently work here", 124, y + 118, 200, 20),
                    control("AXTextField", "Made-up total", 100, y + 200, 300, 30, value="1", required=True)]  # fmt: skip
        return out


@pytest.mark.parametrize("wheel", [0.35, 1.0])
@pytest.mark.parametrize("nth", [0, 1, 2])
def test_of_several_boxes_with_one_name_the_right_one_is_reached(wheel, nth):
    page = SameNames(wheel=wheel)
    page.at = 2400
    page.refresh()
    app = apply.Application(page, page.apply_left)

    async def do(*lines):
        for line in lines:
            page.do(line)

    app.do = do

    async def there():
        await app.read()
        el = [x for x in page.all() if x.get("title") == "Made-up total"][nth]
        return await app.bring(el, 0)

    assert asyncio.run(there()) is not None
    y = [x for x in page.all() if x.get("title") == "Made-up total"][nth]["y"]
    assert 0 < y < H and len(page.did) <= 3, (y, page.did)


def test_a_box_that_nobody_has_to_tick_is_no_reason_to_go_there():
    page = SameNames(City="Fort Wayne")
    turns = asyncio.run(page.go())
    assert page.sent and page.values["City"] == "Lakewood" and turns <= 7
    assert not any(re.match(r"scroll \S+ \S+ 0 -", line) for line in page.did)
