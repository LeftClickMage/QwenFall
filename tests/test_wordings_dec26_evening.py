"""Wordings by gemma4:26b for "a video by X", "a video about X", "a website about X" and the answer into a note, 26 December,
evening: those that are read right stay so.

On first sight of the unseen half: by 371 of 397, by and not watched yet 429 of 478, about 306 of 361, note 311 of 333, website
273 of 443; look-alikes 678 of 678. Most websites that are missed are "a Nintendo website", "an electric car site": they may
as well be Nintendo's own or a kind of site, so no rule reads them (about_page.py)."""

import json
import re
from collections import defaultdict
from pathlib import Path

import pytest

from qwenfall.about_page import page_about
from qwenfall.brain.unwatched import without_the_wish
from qwenfall.brain.videos import about_a_name, hunt_for, whose_video
from qwenfall.note_followup import wants_note
from qwenfall.research_asks import asks
from qwenfall.spelled import spelled_out
from qwenfall.wordings import without_ums

SAID = defaultdict(list)
for _line in (Path(__file__).parent / "data" / "dec26_evening_wordings.jsonl").read_text(encoding="utf-8").splitlines():
    _r = json.loads(_line)
    SAID[_r["want"]].append((_r["said"], _r["extra"]))


def plain(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", re.sub(r"^(?:the|a|an) ", "", name.lower()))


def right(want: str, said: str, extra) -> bool:
    text = without_ums(spelled_out(said))
    if want in ("by", "by_unseen", "not_by"):
        text = without_the_wish(text) or text
        hunt = hunt_for(text) or whose_video(text)
        return not (hunt and hunt.someones) if want == "not_by" else hunt is not None and plain(hunt.name) == plain(extra)
    if want == "about":
        return plain(about_a_name(text)) == plain(extra)
    if want == "site":
        page = page_about(text)
        return page is not None and bool(set(extra.lower().split()) & set(page.words.lower().split()))
    if want == "not_site":
        return page_about(text) is None
    if want == "not_page":
        return (a := asks(text)) is None or a.kind != "page"
    return wants_note(text, True) == (want == "note")


@pytest.mark.parametrize("want", sorted(SAID))
def test_wordings(want):
    assert len(SAID[want]) > 90
    assert [said for said, extra in SAID[want] if not right(want, said, extra)] == []


@pytest.mark.parametrize("said", [
    "Open a video from Mark Rober before I go to bed", "Listen to a video by Mark Rober while I work", "Stream a Mark Rober video so I can laugh",
    "Grab one of his videos by Mark Rober", "find one of those Mark Rober videos", "hit me with a video from Mark Rober", "Play a Mark Rober video to pass the time",
])  # fmt: skip
def test_what_it_is_for_is_no_part_of_the_name(said):
    assert whose_video(said).name == "Mark Rober"


@pytest.mark.parametrize("said", [
    "like a video by MrBeast", "search YouTube for MrBeast videos", "play a cooking video so I can learn", "play a video to send to Sam", "play the next video", "play this video",
])  # fmt: skip
def test_no_video_of_someone(said):
    assert whose_video(said) is None


@pytest.mark.parametrize("said", ["open a Nintendo website", "find a free movie website", "open a website for the DMV", "open a new article", "open the Wikipedia article", "open a page for my dog"])
def test_maybe_a_site_of_that_name(said):
    assert page_about(said) is None
