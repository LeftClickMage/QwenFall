"""23 December, live in Zen: "press the down arrow 25 times" went to the model, one key in 6 s; "google harbor seals in
this tab" searched for "harbor seals in this tab"."""

import pytest

from qwenfall import instant
from qwenfall.wordings import without_ums


def lines(said, app="Zen"):
    found = instant.match(without_ums(said), platform="macos", app=app)
    return found and (instant.plan(found, 1000, 800) if found.kind == "press" else (found.kind, found.text, found.browser))


@pytest.mark.parametrize(
    "said, want",
    [
        ("press the down arrow 25 times", ["press down x25"]),
        ("Um, could you hit the right arrow twice, please?", ["press right x2"]),
        ("press tab three times", ["press tab"] * 3),
        ("press command z three times", ["press cmd+z"] * 3),
        ("press the up arrow key", ["press up"]),
        ("press down", ["press down"]),
        ("press return 100 times", None),
        ("press play twice", None),
        ("press the button 3 times", None),
    ],
)
def test_a_key_some_times(said, want):
    assert lines(said) == want
    assert lines(said, "Notes") == want


def test_a_search_in_this_tab():
    google = "https://www.google.com/search?q="
    assert lines("google harbor seals in this tab") == ("open", google + "harbor+seals", "Zen")
    assert lines("could you google harbor seals in this tab please") == ("open", google + "harbor+seals", "Zen")
    assert lines("google how to close this tab") == ("open", google + "how+to+close+this+tab", "")
