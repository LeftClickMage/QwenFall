"""Files and folders, tried in many ways on made-up trees (23 December 2026).

Everything is in a temporary home folder; Finder, the Trash and the cards are fakes."""

import errno
import os
import shutil
import sys
import unicodedata

import pytest

from qwenfall import cards, filejobs, files
from qwenfall.files import Files, FilesError, file_request, likeness

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="Finder is on the Mac only")

TREE = (
    "Desktop/Homework/Math/", "Desktop/Homework/essay draft.docx", "Desktop/Old Stuff/", "Desktop/photo.png",
    "Desktop/Screenshot 2026-12-18 at 10.00.png", "Desktop/Screenshot 2026-12-19 at 09.00.png",
    "Documents/Calc 3/notes.pdf", "Documents/Calc 3/Homework 4.pdf", "Documents/Engineering/", "Documents/School/Physics/", "Documents/School/Chemistry/",
    "Documents/resume.pdf", "Documents/taken.pdf",
    "Downloads/essay_final.docx", "Downloads/lab report.pdf", "Downloads/taken.pdf", "Downloads/invoice march.pdf", "Downloads/movie.mov",
    "Pictures/Photos Library.photoslibrary/db", "Pictures/beach.jpg", "Pictures/dog.heic", "Movies/", "Music/",
)  # fmt: skip


def add(home, *names):
    for name in names:
        path = home / name
        (path if name.endswith("/") else path.parent).mkdir(parents=True, exist_ok=True)
        if not name.endswith("/"):
            path.write_text(name)


@pytest.fixture
def home(tmp_path, monkeypatch):
    home = (tmp_path / "home").resolve()
    add(home, *TREE)

    def put(path):
        assert home in path.parents
        (home / ".Trash").mkdir(exist_ok=True)
        return path.rename(home / ".Trash" / path.name)

    monkeypatch.setattr(files, "trash_one", put)
    return home


def tree(home):
    """Every file with what is in it; the Trash is left out."""
    return {
        str(p.relative_to(home)): p.read_bytes() if p.is_file() and not p.is_symlink() else None
        for p in home.rglob("*")
        if ".Trash" not in p.parts
    }


def do(home, text, app="Orion", front=None, selected=(), last=None):
    steps = file_request(text, app, last is not None)
    assert steps, text
    work = Files(home, finder=lambda script: list(selected) if "selection" in script else [front or home / "Desktop"], last=last)
    acts = []
    for step in steps:
        acts.append(work.look_up(step, app == "Finder"))
        work.carry_out(acts[-1])
    return work, acts


def changed(home, before):
    now = tree(home)
    return sorted(before.keys() - now.keys()), sorted(now.keys() - before.keys())


# ------------------------------------------------------------ the right file


@pytest.mark.parametrize(
    "said, name",
    [("homework 5", "Homework 4.pdf"), ("lab report 2", "lab report 3.pdf"), ("lab report 2", "lab report.pdf"), ("section a notes", "Section B notes"),
     ("monday night shoot", "Sunday Night Shoot"), ("unit ii review", "Unit III Review.pdf"), ("January invoice", "February Invoice.pdf")],
)  # fmt: skip
def test_a_name_with_another_number_is_another_file(said, name):
    assert likeness(said, name, False) == 0


def test_a_slip_of_the_tongue_is_still_understood():
    assert likeness("enginering", "Engineering", True) == 1 and likeness("home work 4", "Homework 4.pdf", False) == 4


def test_no_other_file_moves_than_the_one_with_that_number(home):
    before = tree(home)
    for text in ("move the homework 5 pdf to downloads", "rename homework 3 pdf to old", "move the lab report 2 to documents"):
        with pytest.raises(FilesError, match="found nothing"):
            do(home, text)
    assert tree(home) == before


@pytest.mark.parametrize("form", ["NFC", "NFD"])
@pytest.mark.parametrize("said", ["the r\u00e9sum\u00e9", "the resume", "r\u00e9sum\u00e9.pdf", unicodedata.normalize("NFD", "the r\u00e9sum\u00e9 pdf")])
def test_accents_however_they_are_written(home, form, said):
    (home / "Documents/resume.pdf").unlink()
    name = unicodedata.normalize(form, "R\u00e9sum\u00e9.pdf")
    add(home, f"Downloads/{name}")
    do(home, f"move {said} to the desktop")
    assert (home / "Desktop" / name).exists() and not (home / "Downloads" / name).exists()


