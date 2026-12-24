"""22 December 2026, the owner's runs of 20:08 to 20:11: "Move this page to the bottom left" and "rename these three
PDFs to have December 22 at the end of it" were left to the small model, which scrolled, and typed into Finder."""

import json
import sys
from pathlib import Path

import pytest

from qwenfall import naming
from qwenfall.files import Files, FilesError, file_request
from qwenfall.instant import to_place

mac = pytest.mark.skipif(sys.platform == "win32", reason="Finder is on the Mac only")
SAID = [json.loads(line) for line in (Path(__file__).parent / "data" / "added_names_wordings.jsonl").read_text().splitlines()]
PDFS = ["Jordan_Film and Video.pdf", "Jordan_Computer.pdf", "Jordan_Games.v2.pdf"]


@pytest.fixture
def home(tmp_path):
    (tmp_path / "Downloads").mkdir()
    for name in (*PDFS, "notes.txt"):
        (tmp_path / "Downloads" / name).write_text(name)
    (tmp_path / "Downloads" / "Week 3.1").mkdir()
    return tmp_path


def do(home, text, selected, last=None):
    paths = [home / "Downloads" / n for n in selected]
    work = Files(home, finder=lambda s: paths if "selection" in s else [home / "Downloads"], last=last)
    for step in file_request(text, "Finder", recent=last is not None):
        act = work.look_up(step, True)
        work.carry_out(act)
    return work, act


def names(home):
    return sorted(p.name for p in (home / "Downloads").iterdir())


@mac
@pytest.mark.parametrize("text", ["Can you rename these three PDFs to have December 22 at the end of it?", "Can you rename these three PDFs to have 1222? December 22 at the end of it?"])
def test_the_owner_s_words(home, text):
    work, act = do(home, text, PDFS)
    assert names(home) == sorted(["Jordan_Film and Video - December 22.pdf", "Jordan_Computer - December 22.pdf", "Jordan_Games.v2 - December 22.pdf", "notes.txt", "Week 3.1"])
    assert act.words == "Added \u201cDecember 22\u201d to 3 names"
    do(home, "put it back", [], last=work.done())
    assert names(home) == sorted([*PDFS, "notes.txt", "Week 3.1"])


@mac
def test_another_number_of_files_than_they_said(home):
    with pytest.raises(FilesError, match="You said 3, but 2 are selected"):
        do(home, "Rename these three PDFs to have Final at the end", PDFS[:2])
    assert names(home) == sorted([*PDFS, "notes.txt", "Week 3.1"])


@mac
def test_a_folder_a_front_and_a_name_that_has_it(home):
    do(home, "put Draft in front of the name of this folder", ["Week 3.1"])
    assert "Draft - Week 3.1" in names(home)
    do(home, "add _v2 to the end of the name of this file", ["notes.txt"])
    assert "notes_v2.txt" in names(home)
    with pytest.raises(FilesError, match="already"):
        do(home, "add _v2 to the end of the name of this file", ["notes_v2.txt"])


@mac
def test_nothing_is_replaced(home):
    (home / "Downloads" / "notes - Final.txt").write_text("another")
    with pytest.raises(FilesError, match="already has"):
        do(home, "add Final to the end of these files", [PDFS[0], "notes.txt"])
    assert names(home) == sorted([*PDFS, "notes.txt", "notes - Final.txt", "Week 3.1"])


def test_a_new_name_is_still_a_new_name():
    (step,) = file_request("rename the essay to Final Version", "Finder")
    assert (step.name, step.added) == ("Final Version", None)
    assert naming.added("Essay", "12/22", True) == "Essay - 12:22"  # shown as 12/22


@pytest.mark.parametrize("app", ["Safari", "Microsoft Word", None])
def test_these_means_the_files_only_in_finder(app):
    assert file_request("rename these to have Final at the end", app) is None


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("Move this page to the bottom left.", "window bottom-left"),
        ("put this web page on the right half of my screen", "window right"),
        ("move this page to the bottom half of the screen", "window bottom"),
        ("move this page to the bottom", None),
        ("go to the bottom of this page", None),
        ("scroll this page to the left", None),
        ("put the logo at the top right of the page", None),
    ],
)
def test_this_page_is_the_browser_s_window(text, want):
    assert to_place(text, "Helium") == want
    assert to_place(text, "Microsoft Word") is None


def read(line):
    if line["set"] == "page":
        return (to_place(line["said"], "Safari") or "").removeprefix("window ").strip()
    more = naming.asked(line["said"])
    return f"{'end' if more.end else 'front'} {more.words.lower()}" if more else ""


@pytest.mark.parametrize("kind", ["rename", "page"])
def test_wordings_of_the_local_model(kind):
    """By gemma4:26b, checked by hand: what each asks for, "" for another request."""
    wrong = [(x["said"], read(x), x["want"]) for x in SAID if x["set"] == kind and read(x) != x["want"]]
    assert not wrong, wrong[:10]
