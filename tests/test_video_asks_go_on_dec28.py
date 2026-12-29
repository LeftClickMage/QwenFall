"""28 December, evening, the owner, of YouTube's Ask panel: the keyboard stayed in its field, so the right arrow jumped to it
instead of skipping; "how much does the crane cost" stopped at "not listed", though the panel had named the crane; and "skip
to the final result and then turn up the volume again" never asked the panel. Made-up pages, with those steps."""

import asyncio
from types import SimpleNamespace

import pytest
from test_ask_panel_reached_dec28 import WATCH, Video, W, at_a_video, brain, quick  # noqa: F401 (quick: no waiting)

from tantis import instant
from tantis.brain import lookup, thing_asks, video_chain
from tantis.brain import video_asks as va
from tantis.commands import parse_line
from tantis.skips import Skip

END = " Answer in a concise way."
NAMED = "It is the Acme 26ft (8m) manual telescopic crane."
NOT_LISTED = "The cost is not listed in the search results."
CRANE = "Acme 26ft (8m) manual telescopic crane"


class Page(Video):
    """The video page with YouTube's top bar. `says(question)` is what the panel answers; `mute` is what the player's button
    says ("" when the player hides its buttons)."""

    def __init__(self, ask, says=lambda q: "It is a small film camera.", mute="", at_home=True, **kw):
        super().__init__(ask.question, video=ask, **kw)
        self.says, self.mute, self.at_home = says, mute, at_home
        self.said_words, self.looked, self.typed_questions = [], [], []
        self.look_up_thing = self._look

    async def _look(self, question, not_found, name):
        self.looked.append(question)
        return f"For the {name}: $500."

    async def controls(self, frame):
        shown = await super().controls(frame)
        top = [dict(role="AXLink", title="YouTube Home", x=20, y=20, w=100, h=30, enabled=True), dict(role="AXComboBox", title="Search", x=600, y=20, w=400, h=30, enabled=True)]
        button = [dict(role="AXButton", title=self.mute, x=100, y=600, w=30, h=30, enabled=True)] if self.mute else []
        return [*shown, *(top if self.at_home else []), *button]

    _controls_now = controls

    async def page_text(self):
        texts, buttons = await super().page_text()
        if self.sent:
            texts = ["A video", *[x for q in self.typed_questions for x in (q, self.says(q))], "AI can make mistakes, so double-check it."]
        return texts, buttons

    def act(self, cmd):
        if cmd.verb == "click" and cmd.args.get("name") == "empty space":
            assert cmd.args["y"] < 80, cmd.raw
            self.focus = False
        elif cmd.verb == "press":
            assert not self.focus or cmd.raw == "press return", ("a key went into the panel's field", self.ran)
            if cmd.raw == "press return":
                super().act(cmd)
        elif cmd.verb not in ("answer", "done", "say", "move", "wait"):
            super().act(cmd)
            if cmd.verb == "type":
                self.typed_questions.append(cmd.args["text"])

    async def drive(self):
        for turn in range(1, 40):
            written = await self._skip_checked(self.frame) or await self._about_video(self.frame, turn)
            if not written:
                return self
            for line in written.split("\n"):
                cmd = parse_line(line)
                self.ran.append(line)
                self._ran.append(cmd)
                self.act(cmd)
                if cmd.verb in ("done", "say"):
                    return self
                if cmd.verb == "answer":
                    self.said_words.append(cmd.args["text"])
        raise AssertionError(self.ran)

    def _leads(self):
        return True


def run(ask, **kw):
    ask.shown = True
    return asyncio.run(Page(ask, **kw).drive())


def question(said):
    return va.VideoAsk("question", said + END)


# ------------------------------------------------------------------ the keyboard goes back to the video
def left(page):
    return [line for line in page.ran if "empty space" in line]


@pytest.mark.parametrize("says", ["It is a small film camera.", "He talks about it a lot. " * 30])  # in the bubble; only in the panel
def test_the_keyboard_leaves_the_panel_after_the_answer(says):
    page = run(question("What camera is this?"), says=lambda q: says)
    assert len(left(page)) == 1 and not page.focus
    at = page.ran.index(left(page)[0])
    assert at > page.ran.index("press return") and page.ran[at + 1].startswith("move ") and not [x for x in page.ran if x.startswith("press space")]
    assert page.ran[-1].startswith("done ")


def test_no_click_without_youtubes_top_bar():
    assert not left(run(question("What camera is this?"), at_home=False))


