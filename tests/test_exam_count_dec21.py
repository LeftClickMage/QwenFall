"""How many questions an exam request asks for (brain/exam.py). 21 December, 12:13 and 12:15:
the owner's "keep going until you complete the exam" did 2 questions, "don't stop. Just loop it." did 1."""

import math

import pytest

from qwenfall.brain.exam import exam_request


@pytest.mark.parametrize(
    "task",
    [
        "Can you solve the question on screen and then press the correct answer and then press submit and next to go to the next question and then keep going until you complete the exam?",
        "Can you pick the correct answer and then press submit on this math question? And when you press submit, go next and then don't stop. Just loop it.",
        "Solve these questions and keep going",
        "Answer the questions until you finish the quiz",
        "do the problems, don't stop until the end",
        "solve the questions nonstop and submit each one",
        "work through the questions to the last one",
    ],
)
def test_keep_going_is_every_question(task):
    assert exam_request(task)[0] == math.inf


@pytest.mark.parametrize(
    "task, asked",
    [
        ("Solve this question and submit it", (1, True)),
        ("Solve this question, then the next one too", (2, False)),
        ("Solve the next three questions", (3, False)),
        ("Don't stop the video, what is this question about?", None),
        ("Keep going with the essay questions", None),
    ],
)
def test_one_or_a_few_stay_so(task, asked):
    assert exam_request(task) == asked
