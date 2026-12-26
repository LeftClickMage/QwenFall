"""24 December: "qwenfall should read windows behind other windows too, that way it can open and modify the other
windows." What is covered cannot be read or clicked, so its window comes to the front first (fronting.py). The windows,
the companies and the people here are made up."""

import asyncio
import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from qwenfall.act.executor import ExecResult
from qwenfall.commands import parse_line
from qwenfall.brain.loop import RunResult
from brain_host import as_brain_host
from routes import route
from test_server import client, frame, send, until

from qwenfall import fronting
from qwenfall.fronting import Window
from qwenfall.wordings import without_ums


def win(i, pid, app, title, x=0, y=39, w=1800, h=1130):
    return Window(i, pid, app, title, x, y, w, h)


OPEN = [
    win(1, 1, "Zen", "Data Intern \u2014 Little Zen"),
    win(2, 1, "Zen", "Candidate Home \u2014 Little Zen"),
    win(3, 2, "Microsoft Excel", "Sam_Summer_2027_new", 901, 42, 896, 1125),
    win(4, 1, "Zen", "Data Intern at Clearwater House | Internships.com \u2014 Little Zen", 393, 567),
    win(5, 1, "Zen", "Thank you for applying \u2014 Little Zen"),
    win(6, 4, "Notes", "Groceries"),
    win(7, 5, "Messages", "Anna"),
    win(8, 6, "Safari", "Start Page"),
]


@pytest.mark.parametrize(
    ("said", "to"),
    [
        ("Bring the internships window to the front.", 4), ("go to the internships window", 4), ("open the internships.com window", 4),
        ("can you please go to my candidate home window?", 2), ("I want to see the window called candidate home", 2),
        ("pull the thank you for applying window forward", 5), ("switch to the Notes window", 6), ("bring Excel forward please", 3),
        ("bring Safari to the front", 8), ("switch to the other window", 2), ("next window", 2), ("switch windows", 2), ("the other zen window", 2),
        ("show me the window behind this one", 2), ("bring up the window behind", 2), ("let me see what's behind this window", 2),
        ("move the messages window to the front", 7), ("show the data intern window", None), ("switch to the internship window", 4),
    ],
)  # fmt: skip
def test_a_window_is_asked_for(said, to):
    want = fronting.asked(said, OPEN)
    assert want is not None and want.only and (want.window.id if want.window else None) == to


@pytest.mark.parametrize(
    ("said", "to"),
    [
        ("in the internships window, click save", 4), ("click save in the internships window", 4), ("go to the other window and click save", 2),
        ("in the excel window change cell B2 to 5", 3), ("type hello in the messages window", 7), ("what does the internships window say?", 4),
        ("copy the total from the excel window into the notes window", 3), ("put the total in the notes window, from the excel window", 3),
        ("summarize the article in the window behind this one", 2),
    ],
)  # fmt: skip
def test_work_in_a_window_begins_there(said, to):
    want = fronting.asked(said, OPEN)
    assert want is not None and not want.only and want.window.id == to


@pytest.mark.parametrize(
    "said",
    ["don't switch to the notes window", "open a new window", "scroll to the top", "go to the top of the page", "bring the volume up", "bring this window to the front",
     "close this window", "how do I switch windows", "which windows are open", "what is a window function in excel", "bring up the comments", "clean my windows",
     "write an email about the broken window in my kitchen", "copy the phone number from this page into the excel window", "take me to the top of the messages",
     "in the data intern window, click apply", "summarize this page", "switch to the banking window", "without going to the notes window, tell me the time"],
)  # fmt: skip
def test_all_else_goes_on_as_before(said):
    assert fronting.asked(said, OPEN) is None


def test_one_window_alone_is_never_meant():
    assert fronting.asked("switch to the other window", OPEN[:1]) is None and fronting.asked("switch to the other window", []) is None


def test_what_is_behind_lies_under_it():
    side = [win(1, 1, "Zen", "A", 0, 39, 900, 1130), win(2, 2, "Notes", "B", 905, 39, 890, 1130), win(3, 3, "Safari", "C")]
    assert fronting.asked("show me the window behind this one", side).window.id == 3
    assert fronting.asked("switch to the other window", side).window.id == 2


