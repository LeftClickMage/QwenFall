"""What reading the whole app found on 29 December: crashes and commands that never ran."""

import asyncio
import json
import subprocess
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from tantis import files, instant
from tantis.audio.utterance import heard_once
from tantis.brain import exam, steps, text_lists
from tantis.server import Hub
from tantis.server.session import Session

SHOW = files.show_in_finder  # conftest.py takes it away from every test


def test_delete_my_comment_that_says_does_not_crash():
    m = steps._COMMENT_SAYS.search("delete my comment that says great video")
    assert m and m["text"] == "great video"
    assert steps._SAYS.match("Happy Birthday")  # the other one: where a message begins


def test_an_empty_field_of_the_model_is_no_chat():
    said = exam.in_known_words("solve all of these and submit them", "all | yes | pick | ")
    assert "using" not in said


@pytest.mark.parametrize("said", ["what is 2 plus 2 plus 2", "what is five times five times five", "Book a flight to New York New York"])
def test_what_is_meant_twice_stays(said):
    assert heard_once(said) == said


def test_what_was_said_twice_by_accident_goes():
    assert heard_once("Pull up the pull up the correct video") == "Pull up the correct video"


@pytest.mark.parametrize("said", ["bring that up", "bring it up", "put that down", "put it down", "bring this up please"])
def test_bring_that_up_is_not_the_volume(said):
    i = instant.match(said, platform="macos", app="Zen")
    assert i is None or i.kind != "volume"


@pytest.mark.parametrize("said", ["turn it up", "turn that down a bit", "bring the volume up", "bring it down to 20 percent", "make it louder"])
def test_the_volume_is_still_heard(said):
    assert instant.match(said, platform="macos", app="Zen").kind == "volume"


def test_a_long_list_is_checked_quickly():
    names = [f"Company number {i} of many" for i in range(260)]
    html = "<html><body>" + "".join(f"<p>In the year {i % 40} we saw {n} there again</p>" for i, n in enumerate(names * 8)) + "</body></html>"
    page = text_lists.read(html, "https://example.org/")
    t = time.perf_counter()
    found = text_lists.checked("\n".join(names), page, ())
    assert len(found) == 260 and time.perf_counter() - t < 1.5


def test_finder_that_does_not_answer_is_said(monkeypatch, tmp_path):
    def never(*a, **k):
        raise subprocess.TimeoutExpired("open", 20)

    monkeypatch.setattr(files.sys, "platform", "darwin")
    monkeypatch.setattr(files.subprocess, "run", never)
    with pytest.raises(files.FilesError, match="did not answer"):
        SHOW([tmp_path])


def test_what_is_typed_may_ask_the_app(monkeypatch):
    """ "play video", typed: whether there is a player is asked of the app, whose answer comes in by the same loop."""
    heard = []

    class Socket:
        request = SimpleNamespace(path="/v1/session")

        def __init__(self):
            self.q = asyncio.Queue()

        async def recv(self):
            return json.dumps({"type": "session.create", "data": {}})

        def __aiter__(self):
            return self

        async def __anext__(self):
            if (m := await self.q.get()) is None:
                raise StopAsyncIteration
            return m

        async def close(self, *a):
            pass

    class Asks:
        def __init__(self, cfg, ws):
            self.answered = asyncio.Event()

        async def create(self, data):
            pass

        async def receive(self, msg):
            kind = json.loads(msg)["type"]
            if kind == "input.text.append":
                async with asyncio.timeout(1):
                    await self.answered.wait()
                heard.append(json.loads(msg)["data"]["text"])
            elif kind == "ax.result":
                self.answered.set()

        async def emit(self, *a, **k):
            heard.append(k)

        async def close(self):
            pass

    monkeypatch.setattr("tantis.server.Session", Asks)
    monkeypatch.setattr("tantis.server.chore", SimpleNamespace(arrived=lambda s: None))

    async def go():
        ws = Socket()
        run = asyncio.create_task(Hub(None).websocket(ws))
        for m in ({"type": "input.text.append", "data": {"text": "play video"}}, {"type": "ax.result", "data": {}}, {"type": "input.text.append", "data": {"text": "second"}}):
            await ws.q.put(json.dumps(m))
        await asyncio.sleep(0.05)
        await ws.q.put(None)
        await run

    asyncio.run(go())
    assert heard == ["play video", "second"]


def test_a_job_that_breaks_says_so():
    """The bubble stayed on "Thinking" for good."""
    said = []

    async def go():
        s = Session.__new__(Session)
        s.current, s.stopping = 7, False
        s.tasks = SimpleNamespace(get=lambda k: SimpleNamespace(id=k), done=lambda k: said.append(("done", k)))

        async def crashed(t, exc):
            said.append((t.id, str(exc)))

        async def quiet(*a):
            said.append(a)

        s.task_crashed, s.publish_tasks, s.label = crashed, quiet, quiet

        async def broken():
            raise IndexError("no such group")

        s.job = asyncio.create_task(broken())
        await asyncio.sleep(0.02)
        assert s.current is None

    asyncio.run(go())
    assert said == [(7, "no such group"), ("done", 7), (), ("Listening",)]


