"""Pointing at things on the screen (28 December 2026): what is asked, where it is found, and the steps of a how-to."""

import asyncio
import json
from types import SimpleNamespace

import pytest

from tantis.brain import point_asks, pointing
from tantis.brain.point_places import known_how
from tantis.brain.point_session import Pointer, placed, step_target
from tantis.config import Config
from tantis.server.session import Session


@pytest.mark.parametrize(
    "said, front, thing, app, how",
    [
        ("can you point out where the render button is", "Blender", "render button", "", False),
        ("Where is the color page in DaVinci Resolve?", "Finder", "color page", "DaVinci Resolve", False),
        ("where's the share button", "Microsoft Word", "share button", "", False),
        ("circle the Layout tab", "Microsoft Word", "Layout tab", "", False),
        ("which button do I press to save", "Microsoft Word", "save", "", False),
        ("how do I go to the color page in DaVinci Resolve", None, "go to the color page", "DaVinci Resolve", True),
        ("How do I add a cube?", "Blender", "add a cube", "", True),
    ],
)
def test_asked_for(said, front, thing, app, how):
    ask = point_asks.asks(said, front)
    assert ask is not None and (ask.thing, ask.app, ask.how) == (thing, app, how)


@pytest.mark.parametrize(
    "said, front",
    [
        ("where is the Eiffel Tower", "Safari"),
        ("where is the Eiffel Tower", "Blender"),
        ("where is my file", "Finder"),
        ("show me the weather", "Finder"),
        ("point the cursor at the middle", "Finder"),
        ("click the render button", "Blender"),
        ("highlight this text in yellow", "Microsoft Word"),
        ("circle the right answer", "Safari"),
        ("go to the color page in DaVinci Resolve", "Finder"),
        ("how do I make pancakes", "Microsoft Word"),
        ("open the settings menu", "Blender"),
        ("show me the github tab", "Safari"),
        ("find me a page about coral reefs", "Finder"),
        ("point to explosion in video", "Finder"),
    ],
)
def test_not_asked_for(said, front):
    assert point_asks.asks(said, front) is None


def test_no_rule_fires_on_the_wordings_of_other_commands():
    """Every request kept in tests/data belongs to another command."""
    from pathlib import Path

    fired = []
    for path in sorted((Path(__file__).parent / "data").glob("*.jsonl")):
        if path.name.startswith(("point_", "careful_", "find_", "rename_", "arrange_", "page_", "form_", "key_")):  # the look-alikes of careful_, rename_ and arrange_ ask how a program is worked, some of find_ where a button is
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            said = row.get("said") or row.get("text")
            if not said:
                continue
            ask = point_asks.asks(said, "Finder")
            if ask is not None and ask.sure:
                fired.append(said)
    assert sorted(set(fired)) == ["How do you open a new file in Microsoft Word?", "Please find the settings menu.", "Where is the subscribe button?", "highlight the address bar", "where is the verification button located"]  # all are to be shown


def el(role, x, y, w=60, h=24, **more):
    return dict(role=role, x=x, y=y, w=w, h=h, **more)


def look(**kw):
    kw.setdefault("app", "Microsoft Word")
    kw.setdefault("windows", [[0, 30, 1440, 870]])
    return pointing.Look(**kw)


def word(text, x, y, n, w=None, h=12):
    return el("AXStaticText", x, y, w or 8 * len(text), h, value=text, n=n)


def test_a_control_by_its_name():
    seen = look(elements=[el("AXButton", 1300, 40, label="Share"), el("AXStaticText", 300, 500, value="Share")])
    found = pointing.locate("share button", "Microsoft Word", seen)
    assert [s.rect for s in found.spots] == [(1300, 40, 60, 24)]
    assert pointing.sentence(found, seen, "share button") == "Share button is at the top right, where I marked it."


def test_a_name_that_is_only_alike_is_not_it():
    seen = look(elements=[el("AXButton", 10, 40, label="Save As"), el("AXButton", 90, 40, label="Shared with me")])
    assert not pointing.locate("save button", "Microsoft Word", seen)
    assert not pointing.locate("share button", "Microsoft Word", seen)