def test_what_a_model_is_told_and_what_it_names():
    told = fronting.listed(OPEN)
    assert 'open "window Zen: Candidate Home"' in told and "Microsoft Excel: Sam_Summer_2027_new" in told and "Data Intern |" not in told
    for title, to in (("Zen: Candidate Home", 2), ("Candidate Home", 2), ("candidate home \u2014 little zen", 2), ("Excel", 3), ("Messages: Anna", 7)):
        assert fronting.named(title, OPEN).id == to, title
    assert fronting.titled("candidate home", OPEN).id == 2 and fronting.titled("Candidate", OPEN) is None and fronting.titled("Notes", OPEN) is None
    assert fronting.named("Banking", OPEN) is None and fronting.listed(OPEN[:1]) == ""
    # A model that is not on this Mac hears only of those that the task may mean.
    assert "Anna" not in fronting.listed(OPEN, "copy the total from the Excel window") and "Excel" in fronting.listed(OPEN, "copy the total from the Excel window")


def test_the_process_that_does_it(monkeypatch):
    ran, says = [], [{"ok": True, "say": "Brought it"}]

    def run(args, **_kw):
        ran.append(args[1:])
        return SimpleNamespace(stdout=json.dumps(says[-1]) if says[-1] else "", returncode=0)

    monkeypatch.setattr(fronting.subprocess, "run", run)
    assert fronting.change(OPEN[1]) == "Brought it" and ran[-1][:2] == ["-m", "qwenfall.fronting"] and Window(**json.loads(ran[-1][2])) == OPEN[1]
    for bad, words in (({"ok": False, "say": "not there any more"}, "not there"), (None, "did not come")):
        says.append(bad)
        with pytest.raises(fronting.PlacingError, match=words):
            fronting.change(OPEN[1])


@pytest.fixture
def desk(monkeypatch):
    """Windows that change places when one is brought forward."""
    here, did = list(OPEN), []

    def change(w):
        did.append(w.id)
        here.remove(w)
        here.insert(0, w)
        return f"Brought {w.called} to the front"

    monkeypatch.setattr("qwenfall.server.session.sys.platform", "darwin")
    monkeypatch.setattr(fronting, "windows", lambda: list(here))
    monkeypatch.setattr(fronting, "change", change)
    return did


@pytest.mark.parametrize(("mode", "brings"), [("drive", [4]), ("dry-run", []), ("background", [4])])
def test_in_a_session(desk, mode, brings):
    async def go():
        async with client(mode, platform="macos", drive_consent=True) as (ws, s):
            await send(ws, "input.text.append", text="Bring the internships window to the front.")
            done = await until(ws, "task.updated", state="done")
            await asyncio.wait_for(s.job, 3)
            return done["summary"]

    said = asyncio.run(go())
    assert desk == brings and re.search("Brought Data Intern at Clearwater" if brings else "Dry run", said)


def test_one_in_front_stays(desk):
    async def go():
        async with client("drive", platform="macos", drive_consent=True) as (ws, _s):
            await send(ws, "input.text.append", text="go to the data intern window")
            return (await until(ws, "task.updated", state="done"))["summary"]

    assert "in front already" in asyncio.run(go()) and desk == []


def test_in_private_mode_only_the_shared_app(desk):
    s = SimpleNamespace(local=False, platform="macos", target_app="Zen")
    from qwenfall.server.session import Session

    assert {w.app for w in Session.windows_open(s)} == {"Zen"}


