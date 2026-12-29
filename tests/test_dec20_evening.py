"""20 December, evening (21:21 to 21:38): the owner's seven points."""

import asyncio
from types import SimpleNamespace

import pytest

from tantis import instant
from tantis.brain import exam as ex
from tantis.brain import steps
from tantis.brain.answers import chat_with
from tantis.commands import NORM1000
from tantis.types import Frame


class Page(steps.Steps):
    """A screen of 1440 x 900 whose controls the test sets."""

    def __init__(self, task, app="Safari", controls=()):
        self.task, self.provider, self.eyes, self.table, self.space = (
            task,
            SimpleNamespace(brief=True),
            object(),
            None,
            NORM1000,
        )
        self.cfg = SimpleNamespace(dry_run=False, guide=False)
        self.app, self.shown = app, list(controls)
        self.frame = Frame(b"", 1440, 900, 1.0, seq=1)
        self.ring = SimpleNamespace(newest=lambda: self.frame, changes=1)
        self._ran, self._ran_changes, self._result, self._page_answer = [], [0], None, ""
        self._screens, self._clicks, self.feedback, self.events = 0, [], [], []
        self._chat_find, self._facts_frame, self._site = "", None, None
        self._typed, self._lost = [], []
        self._chat_clicked, self._in_chat, self._held_message = False, False, ""
        self.controls = self._controls
        self.page_text = None

    async def _controls(self, frame):
        return self.shown

    def frontmost_app(self):
        return self.app

    def _stopping(self):
        return False

    def _log(self, *a, **kw):
        self.events.append((a, kw))

    async def _controls_now(self, frame):
        return self.shown

    async def _new_frame(self, before, seconds, same=None):
        return self.ring.newest()


def button(title, x, y, w=120, h=40, role="AXButton", **kw):
    return dict(role=role, title=title, x=x, y=y, w=w, h=h, enabled=True, **kw)


# 1 ---------------------------------------------------------------- research
def test_a_tab_in_the_sidebar_is_no_search_result():
    """21:21: "do research on a hamburger": the eyes pointed at Safari's sidebar, and the Filmhub tab came up."""
    controls = [
        button("Filmhub", 10, 140, 40, 40, role="AXRadioButton"),
        dict(role="AXComboBox", value="hamburger research", x=500, y=110, w=700, h=50, enabled=True),
        dict(role="AXLink", title="Hamburger - Wikipedia", x=520, y=600, w=400, h=30, enabled=True),
    ]
    assert steps.not_a_result(controls, (30, 160))["title"] == "Filmhub"
    assert steps.not_a_result(controls, (600, 610)) is None  # on the link
    assert steps.not_a_result(controls, (60, 400)) is not None  # left of the search field: the sidebar
    assert steps.not_a_result(controls, (560, 700)) is None


def test_the_address_bar_of_a_narrow_window_does_not_count_as_the_search_field():
    controls = [dict(role="AXTextField", value="google.com/search?q=hamburger", x=400, y=50, w=500, h=40, enabled=True)]
    assert steps.not_a_result(controls, (150, 500)) is None


# 2 ---------------------------------------------------------------- Messages
@pytest.mark.parametrize(
    ("task", "who", "searched"),
    [
        (
            "Can you find out what an aperture is and then send a message to Jordan2 on iMessage? Jordan REED onMessages?",
            "Jordan",
            "Jordan REED",
        ),
        ("Text Jordan Reed that I am late", "Jordan", "Jordan Reed"),
        ("Send a message to the Jordan and Casey group chat saying hi", "Jordan and Casey", "Jordan and Casey"),
        ("Message Sarah saying hi", "Sarah", "Sarah"),
    ],
)
def test_the_name_typed_into_messages_search(task, who, searched):
    assert chat_with(task) == who
    assert steps.search_name(task, who) == searched


