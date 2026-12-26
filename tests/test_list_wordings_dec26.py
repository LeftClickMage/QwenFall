"""26 December: "Generate a list of the 10 apps this YouTuber talks about and what they do." goes to the Ask panel of the
open video; the small model had scrolled the page for it instead."""

import json
from pathlib import Path

import pytest

from qwenfall.brain.video_asks import video_ask

ROWS = [json.loads(line) for line in (Path(__file__).parent / "data" / "list_wordings_dec26.jsonl").read_text().splitlines() if line]


@pytest.mark.parametrize("row", [r for r in ROWS if r["want"] != "not_list"], ids=lambda r: r["said"][:60])
def test_a_list_from_the_video_is_a_question_for_the_panel(row):
    asked = video_ask(row["said"])
    assert asked is not None and asked.kind in ("question", "summary")  # "a list of the main points" is a summary
    assert asked.note == (row["want"] == "note")


@pytest.mark.parametrize("row", [r for r in ROWS if r["want"] == "not_list"], ids=lambda r: r["said"][:60])
def test_other_lists_are_not(row):
    asked = video_ask(row["said"])
    assert asked is None or "Answer in a concise way" not in asked.question or not asked.loose


@pytest.mark.parametrize(
    "said",
    [
        "Generate a list of the 10 apps this YouTuber talks about and what they do.",
        "Generate a list of the top of the apps that Mr. Who's the, Mr. Who's the Boss listed and then a little description next to the names about what they do.",
        "generate a list of each app and what they do",
    ],
)
def test_the_three_that_were_said(said):
    asked = video_ask(said)
    assert asked is not None and asked.kind == "question" and not asked.note
