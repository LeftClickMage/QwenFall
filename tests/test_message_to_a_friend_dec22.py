"""22 December 2026, 21:32: "Tell Nora on Messages that ...". The click on her conversation was refused, as the
results had only just come up; the 2B read "Nora" in the search field and took that for the open conversation; the
message was typed into the search field, and "Message sent to Nora" was said. The first result was a group besides."""

import asyncio

import pytest

from tantis.brain import loop
from tantis.brain.answers import is_group, is_their_chat
from test_dec20_evening import Page, button

TASK = "Tell Nora on messages that dinner's ready and the soup is hot."
LINE = 'type "dinner\'s ready and the soup is hot"'
SEARCH = button("", 780, 90, 260, 30, role="AXTextField", placeholder="Search")
FIELD = button("", 1100, 850, 300, 30, role="AXTextField", label="Message", placeholder="iMessage")


def results(*names, y=150):
    out = [dict(role="AXStaticText", value="Conversations", x=800, y=y - 20, w=200, h=16, layer="popover")]
    for i, name in enumerate([*names, *(f"Messages {'in' if is_group(n) else 'with'}: {n}" for n in names)]):
        out.append(dict(role="AXStaticText", value=name, x=800, y=y + 20 * i, w=200, h=16, layer="popover"))
    return out


HERS = results("Mom, Dad, and Nora", "Nora Lind", "Priya and Nora", "Mom and Nora")
PINNED = button("", 780, 100, 60, 60, label="Nora Lind")  # in the list under the results


class Messages(Page):
    _check_chat = loop.Brain._check_chat
    SEARCH_S = 0.0

    def __init__(self, controls, title="Mom, Dad & Nora"):
        super().__init__(TASK, app="Messages", controls=controls)
        self.title, self._held_message, self._chat_looked, self._reply, self._want = title, LINE, False, "", ""
        self._chat_find, self._chat_pick = "typed", ("", -1, 0)
        self.app_title = lambda: self.title

    def _say_want(self, who):
        pass

    async def _until(self, look, seconds):
        return await look()

    def turn(self, ran=True):
        """One turn, as loop.py goes: what is written, then whether it ran and what was clicked."""
        said = asyncio.run(self._find_chat(self.frame))
        if ran:
            self._ran += said.split("\n")
        if "Nora" in said and said.startswith("click "):
            self._chat_clicked = True
        return said


def test_her_own_conversation_is_clicked_not_the_group_above_it():
    page = Messages([PINNED, SEARCH, *HERS])
    assert page.turn() == 'click 625 198 "Nora"' and page._chat_pick[0] == "Nora Lind"


def test_a_refused_click_is_made_again_and_nothing_is_typed():
    page = Messages([SEARCH, FIELD, *HERS])
    first = page.turn(ran=False)
    assert page.turn(ran=False) == first  # the same spot on a newer picture: the app takes it
    assert page.turn(ran=True) == first
    page.title, page.shown = "Nora Lind", [SEARCH, FIELD]
    assert page.turn() == f'click 868 961 "the message field"\n{LINE}'
    page.shown = [SEARCH, dict(FIELD, value="dinner\u2019s ready and the soup is hot")]
    assert page.turn() == 'press return\ndone "Message sent to Nora Lind"'
    assert page.turn() == ""


def test_after_four_refused_clicks_it_says_so():
    page = Messages([SEARCH, FIELD, *HERS])
    said = [page.turn(ran=False) for _ in range(5)]
    assert all(s.startswith("click ") for s in said[:4]) and "I sent nothing" in said[4] and not page._held_message


@pytest.mark.parametrize("title", ["Mom, Dad & Nora", "Priya & Nora", "Some Airline"])
def test_with_another_conversation_open_nothing_is_typed(title):
    page = Messages([SEARCH, FIELD, *HERS], title)
    page.turn()
    assert page.turn() == "" and not page._in_chat and page._held_message == LINE


def test_a_message_in_the_search_field_is_taken_out_and_not_sent():
    page = Messages([SEARCH, FIELD, *HERS], "Nora Lind")
    page.turn(), page.turn()
    page.shown = [dict(SEARCH, value="dinner's ready and the soup is hot"), FIELD]
    again = page.turn().split("\n")
    assert again[1:3] == ["press cmd+a", "press delete"] and again[-1] == LINE and "press return" not in again
    last = page.turn()
    assert "so I sent nothing" in last and "press return" not in last


def test_only_groups_and_it_asks():
    page = Messages([SEARCH, FIELD, *results("Mom, Dad, and Nora", "Mom and Nora")])
    said = page.turn()
    assert said.startswith("say ") and "Mom and Nora" in said and not page._held_message


def test_a_group_that_is_asked_for_is_the_one_without_others():
    page = Messages([SEARCH, *HERS])
    assert asyncio.run(page._top_chat("Mom and Nora"))[2] == "Mom and Nora"


def test_without_the_windows_title_a_model_reads_whose_conversation_it_is(monkeypatch):
    """An app of before this day tells no title. "Mom, Dad & Nora" is not Nora either way."""
    for seen, open_ in (("Mom, Dad & Nora", False), ("Nora Lind", True)):

        async def reads(_provider, _frame, seen=seen):
            return seen

        monkeypatch.setattr(loop, "open_chat", reads)
        page = Messages([SEARCH, FIELD, *HERS])
        page.app_title = None
        page.turn()
        assert page.turn().endswith(LINE) is open_


@pytest.mark.parametrize(
    ("who", "seen", "theirs"),
    [
        ("Nora", "Nora Lind", True), ("Nora", "Mom, Dad & Nora", False), ("Nora", "Priya and Nora", False), ("Taran", "Tarun", True),
        ("Nora Lind", "Nora", False), ("Mom, Dad, and Nora", "Mom, Dad & Nora", True), ("Jordan and Casey", "Jordan & Casey", True),
        ("Sandy", "Sandy Anders", True), ("Nora", "Nora + 2 others", False),
    ],
)  # fmt: skip
def test_whose_conversation_it_is(who, seen, theirs):
    assert is_their_chat(who, seen) is theirs
