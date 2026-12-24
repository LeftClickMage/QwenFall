""" "Move all the files from today's shoot into the media folder" (19 December 2026, 18:16 and after).

A made-up home folder with more than one Media, and a Sony card as an FS5 writes it."""

import asyncio
import os
import shutil
import sys
from datetime import datetime, timedelta

import pytest

from qwenfall import cards, files
from qwenfall.filejobs import read_jobs
from qwenfall.files import Files, FilesError, about_a_card, about_files, file_request
from brain_host import as_brain_host
from test_background_recovery import client, planner, send, until

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="Finder is on the Mac only")

NOW = datetime.now()
NOON = (NOW - cards.NIGHT).replace(hour=12, minute=0, second=0, microsecond=0)  # of the day of the shoot
MEDIA, FILM = "Downloads/Media", "Downloads/Media/To Run Free/Media"
NEW = f"Downloads/SD Card {NOON:%Y-%m-%d}"


@pytest.fixture(autouse=True)
def one_day(monkeypatch):
    """The shoot's day is worked out once, above: a run that goes on past 4 in the morning is still on it."""

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW

    monkeypatch.setattr(cards, "datetime", Clock)


def put(path, when=None, text=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text or str(path))
    if when:
        os.utime(path, (when.timestamp(),) * 2)


@pytest.fixture
def home(tmp_path):
    for name in (
        "Desktop/Stuff/Deep/Media", "Documents/colmap/ui/media", "Documents/Calc 3", f"{FILM}", "Downloads/Media/To Run Free/Exports", "Downloads/Media/Camping Rest",
        "Downloads/First Night Glow Video/Media", "Downloads/Homework", "Movies/CacheClip/Users/Shared/Downloads/Media", "Library/Media", "tmp/Media", ".hidden/Media", "Pictures",
    ):  # fmt: skip
        (tmp_path / name).mkdir(parents=True)
    for name in ("Downloads/essay.docx", "Downloads/lab report.pdf", "Downloads/movie.mov", "Documents/resume.pdf"):
        put(tmp_path / name)
    return tmp_path.resolve()


def film(card, days):
    """Two clips for each day, `days` ago."""
    n = 0
    for ago in days:
        for _ in range(2):
            n += 1
            at = NOON - timedelta(days=ago) + timedelta(minutes=n)
            clip = card / "PRIVATE/XDROOT/Clip"
            put(clip / f"Clip{n:04}.MXF", at)
            put(clip / f"Clip{n:04}M01.XML", at, f'<M><CreationDate value="{at:%Y-%m-%dT%H:%M:%S}-05:00"/></M>')
            put(card / f"PRIVATE/XDROOT/Thmbnl/Clip{n:04}T01.JPG", at)
            put(card / f"PRIVATE/XDROOT/Sub/Clip{n:04}S03.MP4", at)
    for name in (
        "PRIVATE/XDROOT/MEDIAPRO.XML",
        "PRIVATE/M4ROOT/STATUS.BIN",
        "AVF_INFO/PRV00001.BIN",
        "PRIVATE/AVCHD/BDMV/INDEX.BDM",
    ):
        put(card / name)


@pytest.fixture
def card(tmp_path_factory, monkeypatch):
    top = tmp_path_factory.mktemp("Volumes").resolve() / "Untitled"
    film(top, (2, 1, 0))
    monkeypatch.setattr(cards, "VOLUMES", top.parent)
    monkeypatch.setattr(cards, "disks", lambda: [cards.Disk(top, True)])
    before = sorted(str(p) for p in top.rglob("*"))
    yield top
    assert sorted(str(p) for p in top.rglob("*")) == before


def do(home, text, app="Orion", steps=None, selected=()):
    steps = steps or file_request(text, app)
    assert steps, text
    work = Files(home, finder=lambda script: list(selected) if "selection" in script else [home / "Downloads"])
    acts = []
    for step in steps:
        acts.append(work.look_up(step, app == "Finder"))
        work.carry_out(acts[-1])
    where = {str(p.parent.relative_to(home)) for p in [*work.copied, *(new for _, new in work.moved)]}
    return acts, where, len(work.copied)