@pytest.mark.parametrize("name, typed", [("Search", ""), ("Add a comment...", ""), ("Ask a question...", "and the lens?")])
def test_not_out_of_where_the_user_has_gone_on(name, typed):
    page = Page(question("What camera is this?"))
    page.focus, v = True, page.video_question
    v.asked = True
    page.resting_focus = lambda: {"role": "AXTextArea", "title": name}
    page.focused_name = lambda: name

    async def left_in_field():
        return bool(typed)

    page._left_in_field = left_in_field
    assert asyncio.run(page._leave_box(v)) == []


# ------------------------------------------------------------------ a fact that the video does not tell
def test_the_name_is_taken_from_the_answer_before_and_looked_up():
    ask = question("How much does the crane cost in the video?")
    page = Page(ask, says=lambda q: NOT_LISTED)
    page.video_answers = (NAMED,)
    ask.shown = True
    asyncio.run(page.drive())
    assert page.looked == [f"How much does the {CRANE} cost"] and len(page.typed_questions) == 1 and not page.said_words
    assert left(page) and page.ran[-1] == 'done "answered"'


def test_the_panel_is_asked_for_the_name():
    page = run(question("How much does the crane cost in the video?"), says=lambda q: NAMED if "exact name" in q else NOT_LISTED)
    assert page.typed_questions[1] == "What is the exact name and model of the crane in this video? Reply with only the name."
    assert page.looked == [f"How much does the {CRANE} cost"] and not page.focus


def test_an_answer_that_names_it_is_enough():
    page = run(question("How much is the crane?"), says=lambda q: f"The price is not mentioned. {NAMED}")
    assert len(page.typed_questions) == 1 and page.looked == [f"How much does the {CRANE} cost"]


def test_no_name_is_said():
    page = run(question("How much does the crane cost in the video?"), says=lambda q: "The video does not mention it.")
    assert not page.looked and "could not find out the name of the crane" in page.said_words[-1]


@pytest.mark.parametrize("says", ["The crane costs $300.", "He says it was about 2,000 dollars, but the model is not mentioned."])
def test_a_price_that_the_panel_has_is_not_looked_up(says):
    assert not run(question("How much does the crane cost in the video?"), says=lambda q: says).looked


def test_use_look_up_asks_for_the_name_first():
    fact = thing_asks.Fact("price", "crane")
    page = run(va.VideoAsk("question", thing_asks.name_question(fact), naming=fact), says=lambda q: NAMED)
    assert page.looked == [f"How much does the {CRANE} cost"] and len(page.typed_questions) == 1
    ask = va.VideoAsk("question", thing_asks.name_question(fact), naming=fact, shown=True)
    known = Page(ask)
    known.video_answers = (NAMED,)
    asyncio.run(known.drive())
    assert not known.typed_questions and known.looked == [f"How much does the {CRANE} cost"]


FACTS = [
    ("price", "crane", w) for w in [
        "How much does the crane cost in the video?", "how much is the crane", "How much is that crane?", "what does the crane cost", "What's the price of the crane?",
        "what is the cost of the crane in this video", "how much does this crane go for", "can you find out how much the crane in the video costs", "so how much money is the crane",
        "what's the crane's price", "tell me the price of the crane", "price of the crane in the video", "how much would the crane cost", "and how much is the crane he uses",
    ]
] + [
    ("shop", "crane", w) for w in ["where can i buy the crane", "Where could I get that crane?", "where do you order the crane in the video", "where to buy this crane"]
] + [
    ("weight", "crane", w) for w in ["how much does the crane weigh", "how heavy is the crane", "what is the weight of the crane in the video"]
] + [
    ("released", "crane", w) for w in ["when was the crane released", "when did the crane come out", "what is the release date of this crane"]
] + [("specs", "crane", w) for w in ["what are the specs of the crane", "how tall is the crane", "tell me the dimensions of that crane"]] + [("price", "", "how much does it cost"), ("price", "rig", "how much is this guy's rig")]


@pytest.mark.parametrize("what, noun, said", FACTS)
def test_what_is_asked_of_which_thing(what, noun, said):
    assert thing_asks.wanted(said) == thing_asks.Fact(what, noun)


@pytest.mark.parametrize("said", [
    "how much did he pay for it", "how much does it cost to make the cake", "how long is the video", "what is the crane in this video", "how much do i owe", "how much water does he use",
    "when was the steady cam invented", "why does the crane cost so much", "how much did the crane cost him", "what does he say about the price", "how big is the video file", "who made the crane",
    "how much is he making", "where did he buy the crane", "where can i watch this", "what happens if the crane falls",
])  # fmt: skip
def test_other_questions_are_no_such_fact(said):
    assert thing_asks.wanted(said) is None


