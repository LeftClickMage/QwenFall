"""What the owner asked of Finder on 21 December 2026 (22:12 to 22:18), carried
out in a made-up home folder with a made-up card. Two copied the whole card for
a folder called Most Recent Shoot; two were left to the model."""

import sys

import pytest

from qwenfall.files import Files, FilesError, file_request
from test_shoots import card, home  # noqa: F401  (fixtures)

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="Finder is on the Mac only")
SHOOT = "Downloads/Media/Most Recent Shoot"
CLIPS = ["Clip0001.MXF", "Clip0002.MXF"]


@pytest.fixture
def shoot(home):  # noqa: F811
    (home / SHOOT).mkdir()
    for name in (*CLIPS, "notes.txt"):
        (home / SHOOT / name).write_text(name)
    return home


def do(home, text, selected=(), front="Downloads"):  # noqa: F811
    steps = file_request(text, "Finder")
    assert steps, "left to the model"
    work = Files(home, finder=lambda s: list(selected) if "selection" in s else [home / front])
    for step in steps:
        work.carry_out(work.look_up(step, True))
    return work


def names(folder):
    return sorted(p.name for p in folder.iterdir())


def videos(folder):
    return [n for n in names(folder) if n.endswith(".MXF")]


@pytest.mark.parametrize(
    "text, where, made",
    [
        ("Can you take the files from my most recent shoot on my SD card and put it into a folder called Media and put that folder into a folder called recent shoot and put that folder into media?", "Downloads/Media/recent shoot/Media", 6),
        ("Can you take the videos on my most recent shoot on my SD card and put it into a folder call media which is inside of a folder called Most Recent Shoot? And then put the most recent shoot folder inside of media.", f"{SHOOT}/media", 6),
        ("Move the files on my SD card for my most recent shoot and put it into the media folder under a folder called Most Recent Shoot.", SHOOT, 6),
        ("Can you take the files from my most recent shoot and put it into a folder called Most Recent Shoot and put that inside of media?", SHOOT, 6),
    ],
)  # fmt: skip
def test_from_the_card_into_folders_in_folders(home, card, text, where, made):  # noqa: F811
    work = do(home, text)
    assert len(videos(home / where)) == 2 and all((home / where) in p.parents for p in work.copied)
    assert not work.moved


def test_the_files_of_a_folder_called_most_recent_shoot(shoot, card):  # noqa: F811
    work = do(shoot, "Can you put the files inside of most recent shoot inside of a folder called media?")
    assert names(shoot / SHOOT / "media") == [*CLIPS, "notes.txt"] and not work.copied


def test_a_new_folder_with_these_files_in_it(shoot, card):  # noqa: F811
    work = do(
        shoot,
        "Can you take all the video files inside of most recent shoot and then make a new folder called media with these files in it?",
    )
    assert (
        names(shoot / SHOOT) == ["media", "notes.txt"] and names(shoot / SHOOT / "media") == CLIPS and not work.copied
    )


def test_without_such_a_folder_the_card_is_meant(home, card):  # noqa: F811
    work = do(home, "Move the videos in the most recent shoot to Downloads")
    assert len(videos(home / "Downloads")) == 2 and work.copied and not work.moved


def test_these_files_go_in_the_new_folder(shoot):
    picked = [shoot / SHOOT / n for n in CLIPS]
    do(shoot, "Can you take these files and make a new folder called Media?", picked, SHOOT)
    assert names(shoot / SHOOT / "Media") == CLIPS
    with pytest.raises(FilesError, match="Nothing is selected"):
        do(shoot, "Can you take these files and make a new folder called Extras?", [], SHOOT)
    assert not (shoot / SHOOT / "Extras").exists()


@pytest.mark.parametrize(
    "text, made",
    [
        ("Inside of this folder, make another folder called exports, make another one called renders, and inside of renders make another one called Stills.", ["exports", "renders", "renders/Stills"]),
        ("In this folder, make a folder called exports and inside of exports make one called finals and make another one called renders", ["exports", "exports/finals", "renders"]),
        ("Make a folder called exports in the most recent shoot folder and make a folder called renders", ["exports", "renders"]),
    ],
)  # fmt: skip
def test_folders_side_by_side(shoot, card, text, made):  # noqa: F811
    work = do(shoot, text, front=SHOOT)
    assert (
        sorted(str(p.relative_to(shoot / SHOOT)) for p in (shoot / SHOOT).rglob("*") if p.is_dir()) == made
        and not work.copied
    )


@pytest.mark.parametrize(
    "text",
    ["Put the most recent shoot folder in Documents", "Rename the most recent shoot folder to Beach", "Delete the most recent shoot folder", "Open most recent shoot",
     "Make a folder called Exports in the most recent shoot folder", "Move all the PDFs in Downloads to a folder called Most Recent Shoot", "Take these files and put them in a folder called Most Recent Shoot"],
)  # fmt: skip
def test_a_folder_of_that_name_is_never_the_card(text):
    steps = file_request(text, "Finder")
    assert steps and all(s.do != "copy" and s.other is None for s in steps)


@pytest.mark.parametrize(
    "text", ["Take the videos from my most recent shoot and put them in Downloads", "Move the videos in my last shoot to Downloads", "Move the files on my ST card to Downloads", "Can you take the f videos from my most recent shoot on the SD card?", "the clips on my sd card belong in media"]
)  # fmt: skip
def test_the_card_is_still_meant(text):
    assert [(s.do, s.what.source.disk != "") for s in file_request(text, "Finder")] == [("copy", True)]


def test_a_folder_that_is_there_is_not_moved_away(home):  # noqa: F811
    """ "A folder called Media", put in another: not the Media with all the films."""
    do(
        home,
        "Take all the PDFs in Downloads and put them into a folder called Media and put that folder into a folder called Papers and put that folder into Documents",
    )
    assert (
        names(home / "Documents/Papers/Media") == ["lab report.pdf"] and (home / "Downloads/Media/To Run Free").is_dir()
    )


def test_other_words_are_left_to_the_model():
    assert file_request("wrap the test video files folder in a new folder named Batch 1 in media", "Finder") is None