@pytest.mark.parametrize(
    ("said", "first"),
    [("In the internships window, click Save.", [4]), ("Copy the total from the Excel window into the Notes window.", [3]), ("Which of my windows is about boats?", [])],
)
def test_a_task_begins_in_its_window_and_the_model_can_go_to_another(desk, monkeypatch, said, first):
    """The window comes forward before the first picture is read; `open "window ..."` never reaches the app."""
    as_brain_host(monkeypatch, "macos")
    seen = {}

    async def run(self, task):
        seen.update(task=task, hints=list(self.hints), ran=list(self.confirmed), logged=[h for h in self.hints if h not in self.private_hints])
        picture = self.ring.newest()
        seen["went"] = await self.executor.execute(parse_line('open "window Notes: Groceries"', width=128, height=96), picture)
        return RunResult("done", "ok")

    monkeypatch.setattr("qwenfall.brain.loop.Brain.run", run)
    monkeypatch.setattr("qwenfall.server.session.scripted", lambda *_: False)

    async def go():
        async with client("drive", platform="macos", drive_consent=True) as (ws, s):
            sink = asyncio.create_task(pictures(ws))
            await send(ws, "input.text.append", text=said)
            await until(ws, "task.updated", state="done")
            await asyncio.wait_for(s.job, 3)
            sink.cancel()

    asyncio.run(go())
    assert desk == [*first, 6] and isinstance(seen["went"], ExecResult) and seen["went"].error is None and seen["went"].opened_app == "Notes"
    assert any('open "window ' in h for h in seen["hints"]) and not any("Groceries" in h for h in seen["logged"])
    assert bool(first) == any("is in front now" in h for h in seen["hints"]) and len(seen["ran"]) == len(first)


GITHUB = "Can you go to github.com, find my GitHub URL, and then paste it into the internship application."


@pytest.mark.parametrize(
    ("said", "yes"),
    [(GITHUB, True), ("grab my LinkedIn URL and drop it in the application form", True), ("copy the total and paste it into the Excel sheet", True), ("go back to the application", True),
     ("look up the opening hours and write them in my note", True), ("go to github.com", False), ("fill in this form", False), ("open Word and put it on the right side", False),
     ("go back to the previous page", False), ("go back to the beginning", False), ("type hello", False), ("write an email to Anna", False), ("apply to this internship with simplify", False)],
)  # fmt: skip
def test_what_goes_from_one_place_to_another(said, yes):
    assert fronting.carries(said) is yes


JOBS = [win(1, 1, "Zen", "sam-rivers (Sam Rivers) \u00b7 GitHub"), win(2, 6, "Code", "Job application form notes"), win(3, 1, "Zen", "Data Research Intern (Summer '27) @ Clearwater \u2014 Little Zen"), win(4, 4, "Notes", "Groceries")]


def test_the_window_of_the_application():
    """25 December: it stood behind the new tab, nobody told the model, and the web was searched for "internship application form"."""
    assert fronting.application(JOBS).id == 3  # not the notes about it
    two = [*JOBS, win(5, 1, "Zen", "Design Intern @ Harbor")]
    assert fronting.application(two) is None and fronting.application(two, two[4]).id == 5
    assert fronting.application(two, win(5, 1, "Zen", "Another page")) is None  # another tab stands there now
    told = fronting.listed(JOBS, near=GITHUB, applying=JOBS[2])
    assert "is open already, in this window: Zen: Data Research Intern" in told and 'first: open "window Zen: Data Research Intern' in told and "In front now: Zen: sam-rivers" in told
    assert "open already" not in fronting.listed(JOBS, near="copy the total and paste it into the Excel sheet", applying=JOBS[2])
    far = fronting.listed(JOBS, GITHUB, near=GITHUB, applying=JOBS[2])  # a model that is not on this Mac
    assert "Data Research Intern" in far and "Groceries" not in far


def test_in_a_session_return_never_sends_the_application(monkeypatch):
    as_brain_host(monkeypatch, "macos")
    here, went = list(JOBS), []

    def change(w):
        here.remove(w)
        here.insert(0, w)
        return "Brought it"

    monkeypatch.setattr("qwenfall.server.session.sys.platform", "darwin")
    monkeypatch.setattr(fronting, "windows", lambda: list(here))
    monkeypatch.setattr(fronting, "change", change)
    seen = {}

    async def run(self, _task):
        seen["hints"] = " ".join(self.hints)
        s = self.executor.s
        picture = self.ring.newest()
        went.append(s.would_send())  # on the page of GitHub Return is free
        await self.executor.execute(parse_line('open "window Zen: Data Research Intern (Summer \'27) @ Clearwater"', width=128, height=96), picture)
        went.append(s.would_send())
        serial = s.serial
        for line in ("press return", "press cmd+return"):
            res = await self.executor.execute(parse_line(line, width=128, height=96), picture)
            went.append(res.error is None and s.serial == serial)
        return RunResult("done", "ok")

    monkeypatch.setattr("qwenfall.brain.loop.Brain.run", run)
    monkeypatch.setattr("qwenfall.server.session.scripted", lambda *_: False)

    async def go():
        async with client("drive", platform="macos", drive_consent=True) as (ws, s):
            sink = asyncio.create_task(pictures(ws))
            await send(ws, "input.text.append", text=GITHUB)
            await until(ws, "task.updated", state="done")
            await asyncio.wait_for(s.job, 3)
            sink.cancel()

    asyncio.run(go())
    assert "is open already, in this window: Zen: Data Research Intern" in seen["hints"]
    assert went == [False, True, True, True] and here[0].id == 3


