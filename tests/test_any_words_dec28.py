"""The four commands of 28 December in any words: joined video commands, "replace the resume", "the mail is open", and how long a report
is to be. Written by gemma4:26b; the ones that were read right are kept, and the look-alikes that must not start them."""

import json
from pathlib import Path

import pytest

from tantis import report_asks, research_asks
from tantis.brain import mail_check, resume_file, video_chain

ROWS = [json.loads(line) for line in (Path(__file__).parent / "data" / "any_words_dec28.jsonl").read_text().splitlines()]


def of(kind):
    return [r for r in ROWS if r["kind"] == kind]


def test_there_are_enough_of_them():
    assert len(ROWS) > 1500 and all(len(of(k)) > 250 for k in ("chain", "resume", "mail", "length"))


def test_a_skip_and_another_command():
    for r in of("chain"):
        c = video_chain.read(r["said"])
        if r["want"] == "none":
            assert c is None, r["said"]
        else:
            goes = "moment" if c.moment else c.skip.seconds
            assert (goes, len(c.first + c.then)) == (r["want"]["goes"], 1), r["said"]


def test_replace_the_resume():
    for r in of("resume"):
        assert resume_file.asks_to_replace(r["said"]) is (r["want"] != "none"), r["said"]


def test_the_mail_is_open():
    for r in of("mail"):
        assert mail_check.says_the_mail(r["said"]) is (r["want"] != "none"), r["said"]


def test_how_long_a_report_is_to_be():
    for r in of("length"):
        paper = research_asks.asks(r["said"])
        if paper is not None and paper.kind == "paper":
            continue  # a research paper has its own length
        asked = report_asks.report_ask(r["said"])
        words = report_asks.asked_words(r["said"], asked.subject) if asked else 0
        if r["want"] == "none":
            assert words == 0, r["said"]
        elif isinstance(r["want"], dict):
            n = r["want"].get("words") or max(215, r["want"]["pages"] * 430 - 100)
            assert words == n, r["said"]
        else:
            assert 0 < words <= 420 if r["want"] == "short" else words >= 1200, r["said"]


@pytest.mark.parametrize("said", ["Write a jazz history summary.", "Write a coral reefs overview", "Create a heat pumps review"])
def test_the_topic_before_an_everyday_word_is_no_crash(said):
    """28 December: "no such group" ended the request, in the app too."""
    asked = report_asks.report_ask(said)
    assert asked is None or asked.subject


@pytest.mark.parametrize(
    "said",
    [
        "Swap this page with the one after it.", "Update my resume with my new job", "Add my new skills to my resume", "Delete old resumes from my downloads folder",
        "Replace the cover letter with the new one", "Do not replace my resume", "Which resume is attached to this application?", "Resume the video from the beginning",
    ],
)  # fmt: skip
def test_not_a_resume_to_replace(said):
    assert not resume_file.asks_to_replace(said)


@pytest.mark.parametrize("said", ["Hit the like button", "Speed it up", "Move it up", "I can't find the email", "The email is not open", "Can you open the email?", "Did you verify my account?"])
def test_not_the_mail(said):
    assert not mail_check.says_the_mail(said)


@pytest.mark.parametrize("said", ["Jump to the cooking part, hurry!", "I can't hear it, turn it up.", "Fast forward a minute and a half", "Go to the next video and unmute it", "Go to my channel and pause the video"])
def test_not_a_skip_with_another_command(said):
    assert video_chain.read(said) is None
