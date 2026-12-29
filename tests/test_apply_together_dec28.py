"""28 December: each box of an application had a reply of its own (2.2 s), and a list that did not have the answer was
read to its end twice. Plain boxes are now filled together and each is checked. Everything here is made up."""

import asyncio


import pytest

from test_apply_dec24 import SAM, no_waiting  # noqa: F401
from test_apply_whole_page_dec24 import LongForm
from test_brain import _live
from test_server import as_brain_host
from test_sheet_dec22 import H, control, text

from tantis.brain import apply
from tantis.types import Frame

QUESTIONS = tuple(f"Made-up question {i}" for i in range(12))


class Plain(LongForm):
    """A dozen boxes that are all empty, and the answers to them in the user's file."""

    asked = ("First Name", "Last Name", *QUESTIONS)

    def __init__(self, **wrong):
        super().__init__(**{q: "" for q in self.asked} | wrong)
        self.form_details |= {q.lower(): f"answer {i}" for i, q in enumerate(QUESTIONS)}
        self.replies = []

    def wanted(self):
        return {"First Name": "Sam", "Last Name": "Rivers"} | {q: f"answer {i}" for i, q in enumerate(QUESTIONS)}

    async def go(self):
        for turn in range(1, 300):
            lines = await self._work_apply(self.frame, turn)
            self.replies.append(lines.split("\n"))
            for line in self.replies[-1]:
                if line.startswith(("answer", "say", "done")):
                    self.did.append(line)
                elif line and line != "press tab" and line != "press cmd+a":
                    self.do(line)
            if not lines or self._form is not None and self._form.stage == "over":
                break

    def typing(self):
        return [r for r in self.replies if any(line.startswith("type") for line in r)]


def test_a_dozen_boxes_take_two_replies():
    page = Plain()
    asyncio.run(page.go())
    assert page.sent and {q: page.values[q] for q in page.asked} == page.wanted()
    assert len(page.typing()) <= 5 and max(len(r) for r in page.typing()) > 8  # five or six stand in a window


def test_they_are_filled_from_the_lowest_up_and_tabbed_out_of_once():
    page = Plain()
    asyncio.run(page.go())
    first = page.typing()[0]
    heights = [int(line.split()[2]) for line in first if line.startswith("click")]
    assert heights == sorted(heights, reverse=True) and first.count("press tab") == 1 and first[-1] == "press tab"


class Shifts(Plain):
    """A line "required" under each empty box, which goes when the box is filled: what is below moves up."""

    def all(self):
        out, up = [], 0
        for el in super().all():
            out.append({**el, "y": el["y"] - up})
            if el["role"] == "AXTextField":
                if self.values[el["title"]]:
                    up += 24
                else:
                    out.append(text("This field is required.", el["x"], el["y"] - up + 34, 200, 14))
        return out


def test_a_line_that_goes_under_a_box_moves_nothing_that_is_still_to_come():
    page = Shifts()
    asyncio.run(page.go())
    assert page.sent and {q: page.values[q] for q in page.asked} == page.wanted()


def test_a_box_that_did_not_take_it_goes_by_itself():
    class Deaf(Plain):
        deaf = 1

        def do(self, line):
            if line.startswith("type") and self.focus == "Made-up question 2" and self.deaf:
                self.deaf -= 1
                self.did.append(line)
                return
            super().do(line)

    page = Deaf()
    asyncio.run(page.go())
    assert page.sent and {q: page.values[q] for q in page.asked} == page.wanted()
    assert sum('type "answer 2"' in r for r in page.replies) == 2  # with the others, and once by itself


def test_words_in_a_box_that_nothing_was_meant_for_are_taken_out():
    """The page moved, and one answer went into a box that the user has no answer for: it does not stay there."""

    class Astray(Plain):
        asked = (*Plain.asked, "Nickname of a pet")
        slips = 1

        def do(self, line):
            if line.startswith("type") and self.focus == "Made-up question 1" and self.slips:
                self.slips, self.focus = 0, "Nickname of a pet"
            if line == "press delete":
                self.values[self.focus] = ""
                return self.refresh()
            super().do(line)

    page = Astray()
    page.values["Nickname of a pet"] = ""
    asyncio.run(page.go())
    assert page.values["Nickname of a pet"] == "" and page.values["Made-up question 1"] == "answer 1"


def test_the_ticks_of_one_question_are_one_reply():
    page = LongForm()
    page.said, old = [], page._work_apply

    async def work(frame, turn):
        page.said.append(lines := await old(frame, turn))
        return lines

    page._work_apply = work
    asyncio.run(page.go())
    assert page.sent and page.ticked == {"New York, NY", "Hoboken, New Jersey", "Fort Wayne, IN"}
    assert len([x for x in page.said if x.count("click") == 3]) == 1


