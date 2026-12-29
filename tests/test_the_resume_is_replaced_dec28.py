"""28 December, the owner: "resume filler failed to delete and replace old resume with new one", and "failed to recognize
the ending page, and kept saying, file apply with simplify is not there". A command had been written down as the answer to
"Resume". Also from that afternoon: "Bachelor" was called wrong for "Bachelor's Degree", and a model typed the word
"password" into a real sign-in page. The people, files and pages here are made up."""

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from brain_host import as_brain_host
from test_apply_dec24 import script
from test_apply_question_buttons_dec24 import session
from test_apply_two_resumes_dec24 import MINE, OLD, page_of, upload
from test_brain import _live
from test_sheet_dec22 import control, text

from tantis import details
from tantis.brain import apply
from tantis.brain.apply import Ended, agrees, degree_level, pick
from tantis.brain.forbidden import LEFT_TO_YOU, dictated, password_box
from tantis.brain.forms import Field
from tantis.brain.resume_file import answers, asks_to_replace, is_command

# ------------------------------------------------------------------ a command is no answer

COMMANDS = [
    "Apply with simplify.", "Apply with Simplify", "Apply to this application", "apply to this internship with help from Simplify", "Go on.", "go on", "ok continue",
    "Stop.", "cancel", "never mind", "try again", "submit the application", "fill out this form", "do the rest", "log in", "open my downloads folder", "scroll down",
    "replace the resume", "Replace this resume with the resume you should replace.", "can you please apply with simplify",
]  # fmt: skip
ANSWERS = [
    "Yes", "No", "Simplify", "LinkedIn", "I want to apply what I learned in class to a real job at Acme", "Open to relocation", "Next May",
    "May 2029", "Immediately", "$30 an hour", "None", "I used Simplify to apply for jobs", "Kim Doe", "Continuing education", "Stop Motion Animation",
]  # fmt: skip


@pytest.mark.parametrize("said", COMMANDS)
def test_a_command_is_seen_as_one(said):
    assert is_command(said)


@pytest.mark.parametrize("said", ANSWERS)
def test_a_real_answer_stays_one(said):
    assert not is_command(said)


@pytest.mark.parametrize("question", ["Resume", "Cover Letter", "Why us?", "How did you hear about us?"])
def test_a_command_is_written_down_for_no_question(question):
    assert answers({question: "Apply with simplify."}) == {}


@pytest.mark.parametrize("said", ["Apply with simplify.", "Apply to this application", "go on", "stop", "replace the resume"])
def test_said_while_resume_is_open_it_is_not_taken(monkeypatch, tmp_path, said):
    s, _, _ = session(monkeypatch, tmp_path)
    s.form_open, s.form_needs = {"Resume": []}, ["Resume"]
    assert asyncio.run(s.read_replies(SimpleNamespace(form_asks=[]), said)) == {}


def test_a_file_question_takes_only_a_file_that_is_there(monkeypatch, tmp_path):
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    (tmp_path / "Downloads").mkdir()
    (tmp_path / "Downloads" / "Kim_Doe_Film.pdf").write_bytes(b"%PDF")
    whole = str(tmp_path / "Downloads" / "Kim_Doe_Film.pdf")
    assert answers({"Resume": whole}) == {"Resume": whole}
    assert answers({"resume": "Kim_Doe_Film.pdf"}) == {"resume": "~/Downloads/Kim_Doe_Film.pdf"}
    assert answers({"Resume/CV*": "use kim doe film in my downloads"}) == {"Resume/CV*": "~/Downloads/Kim_Doe_Film.pdf"}
    for value in ("yes", "my newest one", "/no/such/file.pdf", "Attach it"):
        assert answers({"Resume": value, "Transcript": value}) == {}
    assert answers({"Link to your resume or portfolio": "kim.example.edu"}) != {}


def test_the_bubbles_answer_for_a_file_is_checked_too(monkeypatch, tmp_path):
    s, sent, went = session(monkeypatch, tmp_path)
    s.form_open = {"Resume": []}
    asyncio.run(s.receive(json.dumps({"type": "input.text.append", "data": {"text": "My answers for this form", "answers": {"Resume": "Apply with simplify"}}})))
    assert sent[-1]["type"] == "error" and went == [] and not (tmp_path / details.FILE).exists()