@pytest.mark.parametrize("text, noun, name", [
    (NAMED, "crane", CRANE), ("The crane is the Acme TC-26.", "crane", "Acme TC-26"), ("He uses a Sony FX3 camera for this.", "camera", "Sony FX3 camera"), ("It is the Acme Crane 2.", "", "Acme Crane 2"),
    ("He uses a small crane.", "crane", ""), ("He gets the 4K shot with the crane.", "crane", ""), ("The video does not mention a crane.", "crane", ""),
])  # fmt: skip
def test_the_name_in_what_was_said(text, noun, name):
    assert thing_asks.name_in(text, noun) == name


@pytest.mark.parametrize("answer, name", [
    (CRANE, CRANE), (f"The crane in the video is the {CRANE}.", CRANE), ("It's a Sony FX3.", "Sony FX3"), ("The video does not say which model it is.", ""), ("a crane", ""), ("I don't know.", ""),
])  # fmt: skip
def test_the_name_out_of_the_answer_to_the_name_question(answer, name):
    assert thing_asks.said_name(answer) == name


class Lookups:
    def __init__(self, looked):
        self.looked_for, self.looked, self.told = [], looked, []

    async def __call__(self, b, q, **kw):
        self.looked_for.append(q)
        return self.looked


@pytest.mark.parametrize("looked, said", [
    (lookup.Looked(answer="It costs about $500.", sources=[("A shop", "https://shop.example/crane")]), f"For the {CRANE}: It costs about $500."),
    (lookup.Looked(why="nothing found"), f"I could not find the price of the {CRANE}. Shall I search for it in your browser?"),
])  # fmt: skip
def test_what_the_session_says_of_the_look_up(monkeypatch, looked, said):
    s, b, told = at_a_video(), brain(), []
    fake = Lookups(looked)
    s.hidden_lookup, s.can_look_up = fake, lambda _b=None: True

    async def tell(_b, words, **kw):
        told.append(words)

    async def online():
        return False

    s._told = tell
    monkeypatch.setattr("tantis.online.offline", online)
    q = thing_asks.look_up_question(thing_asks.Fact("price", "crane"), CRANE)
    got = asyncio.run(s.thing_lookup(b, q, thing_asks.not_found(thing_asks.Fact("price", "crane"), CRANE), CRANE))
    assert got == said and told == [said] and fake.looked_for == [q]
    if not looked:
        assert s.lookup_offer[1] == q  # "yes" searches for the name


def test_use_look_up_in_front_of_a_video_is_routed_to_the_name(monkeypatch):
    s, b = at_a_video(), brain()
    s.mode, s.can_look_up = "drive", lambda _b=None: True
    assert s.thing_of_video(b, "Can you use look up and find out how much the crane in the video costs?") == thing_asks.Fact("price", "crane")
    for other in ("use look up to find how much a crane costs", "use local AI, how much does the crane in the video cost", "use look up to find who won the race"):
        assert s.thing_of_video(b, other) is None


# ------------------------------------------------------------------ a video command and others
UNMUTE = video_chain.Command("video", "unmute")


def chain(said):
    return video_chain.read(said)


SKIPS = [
    "skip to the final result", "Can you skip to the final result in the video", "jump to the final result", "skip to the part where he shows the result", "go to the part with the test",
    "fast forward to the reveal", "skip to the sponsor",
]
AFTER = [
    ("and then turn up the volume again", "louder"), ("and unmute", "video"), ("and unmute the video", "video"), (", then turn the sound back on", "louder"), ("then turn the volume back up", "louder"),
    ("and then full screen", "video"), ("and then go full screen", "video"), ("and then pause", "video"), ("and then pause the video", "video"), (", play faster", "video"), ("and then turn on captions", "video"),
    ("and then turn up the volume", "louder"), ("after that unmute", "video"),
]  # fmt: skip
WHOLE = [(f"{s} {a.lstrip()}" if not a.startswith(",") else f"{s}{a}", kind) for s in SKIPS for a, kind in AFTER]


@pytest.mark.parametrize("said, kind", WHOLE)
def test_a_skip_and_what_comes_after(said, kind):
    found = chain(said)
    assert found is not None and [c.kind for c in found.then] == [kind] and not found.first and va.video_ask(found.moment).kind == "moment", said


@pytest.mark.parametrize("said", [f"{a} and then {s}" for a in ("unmute", "turn up the volume again", "full screen", "unmute the video") for s in SKIPS])
def test_what_comes_before_the_skip(said):
    found = chain(said)
    assert found is not None and len(found.first) == 1 and not found.then and found.moment


