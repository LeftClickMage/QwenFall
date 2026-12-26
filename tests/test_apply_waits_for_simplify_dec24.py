"""24 December, 23:36, a real Workday form: Simplify was putting in nine jobs, one under the other, when the resume was
attached. The file was lost, Simplify's own came after it, and with taking that one away the tries were used up: the place
stayed empty, and the user was asked. Everything here is made up."""

import asyncio
from types import SimpleNamespace

import pytest

from test_apply_whole_page_dec24 import LongForm
from test_sheet_dec22 import H, control, text

from qwenfall.brain import apply

OWN, THEIRS = "Sam_Rivers_Engineering.pdf", "Sam_Rivers_old.pdf"
STEPS = ("My Information", "My Experience", "Application Questions", "Voluntary Disclosures", "Review")


class Experience(LongForm):
    """Workday's "My Experience" while Simplify fills it in. A file that comes before the end is lost."""

    def __init__(self, jobs=9, gap=2.0, first=2.0, says=None, own_resume=True, wipes=True):
        super().__init__()
        self.clock, self.jobs, self.gap, self.first, self.says = 0.0, jobs, gap, first, says or (lambda _t: "Autofill complete!")
        self.files, self.own_resume, self.wipes, self.tries = [], own_resume, wipes, []
        self.end = first + jobs * gap
        self.whole_page = self.now
        self.page_address = self.address
        self.put_theirs = False

    @property
    def tall(self):
        return max(H, 230 + 500 * getattr(self, "jobs", 0) + 900)

    async def address(self):
        return "https://sam.example.com/job/apply/applyManually"

    async def now(self, _frame):
        return self.all()

    def all(self):
        if not hasattr(self, "jobs"):
            return super().all()
        if self.clock >= self.end and self.own_resume and not self.put_theirs:
            self.put_theirs, self.files = True, [THEIRS]
        steps = [text(n, 100 + 150 * i, 60, 120, 14) for i, n in enumerate(STEPS)]
        out = [*steps, text("My Experience", 500, 100, 140, 24), text("Work Experience", 100, 180, 140, 20)]
        n = max(0, min(self.jobs, int((self.clock - self.first) // self.gap) + 1)) if self.clock >= self.first else 0
        y = 230
        for i in range(1, n + 1):
            out += [text(f"Work Experience {i}", 100, y, 120, 16), text("Job Title", 100, y + 30, 80, 14), control("AXTextField", "Job Title", 100, y + 50, 300, 30, value=f"Tester {i}", required=True)]
            y += 500
        y += 300
        out += [text("Resume/CV", 100, y, 90, 20), text("Upload a file (5MB max)", 100, y + 25, 130, 14)]
        for i, f in enumerate(self.files):
            out += [text(f, 140, y + 60 + 60 * i, 200, 16), control("AXButton", f"Delete {f}", 700, y + 58 + 60 * i, 30, 24)]
        y += 60 * len(self.files)
        out += [control("AXButton", "Select files", 380, y + 60, 90, 30), control("AXButton", "Save and Continue", 700, y + 300, 160, 40)]
        out = [{**el, "y": el["y"] - self.at} for el in out]
        tabs = [control("AXButton", t, 1060 + 110 * i, 200, 100, 30) for i, t in enumerate(("Autofill", "Resume Score", "Profile"))]
        return [*out, *tabs, text(self.says(self.clock), 1060, 300, 200, 20)]

    def pressed(self, hit):
        if hit["title"].startswith("Delete "):
            self.files.remove(hit["title"][7:])


def script(page, tmp_path, monkeypatch):
    own = tmp_path / OWN
    own.write_bytes(b"%PDF")
    app = apply.Application(page, page.apply_left)
    app.left.simplify, app.left.resume, app.pages, app.said_before = True, str(own), 1, "Autofill complete!"

    async def rest(seconds):
        page.clock += seconds
        await asyncio.sleep(0)

    async def do(*lines):
        for line in lines:
            page.clock += 0.3
            page.refresh()
            page.do(line)
            page.refresh()
        return page.frame

    async def attach(_put, path):
        page.tries.append(round(page.clock, 1))
        page.clock += 3.0
        if page.wipes and page.clock < page.end:
            page.clock += 5
            return False
        page.files.append(path.name)
        return True

    async def onwards():
        pass

    app.rest, app.do, app.attach, app.onwards = rest, do, attach, onwards
    app.note_job = lambda _p: None
    monkeypatch.setattr(apply, "time", SimpleNamespace(monotonic=lambda: page.clock, time=lambda: page.clock))
    return app


async def fill(app):
    await app.form(await app.read())


@pytest.mark.parametrize("gap", [1.0, 2.0, 4.0])
def test_the_resume_waits_until_every_job_is_in(tmp_path, monkeypatch, gap):
    page = Experience(gap=gap)
    asyncio.run(fill(script(page, tmp_path, monkeypatch)))
    assert page.files == [OWN]
    assert len(page.tries) == 1 and page.tries[0] >= page.end


def test_it_is_not_waited_for_long_after_the_last_job(tmp_path, monkeypatch):
    page = Experience(gap=2.0)
    asyncio.run(fill(script(page, tmp_path, monkeypatch)))
    assert page.tries[0] <= page.end + 12


def test_when_the_wait_was_skipped_the_moving_page_is_seen(tmp_path, monkeypatch):
    page = Experience(gap=2.0)
    app = script(page, tmp_path, monkeypatch)
    app.left.simplify = True

    async def skipped(p, again=False):
        return p

    app.simplify = skipped
    asyncio.run(fill(app))
    assert page.files == [OWN] and page.tries[0] >= page.end


def test_to_take_away_the_other_resume_is_no_try(tmp_path, monkeypatch):
    """Two tries were lost before Simplify's own came. It went, and nothing was put in its place."""
    page = Experience(jobs=0, first=0)
    app = script(page, tmp_path, monkeypatch)
    app.failed["resume"] = 2

    async def again():
        await app.walk()

    app.left_at, app.open = None, {}
    app.seen = set()
    asyncio.run(again())
    assert page.files == [OWN]


def test_after_three_lost_tries_it_is_tried_once_more_at_the_end(tmp_path, monkeypatch):
    page = Experience(jobs=0, first=0, own_resume=False)
    app = script(page, tmp_path, monkeypatch)
    right, n = app.attach, []

    async def attach(put, path):
        n.append(1)
        return False if len(n) <= 3 else await right(put, path)

    app.attach = attach
    asyncio.run(fill(app))
    assert page.files == [OWN] and "Resume" not in app.open


def test_what_can_never_be_attached_is_asked_about(tmp_path, monkeypatch):
    page = Experience(jobs=0, first=0, own_resume=False)
    app = script(page, tmp_path, monkeypatch)

    async def attach(*_):
        page.tries.append(1)
        return False

    app.attach = attach
    with pytest.raises(apply.Ended, match="Resume") as over:
        asyncio.run(fill(app))
    assert "could not attach it" in over.value.said
    assert 3 <= len(page.tries) <= 6


def test_a_panel_that_came_late_on_one_page_counts_on_the_next(tmp_path, monkeypatch):
    page = Experience(gap=2.0)
    app = script(page, tmp_path, monkeypatch)
    app.left.simplify = False  # the page before was slow, and no panel was seen there
    asyncio.run(fill(app))
    assert page.files == [OWN] and page.tries[0] >= page.end


def test_an_empty_box_of_the_next_step_is_no_complaint_about_this_one(tmp_path, monkeypatch):
    """Simplify is still typing there, and the page already says that a box "is required"."""
    page = Experience(jobs=9)
    app = script(page, tmp_path, monkeypatch)
    app.onwards = apply.Application.onwards.__get__(app)
    here, refused = ["My Information"], []
    whole = page.all

    def all_():
        els = whole()
        els = [{**el, "value": here[0]} if el.get("value") == "My Experience" and el["h"] == 24 else el for el in els]
        return [*els, *([text("Error: The field Job Title is required and must have a value.", 100, 140 - page.at, 400, 16)] if here[0] == "My Experience" else [])]

    async def now(_frame):
        return all_()

    def pressed(hit):
        here[0] = "My Experience"

    async def refuse(_page, why):
        refused.append(why)

    page.all, page.whole_page, page.pressed, app.refused = all_, now, pressed, refuse
    asyncio.run(app.onwards())
    assert here == ["My Experience"] and not refused and app.pages == 2


@pytest.mark.parametrize("step", STEPS)
def test_which_step_it_is(tmp_path, monkeypatch, step):
    app = script(Experience(), tmp_path, monkeypatch)
    app.page_now = [text(n, 100, 60, 90, 14) for n in STEPS] + [text(step, 500, 100, 90, 24)]
    assert app.step_name() == step
    app.page_now = [text(step, 500, 100, 90, 24), text(step, 500, 100, 90, 24)]  # no row of steps
    assert app.step_name() == ""


@pytest.mark.parametrize(("files", "jobs", "again"), [([OWN], 3, False), ([THEIRS], 3, True), ([], 3, True), ([OWN, "Sam_Rivers_resume.pdf"], 3, True), ([OWN], 0, True)])
def test_a_page_that_was_filled_in_before_is_not_filled_in_anew(tmp_path, monkeypatch, files, jobs, again):
    """25 December: every new start on the same page pressed "Autofill this page", and the resume was swapped once more."""
    page = Experience(jobs=jobs, first=-100, gap=1, own_resume=False)
    page.files, pressed, whole = list(files), [], page.all
    page.all = lambda: [*(el for el in whole() if el.get("value") != "Autofill complete!"), *([] if pressed else [control("AXButton", "Autofill this page", 1060, 300, 200, 30)])]
    app = script(page, tmp_path, monkeypatch)
    app.pages = 0
    was = page.pressed
    page.pressed = lambda hit: pressed.append(hit["title"]) if hit["title"] == "Autofill this page" else was(hit)
    began = page.clock
    asyncio.run(fill(app))
    assert bool(pressed) is again and page.files == [OWN]
    if not again:
        assert not page.tries and page.clock - began < 2
