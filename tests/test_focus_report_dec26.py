"""26 December, on a real page in Zen: the cursor stood in the box for a comment, and the brain did not know. The client reports
only changes, and its one report after the click came sooner than a report counted."""

import time
from types import SimpleNamespace

import pytest

from qwenfall.server.dispatch import FOCUS_QUIET_S, FOCUS_REPORT_LAG_S, SessionBrain

BOX = {"role": "AXTextArea", "title": "Add a comment...", "after_cmd": "c_000000000002"}
SETTLED = FOCUS_REPORT_LAG_S + FOCUS_QUIET_S


def brain(clicked, reported, report=BOX):
    """The click (command 2) was `clicked` seconds ago, and the client's last report came `reported` after it."""
    now, b = time.monotonic(), SessionBrain.__new__(SessionBrain)
    s = SimpleNamespace(state={"ax_focus": report} if report else {}, focus_moved_t=now - clicked, state_t=now - clicked + reported, focus_moved_serial=2, serial=2)
    b.executor = SimpleNamespace(s=s)
    b._focus, b._client_stale = None, False
    return b


def test_a_report_that_nothing_followed_counts():
    assert brain(SETTLED + 0.1, 0.6).resting_focus() == {"role": "AXTextArea", "title": "Add a comment..."}
    assert brain(SETTLED + 0.1, 0.6)._in_text_field()


@pytest.mark.parametrize("clicked", [0.7, FOCUS_REPORT_LAG_S, SETTLED - 0.2])
def test_not_before_another_could_have_come(clicked):
    assert brain(clicked, 0.6).resting_focus() is None and not brain(clicked, 0.6)._in_text_field()


def test_a_late_report_counts_at_once():
    assert brain(1.3, 1.25).resting_focus()["role"] == brain(1.3, 1.25).client_focus()["role"] == "AXTextArea"


@pytest.mark.parametrize("report", [None, {**BOX, "after_cmd": "c_000000000001"}, {k: v for k, v in BOX.items() if k != "after_cmd"}])
def test_an_older_report_never_counts(report):
    b = brain(60, 0.6, report)
    assert b.resting_focus() is None and b.client_focus() is None and b.focused_name() is None


@pytest.mark.parametrize("clicked", [0.7, SETTLED - 0.2, SETTLED + 0.1, 2.6, 60])
def test_the_safety_gate_never_goes_by_silence(clicked):
    """A page that hangs keeps the client silent, too: the field that had the cursor before would let Return through on
    "Delete selected"."""
    b = brain(clicked, 0.6)
    assert b.client_focus() is None and b._focused() == []


@pytest.mark.parametrize(
    ("report", "name"),
    [
        (BOX, "Add a comment..."),
        ({**BOX, "role": "AXComboBox", "title": "Search"}, "Search"),
        ({**BOX, "title": ""}, ""),
        ({**BOX, "role": "AXWebArea", "title": "Ask a question"}, None),
        (None, None),
    ],
)
def test_the_field_with_the_cursor_is_named(report, name):
    b = brain(SETTLED + 0.1, 0.6, report)
    assert b.focused_name() == name and b._in_text_field() is (name is not None)
