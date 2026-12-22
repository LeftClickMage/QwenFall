"""Answers go in QwenFall's box; only what the user says to type is typed."""

import asyncio

import pytest

from qwenfall.brain.answers import asks_to_act, revises_answer, wants_answer
from test_brain import _live, _screen_moves_after_each_action

ESSAY = ("The sea is wide and deep, and nobody has seen all of it. " * 3).strip()


@pytest.mark.parametrize(
    "task",
    [
        "What temperature is too cold to not wear a jacket?",
        "Can you look at what's on the notes app and then generate a summary of it?",
        "Give me a 300 word essay on the Great Depression.",
        "write an essay about cats",
        "explain this email",
        "Summarize this message for me",
        "What does this text say?",
        "how do I open a file",
    ],
)
def test_words_without_a_place_are_an_answer(task):
    assert wants_answer(task)


@pytest.mark.parametrize(
    "task",
    [
        "type hello",
        "Write an essay in Notes",
        "Make a new note and give me a 100-word essay on the Great Depression.",
        "Can you look through what is in the notes right now and make a summary typed up?",
        "solve it and then give it to me in my notes app",
        "What is 5 plus 5? Put it in my notes",
        "write it here",
        "reply to Anna saying I'm late",
        "Text Dana that I am late",
        "write an email to my boss about the meeting",
        "Explain this email and reply to it",
        "search for wool socks",
        "scroll down",
        "escribe un correo a Ana",
    ],
)
def test_told_to_type_or_unsure_leaves_it_to_the_model(task):
    assert not wants_answer(task)


def run(script, task, draw=True):
    brain, provider, backend, _ = _live(script, early_done_threshold=None, draw=draw)
    _screen_moves_after_each_action(brain)
    ran = brain._ran
    result = asyncio.run(brain.run(task))
    return result, brain, [e.text for e in backend.posted if e.kind == "unicode"], len(provider.calls), ran


def test_a_typed_answer_is_shown_instead_and_the_run_ends():
    result, brain, typed, calls, _ = run(f'type "{ESSAY}"\n', "write an essay about the sea")
    assert typed == [] and calls == 1 and result.status == "done"
    assert brain.said == [ESSAY]


def test_line_breaks_survive():
    assert run('type "One\\n\\nTwo \\"2\\""\n', "explain this")[1].said == ['One\n\nTwo "2"']


def test_what_the_user_says_to_type_is_typed():
    assert "".join(run([f'type "{ESSAY}"\n', 'say "ok"\n'], "write an essay in Notes")[2]) == ESSAY


def test_a_short_search_on_the_way_to_an_answer_is_typed():
    assert run(['type "weather boston"\n', 'say "ok"\n'], "what is the weather in Boston?")[2] == ["weather boston"]


def test_a_client_without_a_box_still_gets_the_text():
    assert run([f'type "{ESSAY}"\n', 'say "ok"\n'], "write an essay about the sea", draw=False)[2]


def test_a_long_spoken_answer_is_written_and_a_short_one_stays():
    _, brain, _, calls, _ = run(f'say "{ESSAY}"\n', "tell me about the sea")
    assert calls == 1 and any(line.startswith("say") and "(ok)" in line for line in brain.confirmed) and brain._answered
    assert not run('say "It is blue."\n', "what color is the sea?")[1]._answered


@pytest.mark.parametrize(
    "task",
    [
        "Include the encoded character bytes, the post-order tree bytes, and the count of four bytes.",
        "No, you forgot the space",
        "make it shorter",
        "that's wrong",
        "Can you simplify that?",
        "also mention the year",
    ],
)
def test_words_that_can_only_be_about_the_answer(task):
    assert revises_answer(task)


@pytest.mark.parametrize(
    "task",
    [
        "open YouTube",
        "add milk",
        "include it in my notes",
        "what is 5 plus 5?",
        "count the tabs",
        "simplify it and send it",
    ],
)
def test_other_requests_after_an_answer_are_left_alone(task):
    assert not revises_answer(task)


def test_a_follow_up_may_still_act():
    assert asks_to_act("put that in my notes") and not asks_to_act("why is it four bytes?")


def revise(script):
    brain, provider, backend, _ = _live(script, early_done_threshold=None, draw=True)
    _screen_moves_after_each_action(brain)
    brain.revising = True
    result = asyncio.run(brain.run("Include the four bytes."))
    return result, brain, backend.posted, len(provider.calls)


def test_changing_an_answer_never_touches_the_screen():
    """It clicked into the page, typed a formula there and pressed Return."""
    script = ['click 300 200\ntype "bytes + 4"\npress return\ndone "calculated"\n', 'answer "9 + 4 = 13 bytes"\n']
    result, brain, posted, calls = revise(script)
    assert posted == [] and brain.said == ["9 + 4 = 13 bytes"] and result.status == "done" and calls == 2


def test_a_long_typed_text_becomes_the_changed_answer():
    result, brain, posted, calls = revise(f'type "{ESSAY}"\n')
    assert posted == [] and brain.answer == ESSAY and calls == 1 and result.status == "done"


HELPER_BELOW = """```c
void rotate(int *a, int n) {
    reverse(a, n);
}

void reverse(int *a, int n) {
    a[0] = n;
}
```"""


def test_a_c_helper_below_its_caller_is_declared_first():
    from qwenfall.commands import declare_first

    fixed = declare_first(HELPER_BELOW)
    assert fixed == HELPER_BELOW.replace("void rotate", "void reverse(int *a, int n);\n\nvoid rotate")
    assert declare_first(fixed) == fixed  # once is enough
    for fine in (
        "```c\nint two(void) {\n    return 2;\n}\n\nint four(void) {\n    return two() + two();\n}\n```",
        "```js\nfunction a() {\n  return b();\n}\nfunction b() {\n  return 1;\n}\n```",
        "```python\ndef a():\n    return b()\n```",
        "void a() { b(); } void b() { }",
    ):
        assert declare_first(fine) == fine