# ------------------------------------------------------------------ a broken line heals

NAMES = ("Kim_Doe_Film - 1.pdf", "Kim_Doe_Games - 1.pdf", "Kim_Doe_Software - 1.pdf")


def file_of_theirs(tmp_path, plain="Apply with simplify"):
    for name in (*NAMES, "Kim Doe transcript.pdf"):
        (tmp_path / name).write_bytes(b"%PDF")
    (tmp_path / details.FILE).write_text(f"Resume: {plain}\nResume for film: {tmp_path / NAMES[0]}\nResume for games: {tmp_path / NAMES[1]}\n")
    return details.load(str(tmp_path))


def test_a_command_in_the_resume_line_is_passed_over_and_the_usual_one_is_used(tmp_path):
    known = file_of_theirs(tmp_path)
    assert known["resume"] == str(tmp_path / NAMES[2])
    assert details.resume_for("Software Intern", known) == str(tmp_path / NAMES[2])
    assert details.resume_for("Film Intern", known) == str(tmp_path / NAMES[0])


def test_when_two_files_could_be_the_usual_one_none_is_guessed(tmp_path):
    (tmp_path / "Kim_Doe_Writing - 1.pdf").write_bytes(b"%PDF")
    assert "resume" not in file_of_theirs(tmp_path)


def test_a_line_that_names_a_file_stays_also_when_it_is_gone(tmp_path):
    assert file_of_theirs(tmp_path, "~/nowhere/Kim.pdf")["resume"] == "~/nowhere/Kim.pdf"


# ------------------------------------------------------------------ "replace the old resume"

REPLACE = [
    "Replace this resume with the resume you should replace.", "replace the old resume with my new one", "swap the resume", "upload my current resume instead",
    "replace the resume", "Replace my resume.", "replace this resume", "swap out the resume", "swap my resume for the new one", "change the resume",
    "change the resume on this page", "switch the resume to my new one", "switch out the old resume", "exchange the resume", "replace the old CV",
    "replace the old r\u00e9sum\u00e9 with the new one", "please replace the resume", "can you replace the resume for me", "replace the wrong resume with the right one",
    "replace the uploaded resume with my current resume", "replace the existing resume", "replace that with my film resume", "update the resume on this application",
    "update the old resume with my new one", "upload my new resume", "upload my current resume", "upload the right resume instead", "attach my current resume",
    "attach the correct resume here", "put in my new resume", "put my new resume in instead", "use my updated resume instead", "upload my resume instead",
    "upload my resume", "upload my film resume instead", "attach my resume to this application", "use the right one in place of the old one",
    "upload my new resume in place of the old one", "delete the old resume", "remove the wrong resume", "delete the old resume and upload my new one",
    "remove the resume and attach the right one", "delete this resume and put in my current one", "take off the old resume", "take out the wrong resume and add the right one",
    "this is the wrong resume", "that's the wrong resume, replace it", "the resume is wrong", "you uploaded the wrong resume", "wrong resume",
    "that is not my resume", "fix the resume on this page", "no, replace the resume", "ok now swap the resume", "i want you to replace the resume",
    "replace the resume with the one you're supposed to replace it with", "replace this resume with the one it should be", "could you swap the resume, please",
    "go ahead and replace the old resume", "replace the resume now",
]  # fmt: skip
OTHERS = [
    "resume the video", "resume", "resume playback", "replace the word resume in this document", "update my resume", "change my resume so it mentions Python",
    "rewrite the summary of my resume", "open my resume", "send my resume to Kim", "upload my resume to Google Drive", "write a new resume",
    "what makes a good resume", "delete my resume from the desktop", "delete the old resume from my downloads folder", "replace the cover letter",
    "swap the transcript", "replace all of the resume text with this", "switch to the resume tab", "is this the wrong resume?", "how do I replace my resume",
    "rename my resume", "print my resume", "email the new resume to Kim Doe", "don't replace the resume", "do not upload my resume", "remove the resume section from my website",
]  # fmt: skip


@pytest.mark.parametrize("said", REPLACE)
def test_asks_to_replace(said):
    assert asks_to_replace(said)


@pytest.mark.parametrize("said", OTHERS)
def test_and_these_do_not(said):
    assert not asks_to_replace(said)


