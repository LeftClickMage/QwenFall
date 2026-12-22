"""Other words for work with folders and cards (filejobs.py), 22 December: each wording has to leave the same folders
and files as the plain request. The wordings are gemma4:26b's; the 4B's replies are kept in the data, so no model runs."""

import json
import re
import shutil
from pathlib import Path

import pytest

import test_shoots as ts

from qwenfall import cards, files
from qwenfall import filejobs as fj
from qwenfall.files import Files, about_files, file_request

ROWS = [json.loads(line) for line in (Path(__file__).parent / "data" / "file_wordings.jsonl").read_text().splitlines()]
PLAIN = list(dict.fromkeys(r["plain"] for r in ROWS))
FOLDERS = ("Desktop", "Documents/Calc 3", "Downloads/Media/Camping Rest", "Downloads/Homework", "Movies", "Pictures")
FILES = ("essay.docx", "lab report.pdf", "syllabus.pdf", "notes.docx", "Screenshot 2026-12-20 at 10.00.00.png", "movie.mov")


@pytest.fixture(scope="module")
def mac(tmp_path_factory):
    """A home with a few folders, and an XQD card out of an FS7: XDROOT at the top, not PRIVATE."""
    top = tmp_path_factory.mktemp("disks").resolve() / "Volumes" / "Untitled"
    ts.film(top, (2, 1, 0))
    (top / "PRIVATE" / "XDROOT").rename(top / "XDROOT")
    shutil.rmtree(top / "PRIVATE")
    base = tmp_path_factory.mktemp("base").resolve() / "home"
    for d in FOLDERS:
        (base / d).mkdir(parents=True)
    for f in FILES:
        ts.put(base / "Downloads" / f)
    ts.put(base / "Documents" / "resume.pdf")
    return top, base


@pytest.fixture
def left(mac, tmp_path, monkeypatch):
    """What the steps leave behind, or show."""
    top, base = mac
    monkeypatch.setattr(cards, "VOLUMES", top.parent)
    monkeypatch.setattr(cards, "disks", lambda: [cards.Disk(top, True)])
    shown = []
    monkeypatch.setattr(files, "show_in_finder", lambda paths, *a, **k: shown.extend(map(str, paths)))
    homes = iter(range(1000))

    def run(steps):
        assert steps is not None
        home = tmp_path / str(next(homes)) / "h"
        shutil.copytree(base, home)
        shown.clear()
        with_files = Files(home, finder=lambda s: [] if "selection" in s else [home / "Downloads"])
        for s in steps:
            at = with_files.look_up(s, False)
            if s.do in ("show", "open", "select"):
                shown.append(str(getattr(at, "paths", None) or getattr(at, "target", None) or s.to or s.what))
            with_files.carry_out(at)
        if any(s.do in ("show", "select") for s in steps):
            return re.sub(r"/\S+?/h/", "", str(shown))
        return sorted(str(p.relative_to(home)) for p in home.rglob("*"))

    return run


@pytest.mark.parametrize("plain", PLAIN, ids=[p[:60] for p in PLAIN])
def test_the_same_folders(plain, left):
    want = left(file_request(plain, "Safari"))
    for r in (r for r in ROWS if r["plain"] == plain):
        if "model" in r:
            assert about_files(r["said"])
            steps = fj.read_jobs(r["said"], r["model"])
        else:
            steps = file_request(r["said"], "Safari")
        assert left(steps) == want, r["said"]


@pytest.mark.parametrize(
    ("said", "model", "day"),
    [
        ("Copy all the XQD clips into Tuesday inside Red Door in Downloads", "copy all the clips from the XQD card to Downloads > Red Door > Tuesday", ""),
        ("Copy the XQD clips from Tuesday into Red Door in Downloads", "copy all the clips from Tuesday from the XQD card to Downloads > Red Door", "tuesday"),
        ("Take today's XQD clips and put them in Tuesday in Downloads", "copy all the clips from the XQD card to Downloads > Tuesday", "today"),
        ("Copy the clips from Tuesday off the XQD card into a folder called Tuesday in Downloads", "copy all the clips from the XQD card to Downloads > Tuesday", "tuesday"),
    ],
)
def test_a_folder_named_after_a_day_leaves_no_clip_behind(said, model, day):
    """22 December: everything into a folder "Tuesday" copied only the clips of a Tuesday."""
    steps = fj.read_jobs(said, model)
    assert steps is not None and steps[-1].do == "copy"
    assert steps[-1].what.day.lower() == day


@pytest.mark.parametrize(
    ("said", "model", "path"),
    [
        ("Move all the clips from the XQD card into a new folder named Snow Day. This folder should be inside FS7 A, which is inside Tuesday, located in Downloads.", "move all the clips from the XQD card to Downloads > FS7 A > Tuesday > Snow Day", ["Tuesday", "FS7 A", "Snow Day"]),
        ("In Documents, make a new folder called Reel 4 and a new folder called Harbor Lights inside it, then put all the XQD clips in there.", "make Documents > Reel 4, Harbor Lights\ncopy all the clips from the XQD card to Documents > Reel 4", ["Reel 4", "Harbor Lights"]),
    ],
)
def test_the_order_of_the_folders_is_the_one_that_was_said(said, model, path):
    steps = fj.read_jobs(said, model)
    place, names = steps[-1].to, []
    while place is not None:
        names, place = [place.name, *names], place.inside
    assert [n for n in names if n] == path


@pytest.mark.parametrize(
    ("said", "plain"),
    [
        ("grab all the files from the XQD card and dump them in Footage/FS7 inside Camping Rest.", "FS7 inside Footage inside Camping Rest"),
        ("Camping Rest, Footage, FS7, put all the XQD card files in there.", "into FS7 inside Footage inside Camping Rest"),
        ("Copy XQD footage to Media Soccer Final B Cam Day 2.", "into Day 2 inside B Cam inside Soccer Final inside Media"),
        ("Copy FS7 card to Downloads Kettle Test Card 2 Friday Night.", "into Friday Night inside Card 2 inside Kettle Test inside Downloads"),
        ("Copy FS7 card to Camping Rest Raw A Cam.", "into A Cam inside Raw inside Camping Rest"),
    ],
)
def test_folders_said_as_a_path(said, plain):
    from qwenfall.files import plainer

    assert plain in plainer(said)


def test_one_name_is_not_taken_apart():
    from qwenfall.files import plainer

    for said in ("copy my card to Snow Day", "copy the clips from 12/22 to Documents", "copy the XQD card to a folder called Raw Footage Day 2", "copy the XQD card to Movies", "copy the XQD card to Kettle Test Day 2", "move the lab report to Week 3"):
        assert plainer(said) == said


def test_folders_made_one_after_the_other_for_the_same_files_are_in_each_other():
    from qwenfall.files import file_request

    made = file_request("In Snow Day, make a new folder called Ingest, then a new folder called Card 2, and put all the XQD card footage there.")
    assert made[0].paths == (("Ingest",), ("Ingest", "Card 2"))
    beside = file_request("In Snow Day, make a new folder called Ingest and a new folder called Card 2, and put all the XQD card footage there.")
    assert beside[0].paths == (("Ingest",), ("Card 2",))
