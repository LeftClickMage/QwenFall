"""25 December, 18:42 to 18:59, the first jobs that went into the real form: three companies stayed empty, the end of a job
stayed empty without a word, and "Try again, go on" went to a model, which typed into the form. Made-up names."""

import asyncio
from types import SimpleNamespace

import pytest

from test_apply_dec24 import no_waiting  # noqa: F401
from test_apply_over_the_job_dec25 import resume  # noqa: F401
from test_apply_question_buttons_dec24 import session
from test_apply_work_history_dec25 import Site
from test_sheet_dec22 import H, W, control, text

from qwenfall import details
from qwenfall.brain import forms
from qwenfall.brain.loop import Brain
from qwenfall.commands import parse_line


@pytest.mark.parametrize(("script", "says"), [(object(), ""), (None, "company name")])
def test_only_what_a_model_types_can_be_made_up(script, says):
    """The company stands in my-jobs.txt, which the rule does not know."""
    box = control("AXTextField", "Company Name", 571, 503, 496, 40)
    click, types = parse_line("click 785 520"), parse_line('type "Harbor Film Club"')
    assert details.not_theirs("Company Name", "Harbor Film Club", "go on", {"school": "Lakewood University"})
    b = SimpleNamespace(_form=None, _script=script, form_details={"school": "Lakewood University"}, provider=SimpleNamespace(brief=True), _ran=[click], task="Go on.", hints=[],
                        ring=SimpleNamespace(newest=lambda: SimpleNamespace(width=W, height=H)))  # fmt: skip
    assert Brain._made_up(b, types, [text("Company Name", 583, 515, 90, 14), box]) == says


@pytest.mark.parametrize("wide", [(521, 114), (571, 37)])
def test_the_name_of_a_switch_is_not_the_name_of_the_date(wide):
    x, w = wide
    page = [text("End Date", 573, 369, 72, 14), control("AXCheckBox", "Current", x, 389, w, 38, value="0"), text("Current", 611, 400, 54, 14)]
    page += [el for part, at, w in (("Year", 573, 219), ("Month", 800, 265)) for el in (text(part, at + 12, 448, 60, 14), control("AXPopUpButton", "", at, 436, w, 40))]
    assert [f.whole for f in forms.read_fields(page, W, H) if f.kind == "popup"] == ["End Date", "End Date"]


def test_an_end_that_is_not_found_is_told(resume):  # noqa: F811
    class NoEnd(Site):
        def box(self, key, *a, **kw):
            return [] if key.startswith("End Date") else super().box(key, *a, **kw)

    page = NoEnd(resume)
    said = asyncio.run(page.go())
    assert "Usher at The Lyric" in said and "could not fill in: End Date" in said and len(page.saved) == 1


@pytest.mark.parametrize("misses", [1, 9])
def test_done_is_pressed_again_when_it_moved_away(resume, misses):  # noqa: F811
    class Moves(Site):
        missed = 0

        def pressed(self, hit):
            if (hit.get("title") or "") == "DONE" and self.missed < misses:
                self.missed += 1
                return None
            return super().pressed(hit)

    page = Moves(resume)
    said = asyncio.run(page.go())
    assert len(page.saved) == (3 if misses == 1 else 0) and (page.missed == 1 if misses == 1 else page.missed == 2 and "is not in the list" in said)



def asked(monkeypatch, tmp_path, said, front="Summer Intern in Lakewood", left=False, later=0.0):
    s, _, _ = session(monkeypatch, tmp_path)
    at = SimpleNamespace(id=7, title="Summer Intern in Lakewood")
    now = s.clock.now()
    s.apply_window, s.apply_t, s.form_left = at, now, now if left else None
    s.clock = SimpleNamespace(now=lambda: now + later)
    s.windows_open = lambda: [SimpleNamespace(id=7, title=front)]
    b = SimpleNamespace(provider=SimpleNamespace(brief=True), cfg=SimpleNamespace(guide=False, max_seconds=1, max_turns=1), form_asks=[], form_skips=False)
    got = s.check_form(b, said, {})
    return got and b.apply_on and b.form_goes_on and b.apply_left is s.apply_left


@pytest.mark.parametrize("said", ["Go on.", "go on", "Try again, go on.", "Try again.", "ok try it again", "please try again and continue", "do the rest"])
@pytest.mark.parametrize("left", [True, False])
def test_go_on_reaches_the_application_also_after_something_else(monkeypatch, tmp_path, said, left):
    assert asked(monkeypatch, tmp_path, said, left=left)


@pytest.mark.parametrize("known", [dict(said="Go on.", front="Inbox"), dict(said="Go on.", later=4000.0), dict(said="Open Excel."), dict(said="Try again to open Excel."), dict(said="What is on my calendar today?")])
def test_and_nothing_else_does(monkeypatch, tmp_path, known):
    assert not asked(monkeypatch, tmp_path, **known)
