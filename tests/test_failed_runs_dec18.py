"""What went wrong in the owner's runs of 18 December 2026, one test each."""

import asyncio
import io
from types import SimpleNamespace

import pytest
from PIL import Image, ImageDraw

from brain_host import as_brain_host
from qwenfall import instant
from qwenfall.brain import solver
from qwenfall.brain.answers import chat_with, from_knowledge, same_name, wants_lookup
from qwenfall.brain.look import blank_page
from qwenfall.brain.prompt import ANSWER_AT_ONCE, NOTE_FIRST, asks_us, brief_prompt, copies, looks_up, only_copies
from qwenfall.config import Config
from qwenfall.server.session import Session
from qwenfall.types import Frame
from test_brain import _live, _screen_moves_after_each_action


@pytest.fixture(autouse=True)
def mac(monkeypatch):
    as_brain_host(monkeypatch, "macos")


def said(text, app="Messages"):
    return instant.match(text, platform="macos", app=app)


@pytest.mark.parametrize(
    "text", ["Type this exactly. Maybe I'll get a drink.", "type exactly this: Maybe I'll get a drink."]
)
def test_type_this_exactly_types_only_the_words(text):
    assert (said(text).kind, said(text).text) == ("type", "Maybe I'll get a drink.")


def test_type_this_exactly_as_it_looks_is_a_task():
    assert said("Type this exactly as it looks on the page") is None


def test_a_misheard_quit_is_a_quit_only_with_an_app():
    assert (said("Quick messages.").kind, said("Quick messages.").text) == ("quit", "messages")
    assert said("Crit message").kind == "quit" and said("quit one drive").text == "one drive"
    assert said("Quick question about maths") is None and said("Quite nice") is None


@pytest.mark.parametrize(
    "task",
    [
        "Can you solve question 15 that's on my screen right now and tell me the answer?",
        "Can you use a stronger model and solve the problem on my screen right now?",
        "Solve the question I have open right now",
    ],
)
def test_on_my_screen_right_now_is_no_hurry(task):
    assert not solver.in_a_hurry(task)


def test_a_real_hurry_still_is_one():
    assert solver.in_a_hurry("I need the answer right now") and solver.in_a_hurry("Quickly, solve this")


def test_asking_for_a_stronger_model_gets_it():
    for task in (
        "You need to use a better model. What is it?",
        "Be 100% positive that you are correct",
        "think harder",
    ):
        assert solver.wants_stronger(task) and asyncio.run(solver.is_problem(None, task))
    assert not solver.wants_stronger("What's the best car model?")


def test_a_lookup_is_not_for_the_solver():
    task = "Those aren't exact numbers. Can you look up those classes and find me those numbers?"
    assert looks_up(task) and asyncio.run(solver.is_problem(None, task)) is False


def test_exact_facts_come_from_the_web():
    for task in (
        "What are those exact classes numbers?",
        "What do people think Stanford University's hardest class is?",
    ):
        assert wants_lookup(task) and not from_knowledge(task) and "you must not guess" in brief_prompt(task)
    assert from_knowledge("Who was the first president of the United States?")
    assert not wants_lookup("Solve the exact number problem on my screen")


@pytest.mark.parametrize(
    "task, who",
    [
        (
            "So Jordan REED just sent me a message on messages, can you look at what he wants and then send it to him?",
            "Jordan",
        ),
        ("Can you check what Jordan Miles2 wants in my messages? He sent me a message, send him the answer.", "Jordan"),
        ("So Jordan2 in the messages app asked me to find three places to eat. Can you send in the answer?", "Jordan"),
        ("Can you message the three little lambs?", "three little lambs"),
        ("Open the messages app and write a note", ""),
        ("Reply to the last message", ""),
        ("Google asked me to sign in, answer it", ""),
    ],
)
def test_who_a_message_is_for(task, who):
    assert chat_with(task) == who


def test_a_group_is_found_by_its_name():
    assert same_name("three little lambs", "3 little lambs") and not same_name("three little lambs", "United Airlines")


def test_copying_a_name_into_a_note():
    task = "Can you copy the 2026 0329 FX30 Jordan.mp4 file, get the name, and then put it in a note."
    assert copies(task) and "Never click, select or copy it" in brief_prompt(task)


def test_a_thinking_model_answers_without_a_note_first():
    task = "Solve the C programming problem on my screen"
    assert ANSWER_AT_ONCE in brief_prompt(task, thinks=True) and NOTE_FIRST in brief_prompt(task)


def page(*lines):
    im = Image.new("RGB", (1280, 831), "white")
    d = ImageDraw.Draw(im)
    d.text((300, 30), "google.com/search", fill="black")
    for i, line in enumerate(lines):
        d.text((260, 200 + 40 * i), line, fill="black", font_size=18)
    buf = io.BytesIO()
    im.save(buf, "JPEG")
    return Frame(buf.getvalue(), 1280, 831, 0.0)