@pytest.mark.parametrize("app", ["Orion", "Finder"])
@pytest.mark.parametrize(
    "text, where, clips",
    [
        ("I've insert my SD card. Can you go into it and make all of the files in there one folder and then move that folder into downloads?", NEW, 6),
        ("Move all the files from today's shoot into the media folder", MEDIA, 2),
        ("Get all files from today's shoot", NEW, 2),
        ("Get all the files from today's shoot and move them into the media folder", MEDIA, 2),
        ("Can you get all files from todays shoot and put them in media", MEDIA, 2),
        ("Can you move all the files from today's shoot into the media folder in Downloads?", MEDIA, 2),
        ("I inserted the SD card and I want you to move all the files from today's shoot into the media folder", MEDIA, 2),
        ("Let's get today's shoot into media", MEDIA, 2),
        ("Copy the files I just filmed to media", MEDIA, 2),
        ("Copy yesterday's shoot to the media folder", MEDIA, 2),
        ("Move yesterday's clips to the Camping Rest folder", f"{MEDIA}/Camping Rest", 2),
        ("copy the videos from yesterday from the SD card to media", MEDIA, 2),
        ("Take today's footage and put it in the To Run Free media folder", FILM, 2),
        ("Copy today's shoot to the media folder of To Run Free", FILM, 2),
        ("Put the clips I filmed today into To Run Free's media folder", FILM, 2),
        ("Copy all the videos from today's shoot to media/To Run Free/media", FILM, 2),
        ("Transfer the latest shoot from the SD card to the Camping Rest folder", f"{MEDIA}/Camping Rest", 2),
        ("Make a new folder called Kettle Test in the media folder and put all the files from today's shoot in it", f"{MEDIA}/Kettle Test", 2),
        ("Put everything I shot today in a new folder called Kettle Test in media", f"{MEDIA}/Kettle Test", 2),
        ("Please make a new folder in media, name it Winter Film, and copy all of the clips from my SD card there", f"{MEDIA}/Winter Film", 6),
        ("Make a folder in downloads for today's shoot and put all the files in it", NEW, 2),
        ("My SD card is in. Get the videos off it and put them on my desktop", "Desktop", 6),
        ("There's an SD card in my Mac, grab all the clips and stick them in a folder called FS5 in documents", "Documents/FS5", 6),
        ("Could you offload my SD card to the media folder", MEDIA, 6),
        ("Dump the SD card into downloads", "Downloads", 6),
        ("hey can you uh take all the stuff on the sd card and move it to my media folder", MEDIA, 6),
        ("Grab the last two clips from the SD card and put them on the desktop", "Desktop", 2),
        ("Open the SD card, grab all the videos and put them in downloads", "Downloads", 6),
        ("Find the SD card and copy its videos into a new folder called Test in Downloads", "Downloads/Test", 6),
        ("Select all the files on the SD card and copy them to downloads", "Downloads", 6),
    ],
)  # fmt: skip
def test_from_the_card(home, card, text, where, clips, app):
    _, went, copied = do(home, text, app)
    assert went == {where} and copied == 2 * clips  # each clip with its XML


def test_a_weekday_and_a_date(home, card):
    day = NOON - timedelta(days=2)
    for text in (
        f"Copy {day:%A}'s shoot to media",
        f"Copy the videos from {day:%B} {day.day} to the desktop",
        f"Copy the clips from the {day.day}th from my SD card to documents",
    ):
        _, _, copied = do(home, text)
        assert copied == 4


def test_nothing_from_today(home, card):
    shutil.rmtree(card)
    film(card, (3, 2))
    act = Files(home).look_up(file_request("Move all the files from today's shoot into the media folder")[0], False)
    day = NOON - timedelta(days=2)
    assert (
        act.always_ask
        and act.question
        == f"Nothing on the card is from today. Copy the newest, 2 clips from {day:%A} {day.day} {day:%B}, to Media"
    )
    film(card, (2, 1, 0))


