"""23 December, live in Zen: "can you quit the quiz" was put as "solve all questions" by the small model."""

import pytest

from qwenfall.brain.exam import exam_request, may_be_questions


@pytest.mark.parametrize("said", ["can you quit the quiz", "close the quiz", "please leave the exam", "exit the test", "get me out of this quiz", "end the exam", "delete the quiz",
    "print the quiz", "share the quiz with Nora", "go back to the quiz", "when is the exam", "how long is this test", "skip the quiz", "scroll down in the quiz", "I hate this quiz", "could you restart the test"])  # fmt: skip
def test_something_else_with_a_quiz(said):
    assert exam_request(said) is None and not may_be_questions(said)


@pytest.mark.parametrize("said", ["crank out this quiz for me", "can you take care of the exam", "leave the exam open and get the questions done", "I have a quiz here, help me get it done",
    "go through the worksheet and pick the right ones"])  # fmt: skip
def test_work_to_be_done(said):
    assert exam_request(said) is not None or may_be_questions(said)