def test_messages_search_types_the_name_and_clicks_the_top_conversation(monkeypatch):
    """21:22: Messages was opened ten times, and Jordan Reed was never found in the list."""
    page = Page(
        "Send a message to Jordan Reed saying I'll be late",
        app="Messages",
        controls=[button("", 100, 60, 200, 30, role="AXTextField", placeholder="Search")],
    )
    first = asyncio.run(page._find_chat(page.frame))
    assert first.split("\n")[0].startswith("click ") and first.endswith('press cmd+a\ntype "Jordan"')  # 28 December: one word; the other may be heard wrong
    page.shown = [
        dict(role="AXStaticText", title="Conversations", x=100, y=110, w=200, h=20, enabled=True),
        dict(role="AXCell", title="Messages with: Jordan Miles Reed", x=100, y=90, w=300, h=30, enabled=True),
        dict(role="AXCell", title="Jordan Miles Reed", x=100, y=140, w=300, h=30, enabled=True),
        dict(role="AXCell", title="Jordan and Casey", x=100, y=175, w=300, h=30, enabled=True),
    ]
    second = asyncio.run(page._find_chat(page.frame))
    assert second == 'click 153 172 "Jordan Miles Reed"'  # the conversation, not the messages found in it


def test_a_held_message_is_sent_once_their_conversation_is_seen_open():
    page = Page(
        "Find out what an aperture is and send a message to Jordan Reed",
        app="Messages",
        controls=[button("", 300, 850, 600, 30, role="AXTextArea", placeholder="iMessage")],
    )
    page._chat_find, page._chat_clicked, page._held_message = (
        "picked",
        True,
        'type "An aperture is the opening that lets light into a camera."',
    )

    async def check(frame):
        page._chat_clicked, page._in_chat, page._held_message = False, True, ""

    page._check_chat = check
    written = asyncio.run(page._find_chat(page.frame))
    assert written.split("\n")[1:] == ['type "An aperture is the opening that lets light into a camera."']
    page.shown[0]["value"] = "An aperture is the opening that lets light into a camera."
    sent = asyncio.run(page._find_chat(page.frame))
    assert sent.split("\n") == ["press return", 'done "Message sent to Jordan"']
    assert asyncio.run(page._find_chat(page.frame)) == ""  # once


def test_the_facts_for_the_message_come_from_the_page_that_had_them(monkeypatch):
    page = Page("Can you find out what an aperture is and then send a message to Jordan Reed?", app="Safari")
    assert asyncio.run(page._find_chat(page.frame)) == "" and page._facts_frame is page.frame

    async def ask(_provider, prompt, frame, *a, **kw):
        assert frame is page._facts_frame and "for Jordan" in prompt
        return "An aperture is the opening in a lens that lets light in."

    monkeypatch.setattr(steps, "_ask", ask)
    page.app = "Messages"
    asyncio.run(page._find_chat(page.frame))
    assert page._held_message == 'type "An aperture is the opening in a lens that lets light in."'


# 3 ---------------------------------------------------------------- a site in a browser
@pytest.mark.parametrize(
    ("task", "link"),
    [
        ("Open boiler exams on Safari.", "https://boilerexams.com"),
        ("Can you open YouTube in Chrome?", "https://www.youtube.com"),
    ],
)
def test_a_site_in_the_browser_named_is_opened_without_the_model(task, link):
    """21:24: 21 s and three looks of the model; now the address, and done once the page shows."""
    page = Page(task)
    assert asyncio.run(page._open_site(page.frame, 1)) == f'open "{link}"'
    page.frame = Frame(b"x", 1440, 900, 2.0, seq=2)
    assert asyncio.run(page._open_site(page.frame, 2)).startswith('done "Opened ')


@pytest.mark.parametrize(
    "task", ["Open the notes app on my Mac", "Open the file in Safari and tell me what it says", "Open boiler exams"]
)
def test_other_opens_are_left_alone(task):
    page = Page(task)
    assert asyncio.run(page._open_site(page.frame, 1)) == ""


# 4 ---------------------------------------------------------------- the link under Next
def test_a_question_shaped_link_is_no_dialog(monkeypatch):
    """21:28: "What do we do with your submission?" under Scratchpad, Retry and Next stopped the run."""

    async def after(_provider, frame):
        return "dialog"

    monkeypatch.setattr(ex, "after_submit", after)
    page = Page("Solve every question, press submit and next")
    page.shown = [
        button("Scratchpad", 900, 800),
        button("Retry", 1050, 800),
        button("Next", 1200, 800),
        dict(role="AXLink", title="What do we do with your submission?", x=1000, y=860, w=300, h=20, enabled=True),
    ]
    e = ex.Exam(float("inf"), True, stage="sent", number=1, letter="C")
    assert asyncio.run(page._exam_sent(e, page.frame)) is None and e.stage == "next"


