"""26 December: "Generate a list of the 10 apps this YouTuber talks about and what they do." Ask answers with a list: the name in bold,
its times as links, then what it does, each a text of its own. All of it is taken, and only once it is whole. The apps are made up."""

import asyncio

import pytest

from tantis.brain import steps
from tantis.brain import video_asks as va
from test_ask_panel_dec26 import FOOT, reading

ASKED = "Generate a list of the 10 apps this YouTuber talks about and what they do. Answer in a concise way."
READY = ["What are people commenting?", "List all apps mentioned?", "Which apps are completely free?", "How does Pausa work?"]
NAMES = ["Sendling", "Notecrib", "Pausa", "Tidemark", "Foldy", "Lumenote", "Parcelbee", "Quietly", "Rootcast", "Zipfern"]
DOES = "Moves photos and files between a phone and a computer nearby, without a cable and without an account."
BEFORE = ["10 iPhone apps", *NAMES[:4], "Ask about this video", *READY, FOOT, "Ask", "Gemini", "Up next", "Gradient descent", "Comments"]


def panel(entries, bullets=True, times=False, head="Here are the apps covered in the video and what each one does:"):
    """The page with that many entries of the answer; Safari has the bullets as texts, Zen leaves them out."""
    out = [head] if entries else []
    for name in NAMES[:entries]:
        out += [*(["\u2022"] if bullets else []), name, "(", *(["0:38"] if times else []), "-", *(["1:57"] if times else []), f"): {DOES}"]
    return [*BEFORE[:10 - 0], ASKED, *out, *BEFORE[10:]]


@pytest.mark.parametrize("bullets", [True, False])
@pytest.mark.parametrize("times", [True, False])
def test_the_whole_list_is_taken(bullets, times):
    said = va.gemini_answer(panel(10, bullets, times), ASKED, BEFORE)
    assert said.startswith("Here are the apps") and said.count(DOES) == 10 and all(n in said for n in NAMES), said
    assert not any(q in said for q in READY) and "Gemini" not in said and "Up next" not in said and "( -" not in said, said


@pytest.mark.parametrize("bullets", [True, False])
def test_each_app_has_a_line_of_its_own(bullets):
    said = va.gemini_answer(panel(10, bullets), ASKED, BEFORE)
    assert [line.split(":")[0] for line in said.split("\n")[1:]] == [f"- {n}" for n in NAMES], said


@pytest.mark.parametrize("gap", [1.0, 2.5])
def test_it_waits_until_the_list_is_whole(monkeypatch, gap):
    page = reading(monkeypatch, [], lambda t: (panel(min(10, int(t / gap))), []), "question", ASKED, before=BEFORE)
    said = asyncio.run(page._gemini_says(page._asks))
    assert said.count(DOES) == 10 and page.pictures == []


@pytest.mark.parametrize("note", [False, True])
def test_the_whole_list_is_shown_or_noted(monkeypatch, note):
    async def title(*_a):
        return "10 iPhone apps"

    async def nothing(*_a):
        return None

    monkeypatch.setattr(steps, "open_title", title)
    page = reading(monkeypatch, [], (panel(10)), "question", ASKED, before=BEFORE, note=note)
    page._does, page.gate = nothing, None
    lines = asyncio.run(page._about_video(page.frame, 5))
    if note:
        assert all(n in lines for n in NAMES) and "press cmd+n" in lines and "10 iPhone apps" in lines, lines
    else:  # 28 December, the owner: a list stays in the panel, the bubble is no copy of it, and the page stays there
        assert lines == f'done "{steps.GEMINI_ANSWERED}"'
    assert all(n in page.kept_text for n in NAMES)