def test_two_of_one_name_are_both_marked():
    seen = look(app="DaVinci Resolve", elements=[el("AXButton", 700, 560, label="Cut"), el("AXCheckBox", 700, 860, title="Cut")])
    found = pointing.locate("cut button", "DaVinci Resolve", seen)
    assert len(found.spots) == 2 and "two things called Cut" in pointing.sentence(found, seen, "cut button")


def test_a_menu_item_is_marked_at_its_menu():
    edit = dict(x=200, y=0, w=50, h=24)
    seen = look(menus=[el("AXMenuBarItem", title="Edit", group="Edit", **edit), el("AXMenuItem", title="Preferences…", group="Edit > Preferences…", help="Command+,", **edit)])
    found = pointing.locate("preferences", "Microsoft Word", seen)
    assert found.spots[0].rect == (200, 0, 50, 24) and pointing.label(found.spots[0]) == "Edit > Preferences"
    assert pointing.sentence(found, seen, "preferences") == "It is in the Edit menu: Edit > Preferences, or press Command+,."
    assert not pointing.locate("preferences button", "Microsoft Word", seen)  # a button is no line of a menu


def test_a_greyed_out_item_and_a_covered_control():
    seen = look(elements=[el("AXButton", 10, 40, label="Paste", enabled=False)])
    assert "greyed out" in pointing.sentence(pointing.locate("paste button", "Microsoft Word", seen), seen, "paste button")
    covered = look(elements=[el("AXButton", 10, 40, label="Paste", over=True)])
    found = pointing.locate("paste button", "Microsoft Word", covered)
    assert not found and found.covered


def test_resolve_page_buttons_in_their_order():
    pages = ["Media", "Photo", "Cut", "Edit", "Fusion", "Color", "Fairlight", "Deliver"]
    seen = look(app="DaVinci Resolve", windows=[[0, 39, 1800, 1130]], elements=[el("AXCheckBox", 492 + 102 * i, 1122, 102, 47, title=p) for i, p in enumerate(pages)])
    found = pointing.locate("color page", "DaVinci Resolve", seen)
    assert found.spots[0].rect == (1002, 1122, 102, 47)
    assert pointing.sentence(found, seen, "color page") == "The Color page is the sixth button at the bottom."


def test_words_of_a_drawn_app_with_one_letter_misread():
    seen = look(app="Blender", windows=[[0, 39, 1800, 1130]], words=[word("Lavout", 259, 81, 1), word("Modelina", 317, 81, 2), word("the", 40, 600, 3), word("Editina", 469, 81, 4)])
    found = pointing.locate("layout tab", "Blender", seen)
    assert found.spots[0].rect[0] == 259 and found.spots[0].of == "workspace tab at the top"
    assert pointing.locate("modeling tab", "Blender", seen)
    assert not pointing.locate("sculpting tab", "Blender", seen)


def test_alike_only_for_long_words():
    assert pointing.alike("lavout", "layout") and pointing.alike("renderino", "rendering")
    assert not pointing.alike("cot", "cut") and not pointing.alike("layers", "layout")


def test_not_found_says_so_with_a_way():
    said = pointing.not_found("render button", "Blender", look(app="Blender"))
    assert said.startswith("I don't see the render button in Blender") and "editor" in said
    assert "not open" in pointing.not_found("share button", "Microsoft Word", pointing.Look())


@pytest.mark.parametrize(
    "step, target",
    [
        ("Click the Color page button at the bottom.", "Color page"),
        ("Choose File > Export > PDF from the menu bar.", "File > Export > PDF"),
        ('Click "Add to Render Queue".', "Add to Render Queue"),
        ("Open the Layout tab on the ribbon.", "Layout"),
        ("Wait for the render to finish.", ""),
    ],
)
def test_the_name_a_written_step_says(step, target):
    assert step_target(step) == target


def test_known_ways():
    assert known_how("DaVinci Resolve", "go to the color page") == [("color page", "Click the color page button at the bottom.")]
    assert [t for t, _ in known_how("Blender", "add a uv sphere")] == ["Add", "Mesh", "uv sphere"]
    assert known_how("Blender", "bake a normal map") == []


