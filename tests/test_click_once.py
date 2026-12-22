"""One click on Archive, not two: a small model sees what its click did and
clicks again. Next in a setup looks the same, so a click that worked is
skipped once and runs when the model still wants it."""

import asyncio

import pytest

from brain_host import as_brain_host
from test_brain import _live, _screen_moves_after_each_action

A, B, C = "click 687 109\n", "click 300 300\n", "click 500 600\n"
DONE = 'done "ok"\n'
TASK = "click the Archive button"


@pytest.fixture(autouse=True)
def mac(monkeypatch):
    as_brain_host(monkeypatch, "macos")


def run(script, task=TASK, moves=True, **cfg):
    brain, provider, _, _ = _live(
        script, **{"early_done_threshold": None, "verify_done": False, "platform": "macos", **cfg}
    )
    if moves:
        _screen_moves_after_each_action(brain)
    ran = brain._ran
    result = asyncio.run(brain.run(task))
    return (
        result,
        [c["messages"][1].content for c in provider.calls if len(c["messages"]) > 1],
        [c.raw + "\n" for c in ran],
    )


@pytest.mark.parametrize("second", [A + DONE, "wait 1\n" + A + "wait 1\n" + DONE, "click 690 112\n" + DONE])
def test_a_click_that_worked_is_not_made_again_before_done(second):
    result, _, ran = run([A, second])
    assert ran == [A] and result.status == "done" and result.turns == 2


def test_the_model_is_told_and_can_finish():
    result, told, ran = run([A, A, DONE])
    assert ran == [A] and result.status == "done"
    assert "not clicked again: click 687 109" in told[2] and "not clicked again" not in told[1]


def test_next_next_next_runs_after_one_skip():
    _, told, ran = run([A, A, A, A, A, DONE], task="open the last page", max_turns=8)
    assert ran == [A] * 4
    assert sum("not clicked again" in t for t in told) == 1


@pytest.mark.parametrize(
    "task", ["click Next until the end", "finish the setup wizard", "archive all the messages", "press + three times"]
)
def test_tasks_that_ask_for_more_clicks_are_left_alone(task):
    assert run([A, A, A, DONE], task=task)[2] == [A] * 3


def test_the_whole_reply_written_again_is_skipped():
    result, _, ran = run([A + B + "wait 1\n", A + "wait 1\n" + B + DONE])
    assert ran == [A, B] and result.status == "done"


def test_a_click_on_the_way_to_a_new_step_runs():
    # B is no longer where the last click landed, so the way there starts at A.
    assert run([A + B, A + C, DONE])[2] == [A, B, A, C]
    # Nothing ran after A: what it opened is still open.
    assert run([A, A + C, DONE])[2] == [A, C]


def test_a_click_after_other_work_runs():
    assert run([A, 'type "Milk"\n', A, DONE])[2] == [A, 'type "Milk"\n', A]


def test_a_click_that_changed_nothing_may_be_tried_again():
    assert run([A, A, 'say "ok"\n'], moves=False)[2] == [A, A]


@pytest.mark.parametrize("other", ["click 687 109 right\n", "double 687 109\n", "click 720 109\n"])
def test_another_kind_of_click_or_another_spot_runs(other):
    assert len(run([A, other, DONE])[2]) == 2


def test_a_loop_inside_one_reply_stops():
    result, told, ran = run([(A + "wait 1\n" + B + "wait 1\n") * 40, DONE], max_seconds=20)
    assert ran == [A, B] and result.status == "done"
    assert "not clicked again" in told[1]


def test_plus_plus_plus_in_one_reply_runs():
    assert run([A * 3 + DONE], task="turn it up")[2] == [A] * 3
    assert run([(A + "wait 1\n") * 3 + DONE], task="set guests to 4")[2] == [A] * 3
    assert run([A * 60 + DONE], task="turn it up")[2] == [A] * 10
    assert run([A * 60 + DONE], task="open the Displays settings")[2] == [A]


def test_clicks_that_do_nothing_are_tried_twice_not_for_ever():
    # A different click in each turn, so no two turns are the same.
    turns = [A + B, A + C, A + "click 10 10\n", A + "click 20 400\n", DONE]
    assert run(turns, moves=False)[2].count(A) == 2 + 2  # on the way to a new step it still runs
    _, told, ran = run([A + B, C + A, A, B + A, DONE], moves=False)
    assert ran.count(A) == 2 and "changed nothing twice" in " ".join(told)


def test_clicks_that_drift_around_one_spot_stop_after_three():
    # 17 December: six clicks within 22 px on a Wikipedia page, each a few
    # pixels from the last, so none was "the same click" as another.
    drift = ["click 1135 497\n", "click 1150 510\n", "click 1122 486\n", "click 1146 486\n"]
    result, told, ran = run(drift + [DONE], task="find where it was filmed", max_turns=8)
    assert ran == drift[:3]
    assert any("not clicked again" in t for t in told)


def test_drifting_clicks_run_when_the_task_asks_for_more():
    drift = ["click 1135 497\n", "click 1150 510\n", "click 1122 486\n", "click 1146 486\n"]
    assert run(drift + [DONE], task="click every star")[2] == drift


