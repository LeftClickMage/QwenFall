"""Which keys do something on a Mac, from a table (29 December: "how do I search in this page" was answered with Command K)."""

import json
from pathlib import Path

import pytest

from tantis import shortcuts

DATA = Path(__file__).parent / "data"


@pytest.mark.parametrize(
    ("said", "keys"),
    [("how do I search in this page", "Command F,"), ("how do I make text bold", "Command B"), ("um, what's the shortcut for, like, bold", "Command B"),
     ("how do I take a screenshot of part of the screen", "Shift Command 4 "), ("what do I press to reopen a closed tab", "Shift Command T"), ("how do you lock your mac screen", "Control Command Q"),
     ("which keys do I press to force quit an app", "Option Command Escape"), ("undo shortcut", "Command Z"), ("how do I get out of full screen", "Control Command F")],
)  # fmt: skip
def test_the_keys_come_from_the_table(said, keys):
    assert keys in (shortcuts.answer(said, "TextEdit") or "")


@pytest.mark.parametrize("said", ["copy that", "undo", "take a screenshot", "new tab", "how do I copy a DVD", "how do I save money", "how do I quit smoking", "how do I cut my hair", "what's the key to success", "how do I find my phone", "how do I delete my account"])
def test_orders_and_the_rest_of_life_are_no_questions_for_keys(said):
    assert shortcuts.answer(said, "Zen") is None


def test_a_program_may_have_keys_of_its_own():
    private = "how do I open a private window"
    assert "Shift Command P" in shortcuts.answer(private, "Zen") and "Shift Command N" in shortcuts.answer(private, "Safari")
    assert "Shift Command N" in shortcuts.answer("how do I open a private window in Safari", "Zen")
    assert shortcuts.answer("how do I cut this", "DaVinci Resolve") is None  # there Command X is not how a clip is cut
    assert "Command Z" in shortcuts.answer("how do I undo", "DaVinci Resolve")
    assert shortcuts.answer("how do I make this bold", "Microsoft Word") is None  # the button is marked instead
    assert "Command B" in shortcuts.answer("what's the shortcut for bold", "Microsoft Word")


def test_the_wordings_that_were_kept():
    rows = [json.loads(line) for line in (DATA / "key_wordings_dec29.jsonl").read_text().splitlines()]
    assert len(rows) > 800
    wrong = [(r["said"], r["name"]) for r in rows if (got[0].name if (got := shortcuts.asked(r["said"])) else "none") != r["name"]]
    assert not wrong
