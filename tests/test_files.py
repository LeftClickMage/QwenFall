"""Showing, moving, renaming and making files and folders (19 December 2026).

Everything happens in a temporary home folder; Finder is never asked or opened."""

import asyncio
import os
import sys
import time

import pytest

from qwenfall import files
from qwenfall.files import Files, FilesError, file_request, likeness
from brain_host import as_brain_host
from test_background_recovery import client, planner, send, until

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="Finder is on the Mac only")


@pytest.fixture
def home(tmp_path):
    for name in (
        "Desktop/Homework/Math/", "Desktop/Screenshot 2026-12-18 at 10.00.png", "Desktop/Screenshot 2026-12-19 at 09.00.png", "Desktop/photo.png",
        "Documents/Calc 3/notes.pdf", "Documents/Engineering/", "Documents/resume.pdf", "Documents/taken.pdf",
        "Downloads/essay_final.docx", "Downloads/lab report.pdf", "Downloads/taken.pdf", "Downloads/invoice march.pdf", "Downloads/movie.mov",
        "Downloads/Pack.app/inner.pdf", "Downloads/.hidden.pdf", "Pictures/", "Library/secret.pdf",
    ):  # fmt: skip
        path = tmp_path / name
        (path if name.endswith("/") else path.parent).mkdir(parents=True, exist_ok=True)
        if not name.endswith("/"):
            path.write_text(name)
    return tmp_path.resolve()


def do(home, text, app="Orion", front=None, selected=(), last=None):
    steps = file_request(text, app)
    assert steps, text
    work = Files(
        home, finder=lambda script: list(selected) if "selection" in script else [front or home / "Desktop"], last=last
    )
    acts = []
    for step in steps:
        acts.append(work.look_up(step, app == "Finder"))
        work.carry_out(acts[-1])
    return work, acts


def tree(home):
    return {str(p.relative_to(home)) for p in home.rglob("*")}


@pytest.mark.parametrize(
    "text, gone, there",
    [
        (
            "Move the essay final from Downloads to my Homework folder",
            "Downloads/essay_final.docx",
            "Desktop/Homework/essay_final.docx",
        ),
        ("Can you move the file lab report to my desktop?", "Downloads/lab report.pdf", "Desktop/lab report.pdf"),
        (
            "Please move the lab report dot pdf from downloads to documents",
            "Downloads/lab report.pdf",
            "Documents/lab report.pdf",
        ),
        ("put the resume pdf in the math folder", "Documents/resume.pdf", "Desktop/Homework/Math/resume.pdf"),
        (
            "move the calc three folder into the engineering folder",
            "Documents/Calc 3",
            "Documents/Engineering/Calc 3/notes.pdf",
        ),
        ("Rename the file essay final to history essay", "Downloads/essay_final.docx", "Downloads/history essay.docx"),
        (
            "Go to downloads and move the lab report to documents",
            "Downloads/lab report.pdf",
            "Documents/lab report.pdf",
        ),
        (
            "Move the lab report file to a new folder called Physics in Documents",
            "Downloads/lab report.pdf",
            "Documents/Physics/lab report.pdf",
        ),
        (
            "Open Finder, go to downloads, and then move the movie file to the desktop",
            "Downloads/movie.mov",
            "Desktop/movie.mov",
        ),
    ],
)
def test_one_thing_moves_and_comes_back(home, text, gone, there):
    before = tree(home)
    work, _ = do(home, text)
    assert not (home / gone).exists() and (home / there).exists()
    do(home, "put it back", last=work.done())
    assert tree(home) == before


def test_all_of_a_kind(home):
    work, acts = do(home, "Make a folder called Papers in documents and move all the pdfs from downloads into it")
    assert {p.name for p in (home / "Documents/Papers").iterdir()} == {
        "lab report.pdf",
        "taken.pdf",
        "invoice march.pdf",
    }
    assert acts[1].question == "Move 3 files from Downloads to Papers" and acts[1].words == "Moved 3 files to Papers"
    assert (home / "Downloads/Pack.app/inner.pdf").exists() and (home / "Downloads/.hidden.pdf").exists()
    _, acts = do(home, "put them back", last=work.done())
    assert not (home / "Documents/Papers").exists() and (home / "Downloads/taken.pdf").exists()