@pytest.mark.parametrize("said, skip", [("skip ahead 30 seconds and unmute", Skip(30, True)), ("unmute then go back 10 seconds", Skip(-10, True))])
def test_a_skip_by_a_time(said, skip):
    found = chain(said)
    assert found is not None and found.skip == skip and [*found.first, *found.then] == [UNMUTE]


@pytest.mark.parametrize("said", [
    "skip to where he explains x and y", "skip to the part where he mixes the flour and water", "skip to the part where he opens the box and plays it", "skip to the part where he stops and then talks about price",
    "skip to the part about cats and dogs", "skip to the final result", "skip to the final result and tell me who won", "skip to the final result and put it in a note", "unmute", "open safari and notes",
    "pause the video and send Kim a message", "what happens when he turns up the volume and leaves", "skip to the part where you can pause and mute", "find a video about cranes and full screen it",
    "turn up the volume", "summarize the video and unmute",
])  # fmt: skip
def test_one_request_stays_one(said):
    assert chain(said) is None, said


def test_the_tasks_of_the_evening_are_read():
    found = chain("Can you skip to the final result and then turn up the volume again?")
    assert found.moment == "Can you skip to the final result" and found.then == [video_chain.Command("louder", "+10", True)]
    assert chain("Skip to the final result and unmute video").then == [UNMUTE]


def moment(**kw):
    return va.VideoAsk("moment", "At what time in the video is the part with the final result? Reply with only the timestamp.", **kw)


@pytest.mark.parametrize("command, muted, button, keys", [
    (video_chain.Command("louder", "+10", True), True, "", ["press m"]),  # muted by "m", the player hides its buttons
    (video_chain.Command("louder", "+10", True), False, "Unmute (m)", ["press m"]),  # ... or says so
    (UNMUTE, False, "Unmute (m)", ["press m"]), (UNMUTE, False, "Mute (m)", []),
])  # fmt: skip
def test_the_panel_is_asked_and_then_the_sound_comes_back(monkeypatch, command, muted, button, keys):
    changed = []
    monkeypatch.setattr("tantis.volume.change", changed.append)
    page = run(moment(then=[command], muted=muted), says=lambda q: "12:12", mute=button)
    assert page.typed_questions and [x for x in page.ran if x == "press m"] == keys and not changed and not page.focus
    assert page.ran[-1] == 'done "Skipped to 12:12"'
    if keys:
        assert page.ran.index("press m") > page.ran.index(left(page)[0]) and "press tab" not in page.ran


def test_the_volume_of_the_mac_when_the_player_has_its_sound(monkeypatch):
    changed = []
    monkeypatch.setattr("tantis.volume.change", changed.append)
    page = run(moment(then=[video_chain.Command("louder", "+10", True)]), says=lambda q: "12:12", mute="Mute (m)")
    assert changed == ["+10"] and "press m" not in page.ran


def test_nothing_follows_a_skip_that_was_not_done():
    page = run(moment(then=[UNMUTE]), says=lambda q: "The video does not show a final result.", mute="Unmute (m)")
    assert "press m" not in page.ran and "not in this video" in page.said_words[-1]


def test_a_skip_by_a_time_and_unmute():
    page = run(va.VideoAsk("chain", "", by=Skip(30, True), then=[UNMUTE]))
    assert "press l" in " ".join(page.ran) and page.ran.index("press m") < len(page.ran) - 1 and page.ran[-1].startswith("done ")


def test_a_key_for_the_player_leaves_the_field_by_a_click():
    """ "Mute the video" with the cursor in the panel's field: a Tab could leave it there."""
    s = at_a_video()
    s.mode, s.state["ax_focus"], s.ax_windows = "drive", {"role": "AXTextArea", "title": "Ask a question..."}, [[0, 0, W, 1000]]

    async def controls(_frame):
        return [dict(role="AXLink", title="YouTube Home", x=20, y=20, w=100, h=30), dict(role="AXButton", title="Mute (m)", x=100, y=600, w=30, h=30)]

    s.controls = controls
    lines = asyncio.run(s.video_keys("mute", None))
    assert lines[0].startswith("click ") and lines[1:] == ["press m"] and instant.empty_spot(asyncio.run(controls(None)), s.ax_windows)




def test_the_keyboard_is_back_before_the_look_up_begins():
    ask = question("How much does the crane cost in the video?")
    page = Page(ask, says=lambda q: f"{NOT_LISTED} {NAMED}")
    ask.shown, seen = True, []

    async def look(*_a):
        seen.append((page.focus, len(left(page))))
        return "said"

    page.look_up_thing = look
    asyncio.run(page.drive())
    assert seen == [(False, 1)] and len(left(page)) == 1


