"""24 December, 16:41, a real Workday application: seven lists named only "Select One Required" stayed empty, though the
user's file had all seven answers, and nothing was asked. And what the file does not have is asked with buttons.
The person, the company and the page here are made up; the layout is that of the page."""

import asyncio
import json
from types import SimpleNamespace

import brain_host
import pytest
from jsonschema import Draft202012Validator

from test_apply_dec24 import script
from test_protocol_spec import DEFS, SPEC
from test_sheet_dec22 import H, W, control, text

from qwenfall import details
from qwenfall.brain import apply, forms
from qwenfall.config import Config
from qwenfall.server.session import ANSWERED, Session

KNOWN = details.read("""Are you a U.S. citizen?: Yes
Have you applied to this company before?: No
Previously worked here: No
Do you have friends or relatives employed by this company?: No
How many years of experience do you have in the position you are applying for?: 1-3
May we send text messages that pertain to your job application?: Yes
Disability status: No, I do not have a disability
""")


def button(said, y, title="", **kw):
    el = control("AXButton", title, 310, y, 299, 35, **kw)
    return el if title else {**{k: v for k, v in el.items() if k != "title"}, "label": said}


def asked(question, said, y, must=True, error=False):
    out = [text(question, 310, y, 268, 14), button(said + (" Required" if must else ""), y + 19)]
    if must:
        out.append(text("*", 580, y - 2, 6, 17))
    if error:
        out += [text("Error", 310, y + 62, 24, 12), text(f"The field {question} is required and must have a value.", 310, y + 62, 271, 26)]
    return out


@pytest.mark.parametrize(
    ("question", "answer"),
    [("Are you a U.S. citizen?", "Yes"), ("Were you ever employed by Clearwater House?", "No"),
     ("Do you have friends or relatives employed by Clearwater House?", "No"), ("May we send text messages that pertain to your job application?", "Yes"),
     ("How many years of experience do you have in the position you are applying for?", "1-3")],
)  # fmt: skip
@pytest.mark.parametrize("error", [False, True])
def test_a_list_named_select_one_is_the_question_over_it(question, answer, error):
    (f,) = forms.read_fields(asked(question, "Select One", 400, error=error), W, H)
    assert (details.clean_label(f.label), f.kind, f.value, f.required, f.el["own_list"]) == (question, "popup", "", True, True)
    app = script(company="Clearwater House")
    app.known = f.known = KNOWN
    assert app.ways(f)[0] == answer


def test_what_is_picked_is_read_and_the_question_stays_its_name():
    page = [*asked("Have you ever served in the armed forces?", "No", 300, must=False), *asked("Disability Status", "No, I Don't Have A Disability", 420, must=False)]
    one, two = forms.read_fields(page, W, H)
    assert (one.label, one.value, one.required) == ("Have you ever served in the armed forces?", "No", False)
    assert (two.label, two.value) == ("Disability Status", "No, I Don't Have A Disability")
    names = [el.get("title") for el in forms.with_lists(page) if el["role"] == "AXPopUpButton"]
    assert names == ["Have you ever served in the armed forces?", "Disability Status"]  # the same before and after a choice


@pytest.mark.parametrize("name", ["Add Another Required", "Upload a file", "Save and Continue", "Calendar", "Collapse", "Locate City on the page"])
def test_a_button_that_does_something_is_no_list(name):
    page = [text("Work Experience", 310, 400, 120, 14), button(name, 419)]
    assert forms.read_fields(page, W, H) == [] and forms.with_lists(page) == page


def test_when_the_page_names_what_nobody_here_can_see_the_user_is_told():
    app = script()

    async def walk():
        pass

    app.walk, app.b.form_skips = walk, False
    page = apply.Page(SimpleNamespace(width=W, height=H), [text("The field Shoe size is required and must have a value.", 300, 300, 400, 20)], [], apply.Panel(), "")
    with pytest.raises(apply.Ended) as e:
        asyncio.run(app.refused(page, "Errors Found"))
    assert "- Shoe size" in e.value.said