def test_a_page_that_has_not_loaded_is_blank():
    assert blank_page(page())
    assert not blank_page(page(*["Razza Pizza Artigianale, Jersey City, 4.7 stars, open until ten"] * 4))


def messages(script, names, monkeypatch, task="Message Sarah that I am home"):
    """Runs `script`; `names` is whose conversation the look at the screen finds, in order."""
    brain, provider, _, _ = _live(script, platform="macos", early_done_threshold=None, verify_done=False, max_turns=8)
    _screen_moves_after_each_action(brain)
    looks = iter(names)

    async def seen(*_):
        return next(looks)

    monkeypatch.setattr("qwenfall.brain.loop.open_chat", seen)
    asyncio.run(brain.run(task))
    return [c.raw for c in brain._ran], [c["messages"][1].content for c in provider.calls]


CLICK = 'click {"point_2d": [100, 200], "label": "Sarah Kim"}\n'
SEND = 'type "I am home"\npress return\n'


def test_nothing_is_sent_before_the_chat_is_seen_open(monkeypatch):
    # The click was aimed before Messages opened; the message would have gone to whoever's chat was open.
    ran, _ = messages(['open "Messages"\n' + CLICK + SEND, 'done "ok"\n'], ["United Airlines"] * 4, monkeypatch)
    assert [r for r in ran if r.startswith(("type", "press"))] == []


def test_after_the_click_the_chat_is_checked_and_then_it_goes(monkeypatch):
    ran, _ = messages([CLICK + SEND, SEND, 'done "ok"\n'], ["Sarah Kim"], monkeypatch)
    assert [r.split()[0] for r in ran] == ["click", "type", "press"]


def test_a_click_that_opened_another_chat_sends_nothing(monkeypatch):
    ran, told = messages([CLICK, SEND, SEND, 'done "ok"\n'], ["Mom"] * 6, monkeypatch)
    assert [r.split()[0] for r in ran] == ["click"] and "did not open Sarah's conversation" in told[1]


def test_the_finished_message_is_kept_for_the_right_chat(monkeypatch):
    _, told = messages(['open "Messages"\n' + CLICK + SEND, 'done "ok"\n'], ["Sarah Kim"], monkeypatch)
    assert "Sarah's conversation is open now" in told[1] and 'type "I am home"' in told[1]


WANTS = "Can you look at what Jordan wants in my messages and then send him what he wants?"
SEARCH = 'open "https://www.google.com/search?q=three+places"\n'
TO_JORDAN = 'click {"point_2d": [100, 200], "label": "Jordan Miles Reed"}\n'


def facts(
    script,
    monkeypatch,
    names=("Jordan Miles Reed",) * 6,
    app="Finder",
    want="three good places in New Jersey",
    reply="Razza, Faubourg and The Frog.",
):
    """A run of WANTS, with what the looks at the screen find; the app in front follows the `open` lines."""
    brain, provider, _, _ = _live(script, platform="macos", early_done_threshold=None, verify_done=False, max_turns=8)
    _screen_moves_after_each_action(brain)
    provider.brief = True
    looks = iter(names)

    def front():
        opened = [c.args["text"] for c in brain._ran if c.verb == "open"]
        return app if not opened else "Safari" if "http" in opened[-1] else opened[-1]

    async def seen(*_):
        return next(looks)

    async def wanted(*_):
        return want

    async def written(*_):
        return reply

    async def loaded(*_):
        return None

    monkeypatch.setattr(brain, "frontmost_app", front)
    monkeypatch.setattr(brain, "_page_shows", loaded)
    monkeypatch.setattr("qwenfall.brain.loop.blank_page", lambda *_: False)
    monkeypatch.setattr("qwenfall.brain.loop.open_chat", seen)
    monkeypatch.setattr("qwenfall.brain.loop.what_they_want", wanted)
    monkeypatch.setattr("qwenfall.brain.loop.reply_from_page", written)
    asyncio.run(brain.run(WANTS))
    return [c.raw for c in brain._ran], [c["messages"][1].content for c in provider.calls]


def test_the_message_is_written_from_the_page_not_from_memory(monkeypatch):
    # It opened Messages again and made up three restaurants.
    made_up = 'open "Messages"\ntype "Try The French Laundry in Princeton."\npress return\n'
    send = 'type "Razza, Faubourg and The Frog."\npress return\n'
    ran, told = facts(['open "Messages"\n', TO_JORDAN, SEARCH, made_up, send, 'done "ok"\n'], monkeypatch)
    assert not any("French Laundry" in r for r in ran)
    assert "three+good+places+in+New+Jersey" in told[2]  # the whole request, not the cut-off line in the list
    assert "is ready" in told[3] and "Razza, Faubourg" in told[4]
    assert [r.split()[0] for r in ran[-2:]] == ["type", "press"]