def test_with_a_form_in_front_it_goes_to_the_application(monkeypatch, tmp_path):
    s, _, _ = session(monkeypatch, tmp_path)
    b = SimpleNamespace(provider=SimpleNamespace(brief=True), cfg=SimpleNamespace(guide=False, max_seconds=1, max_turns=1), form_asks=[], form_skips=False)
    assert s.check_form(b, "Replace this resume with the resume you should replace.", {}) and b.apply_on and b.resume_only and b.apply_left is s.apply_left


def replacing(tmp_path, names, stuck=False, there=True, surveys=99):
    """Application.replace_resume on a Workday page "My Experience" with these files."""
    mine, app = tmp_path / MINE, script()
    if there:
        mine.write_bytes(b"%PDF")
    app.known = {"resume": str(mine)}
    app.b.task, app.b._stopping = "Replace this resume with the resume you should replace.", lambda: False
    app.b._seen = lambda frame: (0, frame.height)
    here, pressed = list(names), []

    def page():
        return page_of(upload(here))

    async def click(el, name="", *_more):
        pressed.append(el.get("title") or name)
        if not stuck:
            here.pop(round((el["y"] - 307) / 92))

    async def until(good, *_):
        now = page()
        return good(now), now

    async def attach(_put, path):
        pressed.append("attach")
        here.append(path.name)
        return True

    async def read():
        return page()

    left = [surveys]

    async def survey():
        left[0] -= 1
        return (page(), 0) if left[0] >= 0 else None

    async def none(*_):
        return True

    app.click, app.until, app.attach, app.read, app.survey = click, until, attach, read, survey
    app.top, app.bring, app.tells, app.note_job = none, none, none, lambda _: None
    with pytest.raises(Ended) as end:
        asyncio.run(app.replace_resume())
    return here, pressed, str(end.value.said)


def test_the_old_one_is_taken_away_and_theirs_is_attached(tmp_path):
    here, pressed, said = replacing(tmp_path, [OLD])
    assert here == [MINE] and pressed == [f"Delete {OLD}", "attach"] and "replaced" in said


@pytest.mark.parametrize("surveys", [0, 1, 2])
def test_a_page_that_cannot_be_read_at_once_any_more_is_done_screen_by_screen(tmp_path, surveys):
    here, pressed, said = replacing(tmp_path, [OLD], surveys=surveys)
    assert here == [MINE] and pressed == [f"Delete {OLD}", "attach"] and "replaced" in said


def test_after_the_old_one_was_deleted_by_hand_theirs_is_attached(tmp_path):
    here, pressed, _ = replacing(tmp_path, [])
    assert here == [MINE] and pressed == ["attach"]


def test_the_right_one_is_left_alone(tmp_path):
    here, pressed, said = replacing(tmp_path, [MINE])
    assert here == [MINE] and pressed == [] and "already" in said


def test_a_transcript_and_a_cover_letter_stay(tmp_path):
    names = ["Kim_Doe_cover_letter.pdf", "Kim_Doe_transcript.pdf"]
    here, pressed, _ = replacing(tmp_path, names)
    assert here == [*names, MINE] and pressed == ["attach"]


def test_what_cannot_be_taken_away_is_told(tmp_path):
    here, pressed, said = replacing(tmp_path, [OLD, MINE], stuck=True)
    assert here == [OLD, MINE] and "attach" not in pressed and "could not replace" in said


def test_a_resume_that_is_not_on_this_mac_is_asked_about(tmp_path):
    here, pressed, said = replacing(tmp_path, [OLD], there=False)
    assert here == [OLD] and pressed == [] and "is not there" in said


def test_a_bin_without_a_name_in_the_middle_of_the_row():
    name, size = text(OLD, 398, 300, 180, 13), text("81.2 KB", 398, 320, 50, 13)
    bin_ = control("AXButton", "", 885, 311, 34, 35)
    assert apply.takes_away(name, [name], [name, size, bin_]) is bin_


# ------------------------------------------------------------------ the last page


def last_page(extra=(), button="Submit"):
    top = [text("current step 6 of 6", 380, 100), text("Review", 380, 120), text("My Experience", 380, 200), text("Resume/CV", 380, 240), text(OLD, 398, 270, 180, 13)]
    return page_of([*top, *extra, control("AXButton", button, 600, 700, 120, 30)])


