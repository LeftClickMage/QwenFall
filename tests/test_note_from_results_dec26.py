"""26 December, 12:49: "Do some research about the ... water bottle ... And put that research into a new note." wrote Google's row of
filters into the note ("On sale", "17 - 25 ounce", "Reviews", "Cap"), with a whole AI Overview on the page. All pages here are made up."""

import asyncio
from types import SimpleNamespace

import pytest
from test_several_websites_dec25 import Browser

from qwenfall.brain import noted, steps
from qwenfall.commands import parse_line

SAID = "Do some research about the Brimo desk lamp. B-R-Y-M-O desk lamp. And put that research into a new note."
CHIPS = ["On sale", "12 \u2013 18 inch", "18 \u2013 24 inch", "Reviews", "Clamp", "Over 24 inch", "Under 12 inch", "Nearby", "Dimmable"]
TOP = [
    "Inbox (3)", "Brimo desk lamp - Google Search", "AI Mode", "All", "Shopping", "Images", "Short videos", "News", *CHIPS,
    "These are results for", "BRYMO", " desk lamp B-R-Y-M-O desk lamp", "Search instead for", "Brimo desk lamp B-R-Y-M-O desk lamp",
]  # fmt: skip
OVERVIEW = [
    "AI Overview", "BRYMO makes ", "aluminium LED desk lamps ranging from clip-on lights to self-dimming models", ", with U.S. pricing starting around $34.50 on the ", "BRYMO official store", ".",
    "Popular Models",
    "\u2022", "BRYMO Arc 2", ": All-in-one lamp with daylight sensor and wireless charging; typically $149 in 16 inch and 22 inch sizes, averaging 4.3/5 stars.",
    "\u2022", "BRYMO Clip", ": Everyday clip-on light starting around $34.50\u2013$42.95 depending on arm and size.", "Lampwire.example +5",
    "What to Watch For",
    "\u2022", "Common complaints", ": Reviews and ", "r/brymolamps user experiences", " occasionally flag stiff joints and a loose clamp.", "Reddit \u00b7 r/brymolamps +3",
]  # fmt: skip
AFTER = ["Show more", "AI can make mistakes, so double-check responses", "Ask anything", "Sponsored", "Huge lamp sale this week only with free shipping on every order.", "BRYMO | Desk lamps for work"]
NOTE = """B-R-Y-M-O desk lamp
BRIMO makes aluminium LED desk lamps.
- The Arc 2 has a daylight sensor and costs about $149.
- The Clip starts at $34.50.
- The Pro costs $999 and is the best one.
- The Zenith model glows in the dark.
- Reviews flag stiff joints and a loose clamp."""
HEAD = {"role": "AXHeading", "title": "AI Overview", "x": 120, "y": 300, "w": 100, "h": 20}


def more(y, x=400, **kw):
    return {"role": "AXButton", "title": "Show more", "x": x, "y": y, "w": 100, "h": 30, "enabled": True, **kw}


class Google(Browser):
    """The page of results; `looks`: what its text is at each look, the last one stays."""

    def __init__(self, *looks, pages=None, task=SAID, controls=()):
        super().__init__(task, pages or {})
        self.looks, self._searched, self.eyes, self.shown = list(looks), "Brimo desk lamp", object(), list(controls)

    async def read(self):
        if "google" in self.at:
            return (self.looks.pop(0) if len(self.looks) > 1 else self.looks[0]), CHIPS
        return self.texts.get(self.at, []), []

    async def _controls_now(self, _frame):
        return self.shown


@pytest.fixture(autouse=True)
def asked(monkeypatch):
    seen, real, now = [], asyncio.sleep, [0.0]

    async def ask(_provider, prompt, frame, *_a, **_k):
        seen.append((prompt, frame))
        if frame is not None:  # what the 4B made of the picture: the filters
            return "none" if "best three" in prompt else "\n".join(["Brimo desk lamp", *(f"- {c}" for c in CHIPS)])
        return NOTE if "Write a note" in prompt else ""

    async def passes(seconds):
        now[0] += seconds
        await real(0)

    monkeypatch.setattr(steps, "blank_page", lambda *_: False)
    monkeypatch.setattr(steps, "_ask", ask)
    monkeypatch.setattr(noted, "_ask", ask)
    monkeypatch.setattr(steps, "asyncio", SimpleNamespace(sleep=passes))
    monkeypatch.setattr(steps, "time", SimpleNamespace(monotonic=lambda: now[0]))
    return seen


def note_of(end):
    return "".join(parse_line(line).args["text"] for line in end.split("\n") if line.startswith("type")).split("\n")