def test_the_same_said_in_other_ways(home):
    do(home, "Take all the pdfs in downloads and put them in a folder called Old Stuff")  # there is none yet
    assert (home / "Downloads/Old Stuff/taken.pdf").exists()
    (home / "Documents/School").mkdir()
    do(home, "Put the Calc 3 and Engineering folders in the School folder")
    assert (home / "Documents/School/Calc 3/notes.pdf").exists() and (home / "Documents/School/Engineering").is_dir()
    work, _ = do(
        home, "Move the essay final and the movie from downloads to the Calc 3 folder inside of the School folder"
    )
    assert {"essay_final.docx", "movie.mov"} < {p.name for p in (home / "Documents/School/Calc 3").iterdir()}
    steps = file_request("Move them to the desktop instead", "Orion", recent=True)
    again = Files(home, last=work.done())
    again.carry_out(again.look_up(steps[0], False))
    assert (home / "Desktop/movie.mov").exists() and (home / "Desktop/essay_final.docx").exists()
    _, acts = do(home, "Show me what's in my downloads")
    assert acts[0].show == [home / "Downloads"]


@pytest.fixture
def stills(home):
    folder = home / "Downloads/Edited Videos"
    folder.mkdir()
    for name in (
        "Vibe Test_1.7.2.jpg",
        "Vibe Test_1.8.1.jpg",
        "Vibe Test_1.10.1.JPG",
        "Vibe Test_1.7.2.drx",
        "1000fps test.mp4",
        "test stills_1.1.1.jpg",
    ):
        (folder / name).write_text(name)
    return folder


@pytest.mark.parametrize("app", ["Finder", "Orion"])
@pytest.mark.parametrize(
    "text",
    [
        "I have Finder opened up right now. Can you move the vibe test JPEGs into a folder together?",
        "Select all the vibe test JPEGs and move them into a folder", "put all the vibe test jpgs in their own folder",
        "Group the vibe test photos together", "Make a new folder with the vibe test JPEGs in it",
    ],
)  # fmt: skip
def test_a_new_folder_with_the_files_that_were_named(home, stills, app, text):
    """19 December, 16:27: the model clicked the files one by one for 46 s."""
    work, acts = do(home, text, app, front=stills)
    assert {p.name for p in (stills / "Vibe Test").iterdir()} == {
        "Vibe Test_1.7.2.jpg",
        "Vibe Test_1.8.1.jpg",
        "Vibe Test_1.10.1.JPG",
    }
    assert (stills / "Vibe Test_1.7.2.drx").exists() and acts[-1].show == [stills / "Vibe Test"]
    do(home, "put them back", last=work.done())
    assert not (stills / "Vibe Test").exists() and (stills / "Vibe Test_1.7.2.jpg").exists()


def test_finder_may_refuse_to_say_which_folder_it_shows(home, stills):
    def refused(script):
        raise FilesError("macOS does not let QwenFall ask Finder.")

    work = Files(home, finder=refused)
    act = work.look_up(file_request("move the vibe test JPEGs into a folder", "Finder")[0], True)
    assert len(act.moves) == 3 and act.create == stills / "Vibe Test"


def test_select(home, stills):
    _, acts = do(home, "select all the vibe test files", "Finder", front=stills)
    assert len(acts[0].show) == 4 and not acts[0].moves
    _, acts = do(
        home,
        "make a new folder with the selection",
        "Finder",
        front=stills,
        selected=[stills / "Vibe Test_1.7.2.drx", stills / "1000fps test.mp4"],
    )
    assert (stills / "New Folder/1000fps test.mp4").exists()
    for text in (
        "select all",
        "select the text",
        "select the first paragraph",
        "move the file into the folder",
        "make a new folder for my photos app",
    ):
        assert file_request(text, "Finder") is None