def test_the_newest_is_neither_a_running_download_nor_a_dead_link(home):
    add(home, "Downloads/film.mp4.crdownload", "Downloads/disk.zip.download/part")
    (home / "Downloads/movie.mov").touch()
    os.symlink("/nowhere/x.pdf", home / "Downloads/dead.pdf")
    os.utime(home / "Downloads/dead.pdf", (1, 1), follow_symlinks=False)
    work = Files(home)
    found = work.find(files._what("the last 20 downloads"), False)
    assert {"dead.pdf", "movie.mov"} < {p.name for p in found} and not any("download" in p.suffix for p in found)
    do(home, "move everything from downloads to a folder called Sorted on the desktop")
    assert sorted(p.name for p in (home / "Downloads").iterdir()) == ["disk.zip.download", "film.mp4.crdownload"]


@pytest.mark.skipif(sys.platform != "darwin", reason="the date a file was added is macOS's")
def test_opening_an_old_file_does_not_make_it_the_newest(home):
    old, new = home / "Downloads/invoice march.pdf", home / "Downloads/new.pdf"
    add(home, "Downloads/new.pdf")
    os.chmod(old, 0o600)  # sets the time that opening it sets
    assert old.stat().st_ctime > new.stat().st_ctime
    assert Files(home).find(files._what("my last download"), False) == [new]


def test_the_newest_of_a_kind_in_a_folder_is_shown(home):
    _, acts = do(home, "show me the most recent pdf in downloads")
    assert acts[0].show[0].suffix == ".pdf" and acts[0].show[0].parent.name == "Downloads"
    _, acts = do(home, "show me the last three downloads")
    assert len(acts[0].show) == 3 and acts[0].words == "Here are 3 files"
    _, acts = do(home, "show me the lab report in Finder")
    assert acts[0].show == [home / "Downloads/lab report.pdf"]


@pytest.mark.parametrize(
    "text, gone, there",
    [
        ("move the notes file in calc three to the desktop", "Documents/Calc 3/notes.pdf", "Desktop/notes.pdf"),
        ("move the invoice from march to the desktop", "Downloads/invoice march.pdf", "Desktop/invoice march.pdf"),
        ("move the lab report to School/Chemistry", "Downloads/lab report.pdf", "Documents/School/Chemistry/lab report.pdf"),
        ("move that lab report to the desktop", "Downloads/lab report.pdf", "Desktop/lab report.pdf"),
        ("transfer the movie file to a new folder called Trip in documents thanks", "Downloads/movie.mov", "Documents/Trip/movie.mov"),
        ("move the resume to my movies folder, thank you so much", "Documents/resume.pdf", "Movies/resume.pdf"),
        ("rename the lab report to Thanks", "Downloads/lab report.pdf", "Downloads/Thanks.pdf"),
        ("put the files on my desktop in the Old Stuff folder", "Desktop/photo.png", "Desktop/Old Stuff/photo.png"),
        ("put everything on my desktop in the Old Stuff folder", "Desktop/Homework/Math", "Desktop/Old Stuff/Homework/Math"),
        ("move every pdf in calc 3 to the desktop", "Documents/Calc 3/notes.pdf", "Desktop/notes.pdf"),
        ("move the contents of calc 3 to the desktop", "Documents/Calc 3/notes.pdf", "Desktop/notes.pdf"),
        ("make a folder in documents and move the lab report into it", "Downloads/lab report.pdf", "Documents/untitled folder/lab report.pdf"),
    ],
)  # fmt: skip
def test_more_ways_to_say_it(home, text, gone, there):
    before = tree(home)
    work, _ = do(home, text)
    assert not (home / gone).exists() and (home / there).exists()
    do(home, "put it back", last=work.done())
    assert tree(home) == before


def test_a_path_in_a_place_and_a_folder_without_a_name(home):
    do(home, "make School/Biology/Notes in documents")
    assert (home / "Documents/School/Biology/Notes").is_dir() and not (home / "Desktop/School").exists()
    do(home, "make a new folder on the desktop")
    assert (home / "Desktop/untitled folder").is_dir()