def test_a_shoot_after_midnight_is_one_shoot(tmp_path):
    put(tmp_path / "C0001.MP4", datetime(2026, 12, 18, 23, 30))
    put(tmp_path / "C0002.MP4", datetime(2026, 12, 19, 1, 30))
    put(tmp_path / "C0003.MP4", datetime(2026, 12, 19, 10, 0))
    clips = cards.footage(tmp_path, "video")
    names = [
        [c.main.stem for c in cards.on_day(clips, day, datetime(2026, 12, 19, 2, 0))]
        for day in ("today", "yesterday", "last", "19", "12-18", "friday", "20")
    ]
    assert names == [["C0001", "C0002"], [], ["C0003"], ["C0003"], ["C0001", "C0002"], ["C0001", "C0002"], []]


def test_the_same_names_again(home, card):
    """Every card starts at Clip0001. The next one's keep their XML, and nothing is replaced."""
    put(home / MEDIA / "Clip0005.MXF", text="an older shoot")
    put(home / MEDIA / "Clip0005M01.XML", text="its XML")
    do(home, "Move all the files from today's shoot into the media folder")
    there = {p.name for p in (home / MEDIA).iterdir() if p.is_file()}
    assert there == {
        "Clip0005.MXF",
        "Clip0005M01.XML",
        "Clip0005 2.MXF",
        "Clip0005 2M01.XML",
        "Clip0006.MXF",
        "Clip0006M01.XML",
    }
    assert (home / MEDIA / "Clip0005.MXF").read_text() == "an older shoot"


def test_what_belongs_together(tmp_path):
    for name in ("M4ROOT/CLIP/C0001.MP4", "M4ROOT/CLIP/C0001M01.XML", "M4ROOT/SUB/C0001S03.MP4", "M4ROOT/THMBNL/C0001T01.JPG", "M4ROOT/MEDIAPRO.XML",
                 "XDROOT/Clip/MAGE_FS7M2_0849.MXF", "XDROOT/Clip/MAGE_FS7M2_0849M01.XML", "XDROOT/Clip/MAGE_FS7M2_0849R01.BIM",
                 "AVCHD/BDMV/STREAM/00000.MTS", "AVCHD/BDMV/CLIPINF/00000.CPI"):  # fmt: skip
        put(tmp_path / "PRIVATE" / name)
    for name in (
        "DCIM/100MSDCF/DSC00001.ARW",
        "DCIM/100MSDCF/DSC00001.JPG",
        "DCIM/10061219/DSC00001.JPG",
        "Notes/shot list.txt",
    ):
        put(tmp_path / name)
    got = {str(c.name): sorted(p.name for p in c.beside) for c in cards.footage(tmp_path, "item")}
    assert got == {
        "C0001.MP4": ["C0001M01.XML"], "MAGE_FS7M2_0849.MXF": ["MAGE_FS7M2_0849M01.XML", "MAGE_FS7M2_0849R01.BIM"], "00000.MTS": [],
        "DSC00001.ARW": [], "DSC00001.JPG": [], "Notes/shot list.txt": [],
    }  # fmt: skip
    assert len(cards.footage(tmp_path, "whole")) == 14


@pytest.mark.parametrize("name", ["C0001.MP4", "Clip0012.MXF", "20260426_FX30_JORDAN_A001C2527.MP4", "A001C001_230101AB.MP4", "MAGE_FS7M2_0849.MXF", "A001_11301533_C004.mov", "DSC01625.ARW", "_DSC0001.JPG", "DSCF2147 2.jpg", "IMG_0319.HEIC", "00000.MTS"])  # fmt: skip
def test_names_from_cameras(tmp_path, name):
    assert cards.is_camera_file(tmp_path / name)


@pytest.mark.parametrize(
    "name",
    [
        "movie.mov",
        "Screenshot 2026-12-19 at 1.00.png",
        "SPSS TJL BTS 2.png",
        "The Scholar's Mate - SCOPE FINAL.mov",
        "essay.docx",
    ],
)
def test_names_not_from_cameras(tmp_path, name):
    assert not cards.is_camera_file(tmp_path / name)


def test_the_shoot_is_on_the_mac_already(home, monkeypatch):
    for name, ago in (("C0001.MP4", 0), ("C0001M01.XML", 0), ("DSC01234.ARW", 0), ("Clip0010.MXF", 40)):
        put(home / "Downloads" / name, NOON - timedelta(days=ago))
    acts, _, _ = do(home, "Move all the files from today's shoot into the media folder")
    assert {p.name for p in (home / MEDIA).iterdir() if p.is_file()} == {"C0001.MP4", "C0001M01.XML", "DSC01234.ARW"}
    assert acts[0].question == "Move 1 clip and 1 photo to Media" and (home / "Downloads/movie.mov").exists()
    with pytest.raises(FilesError, match="I see no SD card, and nothing from a camera from yesterday"):
        do(home, "Copy yesterday's shoot to the media folder")