def test_the_open_tab_is_shown_and_not_opened_again():
    """ "Open the YouTube tab in Zen" never reached `tab_or_open`: an "open" was at hand, and it was taken first."""
    source = Path(files.__file__).with_name("server").joinpath("session.py").read_text()
    assert "if intent is not None and not behind and" in source


@pytest.mark.parametrize("address, controls, none_here", [
    ("https://duckduckgo.com/?q=seals", [{"role": "AXButton", "title": n} for n in ("Search", "Images", "Menu", "More", "Close")], True),
    ("https://example.org/", [{"role": "AXButton", "title": n} for n in ("Play", "Mute", "Menu", "More", "Close")], False),
    ("https://www.youtube.com/watch?v=abc", [{"role": "AXButton", "title": n} for n in ("Search", "Images", "Menu", "More", "Close")], False),
    ("https://example.org/", None, False),
    (None, [], False),
])
def test_mute_without_a_video_is_the_macs(address, controls, none_here, monkeypatch):
    from types import SimpleNamespace

    from tantis.server import session as module

    async def gives(value):
        return value

    monkeypatch.setattr(module.sys, "platform", "darwin")
    s = SimpleNamespace(ring=SimpleNamespace(newest=lambda: object()), capabilities={"ax.query"}, local=False, state={"frontmost_app": "Zen"}, page_address=lambda: gives(address), controls=lambda frame: gives(controls))
    assert asyncio.run(Session.no_video_here(s)) is none_here


@pytest.mark.parametrize("said", ["show me a video by Veritasium", "Look up a video by Mark Rober.", "look up a MrBeast video", "show me one of the videos from Marques Brownlee", "Show me a video from Japan"])
def test_a_video_by_somebody_is_no_search_of_the_web(said):
    """29 December: "look up a video by Veritasium" searched the web and gave an answer from memory."""
    from tantis.brain import steps, videos

    assert videos.whose_video(said) is not None and not steps.starts_with_search(said)


def test_a_question_that_names_a_video_is_looked_up():
    from tantis.brain import steps

    assert steps.starts_with_search("What is the current like count because I want to compare it to the last video?")


@pytest.mark.parametrize("said, of", [("find me pictures of lighthouses in my browser", ("pictures", "lighthouses")), ("show me photos of a seal in the browser", ("pictures", "seal")), ("find me an ARRI microfiber cloth in a new tab", ("web", "ARRI microfiber cloth")), ("find a setting in the browser", None), ("find my open tabs in the browser", None)])
def test_in_my_browser_is_where_and_no_word_of_the_search(said, of):
    from tantis.brain import lookup_asks

    assert lookup_asks.finds(said) == of


def test_a_video_by_somebody_is_not_the_window_that_is_called_so():
    """29 December: a results page of the last search was open, and it came to the front instead of a video."""
    from tantis import fronting

    open_ = [fronting.Window(1, 1, "Zen", "New Tab", 0, 0, 900, 900), fronting.Window(2, 1, "Zen", "Veritasium video at DuckDuckGo", 0, 0, 900, 900)]
    assert fronting.asked("show me a video by Veritasium", open_) is None
    assert fronting.asked("show me the Veritasium window", open_).window.id == 2


@pytest.mark.parametrize("said, moved", [
    ("rename the three lab reports to have December 22 at the end", 3), ("move the three lab reports to Homework", 3), ("move the lab reports to Homework", 3), ("move all the lab reports to Homework", 3),
    ("move both essays to Homework", 2), ("move the essays to Homework", 2), ("move 3 little pigs to Homework", 1), ("move the two lab reports to Homework", 0), ("move the lab report to Homework", 0),
])
def test_as_many_files_as_were_said(tmp_path, said, moved):
    """29 December: "the three lab reports" found three, and asked which one."""
    for folder in ("Downloads", "Documents/Homework", "Desktop"):
        (tmp_path / folder).mkdir(parents=True)
    for name in ("Lab Report 1.pdf", "Lab Report 2.pdf", "Lab Report 3.pdf", "History Essay.docx", "English Essay.docx", "3 Little Pigs.docx"):
        (tmp_path / "Downloads" / name).write_text("x")
    work = files.Files(home=tmp_path, finder=lambda script: [tmp_path.resolve() / "Downloads"])
    steps = files.file_request(said, "Finder")
    if not moved:
        with pytest.raises(files.FilesError):
            work.look_up(steps[0], False)
        return
    assert len(work.look_up(steps[0], False).moves) == moved


def test_a_sentence_is_typed_as_it_is():
    """29 December, live: "type The tide turns twice a day." went to the model and took 7 s."""
    typed = lambda said: (i := instant.match(said, platform="macos", app="TextEdit")) and i.kind == "type" and i.text  # noqa: E731
    assert typed("type The tide turns twice a day.") == "The tide turns twice a day."
    assert typed("Type hello there") == "hello there"
    assert not typed("Type the answer to question 3.") and not typed("type a paragraph about tides")