# ----------------------------------------------------------------- nothing lost


def test_files_with_one_name_from_two_folders(home):
    add(home, "Desktop/a/x.pdf", "Desktop/b/X.pdf", "Desktop/b/y.pdf")
    chosen = [home / "Desktop/a/x.pdf", home / "Desktop/b/X.pdf", home / "Desktop/b/y.pdf"]
    _, acts = do(home, "move these to documents", "Finder", selected=chosen)
    assert "1 stayed" in acts[0].words and not chosen[0].exists() and chosen[1].exists()
    assert (home / "Documents/x.pdf").read_text() == "Desktop/a/x.pdf" and (home / "Documents/y.pdf").exists()


@pytest.mark.parametrize("inner_first", [True, False])
def test_a_folder_selected_together_with_what_is_in_it(home, inner_first):
    add(home, "Desktop/a/x.pdf")
    chosen = [home / "Desktop/a", home / "Desktop/a/x.pdf"][:: -1 if inner_first else 1]
    work, _ = do(home, "move these to documents", "Finder", selected=chosen)
    assert (home / "Documents/a/x.pdf").exists() and not (home / "Documents/x.pdf").exists()
    do(home, "put them back", last=work.done())
    do(home, "delete these", "Finder", selected=chosen)
    assert (home / ".Trash/a/x.pdf").exists()


def test_the_photos_library_stays(home):
    before = tree(home)
    library = home / "Pictures/Photos Library.photoslibrary"
    for text, chosen in (("move the photos library to downloads", ()), ("delete this", [library]), ("rename this to old", [library])):
        with pytest.raises(FilesError, match="stays as it is"):
            do(home, text, "Finder", selected=chosen)
    assert tree(home) == before
    do(home, "move everything in pictures to documents")
    assert library.exists() and (home / "Documents/beach.jpg").exists()


def test_what_is_selected_has_to_be_where_they_say(home):
    before = tree(home)
    chosen = [home / "Downloads/lab report.pdf"]
    for text in ("remove this from my cart", "delete this from my desktop"):
        with pytest.raises(FilesError):
            do(home, text, "Finder", selected=chosen)
    assert tree(home) == before
    do(home, "delete this from my downloads", "Finder", selected=chosen)
    assert not chosen[0].exists()


@pytest.mark.parametrize(
    "old, new, longer",
    [("x.tar.gz", "backup.tar.gz", "x - Final.tar.gz"), ("Dr. Smith notes", "backup", "Dr. Smith notes - Final"), ("Report v1.2", "backup", "Report v1.2 - Final"),
     ("Pack.app/", "backup.app", "Pack - Final.app"), ("a.mp3", "backup.mp3", "a - Final.mp3")],
)  # fmt: skip
def test_only_a_real_ending_is_kept(home, old, new, longer):
    add(home, f"Downloads/{old}")
    path = home / "Downloads" / old.rstrip("/")
    work, _ = do(home, "rename this to backup", "Finder", selected=[path])
    assert (home / "Downloads" / new).exists()
    do(home, "put it back", last=work.done())
    do(home, "add Final to the end of this file's name", "Finder", selected=[path])
    assert (home / "Downloads" / longer).exists()


def test_a_file_that_is_only_in_icloud_is_in_the_way(home):
    add(home, "Documents/.lab report.pdf.icloud")
    with pytest.raises(FilesError, match="already has"):
        do(home, "move the lab report to documents")


def test_links_never_lead_out_of_the_home_folder(home, tmp_path):
    out = tmp_path / "outside"
    add(out, "x.pdf")
    os.symlink(out, home / "Desktop/Elsewhere")
    before = tree(home)
    for text in ("move the lab report to the Elsewhere folder", "copy the lab report to the Elsewhere folder", "move all files from the Elsewhere folder to the desktop",
                 "copy all files from the Elsewhere folder to the desktop", "make a folder called A in the Elsewhere folder"):  # fmt: skip
        with pytest.raises(FilesError, match="home folder"):
            do(home, text)
    assert tree(home) == before and os.listdir(out) == ["x.pdf"]


