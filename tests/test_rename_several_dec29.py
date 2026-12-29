"""29 December: "rename the three lab reports to week one, week two and week three" had the model click about in Finder for 38 s, and
it said that they were renamed while nothing had a new name."""

import json
from pathlib import Path

import pytest

from tantis import files
from tantis.wordings import plain_ask, without_ums

SAID = [json.loads(line) for line in (Path(__file__).parent / "data" / "rename_wordings_dec29.jsonl").read_text().splitlines()]


def read_as(said):
    steps = [s for s in files.file_request(without_ums(plain_ask(said)), "Finder") or [] if s.do == "rename"]
    return "none" if not steps else "several" if len(steps) > 1 or steps[0].names else "one"


@pytest.mark.parametrize("want", ["several", "one", "none"])
def test_the_wordings_of_gemma(want):
    assert not [r["said"] for r in SAID if r["want"] == want and read_as(r["said"]) != want]


@pytest.fixture
def home(tmp_path):
    for folder in ("Downloads", "Documents", "Desktop"):
        (tmp_path / folder).mkdir()
    for name in ("Lab Report 1.pdf", "Lab Report 2.pdf", "Lab Report 10.pdf", "History Essay.docx", "English Essay.docx"):
        (tmp_path / "Downloads" / name).write_text(name)
    return tmp_path


def renamed(home, said, app="Finder"):
    it = files.Files(home=home, finder=lambda _s: [home / "Downloads"])
    for step in files.file_request(said, app):
        it.carry_out(it.look_up(step, True))
    return {p.name: p.read_text() for p in (home / "Downloads").iterdir()}


def test_a_name_for_each_in_the_order_of_the_numbers(home):
    now = renamed(home, "rename the three lab reports to week one, week two and week three")
    assert (now["week one.pdf"], now["week two.pdf"], now["week three.pdf"]) == ("Lab Report 1.pdf", "Lab Report 2.pdf", "Lab Report 10.pdf")


def test_one_name_is_counted_up(home):
    now = renamed(home, "rename the lab reports to Physics Lab", "Zen")
    assert (now["Physics Lab 1.pdf"], now["Physics Lab 3.pdf"]) == ("Lab Report 1.pdf", "Lab Report 10.pdf")


@pytest.mark.parametrize("to", ["Trip 1, 2, 3", "Trip 1, 2 and 3", "Trip 1, Trip 2 and Trip 3", "Trip 1, 2 and so on", "Trip"])
def test_the_word_before_the_first_number_counts_for_all(home, to):
    now = renamed(home, f"rename the three lab reports to {to}")
    assert (now["Trip 1.pdf"], now["Trip 2.pdf"], now["Trip 3.pdf"]) == ("Lab Report 1.pdf", "Lab Report 2.pdf", "Lab Report 10.pdf")


def test_pairs(home):
    now = renamed(home, "rename Lab Report 1 to Causes and Effects, Lab Report 2 to B and Lab Report 10 to C")
    assert (now["Causes and Effects.pdf"], now["B.pdf"], now["C.pdf"]) == ("Lab Report 1.pdf", "Lab Report 2.pdf", "Lab Report 10.pdf")


def test_the_wrong_number_of_names_changes_nothing(home):
    with pytest.raises(files.FilesError, match="2 names for 3 things"):
        renamed(home, "rename the three lab reports to one and two")
    assert (home / "Downloads" / "Lab Report 1.pdf").exists()


@pytest.mark.parametrize(
    "said",
    ["change my resume to one page and my cover letter to two pages", "rename this file for me", "rename this pdf real quick", "Rename this playlist to Workout Music", "rename this to something better",
     "change slide 1 to blue and slide 2 to green", "rename the three layers to sky, sea and sand", "turn the essay into a poem"],
)  # fmt: skip
def test_no_rename_of_files(said):
    assert files.file_request(said, "Zen") is None
    if "playlist" not in said and "layers" not in said and "slide" not in said:
        assert files.file_request(said, "Finder") is None