def test_nothing_is_searched_before_the_message_was_read(monkeypatch):
    ran, told = facts([SEARCH, TO_JORDAN, 'done "ok"\n'], monkeypatch, names=["Mom", "Mom", "Mom"], app="Messages")
    assert not any("google" in r for r in ran) and "cuts Jordan's message off" in told[1]


def test_a_chat_that_is_open_already_needs_no_click(monkeypatch):
    ran, told = facts([SEARCH, 'done "ok"\n'], monkeypatch, app="Messages")
    assert any("google" in r for r in ran) and "Jordan asks for: three good places" in told[0]


def test_a_look_up_is_answered_from_the_page(monkeypatch):
    # It answered with the course numbers of its own search words (ECE 200, CS 101).
    task = "Those aren't exact numbers. Can you look up those classes and find me those numbers?"
    line = 'answer "CS 25200 and ECE 20002."\ndone "answered"\n'
    brain, provider, _, _ = _live([SEARCH, line], platform="macos", early_done_threshold=None, verify_done=False)
    _screen_moves_after_each_action(brain)
    provider.brief = True

    async def says(*_):
        return "CS 25200 and ECE 20002."

    async def loaded(*_):
        return None

    monkeypatch.setattr(brain, "frontmost_app", lambda: "Safari" if brain._links else "Finder")
    monkeypatch.setattr(brain, "_page_shows", loaded)
    monkeypatch.setattr("qwenfall.brain.loop.blank_page", lambda *_: False)
    monkeypatch.setattr("qwenfall.brain.loop.answer_from_page", says)
    assert asyncio.run(brain.run(task)).status == "done"
    assert brain.answer == "CS 25200 and ECE 20002."
    assert "The page answers it" in provider.calls[1]["messages"][1].content


def test_the_solver_gets_the_whole_picture(monkeypatch):
    # Shrunk like the planner's, the small print of a problem was read wrong.
    from qwenfall.providers.openai_compatible import LOOK_PIXELS

    made = asyncio.run(solver._one(Config(), "lmstudio:qwen3.5:9b"))
    assert made.look_pixels == LOOK_PIXELS  # only models in Ollama are sent smaller ones at all

    async def level(*_):
        return "", True

    monkeypatch.setattr(solver, "_shown", level)
    monkeypatch.setattr(solver, "_ollama_api", lambda _: None)
    assert asyncio.run(solver._one(Config(), "ollama:qwen3.5:9b")).look_pixels > 1280 * 831


def test_who_has_the_request():
    assert asks_us(WANTS) and asks_us("Jordan just sent me a message, answer him")
    assert not asks_us("message Sarah that dinner is at 7") and not asks_us("look up the weather and text it to Sarah")


def test_a_copied_name_ends_the_task(monkeypatch):
    # It looked again and made a second, empty note.
    task = "Can you copy the file's name and put it in a note."
    assert only_copies(task) and not only_copies("copy that name into a note and then email it to Bob")
    line = 'open "Notes"\npress cmd+n\ntype "20260329_FX30.MP4"\n'
    brain, provider, _, _ = _live([line, line], platform="macos", early_done_threshold=None, verify_done=False)
    _screen_moves_after_each_action(brain)
    provider.brief = True

    async def shown(*_):
        return "20260329_FX30.MP4"

    monkeypatch.setattr("qwenfall.brain.loop.text_to_copy", shown)
    result = asyncio.run(brain.run(task))
    assert result.status == "done" and len(provider.calls) == 1
    assert [c.raw.split()[0] for c in brain._ran] == ["open", "press", "type"]


def session(**kw):
    return Session(Config(provider="fake", decider="fake", stt="fake", **kw))


def test_a_spoken_yes_or_the_same_words_answer_the_question():
    async def run(text):
        s = session()
        future = s.pending["k"] = asyncio.get_running_loop().create_future()
        s.asking = ("k", "Quit Messages.")
        return s.answers_question(text), future.result() if future.done() else None

    for text in ("Yeah.", "Yes, please.", "quit messages"):
        assert asyncio.run(run(text)) == (True, True)
    assert asyncio.run(run("No.")) == (True, False)
    assert asyncio.run(run("Open Notes")) == (False, None)


def test_no_question_no_answer():
    assert not session().answers_question("yes")


def test_a_line_without_a_command_id_is_not_reported():
    # "Task failed: KeyError: 'cmd_id'"
    s = session()
    b = s.brain()
    sent = []
    b.report = lambda t: sent.append(t) or asyncio.sleep(0)
    held_back = SimpleNamespace(app_response_t=1.0, feedback_t=None, extra={})
    ran = SimpleNamespace(app_response_t=1.0, feedback_t=None, extra={"cmd_id": "c_1"})
    b.timings = [held_back, ran]
    asyncio.run(b.report_updates())
    assert sent == [ran]