def test_the_note_is_the_overview_and_not_the_filters(asked):
    page = Google(TOP, TOP, [*TOP, "AI Overview", "Searching"], [*TOP, *OVERVIEW[:4]], [*TOP, *OVERVIEW, *AFTER], task="Look up the Brimo desk lamp and put a summary in a new note")
    end = asyncio.run(page.go())
    assert end.startswith('open "Notes"\npress cmd+n\ntype ') and end.endswith('done "Saved in a new note"')
    assert note_of(end) == [
        "BRYMO desk lamp",  # the user's spelling is not the page's
        "BRYMO makes aluminium LED desk lamps.",
        "- The Arc 2 has a daylight sensor and costs about $149.",
        "- The Clip starts at $34.50.",
        "- Reviews flag stiff joints and a loose clamp.",  # $999 and the Zenith are nowhere on the page
        "(From Google's AI Overview)",
    ]
    prompt, frame = asked[-1]
    assert frame is None and "stiff joints" in prompt and not [c for c in (*CHIPS[:3], *CHIPS[4:], "Lampwire.example", "Reddit", "free shipping", "Show more") if c in prompt.split("---")[1]]


def test_a_folded_overview_is_unfolded_first():
    page = Google([*TOP, *OVERVIEW[:10], *AFTER], controls=[more(120), HEAD, more(900), more(640)])
    line, text = asyncio.run(page._ai_overview())
    assert line == 'click 312 728 "Show more"' and text == ""
    page.looks = [[*TOP, *OVERVIEW, *AFTER]]
    line, text = asyncio.run(page._ai_overview())
    assert line == "" and text.endswith("a loose clamp.") and text.startswith("BRYMO makes aluminium LED")


@pytest.mark.parametrize("controls", [[], [more(640)], [HEAD], [HEAD, more(200)], [HEAD, more(1000)], [HEAD, more(640, 1300)], [HEAD, more(640, role="AXLink")]])
def test_another_show_more_is_left_alone(controls):
    assert noted.show_more(controls, 900) is None


def test_nothing_but_filters_makes_no_note(asked):
    end = asyncio.run(Google(TOP).go())
    assert "Notes" not in end and end.startswith("answer ") and "I wrote none" in end and not any("Write a note" in p for p, _ in asked)


def test_without_an_overview_the_results_are_read():
    found = ["BRYMO makes an aluminium desk lamp called the Arc 2 for $149 in two sizes, with a daylight sensor.", "The BRYMO Clip is a clip-on lamp that starts at $34.50, says the shop on its own page.",
             "Reviews of the BRYMO lamps flag stiff joints and a loose clamp after some months of use."]  # fmt: skip
    note = note_of(asyncio.run(Google([*TOP, *found]).go()))
    assert note[0] == "BRYMO desk lamp" and "From the search results" in note[-1] and "- On sale" not in note


def test_a_page_is_read_as_text(asked):
    text = ["Menu", "Home", "Shop", "Arc 2 costs $149 and has a daylight sensor that dims the lamp by itself in the evening.", "The BRYMO Clip starts at $34.50 and is made for tables of up to 2 inches.",
            "Owners complain of stiff joints and a loose clamp, as many reviews of the lamp say."]  # fmt: skip
    page = Google(TOP, pages={"https://brymo.example": text})
    page.at, page._results_said = "https://brymo.example", tuple(TOP)
    said = asyncio.run(page._from_page(page.ring.newest()))
    assert said.startswith("BRYMO desk lamp\n") and "Home" not in asked[-1][0].split("---")[1] and page._page_read


def test_a_picture_of_filters_is_no_note():
    page = Google(TOP)
    page.page_text = None
    assert asyncio.run(page._from_page(page.ring.newest())) == ""


@pytest.mark.parametrize("texts", [TOP, [*TOP, "AI Overview", "Generating"], [*TOP, "AI Overview", "Can't generate an AI overview right now. Try again later.", *AFTER], []])
def test_no_overview(texts):
    assert noted.overview(texts) == ""


@pytest.mark.parametrize(("line", "kept"), [
    ("- It costs $149.", True), ("- It costs $1490.", False), ("- It costs 149 dollars and weighs 3 pounds.", False), ("- Made by Lumora in Denmark.", False),
    ("- On sale", False), ("- The ARC 2 is the big one.", True),
])  # fmt: skip
def test_each_line_is_checked(line, kept):
    text = noted.overview([*OVERVIEW, *AFTER])
    made = noted.checked(f"BRYMO desk lamp\nA lamp of aluminium.\n- It has a daylight sensor.\n- It has stiff joints.\n{line}", text)
    assert (line in made) is kept and made.count("\n") == 3 + kept


@pytest.mark.parametrize("said", ["none", "None.", "", "BRYMO desk lamp", "BRYMO desk lamp\n- A lamp of aluminium."])
def test_too_little_is_no_note(said):
    assert noted.checked(said, noted.overview(OVERVIEW)) == ""
