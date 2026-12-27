"""5,329 wordings by gemma4:26b for the commands of 26 December, afternoon: those that are read right stay so.

On first sight of the unseen half 1,651 of 1,832 requests and 723 of 727 look-alikes were right. The notes were the weak ones
(185 of 253), nearly all by a reason at the end; the rule was widened after that."""

import json
import re
from collections import defaultdict
from pathlib import Path

import pytest

from qwenfall import site_tab
from qwenfall.note_followup import wants_note
from qwenfall.research_asks import asks
from qwenfall.spelled import spelled_out
from qwenfall.wordings import without_ums

SAID = defaultdict(list)
for _line in (Path(__file__).parent / "data" / "dec26_afternoon_wordings.jsonl").read_text(encoding="utf-8").splitlines():
    _r = json.loads(_line)
    SAID[_r["want"]].append((_r["said"], _r["extra"]))


def right(want: str, said: str, extra) -> bool:
    if want == "not_spelled":
        return spelled_out(said) == said
    if want == "spelled":
        (wrong, name), out = extra, spelled_out(said)
        return name.lower() in out.lower() and not re.search(rf"\b{re.escape(wrong)}\b", out, re.I)
    text, no = without_ums(spelled_out(said)), want.startswith("not_")
    what = want.removeprefix("not_")
    if what == "note":
        got = wants_note(text, True)
    elif what == "tab":
        got = site_tab.asked(text) is not None
    else:
        got = (a := asks(text)) is not None and a.kind == what
    return got != no


@pytest.mark.parametrize("want", sorted(SAID))
def test_wordings(want):
    assert len(SAID[want]) > 90
    assert [said for said, extra in SAID[want] if not right(want, said, extra)] == []


@pytest.mark.parametrize("said", [
    "Can you make a new note with these details?", "Put this answer into a new note so I can find it later", "Save this to a new note for my records",
    "Put this in a new note because I need to email it to Sam", "embed this in a new note", "Open a new note and paste this here so I can organize it",
])  # fmt: skip
def test_a_reason_at_the_end_is_still_a_note(said):
    assert wants_note(said, True)


@pytest.mark.parametrize("said", [
    "Put this in a new note and send it to Sam", "Put this in a new note so I can read it and then play music", "Make a new note for my groceries",
    "Make a new note to remember the milk", "Create a note for this meeting so I can prepare", "Save this page to a new note so I can read it later",
    "Create a new note to keep my recipes",
])  # fmt: skip
def test_a_reason_makes_no_note_of_something_else(said):
    assert not wants_note(said, True)


@pytest.mark.parametrize(("said", "kind"), [
    ("Find the research file", None), ("Can you find the research file from yesterday?", None), ("Find the research email because I lost the attachment.", None),
    ("Find research on black holes", "page"), ("Research file formats", "page"), ("Research email marketing", "page"), ("Get research on files", "page"),
])  # fmt: skip
def test_a_file_called_research_is_not_a_topic(said, kind):
    assert ((a := asks(said)) and a.kind) == kind