def test_stopped_or_refused_halfway_can_be_undone(home, monkeypatch):
    before, real, seen = tree(home), files.move_one, []

    def refuses(old, new):
        seen.append(old)
        if len(seen) == 3:
            raise PermissionError(errno.EACCES, "Permission denied", str(old))
        real(old, new)

    monkeypatch.setattr(files, "move_one", refuses)
    step = file_request("move all pdfs from downloads to the School folder", "Orion")[0]
    work = Files(home)
    with pytest.raises(FilesError, match="2 of 3 moved"):
        work.carry_out(work.look_up(step, False))
    do(home, "put them back", last=work.done())
    assert tree(home) == before


def test_a_failed_delete_says_what_is_in_the_trash(home, monkeypatch):
    put = files.trash_one

    def refuses(path):
        if path.name == "taken.pdf":
            raise PermissionError(errno.EACCES, "Permission denied", str(path))
        return put(path)

    monkeypatch.setattr(files, "trash_one", refuses)
    with pytest.raises(FilesError, match="2 of 3 moved to the Trash"):
        do(home, "delete all the pdfs in downloads", "Finder")


# --------------------------------------------------------------- copies on the Mac


@pytest.mark.parametrize(
    "text, new",
    [
        ("copy the lab report to my desktop", ["Desktop/lab report.pdf"]),
        ("can you copy the lab report pdf into the School folder please", ["Documents/School/lab report.pdf"]),
        ("put a copy of the resume on my desktop", ["Desktop/resume.pdf"]),
        ("save a copy of the notes file in calc 3 to downloads", ["Downloads/notes.pdf"]),
        ("make a copy of the notes file in calc three in a new folder called Zed on the desktop", ["Desktop/Zed", "Desktop/Zed/notes.pdf"]),
        ("copy the calc 3 folder to the desktop", ["Desktop/Calc 3", "Desktop/Calc 3/Homework 4.pdf", "Desktop/Calc 3/notes.pdf"]),
        ("duplicate the resume", ["Documents/resume copy.pdf"]),
        ("make a copy of the calc 3 folder", ["Documents/Calc 3 copy", "Documents/Calc 3 copy/Homework 4.pdf", "Documents/Calc 3 copy/notes.pdf"]),
        ("copy all the photos from pictures to a new folder called Pics on the desktop", ["Desktop/Pics", "Desktop/Pics/beach.jpg", "Desktop/Pics/dog.heic"]),
        ("make a folder called Backup on the desktop and copy the lab report into it", ["Desktop/Backup", "Desktop/Backup/lab report.pdf"]),
    ],
)  # fmt: skip
@pytest.mark.parametrize("clones", [True, False])
def test_a_copy_leaves_the_original(home, monkeypatch, text, new, clones):
    if not clones:  # a disk that cannot: the files are read and written
        monkeypatch.setattr(files, "clone_one", _written(files.clone_one, monkeypatch))
    before = tree(home)
    work, _ = do(home, text)
    now = tree(home)
    assert sorted(now.keys() - before.keys()) == new and {k: now[k] for k in before} == before
    do(home, "undo that", last=work.done())
    assert tree(home) == before


def _written(clone_one, monkeypatch):
    def call(source, target):
        with monkeypatch.context() as patch:
            patch.setattr(files.sys, "platform", "linux")
            clone_one(source, target)

    return call


def test_a_copy_replaces_nothing(home):
    before = tree(home)
    for text in ("copy taken.pdf from downloads to documents", "copy the resume pdf to documents", "copy the school folder into the physics folder"):
        with pytest.raises(FilesError):
            do(home, text)
    assert tree(home) == before
    do(home, "duplicate the resume")
    do(home, "duplicate the resume.pdf in documents")
    assert (home / "Documents/resume copy 2.pdf").read_text() == "Documents/resume.pdf"
    with pytest.raises(FileExistsError):
        files.clone_one(home / "Documents/resume.pdf", home / "Documents/taken.pdf")


@pytest.mark.parametrize(
    "said, line, does",
    [("copy the essay final to documents", "copy the essay final to Documents", "copy"), ("copy the essay final to documents", "move the essay final to Documents", "copy"),
     ("move the essay final to documents", "copy the essay final to Documents", "move")],
)  # fmt: skip
def test_the_model_makes_no_move_of_a_copy(said, line, does):
    assert [s.do for s in filejobs.read_jobs(said, line)] == [does]


