"""26 December, the owner: "when something is on autopilot, have the top right bubble say what it is working on. so like, opening
youtube, writing the abstract, applying to the application". The parts of the long jobs, in order (brain/stages.py)."""

import asyncio
import math
from types import SimpleNamespace

import pytest

import test_apply_dec24 as applying
import test_research_paper_dec26 as papers
import test_several_websites_dec25 as websites
from test_apply_dec24 import no_waiting  # noqa: F401
from test_back_to_the_video_dec23 import Down
from test_brain import make
from test_dec20_evening import Page
from test_research_paper_dec26 import mac, quick  # noqa: F401
from test_sheet_dec22 import HOMEWORK, Homework, homework, solved  # noqa: F401
from test_video_asks import Model

from tantis.brain import exam as ex
from tantis.brain import research_paper as rp
from tantis.brain import steps
from tantis.brain.stages import Stages, say_stage


def listening(page) -> list[str]:
    """What the bubble would show: the session leaves out words that stand there already."""
    told = []

    async def doing(words):
        if words not in told[-1:]:
            told.append(words)

    page.doing = doing
    return told


def in_order(told, *words):
    left = iter(told)
    assert all(any(said == want for said in left) for want in words), told


def say(brain, *words):
    async def all_of_it():
        for w in words:
            await brain._does(w)

    asyncio.run(all_of_it())


def test_only_new_words_go_out():
    brain, sent = Stages(), []

    async def doing(words):
        sent.append(words)

    brain.doing = doing
    say(brain, "Writing the abstract.", "Writing the abstract", "", "Checking   the facts")
    assert sent == ["Writing the abstract", "Checking the facts"] and brain.stage_doing == "Checking the facts"
    say(brain, "Filling in " + "a very long heading " * 9)
    assert len(sent[-1]) <= 48 and sent[-1].endswith("\u2026")


def test_no_job_fails_for_it():
    brain = Stages()
    say(brain, "Reading the page")  # nobody listens
    assert brain.stage_doing == "Reading the page"

    async def broken(_words):
        raise ConnectionError

    brain.doing = broken
    say(brain, "Writing the note")
    assert brain.stage_doing == "Writing the note"
    asyncio.run(say_stage(SimpleNamespace(), "Writing the note"))  # a stand-in that knows nothing of it


def test_a_guide_says_nothing():
    brain = Stages()
    brain.cfg, told = SimpleNamespace(guide=True), listening(brain)
    say(brain, "Reading the page")
    assert told == [] and brain.stage_doing == ""


def test_each_turn_begins_without_words():
    """Else the commands of the model would never name themselves after a job that gave up."""
    brain, *_ = make('done "ok"\n', verify_done=False)
    told, at_first = listening(brain), []

    async def gives_up(_frame):
        at_first.append(brain.stage_doing)
        await brain._does("Skipping in the video")
        return ""

    real = brain._read_answer

    async def after(frame):
        at_first.append(brain.stage_doing)
        await real(frame)

    brain.stage_doing, brain._skip_checked, brain._read_answer = "Left over", gives_up, after
    assert asyncio.run(brain.run("check the page")).status == "done"
    assert at_first == ["", ""] and told == ["Skipping in the video"]


# ------------------------------------------------------------------ the jobs
def test_an_application():
    p = applying.Job()
    told = listening(p)
    assert "is sent" in asyncio.run(p.go())
    in_order(told, "Letting Simplify fill it in", "Filling in the application", "Sending the application")
    assert told[0] == "Applying for Data Intern", told
    assert not any(value in words for words in told for value in applying.SAM.values() if len(value) > 3)


def test_the_company_is_named():
    app = applying.apply.Application(SimpleNamespace(form_details={}), None)
    asyncio.run(app.tells("Uploading the resume"))  # this brain knows nothing of it
    assert app.stage == "Uploading the resume" and app.applying() == "Opening the application"
    app.left.company = "Northwind"
    assert app.applying() == "Applying to Northwind"


