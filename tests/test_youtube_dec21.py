"""YouTube on the evening of 21 December 2026: the views of a video, the Ask
panel that was scrolled past, the star and the flag, theater mode."""

import asyncio
from types import SimpleNamespace

import pytest

from qwenfall import instant
from qwenfall.brain import video_asks as va
from qwenfall.brain.videos import pick_for
from qwenfall.brain.views import Views, asks_views, of_the_open_one, views_for, with_views
from qwenfall.commands import parse_line
from qwenfall.server.session import Session
from test_failed_runs_dec19 import _live, as_brain_host
from test_video_asks import LINES, Model, Page, el, run

SCREEN = SimpleNamespace(width=1568, height=1018, seq=1)
INF = float("inf")


@pytest.mark.parametrize(
    "said, low, high, about",
    [
        ("Press on a video with over 500,000 views", 5e5, INF, ""),
        ("Click a video that has more than 1.2 million views", 1.2e6, INF, ""),
        ("Can you find me a video about cameras with at least 100k views and play it?", 1e5, INF, "cameras"),
        ("Play a video with under two thousand views", 0, 2000, ""),
        ("Open a video with 1M views or more", 1e6, INF, ""),
    ],
)  # fmt: skip
def test_how_many_views(said, low, high, about):
    assert views_for(said) == (Views(low, high), about) and pick_for(said).views == Views(low, high)


@pytest.mark.parametrize(
    "said",
    [
        "Play the first video",
        "How many views does this video have?",
        "Get 500 views on my video",
        "Write a post about 1 million views",
    ],
)
def test_no_video_is_picked_by_its_views(said):
    assert views_for(said) is None


def text(value, x, y, w=60):
    return dict(role="AXStaticText", value=value, x=x, y=y, w=w, h=18, enabled=True)


def link(title, x, y):
    return dict(role="AXLink", title=f"{title} 12 minutes", x=x, y=y, w=500, h=44, enabled=True)


RESULTS = [
    link("A small one about cats", 600, 200), text("12K", 600, 250, 30), text("10h ago", 640, 250),
    link("A big one about dogs", 600, 450), text("580K", 600, 500, 36), text("3mo ago", 645, 500),
    link("The biggest one of all", 600, 700), text("63 million views", 600, 750, 110), text("7", 900, 750, 10),
]  # fmt: skip


def hunting(monkeypatch, controls, hunt):
    as_brain_host(monkeypatch, "macos")
    brain, provider, _, _ = _live("", platform="macos")
    provider.brief = True

    async def now(_frame):
        return controls

    async def wait_for(*_a):
        return None

    brain._controls_now, brain._hunt, brain._started = now, hunt, brain.clock.now()
    brain.ring = SimpleNamespace(newest=lambda: SCREEN, wait_for=wait_for)
    return brain


def test_the_views_beside_the_age_and_in_words():
    links = [(c["title"], c) for c in RESULTS if c["role"] == "AXLink"]
    assert [(n, said) for _, _, n, said in with_views(links, RESULTS, 1018)] == [
        (12e3, "12K views"),
        (580e3, "580K views"),
        (63e6, "63 million views"),
    ]


def test_the_first_with_that_many_is_clicked(monkeypatch):
    hunt = pick_for("Press on a video with over 500,000 views")
    brain = hunting(monkeypatch, RESULTS, hunt)
    line = asyncio.run(brain._next_screen(hunt))
    assert (
        line == f"click {round(800 / 1.568)} {round(472 / 1.018)}"
        and hunt.stage == "clicked"
        and hunt.seen_views == "580K views"
    )


def test_none_has_them_then_further_down(monkeypatch):
    hunt = pick_for("Press on a video with over 90 million views")
    brain = hunting(monkeypatch, RESULTS, hunt)
    assert asyncio.run(brain._next_screen(hunt)) == "scroll 500 500 0 600"
    asyncio.run(brain._next_screen(hunt))
    assert asyncio.run(brain._next_screen(hunt)).startswith("say ") and hunt.stage == "over"  # the page moves no more


def test_a_question_about_the_views():
    assert asks_views("How many views does this video have?") and asks_views("What's the view count?")
    assert not asks_views("How many views do I need to make money?") and not asks_views(
        "How many views does this channel have in total?"
    )
    assert of_the_open_one(["Title", "692K views  3mo ago", "12K views"]) == "692K views"


# The Ask panel ---------------------------------------------------------------
def test_a_scroll_that_code_measured_goes_that_far(monkeypatch):
    brain = hunting(monkeypatch, [], None)
    line = "scroll 784 509 0 300"
    cmd = parse_line(line, width=1568, height=1018)
    assert brain._over_the_page(cmd, SCREEN).raw == "scroll 784 509 0 814"
    brain._measured = True
    assert brain._over_the_page(cmd, SCREEN).raw == line


@pytest.mark.parametrize(
    "said",
    ["Can you skip to what he is sorry about?", "Skip to why he quit", "Skip to how she fixed it", "Jump to who won"],
)
def test_skip_to_what_is_a_moment(said):
    assert va.video_ask(said).kind == "moment"


def test_without_the_star_the_three_dots_are_left_alone():
    """The owner: "sometimes the star isn't there, and it presses the flag" (Report, behind the dots)."""
    end, page = run("Summarize this video", Model("It is about words."))
    assert "Answered from the transcript" in end and LINES[1] in page.provider.asked[-1]
    assert not [r for r in page.ran if "More actions" in r or "Report" in r or r == "press escape"]


PRICE = "Skip to where he talks about the price"