# ----------------------------------------------------------- it, them, there, undo


@pytest.mark.parametrize(
    "first, then, there",
    [
        ("make a folder called Trip on the desktop", "move the lab report into it", "Desktop/Trip/lab report.pdf"),
        ("make a folder called Trip on the desktop", "now move all pdfs from downloads in there", "Desktop/Trip/taken.pdf"),
        ("make a folder called Trip on the desktop", "make a folder called Day 1 in it", "Desktop/Trip/Day 1"),
        ("make a folder called Trip on the desktop", "rename it to Journey", "Desktop/Journey"),
        ("make folders called Raw and Audio on the desktop", "move them to documents", "Documents/Audio"),
        ("move the calc 3 folder to the desktop", "put the lab report in it", "Desktop/Calc 3/lab report.pdf"),
        ("move the lab report to the School folder", "put the invoice march pdf in there too", "Documents/School/invoice march.pdf"),
        ("move the lab report to documents", "actually put it on the desktop", "Desktop/lab report.pdf"),
        ("copy the lab report to documents", "rename it to physics", "Documents/physics.pdf"),
        ("move the lab report to documents and rename it to physics", "move it to the desktop", "Desktop/physics.pdf"),
    ],
)
def test_what_it_and_there_are_after_the_request_before(home, first, then, there):
    work, _ = do(home, first)
    do(home, then, last=work.done())
    assert (home / there).exists()


def test_open_it_after_a_move(home):
    work, _ = do(home, "move the lab report to the School folder")
    _, acts = do(home, "open it", last=work.done())
    assert acts[0].show == [home / "Documents/School/lab report.pdf"] and acts[0].opens
    _, acts = do(home, "open that folder", last=work.done())
    assert acts[0].show == [home / "Documents/School"]


def test_a_folder_is_not_called_in_it():
    assert file_request("make a folder called Day 1 in it", "Orion") is None


def test_delete_it_asks_when_something_else_is_selected(home):
    work, _ = do(home, "move the lab report to documents", "Finder")
    moved = home / "Documents/lab report.pdf"
    for chosen, asks in (([moved], False), ([home / "Downloads/movie.mov"], True)):
        now = Files(home, finder=lambda script, chosen=chosen: chosen, last=work.done())
        act = now.look_up(file_request("delete it", "Finder", True)[0], True)
        assert act.trash == [moved] and act.always_ask is asks


@pytest.mark.parametrize(
    "first, meanwhile, says",
    [
        ("move the notes pdf from calc 3 to the desktop", lambda h: shutil.rmtree(h / "Documents/Calc 3"), "Calc 3.* not there any more"),
        ("make a folder called P in documents", lambda h: add(h, "Documents/P/mine.txt"), "not empty any more"),
        ("make a folder called P in documents", lambda h: (h / "Documents/P").rename(h / "Documents/Q"), "not there any more"),
        ("move the lab report to documents", lambda h: add(h, "Downloads/lab report.pdf"), "already has"),
        ("copy the lab report to documents", lambda h: (h / "Documents/lab report.pdf").unlink(), "not there any more"),
    ],
)
def test_undo_after_something_changed_says_so_and_loses_nothing(home, first, meanwhile, says):
    work, _ = do(home, first)
    meanwhile(home)
    before = tree(home)
    with pytest.raises(FilesError, match=says):
        do(home, "undo that", last=work.done())
    assert tree(home) == before


def test_undo_counts_a_file_once(home):
    work, _ = do(home, "move the lab report to the desktop and rename it to physics")
    _, acts = do(home, "put it back", last=work.done())
    assert acts[0].words == "Put \u201cphysics.pdf\u201d back"


# ------------------------------------------------------------------------- cards


@pytest.fixture
def card(tmp_path, monkeypatch):
    volumes = (tmp_path / "Volumes").resolve()
    add(volumes / "Untitled", "PRIVATE/M4ROOT/CLIP/C0001.MP4", "PRIVATE/M4ROOT/CLIP/C0001M01.XML", "PRIVATE/M4ROOT/CLIP/C0002.MP4", "DCIM/100MSDCF/DSC00001.JPG")
    monkeypatch.setattr(cards, "VOLUMES", volumes)
    monkeypatch.setattr(cards, "disks", lambda: [cards.Disk(volumes / "Untitled", True)])
    return volumes / "Untitled"