def test_a_homework(solved):  # noqa: F811
    p = solved(Homework("Do this whole homework and check every answer", homework, lambda it, wrong: [next(a for q, a in HOMEWORK.values() if q in it.text)]))
    told = listening(p)
    asyncio.run(p.work())
    in_order(told, "Working out question 1", "Filling in the answer", "Submitting the answer", "Going to the next question", "Working out question 2", "Working out question 3")
    assert not any("9/2" in words for words in told)


@pytest.mark.parametrize(
    ("count", "done", "stage", "number", "words"),
    [(10, 2, "read", 3, "Reading question 3 of 10"), (10, 2, "read", None, "Reading question 3 of 10"), (10, 0, "read", 7, "Reading question 7"), (1, 0, "read", None, "Reading the question"),
     (math.inf, 4, "read", 5, "Reading question 5"), (3, 3, "next", 3, ""), (3, 1, "next", 1, "Going to the next question"), (3, 1, "wait", 2, "Waiting for Gemini")],
)  # fmt: skip
def test_the_words_of_an_exam(count, done, stage, number, words):
    e = ex.Exam(count, True, stage=stage, number=number, via="Gemini", done=[(i, "A", "", "", "") for i in range(done)])
    assert steps.Steps._exam_doing(e) == words


def test_a_question_goes_to_the_solver(monkeypatch):
    page = Page("Solve this question")
    told = listening(page)

    async def solves(*_a, **_k):
        return "B", "4", "because"

    monkeypatch.setattr(ex, "solve_choice", solves)
    e = ex.Exam(10, True, number=3, done=[(1, "A", "", "", ""), (2, "A", "", "", "")])
    asyncio.run(page._exam_read(e, page.frame))
    assert told == ["Working out question 3"]


@pytest.mark.parametrize(
    ("task", "said", "last"),
    [("Summarize this video", "About words.", "Writing the summary"), ("skip to where he talks about the battery", "0:05", "Looking for that part of the video"), ("What does he say about the battery?", "It is good.", "Working out the answer")],
)
def test_a_video(task, said, last):
    page = Down(task, Model(said))
    told = listening(page)
    asyncio.run(page.go())
    in_order(told, "Asking about the video", "Looking for the transcript", "Reading the transcript", last)


def test_research_on_several_websites(monkeypatch):
    async def copied(_provider, prompt, _frame, *_a, **_k):
        return "1, 2, 3, 4" if "only their numbers" in prompt else next((said for title, said in websites.COPIED.items() if title in prompt.split("---")[0]), "none")

    monkeypatch.setattr(steps, "blank_page", lambda *_: False)
    monkeypatch.setattr(steps.sources, "LOAD_S", 1.2)
    monkeypatch.setattr(steps.sources, "_ask", copied)
    page = websites.Browser(websites.SAID)
    told = listening(page)
    asyncio.run(page.go())
    in_order(told, "Looking through the results", "Reading fotoschool.example", "Reading cameranotes.example", "Writing the note")


def test_a_paper(quick):  # noqa: F811
    screen = papers.Screen([f"s{i}.example" for i in range(20)])
    told = listening(screen)
    screen.go()
    assert told[0].startswith("Searching Google for ") and told[1] == "Looking through the results"
    assert not any(words.startswith("Reading ") and " of 8" in words for words in told)  # a label says that already


def test_a_paper_is_put_into_its_app(mac):  # noqa: F811
    said = []
    asyncio.run(rp.finish(rp.PaperWork(papers.SUBJECT, "Notes", read=papers.pages()), papers.Model(), papers.TODAY, lambda: False, said.append))
    assert said[0] == "Planning the paper" and said[-3:] == ["Writing the abstract", "Reading it through once more", "Putting the paper into a new note"]
    assert "Writing the introduction, 6 of 8" in said and "Writing the conclusion, 8 of 8" in said


def test_a_long_heading_is_left_out():
    assert rp._section_words("Lens Design", 3, 8) == "Writing \u201cLens Design\u201d, 3 of 8"
    assert rp._section_words("What the Lamp Costs in Daily Use at Home", 3, 8) == "Writing section 3 of 8"
