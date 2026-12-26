"""24 December, 17:09: "Have you applied to this company before?: No" stood in the owner's file, and "No" was given at a
company that they had applied to. That question is about another company each time. The companies here are made up."""


import pytest

from test_apply_dec24 import box, script
from test_apply_question_buttons_dec24 import run, session

from qwenfall import details
from qwenfall.brain import apply

ASKS = [
    "Have you applied to Clearwater House before?",
    "Have you ever submitted an application to Clearwater House?",
    "Have you previously applied to this company?",
    "Have you ever applied for a position with us?",
    "Have you previously applied for a role at Clearwater House?",
    "Have you applied here before?",
]
OTHERS = [
    "Were you ever employed by Clearwater House?", "If you have applied before, when was it?", "When did you last apply to Clearwater House?", "Have you ever applied for a patent?",
    "Do you have friends or relatives employed by Clearwater House?", "How did you hear about Clearwater House?", "May we send text messages that pertain to your job application?",
    "How many years of experience do you have in the position you are applying for?", "Have you completed an application for housing before?",
]  # fmt: skip


def asked(q="Have you applied to Clearwater House before?"):
    return box(q, kind="popup")


def with_file(lines, company="Clearwater House"):
    s = script(company=company)
    s.known = apply.for_every_company(details.read(lines))
    return s


@pytest.mark.parametrize("q", ASKS)
def test_one_no_for_all_companies_is_no_answer(q):
    assert apply.about_applying(q, "Clearwater House")
    assert with_file("Have you applied to this company before?: No\nPrior application to this company: Yes\n").ways(asked(q)) == []


@pytest.mark.parametrize("q", OTHERS)
def test_other_questions_are_not_this_one(q):
    assert not apply.about_applying(q, "Clearwater House")


def test_worked_there_is_still_answered_for_all():
    s = with_file("Previously worked here: No\nHave you applied to this company before?: No\n")
    assert s.ways(asked("Were you ever employed by Clearwater House?")) == ["No"]


@pytest.mark.parametrize("line", ["Have you applied to Clearwater House before? (Clearwater House): Yes", "Have you applied to Clearwater House before?: Yes, last year", "Have you applied here before? (Clearwater House): Yes"])
def test_a_yes_stays_with_its_company(line):
    for q in ASKS:
        assert with_file(line).ways(asked(q)) == ["Yes"]
        assert with_file(line, "Lumen Capital").ways(asked(q.replace("Clearwater House", "Lumen Capital"))) == []
    assert with_file(line.replace("Yes", "No")).ways(asked()) == []  # it was true when it was written


def test_a_yes_says_nothing_about_the_last_six_months():
    s = with_file("Have you applied to Clearwater House before?: Yes")
    q = asked("Have you applied to Clearwater House in the last 6 months?")
    assert s.ways(q) == []
    s.left.applied = "No"
    assert s.ways(q) == ["No"]


def test_what_they_say_counts_for_this_application(monkeypatch, tmp_path):
    q = "Have you applied to Clearwater House before?"
    for answer in ("No", "Yes"):
        s, _, went = session(monkeypatch, tmp_path)
        run(s, went, answers={q: answer})
        s.write_down({q: answer})
        now = with_file((tmp_path / details.FILE).read_text() if (tmp_path / details.FILE).exists() else "")
        now.left = s.apply_left
        assert now.ways(asked()) == [answer]
        now.left = apply.Left(company="Clearwater House")  # the next application there
        assert now.ways(asked()) == (["Yes"] if answer == "Yes" else [])
        now.left = apply.Left(company="Lumen Capital")
        assert now.ways(asked("Have you applied to Lumen Capital before?")) == []


def test_without_the_name_of_the_company_nothing_is_written(monkeypatch, tmp_path):
    s, _, _ = session(monkeypatch, tmp_path)
    s.apply_left = apply.Left()
    s.write_down({"Have you applied to this company before?": "Yes"})
    assert s.apply_left.applied == "Yes" and not (tmp_path / details.FILE).exists()