@pytest.mark.parametrize("heard", ["both SPSS TJLBTS files", "both SPSSTJL BTS files", "the SPSS TJL BTS pictures"])
def test_words_run_together_by_speech(home, heard):
    for name in ("SPSS TJL BTS 2.png", "SPSS TJL bts.png", "SPSS other.png"):
        (home / "Downloads" / name).write_text("x")
    (home / "Documents/Media").mkdir()
    (home / "Downloads/Media").mkdir()
    do(home, f"Can you move {heard} to the media folder?")
    assert {p.name for p in (home / "Downloads/Media").iterdir()} == {"SPSS TJL BTS 2.png", "SPSS TJL bts.png"}


def test_names_and_newest(home):
    do(home, "move all files with invoice in the name from downloads to documents")
    assert (home / "Documents/invoice march.pdf").exists() and (home / "Downloads/lab report.pdf").exists()
    old, new = home / "Desktop/Screenshot 2026-12-18 at 10.00.png", home / "Desktop/Screenshot 2026-12-19 at 09.00.png"
    _, acts = do(home, "Put all my screenshots in a new folder called Shots on my desktop")
    assert {p.name for p in (home / "Desktop/Shots").iterdir()} == {old.name, new.name} and (
        home / "Desktop/photo.png"
    ).exists()
    late = home / "Downloads/late.zip"
    late.write_text("x")
    os.utime(late, (time.time() + 50, time.time() + 50))
    do(home, "Move my latest download to the desktop")
    assert (home / "Desktop/late.zip").exists()


def test_what_is_selected_in_finder(home):
    chosen = [home / "Desktop/photo.png", home / "Downloads/movie.mov"]
    do(home, "move these to my documents", "Finder", selected=chosen)
    assert (home / "Documents/photo.png").exists() and (home / "Documents/movie.mov").exists()
    with pytest.raises(FilesError, match="Nothing is selected"):
        do(home, "move this to the desktop", "Finder")


def test_finder_s_own_folder_comes_first(home):
    (home / "Documents/Engineering/Math").mkdir()
    _, acts = do(home, "go into the math folder", "Finder", front=home / "Documents/Engineering")
    assert acts[0].show[0].parent.name in ("Engineering", "Homework")
    _, acts = do(home, "make a new folder", "Finder", front=home / "Documents/Engineering")
    assert (home / "Documents/Engineering/untitled folder").is_dir()


def test_nothing_is_replaced(home):
    with pytest.raises(FilesError, match="already has"):
        do(home, "move the taken pdf from downloads to documents")
    assert (home / "Documents/taken.pdf").read_text() == "Documents/taken.pdf" and (
        home / "Downloads/taken.pdf"
    ).exists()
    work, acts = do(home, "move all the pdfs from downloads to documents")
    assert (
        "1 stayed" in acts[0].words
        and len(work.moved) == 2
        and (home / "Documents/taken.pdf").read_text() == "Documents/taken.pdf"
    )
    (home / "a").write_text("a")
    (home / "b").write_text("b")
    with pytest.raises(FileExistsError):
        files.move_one(home / "a", home / "b")  # also when it appeared after the look
    assert (home / "b").read_text() == "b"


@pytest.mark.parametrize(
    "text, why",
    [
        ("move the pdfs from downloads folder to the library folder", "no folder called"),
        ("move the documents folder to the desktop", "belongs to macOS"),
        ("move the homework folder into the math folder", "cannot go into itself"),
        ("move the unicorn file to the desktop", "nothing called"),
        ("move the resume file to the unicorn folder", "no folder called"),
        ("move the screenshot 2026 file to documents", "2 things fit"),
        ("move the resume file to documents", "already in Documents"),
        ("make a folder called Homework on my desktop", "already has"),
        ("rename the file resume to .bashrc", None),
    ],
)
def test_refused_before_anything_moves(home, text, why):
    before = tree(home)
    if why is None:
        do(home, text)  # the dot is dropped: a name, not a hidden file
        assert (home / "Documents/bashrc.pdf").exists()
        return
    with pytest.raises(FilesError, match=why):
        do(home, text)
    assert tree(home) == before


