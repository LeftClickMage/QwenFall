"""26 December: a whole paper request, from the owner's words to the document, in a scripted session. No real app, no real
model and no real Documents folder: the pages are made up, `osascript` and `open` are only written down."""

import asyncio
import json
import subprocess
import zipfile
from types import SimpleNamespace

import pytest
from brain_host import as_brain_host
from test_research_paper_dec26 import Model, pages
from test_server import ack, client, send

from tantis.brain import research_paper as rp
from tantis.brain.loop import Brain, RunResult
from tantis.providers.fake import FakeProvider


def ask(monkeypatch, tmp_path, said, topic="", word=True):
    """Returns the Mac programs that were asked for, the lines sent to the Mac, all events, the paper's work and the released models."""
    as_brain_host(monkeypatch, "macos")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")  # no real key: a task's start checks that one is set
    planner = FakeProvider(script=['done "The planner had it"'])
    planner.brief = True
    monkeypatch.setattr("tantis.server.session.get_provider", lambda *_: planner)

    async def make(cfg, eyes=None):
        return Model() if cfg.solver == rp.SOLVER else None

    monkeypatch.setattr("tantis.server.session.solver.make", make)
    ran, lines, events, works, released = [], [], [], [], []

    def run(args, **_):
        ran.append(args)
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(rp, "subprocess", SimpleNamespace(run=run, TimeoutExpired=subprocess.TimeoutExpired))
    monkeypatch.setattr(rp, "sys", SimpleNamespace(platform="darwin"))
    monkeypatch.setattr("tantis.brain.destination.installed", lambda: {"microsoft word": "/x", "word": "/x", "notes": "/y"} if word else {"notes": "/y"})
    monkeypatch.setattr(rp, "Path", SimpleNamespace(home=lambda: tmp_path))
    (tmp_path / "Documents").mkdir()

    async def read_pages(self, task):  # stands in for the browser
        works.append(self.paper)
        self.paper.read = pages()
        return RunResult("done", summary="Read the pages")

    monkeypatch.setattr(Brain, "run", read_pages)

    async def talk():
        async with client("drive", platform="macos", drive_consent=True, confirmations=False) as (ws, s):
            s.cfg.provider = "openrouter:test/planner"  # the scripted one may not drive
            s.release_solver = lambda *spec: released.append(spec)
            if topic:
                s.last_topic = (s.clock.now(), topic)
            await send(ws, "input.text.append", text=said)
            async with asyncio.timeout(60):
                while True:
                    event = json.loads(await ws.recv())
                    events.append(event)
                    if event["type"] == "computer.commands":
                        for c in event["data"]["cmds"]:
                            lines.append(c["line"])
                            await ack(ws, c)
                    elif event["type"] == "task.updated" and event["data"].get("state") in ("done", "failed", "stopped", "cancelled", "error"):
                        return

    asyncio.run(talk())
    return ran, lines, events, works, released


def ended(events):
    assert events[-1]["data"]["state"] == "done", events[-1]
    return json.dumps(events, ensure_ascii=False)


def test_a_paper_into_word(monkeypatch, tmp_path):
    ran, lines, events, works, released = ask(monkeypatch, tmp_path, "Generate a research paper on the Velora moss lamp in Word")
    said = ended(events)
    assert "velora moss lamp" in works[0].subject.lower() and works[0].app == "Word"
    [file] = (tmp_path / "Documents").glob("*.docx")
    assert ran == [["/usr/bin/open", "-b", "com.microsoft.Word", str(file)]]
    text = zipfile.ZipFile(file).read("word/document.xml").decode()
    assert "The Moss Lamp in Daily Use" in text and "References" in text and "https://site0.example/lamp" in text and len(text.split()) > rp.SHORTEST
    assert "open in Microsoft Word" in said and (rp.SOLVER,) in released
    assert not [x for x in lines if x.startswith(("type", "press", "click"))]  # the user can go on working


@pytest.mark.parametrize(("said", "topic"), [
    ("Generate a research paper on the Velora moss lamp", ""),
    ("Generate a research paper on this topic", "the Velora moss lamp"),
])  # fmt: skip
def test_without_a_place_it_is_a_note(monkeypatch, tmp_path, said, topic):
    ran, lines, events, works, released = ask(monkeypatch, tmp_path, said, topic, word=False)  # and no browser for Google Docs
    told = ended(events)
    assert "velora moss lamp" in works[0].subject.lower()
    [[program, _, script, html]] = ran
    assert program == "/usr/bin/osascript" and "make new note" in script
    assert html.startswith("<h1>The Moss Lamp in Daily Use</h1>") and "https://site0.example/lamp" in html and len(html.split()) > rp.SHORTEST
    assert "in a new note" in told and (rp.SOLVER,) in released and not list((tmp_path / "Documents").iterdir())
    assert not [x for x in lines if x.startswith(("type", "press", "click"))]


def test_why_there_is_no_document_can_be_read(monkeypatch, tmp_path):
    """28 December: "nothing happened". The bubble has room for four words of an error; what is said stays."""
    why = "I read 8 pages, but they did not give enough for a summary."

    async def nothing(*_a, **_k):
        raise rp.PaperError(why)

    monkeypatch.setattr(rp, "finish", nothing)
    _, _, events, _, _ = ask(monkeypatch, tmp_path, "Generate a research paper on the Velora moss lamp in Word")
    assert [e["data"]["text"] for e in events if e["type"] == "say"][-1] == why and events[-1]["data"]["state"] == "stopped"