def test_a_real_dialog_still_asks_the_user(monkeypatch):
    async def after(_provider, frame):
        return "dialog"

    async def asks(_provider, frame):
        return "Include your user ID?", "Include, Don't include"

    monkeypatch.setattr(ex, "after_submit", after)
    monkeypatch.setattr(ex, "what_it_asks", asks)
    page = Page("Solve every question, press submit and next")
    page.shown = [button("Include", 600, 500, layer="dialog"), button("Don't include", 760, 500, layer="dialog")]
    e = ex.Exam(float("inf"), True, stage="sent", number=1, letter="C")
    assert asyncio.run(page._exam_sent(e, page.frame)).startswith(
        'say "The page asks you something: Include your user ID?'
    )


# 5 ---------------------------------------------------------------- the question to Gemini
RELAYED = [
    "Do not answer the problem. Look at the problem, turn it into text, and put it into Gemini on the right side of the screen. Then look at the answer Gemini gives you and then select that answer on the left side of the screen.",
    "I have both of those jams open on the left and Gemini open on the right. Can you copy the question from the left side and then put it on Gemini and then pick the correct answer from Gemini, press submit, and go next?",
]


def test_a_question_for_gemini_is_relayed_not_solved_here():
    assert [ex.relay_to(t) for t in RELAYED] == ["Gemini", "Gemini"]
    assert ex.exam_request(RELAYED[0]) == (1, False)
    assert ex.exam_request(RELAYED[1]) == (float("inf"), True)
    assert ex.relay_to("Can you go through every single question, solve it, press submit and next") == ""
    assert ex.relay_to("Ask Gemini what the capital of France is") == ""  # no question on a page


def test_the_question_goes_into_gemini_and_its_letter_is_picked_on_the_left(monkeypatch):
    """21:33: the 4B clicked the question page, typed it there line by line with Return, twice."""
    copied = "lim x->inf f(x) = -inf is true for which of the following functions? A) (10-5x)/x B) (x+18)/(-x+6) C) (18-x^2)/(9x)"

    async def copy(_provider, frame, seconds=120.0):
        return copied

    monkeypatch.setattr(ex, "copy_question", copy)
    monkeypatch.setattr(steps, "CHAT_WAIT_S", 5.0)
    real_sleep = asyncio.sleep
    monkeypatch.setattr(steps.asyncio, "sleep", lambda s: real_sleep(0))
    field = dict(role="AXTextArea", title="", placeholder="Ask Gemini", x=1100, y=820, w=500, h=40, enabled=True)
    page = Page(RELAYED[0], controls=[field])
    e = ex.Exam(1, False, number=1, via="Gemini")
    sent = asyncio.run(page._exam_read(e, page.frame))
    click, wait, again, typed, ret = sent.split("\n")
    assert (wait, again) == ("wait 700", click)  # no windows known: the first may only bring the chat forward
    assert click == 'click 938 933 "Ask Gemini"' and typed == f'type "{copied}{ex.ASK_LINE}"' and ret == "press return"
    assert e.stage == "wait"

    async def text():
        return (
            ["Hey! How can I help you today?", copied + ex.ASK_LINE, "Answer: C", "For C, the leading term is -x/9."],
            [],
        )

    page.page_text = text
    assert asyncio.run(page._exam_wait(e, page.frame)) is None and (e.letter, e.stage) == ("C", "choose")
    page.shown = [
        field,
        button("A f(x)=(10-5x)/x", 120, 300, 900, 80),
        button("C f(x)=(18-x^2)/(9x)", 120, 500, 900, 80),
        dict(role="AXStaticText", title="C", x=1150, y=700, w=20, h=20, enabled=True),
    ]
    assert asyncio.run(page._exam_choose(e, page.frame)) == 'click 111 600 "choice C"'


def test_gemini_reply_letters():
    asked = "Which of these? A) 1 B) 2"
    assert ex.chat_answer(["older Answer: A", asked + ex.ASK_LINE, "**Answer: B**"], asked) == "B"
    assert ex.chat_answer([asked + ex.ASK_LINE, "Thinking"], asked) == ""
    assert ex.chat_answer([asked + ex.ASK_LINE, "The correct answer is (C) because"], asked) == "C"