def test_a_summary_in_its_new_note_ends_a_research_task():
    # 17 December: the summary went into a new note, then the model went back
    # to Notes, pressed cmd+n and wrote it all again.
    summary = "Mars is the fourth planet. " * 8
    script = [
        'press cmd+n\nwrite "' + summary + '"\n',
        'open "Notes"\npress cmd+n\nwrite "' + summary + '"\n',
        DONE,
    ]
    result, told, ran = run(script, task="Look up facts about Mars and write a short summary of them in a new note")
    assert ran == ["press cmd+n\n", 'write "' + summary + '"\n'] and result.status == "done"
    assert "summary is in its new note already" in told[2]


@pytest.mark.parametrize(
    "task",
    ["Give me a two hundred word essay about the Great Depression.", "Who's the president of the United States?"],
)
def test_a_request_for_words_clicks_and_types_nothing(task):
    # 17 December: a click and Return in Notes before the essay; typing into
    # the White House page before the answer.
    result, told, ran = run(["click 754 219\npress return\n", 'answer "words"\n' + DONE], task=task)
    assert ran == ['answer "words"\n', DONE] or [r for r in ran if not r.startswith(("answer", "done"))] == []
    assert "asked only for words" in told[1]


@pytest.mark.parametrize("task", ["Summarize this page", "When is my dentist appointment?", "Write a poem in Notes"])
def test_words_about_the_mac_may_take_clicks(task):
    assert run([A, DONE], task=task)[2][:1] == [A]


SARAH = (
    "Can you open messages and then message Sarah on my messages she should be pinned "
    "and tell her that it's nice to be back home?"
)


def test_a_message_waits_until_its_person_is_clicked():
    # 17 December: it typed into the chat that was open (United Airlines),
    # pressed Return, and said Sarah's chat was selected.
    script = [
        'open "Messages"\ntype "It\'s nice to be back home."\npress return\n',
        "United Airlines",  # whose conversation is open, read from the screenshot
        'click 512 730 "Sarah"\ntype "It\'s nice to be back home."\npress return\n',
        "Sarah",
        'type "It\'s nice to be back home."\npress return\n',
        DONE,
    ]
    result, told, ran = run(script, task=SARAH)
    acts = [r.split()[0] for r in ran if not r.startswith("open")]
    assert acts[:3] == ["click", "type", "press"], ran
    assert "Another conversation is open" in told[1]
    assert "Sarah's conversation is open now" in told[2]


def test_searching_for_the_person_by_name_may_be_typed():
    ran = run(['type "Sarah"\n', DONE], task=SARAH)[2]
    assert ran[0] == 'type "Sarah"\n'


@pytest.mark.parametrize(
    "task,who",
    [
        (SARAH, "Sarah"),
        ("text Mom that I'm on my way", "Mom"),
        ("send a message to Brady saying hi", "Brady"),
        ("Email Sarah the report", ""),
        ("open messages", ""),
        ("message her back", ""),
    ],
)
def test_who_a_message_is_for(task, who):
    from qwenfall.brain.answers import chat_with

    assert chat_with(task) == who


def test_tell_someone_waits_for_their_chat_and_never_types_the_request():
    # 17 December: it typed "Can you tell Taran that I'm testing something?"
    # into a chat and pressed Return. The list said Tarun.
    task = "Can you tell Taran that I'm testing something?"
    script = [
        f'type "{task}"\npress return\n',
        'click 100 700 "Tarun"\ntype "I\'m testing something"\npress return\n',
        "Tarun",  # whose conversation is open
        'type "I\'m testing something"\npress return\n',
        DONE,
    ]
    result, told, ran = run(script, task=task)
    assert [r.split()[0] for r in ran][:3] == ["click", "type", "press"], ran
    assert "that is the user's request" in told[1]


def test_who_is_told():
    from qwenfall.brain.answers import chat_with, same_name

    assert chat_with("Can you tell Taran that I'm testing something?") == "Taran"
    assert chat_with("tell me a joke") == "" and chat_with("Tell me what this means") == ""
    assert same_name("Taran", "{'x': 1, 'name': 'Tarun'}") and not same_name("Taran", "Brady")


@pytest.mark.parametrize(
    "task,browser",
    [("Can you open youtube.com on Zen?", "Zen"), ("open Arc and go to reddit.com", "Arc"), ("open youtube.com", "")],
)
def test_a_named_browser_goes_with_the_address(task, browser):
    from qwenfall.brain.loop import browser_named

    assert browser_named(task) == browser


@pytest.mark.parametrize(
    "task,browser",
    [
        ("open youtube.com in Orion", "Orion"),
        ("open the Orion browser and go to reddit.com", "Orion"),
        ("open youtube.com on the Zen browser", "Zen"),
    ],
)
def test_orion_and_zen_are_named_browsers(task, browser):
    from qwenfall.brain.loop import browser_named

    assert browser_named(task) == browser


def test_orion_and_zen_editions_take_browser_shortcuts():
    from qwenfall.instant import is_browser

    assert all(is_browser(a) for a in ["Orion", "Orion RC", "Zen", "Zen Twilight"])