@pytest.fixture
def drive(tmp_path, monkeypatch):
    volumes = (tmp_path / "Volumes").resolve()
    add(volumes / "STICK", "a.mov", "b.txt")
    monkeypatch.setattr(cards, "VOLUMES", volumes)
    monkeypatch.setattr(cards, "disks", lambda: [cards.Disk(volumes / "STICK", False)])
    return volumes / "STICK"


def test_two_kinds_into_two_folders(home, card):
    before = tree(card)
    do(home, "copy the videos from the SD card into a folder called A in documents and the photos into a folder called B in documents")
    assert sorted(p.name for p in (home / "Documents/A").iterdir()) == ["C0001.MP4", "C0001M01.XML", "C0002.MP4"]
    assert [p.name for p in (home / "Documents/B").iterdir()] == ["DSC00001.JPG"] and tree(card) == before


def test_them_after_a_copy_from_a_card(home, card):
    before = tree(card)
    work, _ = do(home, "copy all the videos from my SD card to documents")
    moved, _ = do(home, "move them to the desktop", last=work.done())
    assert (home / "Desktop/C0001M01.XML").exists() and not (home / "Documents/C0001.MP4").exists()
    do(home, "put them back", last=moved.done())
    again = Files(home, finder=lambda script: [], last=work.done())
    act = again.look_up(file_request("delete them", "Finder", True)[0], True)
    assert act.always_ask and all(home in p.parents for p in act.trash) and tree(card) == before


def test_a_card_that_is_pulled_out_while_it_is_read(home, card, monkeypatch):
    real = cards.footage

    def pulled(*a, **k):
        found = real(*a, **k)
        shutil.rmtree(card)
        return found

    monkeypatch.setattr(cards, "footage", pulled)
    before = tree(home)
    with pytest.raises(FilesError, match="could not be read any more"):
        do(home, "copy all the videos from my SD card to documents")
    assert tree(home) == before


@pytest.mark.parametrize("what", ["all the files from the USB drive", "all the videos from the USB drive", "the whole USB drive"])
def test_a_dead_link_on_a_drive_is_passed_over(home, drive, what):
    os.symlink("/nowhere", drive / "dead.mov")
    do(home, f"copy {what} to documents")
    assert (home / "Documents/a.mov").exists() and not os.path.lexists(home / "Documents/dead.mov")


def test_long_names_and_accents_from_a_drive(home, drive):
    long = "x" * 200 + "\U0001f525" * 20 + ".pdf"
    add(drive, unicodedata.normalize("NFD", "Caf\u00e9.pdf"), long)
    add(home, unicodedata.normalize("NFC", "Documents/Caf\u00e9.pdf"))
    do(home, "copy all the files from the USB drive to documents")
    assert (home / "Documents" / long).exists() and (home / "Documents/Caf\u00e9.pdf").read_text() == "Documents/Caf\u00e9.pdf"
    assert (home / "Documents/Caf\u00e9 2.pdf").exists()


# ------------------------------------------------------------- other things meant

OTHER_THINGS = """send a message: move all the pdfs from downloads to the desktop|make a new bookmark folder called School|where is the download button
where's the download link|open the pdf on this page|find the latest video from that channel|select the folder icon|select the document title|go to the file tab
move the document window to the left|highlight the pdf text|copy the link to the video|copy this paragraph|copy the text to my notes|copy the title of the pdf|copy everything on this page
copy the first paragraph to the clipboard|copy the answer and paste it into the document|copy and paste the lab report into the document|copy the summary into the report
make a copy of this page|make a copy of the slide|duplicate this slide|duplicate the tab|duplicate the event|send a copy of the essay to Sam|copy the essay to my email
pull up the video from yesterday|type copy the lab report to the desktop|did you copy the lab report to documents|how do I copy the lab report to documents
don't copy the lab report to the desktop|I copied the lab report to documents|remind me to copy the lab report to documents|copy the lab report|copy it|copy that""".replace("\n", "|").split("|")


@pytest.mark.parametrize("text", OTHER_THINGS)
@pytest.mark.parametrize("app", ["Safari", "Zen", "Mail"])
def test_nothing_about_files(text, app):
    assert file_request(text, app) is None