# ------------------------------------------------------------------ the session and the wire
class Client:
    """A client that answers each look with the next of `looks` (the last one stays)."""

    def __init__(self, *looks):
        self.looks, self.sent = list(looks), []
        self.session = None

    async def send(self, msg):
        if not isinstance(msg, str):
            return
        event = json.loads(msg)
        self.sent.append(event)
        if event["type"] == "point.query":
            data = dict(self.looks[0] if len(self.looks) == 1 else self.looks.pop(0))
            if event["data"].get("light"):
                data["stamp"] = str(len(self.sent))
            asyncio.get_running_loop().call_soon(self.session.resolve, event["data"]["query_id"], data)

    def of(self, kind):
        return [e["data"] for e in self.sent if e["type"] == kind]


def session(client, front="Microsoft Word"):
    s = Session(Config(provider="fake:demo", decider="fake", stt="fake:search"), client)
    client.session = s
    s.capabilities, s.consent = {"point"}, True
    s.mode, s.modes = "dry-run", {"dry-run", "drive"}  # a scripted model runs in Dry-run only
    s.state = {"frontmost_app": front}
    return s


def seen(*elements, app="Microsoft Word", **more):
    return dict(app=app, front=True, windows=[[0, 30, 1440, 870]], elements=list(elements), **more)


def planner_brain():
    """As much of a Brain as start() touches before the job runs."""
    return SimpleNamespace(cfg=SimpleNamespace(guide=False, draw=False, max_seconds=60, max_turns=4), provider=SimpleNamespace(brief=False), confirmed=[], hints=[])


def test_where_is_it_is_answered_by_a_mark_and_no_model():
    client = Client(seen(el("AXButton", 1300, 40, label="Share")))

    async def run():
        s = session(client)
        s.brain = lambda *a, **k: pytest.fail("no model is called")
        await s.start("where is the share button", user=True)
        await s.job
        await s.close()

    asyncio.run(run())
    assert client.of("point.show")[0]["marks"] == [{"x": 1300, "y": 40, "w": 60, "h": 24, "label": "Share"}]
    assert client.of("say")[0]["text"] == "Share button is at the top right, where I marked it."
    assert not client.of("computer.commands")


def test_a_client_that_cannot_point_is_left_as_it_was():
    client = Client(seen())

    async def run():
        s = session(client)
        s.capabilities = set()
        started = []

        async def plan(*a, **k):
            started.append(True)

        s.plan, s.brain = plan, lambda *a, **k: planner_brain()
        await s.start("where is the share button", user=True)
        await s.job
        assert started
        await s.close()

    asyncio.run(run())
    assert not client.of("point.query")


def test_steps_follow_the_clicks(monkeypatch):
    from tantis.brain import point_session

    monkeypatch.setattr(point_session, "SETTLE_S", 0)
    monkeypatch.setattr(point_session, "TICK_S", 0.02)
    monkeypatch.setattr(point_session, "STEP_MARK_S", 0.05)
    tabs = [el("AXRadioButton", 200, 60, label="Layout"), el("AXRadioButton", 300, 60, label="Insert")]
    after = tabs + [el("AXButton", 240, 100, label="Margins")]
    client = Client(seen(*tabs), seen(*after))

    async def run():
        s = session(client)
        s.plan = lambda *a, **k: pytest.fail("the steps are known")
        s.brain = lambda *a, **k: planner_brain()
        await s.start("how do I change the margins", user=True)
        await s.job
        assert client.of("point.show")[-1]["marks"][0]["x"] == 200 and client.of("point.show")[-1]["watch"] is True
        s.pointing.event({"kind": "click", "x": 220, "y": 70})
        await asyncio.wait_for(s.pointing.follower, 5)
        await s.close()

    asyncio.run(run())
    marks = [m["marks"][0]["label"] for m in client.of("point.show") if m["marks"]]
    assert marks == ["Layout", "Margins"]
    assert [e["text"] for e in client.of("say")][-1] == "Step 2 of 2: Click Margins and pick one."