class Open(Page):
    """The Ask panel is open from the request before. `chip`: a suggested question
    lies half under its field. `lost`: the field is not in sight until the panel
    is opened anew. `below`: theater mode, the panel is under the video. `deaf`:
    the first press does nothing."""

    def __init__(self, chip=False, lost=False, below=False, deaf=False):
        super().__init__(PRICE, Model("no"), ask="row")
        self.state, self.chip, self.lost, self.below, self.deaf = "page" if deaf else "panel", chip, lost, below, deaf

    async def controls(self, frame):
        got = [c for c in await super().controls(frame) if c["role"] != "AXTextField"]
        if self.state == "panel" and not self.lost and (not self.below or self.depth >= 250):
            got.append(dict(role="AXTextArea", title="Ask a question...", x=1000, y=703, w=374, h=35, enabled=True))
        if self.state == "panel":  # it leaves the page
            got.append(dict(role="AXLink", title="Ask Gemini", x=1100, y=560, w=93, h=21, enabled=True))
        return got + (
            [dict(role="AXButton", title="How is it set up?", x=1010, y=694, w=241, h=33)] if self.chip else []
        )

    async def page_text(self):
        texts, buttons = await super().page_text()
        return texts + (["AI can make mistakes, so double-check it."] if self.state == "panel" else []), buttons

    def act(self, cmd, line):
        if '"Ask"' in line and self.deaf:
            self.deaf = False
            return
        self.lost = self.lost and '"Ask"' not in line
        super().act(cmd, line)


def opened(**kw):
    page = Open(**kw)
    end = asyncio.run(page.go())
    assert end == 'done "Skipped to 3:10"' and page.question.startswith("At what time")
    assert not [r for r in page.ran if "Ask Gemini" in r]
    down = [r for r in page.ran if r.startswith("scroll") and int(r.split()[-1]) > 0]
    return [r for r in page.ran if '"Ask"' in r], down, page


@pytest.mark.parametrize("chip", [False, True])
def test_an_open_panel_is_used_and_the_page_stays(chip):
    """23:10: "Skip to where he talks about the price" scrolled away from the open panel."""
    stars, scrolls, page = opened(chip=chip)
    assert not stars and not scrolls
    y = int(page.ran[0].split()[2]) * 900 / 1000
    assert 703 < y < 738 and (not chip or y >= 727)  # in the field, not on the question over it


def test_the_star_is_pressed_again_until_the_panel_is_there():
    stars, scrolls, _ = opened(lost=True)  # the first press closes it, the second opens it
    assert len(stars) == 2 and not scrolls
    stars, scrolls, _ = opened(deaf=True)
    assert len(stars) == 2 and not scrolls


def test_below_the_video_it_scrolls_once():
    stars, scrolls, _ = opened(below=True)
    assert len(stars) == 2 and len(scrolls) == 1


def test_it_never_scrolls_on_and_on_for_the_field():
    page = Open(below=True)
    page.act = lambda cmd, line: None if cmd.verb == "scroll" and cmd.args["dy"] > 0 else Open.act(page, cmd, line)
    asyncio.run(page.go())
    first = next(i for i, r in enumerate(page.ran) if "-9000" in r)  # given up: back up, and to the transcript
    assert len([r for r in page.ran[:first] if r.startswith("scroll")]) == 2


# Theater mode ----------------------------------------------------------------
def test_a_player_whose_buttons_are_named_twice():
    """Safari: the name as the title and as the label. "That only works for a video in the browser"."""
    controls = [dict(role="AXButton", title=n, label=n) for n in ("Play (k)", "Theater mode (t)")]
    assert instant.video_lines("theater", controls, True)[-1] == "press t"
    controls[1] = dict(role="AXButton", title="Default view (t)", label="Default view (t)")
    assert instant.video_lines("theater", controls, True) == []


BAR = [
    el("Guide", 20, 90), dict(role="AXLink", title="YouTube Home", x=90, y=92, w=90, h=24, enabled=True), dict(role="AXComboBox", title="Search", x=520, y=88, w=400, h=36, enabled=True),
    el("Search", 920, 88), el("Search with your voice", 990, 88), el("Create", 1330, 88), el("Notifications", 1420, 88), el("Account", 1490, 88),
]  # fmt: skip


def test_the_click_before_it_hits_nothing():
    x, y = instant.empty_spot(BAR, [[0, 0, 1568, 1018]])
    assert not [b for b in BAR if b["x"] <= x <= b["x"] + b["w"] and b["y"] <= y <= b["y"] + b["h"]] and 88 <= y <= 124
    assert instant.empty_spot(BAR[2:], [[0, 0, 1568, 1018]]) is None  # another page
    assert instant.empty_spot(BAR, []) is None


@pytest.mark.parametrize("controls, first", [(BAR, "click"), (BAR[2:], "press tab")])
def test_theater_mode_leaves_the_ask_panel_first(controls, first):
    async def now(*_a, **_kw):
        return [
            *controls,
            dict(role="AXButton", title="Play (k)", label="Play (k)", x=20, y=600, w=30, h=30, enabled=True),
        ]

    me = SimpleNamespace(
        state={"frontmost_app": "Safari", "ax_focus": {"role": "AXTextArea"}},
        ax_windows=[[0, 0, 1568, 1018]],
        capabilities={"ax.query"},
        local=False,
        controls=now,
    )
    lines = asyncio.run(Session.video_keys(me, "theater", SCREEN))
    assert lines[0].startswith(first) and lines[-1] == "press t"
