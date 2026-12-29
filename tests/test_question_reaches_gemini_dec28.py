"""28 December 2026, a YouTube video in Zen: "Does this watch in the video have a timing feature?" The code wrote that
question for Gemini's Ask field, and the loop read its `type` line as an answer the model wanted to type: the question
stood in the bubble, Return went into the empty field, and the task ended as "answered". The video is made up."""

import asyncio
import json
from pathlib import Path

import pytest

from tantis.act.executor import ExecResult
from tantis.brain import video_asks as va
from tantis.brain.answers import echoes, wants_answer
from tantis.brain.loop import _long
from tantis.commands import parse_line
from test_failed_runs_dec19 import _live, _screen_moves_after_each_action, as_brain_host

SAID = "Does this watch in the video have a timing feature?"
REPLY = "Yes, it has a stopwatch and a countdown timer, both shown near the middle of the video."
LONG = "The watch in the video has a stopwatch, a countdown timer and a lap counter, and they are all set with the crown."
DATA = Path(__file__).parent / "data"


def build(monkeypatch, script, **cfg):
    as_brain_host(monkeypatch, "macos")
    brain, provider, backend, _ = _live(script, early_done_threshold=None, verify_done=False, platform="macos",
                                        coordinate_space="norm1000", **{"max_turns": 8, **cfg})  # fmt: skip
    brain.cfg.draw = True  # there is a bubble
    provider.brief, brain.eyes, brain.frontmost_app = True, object(), lambda: "Zen"
    _screen_moves_after_each_action(brain)
    sent = []
    run = brain.executor.execute

    async def execute(cmd, frame):
        sent.append(cmd)
        return await run(cmd, frame)

    brain.executor.execute = execute
    return brain, provider, sent


