"""28 December: the question went to YouTube's Ask field, and 1.7 s later the bubble said "5M": while Gemini was still at it,
the views of a suggested video far below were taken for its answer."""

import pytest

from tantis.brain import video_asks as va

ASKED = "Does this watch in the video have a timing feature? Answer in a concise way."
PANEL = ["Ask about this video", "The video reviews a ", "dive watch", " (", "-", ").", "AI can make mistakes, so double-check it. ", "Learn more"]
BELOW = ["Ask ", "Gemini", "Products", "THE SHOP ", "earns commission", " on tagged products.", "Learn more", "A Dive Watch", "$360.00",
         "I Finally Tried It", "A Reviewer", "36K", "7mo ago", "1 product", "Every Level Of Watches", "Another One", "5M", "2y ago", "9K", "1d ago"]  # fmt: skip
ANSWER = ["Yes, the watch features a ", "unidirectional timing bezel", " with six grip points (", "-", ").", "AI can make mistakes, so double-check it. ", "Learn more"]
SAID = "Yes, the watch features a unidirectional timing bezel with six grip points."


@pytest.mark.parametrize("before", [PANEL + BELOW, PANEL + [ASKED, *ANSWER] + BELOW])  # asked the first time, and once more
def test_only_what_stands_under_the_question_is_the_answer(before):
    head = before[: -len(BELOW)]
    assert va.gemini_answer([*head, ASKED, *BELOW], ASKED, before) == ""  # it is still thinking
    assert va.gemini_answer([*head, ASKED, "Thinking", *BELOW], ASKED, before) in ("", "Thinking")
    assert va.gemini_answer([*head, ASKED, *BELOW, "A Late Suggestion", "12M", "3h ago"], ASKED, before) == ""  # the page goes on loading
    assert va.gemini_answer([*head, ASKED, *ANSWER, *BELOW], ASKED, before) == SAID


@pytest.mark.parametrize("short", ["5", "No", "Yes.", "$300"])
def test_a_short_answer_still_counts(short):
    before = PANEL + BELOW
    assert va.gemini_answer([*PANEL, ASKED, short, "AI can make mistakes, so double-check it. ", *BELOW], ASKED, before) == short