async def pictures(ws):
    for seq in range(18, 80):
        await asyncio.sleep(0.05)
        await ws.send(frame(seq))
        await send(ws, "media.frame.meta", seq=seq, display=7)


# By a local model (gemma4:26b), for two made-up desks: "want" is the window that comes forward, "only" that this is all
# that is asked for; without them, something else is asked.
WORDINGS = [json.loads(line) for line in (Path(__file__).parent / "data" / "front_wordings.jsonl").read_text().splitlines()]
DESKS = {
    "a": [("Terminal", "sam"), ("Zen", "Data Intern - Clearwater House"), ("Zen", "Candidate Home"), ("Zen", "Internships.com"), ("Zen", "Thank you for applying"), ("Microsoft Excel", "Summer 2027 list"),
          ("Notes", "Groceries"), ("Messages", "Anna"), ("Safari", "Start Page"), ("Photos", "Library"), ("Preview", "Lease agreement.pdf"), ("Google Chrome", "History essay - Google Docs")],
    "b": [("Terminal", "sam"), ("Safari", "Lab schedule"), ("Safari", "Campus map"), ("Microsoft Word", "Physics report"), ("Numbers", "Budget"), ("Notes", "Packing list"), ("Messages", "Tom"),
          ("Google Chrome", "Flight confirmation"), ("Preview", "Syllabus.pdf"), ("Calendar", "Calendar"), ("Spotify", "Spotify Premium"), ("Google Chrome", "Biology quiz")],
}  # fmt: skip


def test_the_wordings_of_a_local_model():
    desks = {}
    for name, rows in DESKS.items():
        apps = list(dict.fromkeys(a for a, _ in rows))
        desks[name] = [win(i, apps.index(a), a, t) for i, (a, t) in enumerate(rows)]
    wrong = []
    for w in WORDINGS:
        got = fronting.asked(without_ums(w["said"]), desks[w["desk"]])
        if (got and (got.window.title if got.window else "", got.only)) != ((w["want"], w["only"]) if "want" in w else None):
            wrong.append((w["said"], got))
    assert len(WORDINGS) > 1500 and not wrong


@pytest.mark.parametrize("file", ["close", "place", "pass", "here", "float", "video", "play", "apply", "everyday", "file"])
def test_what_other_commands_know_stays_theirs(file):
    """With windows open whose names are in those requests."""
    rows = [("Zen", "Exam 2"), ("Zen", "MrBeast - YouTube"), ("Zen", "Google Gemini"), ("Safari", "Start Page"), ("Notes", "Notes"), ("Messages", "Anna"), ("Finder", "Downloads"), ("Photos", "Library"), ("Mail", "Inbox")]
    desk = [win(i, i, a, t) for i, (a, t) in enumerate(rows)]
    said = [(d := json.loads(line)).get("said") or d.get("text") or d.get("q") for line in (Path(__file__).parent / "data" / f"{file}_wordings.jsonl").read_text().splitlines()]
    taken = [x for x in dict.fromkeys(said) if fronting.asked(without_ums(x), desk) is not None and route(without_ums(x), app="Zen") is None]
    assert len(said) > 200 and len(taken) <= 2, taken


@pytest.mark.parametrize("said", ["get rid of the window behind this one", "close the other window", "start it back up", "go back to the top in Safari", "slide the Safari window to the side", "go to gemini.google.com and ask for a poem"])
def test_no_wish_to_see_a_window(said):
    rows = [("Zen", "Exam 2"), ("Zen", "Google Gemini"), ("Safari", "Start Page")]
    assert fronting.asked(said, [win(i, i, a, t) for i, (a, t) in enumerate(rows)]) is None
