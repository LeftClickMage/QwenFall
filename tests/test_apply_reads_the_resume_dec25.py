"""25 December, an Ashby form: "Autofill from resume" with a button of its own stands over the form, and the place of the
resume further down. The file was put into the first four times, as its name shows up only in the second. Everything here
is made up."""

import asyncio
from types import SimpleNamespace

import pytest

from test_apply_waits_for_simplify_dec24 import THEIRS, Experience, fill, script
from test_sheet_dec22 import H, W, control, text

from qwenfall.brain import apply

MINE = "Sam_Rivers_Engineering.pdf"


def reader(y=240, words=("Upload your resume here to autofill key", "application", "fields.")):
    """The browser tells its sentence in pieces, and the first of them reads like a heading."""
    return [text("Autofill from resume", 500, y, 142, 17), *(text(t, 470 + 280 * i, y + 24, 270 if i == 0 else 75, 17) for i, t in enumerate(words)), control("AXButton", "Upload file", 916, y + 4, 96, 32)]


def place(y=760, files=(), button="Upload file"):
    out = [text("Resume", 458, y, 55, 17), text("*", 513, y, 7, 17)]
    for i, f in enumerate(files):
        out += [text(f, 521, y + 76 + 60 * i, 311, 17), control("AXButton", "Delete file", 960, y + 63 + 60 * i, 43, 45)]
    return [*out, control("AXButton", button, 620, y + 129 + 60 * len(files), 89, 45), text("or drag and drop here", 730, y + 142 + 60 * len(files), 148, 17)]


def page_of(items):
    return apply.Page(SimpleNamespace(width=W, height=H), items, [], apply.Panel(), "https://example.com/apply")


def app_for(items, resume=MINE):
    app = apply.Application(SimpleNamespace(form_details={}, _log=lambda *_, **__: None))
    app.page_now, app.left.resume, app.left.simplify = items, resume, False
    return app


@pytest.mark.parametrize("files", [(), (MINE,), (THEIRS,)])
def test_the_place_is_the_one_of_the_form(files):
    items = [*reader(), *place(files=files)]
    head, there, puts = app_for(items).place_of_resume(page_of(items))
    assert head["value"] == "Resume" and [t["value"] for t in there] == list(files) and all(p["y"] > 700 for p in puts)


def test_on_the_screen_with_the_box_alone_nothing_is_put_in_there():
    top = reader()
    app = app_for([*top, *place(y=1800)])
    assert app.place_of_resume(page_of(top)) is None


def test_a_page_whose_only_place_reads_it_gets_it_there():
    items = reader()
    head, _, puts = app_for(items).place_of_resume(page_of(items))
    assert head["value"].startswith("Upload your resume") and puts[0]["title"] == "Upload file"


@pytest.mark.parametrize("head", ["Resume", "Resume/CV", "Upload your resume", "CV"])
def test_other_forms_are_read_as_before(head):
    items = [{**el, "value": head} if el.get("value") == "Resume" else el for el in place(y=300)]
    assert app_for(items).place_of_resume(page_of(items))[0]["value"] == head


def test_what_was_attached_and_shows_elsewhere_is_not_attached_again():
    items = [*place(y=100), text(MINE, 500, 900, 200, 16)]
    app = app_for(items)
    assert app.resume_waits(page_of(items)) is not None  # it may be the file of another question
    app.attached = True
    assert app.resume_waits(page_of(items)) is None and "resume" in app.seen


class Ashby(Experience):
    """Whatever is put into the box at the top shows in the place below."""

    tall = 2400

    def all(self):
        if not hasattr(self, "jobs"):
            return super().all()
        out = [*reader(y=120), *place(y=1500, files=self.files), control("AXButton", "Submit Application", 444, 2200, 610, 46)]
        out = [{**el, "y": el["y"] - self.at} for el in out]
        tabs = [control("AXButton", t, 1060 + 110 * i, 200, 100, 30) for i, t in enumerate(("Autofill", "Resume Score", "Profile"))]
        return [*out, *tabs, text("Autofill complete!", 1060, 300, 200, 20)]

    def pressed(self, hit):
        if hit["title"] == "Delete file":
            self.files.clear()


@pytest.mark.parametrize("files", [[], [THEIRS]])
def test_it_is_attached_once_and_in_its_place(tmp_path, monkeypatch, files):
    page = Ashby(jobs=0, first=0, own_resume=False)
    page.files = list(files)
    app = script(page, tmp_path, monkeypatch)
    right, at = app.attach, []

    async def attach(put, path):
        at.append(put["y"] + page.at)
        return await right(put, path)

    app.attach = attach
    asyncio.run(fill(app))
    assert page.files == [MINE] and len(at) == 1 and at[0] > 1500