# ------------------------------------------------------------------ the way there, through the session
def started(said, monkeypatch, address=WATCH):
    """What the brain is given for the video, and the fact whose name is wanted."""
    s, b, got = at_a_video(address), brain(), []
    s.mode, s.can_look_up = "drive", lambda _b=None: True

    async def plan(b, t, *a):
        got.append(b.video_question)

    async def quiet(*a, **kw):
        pass

    s.plan, s.publish_tasks, s.label = plan, quiet, quiet
    chain, thing = s.chain_of_video(b, said), s.thing_of_video(b, said)
    run_it = s.chain_or_plan(b, SimpleNamespace(title=said, id=9), chain, None) if chain else s.thing_or_plan(b, SimpleNamespace(title=said, id=9), thing, None) if thing else None
    assert run_it is not None, said
    asyncio.run(run_it)
    return got[0]


def test_the_skip_of_a_compound_command_goes_to_the_panel(monkeypatch):
    ask = started("Can you skip to the final result and then turn up the volume again?", monkeypatch)
    assert ask.kind == "moment" and ask.shown and [c.kind for c in ask.then] == ["louder"] and ask.address == WATCH
    assert "final result" in ask.question and "volume" not in ask.question


def test_use_look_up_goes_to_the_panel_for_the_name(monkeypatch):
    ask = started("Can you use look up and find out how much the crane in the video costs?", monkeypatch)
    assert ask.naming == thing_asks.Fact("price", "crane") and "name and model of the crane" in ask.question


@pytest.mark.parametrize("said", ["Can you skip to the final result and then turn up the volume again?", "Skip to the final result and unmute video"])
def test_no_rule_before_takes_the_compound_command(said):
    s = at_a_video()
    assert instant.match(said, platform="macos", app="Zen") is None and s.as_meant(said, "drive")[0] == said


# ------------------------------------------------------------------ more ways to say it
THINGS = ["light", "tripod", "gimbal", "lens", "microphone", "backpack"]
ASKED = [
    ("price", "how much is the {}"), ("price", "how much does the {} cost"), ("price", "what's the price of that {} in the video"), ("price", "Can you tell me how much this {} costs?"),
    ("price", "what does the {} he is using cost"), ("price", "how much is the {} shown in the video"), ("shop", "where can I buy that {}"), ("shop", "so where do I get the {} from the video"),
    ("weight", "how much does that {} weigh"), ("released", "when did that {} come out"), ("specs", "what are the specifications of the {}"),
]  # fmt: skip


@pytest.mark.parametrize("thing", THINGS)
@pytest.mark.parametrize("what, said", ASKED)
def test_more_ways_to_ask_for_a_fact(thing, what, said):
    assert thing_asks.wanted(said.format(thing)) == thing_asks.Fact(what, thing), said.format(thing)


@pytest.mark.parametrize("said", [
    "how much {} does he need", "what is the {} for", "which {} is better", "how does the {} work", "is the {} expensive to maintain", "how much did she pay for the {}", "how much is it to rent the {} for a day",
    "when was the {} invented", "how long does the {} take to set up", "does he like the {}", "what color is the {}", "how do i make a {}", "why is the {} so expensive", "can the {} hold my camera", "who sells more {}s",
])  # fmt: skip
@pytest.mark.parametrize("thing", THINGS[:4])
def test_more_look_alikes_of_a_fact(thing, said):
    assert thing_asks.wanted(said.format(thing)) is None, said.format(thing)


@pytest.mark.parametrize("said", [
    f"skip to {a}" for a in (
        "the part where he drills and screws it in", "the part where she adds salt and pepper", "the bit about lights and sound", "where they pause for lunch and talk", "the part where he turns it up and it breaks",
        "the section on captions and subtitles", "the part where the screen goes full and then dark", "where he compares the first and the second", "the unboxing and setup", "the part with the black and white footage",
    )
] + [
    f"{a} and {b}" for a, b in (
        ("open youtube", "search for cranes"), ("copy the link", "send it to Kim"), ("take a screenshot", "crop it"), ("like the video", "subscribe"), ("summarize the video", "put it in a note"),
        ("find the price", "tell me"), ("go to the comments", "read the top one"), ("turn off the wifi", "restart"), ("close this tab", "open mail"), ("what did he say", "why"),
    )
] + [
    f"skip to the part where he {a}" for a in (
        "stops and plays it back", "shows the mic and mutes it", "sits down and then starts over", "leaves and then comes back", "opens it and makes it faster",
    )
])  # fmt: skip
def test_more_requests_that_are_one(said):
    found = chain(said)
    assert found is None or not (found.first or found.then), (said, found)
