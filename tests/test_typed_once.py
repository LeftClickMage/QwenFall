"""Text goes in once: a small model that writes the same `type` line again
instead of `done` must not fill the document with copies. Also the app's Speed."""

import asyncio
import time

import pytest

from qwenfall.act.executor import ExecResult
from qwenfall.config import Config
from qwenfall.server.session import Session
from qwenfall.types import Frame
from test_brain import DISPLAY, _live, _screen_moves_after_each_action

ESSAY = 'type "A short essay."\n'


def typed(backend):
    return [e.text for e in backend.posted if e.kind == "unicode"]


def run(script, task="write an essay in Notes", moves=True, **cfg):
    brain, provider, backend, _ = _live(script, **{"early_done_threshold": None, **cfg})
    if moves:
        _screen_moves_after_each_action(brain)
    return asyncio.run(brain.run(task)), provider, backend


@pytest.mark.parametrize(
    "turn",
    [
        ESSAY,
        ESSAY + "press return\n",
        "click 300 300\n" + ESSAY,
        "wait 1\n" + ESSAY,
    ],
)
def test_the_same_text_every_turn_is_typed_once_and_the_run_ends(turn):
    result, provider, backend = run(turn)
    assert len(typed(backend)) == 1
    assert len(provider.calls) == result.turns == 3
    assert result.status == "unverified" and "typed once" in result.error
    assert "short essay" not in result.error  # typed text is never echoed
    assert "already typed that text" in provider.calls[2]["messages"][1].content


def test_a_return_after_the_text_is_not_pressed_again():
    _, _, backend = run(ESSAY + "press return\n")
    assert sum(e.kind == "key_down" for e in backend.posted) == 1


def test_done_after_the_skip_finishes_the_task():
    from qwenfall.decide.fake import FakeDecider

    result, _, backend = run([ESSAY, ESSAY, 'done "written"\n'], decider=FakeDecider({"risk": 0, "step_done": 0.9}))
    assert result.status == "done" and len(typed(backend)) == 1


def test_a_new_step_after_the_skip_still_runs():
    _, _, backend = run([ESSAY, ESSAY, 'type " The end."\n', 'say "ok"\n'])
    assert typed(backend) == ["A short essay.", " The end."]


@pytest.mark.parametrize(
    ("task", "line", "times"),
    [
        ("type hello three times", "hello", 3),
        ("type hello 5 times", "hello", 5),
        ("type hello twice", "hello", 2),
        ("type hello three times", "hello\\nhello\\nhello", 1),  # one line already holds them all
        ("type hello three times", "hello hello hello", 1),
        ("read the New York Times, then type hello", "hello", 1),
    ],
)
def test_text_is_typed_as_often_as_the_user_asked(task, line, times):
    result, _, backend = run(f'type "{line}"\n', task=task, max_turns=9)
    assert len(typed(backend)) == times and result.status == "unverified"


def test_copies_in_one_reply_all_run():
    _, _, backend = run(['type "hello"\ntype "hello"\n', 'say "ok"\n'], task="fill it in")
    assert typed(backend) == ["hello", "hello"]


@pytest.mark.parametrize("between", ["press tab\n", "press down\n", "click 900 200\n"])
def test_the_same_text_in_the_next_field_runs(between):
    _, _, backend = run(
        ['type "a@example.com"\n', between + 'type "a@example.com"\n', 'say "ok"\n'], task="enter and confirm my email"
    )
    assert typed(backend) == ["a@example.com", "a@example.com"]


def _search_with_missed_clicks(turns, misses):
    """A run where the first `misses` clicks are refused, as the app refuses
    one when the screen at its target has changed since the picture."""
    brain, provider, backend, _ = _live(turns, early_done_threshold=None, max_turns=8)
    _screen_moves_after_each_action(brain)
    brain.stops_on_refused_line = False  # as in the app's server
    execute, left = brain.executor.execute, [misses]

    async def refuse_first(cmd, frame):
        if cmd.verb == "click" and left[0]:
            left[0] -= 1
            brain.interrupted.set()  # what the server does after a refused line
            return ExecResult(cmd, error="stale_target")
        return await execute(cmd, frame)

    brain.executor.execute = refuse_first
    result = asyncio.run(brain.run("look up the newest Skeppy video and click on it"))
    return result, provider, backend


BOX, SEARCH = "click 631 45\n", 'type "Skeppy"\npress return\n'


def test_text_typed_before_the_click_into_the_field_worked_can_go_in_again():
    """A real task on YouTube: two clicks on the search box were refused, the
    text was typed without them, and once a click worked it was never typed."""
    turns = [BOX, SEARCH, BOX, SEARCH + BOX, SEARCH, SEARCH, SEARCH, 'say "ok"\n']
    _, provider, backend = _search_with_missed_clicks(turns, misses=2)
    # Twice without the box, once in it, and not again after that.
    assert typed(backend) == ["Skeppy"] * 3
    assert sum(e.kind == "key_down" for e in backend.posted) == 3
    assert "may have gone somewhere else" in provider.calls[5]["messages"][1].content
    assert "already typed that text" in provider.calls[7]["messages"][1].content


