"""29 December: "center this window", "put Safari and Zen side by side" and "show the desktop" went to the small model, which looked for
a button. macOS does them at once (arranging.py reads them, placing.py does them)."""

import json
from pathlib import Path

import pytest

from tantis import arranging, instant, placing

SAID = [json.loads(line) for line in (Path(__file__).parent / "data" / "arrange_wordings_dec29.jsonl").read_text().splitlines()]
APPS = {"safari", "notes", "word", "spotify", "chrome", "textedit", "calendar", "messages", "zen", "terminal"}


def read_as(said):
    got = instant.match(said, platform="macos", app="Safari")
    if got is None or got.kind not in ("place", "press"):
        return ""
    return got.text if got.kind == "place" else "+".join(got.keys)


def test_the_wordings_of_gemma(monkeypatch):
    monkeypatch.setattr(placing, "installed", lambda: {a: f"/Applications/{a}.app" for a in APPS})
    does = ("window center", "window bigger", "window smaller", "window wider", "window left-", "window right-", "window middle-", "hide ", "pair ")
    wrong = [(r["said"], read_as(r["said"])) for r in SAID if (read_as(r["said"]) != r["want"] if r["want"] else read_as(r["said"]).startswith(does))]
    assert len(SAID) > 700 and not wrong


@pytest.mark.parametrize(
    "said, want",
    [
        ("center this window", "window center"), ("put TextEdit in the middle of the screen", "window center textedit"), ("make this window a bit wider", "window wider"), ("make Safari a lot smaller", "window much-smaller safari"),
        ("move this window to the left third", "window left-third"), ("put Notes on the right two thirds", "window right-two-thirds notes"), ("put Safari and Notes side by side", "pair beside safari | notes"),
        ("Notes on the right and Safari on the left", "pair beside safari | notes"), ("hide everything except TextEdit", "hide others textedit"), ("hide the other windows", "hide others"), ("hide Safari", "hide app safari"),
        ("show the desktop", "hide desk"), ("minimize all windows", "hide desk"), ("switch to the other window", "press cmd+`"), ("go back to the last app", "press cmd+tab"), ("next desktop", "press control+right"),
        ("go to the previous desktop", "press control+left"),
    ],
)  # fmt: skip
def test_what_is_asked(said, want):
    assert arranging.asked(said, APPS.__contains__) == want


@pytest.mark.parametrize(
    "said",
    ["center the title", "center this", "make it bigger", "make the video bigger", "hide this window", "hide the comments", "hide the ads", "close everything except Safari", "get rid of this app", "what is on my desktop",
     "show me the files on my desktop", "save it to the desktop", "reopen the last window I closed", "switch to the previous tab", "don't hide Safari", "how do I center a window", "put salt and pepper side by side", "make this window full screen"],
)  # fmt: skip
def test_something_else(said):
    assert arranging.asked(said, APPS.__contains__) is None


def test_in_the_terminal_the_screen_is_its_own():
    assert instant.match("clear the screen", platform="macos", app="Terminal") is None
    assert instant.match("clear the screen", platform="macos", app="Safari").text == "hide desk"


def test_sizes_stay_on_the_screen():
    free = (0, 39, 1800, 1130)
    assert placing._around((100, 100, 600, 400), free, placing.SIZES["center"]) == (600, 404, 600, 400)
    assert placing._around((1300, 100, 500, 400), free, placing.SIZES["bigger"]) == (1175, 50, 625, 500)
    assert placing._around((0, 39, 1800, 1130), free, placing.SIZES["much-bigger"]) == (0, 39, 1800, 1130)
    assert placing._around((10, 50, 330, 250), free, placing.SIZES["much-smaller"])[2:] == (320, 240)


def test_the_key_of_the_other_window_reaches_the_app():
    intent = instant.match("switch to the other window", platform="macos", app="Safari")
    assert instant.lines(intent, 100, 100)[0] == "press cmd+grave" if hasattr(instant, "lines") else intent.keys == ("cmd", "`")