def test_only_inside_the_home_folder(home, tmp_path_factory):
    outside = tmp_path_factory.mktemp("outside")
    (outside / "x.txt").write_text("x")
    for chosen in (
        outside / "x.txt",
        home / "Library/secret.pdf",
        home / "Downloads/.hidden.pdf",
        home / "Downloads/Pack.app/inner.pdf",
    ):
        with pytest.raises(FilesError, match="home folder"):
            do(home, "move this to the desktop", "Finder", selected=[chosen])
        assert chosen.exists()
    (home / "Desktop/link").symlink_to(outside)
    (home / "Desktop/link2").symlink_to("/etc")
    with pytest.raises(FilesError):
        do(home, "move the resume file to the link folder on my desktop")
    assert not (outside / "resume.pdf").exists()


def test_show(home):
    _, acts = do(home, "Open the Calc 3 folder in Documents")
    assert acts[0].show == [home / "Documents/Calc 3"]
    _, acts = do(home, "where is the file lab report?")
    assert acts[0].show == [home / "Downloads/lab report.pdf"] and not acts[0].opens
    _, acts = do(home, "open the lab report pdf")
    assert acts[0].opens
    (home / "Downloads/run me.command").write_text("rm")
    _, acts = do(home, "open the file run me")
    assert not acts[0].opens  # shown in Finder, never run


def test_likeness():
    assert likeness("calc three", "Calc_3.pdf", False) == 4
    assert likeness("lab report", "Physics Lab Report v2.docx", False) == 3
    assert likeness("homwork", "Homework", True) == 1
    assert likeness("essay", "resume.pdf", False) == 0


@pytest.mark.parametrize(
    "text",
    """Move the mouse to the left|Move this window to the right|Put a summary in a new note|move this email to the Work folder|Open Finder.|Open downloads
    |Find me a picture of a cat|Show me the latest video|put the pdf in the email|Send the file to Sarah|Move the meeting to Friday|make a new note
    |Go to youtube.com|Go to settings and turn on dark mode|open the notes app|show me how to make a folder|delete this email|empty the trash
    |delete the essay permanently|Open the Homework folder on Google Drive|Find the most recent Mr. Beast video.|Move on to the next question
    |open the second file|open the file menu|create a spreadsheet|Type this exactly. Move the file to downloads.|send a message to Sarah
    |Copy the file's name and put it in a note|Look up best places and put them into a notes app""".split("|"),
)
def test_other_requests_are_left_alone(text):
    assert file_request(text.strip(), "Orion") is None and file_request(text.strip(), "Finder") is None


def test_this_means_finder_only_when_finder_is_in_front():
    assert file_request("Put this on my desktop", "Safari") is None and file_request("Put this on my desktop", "Finder")
    assert file_request("make a new folder", "Notes") is None and file_request("make a new folder", "Finder")


def test_long_nonsense_is_read_fast():
    for text in (
        "move " + "the file in " * 24,
        "make a folder " + "in called " * 28,
        "make a folder called " + "in a " * 55,
        "open " + "folder in " * 28,
    ):
        since = time.perf_counter()
        file_request(text, "Finder")
        assert time.perf_counter() - since < 0.5


# ---------------------------------------------------------------- the session


def talk(monkeypatch, home, run, mode="drive", **kw):
    as_brain_host(monkeypatch, "macos")
    monkeypatch.setattr(files, "HOME", home)
    seen, shown = [], []
    planner(monkeypatch, [['done "the model was asked"']], seen)
    monkeypatch.setattr(files, "show_in_finder", lambda paths, *a: shown.append(paths))

    async def go():
        async with client(mode, platform="macos", **({"drive_consent": True} if mode == "drive" else {}), **kw) as (
            ws,
            s,
        ):
            s.cfg.provider = "openrouter:test/planner"
            await run(ws, s)

    asyncio.run(go())
    return seen, shown