@pytest.mark.parametrize(
    "text, gone, there",
    [
        ("Move the essay from Downloads to the media folder", "Downloads/essay.docx", f"{MEDIA}/essay.docx"),
        ("move the lab report to media", "Downloads/lab report.pdf", f"{MEDIA}/lab report.pdf"),
        ("Move the movie file into the To Run Free media folder", "Downloads/movie.mov", f"{FILM}/movie.mov"),
        (
            "Move the movie file from downloads into media > To Run Free > media",
            "Downloads/movie.mov",
            f"{FILM}/movie.mov",
        ),
        ("Move the Camping Rest folder to the desktop", f"{MEDIA}/Camping Rest", "Desktop/Camping Rest"),
        (
            "Move the Camping Rest folder into the Homework folder",
            f"{MEDIA}/Camping Rest",
            "Downloads/Homework/Camping Rest",
        ),
        (
            "Make a folder called Winter Film in media and move the movie file from downloads into it",
            "Downloads/movie.mov",
            f"{MEDIA}/Winter Film/movie.mov",
        ),
        ("Make a new folder called Media in the Camping Rest folder", None, f"{MEDIA}/Camping Rest/Media"),
        (
            "Make a folder in media called Winter Film, then make a folder called Media in it",
            None,
            f"{MEDIA}/Winter Film/Media",
        ),
        ("Make a new folder called Winter Film in media", None, f"{MEDIA}/Winter Film"),
    ],
)
def test_at_home(home, text, gone, there):
    do(home, text)
    assert (home / there).exists() and (gone is None or not (home / gone).exists())


def test_media_is_the_top_one_wherever_the_file_is(home):
    put(home / "Downloads/Media/To Run Free/Exports/cut 3.mov")
    do(
        home,
        "Move this into the media folder",
        app="Finder",
        selected=[home / "Downloads/Media/To Run Free/Exports/cut 3.mov"],
    )
    assert (home / MEDIA / "cut 3.mov").exists()


@pytest.mark.parametrize(
    "text, folder",
    [("Open the media folder", MEDIA), ("Open the To Run Free media folder", FILM), ("Go to the exports folder in To Run Free", "Downloads/Media/To Run Free/Exports"),
     ("Find the First Night Glow Video folder", "Downloads/First Night Glow Video"), ("Open media slash To Run Free", "Downloads/Media/To Run Free")],
)  # fmt: skip
def test_find_a_folder(home, text, folder):
    acts, _, _ = do(home, text, app="Finder")
    assert acts[0].show == [home / folder]


def test_hidden_folders_are_never_chosen(home):
    for name in ("Downloads/Media", "Downloads/First Night Glow Video", "Desktop/Stuff", "Documents/colmap"):
        shutil.rmtree(home / name)
    with pytest.raises(FilesError, match="no folder called"):
        do(home, "Move the essay from Downloads to the media folder")


@pytest.mark.parametrize(
    "text",
    """Make a note about today's shoot
Write a call sheet for today's shoot
Get me ready for today's shoot
Email today's footage to Jake
Send the files from today's shoot to Sarah
Put today's shoot on my calendar
Add today's shoot to my calendar
Make a list of everything I shot today
Take a picture of my SD card
Upload today's footage to Google Drive
Import today's footage into Premiere
Play the video I filmed today
Show me the photos I took today
Get directions to the shoot
Make a video of the shoot
Make a presentation about the shoot
Get my friend to help with the shoot
Copy that
Copy the text from yesterday
Put the photos from yesterday in my email
Grab the latest footage of the storm on YouTube
Search for SD card readers""".splitlines(),
)
def test_not_about_files(text):
    assert file_request(text, "Orion") is None
    assert not about_a_card(text)


# --- the model's wording