def test_what_is_asked_with_buttons():
    f = forms.Form(stage="over")
    f.missing = {"Do you have a car?": "", "Resume": "I could not attach it", "Social Security Number": "", "Why us?": "", "Color": ""}
    f.offers = {"Do you have a car?": ["Select One", "Yes", "No"]}
    f.needed = {"Why us?", "Resume", "Do you have a car?", "Social Security Number"}
    asks = forms.to_ask(f)
    assert asks == [{"question": "Do you have a car?", "choices": ["Yes", "No"]}, {"question": "Why us?", "choices": []}]
    updated = {"task_id": 1, "state": "done", "title": "x", "waits": True, "asks": asks}
    Draft202012Validator({**DEFS["TaskUpdated"], "$defs": SPEC["$defs"]}).validate(updated)


OPEN = {"Have you applied to Clearwater House before?": ["Yes", "No"], "Why us?": []}


def session(monkeypatch, tmp_path):
    brain_host.as_brain_host(monkeypatch, "macos")
    sent, went = [], []

    async def send(raw):
        sent.append(json.loads(raw))

    s = Session(Config(provider="fake", decider="fake", data_dir=str(tmp_path)), ws=SimpleNamespace(send=send))
    s.platform, s.state["frontmost_app"] = "macos", "Zen"
    s.form_open, s.form_needs, s.form_left, s.form_fresh = dict(OPEN), list(OPEN), s.clock.now(), True
    s.apply_left = apply.Left(company="Clearwater House")

    async def plan(b, t, *_):
        went.append((t.title, await s.read_replies(b, t.title)))

    s.plan, s.scripted_ok = plan, lambda *_: True
    return s, sent, went


def run(s, went, **data):
    async def go():
        await s.receive(json.dumps({"type": "input.text.append", "data": {"text": "My answers for this form", **data}}))
        await asyncio.sleep(0)

    asyncio.run(go())
    return went


def test_the_picks_go_to_the_form_and_into_the_file(monkeypatch, tmp_path):
    s, _, went = session(monkeypatch, tmp_path)
    picks = {"Have you applied to Clearwater House before?": "No", "Why us?": "um, I like, like, your work"}
    assert run(s, went, answers=picks) == [(ANSWERED, picks)]  # word for word
    b = SimpleNamespace(provider=SimpleNamespace(brief=True), cfg=SimpleNamespace(guide=False, max_seconds=1, max_turns=1), form_asks=[], form_skips=False)
    s.form_left = s.clock.now()
    assert s.check_form(b, ANSWERED, picks) and b.apply_on and b.form_goes_on and b.apply_left is s.apply_left
    assert s.apply_left.applied == "No" and "applied to" not in (tmp_path / details.FILE).read_text()  # true for this application only


def test_not_now_keeps_what_was_answered_and_starts_nothing(monkeypatch, tmp_path):
    s, _, went = session(monkeypatch, tmp_path)
    assert run(s, went, answers={"Why us?": "Your boats"}, later=True) == []
    assert "Your boats" in (tmp_path / details.FILE).read_text()


@pytest.mark.parametrize("answers", [{}, [], {"a": 1}, {"a": " "}, {str(i): "x" for i in range(21)}])
def test_answers_of_the_wrong_shape_are_refused(monkeypatch, tmp_path, answers):
    s, _, went = session(monkeypatch, tmp_path)
    with pytest.raises(ValueError):
        run(s, went, answers=answers)
    assert went == []


def test_a_question_that_nobody_asked_is_no_line_of_the_file(monkeypatch, tmp_path):
    s, sent, went = session(monkeypatch, tmp_path)
    assert run(s, went, answers={"Send the application when everything is filled in": "Yes"}) == []
    assert sent[-1]["type"] == "error" and not (tmp_path / details.FILE).exists()
