"""Copying from an SD card or USB drive (19 December 2026, 18:03 and 18:04).

The card is a temporary folder. Whatever is asked for, it must stay as it was."""

import asyncio
import errno
import os
import plistlib
import subprocess
import sys
from pathlib import Path

import pytest

from qwenfall import cards, files
from qwenfall.files import Files, FilesError, file_request
from brain_host import as_brain_host
from test_background_recovery import client, planner, send, until

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="Finder is on the Mac only")

FIRST = "I have just inserted a Sony FS5 SD card. Can you copy all the files, the videos that I recorded, make a new folder, and put it into downloads?"
SECOND = "I've just inserted an SD card into my computer. Can you take all of those video files and then put them into downloads in a folder?"
FILMED = 1_797_500_000  # 17 December 2026


def tree(top):
    return {str(p.relative_to(top)): p.read_bytes() if p.is_file() else None for p in top.rglob("*")}


@pytest.fixture
def home(tmp_path):
    for name in ("Desktop", "Documents", "Downloads", "Downloads/Media"):
        (tmp_path / name).mkdir(exist_ok=True)
    return tmp_path.resolve()


@pytest.fixture
def card(tmp_path_factory, monkeypatch):
    volumes = tmp_path_factory.mktemp("Volumes").resolve()
    top = volumes / "Untitled"
    for i, name in enumerate(
        ("PRIVATE/XDROOT/Clip/Clip0001.MXF", "PRIVATE/XDROOT/Clip/Clip0001M01.XML", "PRIVATE/XDROOT/Clip/Clip0002.MXF", "PRIVATE/XDROOT/Sub/Clip0001S03.MP4",
         "PRIVATE/XDROOT/Thmbnl/Clip0001T01.JPG", "DCIM/100MSDCF/DSC00001.JPG", "DCIM/101MSDCF/DSC00001.JPG", ".Spotlight-V100/x.mp4", "DCIM/.hidden.mov")
    ):  # fmt: skip
        path = top / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"{i} {name}")
        os.utime(path, (FILMED + i, FILMED + i))
    monkeypatch.setattr(cards, "VOLUMES", volumes)
    monkeypatch.setattr(cards, "disks", lambda: [cards.Disk(top, True)])
    before = tree(top)
    yield top
    assert tree(top) == before  # never written to, moved off or deleted from


@pytest.fixture
def trash(monkeypatch, home):
    def put(path):
        (home / ".Trash").mkdir(exist_ok=True)
        return path.rename(home / ".Trash" / path.name)

    monkeypatch.setattr(files, "trash_one", put)


def do(home, text, app="Orion", last=None, selected=()):
    steps = file_request(text, app)
    assert steps, text
    work = Files(home, finder=lambda script: list(selected) if "selection" in script else [home / "Desktop"], last=last)
    acts = []
    for step in steps:
        acts.append(work.look_up(step, app == "Finder"))
        work.carry_out(acts[-1])
    return work, acts


def names(folder):
    return sorted(p.name for p in folder.iterdir())


@pytest.mark.parametrize(
    "text",
    [
        FIRST,
        SECOND,
        "Import the footage from the SD card",
        "Move the clips off my memory card into a new folder in Downloads",
    ],
)
@pytest.mark.parametrize("app", ["Finder", "Orion"])
def test_the_videos_go_into_a_new_folder(home, card, text, app):
    work, acts = do(home, text, app)
    folder = home / "Downloads/SD Card 2026-12-17"
    assert names(folder) == ["Clip0001.MXF", "Clip0001M01.XML", "Clip0002.MXF"]  # the XML belongs to the clip
    assert (folder / "Clip0002.MXF").read_bytes() == (card / "PRIVATE/XDROOT/Clip/Clip0002.MXF").read_bytes()
    assert abs((folder / "Clip0001.MXF").stat().st_mtime - FILMED) < 2  # still the time of filming
    assert acts[0].words == "Copied 2 clips (1 MB) to the new folder \u201cSD Card 2026-12-17\u201d in Downloads"
    do(home, text, app)  # again: never into the same folder
    assert names(home / "Downloads") == ["Media", "SD Card 2026-12-17", "SD Card 2026-12-17 2"]