def test_what_the_site_puts_together_itself_is_left():
    app = apply.Application(Plain(), apply.Left())

    def box(y, value):
        return control("AXTextField", "Full name", 100, y, 300, 30, value=value)

    cleared = []

    async def bring(el, lower, f=None):
        cleared.append(el)

    app.bring = bring
    asyncio.run(app.gone_astray({("AXTextField", "Full name", 100): [box(200, "")]}, {("AXTextField", "Full name", 100): [box(200, "Sam Rivers")]}, ["Sam", "Rivers"], {}))
    assert not cleared and not app.open
    asyncio.run(app.gone_astray({("AXTextField", "Full name", 100): [box(200, "")]}, {("AXTextField", "Full name", 100): [box(200, "Rivers")]}, ["Sam", "Rivers"], {}))
    assert cleared and app.open  # it could not be brought into view: asked about, and nothing is sent


def test_stopping_is_obeyed_between_the_boxes():
    """The batch is one reply of ordinary lines, so the loop's look at "stop" before each line holds."""
    page = Plain()
    asyncio.run(page.go())
    assert all(line.split()[0] in ("click", "press", "type") for line in page.typing()[0])


@pytest.mark.parametrize(("label", "value"), [("Start date", "May 2029"), ("Location", "Lakewood, NJ, USA"), ("School", "Harbor College")])
def test_what_opens_something_has_its_own_turn(label, value):
    page = LongForm()
    app = apply.Application(page, page.apply_left)
    app.known = {**SAM, label.lower(): value}
    f = apply.Field(label, "text", control("AXTextField", label, 100, 300, 300), "")
    f.known = app.known
    assert app.ways(f) and app.of_a_batch(f) == []


def test_what_is_to_be_agreed_to_has_its_own_turn():
    page = LongForm()
    app = apply.Application(page, page.apply_left)
    f = apply.Field("I agree to the terms and the privacy statement", "check", control("AXCheckBox", "I agree", 100, 300, 16, 16), "")
    f.known = {**SAM, f.label.lower(): "Yes"}
    assert app.of_a_batch(f) == []


def test_every_line_of_a_batch_runs_in_the_app(monkeypatch):
    """The loop's guards against a step made twice are not for these: the same words twice, cmd+a twice, two "No"."""
    as_brain_host(monkeypatch, "macos")
    lines = ['click 100 300 "No"', "press cmd+a", 'type "same words"', 'click 100 400 "No"', "press cmd+a", 'type "same words"', "press tab"]

    async def run(self):
        await self.do(*lines)
        raise apply.Ended("Your application is sent.", "The application is sent", sent=True)

    monkeypatch.setattr(apply.Application, "run", run)
    brain, provider, _, _ = _live('done "x"\n', early_done_threshold=None, verify_done=False, platform="macos", coordinate_space="norm1000", draw=True, max_seconds=60)
    provider.brief, brain.frontmost_app, brain.apply_on, brain.form_details = True, lambda: "Safari", True, dict(SAM)
    brain._leads = lambda: True
    execute, ran = brain.executor.execute, []

    async def does(cmd, frame):
        ran.append(cmd.raw)
        old = brain.ring.newest()
        brain.ring.push(Frame(old.jpeg, old.width, old.height, brain.clock.now(), changed=True), seq=old.seq + 1)
        return await execute(cmd, frame)

    brain.executor.execute = does
    asyncio.run(brain.run("Apply to this application with simplify."))
    assert [r.split()[0] for r in ran] == [r.split()[0] for r in lines] + ["answer", "done"]  # none was skipped


class Years:
    """A list that has the years 2000 to 2019: ten lines in sight, and at its end the wheel moves it out of sight."""

    def __init__(self):
        self.at, self.gone, self.turns = 5, False, 0

    def lines(self):
        return [] if self.gone else [text(str(2000 + i), 100, 340 + 30 * n, 200) for n, i in enumerate(range(self.at, self.at + 10))]


def test_a_list_that_leaves_sight_at_its_end_is_not_read_again():
    page, years = LongForm(), Years()
    app = apply.Application(page, page.apply_left)

    async def lines(f, ways, before, seconds):
        return None, years.lines()

    async def turn(shown, way=1):
        years.turns += 1
        app.wheeled = 120
        if years.at == 10 and way > 0 and years.turns > 3:
            years.gone = True
        years.at = max(0, min(10, years.at + 5 * way))

    async def back(at, dy):
        years.turns += 1
        years.at = 0

    async def nothing(*_a):
        return None

    app.lines, app.turn_lines, app.turn, app.rest, app.wheel_is_free = lines, turn, back, nothing, nothing
    app.turned_by = lambda *_a: None
    f = apply.Field("Year you finished", "popup", control("AXPopUpButton", "Year", 100, 300, 200), "")
    i, _ = asyncio.run(app.turn_list(f, ["2031"], [], years.lines()))
    assert i is None and (app.key(f), "2031") in app.read_out


@pytest.mark.parametrize(("browser", "least"), [("Zen", 1500), ("Safari", 0)])
def test_a_screen_is_two_thirds_of_a_window(monkeypatch, browser, least):
    monkeypatch.setattr(apply, "PULLS", {"Zen": 0.35})
    page = LongForm()
    page.frontmost_app = lambda: browser
    app = apply.Application(page, page.apply_left)
    if browser == "Zen":
        assert app.stride() >= least and app.stride() * 0.35 <= 0.7 * H
    else:
        assert app.stride() == page._stride(680)  # nothing is known of its wheel: as before