def test_a_message_is_not_sent_twice_when_no_click_failed():
    send = 'type "hello"\nclick 900 700\n'
    result, _, backend = _search_with_missed_clicks(send, misses=0)
    assert typed(backend) == ["hello"] and result.status == "unverified"


def test_a_failed_click_that_worked_before_the_text_changes_nothing():
    result, _, backend = _search_with_missed_clicks([BOX, BOX + SEARCH, *[BOX + SEARCH] * 5], misses=1)
    assert typed(backend) == ["Skeppy"] and result.status == "unverified"


@pytest.mark.parametrize("text", ["A longer paragraph " * 5, "two\\nlines"])
def test_a_click_elsewhere_does_not_type_a_paragraph_again(text):
    line = f'type "{text}"\n'
    _, _, backend = run([line, "click 309 143\n" + line, "click 276 153\n" + line, 'say "ok"\n'])
    once = run([line, 'say "ok"\n'])[2]
    assert typed(backend) == typed(once)


ONE, TWO, THREE = ("First part. " * 8).strip(), ("Second part. " * 8).strip(), ("Third part. " * 8).strip()


def test_paragraphs_on_several_lines_go_in_within_one_reply():
    _, _, backend = run([f'type "{ONE}\n\n{TWO}\n\n{THREE}"\nsay "ok"\n'])
    assert "".join(typed(backend)) == f"{ONE}\n\n{TWO}\n\n{THREE}"


def test_an_essay_written_again_from_the_start_adds_only_its_new_part():
    first, whole = f'type "{ONE}\\n\\n"\n', f'type "{ONE}\\n\\n{TWO}"\n'
    _, _, backend = run([first, whole, 'say "ok"\n'])
    assert "".join(typed(backend)) == f"{ONE}\n\n{TWO}"


def test_typing_that_changed_nothing_may_be_retried():
    _, _, backend = run([ESSAY, ESSAY, 'say "ok"\n'], moves=False)
    assert len(typed(backend)) == 2


def _after_action(pace, pushes):
    """How long the wait after one action takes while `pushes` changed frames arrive 50 ms apart."""

    async def go():
        brain, _, _, _ = _live(ESSAY, pace=pace)
        brain.cfg.app_response_timeout_s = 0.2
        brain._last_dispatch_t = brain.clock.now()

        async def screen():
            for i in range(pushes):
                await asyncio.sleep(0.05)
                brain.ring.push(Frame(b"f%d" % i, 1280, 831, brain.clock.now(), display=DISPLAY))

        work = asyncio.create_task(screen())
        t0 = time.perf_counter()
        await brain._wait_reaction()
        took = time.perf_counter() - t0
        await work
        t0 = time.perf_counter()
        await brain._settle()  # the end of the turn never waits for the same action twice
        return took, time.perf_counter() - t0

    return asyncio.run(go())


def test_careful_waits_until_the_screen_is_quiet():
    normal, _ = _after_action("normal", 6)
    careful, again = _after_action("careful", 6)
    assert normal < 0.25
    assert careful > 0.3 + 0.15  # the last change, then the quiet
    assert again < 0.1


def test_speed_changes_how_long_a_still_screen_is_waited_for():
    fast, normal, careful = (_after_action(p, 0)[0] for p in ("fast", "normal", "careful"))
    assert fast < min(normal, careful)  # careful waits for moving screens, not longer for still ones


def test_careful_waits_between_the_lines_of_one_reply():
    def waits(pace):
        brain, _, _, _ = _live(['type "a"\ntype "b"\n', 'say "ok"\n'], pace=pace)
        calls = []
        real = brain._wait_reaction

        async def wait():
            calls.append(len(brain._ran))
            return await real()

        brain._wait_reaction = wait
        asyncio.run(brain.run("type a then b"))
        return calls

    assert waits("careful")[:2] == [1, 2] and waits("normal")[:1] == [2]


def test_the_app_sends_its_speed_to_the_planner():
    async def go():
        s = Session(Config(provider="fake", decider="fake"))
        try:
            assert s.brain().cfg.pace == "normal"
            await s.create({"mode": "dry-run", "modes": ["dry-run"], "pace": "careful"})
            assert s.brain().cfg.pace == "careful"
            with pytest.raises(ValueError, match="pace"):
                await s.create({"mode": "dry-run", "modes": ["dry-run"], "pace": "slow"})
        finally:
            await s.close()

    asyncio.run(go())