def test_a_new_request_takes_the_marks_away():
    client = Client(seen())

    async def run():
        p = Pointer(SimpleNamespace(emit=lambda kind, **d: client.send(json.dumps({"type": kind, "data": d}))))
        await p.show([pointing.Spot((1, 2, 3, 4), "x", "control")])
        await p.cancel()

    asyncio.run(run())
    assert client.of("point.show")[-1]["marks"] == []


def test_the_hidden_lookup_gives_the_steps():
    client = Client(seen(el("AXButton", 100, 40, label="Track Changes"), app="Microsoft Word"))

    async def run():
        s = session(client)
        s.brain = lambda *a, **k: planner_brain()

        async def lookup(b, question, steps=False):
            assert steps and "Microsoft Word" in question
            return SimpleNamespace(steps=['Click "Track Changes".'], answer="", sources=[])

        s.hidden_lookup, s.can_look_up = lookup, lambda b=None: True
        await s.start("how do I turn on the track changes button", user=True)
        await s.job
        await s.close()

    asyncio.run(run())
    assert client.of("point.show")[0]["marks"][0]["label"] == "Track Changes"


@pytest.mark.parametrize(
    "result, words",
    [(None, "OK, I did not look it up."), (SimpleNamespace(steps=[], answer="", sources=[]), "I could not find the steps for that.")],
)
def test_a_lookup_without_steps_is_not_asked_again(result, words):
    client = Client(seen())

    async def run():
        s = session(client)
        s.brain = lambda *a, **k: planner_brain()

        async def plan(*a, **k):
            pytest.fail("the planner would look it up a second time")

        async def lookup(b, question, steps=False):
            return result

        s.plan, s.hidden_lookup, s.can_look_up = plan, lookup, lambda b=None: True
        await s.start("how do I turn on the focus mode option", user=True)
        await s.job
        await s.close()

    asyncio.run(run())
    assert any(e["text"].startswith(words) for e in client.of("say"))


def test_without_a_page_reader_the_request_goes_on_as_before():
    client = Client(seen())

    async def run():
        s = session(client)
        s.brain = lambda *a, **k: planner_brain()
        planned = []

        async def plan(*a, **k):
            planned.append(True)

        s.plan, s.can_look_up = plan, lambda b=None: False
        await s.start("how do I turn on the focus mode option", user=True)
        await s.job
        assert planned
        await s.close()

    asyncio.run(run())



@pytest.mark.parametrize(
    "step, target",
    [
        ("Press Shift+6 to open the Color page.", ""),
        ("Press the Tab key.", ""),
        ("Open your document.", ""),
        ("Select the edges you want to round.", ""),
        ("Choose a preset or click Custom Margins.", ""),
        ('Click the "Review" tab.', "Review"),
        ("Choose View > Freeze Panes > Freeze Top Row.", "View > Freeze Panes > Freeze Top Row"),
    ],
)
def test_a_key_is_no_place_on_the_screen(step, target):
    assert step_target(step) == target


def test_a_word_is_not_the_app_word():
    assert point_asks.asks("Could you find the definition of the word serendipity?", "Finder") is None


