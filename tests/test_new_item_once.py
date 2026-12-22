"""One new note, not five: a small model presses cmd+n again every turn, and
each press changes the screen a little, so it never looked like a repeat."""

import asyncio

import pytest

from qwenfall.brain.loop import one_item, several_items
from brain_host import as_brain_host
from test_brain import _live, _screen_moves_after_each_action

NEW = "press cmd+n\n"
TASK = "open a new note in the notes app"


@pytest.fixture(autouse=True)
def mac(monkeypatch):
    as_brain_host(monkeypatch, "macos")


def run(script, task=TASK, moves=True, **cfg):
    brain, provider, backend, _ = _live(script, **{"early_done_threshold": None, "platform": "macos", **cfg})
    if moves:
        _screen_moves_after_each_action(brain)
    ran = brain._ran
    result = asyncio.run(brain.run(task))
    return result, provider, [c.raw for c in ran]


@pytest.mark.parametrize("turn", [NEW, "wait 1\n" + NEW])
def test_the_same_press_every_turn_runs_once_and_the_run_ends(turn):
    result, provider, ran = run(turn)
    assert ran == ["press cmd+n"]
    assert result.status == "unverified" and "opened once" in result.error and result.turns == 3
    told = [c["messages"][1].content for c in provider.calls]
    assert "new empty item is open" in told[1] and "was not pressed again" in told[2]


def test_typing_after_the_skip_still_runs():
    _, _, ran = run([NEW, NEW + 'type "Milk"\n', 'say "ok"\n'], task="open a new note and write Milk")
    assert ran == ["press cmd+n", 'type "Milk"']


@pytest.mark.parametrize("between", ['type "Milk"\n', "press cmd+w\n", "click 300 300\n"])
def test_a_new_item_after_other_work_runs(between):
    _, _, ran = run([NEW, between, NEW, 'say "ok"\n'], task="a new note with milk and a new note with eggs")
    assert ran.count("press cmd+n") == 2


def test_as_many_as_the_user_asked_for():
    _, provider, ran = run([NEW, NEW, NEW, 'say "ok"\n'], task="open three new notes")
    assert ran == ["press cmd+n"] * 3
    assert "new empty item" not in provider.calls[1]["messages"][1].content


def test_two_in_one_reply_run():
    assert run([NEW + NEW, 'say "ok"\n'])[2] == ["press cmd+n"] * 2


def test_a_press_that_changed_nothing_may_be_retried():
    assert run([NEW, NEW, 'say "ok"\n'], moves=False)[2] == ["press cmd+n"] * 2


def test_another_shortcut_is_not_a_second_item():
    assert run([NEW, "press cmd+t\n", 'say "ok"\n'])[2] == ["press cmd+n", "press cmd+t"]


@pytest.mark.parametrize(
    ("task", "several"),
    [
        (TASK, False),
        ("create a new note in notes", False),
        ("open a new note in notes and write a 500 word essay", False),
        ("write about the second world war in a new document in Pages", False),
        ("open 3 new tabs", True),
        ("open two notes", True),
        ("open Google and YouTube in new tabs", True),
        ("a new note, then another", True),
        ("make a note for each day", True),
        ("press cmd+n twice", True),
    ],
)
def test_when_the_user_wants_several(task, several):
    assert several_items(task) is several


STEP = NEW + 'type "My list"\n'


def test_the_whole_step_written_again_makes_no_second_item():
    _, _, ran = run([STEP, STEP, 'say "ok"\n'], task="open a new note and write My list")
    assert ran == ["press cmd+n", 'type "My list"']


def test_the_same_start_for_a_second_item_runs():
    eggs = NEW + 'type "Eggs"\n'
    _, _, ran = run([NEW + 'type "Milk"\n', eggs, 'say "ok"\n'], task="a note with milk and a note with eggs")
    assert ran == ["press cmd+n", 'type "Milk"', "press cmd+n", 'type "Eggs"']


@pytest.mark.parametrize(
    ("task", "one"),
    [
        (TASK, True),
        ("open the note app, make a new note and write a poem", True),
        ("a note with milk and one with eggs", False),
        ("make a shopping note, also a todo note", False),
        ("open three new notes", False),
    ],
)
def test_when_the_user_names_one_item(task, one):
    assert one_item(task) is one
