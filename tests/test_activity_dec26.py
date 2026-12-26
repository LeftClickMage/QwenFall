"""26 December, the owner: "instead of just three ..., it actually says what it is working on". The brain sends the words
as `detail` of computer.label.updated (activity.py, Session.label and Session.doing)."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from qwenfall import activity, instant
from qwenfall.commands import parse_line
from qwenfall.config import Config
from qwenfall.providers.fake import FakeProvider
from qwenfall.server.dispatch import WireSink
from qwenfall.server.session import Session
from test_server import ack, client, send

SECRET = "hunter2-Correct-Horse"


def words(line, app=None, **args):
    cmd = parse_line(line, width=1000, height=800)
    cmd.args.update(args)
    return activity.for_command(cmd, app)


@pytest.mark.parametrize(("line", "says"), [
    ('open "YouTube"', "Opening YouTube"),
    ('open "https://www.youtube.com"', "Opening YouTube"),
    ('open "https://www.youtube.com/watch?v=abc"', "Opening YouTube"),
    ('open "youtube.com"', "Opening YouTube"),
    ('open "https://www.linkedin.com/jobs/view/1"', "Opening LinkedIn"),
    ('open "https://mail.google.com/mail/u/0/"', "Opening Gmail"),
    ('open "https://docs.google.com/document/d/1"', "Opening Google Docs"),
    ('open "https://www.nytimes.com/2026/12/26/lamps.html?token=1"', "Opening nytimes.com"),
    ('open "https://en.wikipedia.org/wiki/Moss"', "Opening Wikipedia"),
    ('open "https://www.google.com/search?q=harbor+seals"', "Searching Google for harbor seals"),
    ('open "https://www.youtube.com/results?search_query=frogs"', "Searching YouTube for frogs"),
    ('open "window Candidate Home"', "Switching to Candidate Home"),
    ('open "~/Documents/My Plan.docx"', "Opening My Plan.docx"),
    ('click 10 20 "Play"', "Clicking \u201cPlay\u201d"),
    ("click 10 20", "Clicking"),
    ("scroll 10 20 0 300", "Scrolling"),
    ("press cmd+t", "Opening a new tab"),
    ("press tab", "Pressing a key"),
    ('quit "Notes"', "Quitting Notes"),
    ("wait 300", ""), ("move 10 20", ""), ('note "saw it"', ""), ('say "Hello"', ""), ('done "ready"', ""),
])  # fmt: skip
def test_what_a_line_does(line, says):
    assert words(line) == says


def test_keys_and_typing_go_by_the_app():
    assert words("press cmd+n", "Notes") == "Making a new note" and words("press cmd+n", "Zen") == "Making a new window"
    assert words('type "hello"', "Notes") == "Typing into Notes" and words('type "hello"') == "Typing"


def test_an_element_is_named_and_what_goes_into_it_is_not():
    for verb, says in (("el_type", "Typing into \u201cPassword\u201d"), ("el_press", "Clicking \u201cPassword\u201d")):
        cmd = SimpleNamespace(verb=verb, args={"element": {"role": "AXTextField", "title": "Password", "value": SECRET}, "text": SECRET})
        assert activity.for_command(cmd) == says


def test_long_words_are_cut_after_a_word():
    for line in ('click 1 1 "Continue without a cover letter and accept all of the changes"', 'open "https://www.google.com/search?q=what+is+the+best+way+to+grow+moss+in+a+lamp"', f'open "{"x" * 90}"'):
        said = words(line)
        assert len(said) <= activity.LONGEST and "\u2026" in said and said.count("\u201c") == said.count("\u201d"), said


def test_every_video_command_and_kind_has_words():
    for kind in instant._VIDEO_KEYS:
        assert activity.for_intent(instant.Intent("video", text=kind)) != "Working on the video", kind
    assert activity.for_intent(instant.match("open the YouTube tab in Zen", platform="macos", app="Zen")) == "Opening YouTube"
    assert activity.for_intent(instant.Intent("type", text=SECRET)) == "Typing"
    assert activity.for_intent(instant.Intent("new", text="Notes", keys=("cmd", "n"))) == "Making a new note"


# ------------------------------------------------------------------ what goes out
def told(*steps, status="Listening"):
    """The payloads of the label events of these calls on a session."""

    async def go():
        s = Session(Config(decider="fake"))
        s.emit, s.status = AsyncMock(), status
        for step in steps:
            if (made := step(s)) is not None:
                await made
        out = [c.kwargs for c in s.emit.await_args_list if c.args == ("computer.label.updated",)]
        await s.close()
        return out

    return asyncio.run(go())


def test_it_is_told_once_and_ends_with_the_task():
    got = told(
        lambda s: s.label("Thinking"), lambda s: s.doing("Opening YouTube"), lambda s: s.doing("Opening YouTube"), lambda s: s.label("Working"),
        lambda s: s.label("Working"), lambda s: s.label("Listening"), lambda s: s.doing("Too late"), lambda s: s.label("Thinking"),
    )  # fmt: skip
    assert got == [
        {"label": "Thinking"}, {"label": "Thinking", "detail": "Opening YouTube"}, {"label": "Working", "detail": "Opening YouTube"},
        {"label": "Listening"}, {"label": "Thinking"},
    ]  # fmt: skip


def test_labels_of_their_own_stay_and_are_not_lost():
    got = told(lambda s: s.label("Working"), lambda s: s.label("Reading 1 of 8"), lambda s: s.label("Working"), lambda s: s.doing("Writing the abstract"))
    assert got == [{"label": "Working"}, {"label": "Reading 1 of 8"}, {"label": "Working", "detail": "Reading 1 of 8"}, {"label": "Working", "detail": "Writing the abstract"}]


def sink(line, brain_stage="", stage="", was="", to_address=False):
    s = SimpleNamespace(state={"frontmost_app": "Zen"}, clock=None, planning=SimpleNamespace(stage_doing=brain_stage), stage_doing=stage, activity=was)
    w = WireSink(s)
    w.to_an_address = to_address
    w.tells(parse_line(line, width=1000, height=800))
    return s.activity


def test_a_stage_wins_over_the_lines_in_it():
    assert sink('type "x"') == "Typing into Zen" and sink("wait 100", was="Scrolling") == "Scrolling"
    assert sink('type "x"', brain_stage="Filling in the form", was="Filling in the form") == "Filling in the form"
    assert sink("press space", stage="Pausing the video", was="Pausing the video") == "Pausing the video"
    assert sink('type "youtube.com"', to_address=True, was="Opening YouTube") == "Opening YouTube"


def heard(text, monkeypatch, *turns, front="Notes"):
    """(everything the app was told as it is on the wire, the words of the labels) for a request to a planner that says `turns`."""

    class Planner(FakeProvider):
        n = 0

        async def stream(self, *a, **kw):
            Planner.n += 1
            yield turns[min(Planner.n, len(turns)) - 1]

    monkeypatch.setattr("qwenfall.server.session.get_provider", lambda *_: Planner())
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")

    async def go():
        labels = []
        async with client("drive", drive_consent=True) as (ws, s):
            s.confirmations, s.cfg.provider = False, "openrouter:test/planner"
            await send(ws, "client.state", drive_consent=True, frontmost_app=front)
            await send(ws, "input.text.append", text=text)
            async with asyncio.timeout(8):
                while not labels or labels[-1]["label"] != "Listening":
                    e = json.loads(await ws.recv())
                    if e["type"] == "computer.commands":
                        for c in e["data"]["cmds"]:
                            await ack(ws, c)
                    elif e["type"] == "computer.label.updated":
                        labels.append(e["data"])
        return labels

    return asyncio.run(go())


def test_a_planned_task_says_its_steps_and_never_what_it_types(monkeypatch):
    labels = heard("do the thing", monkeypatch, f'press cmd+n\ntype "{SECRET}"\ndone "ok"')
    said = [x.get("detail", "") for x in labels]
    assert labels[0] == {"label": "Thinking", "detail": activity.BEGIN} and labels[-1] == {"label": "Listening"}
    assert "Making a new note" in said and "Typing into Notes" in said and SECRET not in json.dumps(labels)
    assert all(a != b for a, b in zip(labels, labels[1:], strict=False))


def test_an_instant_command_is_one_thing(monkeypatch):
    labels = heard("open youtube", monkeypatch, 'done "x"', front="Zen")
    assert {x.get("detail") for x in labels[:-1]} == {"Opening YouTube"} and labels[-1] == {"label": "Listening"}