# 6 ---------------------------------------------------------------- theater mode
@pytest.mark.parametrize(
    ("said", "want"),
    [
        ("Can you open theater mode?", "theater"),
        ("Can you open theater mode on YouTube?", "theater"),
        ("Activate theater mode.", "theater"),
        ("theater mode", "theater"),
        ("Deactivate theater mode", "theater_off"),
        ("Exit theater mode", "theater_off"),
        ("Turn off theater mode on this video", "theater_off"),
        ("turn theater mode off", "theater_off"),
    ],
)
def test_theater_mode_presses_t(said, want):
    """21:36: "Can you open theater mode?" opened Spotlight and typed "theater mode"."""
    intent = instant.match(said, app="Safari")
    assert (intent.kind, intent.text) == ("video", want)
    assert instant.video_lines(want, [button("Pause (k)", 0, 0)], True) == ["press t"]


def test_theater_mode_already_so_presses_nothing():
    assert instant.video_lines("theater", [button("Default view (t)", 0, 0), button("Pause (k)", 0, 0)], True) == []
    window, player = [100, 30, 1200, 900], [button("Theater mode (t)", 0, 0), button("Pause (k)", 0, 0)]
    beside, wide, narrow = (dict(button("Full screen (f)", x, 700), w=30) for x in (840, 1250, 1225))
    assert instant.video_lines("theater_off", [*player, beside], True, window=window) == [] == instant.video_lines("theater_off", [*player, narrow], True, window=window)
    # 23 December: the button says "Theater mode (t)" in theater mode too. The player is as wide as the page then.
    assert instant.video_lines("theater_off", [*player, wide], True, window=window) == ["press t"] == instant.video_lines("theater", [*player, beside], True, window=window)
    assert instant.video_lines("theater", [*player, wide], True, window=window) == []
    assert instant.video_lines("theater_off", player, True) == ["press t"]  # it cannot be told


@pytest.mark.parametrize(
    ("said", "copied"),
    [
        ("<lim x->inf f(x) = -inf? A) 1 B) 2", "lim x->inf f(x) = -inf? A) 1 B) 2"),
        ("<Question 1> lim x->inf f(x) = -inf? A) 1 B) 2", "Question 1: lim x->inf f(x) = -inf? A) 1 B) 2"),
        ("none", ""),
    ],
)
def test_the_copied_question_is_tidied(monkeypatch, said, copied):
    """The bench of 20 December: the 4B copied the form of the reply's "<" too."""

    async def ask(*a, **kw):
        return said

    monkeypatch.setattr(ex, "_ask", ask)
    assert asyncio.run(ex.copy_question(None, Frame(b"", 1, 1, 0.0))) == copied


@pytest.mark.parametrize(
    ("task", "chat", "asked"),
    [
        (
            "Can you go through this boiler exams uh exam? Look at the question that ask a Gemini for an answer and then press that answer and then press submit, and then when you press submit, press next to go to the next question.",
            "Gemini",
            (float("inf"), True),
        ),
        ("Use Gemini to answer each question, pick the answer, submit and go next", "Gemini", (float("inf"), True)),
        ("Get the answer for this question from Gemini and select it", "Gemini", (1, False)),
        ("Pick whatever Gemini says for every question and press submit", "Gemini", (float("inf"), True)),
        ("Check with ChatGPT on the right for this question and click that answer", "ChatGPT", (1, False)),
        ("Have Gemini solve the question, then select its answer", "Gemini", (1, False)),
    ],
)
def test_more_ways_to_say_ask_gemini(task, chat, asked):
    """22:21: "ask a Gemini for an answer", as speech heard it, went to the thinking model, which took minutes."""
    assert ex.relay_to(task) == chat
    assert ex.exam_request(task) == asked


@pytest.mark.parametrize(
    "task",
    [
        "Open Gemini",
        "What is Gemini?",
        "Ask Gemini what the capital of France is",
        "Copy this question into a note",
        "I was thinking of switching the thinking model to Gemini for the questions",
    ],
)
def test_gemini_named_without_a_question_to_relay(task):
    assert ex.relay_to(task) == ""