def test_the_kept_wordings():
    """Written by a model for this command and its look-alikes; those that were understood stay so."""
    from pathlib import Path

    rows = [json.loads(line) for line in (Path(__file__).parent / "data" / "point_wordings_dec28.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(rows) > 600
    wrong = []
    for row in rows:
        ask = point_asks.asks(row["said"], row["front"])
        if (ask is None) != (row["want"] == "none") and not (row["want"] == "none" and not ask.sure and not ask.how):
            wrong.append((row["said"], row["want"]))
    assert not wrong


def test_a_text_that_the_window_does_not_show_is_not_marked():
    elements = [{"role": "AXStaticText", "value": "Format", "x": 10, "y": y, "w": 130, "h": 20} for y in (385, 1043)]
    word = {"value": "Format", "x": 100, "y": 388, "w": 40, "h": 12, "n": 0}
    look = pointing.Look.read({"app": "DaVinci Resolve", "elements": elements, "words": [word], "windows": [[0, 39, 1800, 1130]]})
    assert [s.rect for s in pointing.locate("format", "DaVinci Resolve", look).spots] == [(10, 385, 130, 20)]


def test_a_ring_around_a_word_has_no_tag():
    assert pointing.label(pointing.Spot((1, 2, 30, 12), "Mesh", "words")) == ""
    assert pointing.label(pointing.Spot((1, 2, 30, 30), "Move", "place", of="tool in the toolbar")) == "Move"


def _resolve(current):
    names = ["Media", "Photo", "Cut", "Edit", "Fusion", "Color", "Fairlight", "Deliver"]
    buttons = [{"role": "AXCheckBox", "title": n, "value": "1" if n == current else "0", "x": 500 + 80 * i, "y": 1130, "w": 70, "h": 36} for i, n in enumerate(names)]
    return pointing.Look.read({"app": "DaVinci Resolve", "elements": buttons, "windows": [[0, 39, 1800, 1130]]})


def test_a_thing_of_another_page_is_said_to_be_there_and_the_way_marked():
    way, said = pointing.elsewhere("render button", "DaVinci Resolve", _resolve("Edit"))
    assert way.spots[0].name == "Deliver" and said == "The render button is on the Deliver page. I marked the way there at the bottom."
    assert pointing.elsewhere("render button", "DaVinci Resolve", _resolve("Deliver")) is None  # there already
    assert pointing.elsewhere("flux capacitor", "DaVinci Resolve", _resolve("Edit")) is None


@pytest.mark.parametrize("app", ["Blender", "Microsoft Word"])
def test_a_how_to_is_answered_when_the_app_is_not_open(app):
    client = Client(seen(app=""))
    asked = []

    async def lookup(question):
        asked.append(question)
        return SimpleNamespace(steps=['Click "Add Modifier".', "Choose Bevel."], answer="", sources=[])

    ask = point_asks.asks(f"how do I add a bevel modifier in {app}", "Finder")
    said = asyncio.run(Pointer(session(client)).guide(ask, "Finder", lookup))
    assert "Add Modifier" in said and said.endswith(f"Open {app} and ask again, and I'll show you where.")
    assert not client.of("point.show")


def test_the_steps_of_the_table_need_no_open_app():
    ask = point_asks.asks("how do I add a cube in Blender", "Finder")
    said = asyncio.run(Pointer(session(Client(seen(app="")))).guide(ask, "Finder"))
    assert said.startswith("1. Open the Add menu.") and "Open Blender and ask again" in said


def test_an_app_that_is_not_open_is_named_in_good_english():
    look = pointing.Look()
    assert pointing.not_found("bevel button", "Blender", look) == "Blender is not open, so I can't point at the Bevel button."
    assert "add a bevel" not in pointing.not_found("add a bevel modifier", "Blender", look)


def test_while_the_reading_gets_ready_it_says_so():
    look = pointing.Look.read({"app": "Blender", "elements": [], "warming": True, "windows": [[0, 0, 100, 100]]})
    assert "Ask again in half a minute" in pointing.not_found("move tool", "Blender", look)


def _control(role, name, x, **more):
    return {"role": role, "title": name, "x": x, "y": 100, "w": 40, "h": 20, **more}


@pytest.mark.parametrize("thing, elements, want", [
    ("the search box", [_control("AXButton", "Search", 800), _control("AXTextField", "Search Wikipedia", 400)], 400),
    ("the sidebar button", [_control("AXStaticText", "Toggle sidebar", 130, enabled=False), _control("AXButton", "Show sidebar", 95)], 95),
    ("the sidebar button", [_control("AXButton", "Toggle sidebar", 150)], 150),
    ("the new folder button", [_control("AXButton", "Add Folder", 114)], 114),
    ("the autosave switch", [_control("AXCheckBox", "AutoSave", 986)], 986),
])
def test_other_names_of_a_button(thing, elements, want):
    look = pointing.Look(app="Zen", front=True, elements=elements)
    assert [spot.rect[0] for spot in pointing.locate(thing, "Zen", look).spots] == [want]


# ------------------------------------------------------------------ System Settings: down to the switch itself
@pytest.mark.parametrize(
    "asked, page, last",
    [
        ("turn on night shift", "Displays", "Night Shift"),
        ("turn on dark mode", "Appearance", "Dark"),
        ("change the brightness", "Displays", "Brightness"),
        ("change the keyboard brightness", "Keyboard", "Keyboard brightness"),
        ("change the keyboard shortcuts", "Keyboard", "Keyboard Shortcuts"),
        ("set up hot corners", "Desktop & Dock", "Hot Corners"),
        ("make the dock smaller", "Desktop & Dock", "Dock Size"),
        ("hide the dock", "Desktop & Dock", "Automatically hide and show the Dock"),
        ("turn on low power mode", "Battery", "Energy Mode"),
        ("turn off tap to click", "Trackpad", "Tap to click"),
        ("change the scroll direction", "Trackpad", "Natural scrolling"),
        ("turn off the startup sound", "Sound", "Play sound on startup"),
        ("turn on do not disturb", "Focus", "Do Not Disturb"),
        ("connect to wifi", "Wi-Fi", "Wi-Fi"),
        ("change my wallpaper", "Wallpaper", "Wallpaper"),
    ],
)
def test_a_setting_is_shown_down_to_its_switch(asked, page, last):
    steps = known_how("System Settings", asked)
    assert (steps[0][0], steps[-1][0]) == (page, last)


def settings(*elements):
    return seen(el("AXButton", 1074, 586, label="Displays"), *elements, app="System Settings")


def test_a_setting_whose_page_is_open_is_marked_at_once():
    async def ask(look):
        client = Client(look)
        s = session(client, front="System Settings")
        said = await s.pointing.guide(point_asks.asks("how do I turn on night shift", "System Settings"), "System Settings")
        await s.pointing.cancel()
        return said, [m["label"] for d in client.of("point.show") for m in d["marks"]]

    said, marks = asyncio.run(ask(settings()))
    assert "Night Shift" in said and marks == ["Displays"]
    assert asyncio.run(ask(settings(el("AXButton", 1646, 856, label="Night Shift…"))))[1] == ["Night Shift"]


@pytest.mark.parametrize(
    "step, target",
    [
        ("Or go to Edit > Undo History to jump to a specific step.", "Edit > Undo History"),
        ("Go to Insert > PivotTable.", "Insert > PivotTable"),
        ("Press E or select Solid > Create > Extrude.", "Solid > Create > Extrude"),
        ("Right-click to open the Object menu.", "Object"),
        ("Click Line and Paragraph Spacing.", "Line and Paragraph Spacing"),
        ("Go to the Insert tab, click Audio, and choose Audio on My PC\u2026", "Insert"),
        ("Click Track Changes and close the window.", "Track Changes"),
        ("Click the Redo arrow near the top-left corner of the Word window.", "Redo"),
        ("Expand Stabilization.", "Stabilization"),
        ("Select the clip on the timeline.", ""),
        ("Select the object you want to duplicate.", ""),
        ("Click Track Changes in the Tracking group or press Command+Shift+E.", "Track Changes"),
        ("Click Add to Render Queue \u2192 Render All.", "Add to Render Queue > Render All"),
        ("Unwrap (U > Unwrap).", "U > Unwrap"),
        ("Select Freeze Panes > Freeze Top Row.", "Freeze Panes > Freeze Top Row"),
    ],
)
def test_the_name_in_a_step_that_was_read_on_the_web(step, target):
    assert step_target(step) == target


def test_what_hides_in_a_menu_is_shown_by_the_menu():
    here = look(app="Blender", elements=[el("AXPopUpButton", 100, 80, label="Object Mode")])
    assert [s.name for s in placed("Edit Mode", "Switch to Edit Mode.", "Blender", here).spots] == ["Object Mode"]
    assert not placed("Mark Seam", "Choose Mark Seam.", "Blender", here)