@pytest.mark.parametrize(
    "text, there",
    [
        (
            "Make a new folder in downloads called FS5 test and copy all the videos from the SD card into it",
            "Downloads/FS5 test/Clip0001.MXF",
        ),
        (
            "Copy all the videos from the SD card into a new folder called FS5 test in Documents",
            "Documents/FS5 test/Clip0001.MXF",
        ),
        ("Copy the videos from the SD card to the media folder", "Downloads/Media/Clip0001.MXF"),
        ("Copy the last video from my SD card to the desktop", "Desktop/Clip0002.MXF"),
        (
            "Copy everything from the SD card into a folder on my desktop",
            "Desktop/SD Card 2026-12-17/DSC00001 2.JPG",
        ),
        ("Back up the whole SD card to the desktop", "Desktop/PRIVATE/XDROOT/Thmbnl/Clip0001T01.JPG"),
        ("Copy all the photos from the SD card to documents but don't delete them", "Documents/DSC00001 2.JPG"),
    ],
)
def test_where_it_goes(home, card, text, there):
    do(home, text)
    assert (home / there).is_file()
    assert not list(home.rglob("*.qwenfall-part")) and not list(home.rglob(".hidden.mov"))


def test_copied_before(home, card):
    do(home, "Copy the last video from the SD card to the media folder")
    _, acts = do(home, "Copy the videos from the SD card to the media folder")
    assert acts[0].words == "Copied 1 clip (1 MB) to Media. 1 was there already"
    with pytest.raises(FilesError, match="already has all 2"):
        do(home, "Copy the videos from the SD card to the media folder")
    (home / "Downloads/Media/Clip0001.MXF").write_text("another one")
    do(home, "Copy the videos from the SD card to the media folder")
    assert (home / "Downloads/Media/Clip0001.MXF").read_text() == "another one"  # not replaced
    assert (home / "Downloads/Media/Clip0001 2.MXF").exists()


def test_what_is_selected_on_the_card_is_copied(home, card):
    do(
        home,
        "Move these to the media folder",
        app="Finder",
        selected=[card / "DCIM/100MSDCF", card / "PRIVATE/XDROOT/Clip/Clip0001.MXF"],
    )
    assert names(home / "Downloads/Media") == ["100MSDCF", "Clip0001.MXF"]


def test_undo_and_back(home, card, trash):
    work, _ = do(home, FIRST)
    undone, acts = do(home, "undo that", last=work.done())
    assert names(home / "Downloads") == ["Media"] and acts[0].words == "Moved the 3 copies to the Trash"
    do(home, "put it back", last=undone.done())
    assert len(names(home / "Downloads/SD Card 2026-12-17")) == 3
    work, _ = do(home, SECOND)
    (home / "Downloads/SD Card 2026-12-17 2/mine.txt").write_text("the user's own")
    do(home, "undo that", last=work.done())
    assert names(home / "Downloads/SD Card 2026-12-17 2") == ["mine.txt"]


def test_stopped_in_the_middle_of_a_file(home, card, monkeypatch):
    work = Files(home)
    act = work.look_up(file_request(FIRST, "Finder")[0], True)
    monkeypatch.setattr(cards, "BLOCK", 4)
    work.progress = lambda done, of: done == 3 and work.stop.set()
    work.carry_out(act)
    assert names(act.create) == ["Clip0001.MXF", "Clip0001M01.XML"] and len(work.done().copied) == 2


def test_the_card_is_pulled_out_or_the_mac_is_full(home, card, monkeypatch):
    work = Files(home)
    act = work.look_up(file_request(FIRST, "Finder")[0], True)

    def gone(*a):
        raise OSError(errno.ENXIO, "Device not configured")

    monkeypatch.setattr(cards, "copy_one", gone)
    with pytest.raises(FilesError, match="could not be read any more. 0 of 3 copied"):
        work.carry_out(act)
    monkeypatch.setattr(files.shutil, "disk_usage", lambda path: type("U", (), {"free": 1e9})())
    with pytest.raises(FilesError, match="Nothing was copied: that is 1 MB, and this Mac has 1.0 GB free"):
        Files(home).look_up(file_request(SECOND, "Finder")[0], True)


