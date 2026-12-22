"""A delete runs once (19 December 2026). "Can you delete the highlighted
file?": the 4B pressed cmd+delete four times, and each press after the first
took the next file in Finder. Nothing here touches the real Trash."""

import asyncio
import sys

import pytest

from qwenfall import files
from qwenfall.brain.loop import deletes_asked
from qwenfall.files import FilesError, file_request
from test_background_recovery import send, until
from test_brain import _live, _screen_moves_after_each_action
from test_click_once import DONE, mac  # noqa: F401
from test_files import do, home, talk  # noqa: F401

on_a_mac = pytest.mark.skipif(sys.platform == "win32", reason="Finder is on the Mac only")
DELETE = "press cmd+delete\n"
ASKED = "Can you delete the highlighted file?"


@pytest.fixture(autouse=True)
def trash(monkeypatch, home):  # noqa: F811
    gone = []

    def trash_one(path):
        (home / ".Trash").mkdir(exist_ok=True)
        path.rename(now := home / ".Trash" / path.name)
        gone.append(path)
        return now

    monkeypatch.setattr(files, "trash_one", trash_one)
    return gone


def run(script, task):
    """As on the owner's Mac: "Ask before sending..." is off."""
    brain, provider, _, _ = _live(script, early_done_threshold=None, verify_done=False, platform="macos")
    brain.gate.confirmations = False
    _screen_moves_after_each_action(brain)
    result = asyncio.run(brain.run(task))
    return (
        result,
        [c["messages"][1].content for c in provider.calls if len(c["messages"]) > 1],
        [c.raw + "\n" for c in brain._ran],
    )


# ------------------------------------------------- when a model writes the keys


@pytest.mark.parametrize(
    "script",
    [
        [DELETE] * 6,
        [DELETE * 4, DELETE * 4],
        [DELETE, "wait 1\n" + DELETE, DELETE],
        ["hold cmd\npress delete\npress delete\nrelease cmd\n", DELETE],
    ],
)
def test_a_model_that_repeats_itself_deletes_once(script):
    result, _, ran = run(script, task=ASKED)
    assert sum("delete" in line for line in ran) == 1
    assert result.status == "unverified" and "deleted once" in result.error and result.turns <= 3


def test_it_is_told_and_goes_on():
    _, told, ran = run(
        [DELETE, DELETE + 'open "Notes"\n', DONE], task="delete the highlighted file and then open Notes"
    )
    assert [r for r in ran if r != DONE] == [DELETE, 'open "Notes"\n']
    assert "delete the next thing" in told[2]


def test_other_steps_in_between_do_not_allow_another():
    _, _, ran = run([DELETE, "click 300 300\n" + DELETE, "press down\n" + DELETE, DONE], task=ASKED)
    assert ran.count(DELETE) == 1


def test_a_menu_item_counts_too():
    item = 'click 300 300 "Move to Trash"\n'
    _, _, ran = run([item, item, item, DELETE, DONE], task=ASKED)
    assert len(ran) == 1 and ran[0].startswith("click 300 300")


def test_as_many_as_were_asked_for():
    for task, n in {
        ASKED: 1, "delete the first three emails": 3, "delete both emails": 2, "delete these 4 files": 1, "delete the 2 selected files": 1, "delete all of them": 1,
    }.items():  # fmt: skip
        assert deletes_asked(task) == n, task
    _, _, ran = run([DELETE + "press down\n" + DELETE + DELETE, DONE], task="delete both emails")
    assert ran.count(DELETE) == 2


def test_taking_out_letters_is_no_delete():
    # Backspace in a text field, or where the app does not say: as before.
    _, _, ran = run(["press delete\npress delete\npress delete\n", DONE], task="fix the typo at the end")
    assert ran.count("press delete\n") == 3


# ------------------------------------------------- read here, without a model


@on_a_mac
@pytest.mark.parametrize(
    "text",
    """Can you delete the highlighted file?|Can you delete the highlighter folder?|delete this|Delete it|trash the selected files|move this to the trash|throw this away
    |delete the file|put these files in the trash|I have Finder open. Delete the highlighted file|remove the selected folder please""".split(
        "|"
    ),
)
def test_what_is_highlighted_goes_to_the_trash_once(home, trash, text):  # noqa: F811
    one = home / "Downloads/movie.mov"
    _, acts = do(home, text.strip(), "Finder", selected=[one])
    assert trash == [one] and len(acts) == 1 and not acts[0].always_ask
    assert acts[0].words == "Moved \u201cmovie.mov\u201d to the Trash"


@on_a_mac
def test_only_with_finder_in_front():
    for text in (ASKED, "delete this", "delete the essay pdf", "throw this away"):
        assert file_request(text, "Mail") is None and file_request(text, "Finder")


@on_a_mac
def test_a_named_file_and_what_is_asked_first(home, trash):  # noqa: F811
    look = home / "Downloads"
    _, acts = do(home, "delete the lab report pdf", "Finder", look)
    assert trash == [look / "lab report.pdf"] and not acts[0].always_ask
    _, acts = do(home, "delete the invoice", "Finder", look)  # "invoice march.pdf": not just that name
    assert acts[0].always_ask
    _, acts = do(home, "delete all the pdfs in Documents", "Finder", look)
    assert acts[0].always_ask and acts[0].question == "Move 2 files from Documents to the Trash"


@on_a_mac
def test_never_the_folders_of_macos_or_outside_home(home, trash, tmp_path_factory):  # noqa: F811
    outside = tmp_path_factory.mktemp("other") / "x.txt"
    outside.write_text("x")
    for path in (home / "Downloads", home / "Library/secret.pdf", home / "Downloads/.hidden.pdf", outside):
        with pytest.raises(FilesError):
            do(home, "delete this", "Finder", selected=[home / "Downloads/movie.mov", path])
    with pytest.raises(FilesError):
        do(home, "delete this", "Finder", selected=[])
    assert not trash


@on_a_mac
def test_the_session_deletes_once_without_a_model_and_puts_it_back(monkeypatch, home, trash):  # noqa: F811
    one, other = home / "Downloads/movie.mov", home / "Downloads/taken.pdf"
    monkeypatch.setattr(files, "ask_finder", lambda script: [p for p in (one, other) if p.exists()][:1])

    async def go(ws, s):
        s.confirmations = False
        s.state["frontmost_app"] = "Finder"
        await send(ws, "input.text.append", text=ASKED)
        data = await until(ws, "task.updated", state="done")
        assert "Moved \u201cmovie.mov\u201d to the Trash" in data["summary"] and "put it back" in data["summary"]
        await asyncio.sleep(0.3)
        assert trash == [one] and other.exists()
        s.state["frontmost_app"] = "Finder"
        await send(ws, "input.text.append", text="Put it back")
        data = await until(ws, "task.updated", state="done")
        assert data["summary"] == "Put \u201cmovie.mov\u201d back" and one.read_text() == "Downloads/movie.mov"

    seen, _ = talk(monkeypatch, home, go)
    assert not seen


@on_a_mac
def test_several_named_ones_ask_also_with_asking_off(monkeypatch, home, trash):  # noqa: F811
    async def go(ws, s):
        s.confirmations = False
        s.state["frontmost_app"] = "Finder"
        await send(ws, "input.text.append", text="Delete all the PDFs in Documents")
        ask = await until(ws, "confirm.request")
        assert "to the Trash" in ask["summary"]
        await send(ws, "confirm.reply", confirm_id=ask["confirm_id"], approved=False)
        await until(ws, "task.updated")

    talk(monkeypatch, home, go)
    assert not trash
