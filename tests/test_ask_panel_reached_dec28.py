"""28 December 2026, a YouTube video in Zen, three faults: a question about the video became a hidden lookup; Ask's field
showed only its upper rim after a scroll that was a guess, was clicked there three times, and the transcript was read; and
"Use the ask panel. How much ..." went to the model, which clicked beside the panel. The videos are made up."""

import asyncio
import json
from types import SimpleNamespace

import pytest

from tantis import instant
from tantis.brain import ask_panel, lookup_asks, steps
from tantis.brain import video_asks as va
from tantis.commands import NORM1000, parse_line
from tantis.server import session as session_mod
from tantis.types import Frame
from test_hidden_lookup_dec28 import session

TITLE = "This TINY camera looks like REAL film - YouTube"
W, H = 1568, 1018


# ------------------------------------------------------------------ the words
@pytest.mark.parametrize(
    "said, question",
    [
        ("Use the ask panel. How much is this guy's rig in the video?", "How much is this guy's rig in the video"),
        ("use the ask panel to find out how much the rig is", "how much the rig is"),
        ("in the ask panel, what lens is he using", "what lens is he using"),
        ("ask the ask panel what camera this is", "what camera this is"),
        ("ask Gemini how much the rig costs", "how much the rig costs"),
        ("what camera is this, use the ask panel", "what camera is this"),
        ("How much is the rig? Type it in the ask panel", "How much is the rig"),
        ("no, use the asked panel, what lens is that", "what lens is that"),
        ("use the ask panel", ""),
        ("just use the ask panel instead", ""),
        ("open the ask panel", ""),
        ("type it in the ask panel", ""),
    ],
)
def test_the_panel_by_its_name(said, question):
    assert ask_panel.named(said) == question
    assert va.video_ask(said) is not None and instant.match(said, platform="macos", app="Zen") is None


@pytest.mark.parametrize(
    "said",
    [
        "how do I use the ask panel", "close the ask panel", "what is the ask panel", "open Gemini and ask for a recipe", "ask Gemini to write a poem",
        "Use Gemini on the right to answer the questions on the left, select, submit.", "Get Gemini in this browser.", "Open my window with Gemini.",
        "ask Nora about the panel", "open the control panel", "use the side panel", "ask me tomorrow",
    ],
)  # fmt: skip
def test_not_the_panel(said):
    assert ask_panel.named(said) is None


ABOUT = """What camera is this?|What camera is the video talking about?|How much is this guy's in the videos cost for this entire rig?|How much is the cost of the rig in the video?
Which one is the winner in this video?|how much does the rig cost|what lens is he using|who won|which one won|what's the price of the rig|how much does it weigh|does the camera shoot raw|why does he like it
is it worth it|what film stock is that|who is this guy|where was this filmed|how long does the battery last|what does she say about the sensor|can you tell me what mic he uses|what happens at the end
is the camera waterproof|what are the main points|explain what he means by dynamic range|What camera is the video talking about? Look it up online""".replace("\n", "|").split("|")
ELSEWHERE = """what's the weather today|who is the president|who's the current ceo of apple|what's the news|set a timer for five minutes|look up the tallest building|use look up to find the price of an iphone
what time is it|could you tell me what time it is|what's on my calendar|what's 5 times 7|open netflix|close this tab|turn it up|what's the capital of France|who is the mayor of Denver|is it going to rain tomorrow
what's in my downloads folder|remind me to buy milk|play the next video|what's the latest iphone|what do i do about a gas leak|how are you|where is the share button|how do i make a grilled cheese
search for cheap flights|find me a video about bread|text Nora that I'm late|did the bears win last night|what is this website about|why won't it play|how much does his rig cost, look it up online""".replace("\n", "|").split("|")


@pytest.mark.parametrize("said", ABOUT)
def test_a_question_that_may_be_about_the_video(said):
    assert ask_panel.about_shown(said, TITLE)


@pytest.mark.parametrize("said", ELSEWHERE)
def test_what_has_nothing_to_do_with_it(said):
    assert not ask_panel.about_shown(said, TITLE)


@pytest.mark.parametrize("tail", ["Look it up online", "Look it up online?", "and look it up", "Google it.", "Can you look that up online please?", "search for it online"])
def test_look_it_up_after_a_question_about_the_video(tail):
    """The words were not the user's: the program had put them after the question itself, and Gemini got them."""
    said = f"What camera is the video talking about? {tail}"
    assert va.video_ask(said).question == "What camera is the video talking about? Answer in a concise way."
    assert va.question_for(said).question == va.video_ask(said).question
    assert lookup_asks.shown(said) is None and instant.match(said, platform="macos", app="Zen") is None
    other = "what is the tallest building in ohio? look it up online"
    assert lookup_asks.shown(other) and instant.match(other, platform="macos", app="Zen").kind == "open"
    assert va.video_ask("skip to where he says look it up").question == va.VideoAsk("moment", va.video_ask("skip to where he says look it up").question).question