def test_which_card(home, card, monkeypatch):
    stick = card.parent / "Backup"
    stick.mkdir()
    both = [cards.Disk(card, True), cards.Disk(stick, False)]
    assert cards.choose(both, "Sony FS5 SD card").path == card and cards.choose(both, "USB drive").path == stick
    with pytest.raises(cards.CardError, match="I see no SD card on this Mac. I only see \u201cBackup\u201d"):
        cards.choose(both[1:], "SD card")  # never another disk instead
    two = [cards.Disk(card, True), cards.Disk(card.parent / "FS5", True)]
    with pytest.raises(cards.CardError, match="There are 2"):
        cards.choose(two, "SD card")
    assert cards.choose(two, "Sony FS5 SD card").name == "FS5"
    stick.rmdir()


def test_what_counts_as_a_disk(card, monkeypatch):
    monkeypatch.undo()
    monkeypatch.setattr(cards, "VOLUMES", card.parent)
    for name in ("Installer", "Recovery", "Stick"):
        (card.parent / name).mkdir()
    (card.parent / "Macintosh HD").symlink_to("/")
    told = {
        "Untitled": {"BusProtocol": "Secure Digital", "Internal": True, "RemovableMediaOrExternalDevice": True},
        "Installer": {"BusProtocol": "Disk Image", "Internal": False, "RemovableMediaOrExternalDevice": True},
        "Recovery": {"BusProtocol": "Apple Fabric", "Internal": True, "RemovableMediaOrExternalDevice": False},
        "Stick": {"BusProtocol": "USB", "Internal": False, "RemovableMediaOrExternalDevice": True},
    }
    monkeypatch.setattr(cards.os.path, "ismount", lambda path: True)
    monkeypatch.setattr(
        cards.subprocess,
        "run",
        lambda args, **k: subprocess.CompletedProcess(args, 0, plistlib.dumps(told[Path(args[-1]).name])),
    )
    assert [(d.name, d.card) for d in cards.disks()] == [("Stick", False), ("Untitled", True)]


@pytest.mark.parametrize(
    "text",
    [
        "open the SD card",
        "Where is my SD card?",
        "Show me what's on the SD card",
        "Find the inserted SD card folder",
        "I plugged in my SD card. Open it",
    ],
)
def test_show(home, card, text):
    _, acts = do(home, text)
    assert acts[0].show == [card]


@pytest.mark.parametrize(
    "text",
    [
        "Format the SD card",
        "Copy all the videos from the SD card to Downloads and then delete them from the card",
        "Delete everything on my SD card",
    ],
)
def test_never_deleted(home, card, text):
    with pytest.raises(FilesError, match="never deletes there"):
        do(home, text, app="Finder")
    assert names(home / "Downloads") == ["Media"]


@pytest.mark.parametrize(
    "text",
    ["What is the best SD card?", "How do I format an SD card?", "Find me a video about SD cards on YouTube", "Find a cheap SD card", "Show me the fastest SD card", "Google SD card prices",
     "copy the videos from the SD card except the first one", "copy the videos from the SD card into Premiere", "Write a note about my SD card", "Make a new folder on the SD card"],
)  # fmt: skip
def test_left_to_the_model(text):
    assert file_request(text, "Finder") is None


def test_the_session_copies_longer_than_a_task_may_take(monkeypatch, home, card):
    as_brain_host(monkeypatch, "macos")
    monkeypatch.setattr(files, "HOME", home)
    seen, shown = [], []
    planner(monkeypatch, [['done "the model was asked"']], seen)
    monkeypatch.setattr(files, "show_in_finder", lambda paths, *a: shown.append(paths))
    real = cards.copy_one

    def slow(*a):
        import time

        time.sleep(0.4)
        return real(*a)

    monkeypatch.setattr(cards, "copy_one", slow)

    async def go():
        async with client("drive", platform="macos", drive_consent=True) as (ws, s):
            s.cfg.provider, s.cfg.max_seconds = "openrouter:test/planner", 0.5
            await send(ws, "input.text.append", text=FIRST)
            label = await until(ws, "computer.label.updated", label="Copying 3 of 3")
            data = await until(ws, "task.updated", state="done")
            return label, data

    _, data = asyncio.run(go())
    folder = home / "Downloads/SD Card 2026-12-17"
    assert data["summary"].startswith("Copied 2 clips") and data["summary"].endswith("The card or drive still has them")
    assert len(names(folder)) == 3 and shown == [[folder]] and not seen