def youtube(monkeypatch, task, reply=REPLY):
    """A video with the Ask field open; Gemini's reply is on the page once the question was sent."""
    brain, provider, sent = build(monkeypatch, 'say "the model was asked"\n')

    async def controls(frame):
        def el(role, x, y, **kw):
            return dict(role=role, x=x, y=y, w=80, h=20, enabled=True, **kw)

        return [
            el("AXButton", 10, frame.height // 2, title="Pause (k)"),
            el("AXTextArea", frame.width // 2, frame.height // 2, placeholder="Ask a question..."),
        ]

    def asked():
        return next((c.args["text"] for c in sent if c.verb == "type"), None)

    async def page_text():
        done = any(c.raw == "press return" for c in sent)
        return (["A watch review", asked(), reply] if done else ["A watch review"]), []

    brain.controls, brain.page_text = controls, page_text
    result = asyncio.run(brain.run(task))
    return brain, provider, sent, result


def keys(sent):
    return [c.raw.split()[0] if c.verb != "press" else c.raw for c in sent]


def test_the_question_is_typed_into_ask_and_gemini_is_read(monkeypatch):
    brain, provider, sent, result = youtube(monkeypatch, SAID)
    typed = [c for c in sent if c.verb == "type"]
    assert [c.args["text"] for c in typed] == [f"{SAID} Answer in a concise way."], keys(sent)
    assert keys(sent).index("press return") == keys(sent).index("type") + 1
    assert result.status == "done" and brain.answer == REPLY and not provider.calls
    assert not any(SAID in said for said in brain.said)


@pytest.mark.parametrize(
    "task",
    [
        "Is the watch in this video waterproof?",
        "What cameras does he use?",
        "What does he say about the battery life of the watch in this video?",
        "How much does the watch in this video cost?",
        "Can you tell me whether the guy in this video mentions a warranty?",
        "What does the guy in this video say about the older model?",
        "Which of the watches in this video has the longest battery life?",
        "Are there any discount codes mentioned in this video?",
        "Summarize this video",
        "Can you give me a summary of this video, please?",
        "Skip to the part of the video where he tests the stopwatch",
        "List all of the watches he mentions in this video and what each one does",
        "Generate a list of the 5 watches this YouTuber talks about and what they cost",
    ],
)
def test_other_asks_are_typed_too(monkeypatch, task):
    assert va.video_ask(task), task
    brain, _, sent, _ = youtube(monkeypatch, task)
    assert [c.args["text"] for c in sent if c.verb == "type"] == [va.video_ask(task).question], keys(sent)
    assert keys(sent)[keys(sent).index("type") + 1] == "press return"
    assert brain.answer != va.video_ask(task).question


def every_wording():
    """Each wording in the test data that asks about a video."""
    out = []
    for path in sorted(DATA.glob("*.jsonl")):
        for line in path.read_text().splitlines():
            row = json.loads(line) if line.strip() else {}
            said = next((row[k] for k in ("said", "text", "task") if isinstance(row, dict) and isinstance(row.get(k), str)), "")
            if said and va.video_ask(said):
                out.append(said)
    return out


def test_no_wording_of_the_data_turns_the_code_line_into_an_answer(monkeypatch):
    brain, _, _ = build(monkeypatch, "")
    words = [SAID, *every_wording()]
    long = 0
    for said in words:
        ask = va.video_ask(said)
        for text in (ask.question, f"{ask.question} {LONG}"):
            brain.task = said
            line = parse_line(f"type {json.dumps(text)}")
            assert brain._as_answer(line) is None, said
            long += _long(text) and wants_answer(said)
    assert len(words) > 50 and long > 50, (len(words), long)  # the case that went wrong is among them many times


# every step of the code that writes lines, in the order the loop asks them
STEPS = ["_skip_checked", "_work_apply", "_paper_step", "_product_step", "_work_form", "_work_sheet", "_work_exam",
         "_solve_shown", "_their_channel", "_write_comment", "_about_video", "_open_site", "_find_chat", "_arrived",
         "_delete_comment", "_search_first", "_show_video", "_research", "_skip_in_video", "_write_text",
         "_find_video", "_seek"]  # fmt: skip


@pytest.mark.parametrize("step", STEPS)
def test_what_any_step_of_the_code_types_is_typed(monkeypatch, step):
    brain, provider, sent = build(monkeypatch, 'done "over"\n')
    wrote = []

    async def writes(*_a):
        if wrote:
            return ""
        wrote.append(step)
        return f'type {json.dumps(LONG)}\npress return\ndone "answered"'

    setattr(brain, step, writes)
    asyncio.run(brain.run(SAID))
    assert wrote and [c.args["text"] for c in sent if c.verb == "type"] == [LONG], keys(sent)
    assert "press return" in keys(sent) and brain.answer == ""


@pytest.mark.parametrize("job", ["_exam", "_sheet", "_script", "_form"])
def test_the_model_line_is_an_answer_also_beside_a_job(monkeypatch, job):
    brain, _, _ = build(monkeypatch, "")
    brain.task = SAID
    setattr(brain, job, type("Job", (), {"via": None, "stage": "over"})())
    line = parse_line(f"type {json.dumps(LONG)}")
    assert brain._as_answer(line) is None
    line.by_model = True
    assert brain._as_answer(line).verb == "answer"


def test_the_model_still_answers_in_the_bubble_and_no_return_is_pressed(monkeypatch):
    brain, _, sent = build(monkeypatch, f'type {json.dumps(LONG)}\npress return\ndone "answered"\n')
    result = asyncio.run(brain.run("What is a chronograph on a watch?"))
    assert result.status == "done" and brain.answer == LONG
    assert not [c for c in sent if c.verb in ("type", "press")], keys(sent)


def test_the_model_types_where_it_is_told_to_and_presses_return(monkeypatch):
    brain, _, sent = build(monkeypatch, f'type {json.dumps(LONG)}\npress return\ndone "typed"\n')
    asyncio.run(brain.run("Type a line about watches into the search box"))
    assert keys(sent)[:2] == ["type", "press return"] and brain.answer == ""


def test_no_return_after_a_text_that_failed(monkeypatch):
    brain, _, sent = build(monkeypatch, 'type "watches"\nwait 100\npress return\ndone "ok"\n', max_turns=1)
    brain.stops_on_refused_line = False
    run = brain.executor.execute

    async def fails(cmd, frame):
        res = await run(cmd, frame)
        return ExecResult(cmd, error="no field") if cmd.verb == "type" else res

    brain.executor.execute = fails
    asyncio.run(brain.run("Type watches into the box"))
    assert "press return" not in keys(sent), keys(sent)
    assert any("the text before it was not typed" in c for c in brain.confirmed)


def test_no_return_after_a_type_line_that_could_not_be_read(monkeypatch):
    bad = "type"
    assert not hasattr(parse_line(bad), "verb")
    brain, _, sent = build(monkeypatch, f'{bad}\npress return\ndone "ok"\n', max_turns=1)
    asyncio.run(brain.run("Type one two into the box"))
    assert "press return" not in keys(sent), keys(sent)


def test_a_return_on_its_own_is_pressed(monkeypatch):
    brain, _, sent = build(monkeypatch, 'press return\ndone "ok"\n', max_turns=1)
    asyncio.run(brain.run("press return"))
    assert keys(sent)[0] == "press return"


@pytest.mark.parametrize("answer", [SAID, "does this watch in the video have a timing feature", f"{SAID} Answer in a concise way."])
def test_the_question_is_no_answer(monkeypatch, answer):
    brain, _, _ = build(monkeypatch, f'answer {json.dumps(answer)}\ndone "answered"\n', max_turns=2)
    result = asyncio.run(brain.run(SAID))
    assert result.status != "done" and brain.answer == "" and not brain.said


@pytest.mark.parametrize(
    ("said", "task"),
    [(REPLY, SAID), ("Yes, this watch in the video does have a timing feature.", SAID), ("hello", "Say hello"),
     ("Good morning to you all", "Repeat after me: good morning to you all"), ("Who is there?", "Who is there?")],
)  # fmt: skip
def test_what_is_an_answer(said, task):
    assert not echoes(said, task)