def test_the_session_moves_asks_and_undoes(monkeypatch, home):
    async def run(ws, s):
        await send(ws, "input.text.append", text="Move the lab report file to my desktop")
        data = await until(ws, "task.updated", state="done")
        assert (
            data["summary"].startswith("Moved \u201clab report.pdf\u201d to Desktop")
            and (home / "Desktop/lab report.pdf").exists()
        )
        await send(ws, "input.text.append", text="undo that")
        await until(ws, "task.updated", state="done", title="undo that")
        assert (home / "Downloads/lab report.pdf").exists()
        for yes in (False, True):
            await send(ws, "input.text.append", text="Move all the pdfs from downloads to the math folder")
            asked = await until(ws, "confirm.request")
            assert asked["summary"] == "Move 3 files from Downloads to Math"
            assert (home / "Downloads/lab report.pdf").exists()
            await send(ws, "confirm.reply", confirm_id=asked["confirm_id"], approved=yes)
            while s.turn_busy():
                await asyncio.sleep(0.01)
            assert (home / "Desktop/Homework/Math/lab report.pdf").exists() is yes

    seen, shown = talk(monkeypatch, home, run)
    assert not seen  # no model was needed
    assert shown[0] == [home / "Desktop/lab report.pdf"] and shown[-1] == [home / "Desktop/Homework/Math"]


def test_dry_run_and_guide_change_nothing(monkeypatch, home):
    before = tree(home)

    async def run(ws, s):
        await send(ws, "input.text.append", text="Move the lab report file to my desktop")
        await until(ws, "task.updated", state="done")
        assert s.last_files is None
        s.mode = "guide"
        assert s.file_steps("Move the lab report file to my desktop") is None
        s.mode, s.target_app = "drive", "Safari"
        assert s.file_steps("Move the lab report file to my desktop") is None

    talk(monkeypatch, home, run, mode="dry-run")
    assert tree(home) == before


def test_a_model_cannot_move_files(monkeypatch, home):
    before = tree(home)

    async def run(ws, s):
        monkeypatch.setattr(s, "start_files", lambda *a: pytest.fail("moved files for a model"))
        await s.start("Move the lab report file to my desktop", user=False)  # as Live's model or an MCP client does
        await s.stop()

    talk(monkeypatch, home, run)
    assert tree(home) == before


# --- 19 December, 16:35 and 16:42: several steps about one folder


@pytest.fixture
def shots(home):
    """The owner's Downloads: screenshots in a folder, and a Media folder with another Media further down."""
    for i in (1, 2, 3):
        path = home / f"Downloads/Test video files/Screenshot 2026-12-16 at {i}.04.49\u202fPM.png"
        path.parent.mkdir(exist_ok=True)
        path.write_text(str(i))
    (home / "Downloads/Media/To Run Free/Media").mkdir(parents=True)
    return home


@pytest.mark.parametrize(
    "text",
    [
        "So can you get all of the files inside of the folder test video files, make a new folder with all of them, and then put that folder into media?",
        "Take all the files in the test video files folder, put them in a new folder and move that folder to the media folder",
        "Move all the files in the test video files folder into a new folder and put it in the media folder",
        "Select all the files in the test video files folder and make a new folder with them and then put the new folder in media",
    ],
)
def test_a_new_folder_that_goes_into_another(shots, text):
    before = tree(shots)
    work, acts = do(shots, text, app="Finder", front=shots / "Downloads", selected=[shots / "Downloads/movie.mov"])
    assert len(list((shots / "Downloads/Media/Test video files").iterdir())) == 3
    assert not list((shots / "Downloads/Test video files").iterdir())
    assert (shots / "Downloads/movie.mov").exists()  # what is selected is not "that folder"
    assert acts[-1].words == "Moved 3 files to the new folder \u201cTest video files\u201d in Media"
    assert (
        acts[-1].question
        == "Move 3 files from Test video files to the new folder \u201cTest video files\u201d in Media"
    )
    do(shots, "put them back", last=work.done())
    assert tree(shots) == before


