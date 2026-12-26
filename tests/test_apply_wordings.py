"""The start command and the questions of application forms in many wordings, written by a local model on 24 December.
Unseen when first scored: the command 305 of 307, the questions about 9 of 10 (what is not known is asked, once)."""

import json
from pathlib import Path

from qwenfall import details
from qwenfall.brain.apply import with_simplify

DATA = Path(__file__).parent / "data"
SAM = details.read((DATA / "sam_rivers_details.txt").read_text())


def rows(name):
    return [json.loads(line) for line in (DATA / name).read_text().splitlines()]


def test_the_start_command_in_other_words():
    wrong = [r["text"] for r in rows("apply_wordings.jsonl") if with_simplify(r["text"]) is not r["want"]]
    assert not wrong


def test_the_same_question_in_other_words_gets_the_same_answer():
    asked = [r for r in rows("question_wordings.jsonl") if r["same_as"]]
    wrong = [r["text"] for r in asked if details.value_for(r["text"], SAM) != details.value_for(r["same_as"], SAM)]
    assert len(asked) > 600 and not wrong


def test_a_question_that_only_looks_like_it_gets_none():
    """ "Are you 21 or older?" got the Yes for 18, "worked for a competitor of this company?" the No for this one."""
    wrong = [(r["text"], details.value_for(r["text"], SAM)) for r in rows("question_wordings.jsonl") if not r["same_as"] and details.value_for(r["text"], SAM)]
    assert not wrong
    for question in ("Are you 21 years of age or older?", "Are you a minor with valid work authorization papers?", "What is your expected annual salary?",
                     "Are you a junior or senior in an undergraduate program?", "Which shifts are you looking to avoid (day, night)?"):  # fmt: skip
        assert details.value_for(question, SAM) in ("", "No"), question


def test_a_discharge_of_someone_who_never_served():
    assert details.value_for("Type of military discharge", SAM).startswith("N/A")
    assert details.value_for("Were you referred by a current employee?", SAM) == "No"
