"""Nothing is sent, handed in or paid for unless the user's words ask for it. 22 December 2026, a made-up job page: after
"I can start June 1" the 4B pressed "Submit Application"; confirmations were off."""

import pytest

from qwenfall.brain.pages import ends_it, sends_unasked


def page(*texts, boxes=0):
    return [{"role": "AXStaticText", "value": t} for t in texts] + [{"role": "AXTextField", "label": f"Box {i}"} for i in range(boxes)]


JOB = page("Acme Careers", "Upload your resume", "Step 3 of 4", "Will you need sponsorship?", boxes=4)
OTHER = page("Weather", "Tell us what you think", boxes=2)


@pytest.mark.parametrize(
    ("said", "button", "controls"),
    [
        ("I can start June 1", "Submit Application", []),
        ("I can start June 1", "Submit", JOB),
        ("fill out this application but don't submit it", "Submit Application", JOB),
        ("apply to this internship for me", "Submit application", JOB),
        ("apply to this internship for me", "Apply", JOB),
        ("stop before you submit", "Send application", JOB),
        ("do everything without submitting", "Agree and Submit", JOB),
        ("answer these questions", "Submit Quiz", OTHER),
        ("answer these questions", "Finish attempt", OTHER),
        ("how much is this", "Buy Now", OTHER),
        ("add it to my cart", "Place your order", OTHER),
        ("go on", "Finish", JOB),
    ],
)
def test_not_asked(said, button, controls):
    assert ends_it(button)
    assert sends_unasked(said, button, controls)


@pytest.mark.parametrize(
    ("said", "button", "controls"),
    [
        ("submit it", "Submit Application", JOB),
        ("ok now send the application", "Submit Application", JOB),
        ("click submit", "Submit", JOB),
        ("do the quiz and turn it in", "Submit Quiz", OTHER),
        ("finish the quiz", "Finish quiz", OTHER),
        ("buy this for me", "Buy Now", OTHER),
        ("apply to this internship", "Apply", page("Careers", "Internship")),  # it opens the form
        ("tell them the weather is wrong", "Submit", OTHER),  # not an application
        ("next page", "Next", JOB),
        ("go on", "Save and Continue", JOB),
        ("search for jobs", "Search", JOB),
    ],
)
def test_asked_or_harmless(said, button, controls):
    assert not sends_unasked(said, button, controls)


def test_a_form_that_was_just_filled_in():
    assert sends_unasked("June 1", "Submit", OTHER, waiting=True) and not sends_unasked("June 1", "Submit", OTHER)
    assert sends_unasked("June 1", "Submit", [], "https://acme.wd5.myworkdayjobs.com/apply")