# ------------------------------------------------------------------ the page
class Video(steps.Steps):
    """A video page by its real measures: `controls` lists what the window shows, cropped to it, `whole_page` everything.
    A click counts where it falls; one that falls on neither Ask nor its field fails the test."""

    def __init__(self, task, ask=700, field=1500, x=1130, window=(0, 0, W, H), end=6000, late=0, deaf=0, opens=True, address=True, video=None):
        self.task, self.provider, self.eyes, self.table, self.space = task, SimpleNamespace(brief=True, name="test"), object(), None, NORM1000
        self.cfg, self.gate = SimpleNamespace(dry_run=False, guide=False), SimpleNamespace(confirmations=False)
        self.frame = Frame(b"", W, H, 0.0)
        self.ring = SimpleNamespace(newest=lambda: self.frame)
        self.at, self.field, self.x, self.window, self.end, self.late, self.deaf, self.opens = ask, field, x, window, end, late, deaf, opens
        self.address, self.video_question = address, video
        self.depth, self.open, self.focus, self.sent, self.typed = 0, False, False, False, ""
        self.ran, self.lines, self._ran, self._screens, self._clicks, self.presses, self.missed = [], [], [], 0, [], 0, 0

    def frontmost_app(self):
        return "Zen"

    def _stopping(self):
        return False

    def _in_text_field(self):
        return self.focus

    def resting_focus(self):
        return {"role": "AXTextArea", "title": "Ask a question..."} if self.focus else {"role": "AXWebArea"}

    def _windows(self):
        return [self.window]

    def _log(self, *a, **kw):
        pass

    async def _does(self, *a):
        pass

    async def _player_shows(self):
        return self.depth < 300

    async def _video_open(self):
        return self.address

    def everything(self):
        self.late -= 1
        top = self.window[1] - self.depth
        row = [("AXButton", "Share", 700, self.at, 80, 36), ("AXButton", "Dislike this video", 600, self.at, 60, 36)]
        if self.at is not None and self.late < 0 and self.address:
            row.append(("AXButton", "Ask", 820, self.at, 70, 36))
        if not self.address or self.at is None:
            row = [("AXButton", "Share", 700, 700, 80, 36)] if self.address else []
        if self.late >= 0:
            row = []
        if self.open:
            row.append(("AXTextArea", "Ask a question...", self.x, self.field, 380, 36))
        return [dict(role=r, title=t, x=self.window[0] + x * self.window[2] // W, y=y + top, w=w * self.window[2] // W, h=h, enabled=True) for r, t, x, y, w, h in row]

    async def whole_page(self, _frame):
        return self.everything()

    async def controls(self, _frame):
        x0, y0, w, h = self.window
        shown = []
        for el in self.everything():
            y, low = max(el["y"], y0), min(el["y"] + el["h"], y0 + h)
            if low - y >= 2:
                shown.append({**el, "y": y, "h": low - y})
        return shown

    _controls_now = controls

    async def page_text(self):
        texts = ["A video", *(["Ask about this video", "AI can make mistakes, so double-check it."] if self.open else [])]
        if self.sent:
            texts = ["A video", self.typed, "It is a small film camera.", "AI can make mistakes, so double-check it."]
        return texts, [el["title"] for el in self.everything() if el["role"] == "AXButton"]

    def act(self, cmd):
        if cmd.verb == "scroll":
            self.depth = min(self.end - self.window[3], max(0, self.depth + cmd.args["dy"]))
        elif cmd.verb == "click":
            x, y = cmd.args["x"] * W / 1000, cmd.args["y"] * H / 1000
            low = self.window[1] + self.window[3]
            hit = next((el for el in self.everything() if el["x"] - 2 <= x <= el["x"] + el["w"] + 2 and el["y"] - 2 <= y <= el["y"] + el["h"] + 2), None)
            assert hit and hit["title"] in ("Ask", "Ask a question...") and self.window[1] <= y <= low, (self.ran, x, y)
            if hit["title"] == "Ask":
                self.presses, self.open, self.focus = self.presses + 1, self.opens and not self.open, False
            elif self.deaf:
                self.deaf -= 1
            elif y < low - 20:  # its rim at the edge of the screen takes no cursor
                self.focus = True
            else:
                self.missed += 1
        elif cmd.verb == "type":
            assert self.focus, self.ran
            self.typed = cmd.args["text"]
        elif cmd.raw == "press return":
            self.sent = bool(self.typed)

    async def go(self):
        """Until the question was sent, something is said, or the transcript is turned to."""
        for turn in range(1, 30):
            written = await self._about_video(self.frame, turn)
            if not written:
                return None
            for line in written.split("\n"):
                cmd = parse_line(line)
                self.ran.append(line)
                self._ran.append(cmd)
                self.act(cmd)
                if self.sent:
                    return "asked"
                if cmd.verb == "say":
                    return cmd.args["text"]
            if self._asks and self._asks.stage == "transcript":
                return "transcript"
        raise AssertionError(self.ran)


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    """No waiting: each look at the clock is a tenth of a second."""
    now = [0.0]

    async def sleep(s=0, *_a):
        now[0] += max(s, 0.01)

    def monotonic():
        now[0] += 0.02
        return now[0]

    monkeypatch.setattr(steps, "asyncio", SimpleNamespace(**{**vars(asyncio), "sleep": sleep}))
    monkeypatch.setattr(steps, "time", SimpleNamespace(monotonic=monotonic, time=monotonic))


def watch(task, **kw):
    page = Video(task, **kw)
    return asyncio.run(page.go()), page


RIG = "How much is the cost of the rig in the video?"


@pytest.mark.parametrize(
    "kw",
    [
        {"ask": 910, "field": 1623},  # 13:43: Ask at the foot of the screen, and after a scroll of 612 the field's rim at 1011 of 1018
        {"ask": 910, "field": 1610}, {"ask": 910, "field": 1590}, {"ask": 910, "field": 1700},
        {"ask": 1350, "field": 2100},  # theater mode: neither is on the screen
        {"ask": 640, "field": 930, "x": 1130},  # at the side of the video
        {"ask": 640, "field": 990},
        {"ask": 700, "field": 3400},  # below a long description
        {"ask": 500, "field": 900, "window": (784, 40, 784, 520)},  # a small window
        {"ask": 900, "field": 1500, "window": (0, 400, 1568, 500)},
        {"ask": 910, "field": 1623, "late": 12},  # the buttons are drawn late
        {"ask": 910, "field": 1623, "end": 1700},  # the page ends below the field
    ],
)  # fmt: skip
def test_the_field_is_reached(kw):
    end, page = watch(RIG, **kw)
    assert end == "asked", page.ran
    assert page.typed == va.video_ask(RIG).question and page.presses == 1 and not page.missed


def test_each_place_of_the_field_is_reached():
    for ask in range(300, 1500, 170):
        for below in range(60, 1400, 97):
            end, page = watch(RIG, ask=ask, field=ask + below)
            assert end == "asked" and page.presses == 1 and not page.missed, (ask, below, page.ran)


def test_a_field_that_takes_no_cursor_is_opened_anew():
    end, page = watch(RIG, ask=300, field=600, deaf=3)
    assert end == "asked" and page.presses > 1


def test_only_without_ask_the_transcript_is_read():
    end, page = watch(RIG, ask=None)
    assert end == "transcript" and not page.presses and not page.typed


NAMED = "Use the ask panel. How much is this guy's rig in the video?"


def test_the_named_panel_gets_the_question():
    end, page = watch(NAMED, ask=910, field=1623)
    assert end == "asked" and page.typed == "How much is this guy's rig in the video? Answer in a concise way."


@pytest.mark.parametrize(
    "kw, said",
    [
        ({"address": False}, "no YouTube video open"), ({"ask": None}, "no Ask button"), ({"opens": False}, "did not open"), ({"ask": 300, "field": 600, "deaf": 99}, "could not get the cursor"),
    ],
)  # fmt: skip
def test_the_named_panel_that_cannot_be_had_is_said_and_nothing_else_tried(kw, said):
    end, page = watch(NAMED, **kw)
    assert said in end and end.count(".") == 1 and not page.typed
    assert asyncio.run(page._about_video(page.frame, 30)) == ""


def test_the_named_panel_without_a_question():
    end, page = watch("use the ask panel")
    assert end.startswith("What shall I ask") and not page.presses


def test_the_model_never_gets_a_named_panel(monkeypatch):
    """In the real loop, with no video open: one sentence, and no click."""
    from test_question_reaches_gemini_dec28 import build

    brain, provider, sent = build(monkeypatch, "click 1331 971 left\n")
    brain.video_question = va.VideoAsk("question", "How much is it?", named=True)

    async def nothing(*_a):
        return []

    async def page():
        return ["A recipe"], ["Print"]

    async def address():
        return "https://example.com/bread"

    brain.controls, brain.page_text, brain.page_address, brain.whole_page = nothing, page, address, nothing
    asyncio.run(brain.run("Use the ask panel. How much is it?"))
    assert not provider.calls and not [c for c in sent if c.verb == "click"]
    assert any("no YouTube video open" in s for s in brain.said)


# ------------------------------------------------------------------ the session
WATCH = "https://www.youtube.com/watch?v=abc123"


def at_a_video(address=WATCH, title=TITLE, app="Zen"):
    s = session({"page.read", "lookup", "ax.query"}, [])
    s.state["frontmost_app"], s.local, s.memory = app, False, "likes tea"

    async def page_address():
        return address

    s.page_address, s.windows_open = page_address, lambda: [SimpleNamespace(title=title, app=app)]
    return s


def brain():
    return SimpleNamespace(cfg=SimpleNamespace(guide=False, dry_run=False), provider=SimpleNamespace(brief=True), said=[], answer="", video_question=None)


def test_which_requests_go_to_the_panel():
    s = at_a_video()
    assert all(s.may_be_of_video(brain(), said) for said in ABOUT)
    assert not [said for said in ELSEWHERE if s.may_be_of_video(brain(), said)]
    notes = at_a_video(app="Notes")
    assert not notes.may_be_of_video(brain(), "what camera is this?") and notes.may_be_of_video(brain(), NAMED)


def routed(s, said, monkeypatch):
    """(what the brain is given for the panel, whether the old way was taken)."""
    b, taken = brain(), []

    async def plan(b, t, *a):
        taken.append("plan")

    async def old(*a):
        taken.append("old")

    async def quiet(*a, **kw):
        pass

    s.plan, s.publish_tasks, s.label = plan, quiet, quiet
    monkeypatch.setattr(s, "in_its_way", lambda *a, **kw: old())
    asyncio.run(s.video_or_plan(b, SimpleNamespace(title=said, id=9), None))
    return b.video_question, taken


def test_the_question_goes_as_it_was_said(monkeypatch):
    for said in ABOUT[:4]:
        found, taken = routed(at_a_video(), said, monkeypatch)
        assert taken == ["plan"] and found.shown and found.question == f"{said.rstrip('?')}? Answer in a concise way."


def test_on_another_page_all_is_as_before(monkeypatch):
    for address in ("https://www.youtube.com/", "https://example.com/cameras", None):
        assert routed(at_a_video(address), "What camera is this?", monkeypatch) == (None, ["old"])
    found, taken = routed(at_a_video("https://example.com/cameras"), NAMED, monkeypatch)
    assert found.named and not found.shown and taken == ["plan"]


def test_use_the_ask_panel_means_the_question_before(monkeypatch):
    s = at_a_video()
    s.user_tasks = {1}
    s.remember(SimpleNamespace(title="How much is this guy's rig?", id=1), "answered", "I am not sure.")
    found, _ = routed(s, "use the ask panel", monkeypatch)
    assert found.named and found.question == "How much is this guy's rig? Answer in a concise way."
    assert routed(at_a_video(), "use the ask panel", monkeypatch)[0].question == ""


@pytest.mark.parametrize("said", ["What camera is this?", "How much is this guy's in the videos cost for this entire rig?", "What camera is the video talking about?", NAMED])
def test_over_the_wire_nothing_is_looked_up_or_reworded(monkeypatch, said):
    from test_server import client, send

    from tantis.providers.fake import FakeProvider

    monkeypatch.setattr(FakeProvider, "brief", True, raising=False)
    monkeypatch.setattr(session_mod.Session, "scripted_ok", lambda self, mode: True)
    got, wrong = [], []

    async def page_address(self):
        return WATCH

    def never(name):
        async def call(*a, **kw):
            wrong.append(name)
            raise AssertionError(name)

        return call

    async def run(self, task, *a, **kw):
        got.append((task, self.video_question))
        return SimpleNamespace(status="done", detail="", reason="", turns=1)

    monkeypatch.setattr(session_mod.Session, "page_address", page_address)
    monkeypatch.setattr(session_mod.Session, "windows_open", lambda self: [SimpleNamespace(title=TITLE, app="Zen")])
    for name in ("check_lookup", "check_unsure", "in_full", "reword_or_plan"):
        monkeypatch.setattr(session_mod.Session, name, never(name))
    monkeypatch.setattr(session_mod.SessionBrain, "run", run)

    async def go():
        async with client("background", capabilities=["page.read", "lookup", "ax.query"]) as (ws, s):
            s.state["frontmost_app"] = "Zen"
            await send(ws, "input.text.append", text=said)
            async with asyncio.timeout(10):
                while not got and not wrong:
                    json.loads(await ws.recv())

    asyncio.run(go())
    assert not wrong and got[0][0] == said
    assert "look it up" not in got[0][1].question.lower() and got[0][1].question.endswith("Answer in a concise way.")