@pytest.mark.parametrize(
    "text, command, do_",
    [
        ("all the clips on the sd card should go into media", "copy all the clips from the SD card to media", "copy"),
        (
            "the essay in downloads really belongs in homework",
            "move the essay from Downloads to Homework",
            "move",
        ),
        (
            "all the clips on the sd card should go into media",
            "copy all the clips from the SD card to Documents > Secret",
            None,
        ),
        (
            "the essay in downloads really belongs in homework",
            "move everything from Documents to Homework",
            None,
        ),
        ("the essay in downloads really belongs in homework", "delete the essay", None),
        (
            "put the sd card videos with the camping rest ones",
            "copy all the videos from the SD card to Documents > Camping",
            "copy",  # to Camping, wherever that is: nobody said Documents, so nothing is made there
        ),
        ("the last 3 clips on the sd card belong in media", "copy all the clips from the SD card to media", None),
        ("the essay in downloads really belongs in homework", "none", None),
    ],
)
def test_only_the_user_s_own_words(text, command, do_):
    steps = read_jobs(text, command)
    assert (steps and steps[0].do) == do_


def test_what_the_model_is_asked():
    assert about_files("all the clips on the sd card should go into media")
    for text in (
        "copy the clips from the sd card except the first one",
        "delete all the files in downloads",
        "what files are in downloads",
        "open YouTube",
        "move all the files older than a year to the desktop",
    ):
        assert not about_files(text)


def session(monkeypatch, home, text, replies):
    as_brain_host(monkeypatch, "macos")
    monkeypatch.setattr(files, "HOME", home)
    monkeypatch.setattr(files, "show_in_finder", lambda *a: None)
    seen = []
    planner(monkeypatch, replies, seen)

    async def go():
        async with client("drive", platform="macos", drive_consent=True) as (ws, s):
            s.cfg.provider = "openrouter:test/planner"
            await send(ws, "input.text.append", text=text)
            return (
                await until(ws, "task.updated", state="done")
                if replies[0][0].startswith(("copy", "move"))
                else await until(ws, "error")
            )

    return asyncio.run(go()), seen


def test_the_session_takes_the_model_s_wording(monkeypatch, home, card):
    data, seen = session(
        monkeypatch,
        home,
        "all the clips on the sd card should go into media",
        [["copy all the clips from the SD card to media"]],
    )
    assert data["summary"].startswith("Copied 6 clips") and len(seen) == 1
    assert (home / MEDIA / "Clip0006M01.XML").exists()


def test_no_clicking_around_for_a_card(monkeypatch, home, card):
    error, seen = session(
        monkeypatch,
        home,
        "all the clips on the sd card should go in media, take the good ones",
        [["none"], ["click 5 5"]],
    )
    assert "could not tell which files to copy" in error["message"] and len(seen) == 1
    assert not [p for p in (home / MEDIA).iterdir() if p.is_file()]


@pytest.mark.parametrize(
    "text, command, where",
    [
        (
            "all the clips on the sd card should go into media",
            "copy all the clips from the SD card to media",
            MEDIA,
        ),
        (
            "everything on the memory card has to go to the camping rest folder",
            "copy all the files from the SD card to camping rest",
            f"{MEDIA}/Camping Rest",
        ),
        (
            "the clips on the sd card need their own folder named Beach in documents",
            "copy all the clips from the SD card to Documents > Beach",
            "Documents/Beach",
        ),
    ],
)
def test_a_new_folder_only_when_one_was_asked_for(home, card, text, command, where):
    _, went, _ = do(home, text, steps=read_jobs(text, command))
    assert went == {where}


def test_the_card(home, card):
    _, went, copied = do(home, "Copy today's clips from the card into the To Run Free media folder")
    assert went == {FILM} and copied == 4
    assert file_request("Put the card on the table") is None and not about_files("the card game starts at nine")


def test_the_day_is_put_back(home, card):
    text = "the footage from today needs to be in media"
    _, went, copied = do(
        home, text, steps=read_jobs(text, "move all the videos from the SD card to media")
    )
    assert went == {MEDIA} and copied == 4


def test_it_says_which_media(home):
    assert do(home, "Open the To Run Free media folder")[0][0].words == "Opened Media in To Run Free"
    assert do(home, "Open the media folder")[0][0].words == "Opened Media"