def at_the_end(page):
    app = script()

    async def read():
        app.page_now = page.controls
        return page

    async def survey():
        return await read(), 0

    app.read, app.survey = read, survey
    app.page_now = page.controls
    return asyncio.run(app.at_the_last_step())


@pytest.mark.parametrize("button", ["Submit", "Submit Application"])
def test_the_review_page_is_the_end(button):
    assert at_the_end(last_page(button=button))


def test_a_page_with_a_place_for_the_resume_is_not():
    assert not at_the_end(last_page([control("AXButton", "Select files", 600, 320, 90, 20)]))


def test_a_page_that_goes_on_is_not():
    assert not at_the_end(last_page(button="Save and Continue"))


def test_on_the_last_page_nothing_is_asked_about_the_resume():
    app, went = script(), []

    async def yes():
        return True

    async def onwards():
        went.append(dict(app.open))

    app.at_the_last_step, app.onwards, app.note_job, app.stage = yes, onwards, lambda _: None, "x"
    app.open = {"Resume": ("the file x is not there", [], True)}
    asyncio.run(app.form(page_of([])))
    assert went == [{}]


# ------------------------------------------------------------------ a degree of the same level


@pytest.mark.parametrize("shown", ["Bachelor", "Bachelors", "BS", "B.S.", "Bachelor\u2019s Degree", "Bachelor of Science (B.S.)"])
def test_the_same_level_is_right(shown):
    f = Field("Degree", "popup", control("AXButton", "Degree", 100, 300, 300, 30), shown, options=[])
    assert agrees(f, ["Bachelor's Degree"])


@pytest.mark.parametrize("shown", ["Master", "Associate", "High School", "Doctorate"])
def test_another_level_is_not(shown):
    f = Field("Degree", "popup", control("AXButton", "Degree", 100, 300, 300, 30), shown, options=[])
    assert not agrees(f, ["Bachelor's Degree"])


@pytest.mark.parametrize(("want", "names", "right"), [
    ("Bachelor's Degree", ["Associate", "Bachelor", "Master"], 1), ("Bachelor's Degree", ["Associates", "BS", "MS"], 1), ("Master's Degree", ["Bachelor", "Master"], 1),
])  # fmt: skip
def test_the_line_of_that_level_is_picked(want, names, right):
    f = Field("Degree", "popup", control("AXButton", "Degree", 100, 300, 300, 30), "", options=[])
    assert pick(f, [want], names) == right


def test_science_is_not_arts():
    assert degree_level("BA") == ("bachelor", "arts") and not apply.same_level("BS", "BA") and apply.same_level("Bachelors", "BA")


# ------------------------------------------------------------------ passwords

LOGIN = [text("Email Address*", 383, 540, 100, 14), control("AXTextField", "Email Address", 383, 560, 500, 40), text("Password*", 383, 610, 70, 14)]


@pytest.mark.parametrize(("focus", "point", "name", "yes"), [
    ({"role": "AXSecureTextField"}, None, "", True),
    (None, (461, 636), "", True),
    (None, (461, 580), "", False),
    (None, (461, 580), "Password field", True),
    ({"role": "AXTextField", "title": "Email Address"}, (461, 636), "", False),
    ({"role": "AXTextField", "title": "Password"}, None, "", True),
])  # fmt: skip
def test_what_is_a_password_box(focus, point, name, yes):
    assert password_box(focus, point, name, LOGIN) is yes


def test_only_the_users_own_words_are_dictated():
    assert dictated("type hunter2 here", "hunter2")
    assert not dictated("Go on.", "password") and not dictated("enter my password", "password")


def test_the_model_types_no_password_and_presses_no_sign_in(monkeypatch):
    as_brain_host(monkeypatch, "macos")
    brain, provider, _, _ = _live(
        ['click 461 636 "Password field"\ntype "password"\nclick 696 678 "Sign In"\n', 'done "ok"\n'], early_done_threshold=None, verify_done=False, platform="macos"
    )
    result = asyncio.run(brain.run("Go on."))
    assert [c.verb for c in brain._ran if c.verb in ("type", "click")] == ["click"]
    assert LEFT_TO_YOU in (brain.answer or "") + (result.summary or "") + json.dumps([str(c) for c in brain.confirmed])