def test_a_new_folder_never_mixes_with_one_that_is_there(shots):
    (shots / "Downloads/Media/Test video files").mkdir()
    do(
        shots,
        "Move all the files in the test video files folder in Downloads into a new folder and put that folder in media",
        app="Finder",
        front=shots / "Downloads",
    )
    assert len(list((shots / "Downloads/Media/Test video files 2").iterdir())) == 3


def test_nothing_moves_when_the_last_folder_is_not_there(shots):
    before = tree(shots)
    with pytest.raises(FilesError, match="no folder called"):
        do(
            shots,
            "Move all the files in the test video files folder into a new folder and put that folder in the Zebra folder",
            app="Finder",
            front=shots / "Downloads",
        )
    assert tree(shots) == before


def test_that_folder_is_the_one_just_made(shots):
    before = tree(shots)
    text = "Make a folder called Physics in Documents and move all the PDFs from Downloads into it and put that folder on my desktop"
    work, _ = do(shots, text, app="Finder", front=shots / "Downloads", selected=[shots / "Downloads/movie.mov"])
    assert (shots / "Desktop/Physics/lab report.pdf").exists() and not (shots / "Documents/Physics").exists()
    assert (shots / "Downloads/movie.mov").exists()
    do(shots, "put them back", last=work.done())  # both steps, the last one first
    assert tree(shots) == before


def test_a_folder_called_media_in_media(shots):
    before = tree(shots)
    text = "Move this file into a folder called media inside of the media folder in downloads and then put that smaller media into a folder called screenshot in the media folder."
    work, _ = do(shots, text, app="Finder", front=shots / "Downloads", selected=[shots / "Downloads/movie.mov"])
    assert (shots / "Downloads/Media/screenshot/media/movie.mov").exists()
    do(shots, "put it back", last=work.done())
    assert tree(shots) == before


def test_a_place_corrected_in_the_same_breath(shots):
    do(
        shots,
        "Can you move the highlighted file to the media page? Media folder?",
        app="Finder",
        front=shots / "Downloads",
        selected=[shots / "Downloads/movie.mov"],
    )
    assert (shots / "Downloads/Media/movie.mov").exists()


@pytest.mark.parametrize(
    "text",
    [
        "Get all the emails from Sarah, make a new folder with them",
        "Select all and copy",
        "find the best laptops and put them in a new note",
        "put that on my calendar",
    ],
)
def test_not_about_files(text):
    assert file_request(text, "Finder") is None


# ------------------------------------------ 20 December: "Rename the selected file to Gmail Background"
@pytest.mark.parametrize(
    "said",
    [
        "Rename the selected file to Gmail Background.",  # "to Gmail" was taken for the mail app
        "rename this to Gmail Background",
        "rename the file to Gmail Background",
        "rename it to Gmail Background",
        "rename the file I selected to Gmail Background",
        "rename the file that's selected to Gmail Background",
        "rename the selected file Gmail Background",
        "change the name of this file to Gmail Background",
        "change the selected file's name to Gmail Background",
        "call this file Gmail Background",
    ],
)
def test_the_selected_file_gets_the_name_that_was_said(home, said):
    old = home / "Downloads" / "green plain.jpg"
    old.write_bytes(b"picture")
    do(home, said, app="Finder", selected=[old])
    new = home / "Downloads" / "Gmail Background.jpg"
    assert new.read_bytes() == b"picture" and not old.exists()


@pytest.mark.parametrize(
    "said, app",
    [
        ("rename the selected file to Final and email it to Sarah", "Finder"),
        ("rename the selected file to Final and upload it to google drive", "Finder"),
        ("rename the selected layer to Gmail Background", "Finder"),
        ("change the name of the meeting to Standup", "Finder"),
        ("call this file back later", "Finder"),
        ("move this to gmail", "Finder"),
        ("rename this to Gmail Background", "Orion"),
        ("change the name of this document to Final", "Microsoft Word"),
    ],
)
def test_what_is_for_another_app_is_no_rename(said, app):
    assert file_request(said, app) is None
