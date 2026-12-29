"""The planner loop.

Per turn: take the newest frame, build context, stream the model, parse each
complete line and push it onto a dispatch queue while the model keeps
writing. A single dispatcher task runs safety -> executor in order. After the
stream ends, wait for the screen to react, then start the next turn with the
newest frame, held modifiers and confirmed commands.
"""

from __future__ import annotations

import asyncio
import re
import sys
import time
from dataclasses import dataclass, field, replace
from typing import Awaitable, Callable, Protocol, TextIO
from urllib.parse import urlsplit

from .. import details, draw, search_engine
from ..act.events import HeldState, OSEvent
from ..act.executor import ExecResult
from ..act.mapping import Mapping
from ..capture.ring import shows_after
from ..clock import ActionTiming, SessionClock
from ..commands import (
    ELEMENT_VERBS,
    GUIDE_VERBS,
    MAX_LABEL_CHARS,
    MAX_STROKE_POINTS,
    MAX_STROKES_PER_TURN,
    MUTATING,
    NORM1000,
    Command,
    LineParser,
    Rejected,
    coordinate_space,
    element_describe,
    element_name,
    format_command,
    parse_line,
    plain_answer,
    points_as_json,
    quote,
    words_as_answer,
)
from ..decide import base as dq
from ..decide.base import Decider
from ..instant import is_browser, player_shows
from ..open_links import instant_link
from ..platforms import resolve_platform
from ..providers.base import Message, Provider
from ..redact import error_text
from ..safety.gate import AX_FOCUS_FAILED, FOCUS_KEYS, MODIFIER_KEYS, SafetyGate, Verdict, leaves_field_at
from ..safety.killswitch import KillSwitch
from ..skips import skip_at_the_end, skip_request
from ..tasks import TaskStore
from ..telemetry import Telemetry
from ..types import Frame
from ..websites import (
    engine_of,
    google_search,
    picture_search,
    names_site,
    plays_one,
    results_address,
    same_words,
    search_words,
    searched_from,
    searched_in,
    site_search,
    start_page,
)
from . import cards, page_asks
from .aim import _usable, aim, aim_by_task, aim_in_row, covers, names_it
from .answers import FOLLOWS_UP, asks_to_act, chat_with, echoes, from_knowledge, is_chat, is_question, is_their_chat, same_name, wants_answer
from .clean import clean, short_answer, tidy, without_commands
from .effect import changed, name_of, only_selects, selected_at
from .eyes import find
from .forbidden import LEFT_TO_YOU, dictated, forbidden, password_box, return_sends
from .forms import read_fields
from .look import (
    LOAD_WAIT_S,
    answer_from_page,
    blank_page,
    find_on_page,
    open_chat,
    reply_from_page,
    text_to_copy,
    last_message,
    what_they_want,
    youtube_video,
)
from ..about_page import page_about
from .pages import ends_it, is_channel_videos, on_a_video, on_youtube, page_line, sends_unasked, unasked
from .cards import stems
from .lookup_asks import finds, only_finds
from .prompt import (
    acts_on_it,
    asks_us,
    brief_prompt,
    build_context,
    carries,
    copies,
    looks_up,
    may_need_facts,
    only_copies,
    page_is_here,
    scrolls_to_find,
    system_prompt,
    words_on_page,
)
from .sheet import _spot
from .steps import ROBOT_CHECK, ROBOT_WORDS, Steps, deletes_comment, search_name
from .stream_guard import LOOP_TAIL, SameLines, StreamGuard, looping
from .unwatched import still_empty, told_apart, was_played, without_the_wish
from .videos import (
    Age,
    Hunt,
    asks_for_a_video,
    best_title,
    channel_search,
    channel_videos_about,
    days_old,
    first_handle,
    guessed_handle,
    hunt_for,
    in_title,
    is_creator,
    is_place,
    like_the_name,
    name_and_topic,
    only_plays,
    open_title,
    page_kind,
    pick_for,
    read_hunt,
    same_title,
    topic_search,
    about_a_name,
    whose_video,
    made_by,
    videos_on,
    videos_page,
    opens_one_video,
    wants_some_video,
    words_to_search,
)
from .views import views_for, with_ages, with_views
from .writing import type_lines, write_text, writing_request
from .zoom import look_closer

DEICTIC = re.compile(r"\b(this|that|these|those|here|there|it)\b", re.I)
# How long a run or batch that ends on an error, a cancel or a closed
# connection waits for the move back and release that let go of the mouse.
LET_GO_TIMEOUT_S = 3.0
# The CLI input monitor's interrupt for a key the user pressed. While a
# terminal confirmation is open it is the user's answer, not a takeover.
# The Return (or keypad Enter) that closed the prompt can reach the monitor's
# callback a little late: for ANSWER_GRACE_S after the prompt closes only
# those keys are still the answer; any other key is a takeover.
ANSWER_KEY = "user key_down"
ANSWER_GRACE_S = 0.1
RETURN_KEYCODES = frozenset({0x0D}) if sys.platform == "win32" else frozenset({36, 76})
# The sink saw a stop after its last await before posting the line: the
# line was never sent (server/dispatch.py WireSink.execute).
STOPPED_BEFORE_SEND = "stopped_before_send"

# Roles that keep keyboard focus once clicked or pressed (Return there
# submits the field's form or does nothing; it presses no button).
# "field" and "combobox": the roles the Rust clients (Windows, Linux) report.
TEXT_ROLES = {"AXTextField", "AXTextArea", "AXSearchField", "AXComboBox", "field", "combobox"}


def moves_focus(cmd: Command) -> bool:
    """A line after which keyboard focus may be somewhere else: the client's
    last focus report no longer counts until a newer one arrives."""
    v, a = cmd.verb, cmd.args
    if v in ("el_focus", "el_type", "el_press", "click", "double", "drag", "open", "quit", "type"):
        return True
    if v in ("hold", "release"):
        # Any key but a lone modifier: arrows, Escape, letters with a held
        # Cmd (a shortcut may open a window) all may move focus.
        return a.get("key") == "all" or a.get("key") not in MODIFIER_KEYS
    # Every press but plain modifiers: arrows move through a list or a
    # dialog's buttons, Escape closes a sheet, Cmd+N opens a window.
    return v == "press" and not set(a["keys"]) <= MODIFIER_KEYS


def shows_nothing(cmd: Command) -> bool:
    """A line after which no new picture is to be expected: a modifier that is only held, and copying. Waiting for the
    screen to react to one of these ran into the whole timeout (1.5 s) every time."""
    if cmd.verb == "copy":
        return True
    if cmd.verb == "hold":
        return cmd.args.get("key") in MODIFIER_KEYS
    return cmd.verb == "press" and set(cmd.args["keys"]) in ({"cmd", "c"}, {"control", "c"})


@dataclass
class BrainConfig:
    max_turns: int = 6
    max_seconds: float = 120.0
    max_tokens: int = 600
    frames_per_turn: int = 1
    app_response_timeout_s: float = 1.5
    dry_run: bool = True
    verify_done: bool = True
    done_threshold: float = 0.5  # step_done below this: keep going, or report unverified
    # After a turn that acted but did not say done, ask step_done about the
    # whole task while the next planner turn starts; at or above this the task
    # ends verified and that turn's commands never run. None disables it.
    early_done_threshold: float | None = 0.8
    replan_check: bool | None = None  # default: on in live mode only
    replan_min_area: float = 0.02  # changes smaller than this share of the frame never trigger needs_replan
    show_events: bool = True
    # How the planner writes X Y: "auto" (the provider's convention), "pixels"
    # or "norm1000" (a 0-1000 grid, converted to the frame's pixels).
    coordinate_space: str = "auto"
    # The user's spoken language (ISO 639-1, "" = not set): a hint in the
    # planner prompt. Command words stay English whatever it is.
    language: str = ""
    # Guide mode: the teaching prompt, and every line outside GUIDE_VERBS is
    # refused here before the safety gate or the client sees it. A turn that
    # does not ask to inspect ends the run: the user acts next.
    guide: bool = False
    # The client's OS from session.create: macos, windows or linux. The
    # planner prompt names ctrl shortcuts instead of cmd off macOS.
    platform: str | None = None  # None: the brain's own OS (platforms.py)
    # The client draws every shape, the answer card and ink (capability
    # `draw`). Off: only point and the four v1 ink lines go out; other draw
    # lines are refused here with feedback.
    draw: bool = True
    # The model sees its own drawings in the screenshots (the client lets
    # the drawing layer into capture). The prompt says which marks are its own.
    draw_visible: bool = False
    # The Tantis app client runs the lines: it can `open "Name"` (prompt.py).
    app_client: bool = False
    # Background mode: input goes to one app's pid, so global shortcuts
    # (Spotlight, Start, the app switcher) never reach the system. They are
    # refused here with feedback, and the rest of that turn is skipped: its
    # typing would land in the target app instead.
    background: bool = False
    # How long to wait for the screen between steps (the app's Speed setting).
    # careful: after every line, until the screen has reacted and gone quiet.
    # fast: gives up sooner on a screen that does not react.
    pace: str = "normal"


PACES = ("careful", "normal", "fast")
# Times `app_response_timeout_s`: the longest wait for a first reaction.
PACE_TIMEOUT = {"careful": 1.0, "normal": 1.0, "fast": 0.5}
QUIET_S = 0.2  # careful: no visible change for this long means settled
QUIET_MAX_S = 0.8  # ... but a video or a spinner never holds a step longer

# Lines that put text into the app, and the keys that move on to another field
# or row first: the same text after one of those is a new entry, not a repeat.
TEXT_VERBS = {"type", "el_type"}
FIELD_CHARS = 60  # one line this short may belong in several fields (an email address)
NEXT_FIELD_KEYS = {"tab", "up", "down", "left", "right"}
# The user asked for the same text more than once, and how often.
_COUNTS = {w: n for n, w in enumerate("two three four five six seven eight nine ten".split(), 2)}
ASKS_REPEATS = re.compile(
    r"\b(\d+|" + "|".join(_COUNTS) + r"|several|multiple|many|few|more)\s+(?:more\s+)?(?:times|copies)\b"
    r"|\b(twice|thrice|repeat\w*|over and over)\b",
    re.I,
)
SOME_COPIES = 10  # "several times": no number to count to
# Tasks where the same button is pressed again and again (Next, +, Delete). With
# one of these words a repeated click always runs; with a number, or a word for
# adjusting something, it runs within one reply ("set it to 3": + + +).
CLICKS = {"click", "double"}
# Lines that land on a place or a listed control of the screen the model saw.
REPLY_VERBS = {"note", "say", "answer", "done", "wait"}
BLIND_VERBS = {"move", "click", "double", "drag", "scroll"} | ELEMENT_VERBS
# Apps that are searched themselves: "find me some jazz" is for Spotify when that is in front.
_HAS_ITS_OWN = {"Spotify", "Music", "TV", "Podcasts", "App Store", "Maps", "Books", "Photos", "Finder", "Figma", "Canva", "Notion", "Obsidian", "Steam"}
AIM_TIMEOUT_S = 1.0  # how long a click waits for the list of controls
EFFECT_S = 0.8  # how long a click may take to show on screen, after the first change
SELECTED_S = 0.7  # how long to wait for the app to say what is selected
NOTE_CHARS = 700  # a note is one sentence: longer, and the model works the answer out where nobody sees it
LONG_REPLY = 1500  # characters without one command in them
FRONT_WAIT_S = 6.0  # an app that has to start first takes a few seconds
FRONT_SETTLE_S = 0.3
CLICK_LOOPS = 3  # skipped copies in one reply before the rest of it is dropped
SAME_SPOT = 8  # px: the model's aim for one button varies a little
ASKS_MORE_CLICKS = re.compile(
    r"\b(?:until|till|times|all|every|each|next|through|keep|both|another|more|rest|twice|thrice|repeat\w*"
    r"|several|multiple|over and over|set ?up|wizard|install\w*|onboarding)\b",
    re.I,
)
# Pressed once and it worked, these are done: a second press undoes a switch,
# or archives, sends or buys the next thing as well.
ONCE_ROLES = {"AXSwitch", "AXCheckBox", "AXRadioButton"}
# A question about how something is done. "Can I", "could you" and "how about" may be requests.
_HOW_DO_I = re.compile(
    r"^\W*(?:(?:so|ok|okay|um+|uh+|hey|and|please|wait|well|like|tell me|show me|can you tell me|do you know|i want to know)[\s,]+)*(?:(?:where|what|which(?:\s+\w+)?|how)\s+(?:exactly\s+)?(?:do|should|would|can|must|could|am)\s+i\b|how\s+to\b|what(?:'s| is) the (?:shortcut|key|way|button)\b)"
    r"(?!.*\b(?:do it|for me|and (?:then )?(?:click|press|open|do))\b)", re.I | re.S,
)  # fmt: skip
_ONCE_NAMES = re.compile(
    r"\W*(?:archive|delete|remove|trash|send|submit|post|publish|buy|order|pay|check ?out|place order|book|like|subscribe"
    r"|follow|download|add .{0,40}?(?:cart|basket|bag))\b",
    re.I,
)
_ASKS_BACK = re.compile(r"\b(?:again|back|restart|toggle|off and on|on and off|and then (?:on|off))\b", re.I)
_ASKS_SOME = re.compile(
    r"\band\b|[,&]|\b(?:two|three|four|five|\d+|them|those|these|some|any|mails|emails|messages|files|notes|photos"
    r"|pictures|items|posts|videos|songs|tabs|events|reminders|downloads|documents)\b",
    re.I,
)
ASKS_STEPS = re.compile(
    # A number that says how far or how often, not the one in "Calc 3".
    r"^\d|[+-]\s*\d|\b(?:to|by|at|of|it|page|set)\s+\d"
    r"|\d+\s*(?:%|(?:more|times|x|steps?|clicks?|percent|levels?|degrees?|points?)\b)"
    r"|\b(?:" + "|".join(_COUNTS) + r"|up|down|increase|decrease|raise|lower|higher|louder|quieter|bigger|smaller"
    r"|larger|less|fewer|forward|back|add|bit)\b",
    re.I,
)


def copies_asked(task: str) -> int:
    """How many copies of a text the user asked for; 1 unless they said so."""
    m = ASKS_REPEATS.search(task)
    if m is None:
        return 1
    word = (m[1] or m[2]).lower()
    if word.isdecimal():
        return max(1, int(word))
    return {"twice": 2, "thrice": 3, **_COUNTS}.get(word, SOME_COPIES)


# Shortcuts that make a new note, document, window or tab. Small models press
# them again every turn; the user asked for more than one only with words like these.
_ITEMS = r"(?:note|tab|window|document|doc|file|page|sheet|spreadsheet|presentation|email|message|event)"
ASKS_MORE_ITEMS = re.compile(
    r"\b(?:\d+|" + "|".join(_COUNTS) + r"|several|multiple|many|few|some|more|couple of|new|blank|separate|different)"
    r"\s+(?:(?!in\b|on\b|the\b|with\b|" + _ITEMS + r"\b)\w+\s+){0,2}" + _ITEMS + r"s\b"
    r"|\b(?:another|each|every|both)\b|\bsecond\s+" + _ITEMS + r"\b",
    re.I,
)


def creates(cmd: Command, platform: str | None = None) -> bool:
    """True for cmd+n or cmd+t, with or without shift (ctrl off macOS)."""
    if cmd.verb != "press":
        return False
    keys = set(cmd.args["keys"]) - {"shift"}
    return keys in ({"cmd" if resolve_platform(platform) == "macos" else "control", k} for k in "nt")


_TO_THE_TRASH = re.compile(
    r"\W*(?:move .{0,40}?to (?:the )?|put .{0,40}?in (?:the )?)?(?:trash|bin|recycle bin)\W*", re.I
)
_DELETES_N = re.compile(r"\b(both|\d{1,2}|" + "|".join(_COUNTS) + r")\b", re.I)


def deletes(cmd: Command, held: set[str] = frozenset(), in_text: bool | None = None) -> bool:
    """True for a key or menu item that deletes what is selected: a file in
    Finder, a message in Mail. `in_text`: the cursor is in a text field, where
    it only takes out words; None when the app does not say."""
    if cmd.verb in CLICKS:
        return _TO_THE_TRASH.fullmatch(cmd.args.get("name") or "") is not None
    if cmd.verb not in ("press", "hold") or in_text:
        return False
    keys = set(cmd.args["keys"]) if cmd.verb == "press" else {cmd.args.get("key")}
    if not keys & {"delete", "forwarddelete"}:
        return False
    return in_text is False or bool((keys | held) & {"cmd", "control"})


def deletes_asked(task: str) -> int:
    """How many deletes one request allows: "delete these" is one, however many
    are selected; "delete the first three emails" may take three."""
    m = _DELETES_N.search(task)
    if m is None or re.search(r"\b(?:select\w*|highlight\w*|this|these|those)\b", task, re.I):
        return 1
    word = m[1].lower()
    return 2 if word == "both" else max(1, int(word)) if word.isdecimal() else _COUNTS[word]


def link_key(cmd: Command) -> str | None:
    """The web or mail address an `open` line names, the same for
    youtube.com and https://www.youtube.com/; None for an app or folder."""
    link = instant_link(cmd.args["text"].strip()) if cmd.verb == "open" else None
    return re.sub(r"^https?://(?:www\.)?", "", link, flags=re.I).rstrip("/") if link else None


# A small model's scroll: how near the edge of the picture is off the page (menu
# bar, tabs, Dock), and the least it moves, both as parts of the picture's size.
SCROLL_EDGE = 0.1
FIRST_VIDEO = 'the thumbnail of the first video that is not an ad (an ad says "Sponsored" or "Ad") and not a Short'
# An ordinary video's title link: its title, then its length, as YouTube names it (looked at on 20 December).
WATCH_LINK = re.compile(
    r"^(?P<title>(?!\d+\s+(?:hours?|minutes?|seconds?)\b).{3,200}?)\s+(?:\d+\s+(?:hours?|minutes?|seconds?)(?:,|\s+and)?\s*)+$",
    re.I,
)
AD_WORDS = re.compile(r"\b(?:sponsored|ad|ads|advertisement|promoted|visit site|shop now|learn more)\b", re.I)
FIRST_VIDEO_AGAIN = 'the thumbnail of the first video below any ad, one that does not say "Sponsored" or "Ad"'
SCROLL_LEAST = 0.8
NEARLY_PX = 280  # a video in the last row comes up whole, and stays on the screen
FAR_SCREENS = 5  # of a channel's videos, before it is asked for the oldest first
TOPIC_SCREENS = 6  # of a channel's videos, before the channel is searched for the topic
SEARCH_SCREENS = 3  # of what that search gives, to find the newest
HOVER_S = 0.35  # how long a card may take to show what it holds under the pointer
# What is not in a window of the app in front, and is asked for by where it is or what it is.
_ELSEWHERE = re.compile(
    r"\b(?:left|right|other|both|behind|next to|beside|corner|desktop|dock|menu ?bar|status bar|top bar|notifications?|banner|pop-?ups?|dialog|alert|"
    r"prompt|permission|floating|small|picture[- ]in[- ]picture|pip|overlay|windows?|side|here|coordinates?|control cent(?:er|re)|widgets?)\b",
    re.I,
)
REST_S = 1.5  # at most, for a page to stand still after a scroll
SEEK_SCROLL = 800  # of 1000: "scroll more each time"; what was at the bottom is at the top then
SEEK_SCREENS = 20  # looked through for one thing; these scrolls do not use up the turns

AD_WAIT_S = 20.0  # for an ad before the video to end, or to be skipped by the user
_PLACEHOLDER = re.compile(r"\W*(?:(?:a |the |your |short |one-line )*summary|<[^<>]*>|\.{3}|…)\W*", re.I)


def is_return(cmd: Command) -> bool:
    return cmd.verb == "press" and cmd.args.get("keys") in (["return"], ["enter"])


async def _written(line: str):
    """A reply that the brain writes itself, in place of the model's."""
    yield line


def without_placeholder(cmd: Command) -> Command:
    """`done "summary"`, copied word for word from the prompt, as "Done": the
    user saw "summary" at the end of a task (19 December)."""
    if cmd.verb != "done" or not _PLACEHOLDER.fullmatch(cmd.args["text"]):
        return cmd
    # `raw` too: the app's History shows the line.
    return replace(cmd, args={**cmd.args, "text": "Done"}, raw='done "Done"', source=cmd.as_written)


BROWSERS = {
    "zen": "Zen",
    "helium": "Helium",
    "zen browser": "Zen",
    "orion": "Orion",
    "orion browser": "Orion",
    "orion rc": "Orion RC",
    "arc": "Arc",
    "chrome": "Google Chrome",
    "google chrome": "Google Chrome",
    "firefox": "Firefox",
    "safari": "Safari",
    "brave": "Brave Browser",
    "edge": "Microsoft Edge",
    "microsoft edge": "Microsoft Edge",
    "opera": "Opera",
    "vivaldi": "Vivaldi",
    "dia": "Dia",
}
_IN_BROWSER = re.compile(
    r"\b(?:on|in|using|with|via|through|use|open|opens|pull up|launch)\s+(?:the\s+)?("
    + "|".join(sorted(BROWSERS, key=len, reverse=True))
    + r")\b",
    re.I,
)


def browser_named(task: str) -> str:
    """The browser the user asked for: "open youtube.com on Zen" -> "Zen"."""
    m = _IN_BROWSER.search(task)
    return BROWSERS[m[1].lower()] if m else ""


def several_items(task: str) -> bool:
    return bool(ASKS_MORE_ITEMS.search(task) or ASKS_REPEATS.search(task))


def one_item(task: str) -> bool:
    """The user names a single new item: "a new note with my list", but not
    "a note with milk and one with eggs"."""
    named = re.findall(r"\b" + _ITEMS + r"\b(?! app)", task, re.I)
    return len(named) <= 1 and not several_items(task) and not re.search(r"\b(?:and|then) (?:an?|one)\b", task, re.I)


def copies_in(text: str) -> int:
    """Copies one line of typing already holds: "hi\\nhi\\nhi" and "hi hi hi" are 3."""
    for parts in ([p.strip() for p in text.splitlines() if p.strip()], text.split()):
        if len(parts) > 1 and len(set(parts)) == 1:
            return len(parts)
    return 1


@dataclass
class Typed:
    """A text that went in: its turn, its place among the lines that ran, and
    the screen changes counted before it."""

    cmd: Command
    turn: int
    place: int
    changes: int

    @property
    def text(self) -> str:
        return self.cmd.args.get("text", "")


@dataclass
class Clicked:
    """A click that ran, as the model wrote it, and where it went (`_aim`)."""

    cmd: Command
    turn: int
    place: int
    landed: Command
    t: float = 0.0  # when it was sent, on the session's clock and the client's
    client_t: float | None = None
    before: list[Frame] = field(default_factory=list)
    after: list[Frame] | None = None  # kept when the next line runs
    selected: str = ""  # the app said so afterwards: the name of what it selected
    on: dict = field(default_factory=dict)  # the control it landed on, as far as known

    def once(self, task: str) -> bool:
        """A control the task needs pressed one time (ONCE_ROLES, _ONCE_NAMES)."""
        if self.on.get("role") in ONCE_ROLES:
            return not _ASKS_BACK.search(task)
        names = [self.cmd.args.get("name"), self.on.get("title"), self.on.get("label")]
        return any(isinstance(n, str) and _ONCE_NAMES.match(n) for n in names) and not _ASKS_SOME.search(task)

    def same(self, cmd: Command) -> bool:
        return same_click(self.cmd, cmd) or same_click(self.landed, cmd)


# The name a model gives a field that holds one search or address, not its button or icon.
SEARCH_FIELD = re.compile(r"\b(?:search|address|url)\s+(?:field|bar|box|input|text ?field)$", re.I)


NEAR_SPOT = 25  # px: clicks this close are tries at one thing
MAX_SEARCHES = 2  # pages a look-up opens before it has to answer
NEAR_TRIES = 3  # after this many, more there do not run


def near_click(a: Command | None, b: Command) -> bool:
    """A click around the same place, for counting tries."""
    return (
        a is not None
        and a.verb in CLICKS
        and "x" in a.args
        and abs(a.args["x"] - b.args["x"]) <= NEAR_SPOT
        and abs(a.args["y"] - b.args["y"]) <= NEAR_SPOT
    )


def same_click(a: Command, b: Command) -> bool:
    """The same kind of click on the same spot, give or take a few pixels."""
    x, y = a.args, b.args
    place = ("x", "y", "name")
    return (
        a.verb == b.verb
        and {k: v for k, v in x.items() if k not in place} == {k: v for k, v in y.items() if k not in place}
        and abs(x["x"] - y["x"]) <= SAME_SPOT
        and abs(x["y"] - y["y"]) <= SAME_SPOT
    )


def _long(text: str) -> bool:
    return len(text) > FIELD_CHARS or "\n" in text.strip()


# Shortcuts the system handles, not the app in front, per platform. Key names
# are the parsed ones: win and super are `cmd`, alt is `option`, ctrl is
# `control`. control+space is left out on purpose: in an editor it is the
# app's own completion shortcut.
GLOBAL_COMBOS = {
    "macos": [{"cmd", "space"}, {"cmd", "option", "space"}, {"cmd", "tab"}, {"cmd", "shift", "tab"}],
    "windows": [
        {"cmd"},
        {"cmd", "s"},
        {"cmd", "r"},
        {"cmd", "tab"},
        {"control", "escape"},
        {"option", "tab"},
        {"option", "shift", "tab"},
    ],
    "linux": [
        {"cmd"},
        {"cmd", "space"},
        {"cmd", "tab"},
        {"option", "tab"},
        {"option", "shift", "tab"},
        {"option", "f2"},
    ],
}


def global_shortcut(cmd: Command, platform: str | None = None) -> bool:
    """True for a `press` of a system-wide shortcut on this platform, such as
    cmd+space on macOS or win or alt+tab on Windows."""
    if cmd.verb != "press":
        return False
    keys = {k.removeprefix("right") if k.startswith("right") and k != "right" else k for k in cmd.args["keys"]}
    return keys in GLOBAL_COMBOS[resolve_platform(platform)]


def same_app(opened: str, front: str) -> bool:
    """Is `front` (the frontmost app's name) what `open "opened"` asked for?
    Loose: "Chrome" matches "Google Chrome"; a folder opens in Finder."""
    a = opened.strip().lower().removesuffix(".app").strip()
    b = front.strip().lower().removesuffix(".app").strip()
    return bool(a and b) and (a in b or b in a or b == "finder")


@dataclass
class RunResult:
    status: str  # done | asked | unverified | max_turns | timeout | stopped | stuck | error
    summary: str = ""
    turns: int = 0
    commands: int = 0
    timings: list[ActionTiming] = field(default_factory=list)
    error: str | None = None
    verified_p: float | None = None  # step_done probability when the model said done
    # status "error": the provider's name ("openai:gpt-6-luna") when the model
    # call itself failed (bad key, rate limit, network, a reply that could not
    # be read); "" for any other failure.
    failed_model: str = ""


class Printer:
    def __init__(self, clock: SessionClock, out: TextIO | None = None):
        self.clock = clock
        self.out = out or sys.stdout

    def __call__(self, msg: str) -> None:
        self.out.write(f"[{self.clock.now():7.3f}] {msg}\n")
        self.out.flush()

    def raw(self, msg: str) -> None:
        self.out.write(msg + "\n")
        self.out.flush()


def _mono_to_session(clock: SessionClock, mono: float | None) -> float | None:
    return None if mono is None else clock.from_mono(mono)


class FrameSource(Protocol):
    def latest(self, n: int = 1) -> list[Frame]: ...
    def newest(self) -> Frame | None: ...
    async def wait_first(self, timeout: float = 5) -> Frame | None: ...
    async def wait_change_after(self, t: float, timeout: float, client_t: float | None = None) -> Frame | None: ...


class CommandSink(Protocol):
    held: HeldState
    killswitch: KillSwitch

    async def execute(self, cmd: Command, frame: Frame | None) -> ExecResult: ...
    def release_all(self) -> list[OSEvent]: ...


class Brain(Steps):
    # A mutating line, or a line a `point` returns, that is denied, declined
    # or fails stops the run (public #296): the lines after it were planned
    # on it having run, and a failed `open` would leave queued typing aimed
    # at the previous app. The server's brain stops or recovers on each line
    # in its own _dispatch.
    stops_on_refused_line = True

    def __init__(
        self,
        *,
        provider: Provider,
        decider: Decider | None,
        ring: FrameSource,
        executor: CommandSink,
        gate: SafetyGate,
        clock: SessionClock,
        telemetry: Telemetry | None = None,
        tasks: TaskStore | None = None,
        killswitch: KillSwitch | None = None,
        config: BrainConfig | None = None,
        printer: Printer | Callable[[str], None] | None = None,
        cursor: Callable[[], tuple[float, float]] | None = None,
        ax_chain: Callable[[float, float], list] | None = None,
        user_idle: Callable[[], float] | None = None,
        pointer=None,
        elements=None,
        app_notes=None,
        controls: Callable[[Frame], Awaitable[list[dict] | None]] | None = None,
        eyes: Provider | None = None,
    ):
        self.provider = provider
        # A small model that finds the controls the planner names (brain/eyes.py).
        self.eyes = eyes
        # The user's per-app notes (app_notes.AppNotes); None = none sent.
        self.app_notes = app_notes
        # Pointer lane for `point "..."` lines; None = not available here.
        self.pointer = pointer
        # Accessibility element tables from the client (elements.ElementStore);
        # None = no tables here, coordinates only.
        self.elements = elements
        self.table = None  # the table shown to the model this turn
        # Reads the front app's controls just before a click (brain/aim.py),
        # in frame pixels; None = not available here.
        self.controls = controls
        # Where the pointer and keyboard focus will be once the lines assessed
        # so far have run (safety gate targets, `_plan`), and where the
        # held mouse button went down.
        self._pointer_at: tuple[int, int] | None = None
        self._focus: dict | None = None  # planned keyboard focus, None = unknown
        self._client_stale = False  # a line planned this turn moves focus: the client's report is old
        self._planned_held: set[str] = set()  # keys held once the planned lines have run
        self._hold_points: dict[int, tuple[int, int] | None] = {}  # id(hold mouse line) -> where it presses
        self._held_at: tuple[int, int] | None = None  # where the held mouse button went down
        self._focus_moved_t = 0.0  # monotonic time the last focus-moving line ran
        self._releasing = False  # letting go of a held mouse button as a run ends: the stop checks let it through
        self._moving_back = False  # the let-go move back is out and has not finished
        self.decider = decider
        self.ring = ring
        self.space = coordinate_space(provider, (config or BrainConfig()).coordinate_space)
        self.executor = executor
        self.gate = gate
        self.clock = clock
        self.telemetry = telemetry
        self.tasks = tasks or TaskStore()
        self.note_task_id: int | None = None  # the CLI shares its database with other processes
        self.killswitch = killswitch or executor.killswitch
        self.cfg = config or BrainConfig()
        self.print = printer or Printer(clock)
        self.cursor = cursor
        self.ax_chain = ax_chain
        self.user_idle = user_idle
        self.confirmed: list[str] = []
        self.feedback: list[str] = []
        self.planner = provider  # stays, when a solver takes over (solve_with)
        self.transcript: list[str] = []
        self.hints: list[str] = []
        # Hints that go to the model but stay out of run logs (the user's memory).
        self.private_hints: list[str] = []
        self.revising = False  # this task changes Tantis's last answer: it answers and never acts
        self.timings: list[ActionTiming] = []
        self.extra_images: list[Frame] = []
        self.interrupted = asyncio.Event()
        # A terminal confirmation is open, and when the last one opened and
        # closed (time.monotonic): see ANSWER_KEY and _answers_prompt.
        self._answering = False
        self._asked_t = float("inf")
        self._answered_t = float("-inf")
        # User takeovers that were not ignored: the CLI stops a type line
        # when this changes while it types (Executor.user_event_count).
        self.takeovers = 0
        self.task_from_partial = False
        self._done_summary: str | None = None
        self._last_dispatch_t: float | None = None
        self._last_dispatch_client_t: float | None = None  # the client's own clock (ack `at`)
        self._last_posted_client_t: float | None = None  # same, for _last_mutating_cmd only
        self._last_mutating_cmd: Command | None = None
        self._changes_at_mutation: int | None = None  # the ring's change count before that command
        self._seq_at_mutation: int | None = None  # the ring's newest frame seq before that command
        self._watchers: list[asyncio.Task] = []  # app-response clocks, outlive their turn
        self._hold: asyncio.Event | None = None  # set = the next turn's commands may run
        self._turn_mutated = False
        self._model_failed = False  # the last turn ended because the model call failed
        self.last_point = None  # PointResult of the last `point` line
        self._inspected = False  # guide: this turn asked to inspect, so another turn follows
        self._showed = False  # guide: this turn had a line that was not refused
        self._said_no = False  # the user ruled a line of this turn out: the rest was planned on it
        self._held = ""  # what the model wanted to send, hand in or pay for, and nobody asked for
        self._refused_turn = False  # background: a global shortcut was refused, skip the rest of the turn
        # Mouse drawing this turn (commands.MAX_STROKES_PER_TURN, MAX_STROKE_POINTS):
        # strokes started, move points in the stroke held now, and whether a
        # line went past a limit (the rest of the turn is skipped).
        self._turn_strokes = 0
        self._stroke_points = 0
        self._stroke_capped = False
        self._opened: str | None = None  # name of the last `open "..."` that ran
        self.said: list[str] = []  # say lines, in order (guide answers, follow-up context)
        # Verbs this turn ran (refused and denied lines included): a turn of
        # only say (and note/task) lines is a question to the user.
        self._turn_verbs: set[str] = set()
        self.draw_budget = draw.DrawBudget()
        # Repeated-step guard: the action lines of this turn and of the last
        # turn that acted, and how many turns in a row repeated them.
        self._turn_actions: list[str] = []
        self._prev_actions: list[str] = []
        self._repeat_streak = 0
        self.replans_skipped = 0  # stale-plan checks the element table answered without a frame upload
        # Areas (changed_rect) that changed on their own during this task, not
        # right after an action: a video, a ticker, an animated ad.
        self._changing_areas: list[list[int]] = []
        self._repeat_blocked: list[str] = []  # display lines for the stuck result
        # Text typed twice (see _types_again): every acting line that ran, the
        # texts among them, this turn's skipped lines, and turns in a row that
        # only retyped.
        self._turn_no = 0
        self._ran: list[Command] = []
        self._whole_texts, self._whole_tries = {}, {}
        self._heads_above = {}
        self._ran_changes: list[int] = []  # screen changes counted before each of them
        # Clicks that worked and are written again (see _clicks_again): the ones
        # that ran, the lines of this turn to skip, the ones skipped this turn
        # and last turn, and the spots the model insisted on.
        self._clicks: list[Clicked] = []
        self._chat_find = ""  # Messages' search for the person: "", typed, picked, written, sent, over
        self._chat_pick = ("", -1, 0)  # the conversation clicked in the results, how many lines had run then, and the clicks so far
        self._chat_short = False  # nobody in Messages has the full name of the request
        self._chat_line = ("", 0)  # the message that was typed, and how often
        self._field_was_empty = False  # the message field, before the message was typed
        self._facts_frame: Frame | None = None  # the page with the facts for a message
        self._site: tuple[str, Frame] | None = None  # the site opened for "open X on Safari", and the picture before
        self._card: tuple[str, Frame] | None = None  # what was pressed on a card, and the picture before
        self._skip_lines: list[Command] = []
        self._asked_for_answer = False  # told once that the user is still waiting for words
        self._wordless = False  # told once that a long reply showed the user nothing
        self._aim_asked = False  # told once to click the search field before typing
        self._looping = False  # this reply only writes the same clicks over and over
        self._reclicked: list[Command] = []
        self._prev_reclicked: list[Command] = []
        self._click_meant: list[Command] = []
        # Spots where a click did nothing and a closer look found nothing better.
        self._dead_spots: list[Command] = []
        # This turn's clicks on what they had already selected, and turns in a
        # row with nothing else.
        self._reselected: list[Command] = []
        self._reselect_turns = 0
        # The controls of the frame this turn planned on, read while the model
        # thinks, and how many lines had run then (see _controls_now).
        self._reading: tuple[int, asyncio.Task] | None = None
        self._typed: list[Typed] = []
        self._retyped: list[str] = []
        self._retype_turns = 0
        # Clicks that failed, with how many lines had run then, and the texts
        # skipped once because such a click came through only after them (see
        # _typed_early).
        self._missed: list[tuple[int, Command]] = []
        self._typed_too_early: list[str] = []
        self._lost: list[Typed] = []  # text that went nowhere (_hint_lost_text)
        # The last cmd+n or cmd+t that ran (see _creates_again), this turn's
        # skipped ones, and turns in a row that only pressed it again.
        self._created: Typed | None = None
        self._carried = False  # a carry task wrote its findings into the new note
        self._in_chat = False  # a click named the person the message is for (chat_with)
        self._chat_clicked = False  # ... which the next screenshot still has to show
        self._held_message = ""  # a message line held back until that conversation is open
        self._page_answer = ""  # what the page a look-up opened says
        self.ahead: Frame | None = None  # the picture that was read while the user spoke
        self.ahead_prompt = ""  # ... and the instructions before it, when not this task's own
        self._skipped = False  # the skip in a video was done, or given up
        self.skip = None  # the skip that the whole request asks for ("again" names none itself)
        self.did_skip = None  # the one that was done
        self._sought = ""  # what the user scrolls for, once it is on the screen
        self._screens = 0  # scrolled through for it
        self._same_screens = 0  # ... in a row that did not move
        self._found_bar = False  # the browser's own search ran in the last turn
        self._hunt: Hunt | None = None  # a video of some age (brain/videos.py)
        self._unwatched = False  # "... that I have not watched yet" (brain/unwatched.py)
        self._chip: tuple | None = None  # the results there were when YouTube's "Unwatched" was pressed; None: not looked for
        self._blank: set[str] = set()  # titles that had no picture beside them at the last look
        self._title_before = ""  # the window's, when the last click was sent
        self._list_title = ""  # the window's, while the list of videos was open
        self.played: list[str] = []  # titles that Tantis played in this session
        self._started = 0.0
        self._chat_looked = False  # whose conversation is open was read without a click (asks_us)
        self._want = ""  # what that person's last message asks to have looked up
        self.home_state = ""  # where the user lives, by their own details: a town in a message is one there (set by the session)
        self._reply = ""  # the message with the facts, written while their page was on the screen
        self._copied = ""  # the text to put in a note, as the screen showed it
        self._remade: list[str] = []
        self._deleted = 0  # deletes that ran for this request (see _deletes_again)
        self._redeleted: list[str] = []
        self._remake_turns = 0
        # The turn each link opened in (see _opens_again), this turn's skipped
        # ones, and turns in a row that only opened one again.
        self._links: dict[str, int] = {}
        self._reopened: list[str] = []
        self._reopen_turns = 0
        self._answered = False  # this turn showed a written answer
        self.answer = ""  # the last written answer of this run
        self.before_answer = ""  # the user's last answer before this run: not to be written again
        self._waited_for: float | None = None  # careful: the action already waited for
        self._unseen: float | None = None  # when the last line was sent, if it was one that shows nothing

    def solve_with(self, provider: Provider, max_tokens: int, max_seconds: float) -> None:
        """Another model runs this task (brain/solver.py)."""
        self.provider = provider
        self.space = coordinate_space(provider, self.cfg.coordinate_space)
        self.cfg.max_tokens = max(self.cfg.max_tokens, max_tokens)
        self.cfg.max_seconds = max(self.cfg.max_seconds, max_seconds)

    # ------------------------------------------------------------------ utils
    @property
    def ran(self) -> list[Command]:
        """The lines of this run that did something."""
        return list(self._ran)

    @property
    def answered(self) -> bool:
        return self._answered

    @property
    def done_summary(self) -> str | None:
        """What the model wrote with `done`."""
        return self._done_summary

    def _log(self, type_: str, **fields) -> None:
        if self.telemetry:
            self.telemetry.event(type_, **fields)

    def _answers_prompt(self, keycode: int | None, at: float) -> bool:
        """Was a key pressed at `at` (time.monotonic, on the monitor's
        thread) part of the answer to a terminal confirmation? The loop may
        handle the key's callback long after it was pressed (it is busy
        posting a typed chunk), so the window is judged by when the key was
        pressed, never by when the loop got to it."""
        if at < self._asked_t:
            # Pressed before the last prompt opened, even when the loop
            # handles it only while that prompt is open: a takeover.
            return False
        if self._answering:
            return True
        # Any key pressed while the prompt was open, or a Return or keypad
        # Enter that came up to ANSWER_GRACE_S after it closed (also one that
        # reads the same time as the close on a 15.6 ms Windows clock). Any
        # other key at or after the close is a takeover.
        return at < self._answered_t or (keycode in RETURN_KEYCODES and at - self._answered_t < ANSWER_GRACE_S)

    def interrupt(self, reason: str = "user input", keycode: int | None = None, at: float | None = None) -> None:
        """Called from the input monitor (on the loop) when the user takes
        over. `at`: time.monotonic when the key was pressed (None: now)."""
        if reason == ANSWER_KEY and self._answers_prompt(keycode, time.monotonic() if at is None else at):
            # The user is typing the answer to a terminal confirmation (y,
            # Return), or its Return arrived late: not a takeover. The kill
            # switch (Esc twice) and a mouse takeover still stop the line.
            self._log("interrupt_ignored", reason=reason)
            return
        if reason.startswith("user"):
            self.takeovers += 1
        self.interrupted.set()
        self._log("interrupt", reason=reason)

    def add_utterance(self, text: str) -> None:
        """Final transcript. If the task started from a partial, upgrade it."""
        self.transcript.append(text)
        if self.task_from_partial and getattr(self, "task", None):
            self.task_from_partial = False
            if text.strip() != self.task.strip():
                self.feedback.append(f"The user finished speaking; full request: {text!r}")
                self.task = text

    def _cursor_px(self, frame: Frame) -> tuple[int, int] | None:
        if not self.cursor or frame.display is None:
            return None
        try:
            gx, gy = self.cursor()
        except Exception:
            return None
        return Mapping.for_frame(frame).to_shot(gx, gy)

    async def _decide(self, questions, *, text: str, images=()) -> list | None:
        if self.decider is None:
            return None
        t0 = time.perf_counter()
        try:
            # asyncio.timeout, not wait_for: on Python 3.11 wait_for drops a
            # cancel that lands as the answer arrives (tests/test_no_wait_for.py).
            async with asyncio.timeout(8.0):
                answers = await self.decider.decide(questions, text=text, images=list(images))
        except Exception as exc:
            self.print(f"decide {','.join(q.name for q in questions)} failed: {type(exc).__name__}: {str(exc)[:120]}")
            self._log("decision_error", questions=[q.name for q in questions], error=str(exc)[:300])
            return None
        ms = (time.perf_counter() - t0) * 1000
        self._log(
            "decision",
            backend=getattr(self.decider, "name", ""),
            ms=round(ms, 1),
            answers=[{k: v for k, v in a.__dict__.items() if v is not None} for a in answers],
        )
        return answers

    # --------------------------------------------------------------- grounding
    async def ground_target(self, utterance: str, frame: Frame) -> None:
        """Resolve 'this/that' to an AX element near the cursor via `target`."""
        if not DEICTIC.search(utterance) or not self.ax_chain or not self.cursor or frame.display is None:
            return
        try:
            gx, gy = self.cursor()
            chain = self.ax_chain(gx, gy)
        except Exception:
            return
        labels, seen = [], set()
        for el in chain:
            lbl = el.label()
            if lbl not in seen:
                seen.add(lbl)
                labels.append((lbl, el))
        if len(labels) < 2:
            if labels:
                self.hints.append(f"Element under the cursor: {labels[0][0]}")
            return
        answers = await self._decide(
            [dq.target([l for l, _ in labels])], text=f"User said: {utterance}", images=[frame]
        )
        if not answers or answers[0].choice is None:
            return
        el = dict(labels)[answers[0].choice]
        m = Mapping.for_frame(frame)
        center = m.to_shot(el.x + el.w / 2, el.y + el.h / 2) if el.w else None
        if center and self.space == NORM1000:
            center = (round(center[0] * 1000 / frame.width), round(center[1] * 1000 / frame.height))
        where = f" at {center[0]} {center[1]}" if center else ""
        self.hints.append(f"User most likely means: {answers[0].choice}{where}")
        self.print(f"target -> {answers[0].choice}{where}")

    # ---------------------------------------------------------------- dispatch
    def refuses(self, cmd: Command) -> bool:
        """Guide mode never acts: True for every line it does not allow.
        Background mode: True for global shortcuts and the rest of their turn,
        but never for the move back and release that let go of the mouse."""
        if (
            self.cfg.background
            and not self._releasing
            and (self._refused_turn or global_shortcut(cmd, self.cfg.platform))
        ):
            return True
        if self.revising and cmd.verb in MUTATING and self._as_answer(cmd) is None:
            return True
        return self.cfg.guide and cmd.verb not in GUIDE_VERBS

    def _not_run(self, cmd: Command) -> None:
        """A line that did not run (refused, skipped, denied or failed) was
        planned at stream time as if it would: drop the focus it planned."""
        if moves_focus(cmd):
            self._focus = None

    def _refuse(self, cmd: Command, timing: ActionTiming, assessment: asyncio.Task | None) -> None:
        self._not_run(cmd)
        if assessment is not None:
            assessment.cancel()
        timing.dispatched_t = self.clock.now()
        timing.extra["verdict"] = "deny"
        if self.revising:
            self.confirmed.append(f"{cmd.as_written} (refused: the user is talking about your answer)")
            self.feedback.append(
                f"{cmd.as_written} refused: the user wants your last answer changed, nothing clicked or typed. "
                'Write the whole corrected answer with answer "...".'
            )
            self.print(f"  REFUSED {cmd.raw}: changing the answer")
            self._log("revising_refused", line=cmd.raw)
            self._finish_timing(timing)
            return
        if not self.cfg.guide:
            # Background: never a `done` from a turn whose plan could not run.
            if self._refused_turn:
                self.confirmed.append(f"{cmd.as_written} (skipped: an earlier line was refused)")
            else:
                self._refused_turn = True
                self.confirmed.append(f"{cmd.as_written} (refused: background mode)")
                can_open = self.cfg.app_client and resolve_platform(self.cfg.platform) == "macos"
                how = (
                    'To launch or switch to an app write open "App Name".'
                    if can_open
                    else "Work inside the app you are given, or click inside one of its windows."
                )
                self.feedback.append(
                    f"{cmd.as_written} refused: in Background mode keys reach only the app in front, so system "
                    f"shortcuts (app search, the app switcher) do nothing. {how} The rest of that turn was skipped."
                )
                self.print(f"  REFUSED {cmd.raw}: background mode")
                self._log("background_refused", line=cmd.raw)
            self._finish_timing(timing)
            return
        self.confirmed.append(f"{cmd.as_written} (refused: guide mode never acts)")
        self.feedback.append(
            f"{cmd.as_written} refused: Guide mode never acts. Show it with point, circle or arrow "
            "and let the user do it."
        )
        self.print(f"  REFUSED {cmd.raw}: guide mode")
        self._log("guide_refused", line=cmd.raw)
        self._finish_timing(timing)

    def refuses_draw(self, cmd: Command, timing: ActionTiming, assessment: asyncio.Task | None) -> bool:
        """Check a draw line once (capability and limits). True: refused here,
        with feedback for the model; the run goes on (a drawing is not an action)."""
        if cmd.verb not in draw.ALL_DRAW_VERBS:
            return False
        timing.extra["draw_checked"] = True
        why = self._draw_refusal(cmd)
        if why is None:
            return False
        if assessment is not None:
            assessment.cancel()
        timing.dispatched_t = self.clock.now()
        timing.extra["verdict"] = "deny"
        timing.extra["soft"] = True
        self.confirmed.append(f"{cmd.as_written} (not drawn: {why})")
        self.feedback.append(f"{cmd.as_written} not drawn: {why}")
        self.print(f"  NOT DRAWN {cmd.raw}: {why}")
        self._log("draw_refused", line=cmd.raw, reason=why)
        self._finish_timing(timing)
        return True

    def skips_past_stroke_limit(self, cmd: Command, timing: ActionTiming, assessment: asyncio.Task | None) -> bool:
        """Count a line against this turn's mouse-drawing limits, once, in
        command order. True: it went past a limit, or an earlier line did, so
        it is skipped. A drawing is otherwise bounded only by the model's
        reply, and the prompt's limit is only text. Not a denial: the run goes
        on, and the model finishes the drawing on the next turn."""
        timing.extra["stroke_checked"] = True
        why = self._stroke_limit(cmd)
        if why is None:
            return False
        first = not self._stroke_capped
        self._stroke_capped = True
        self._not_run(cmd)
        if assessment is not None:
            assessment.cancel()
        if cmd.verb == "hold" and cmd.args.get("key") == "mouse":
            self._hold_points.pop(id(cmd), None)
            self._planned_held.discard("mouse")  # the button never goes down
        timing.dispatched_t = self.clock.now()
        timing.extra["verdict"] = "deny"
        timing.extra["soft"] = True
        timing.extra["stroke_limit"] = True
        self.confirmed.append(f"{cmd.as_written} (skipped: {why})")
        if first:
            self.feedback.append(
                f"{cmd.as_written} and the rest of that turn were skipped: {why}. One turn draws at most "
                f"{MAX_STROKES_PER_TURN} strokes and {MAX_STROKE_POINTS} move points in one stroke; "
                "look at the new screenshot and draw the rest now."
            )
            self.print(f"  SKIPPED {cmd.raw}: {why}")
            self._log("stroke_limit", line=cmd.raw, reason=why)
        self._finish_timing(timing)
        return True

    def _stroke_limit(self, cmd: Command) -> str | None:
        """Why a line may not run under this turn's drawing limits, or None.
        Counts strokes (`drag`, `hold mouse`) and moves while the button is
        held. Once a line went past, every later line of the turn is skipped,
        except a release: letting go of what is held always runs."""
        held = self._held_at is not None or self.gate.mouse_held()
        if self._stroke_capped:
            if cmd.verb == "release" and (cmd.args.get("key") != "mouse" or held):
                return None
            return "an earlier line went past the drawing limit"
        if cmd.verb == "drag" or (cmd.verb == "hold" and cmd.args.get("key") == "mouse"):
            if self._turn_strokes >= MAX_STROKES_PER_TURN:
                return f"more than {MAX_STROKES_PER_TURN} strokes in one turn"
            self._turn_strokes += 1
            if cmd.verb == "hold":
                self._stroke_points = 0
        elif cmd.verb == "move" and held:
            if self._stroke_points >= MAX_STROKE_POINTS:
                return f"more than {MAX_STROKE_POINTS} move points in one stroke"
            self._stroke_points += 1
        return None

    def _draw_refusal(self, cmd: Command) -> str | None:
        """Why a draw line may not go out (capability, limits), or None."""
        if not self.cfg.draw and not draw.is_legacy(cmd):
            return (
                "this client cannot draw that; use say, point, or plain circle, arrow and highlight "
                "lines without labels, ids or options"
            )
        return self.draw_budget.check(cmd, self.clock.now())

    def draw_event(self, kind: str, ids: list[str] | None = None, by: str = "user") -> None:
        """The client reported something about the drawings (`draw.event`)."""
        if kind == "cleared":
            self.draw_budget.cleared()
        elif kind == "dismissed":
            self.draw_budget.dismissed(ids or [])
        line = draw.feedback_line(kind, ids, by)
        # The same news twice tells the model nothing new (a drawing that
        # settled twice, a repeated pause): keep the first copy.
        if line not in self.feedback:
            self.feedback.append(line)

    def _hit(self, x: int, y: int) -> dict | None:
        """The smallest element of this turn's table under a point, or None."""
        table = self.table
        if table is None:
            return None
        hits = [
            (el["w"] * el["h"], n, el)
            for n, el in table.elements.items()
            if el["x"] <= x < el["x"] + el["w"] and el["y"] <= y < el["y"] + el["h"]
        ]
        return min(hits, key=lambda h: (h[0], h[1]))[2] if hits else None

    def _under(self, cmd: Command) -> str:
        """For a pixel click, the smallest element of this turn's table under
        the point (`button "Delete selected"`); "" when there is no table, no
        element there, or the command is not a click."""
        if cmd.verb not in ("click", "double") or "x" not in cmd.args:
            return ""
        el = self._hit(cmd.args["x"], cmd.args["y"])
        return element_describe(el) if el else ""

    def client_focus(self) -> dict | None:
        """The element with keyboard focus as the client last reported it
        (client.state `ax_focus`), as an element dict; None here."""
        return None

    def resting_focus(self) -> dict | None:
        """The same, also from a report that came soon after the last line, once nothing newer followed it. It may be
        out of date when an app is slow, so the safety gate never reads this one."""
        return self.client_focus()

    def _note_focus_moved(self) -> None:
        """A line that may have moved keyboard focus just ran: older focus
        reports from the client no longer count."""
        self._focus_moved_t = time.monotonic()

    def _focused(self) -> list[dict]:
        """What Space or Return would press: the brain's planned focus and,
        unless a line planned since may have moved focus, the client's report
        when it is newer than the last line that did. Both are checked: a
        fresh report of button "Delete selected" asks even when an earlier
        turn planned focus on a text field. [] when neither can be named
        (the gate then asks)."""
        out = [self._focus] if self._focus is not None else []
        if not self._client_stale and (f := self.client_focus()):
            out.append(f)
        return out

    def _plan(self, cmd: Command) -> dict:
        """What the safety gate needs about where a line lands, as
        `gate.assess` keywords. Call once per command in command order: it
        also advances the planned pointer, keyboard focus and held keys,
        which streamed lines are assessed against before the earlier lines
        have run.

        targets:
        - click / double: the element under the point; drag: under the drop.
        - hold mouse / release mouse: the element under the pointer (the last
          point a line moved it to), since a button fires where it is
          released.
        - press or hold of Space or Return, and typing a space or line break:
          the focused element (`_focused`).
        held: keys a `hold` line before this one keeps down, so `hold cmd`
        then `press return` is checked as Cmd+Return."""
        v, a = cmd.verb, cmd.args
        held = frozenset(self._planned_held)
        out: list[dict | None] = []
        focus_key = (v == "press" and bool(set(a["keys"]) & FOCUS_KEYS)) or (v == "hold" and a.get("key") in FOCUS_KEYS)
        if v in ("click", "double") and "x" in a:
            out.append(self._hit(a["x"], a["y"]))
        elif v == "drag":
            out.append(self._hit(a["x2"], a["y2"]))
        elif (
            v in ("hold", "release")
            and (a.get("key") == "mouse" or (a.get("key") == "all" and "mouse" in self._planned_held))
            and self._pointer_at is not None
        ):
            out.append(self._hit(*self._pointer_at))
        elif focus_key or (v == "type" and any(c in a["text"] for c in " \n\r")):
            out += self._focused()
        targets = [e for e in out if e]
        # Planned state after this line.
        if v in ("move", "click", "double", "scroll") and "x" in a:
            self._pointer_at = (a["x"], a["y"])
        elif v == "drag":
            self._pointer_at = (a["x2"], a["y2"])
        if v == "hold" and a.get("key") == "mouse":
            self._hold_points[id(cmd)] = self._pointer_at
            self._planned_held.add("mouse")
        elif v == "hold":
            self._planned_held.add(a["key"])
        elif v == "release" and a.get("key") == "all":
            self._planned_held.clear()
        elif v == "release":
            self._planned_held.discard(a["key"])
        if moves_focus(cmd):
            self._client_stale = True
            if v in ("el_type", "type") and leaves_field_at(a["text"]) >= 0:
                # A typed Tab, backtab or Escape (any control character but a
                # line break) can move focus to a control the brain cannot
                # name: the next Space, Return or spaced text asks.
                self._focus = None
            elif v in ("el_focus", "el_type"):
                self._focus = a.get("element")
            elif v == "type":
                pass  # typing stays in the focused element
            elif v in ("el_press", "click", "double") or focus_key:
                # A text field keeps focus once clicked; a button may open a
                # dialog whose default button takes it.
                el = a.get("element") if v == "el_press" else (targets[0] if targets else None)
                self._focus = el if el and el.get("role") in TEXT_ROLES else None
            else:
                self._focus = None
        return {"targets": targets, "held": held}

    async def _let_go_before_exit(self, why: str) -> None:
        """A run is ending (done, early done, max turns, timeout, an
        interrupt, an error or a cancel) with the mouse button still down.
        Letting go where the pointer is would fire the control under it: move
        back to where the button went down and let go there first, even after
        a stop. Best effort: if the move does not run, the button stays down."""
        if self._held_at is None:
            return
        frame = self.ring.newest()
        release = parse_line("release mouse")
        if frame is None or not isinstance(release, Command):
            return
        now = self.clock.now()
        timing = ActionTiming(0, 0, f"release mouse  [{why}]", frame.t, now, now, now, now)
        self._releasing = True
        try:
            await self._release_where_pressed(release, timing, frame)
        finally:
            self._releasing = False

    async def _let_go_bounded(self, why: str) -> None:
        """`_let_go_before_exit` within LET_GO_TIMEOUT_S, for a run or a
        batch that is ending on an error, a cancel or a closed connection.
        When the move back stalls (a slow client), the release still goes
        out after it: the client runs lines in order, so it lets go where the
        move left the pointer, not over the control the drag ended on."""
        try:
            async with asyncio.timeout(LET_GO_TIMEOUT_S):
                await self._let_go_before_exit(why)
        except BaseException:
            pass  # best effort; held input is released after this either way
        if self._moving_back:
            self._moving_back = False
            try:
                async with asyncio.timeout(1):
                    await self._release_after_stalled_move()
            except BaseException:
                pass

    async def _release_after_stalled_move(self) -> None:
        """Send `release mouse` without waiting for it to run. Commands run
        in this process here, so a move back cannot stall: nothing to do."""

    async def _release_where_pressed(self, release: Command, timing: ActionTiming, frame: Frame) -> None:
        """A refused `release mouse` still leaves the button down, and letting
        go where the pointer is (Stop and Esc twice release every held
        button) would fire the control under it. Move back to where the
        button went down and let go there, only once the move ran: dragging
        off a control before letting go cancels it. Both lines skip the gate:
        they undo a press the gate allowed."""
        at, self._held_at = self._held_at, None
        if at is None:
            return
        back = parse_line(f"move {at[0]} {at[1]}", width=frame.width, height=frame.height)
        if not isinstance(back, Command):
            return
        self._pointer_at = at
        for c in (back, release):
            done = asyncio.get_running_loop().create_future()
            done.set_result(Verdict("allow", "release where pressed (the release was refused)"))
            now = self.clock.now()
            t = ActionTiming(
                timing.turn, timing.index, f"{c.raw}  [release where pressed]", timing.frame_t, now, now, now, now
            )
            self._moving_back = c is back  # stays set if the move stalls and is cancelled
            await self._dispatch(c, t, frame, done)
            self._moving_back = False
            ran = (
                self.timings
                and self.timings[-1] is t
                and t.extra.get("verdict") == "allow"
                and not t.extra.get("error")
            )
            if not ran:
                # Not let go here, where the drag got to: releasing held
                # input (the executor, or the client's own stop) takes the
                # button back to where it went down first.
                self.print(f"  {c.raw} did not run: held input is let go where the button went down")
                return

    def _snap(self, cmd: Command) -> Command:
        """`point X Y` on an element of this turn's table becomes `point #N`:
        the client then flies to the element's exact frame (re-read when it
        runs) instead of the model's pixel guess. The smallest element under
        the point wins; with none, the pixel point stays."""
        table = self.table
        if table is None or cmd.verb != "point_at":
            return cmd
        x, y = cmd.args["x"], cmd.args["y"]
        hits = [
            (el["w"] * el["h"], n, el)
            for n, el in table.elements.items()
            if el["x"] <= x < el["x"] + el["w"] and el["y"] <= y < el["y"] + el["h"]
        ]
        if not hits:
            return cmd
        _, n, el = min(hits, key=lambda h: (h[0], h[1]))
        label = cmd.args.get("label") or element_name(el)[:MAX_LABEL_CHARS]
        line = f"point #{n}" + (f" {quote(cmd.args['label'])}" if cmd.args.get("label") else "")
        return Command(
            "el_point",
            {"el": n, "element": el, "table": table.table, "label": label},
            line,
            cmd.index,
            source=cmd.as_written,
        )

    async def _aim(self, cmd: Command, frame: Frame) -> tuple[Command, dict] | None:
        """A click moved onto the control that was meant (brain/aim.py), and
        that control. None: the click stays, on nothing known by name."""
        a = cmd.args
        if cmd.verb not in CLICKS or "x" not in a or "mouse" in self._planned_held or self.cfg.guide:
            return None
        controls = await self._controls_now(frame)
        spot = (a["x"], a["y"], controls or [], frame.width, frame.height)
        hit = aim(a["name"], *spot) if a.get("name") else None
        hit = hit or (aim_in_row(a["name"], *spot) if a.get("name") else None) or aim_by_task(self.task, *spot)
        self._log("aim", found=hit is not None, moved=[hit[0] - a["x"], hit[1] - a["y"]] if hit else None)
        if hit is None:
            return None
        x, y, el = hit
        if (x, y) == (a["x"], a["y"]):
            # Already on it. The gate knows the elements of a table (`_plan`).
            return None if self.table is not None else (cmd, el)
        self.print(f"  {cmd.raw} -> {x} {y}: {element_describe(el)}")
        if self._pointer_at == (a["x"], a["y"]):
            self._pointer_at = (x, y)
        moved = Command(cmd.verb, {**a, "x": x, "y": y}, "", cmd.index, source=cmd.as_written)
        moved.raw = format_command(moved)
        return moved, el

    async def _as_read(self, cmd: Command) -> Command | None:
        """`cmd` with the words the user should read: no second thoughts, and
        nothing about the instructions (brain/clean.py). None: as it is."""
        text = str(cmd.args.get("text") or "")
        if not getattr(self.provider, "brief", False) or not text.strip() or self._password_left:
            return None
        if self._held:  # not "Done" and not "Submitted": it was not
            words = {"b": ("buying anything", "buy it")}.get(self._held[0], ("sending the application", "submit it") if self._held[0] == "s" else ("handing it in", "submit it"))
            said = f'I stopped before {words[0]}: that is yours. Look it over, then press the button, or say "{words[1]}".'
        elif cmd.verb == "done":
            said = without_commands(text) or "Done"
        else:
            said = await clean(self.planner or self.provider, text, self.task)
            if said and cmd.verb in ("answer", "el_answer") and not self.cfg.guide:
                said = tidy(said, self.before_answer, short_answer(self.task) and is_question(self.task))
        if not said:  # nothing but talk about the instructions
            said = "I could not finish that. Can you say it in other words?"
        if said == text.strip():
            return None
        line = parse_line(f"{cmd.verb} {quote(said)}")
        if not isinstance(line, Command):
            return None
        return replace(line, args={**cmd.args, "text": line.args["text"]}, index=cmd.index, source=cmd.as_written)

    async def _on_the_card(
        self, cmd: Command, hit: tuple[Command, dict] | None, frame: Frame
    ) -> tuple[tuple[Command, dict] | None, Frame]:
        """A click that would land on an icon of a card (its pin, its star),
        moved to what the user means there (brain/cards.py). Where the app
        knows nothing at the spot, the pointer goes there first: some cards
        show what they hold only then."""
        if (
            self.cfg.dry_run
            or self.cfg.guide
            or self.table is not None
            or "mouse" in self._planned_held
            or (cmd.args.get("button") or "left") != "left"
        ):
            return hit, frame
        to = hit[0] if hit else cmd
        x, y = to.args["x"], to.args["y"]
        controls = await self._controls_now(frame)
        named, browser = cmd.args.get("name") or "", is_browser(self.frontmost_app())
        if not controls:
            if (
                self.eyes is None
                or not browser
                or not named
                or not getattr(self.provider, "brief", False)
                or (under := await self._hover(to, frame)) is None
            ):
                # The list of controls came too late for `_aim`; while the pointer went there it may have come.
                late = await self._aim(to, frame) if hit is None and browser and named and await self._controls_now(frame) else None
                return late or hit, frame
            words = await cards.seen(self.provider, under, named, self.task)
            if (
                not words
                or cards.same_words(words, named)
                or (spot := await find(self.eyes, f'"{words}"', under)) is None
            ):
                return hit, frame
            if abs(spot[0] - x) > 0.15 * frame.width or abs(spot[1] - y) > 0.2 * frame.height:
                return hit, frame  # somewhere else on the page
            self._log("card", choices=0, chosen=True)
            self._card = words, under
            return (self._moved_to(cmd, *spot, words), {}), self.ring.newest() or under  # the card has faded in by now
        said = f"{self.task} {named}"
        el = await self._control_at(to, frame)
        if not cards.on_something(x, y, controls) and browser and named:
            if (under := await self._hover(to, frame)) is None:
                return hit, frame
            frame, self._reading = under, None
            controls = await self._controls_now(frame) or controls
            el = await self._control_at(to, frame)
            if not el or el.get("role") in TEXT_ROLES:
                return hit, frame
        if not (el and cards.extra(el, said) or cards.between(x, y, controls, said)):
            return hit, frame
        choices = cards.beside(x, y, controls, said, frame.width, frame.height)
        meant = await cards.choose(self.provider, choices, cmd.args.get("name") or "", self.task)
        self._log("card", choices=len(choices), chosen=meant is not None)
        if meant is None:
            return hit, frame
        self._card = cards.name_of(meant), frame
        cx, cy = meant["x"] + meant["w"] // 2, meant["y"] + meant["h"] // 2
        self.print(f"  {cmd.raw} -> {cx} {cy}: {element_describe(meant)}, not the icon there")
        if self._pointer_at == (x, y):
            self._pointer_at = (cx, cy)
        return (self._moved_to(cmd, cx, cy, cards.name_of(meant)), meant), frame

    @staticmethod
    def _moved_to(cmd: Command, x: int, y: int, name: str) -> Command:
        moved = Command(
            cmd.verb, {**cmd.args, "x": x, "y": y, "name": name[:MAX_LABEL_CHARS]}, "", cmd.index, source=cmd.as_written
        )
        moved.raw = format_command(moved)
        return moved

    async def _hover(self, cmd: Command, frame: Frame) -> Frame | None:
        """The pointer goes to where the click would be: the picture after
        that when something showed up there, else None."""
        x, y = cmd.args["x"], cmd.args["y"]
        before = self.ring.newest() or frame
        move = parse_line(f"move {x} {y}")
        if self._stopping() or not isinstance(move, Command):
            return None
        res = await self.executor.execute(replace(move, raw=format_command(move)), before)
        if res.error:
            return None
        await self.ring.wait_for(lambda f, seq=before.seq: f.seq > seq, HOVER_S)
        shown = self.ring.newest() or frame
        same_size = (shown.width, shown.height) == (frame.width, frame.height)
        return shown if same_size and changed([before], [shown], x, y) is True else None

    async def _control_at(self, cmd: Command, frame: Frame) -> dict:
        """The smallest known control under a click, or {}."""
        on = [el for el in await self._controls_now(frame) or [] if covers(el, cmd.args["x"], cmd.args["y"])]
        return min(on, key=lambda el: el["w"] * el["h"]) if on else {}

    async def _looked(self, cmd: Command, frame: Frame) -> Command:
        """A click on a named control, moved to where the click model sees it."""
        a = cmd.args
        if self.eyes is None or cmd.verb not in CLICKS or not a.get("name") or "x" not in a or self.cfg.guide:
            return cmd
        if "mouse" in self._planned_held or (spot := await find(self.eyes, a["name"], frame)) is None:
            return cmd
        self._log("eyes", moved=[spot[0] - a["x"], spot[1] - a["y"]])
        if spot == (a["x"], a["y"]):
            return cmd
        self.print(f"  {cmd.raw} -> {spot[0]} {spot[1]}: seen by the click model")
        if self._pointer_at == (a["x"], a["y"]):
            self._pointer_at = spot
        moved = Command(cmd.verb, {**a, "x": spot[0], "y": spot[1]}, "", cmd.index, source=cmd.as_written)
        moved.raw = format_command(moved)
        return moved

    async def _controls_now(self, frame: Frame) -> list[dict] | None:
        """The front app's controls: the list read while the model was thinking,
        unless a line ran since. None: a slow or closed client."""
        if self.table is not None:
            return list(self.table.elements.values())
        if self.controls is None:
            return None
        ran, reading = self._reading or (-1, None)
        if reading is None or ran != len(self._ran) or reading.cancelled():
            reading = asyncio.ensure_future(self.controls(frame))
            reading.add_done_callback(lambda t: t.cancelled() or t.exception())
            self._reading = len(self._ran), reading
        try:
            async with asyncio.timeout(AIM_TIMEOUT_S):
                return await asyncio.shield(reading)  # too late for this click, in time for the next
        except Exception:
            return None  # the model's own point

    async def _come_to_rest(self, cmd: Command, frame: Frame) -> tuple[Command, Frame]:
        """After a scroll a page glides on for a moment. 23 December: "Show transcript" was read, and when the click came
        "Videos" was in its place, and the page of the video was gone. So the control is looked for again until it stays
        where it is, and clicked there."""
        if self.table is not None or self.controls is None:
            return cmd, frame
        x, y = cmd.args["x"], cmd.args["y"]

        def boxes(controls):
            return [el for el in controls or [] if all(isinstance(el.get(k), int) for k in ("x", "y", "w", "h")) and name_of(el)]

        under = [el for el in boxes(await self._controls_now(frame)) if el["x"] <= x < el["x"] + el["w"] and el["y"] <= y < el["y"] + el["h"]]
        if not under:
            return cmd, frame
        first = last = min(under, key=lambda el: el["w"] * el["h"])
        until = time.monotonic() + REST_S
        while time.monotonic() < until and not self._stopping():
            await asyncio.sleep(0.1)
            try:
                async with asyncio.timeout(AIM_TIMEOUT_S):
                    now = boxes(await self.controls(frame))
            except Exception:
                break
            again = [el for el in now if (el.get("role"), name_of(el), el["x"]) == (first.get("role"), name_of(first), first["x"])]
            if not again:
                break
            was, last = last, min(again, key=lambda el: abs(el["y"] - last["y"]))
            if abs(last["y"] - was["y"]) <= 1:
                break
        moved = last["y"] - first["y"]
        if abs(moved) <= 2 or not 0 < y + moved < frame.height:
            return cmd, frame
        self._reading = None  # what was read before is old
        self._log("click_followed", moved=moved)
        return self._moved_to(cmd, x, y + moved, name_of(first)), self.ring.newest() or frame

    async def _beside_the_app(self, cmd: Command, frame: Frame) -> bool:
        """A click that the model aimed past every window of the app in front, onto another app's. 23 December: "can you
        quit the quiz", with no quiz on the screen, pressed a button in a window behind; "resume the video" did too."""
        x, y = cmd.args.get("x"), cmd.args.get("y")
        if x is None or self.app_windows is None or _ELSEWHERE.search(self.task) or y < 0.036 * frame.height:  # the menu bar
            return False
        controls = await self._controls_now(frame)
        wins = [w for w in self.app_windows() if len(w) == 4]
        if not controls or not wins:
            return False
        # An open menu may reach out of its window: it is in the list.
        boxes = wins + [[el[k] for k in ("x", "y", "w", "h")] for el in controls if all(isinstance(el.get(k), int) for k in ("x", "y", "w", "h"))]
        return not any(a - 6 <= x <= a + w + 6 and b - 6 <= y <= b + h + 6 for a, b, w, h in boxes)

    async def _closer(self, cmd: Command, frame: Frame, sure: bool = False) -> Command | None:
        """`cmd`, about to click a spot that was clicked before. Moved to where a
        closer look finds the control, or None when that spot is dead: the
        click did nothing there and nothing better is near (brain/zoom.py).

        `sure`: the app itself says the control the user named is there, so one
        more try is right: the first click may not have arrived.

        Left as it is when the user asked for several clicks, when something
        else ran in between, or for a model that cannot look again."""
        if cmd.verb not in CLICKS or "x" not in cmd.args or self.cfg.dry_run or self.cfg.guide:
            return cmd
        if not getattr(self.provider, "looks_closer", False) or ASKS_MORE_CLICKS.search(self.task):
            return cmd
        before = [c for c in self._clicks if c.same(cmd)]
        if not before or any(c.verb not in CLICKS for c in self._ran[before[-1].place + 1 :]):
            return cmd
        if before[-1].turn == self._turn_no and ASKS_STEPS.search(self.task):
            return cmd
        worked = self._worked(before[-1])
        if sure:
            return None if self._dead(cmd) else cmd
        if not worked and any(same_click(c, cmd) for c in self._dead_spots):
            return None
        now = self.ring.newest() or frame
        if (now.width, now.height) != (frame.width, frame.height):
            return cmd
        x, y = cmd.args["x"], cmd.args["y"]
        try:
            spot = await look_closer(self.provider, self.space, self.task, "; ".join(self.confirmed[-4:]), now, x, y)
        except Exception as exc:
            self._log("closer_look_failed", error=type(exc).__name__)
            spot = None
        moved = spot and Command(
            cmd.verb, {**cmd.args, "x": spot[0], "y": spot[1]}, "", cmd.index, source=cmd.as_written
        )
        stays = not moved or any(c.same(moved) for c in self._clicks)
        self._log("closer_look", moved=None if stays else [spot[0] - x, spot[1] - y], worked=worked)
        if stays:
            if worked:
                return cmd
            self._dead_spots.append(cmd)
            return None
        moved.raw = format_command(moved)
        self.print(f"  {cmd.raw} -> {moved.raw}: the first one missed")
        return moved

    def _stopping(self) -> bool:
        """The kill switch or an interrupt is set, outside the move back and
        release that let go of a held mouse button (those run after a stop)."""
        return (self.killswitch.stopped or self.interrupted.is_set()) and not self._releasing

    def _skip_stopped(self, cmd: Command, timing: ActionTiming, held: set[str] | None = None) -> None:
        """The run stopped while this line waited for the gate (the decider,
        or the user's answer): it is not sent. Not a failure or a denial, so
        an interrupt stays an interrupt and does not become a stop. `held` is
        the gate's held keys before this line's finalize."""
        timing.dispatched_t = self.clock.now()
        timing.extra["skipped"] = "interrupted"
        if held is not None and held != self.gate.held:
            # finalize counted a hold (or a release) that never reached the OS.
            self.gate.held.clear()
            self.gate.held.update(held)
        if cmd.verb in MUTATING and self._turn_actions and self._turn_actions[-1] == cmd.as_written:
            self._turn_actions.pop()  # _repeats recorded a line that never ran
        if cmd.verb in draw.ALL_DRAW_VERBS:
            self.draw_budget.release(cmd)
        if cmd.verb == "hold" and cmd.args.get("key") == "mouse":
            self._planned_held.discard("mouse")  # the button never went down
        self._not_run(cmd)
        self.confirmed.append(f"{cmd.as_written} (skipped: interrupted)")
        self.print(f"  SKIPPED {cmd.raw}: stopped before it was sent")
        self._log("stop_skipped", line=cmd.raw)
        self._finish_timing(timing)

    async def _finalize(self, cmd: Command, assessed: Verdict) -> Verdict:
        """gate.finalize. In the CLI the user answers a confirmation at the
        terminal, and the input monitor sees those keys: while the prompt is
        open they are the answer, not a takeover (`interrupt`)."""
        confirm = self.gate.confirm
        if confirm is None or self.cfg.app_client:
            return await self.gate.finalize(cmd, assessed)

        async def answered(c: Command, v: Verdict) -> bool:
            self._answering = True
            self._asked_t = time.monotonic()
            try:
                return await confirm(c, v)
            finally:
                self._answering = False
                self._answered_t = time.monotonic()

        self.gate.confirm = answered
        try:
            return await self.gate.finalize(cmd, assessed)
        finally:
            self.gate.confirm = confirm

    async def _dispatch(
        self,
        cmd: Command,
        timing: ActionTiming,
        frame: Frame,
        assessment: asyncio.Task | None = None,
        plan: dict | None = None,
    ) -> None:
        """Gate and run one line. `plan` is the `_plan(cmd)` the caller made
        for `assessment`; a fast line checked again gets the same keywords."""
        if self._stopping():
            self._not_run(cmd)
            self.confirmed.append(f"{cmd.as_written} (skipped: interrupted)")
            if assessment is not None:
                assessment.cancel()
            return
        self._turn_verbs.add(cmd.verb)
        if self.refuses(cmd):
            self._refuse(cmd, timing, assessment)
            return
        if self._said_no and (cmd.verb in MUTATING or cmd.verb == "done"):
            self._not_run(cmd)
            if assessment is not None:
                assessment.cancel()
            timing.dispatched_t = self.clock.now()
            timing.extra["repeat_skipped"] = True
            if cmd.verb != "done":
                self.confirmed.append(f"{cmd.as_written} (skipped: an earlier line was refused)")
            self._finish_timing(timing)
            return
        if "draw_checked" not in timing.extra and self.refuses_draw(cmd, timing, assessment):
            return
        if "stroke_checked" not in timing.extra and self.skips_past_stroke_limit(cmd, timing, assessment):
            return
        if (shown := self._as_answer(cmd)) is not None:
            if assessment is not None:
                assessment.cancel()
            cmd, assessment = shown, None
            self._log("typed_as_answer", chars=len(shown.args["text"]))
        if (rest := self._new_part(cmd)) is not None:
            # Checked again: the gate judges exactly the text that goes in.
            if assessment is not None:
                assessment.cancel()
            cmd, assessment = rest, None
            self._log("typed_rest_only", chars=len(rest.args["text"]))
        if cmd.verb in ("answer", "el_answer", "say", "done") and (said := await self._as_read(cmd)) is not None:
            if assessment is not None:
                assessment.cancel()
            cmd, assessment = said, None
            self._log("answer_cleaned", chars=len(said.args["text"]))
        if cmd.verb in ("answer", "el_answer") and echoes(cmd.args["text"], self.task):
            # 28 December: the user's own question stood in the bubble, and the task ended as "answered".
            self._not_run(cmd)
            if assessment is not None:
                assessment.cancel()
            await self.gate.finalize(cmd, Verdict("deny", "that is the question, not an answer"))
            timing.dispatched_t = self.clock.now()
            timing.extra["verdict"] = "deny"
            timing.extra["repeat_skipped"] = True  # nothing was shown, and the run goes on
            self._said_no = True  # and its `done` with it
            self.confirmed.append(f"{cmd.as_written} (refused: that is the question, not an answer)")
            self.feedback.append("That only repeats the user's question, so it was not shown. Answer the question itself.")
            self.print("  REFUSED: the answer is the question")
            self._log("answer_echoes")
            self._finish_timing(timing)
            return
        clicked_again = any(c is cmd for c in self._skip_lines)  # decided in _turn, which sees the lines after it
        placed = self._placed and cmd.verb in CLICKS  # code has looked already
        looked = cmd if clicked_again or placed else await self._looked(cmd, frame)
        hit = None if clicked_again or placed else await self._aim(looked, frame)
        if not (clicked_again or placed) and cmd.verb == "click" and "x" in cmd.args:
            hit, frame = await self._on_the_card(looked, hit, frame)
        if hit is None and looked is not cmd:
            hit = looked, await self._control_at(looked, frame)
        if hit is not None and hit[0] is not cmd and hit[1].get("role") not in TEXT_ROLES:
            # Two points a few pixels apart can be one switch.
            clicked_again = bool(self._clicks_again(hit[0], landed=True))
        if not clicked_again and "x" in cmd.args and any(c.same(hit[0] if hit else cmd) for c in self._clicks):
            if self._selects_again(hit[0] if hit else cmd, await self._controls_now(frame)):
                clicked_again = True
        if not clicked_again:
            aimed = hit[0] if hit is not None else cmd
            sure = hit is not None and names_it(hit[1], aimed.args.get("name", ""), self.task)
            sure = sure or (self.eyes is not None and bool(aimed.args.get("name")))  # the better look was just taken
            closer = await self._closer(aimed, frame, sure)
            if self._stopping():
                self._not_run(cmd)
                self.confirmed.append(f"{cmd.as_written} (skipped: interrupted)")
                if assessment is not None:
                    assessment.cancel()
                return
            if closer is None:
                clicked_again = True
            elif closer is not aimed:
                # Judged again by the gate, with the control it lands on when known.
                x, y = closer.args["x"], closer.args["y"]
                hit = closer, await self._control_at(closer, frame)
                if self._pointer_at == (aimed.args["x"], aimed.args["y"]):
                    self._pointer_at = (x, y)
        control = hit[1] if hit is not None else {}
        if await self._into_password(cmd, frame):
            self._not_run(cmd)
            if assessment is not None:
                assessment.cancel()
            await self.gate.finalize(cmd, Verdict("deny", "a password is the user's to type"))
            timing.dispatched_t = self.clock.now()
            timing.extra["verdict"] = "deny"
            timing.extra["repeat_skipped"] = True
            self.confirmed.append("type [redacted] (refused: a password is the user's to type)")
            self._said_no = self._password_left = True  # nor is Sign In pressed
            self.print("  REFUSED: a password is the user's to type")
            self._log("password_left")
            self._finish_timing(timing)
            return
        ruled = None if clicked_again else self._ruled_out(cmd, control)
        made_up = self._made_up(cmd, await self._controls_now(frame)) if cmd.verb == "type" and not ruled else ""
        if what := ruled or made_up or ("" if clicked_again or placed else self._unasked(cmd, control) or await self._sends_unasked(cmd, control, frame)):
            why = f"the user said not to {what}" if ruled else f"the user did not ask to {what}"
            if made_up:
                why = f"the user never gave their {made_up}"
            if what.startswith(("send the app", "hand in", "buy or")):
                self._held = what
            self._not_run(cmd)
            if assessment is not None:
                assessment.cancel()
            await self.gate.finalize(cmd, Verdict("deny", why))
            timing.dispatched_t = self.clock.now()
            timing.extra["verdict"] = "deny"
            timing.extra["repeat_skipped"] = True  # nothing was sent, and the run goes on
            self.confirmed.append(f"{cmd.as_written} (refused: {why})")
            self._said_no = True
            then = (
                f"Do not make one up: leave that field empty and ask with say \"What is your {made_up}?\""
                if made_up
                else 'Click nothing. Answer the question in words: answer "...", then done "answered".'
                if what.startswith("do it")
                else "Find the button that rejects them."
                if "cookies" in what
                else 'If everything else in the task is finished, reply with only done "summary".'
            )
            self.feedback.append(
                f"{why[0].upper()}{why[1:]}, so {cmd.as_written} and the lines after it did not run. Never press that. {then}"
            )
            self.print(f"  REFUSED {cmd.raw}: {why}")
            self._log("ruled_out", what=what)
            self._card = None  # 23 December: "Join" was not pressed, and the task ended with "Opened: Join this channel"
            self._finish_timing(timing)
            return
        clicked_again = clicked_again or self._script is not None and cmd.verb != "say"  # apply.py looks before each step, and may open the mailbox twice
        repeated = not clicked_again and cmd.verb in MUTATING and self._repeats(cmd)
        typed_again = not clicked_again and cmd.verb in MUTATING and self._types_again(cmd)
        made_again = not clicked_again and cmd.verb in MUTATING and self._creates_again(cmd)
        opened_again = not clicked_again and self._opens_again(cmd)
        deleted_again = not clicked_again and self._deletes_again(cmd)
        if clicked_again and self._script is None or repeated or typed_again or made_again or opened_again or deleted_again:
            self._not_run(cmd)
            if assessment is not None:
                assessment.cancel()
            # Close the client's pending check without asking or posting the action.
            await self.gate.finalize(cmd, Verdict("deny", "already typed" if typed_again else "repeated action"))
            timing.dispatched_t = self.clock.now()
            timing.extra["verdict"] = "deny"
            timing.extra["repeat_skipped"] = True
            timing.extra["ran_before"] = True  # the text is in from before: what comes after it is this guard's to judge
            if deleted_again:
                self._redeleted.append(cmd.as_written)
                why = "it was deleted already, and a second press would delete the next thing"
            elif typed_again:
                self._retyped.append(cmd.as_written)
                why = "the same step already ran, and its text is in"
            elif clicked_again:
                self._reclicked.append(cmd)
                if any(c.selected and c.same(hit[0] if hit else cmd) for c in self._clicks):
                    self._reselected.append(cmd)
                why = "that click already ran"
            elif made_again:
                self._remade.append(cmd.as_written)
                why = "it already ran, and the new item is open"
            elif opened_again:
                self._reopened.append(cmd.as_written)
                why = "that link is already open"
            else:
                self._repeat_blocked.append("type [redacted]" if cmd.verb in TEXT_VERBS else cmd.as_written)
                why = "the same action already ran in the last two turns"
            self.confirmed.append(f"{cmd.as_written} (skipped: {why})")
            self.print(f"  SKIPPED {cmd.raw}: repeated")
            self._log("repeat_skipped", line=cmd.raw)
            self._finish_timing(timing)
            return
        self._showed = True
        if cmd.verb == "inspect":
            self._inspected = True
        asked = cmd
        cmd = self._snap(cmd)
        if hit is not None:
            # Checked again: the gate judges the control the click lands on.
            if assessment is not None:
                assessment.cancel()
            cmd, el = hit
            context = f"Task: {self.task}\nRecent: {'; '.join(self.confirmed[-4:])}"
            held_then = (plan or {}).get("held", ())
            targets = {"targets": [el]} if el else {}
            assessment = asyncio.ensure_future(self.gate.assess(cmd, frame, context, held=held_then, **targets))
        if cmd.verb == "point":
            if assessment is not None:
                assessment.cancel()  # each line the pointer returns is gated on its own
            await self._point(cmd, timing, frame)
            return
        # A note belongs to the task at dispatch, even if the active task
        # changes while we wait for the client to accept the command. A CLI
        # run keeps its notes on its own task (note_task_id).
        note_task_id: int | None = None
        if cmd.verb == "note":
            if self.note_task_id is not None:
                note_task_id = self.note_task_id
            else:
                active = self.tasks.active()
                note_task_id = active.id if active else None
        if cmd.verb == "task":
            self._task_cmd(cmd)
        elif cmd.verb == "say":
            self.print(f'say: "{cmd.args["text"]}"')
            self.said.append(cmd.args["text"])
        elif cmd.verb in ("answer", "el_answer"):
            self.print(f"answer: {len(cmd.args['text'])} chars")
            self._answered = True
            self.answer = cmd.args["text"]
            self.said.append(cmd.args["text"])
        elif cmd.verb == "inspect":
            self._inspect(cmd, frame)
        elif cmd.verb == "done":
            self._done_summary = cmd.args["text"] or "done"

        if assessment is None:
            context = f"Task: {self.task}\nRecent: {'; '.join(self.confirmed[-4:])}"
            plan = self._plan(cmd)
            assessment = asyncio.ensure_future(self.gate.assess(cmd, frame, context, **plan))
        mouse = cmd.verb in ("hold", "release") and cmd.args.get("key") == "mouse"
        hold_at = self._hold_points.pop(id(cmd), None) if mouse and cmd.verb == "hold" else None
        held = set(self.gate.held)  # restored if a stop skips this line after finalize
        if mouse and cmd.verb == "hold" and hold_at is None:
            # With no known point, a refused release could not move back to
            # where the button went down: refuse the hold instead.
            assessment.cancel()
            verdict = Verdict("deny", "hold mouse needs a move or click first, so a refused release can let go safely")
            self.feedback.append(
                f"{cmd.as_written} refused: move the pointer to the start point first (move X Y), then hold mouse."
            )
        else:
            verdict = await self._finalize(cmd, await assessment)
        timing.extra["verdict"] = verdict.action
        if verdict.fast:
            timing.extra["risk_backend"] = verdict.backend
        if verdict.risk is not None:
            timing.extra["risk"] = round(verdict.risk, 3)
            timing.extra["risk_ms"] = round(verdict.decision_ms or 0, 1)
            timing.extra["risk_backend"] = verdict.backend
        if verdict.action == "deny":
            if cmd.verb in draw.ALL_DRAW_VERBS:
                self.draw_budget.release(cmd)
            timing.dispatched_t = self.clock.now()
            self.confirmed.append(f"{cmd.as_written} (denied: {verdict.reason})")
            self.print(f"  DENIED {cmd.raw}: {verdict.reason}")
            self._finish_timing(timing)
            lets_go = cmd.verb == "release" and (
                cmd.args.get("key") == "mouse" or (cmd.args.get("key") == "all" and self._held_at is not None)
            )
            if lets_go:
                await self._release_where_pressed(cmd, timing, frame)
            elif mouse and cmd.verb == "hold":
                self._planned_held.discard("mouse")  # the button never went down
            self._not_run(cmd)  # the planned focus never happened
            self._stop_on_refused(cmd, f"{cmd.verb} denied")  # after the let-go above, which a stop would skip
            return
        if self._stopping():
            # Stopped while the gate ran (a decider call, a confirmation):
            # a stopped run sends nothing more.
            self._skip_stopped(cmd, timing, held)
            return
        if cmd.verb in ("press", "type") and self._ran and self._ran[-1].verb == "open":
            if away := await self._comes_to_front():
                timing.extra["error"] = "app_not_in_front"
                self._not_run(cmd)
                self.confirmed.append(f"{cmd.as_written} (not run)")
                self.feedback.append(f"{cmd.as_written} did not run: {away}. Look at the new screenshot first.")
                return
        if placed and "x" in cmd.args and self._ran and self._ran[-1].verb == "scroll":
            cmd, frame = await self._come_to_rest(cmd, frame)
        if cmd.verb in CLICKS and not placed and await self._beside_the_app(cmd, frame):
            timing.extra["error"] = "outside_the_app"
            self._log("click_outside_app")
            self._not_run(cmd)
            self.confirmed.append(f"{cmd.as_written} (not run)")
            self.feedback.append(
                f"{cmd.as_written} did not run: that spot is outside the windows of the app in front, on something else that the "
                'user did not ask for. Click only inside the app in front. If the task needs another app, write open "App name" '
                "first. If what the user means is not on the screen, say so and write done."
            )
            return
        changes0 = getattr(self.ring, "changes", None)  # counted, not timed: see _settle
        seq0 = getattr(self.ring, "seq", None)
        shown0 = self.ring.latest(4) if cmd.verb in CLICKS else []
        landed_on: dict = {}
        if cmd.verb in CLICKS:
            self._title_before = (self.app_title() if self.app_title else "") or ""
        if cmd.verb in CLICKS and "x" in cmd.args:
            landed_on = hit[1] if hit is not None else await self._control_at(cmd, frame)
        res = await self.executor.execute(
            replace(cmd, args={**cmd.args, "ax_only": True}) if verdict.fast else cmd, frame
        )
        if res.error == STOPPED_BEFORE_SEND:
            self._skip_stopped(cmd, timing, held)  # the sink saw the stop before it posted
            return
        if verdict.fast and res.error and res.error.startswith(AX_FOCUS_FAILED):
            # The fast path assumed AX focus. The field refused it, and the
            # client did not fall back to a click or keys at the element's
            # centre (`ax_only`). Check the line the normal way (the decider,
            # and the user if it asks), then send it without the flag.
            self.print(f"  {cmd.raw}: AX focus failed, checking it the normal way")
            self._log("fast_path_fallback", line=cmd.raw)
            context = f"Task: {self.task}\nRecent: {'; '.join(self.confirmed[-4:])}"
            again = await self.gate.assess(cmd, frame, context, allow_fast=False, **(plan or {}))
            verdict = await self._finalize(cmd, again)
            timing.extra["verdict"] = verdict.action
            timing.extra["risk_backend"] = verdict.backend
            if verdict.risk is not None:
                timing.extra["risk"] = round(verdict.risk, 3)
            if verdict.action == "deny":
                res = ExecResult(cmd, error=f"denied: {verdict.reason}")
            elif self._stopping():
                self._skip_stopped(cmd, timing, held)  # stopped during the re-check: no re-send
                return
            else:
                res = await self.executor.execute(cmd, frame)
                if res.error == STOPPED_BEFORE_SEND:
                    self._skip_stopped(cmd, timing, held)
                    return
        timing.dispatched_t = res.posted_t if res.posted_t is not None else self.clock.now()
        if moves_focus(cmd):
            self._note_focus_moved()
        if mouse and res.error is None:
            self._held_at = hold_at if cmd.verb == "hold" else None
        elif cmd.verb == "release" and cmd.args.get("key") == "all" and res.error is None:
            self._held_at = None
        if cmd.verb in MUTATING:
            # The settle wait is for the last line sent, failed or not; the
            # no-change check is for the last line that succeeded (#263): its
            # post time, seq and change count always describe that one line.
            self._last_dispatch_t = timing.dispatched_t
            self._unseen = timing.dispatched_t if shows_nothing(cmd) and res.error is None else None
            self._last_dispatch_client_t = res.posted_client_t
            if res.error is None:
                self._deleted += self._is_delete(cmd)
                self._last_mutating_cmd, self._changes_at_mutation = cmd, changes0
                self._seq_at_mutation = seq0
                self._last_posted_client_t = res.posted_client_t
                if cmd.verb in TEXT_VERBS and changes0 is not None:
                    self._typed.append(Typed(cmd, self._turn_no, len(self._ran), changes0))
                    if self._created is not None and _long(cmd.args.get("text", "")) and carries(self.task):
                        self._carried = True  # the findings are in their new note: that was the task
                if creates(cmd, self.cfg.platform) and changes0 is not None:
                    self._created = Typed(cmd, self._turn_no, len(self._ran), changes0)
                if self._clicks and self._clicks[-1].after is None:
                    self._clicks[-1].after = [
                        f for f in self._shown_after(self._clicks[-1]) if f.t <= timing.dispatched_t
                    ]
                if cmd.verb in CLICKS and "x" in asked.args:
                    sent = timing.dispatched_t, res.posted_client_t
                    self._clicks.append(Clicked(asked, self._turn_no, len(self._ran), cmd, *sent, shown0, on=landed_on))
                self._ran.append(cmd)
                self._ran_changes.append(changes0 or 0)
        status = "ok" if res.error is None else f"error: {res.error}"
        if self.cfg.dry_run and res.events:
            status = "ok, simulated"
        if verdict.action == "confirm":
            status += ", would ask user" if self.cfg.dry_run else ""
        self.confirmed.append(f"{cmd.as_written} ({status})")
        self._report(cmd, res.events, verdict, timing)
        if cmd.verb == "note" and res.error is None:
            self.tasks.note_for(note_task_id, cmd.args["text"])
        if cmd.verb == "open" and res.error is None:
            if (link := link_key(cmd)) is not None:
                self._links[link] = self._turn_no
            # An address names a page, not the browser or mail app that shows it.
            # Also without https:// (19 December: keys waited for an app called
            # "imdb.com" to come in front of Orion, and the task ended).
            if link is not None:
                self._opened = None
            else:
                self._opened = res.opened_app or cmd.args["text"]
        if cmd.verb == "quit" and res.error is None:
            self._opened = None  # no longer expected in front
        if res.error:
            timing.extra["error"] = res.error
            self._not_run(cmd)
            if cmd.verb in CLICKS and "x" in cmd.args:
                self._missed.append((len(self._ran), cmd))
                self._aim_asked = False  # no field took that click: words alone are held back again
            if cmd.verb in draw.ALL_DRAW_VERBS:
                self.draw_budget.release(cmd)  # not on screen: its kept slot is free
            self.feedback.append(f"{cmd.as_written} failed: {res.error}")
            self._stop_on_refused(cmd, f"{cmd.verb} failed: {res.error}")
        self._finish_timing(timing)

    def _stop_on_refused(self, cmd: Command, why: str) -> None:
        # A release counts too: a declined `release mouse` lets go where the
        # button went down, not where the plan dropped it.
        if self.stops_on_refused_line and (cmd.verb in MUTATING or cmd.verb == "release"):
            self.killswitch.trigger(why)

    async def _point(self, cmd: Command, timing: ActionTiming, frame: Frame) -> None:
        """Hand one instruction to the pointer lane; gate and run each line it returns."""
        timing.extra["verdict"] = "allow"
        if self.pointer is None:
            timing.dispatched_t = self.clock.now()
            timing.extra["error"] = "no_pointer"
            self.confirmed.append(f"{cmd.raw} (error: no pointer lane)")
            self.feedback.append(
                "point is unavailable here: it needs TANTIS_POINTER and a client with a target app. "
                "Use click/move/scroll lines instead."
            )
            self._finish_timing(timing)
            return
        sub_index = 0

        async def dispatch(line: str) -> bool:
            nonlocal sub_index
            if self.killswitch.stopped or self.interrupted.is_set():
                return False
            f = self.ring.newest() or frame
            sub = parse_line(line, width=f.width, height=f.height)
            if not isinstance(sub, Command) or sub.verb == "point":
                return False
            sub_index += 1
            now = self.clock.now()
            t = ActionTiming(timing.turn, timing.index, f"{line}  [point {sub_index}]", f.t, now, now, now, now)
            self.print(f"  point -> {line}")
            try:
                await self._dispatch(sub, t, f)
            except Exception:
                # The pointer lane may swallow it (Dexter's sender does): a
                # line that raised is a failed line, so the run stops.
                if self.stops_on_refused_line:
                    self.killswitch.trigger(f"{line} inside {cmd.raw} failed with an error")
                raise
            last = self.timings[-1] if self.timings else None
            ok = last is t and t.extra.get("verdict") != "deny" and not t.extra.get("error")
            if not ok and self.stops_on_refused_line:
                self.killswitch.trigger(f"{line} inside {cmd.raw} was denied or failed")
            return ok

        instruction = cmd.args["text"]
        self.print(f"point: {instruction!r} -> {self.pointer.name}")
        result = await self.pointer.point(
            instruction,
            frames=self.ring,
            dispatch=dispatch,
            should_stop=lambda: self.killswitch.stopped or self.interrupted.is_set(),
            stop_after_press=self.cfg.dry_run,
        )
        timing.dispatched_t = self.clock.now()
        summary = result.summary()
        self.print(f"  {summary}")
        self.confirmed.append(f"{cmd.raw} ({summary})")
        if result.status not in ("done", "pressed"):
            self.feedback.append(f"{cmd.raw} ended: {result.status} {result.detail}".strip())
        if result.status in ("error", "stopped"):
            timing.extra["error"] = f"point_{result.status}"
        self._log(
            "point",
            instruction=instruction,
            status=result.status,
            detail=result.detail,
            steps=result.steps,
            step_ms=[round(v, 1) for v in result.step_ms],
            inference_ms=[round(v, 1) for v in result.inference_ms],
            setup_ms=round(result.setup_ms, 1),
            first_press_ms=result.first_press_ms,
            lines=result.lines,
        )
        self.last_point = result
        self._finish_timing(timing)

    def _report(self, cmd: Command, events: list[OSEvent], verdict: Verdict, timing: ActionTiming) -> None:
        gate = verdict.action
        if verdict.risk is not None:
            gate += f" risk={verdict.risk:.2f} ({verdict.backend}, {verdict.decision_ms:.0f} ms)"
        if verdict.fast or verdict.action == "confirm":
            gate += f" [{verdict.reason}]"
        evs = " ".join(e.describe() for e in events if e.kind != "sleep")
        if self.cfg.show_events and evs:
            prefix = "would post" if self.cfg.dry_run else "posted"
            self.print(f"  {prefix}: {evs}")
        self.print(f"  gate: {gate} | {timing.format()}")

    def _finish_timing(self, timing: ActionTiming) -> None:
        self.timings.append(timing)

    def _task_cmd(self, cmd: Command) -> None:
        op = cmd.args["op"]
        if op == "add":
            t = self.tasks.add(cmd.args["text"])
            if self.note_task_id is not None and t.status == "active":
                self.note_task_id = t.id
            self.feedback.append(f"task #{t.id} added ({t.status})")
        elif op == "activate":
            ok = self.tasks.activate(cmd.args["id"])
            if self.note_task_id is not None and ok:
                self.note_task_id = ok.id
            self.feedback.append(f"task #{cmd.args['id']} {'activated' if ok else 'not found'}")
        elif op == "done":
            ok = self.tasks.done(cmd.args["id"])
            self.feedback.append(f"task #{cmd.args['id']} {'done' if ok else 'not found'}")

    def _inspect(self, cmd: Command, frame: Frame) -> None:
        """Crop the region from the newest frame for the next turn, plus AX info."""
        from io import BytesIO

        from PIL import Image

        a = cmd.args
        left, top = max(0, a["x"]), max(0, a["y"])
        right, bottom = min(frame.width, a["x"] + a["w"]), min(frame.height, a["y"] + a["h"])
        if right <= left or bottom <= top:
            self.feedback.append("inspect failed: region outside the screenshot")
            return
        box = (left, top, right, bottom)
        try:
            img = Image.open(BytesIO(frame.jpeg))
            crop = img.crop(box)
            scale = min(4.0, 640 / max(crop.width, crop.height, 1))
            if scale > 1:
                crop = crop.resize((int(crop.width * scale), int(crop.height * scale)))
            buf = BytesIO()
            crop.convert("RGB").save(buf, "JPEG", quality=80)
            self.extra_images.append(
                Frame(jpeg=buf.getvalue(), width=crop.width, height=crop.height, t=frame.t, label=f"inspect {box}")
            )
        except Exception as exc:
            self.feedback.append(f"inspect failed: {exc}")
            return
        if self.ax_chain and frame.display is not None:
            # The right and bottom edges are exclusive. Mapping uses pixel centers.
            gx, gy = Mapping.for_frame(frame).to_global((left + right - 1) / 2, (top + bottom - 1) / 2)
            try:
                chain = self.ax_chain(gx, gy)
            except Exception:
                chain = []
            if chain:
                self.feedback.append(f"AX at inspect {box} center: " + " < ".join(e.label() for e in chain[:3]))

    # -------------------------------------------------------------- app watch
    async def _watch_app_response(self, timing: ActionTiming) -> None:
        if timing.dispatched_t is None:
            return
        f = await self.ring.wait_change_after(timing.dispatched_t, self.cfg.app_response_timeout_s)
        if f is not None:
            timing.app_response_t = f.t
            timing.extra["app_frame_seq"] = f.seq

    # ------------------------------------------------------------------- turn
    async def _turn(self, turn: int) -> tuple[int, bool]:
        """Run one planner turn. Returns (#commands, stopped_early)."""
        frames = self.ring.latest(self.cfg.frames_per_turn)
        if self.ahead is not None and turn == 1 and len(frames) == 1:
            frames = [self.ahead]  # read while the user was still speaking (brain/ahead.py)
        self.ahead = None
        frame = frames[-1]
        self.draw_budget.new_turn()
        # The element table read for this frame (the client sends it just
        # after the frame); none when the client sends no tables or its newest
        # one is for another frame size.
        self.table = await self.elements.wait_for(frame.seq, frame.width, frame.height) if self.elements else None
        # A new turn: lines that move focus have run, and client_focus() reads
        # their time against the client's reports instead.
        self._client_stale = False
        self._planned_held = set(self.gate.held)
        table = self.table
        if self._reading is not None:
            self._reading[1].cancel()
            self._reading = None
        await self._see_page()  # before the controls: the app answers one question at a time
        if self.controls is not None and table is None and not (self.cfg.dry_run or self.cfg.guide):
            self._reading = len(self._ran), asyncio.ensure_future(self.controls(frame))
            self._reading[1].add_done_callback(lambda t: t.cancelled() or t.exception())  # _controls_now reports it
        request_t = self.clock.now()
        obs_t = max(frame.t, frame.meta.get("verified_t", frame.t))
        # feedback clock: this request includes the frames that showed earlier effects
        for t in self.timings:
            if (
                t.app_response_t is not None
                and t.feedback_t is None
                and t.extra.get("app_frame_seq", 1 << 30) <= frame.seq
            ):
                t.feedback_t = request_t
        if self.extra_images:
            # The number of full screenshots is only known on this turn.
            zooms = ". ".join(
                f"Image {i} shows {crop.label}" for i, crop in enumerate(self.extra_images, len(frames) + 1)
            )
            self.feedback.append(
                f"Use image {len(frames)} for screen coordinates. "
                f"Zooms from the previous turn use pixel bounds (left, top, right, bottom). {zooms}."
            )
        await self._read_reply(frame)
        self._placed = self._measured = False
        if turn == 1:
            self._problem_shots = []
        if turn == 1 or self._exam is not None or self._sheet is not None:  # between two questions too
            frame = await self._tabs_aside(frame)
        self.stage_doing = ""
        written = (
            self._leave_password()
            or await self._skip_checked(frame)
            or self.video_question is not None and await self._about_video(frame, turn)  # nothing else is to read it
            or await self._work_apply(frame, turn)
            or await self._paper_step()
            or await self._product_step()
            or await self._work_form(frame, turn)
            or await self._work_sheet(frame, turn)
            or await self._work_exam(frame, turn)
            or await self._solve_shown(frame, turn)
            or await self._their_channel(frame, turn)
            or await self._write_comment(frame, turn)
            or await self._about_video(frame, turn)
            or await self._about_open_page(turn)
            or await self._open_site(frame, turn)
            or await self._find_chat(frame)
            or await self._arrived(frame)
            or await self._delete_comment(frame, turn)
            or await self._search_first(turn)
            or await self._show_video(frame)
            or await self._research(frame)
        )
        if not written:
            self.stage_doing = ""  # that job gave up: the commands of the model name themselves
        if written or self._result is not None:
            # The steps waited for pages: what is written is for the one that is there now.
            frame = self.ring.newest() or frame
            frames = [frame]
        else:
            await self._read_answer(frame)
        await self._check_chat(frame)
        written = written or await self._skip_in_video(frame) or (await self._write_text() if turn == 1 else "")
        if not written and turn > 1 and (self._hunt is None or self._hunt.stage == "over"):
            written = await self._opened_video()
        if not written:
            written = await self._find_video(turn) if turn == 1 or self._hunt else ""
            if self._hunt is not None and table is None and (newest := self.ring.newest()) is not None:
                frame = newest  # it waited for pages: the click, or the model, is for the one that is there now
                frames = [frame]
        if not written and (self._hunt is None or self._hunt.stage == "over"):
            written = await self._seek(frame)
        if turn == 1 and getattr(self.provider, "brief", False) and not self.cfg.guide and copies(self.task):
            if text := await text_to_copy(self.provider, frame, self.task):
                self._copied = text
                self.feedback.append(
                    f"The text to copy, as the screen shows it: {quote(text)}. Write down exactly that, not the user's version of it."
                )
        cursor_px = self._cursor_px(frame)
        a = self.tasks.get(self.note_task_id) if self.note_task_id is not None else self.tasks.active()
        self._hint_lost_text()
        parts = dict(
            task=self.task,
            frame=frame,
            turn=turn,
            max_turns=self.cfg.max_turns,
            held=self.executor.held.describe(),
            confirmed=self.confirmed,
            feedback=self.feedback,
            tasks_summary=self.tasks.summary(),
            notes=self.tasks.notes(a.id) if a and a.status != "done" else [],  # notes(None) includes every task
            transcript=self.transcript,
            cursor_px=cursor_px,
            page=page_line(self._page, self._page_before),
            hints=self.hints,
            dry_run=self.cfg.dry_run,
            space=self.space,
            elements=table.lines(self.space) if table else None,
            elements_truncated=bool(table and table.truncated),
            guide=self.cfg.guide,
            app_notes=self.app_notes.for_app(self.notes_app()) if self.app_notes else None,
        )
        if getattr(self.provider, "brief", False):
            # A small model copies its own last note ("the screenshot shows the
            # search results") and the step after it, and does not look at the
            # new picture. What ran is still in the list.
            parts["confirmed"] = [c for c in self.confirmed if not c.startswith("note ")]
            if self._sought:  # it would copy the scrolls that led there, too
                parts["confirmed"] = [c for c in parts["confirmed"] if not c.startswith("scroll ")]
            parts["notes"] = []
        context = build_context(**parts)
        # Private hints (the user's memory), per-app notes and the page's address reach the model but never the run log.
        logged = build_context(
            **{**parts, "hints": [h for h in self.hints if h not in self.private_hints], "app_notes": None, "page": ""}
        )
        self.feedback = []
        images = list(frames) + self.extra_images
        self.extra_images = []
        prompt = system_prompt(
            self.space,
            pointer=self.pointer is not None and not self.cfg.guide,
            elements=bool(table),
            guide=self.cfg.guide,
            platform=self.cfg.platform,
            language=self.cfg.language,
            app_client=self.cfg.app_client,
            draw=self.cfg.draw,
            draw_visible=self.cfg.draw_visible,
        )
        if (
            # The click model needs the names that the short prompt asks for.
            (getattr(self.provider, "brief", False) or (self.eyes and getattr(self.provider, "small_pictures", False)))
            and self.cfg.app_client
            and resolve_platform(self.cfg.platform) == "macos"
            and not (self.cfg.guide or table or self.pointer)
        ):
            thinks = getattr(self.provider, "think_off", True) is False
            if brief := brief_prompt(self.task, self.cfg.language, self.eyes is not None, thinks=thinks):
                prompt, context = brief, points_as_json(context)
        messages = [Message("system", prompt), Message("user", context)]
        self.print(
            f"turn {turn}: frame #{frame.seq} age {1000 * (request_t - obs_t):.0f} ms, "
            f"{frame.width}x{frame.height}, {len(frame.jpeg) // 1024} KB -> {self.provider.name}"
        )
        self._log(
            "turn",
            turn=turn,
            frame_seq=frame.seq,
            frame_t=frame.t,
            request_t=request_t,
            context=logged,
            elements=len(table) if table else 0,
        )

        parser = LineParser(width=frame.width, height=frame.height, space=self.space, elements=table if table else None)
        queue: asyncio.Queue = asyncio.Queue()
        n_cmds = 0
        watchers: list[asyncio.Task] = []

        async def dispatcher() -> None:
            # Clicks written again wait for the rest of the reply: alone they
            # are skipped, before a new step they may be its way there.
            waiting: list[tuple] = []
            before: Command | None = None  # the line before this one in the reply
            loops = 0
            while True:
                item = await queue.get()
                if item is None or item[0].verb == "done":
                    for old in waiting:
                        if old[0].verb in CLICKS:
                            self._skip_lines.append(old[0])
                            await self._dispatch(old[0], old[1], frame, old[2], old[3])
                        else:
                            old[2].cancel()  # a pause after a click that did not run
                    waiting.clear()
                    if item is None:
                        return
                    await run_line(item)
                    continue
                cmd, previous, before = item[0], before, item[0]
                if cmd.verb == "wait" and any(c is previous for c in self._skip_lines):
                    item[2].cancel()  # a pause after a click that did not run
                    continue
                again = self._clicks_again(cmd)
                if again == "loop":
                    self._skip_lines.append(cmd)
                    loops += 1
                    self._looping = loops >= CLICK_LOOPS
                elif again or waiting and cmd.verb == "wait":
                    waiting.append(item)
                    continue
                elif waiting and cmd.verb not in ("say", "note", "task", "answer"):
                    for old in waiting:
                        if old[0].verb in CLICKS and self._just_clicked(old[0]):
                            self._skip_lines.append(old[0])  # what it did still stands
                        await run_line(old)
                    waiting.clear()
                await run_line(item)

        async def run_line(item: tuple) -> None:
            nonlocal untyped
            cmd, timing, assessment, plan = item
            if self._hold is not None:
                await self._hold.wait()  # an overlapped step_done may still end the task
            if untyped and cmd.verb != "wait":
                untyped = False
                if is_return(cmd) and not self._stopping() and not self.refuses(cmd):
                    # 28 December: Return went into an empty Ask field, and an empty message was sent to Gemini.
                    assessment.cancel()
                    self._not_run(cmd)
                    timing.dispatched_t = self.clock.now()
                    timing.extra["repeat_skipped"] = True
                    self._no_return(cmd)
                    self._finish_timing(timing)
                    return
            ran = len(self._ran)
            await self._dispatch(cmd, timing, frame, assessment, plan)
            if cmd.verb in TEXT_VERBS:
                untyped = len(self._ran) == ran and not timing.extra.get("ran_before")
            if self.killswitch.stopped or timing.extra.get("skipped"):
                return  # the lines left in the queue are skipped as interrupted
            if cmd.verb in MUTATING and timing.extra.get("verdict") != "deny":
                self._turn_mutated = True
            if not self.cfg.dry_run and cmd.verb in MUTATING:
                w = asyncio.create_task(self._watch_app_response(timing))
                watchers.append(w)
                self._watchers.append(w)
                if self.cfg.pace == "careful" and self._held_at is None and self._last_dispatch_t is not None:
                    await self._wait_reaction()  # the next line waits for this one

        assessments = []
        disp_task = asyncio.create_task(dispatcher())
        replan_task = None
        replan = self.cfg.replan_check if self.cfg.replan_check is not None else not self.cfg.dry_run
        if replan and not self.cfg.guide:
            replan_task = asyncio.create_task(self._replan_watch(request_t))
        stream = (
            _written(written)
            if written
            else self.provider.stream(messages, images=images, max_tokens=self.cfg.max_tokens)
        )
        line_start: float | None = None
        stopped = False
        text_parts: list[str] = []
        unchecked = 0  # characters since the reply was last checked for a loop

        done_queued, n_acts, answered, worded = False, 0, False, False
        asks_person = False  # the page checks for a person: that is the user's to do
        same = SameLines(self.task, ASKS_MORE_CLICKS.search(self.task) is not None)  # the lines of this reply that only go round
        opened, blind = "", False  # what this reply opened; a later line was aimed at the screen before
        unread_text = untyped = False  # a `type` line that could not be read, or did not go in: its Return stays unpressed
        elsewhere = searched = False  # this reply left the page it was written for; its words were searched for by code

        def handle(parsed: list, now: float, ls: float | None) -> None:
            nonlocal n_cmds, n_acts, answered, worded, done_queued, opened, blind, asks_person, unread_text, elsewhere, searched
            # A line that the brain wrote itself had no model call: the clock of the last one is still there, and History said
            # of a form's steps that each had waited minutes for the model (28 December: 700 of 2424 steps "over 30 s").
            pt = None if written else getattr(self.provider, "timing", None)
            headers_t = _mono_to_session(self.clock, getattr(pt, "headers_at", None))
            if any(isinstance(p, Command) and p.verb == "done" for p in parsed) and not (n_acts or answered):
                parsed = [*self._answer_in("".join(text_parts)), *parsed]
            for p in parsed:
                if done_queued:
                    # `done` ends the turn: lines the model wrote after it never run.
                    self.print(f"ignored after done: {p.raw}")
                    self._log("after_done", turn=turn, raw=p.raw)
                    continue
                if isinstance(p, Rejected):
                    self.print(f"rejected: {p.raw!r} ({p.reason})")
                    self.feedback.append(f"rejected {p.raw!r}: {p.reason}")
                    self._log("rejected", raw=p.raw, reason=p.reason)
                    self._unread(p)
                    unread_text = unread_text or p.raw.split()[:1] in (["type"], ["el_type"])
                    blind = blind or getattr(self, "apply_on", False) is True  # what follows was meant for the field that was not clicked
                    continue
                if blind:
                    continue
                if unread_text and p.verb != "wait":
                    unread_text = False
                    if is_return(p):
                        self._no_return(p)
                        continue
                if (
                    p.verb in CLICKS | {"note", "say"}
                    and getattr(self.provider, "brief", False)
                    and ROBOT_CHECK.search(str(p.args.get("name") or p.args.get("text") or ""))
                    and not ROBOT_CHECK.search(self.task)
                ):
                    # 20 December, a test: it clicked its way through a picture
                    # puzzle that asks whether a person is there.
                    self.print(f"dropped {p.raw}: a check for a person")
                    self._log("robot_check", turn=turn)
                    p, asks_person = parse_line("say " + quote(ROBOT_WORDS)), True
                if p.verb not in REPLY_VERBS and not written and (times := same.too_often(p, self._in_text_field())):
                    blind = True
                    self.print(f"dropped {p.raw}: {times} times over")
                    self._log("same_line_loop", turn=turn, raw=p.raw, times=times)
                    self.feedback.append(f"{p.as_written} was written again and again, so the rest of your reply did not run. Look at the new screenshot and go on from there.")
                    continue
                if self._carried and p.verb not in REPLY_VERBS:
                    # 17 December: the summary was in a new note, and the model
                    # went back to the page and wrote a second one.
                    blind = True
                    self.print(f"dropped {p.raw}: the findings are written down already")
                    self._log("carried_again", turn=turn, raw=p.raw)
                    self.feedback.append(
                        f"{p.as_written} did not run: the summary is in its new note already, so the task is finished. "
                        'Reply with only done "summary saved in a new note".'
                    )
                    continue
                if (
                    p.verb not in REPLY_VERBS | {"open", "scroll"}
                    and not (p.verb in TEXT_VERBS | {"write"} and _long(p.args.get("text", "")))  # shown as the answer
                    and not written
                    and from_knowledge(self.task)
                    and not self.revising
                ):
                    # Reading a page is fine; nothing else on the Mac may change.
                    blind = True
                    self.print(f"dropped {p.raw}: the user asked only for words")
                    self._log("words_acted", turn=turn, raw=p.raw)
                    self.feedback.append(
                        f"{p.as_written} did not run: the user asked only for words, so nothing is to be clicked or typed. "
                        'Write answer "<the words they asked for>" and done "answered".'
                    )
                    continue
                to_chat = False
                said = str(p.args.get("text", "")).strip().lower().rstrip("?.! ")
                if (
                    chat_with(self.task)
                    and p.verb in TEXT_VERBS | {"write"}
                    and len(said) > 15
                    and said in self.task.lower()
                    and len(said) >= 0.8 * len(self.task.strip())
                ):
                    # 17 December: "Can you tell Taran that I'm testing something?" was typed as the message.
                    blind = True
                    self.print(f"dropped {p.raw}: that is the request, not the message")
                    self._log("typed_request", turn=turn, raw=p.raw)
                    self.feedback.append(
                        f"{p.as_written} did not run: that is the user's request to you. Type only the words for "
                        f"{chat_with(self.task)}, written as the user would say them to that person."
                    )
                    continue
                if (who := chat_with(self.task)) and not self._in_chat and not is_browser(self.frontmost_app()):
                    if p.verb in CLICKS | ELEMENT_VERBS and same_name(who, str(p.args)):
                        to_chat = not opened  # aimed at a list it has seen
                    elif self._sends_words(p, who):
                        # 17 December: "message Sarah" typed into the chat that
                        # was open (United Airlines) and sent it there.
                        blind = True
                        if p.verb in TEXT_VERBS | {"write"}:
                            self._held_message = self._reply or p.as_written
                        self.print(f"dropped {p.raw}: {who}'s conversation was not clicked")
                        self._log("chat_not_open", turn=turn, raw=p.raw, who=who)
                        self.feedback.append(
                            f"{p.as_written} did not run: nothing is typed or sent before {who}'s conversation is open. "
                            f"Find {who} in the list of conversations (or search for {who}) and click it, "
                            f'with label "{who}". Then type the message.'
                        )
                        continue
                if p.verb in TEXT_VERBS | {"write"} and deletes_comment(self.task):
                    # 19 December: "delete my comment" typed the comment once more.
                    blind = True
                    self.print(f"dropped {p.raw}: nothing is typed to delete a comment")
                    self._log("typed_to_delete", turn=turn, raw=p.raw)
                    self.feedback.append(
                        f"{p.as_written} did not run: the user wants a comment deleted, so nothing is typed. Move the pointer over "
                        'the comment, click the three dots at its right, then "Delete", then "Delete" in the window that asks.'
                    )
                    continue
                if p.verb not in REPLY_VERBS and is_chat(self.task) and not self.revising:
                    # Small talk: nothing on the Mac may change, whatever the model makes of it.
                    blind = True
                    self.print(f"dropped {p.raw}: the user is only talking")
                    self._log("chat_acted", turn=turn, raw=p.raw)
                    self.feedback.append(
                        "Nothing ran: the user is only talking to you, so nothing is to be done on the Mac. "
                        'Write answer "<your own short, friendly reply>" and done "replied".'
                    )
                    continue
                if (
                    p.verb == "open"
                    and link_key(p)
                    and not self._in_chat
                    and not self._reply
                    and not self._want
                    and getattr(self.provider, "brief", False)
                    and asks_us(self.task)
                    and (who := chat_with(self.task))
                ):
                    # 18 December: it searched for "3 good places to visit": the
                    # list of conversations cuts the message off.
                    blind = True
                    self._chat_looked = False  # it may be the open one
                    self.print(f"dropped {p.raw}: {who}'s message was not read")
                    self._log("message_not_read", turn=turn, raw=p.raw)
                    self.feedback.append(
                        f'{p.as_written} did not run: the list cuts {who}\'s message off. First open "Messages" and click '
                        f'{who} in the list on the left, with label "{who}", and read the whole message.'
                    )
                    continue
                if (
                    opened
                    and not self._in_chat
                    and (who := chat_with(self.task))
                    and (
                        p.verb in CLICKS
                        and same_name(who, str(p.args))
                        or self._sends_words(p, who)
                        or p.verb == "done"
                    )
                ):
                    # Back from the page with the facts, and their conversation
                    # was never seen open: the message waits until it is.
                    if p.verb in TEXT_VERBS | {"write"}:
                        self._held_message = self._reply or p.as_written
                    self.print(f"held {p.raw}: {who}'s conversation was not seen open")
                    self._log("message_held", turn=turn, raw=p.raw)
                    continue
                if opened and self._in_chat and p.verb in CLICKS and same_name(chat_with(self.task), str(p.args)):
                    # Back in Messages the person's conversation is still the
                    # open one. The message after this click has the facts in
                    # it, and the page they came from is gone.
                    self.print(f"dropped {p.raw}: that conversation is open already")
                    self._log("chat_still_open", turn=turn, raw=p.raw)
                    continue
                if (
                    p.verb == "open"
                    and looks_up(self.task)
                    and getattr(self.provider, "brief", False)
                    and link_key(p)
                    and self._sources is None  # "a few websites": code opens them, each once
                    and (len(self._links) >= MAX_SEARCHES or link_key(p) in self._links)
                ):
                    # 18 December: one search after another for the numbers of
                    # an earlier, wrong answer, with the right ones on the page.
                    blind = True
                    self.print(f"dropped {p.raw}: enough pages opened")
                    self._log("enough_searches", turn=turn, raw=p.raw)
                    self.feedback.append(
                        f"{p.as_written} did not run: you have searched enough. Answer now from what the page in the "
                        'screenshot says, with its names and numbers: answer "..." and done "answered". Say so if a part is not there.'
                    )
                    continue
                if opened and (p.verb in BLIND_VERBS or p.verb == "hold" and p.args.get("key") == "mouse"):
                    # The model has not seen what opened: its point is a place
                    # on the old screen, and what follows counts on the click.
                    blind = True
                    self.print(f"dropped {p.raw}: aimed before the app opened")
                    self._log("blind_after_open", turn=turn, raw=p.raw)
                    self.feedback.append(
                        f"{opened} ran: do not open it again. {p.as_written} and the lines after it did not run, "
                        "because you wrote them before seeing what opened. Continue from this new screenshot."
                    )
                    continue
                if not n_acts and not written and self._types_shortcuts(p):
                    blind = True
                    self.print(f"dropped {p.raw}: the keys go to the page")
                    self._log("typed_at_page", turn=turn)
                    self.feedback.append(
                        f"Nothing was typed: no text field has the cursor, and on this page letters are shortcuts and the space bar scrolls. "
                        f"Click the field first, then in the same reply write {p.as_written}"
                    )
                    continue
                if not n_acts and not written and self._unaimed_search(p):
                    blind = True
                    self.print(f"dropped {p.raw}: no field was clicked")
                    self.feedback.append(
                        "Nothing was typed: no text field was clicked, or old words are still in it. Write these three lines in one "
                        f"reply: click the search field, {p.as_written}, press return"
                    )
                    continue
                if (
                    getattr(self.provider, "describes", False) and not written and p.verb in BLIND_VERBS and wants_answer(self.task)
                    and not asks_to_act(self.task)
                ):  # fmt: skip
                    # 21 December: gpt-oss, which sees no picture, clicked at round spots for five minutes.
                    blind = True
                    self.print(f"dropped {p.raw}: this model cannot see where")
                    self._log("solver_acted", turn=turn, raw=p.raw)
                    self.feedback.append(
                        f"{p.as_written} did not run: the user wants the answer in words, and you cannot see the screen. "
                        'Work it out from the text above and reply with only answer "<the answer>" and done "answered".'
                    )
                    continue
                if searched and is_return(p):
                    self.print(f"dropped {p.raw}: the results are open already")
                    continue
                there = False
                if not written and not elsewhere and (page := self._typed_search(p) or self._typed_into_another_app(p)):
                    # 28 December, 23:11, "find me an ARRI microfiber cloth": its click missed the box, the words went nowhere, and
                    # it waited for results until it said that it had found the thing.
                    self.print(f"  {p.raw} -> its results")
                    self._log("typed_search", turn=turn)
                    p, searched, there = replace(parse_line("open " + quote(page)), index=p.index), True, True
                elsewhere = elsewhere or p.verb == "open" or p.verb == "press" and bool({"cmd", "control"} & set(p.args.get("keys", [])))
                n_acts += p.verb in MUTATING
                # An answer without its code is not the whole of it yet, see plain_answer.
                worded = worded or p.verb in ("answer", "say")
                answered = answered or p.verb == "say" or p.verb == "answer" and "```" in p.args["text"]
                p = without_placeholder(self._results_at_once(self._whole_field(self._over_the_page(p, frame))))
                if p.verb == "open" and link_key(p) and (where := browser_named(self.task) or self._browser_in_front()):
                    # 17 December: "open youtube.com on Zen" went to the default
                    # browser ten times; the model watched Zen and never saw it.
                    p = replace(p, args={**p.args, "browser": where})
                if not there:  # else typed on the front page of an engine: that one is in front
                    p = self._in_their_engine(p)
                if p.verb == "open" and not (self.cfg.dry_run or self.cfg.guide):
                    opened = p.as_written
                p.by_model = not written
                n_cmds += 1
                t = ActionTiming(
                    turn=turn,
                    index=n_cmds,
                    command=p.raw,
                    frame_t=obs_t,
                    request_t=request_t,
                    headers_t=headers_t,
                    line_start_t=ls if ls is not None else now,
                    line_done_t=now,
                )
                self.print(f"cmd {turn}.{n_cmds}  {p.raw}")
                context = f"Task: {self.task}\nRecent: {'; '.join(self.confirmed[-4:])}"
                plan = self._plan(p)
                assessment = asyncio.create_task(self.gate.assess(p, frame, context, **plan))
                assessments.append(assessment)
                queue.put_nowait((p, t, assessment, plan))
                if p.verb == "done":
                    done_queued = True
                if asks_person:
                    blind = True
                if to_chat:
                    # Nothing is written for a conversation nobody has seen
                    # open: the click may miss, and their own message may say
                    # what they want (18 December: "Sure, I'll help").
                    self._chat_clicked = blind = True
                    self.feedback.append(
                        f"You clicked {who}'s conversation. Read their last message if the task needs it, then go on from this new screenshot."
                    )

        guard = StreamGuard()
        try:
            async for raw_chunk in stream:
                now = self.clock.now()
                if self.killswitch.stopped or self.interrupted.is_set():
                    stopped = True
                    break
                if blind:
                    stopped = True
                    break
                if self._looping:
                    self.print("reply repeats the same clicks; stopping this turn")
                    self._log("click_loop", turn=turn)
                    stopped = True
                    break
                # Each part of the reply once, in order: a repeated or
                # reordered chunk, or a retried reply, never runs a line twice.
                chunk = guard.feed(raw_chunk)
                if guard.diverged is not None:
                    self.print(f"reply not trusted: {guard.diverged}; stopping this turn")
                    self._log("stream_diverged", turn=turn, why=guard.diverged)
                    self.feedback.append(
                        "Your reply started over with different lines after some had already run. "
                        "Look at the new screenshot and plan from there."
                    )
                    stopped = True
                    break
                if not chunk:
                    continue
                text_parts.append(chunk)
                unchecked += len(chunk)
                if line_start is None and chunk.strip():
                    line_start = now
                if "\n" in chunk:
                    parsed = parser.feed(chunk)
                    handle(parsed, now, line_start)
                    line_start = now if parser.buffer.strip() else None
                else:
                    parser.feed(chunk)
                if not self._wordless and parser.open_note > NOTE_CHARS and self._wants_words():
                    self.print("the answer goes into a note; asking for it")
                    self._ask_for_words(turn)
                    stopped = True
                    break
                if unchecked >= 40 and parser.writing and not ASKS_REPEATS.search(self.task):
                    unchecked = 0
                    if again := looping("".join(text_parts[-LOOP_TAIL:])):
                        self.print("reply repeats itself; stopping this turn")
                        self._log("reply_loop", turn=turn, chars=again)
                        parser.drop_tail(again)
                        handle(parser.flush(), self.clock.now(), line_start)
                        stopped = True
                        break
            else:
                if guard.missing:
                    # A gap that was never filled: the lines after it never run.
                    self.print(f"reply incomplete: {guard.missing} chunk(s) arrived after a gap that never filled")
                    self._log("stream_gap", turn=turn, waiting=guard.missing)
                    self.feedback.append("Part of your reply was lost in transit; the lines after it did not run.")
                else:
                    handle(parser.flush(), self.clock.now(), line_start)
                    if not (done_queued or n_acts or answered):
                        handle(self._answer_in("".join(text_parts)), self.clock.now(), line_start)
                    reply = "".join(text_parts)
                    if len(reply) > LONG_REPLY and not (done_queued or n_acts or worded) and self._wants_words():
                        # Cut off at the length limit with nothing to show for
                        # it. The same again took two minutes, four times over.
                        if not self._wordless:
                            self._ask_for_words(turn)
                        elif shown := words_as_answer(reply):
                            handle([shown], self.clock.now(), line_start)
            queue.put_nowait(None)
            await disp_task
        except (asyncio.CancelledError, Exception) as exc:
            if isinstance(exc, Exception):
                # The dispatcher re-raises its own failures here too; only the
                # stream's are the model's.
                failed = disp_task.done() and not disp_task.cancelled() and disp_task.exception() is exc
                self._model_failed = not failed
                detail = error_text(exc, limit=500)
                self.print(f"provider error: {detail[:300]}")
                self._log("provider_error", error=detail)
            children = [disp_task, *assessments, *watchers]
            for child in children:
                child.cancel()
            await asyncio.gather(*children, return_exceptions=True)
            stopped = True  # close the model stream below
            raise
        finally:
            if replan_task:
                replan_task.cancel()
            aclose = getattr(stream, "aclose", None)
            if stopped and aclose:
                try:
                    await aclose()
                except Exception:
                    pass
        pt = getattr(self.provider, "timing", None)
        ttft = None
        if pt is not None and pt.first_token_at is not None:
            ttft = (pt.first_token_at - pt.request_start) * 1000
        self._log(
            "turn_done",
            turn=turn,
            commands=n_cmds,
            text="".join(text_parts),
            prose=parser.prose[-5:],
            ttft_ms=ttft,
            input_tokens=getattr(pt, "input_tokens", None),
            output_tokens=getattr(pt, "output_tokens", None),
            repeated_chunks=guard.repeats,
            reordered_chunks=guard.reordered,
            restarts=guard.restarts,
        )
        if n_cmds == 0 and not blind:
            self.feedback.append("Your last reply had no valid command lines. Reply with commands only.")
            if parser.prose:
                self.print(f"model prose (ignored): {parser.prose[-1][:160]!r}")
        # App-response watchers keep running into the next turn: they only
        # fill in clocks, and the loop waits for the screen to react itself.
        # The dispatcher may have stopped after the provider's last chunk.
        return n_cmds, stopped or self.killswitch.stopped

    def _asked(self) -> bool:
        """This turn said something and did nothing else: no action, no wait,
        no pointing or inspecting, no done."""
        return "say" in self._turn_verbs and self._turn_verbs <= {"say", "note", "task"}

    _password_left = False  # the model wanted to type a password: the task ends by saying that it is theirs

    async def _into_password(self, cmd: Command, frame: Frame) -> bool:
        """Letters of the model's own for a password field. The script of an application never types one."""
        if self._script is not None or cmd.verb not in ("type", "press"):
            return False
        keys = cmd.args.get("keys") if cmd.verb == "press" else None
        if keys is not None and not (len(keys) > 1 and all(len(k) == 1 for k in keys)):
            return False
        if keys is None and dictated(self.task, str(cmd.args.get("text", ""))):
            return False
        last = next((c for c in reversed(self._ran) if c.verb in CLICKS and "x" in c.args), None)
        controls = await self._controls_now(frame) or [] if last is not None else []
        return password_box(self.resting_focus(), (last.args["x"], last.args["y"]) if last else None, str(last.args.get("name") or "") if last else "", controls)

    def _leave_password(self) -> str:
        if not self._password_left:
            return ""
        return f'answer {quote(LEFT_TO_YOU)}\ndone "The password is yours"'

    def _ruled_out(self, cmd: Command, control: dict) -> str | None:
        """What the user said not to do, when this click or key would do it."""
        if cmd.verb in CLICKS:
            names = [cmd.args.get("name"), *(control.get(k) for k in ("title", "label", "help"))]
            return forbidden(self.task, [n for n in names if isinstance(n, str)])
        if cmd.verb != "press":
            return None
        keys, app = set(cmd.args["keys"]), self.frontmost_app()
        return forbidden(self.task, [], keys) or return_sends(self.task, keys, self.resting_focus(), app, is_browser(app))

    def _made_up(self, cmd: Command, controls: list[dict] | None) -> str:
        """The model types a name, a phone number or the like of the user into a form, and they never gave it.
        22 December, a made-up job page: "John", "Doe"."""
        # The script of an application types only what the user wrote down, also in my-jobs.txt, which is not in `form_details`.
        # 25 December, 18:44: "Harbor Film Club" was no company of theirs, so the box stayed empty.
        if self._form is not None or self._script is not None or cmd.verb != "type" or self.form_details is None or not getattr(self.provider, "brief", False):
            return ""
        last = next((c for c in reversed(self._ran) if c.verb in CLICKS and "x" in c.args), None)
        if last is None or not controls:
            return ""
        box = next((el for el in controls if el.get("role") in TEXT_ROLES and covers(el, last.args["x"], last.args["y"])), None)
        if box is None:
            return ""
        label = next((str(box[k]) for k in ("label", "title", "placeholder") if box.get(k)), "")
        said = " ".join([self.task, *(q for q in self.hints if "EARLIER" in q)])
        text = str(cmd.args.get("text", ""))
        frame = self.ring.newest()
        if frame is not None and (f := next((f for f in read_fields(controls, frame.width, frame.height) if f.el is box or _spot(f.el) == _spot(box)), None)):
            # 22 December: "06" in a box called MM, which was the month of "Earliest start date".
            label = f.asks.split("|")[0].strip() or f.whole or f.label
        return details.clean_label(label).lower() if details.not_theirs(label, text, said, self.form_details) else ""

    def _unasked(self, cmd: Command, control: dict) -> str:
        """What this click would do that nobody asked for. Only what a model
        wrote: the user's own "click" has no model behind it."""
        if cmd.verb in CLICKS and getattr(self.provider, "brief", False) and _HOW_DO_I.match(self.task):
            return "do it, only how it is done"  # 29 December: "what do I press to send this?", and it pressed Send
        if cmd.verb == "type" and not is_browser(self.frontmost_app()) and page_asks.asked(self.task) is not None and not any(
            c.verb == "press" and set(c.args.get("keys") or ()) >= {"cmd"} for c in self._ran[-3:]
        ):  # 29 December: asked who the last keeper was, it typed the name into the document that says so
            return "write in it"
        if cmd.verb not in CLICKS or not getattr(self.provider, "brief", False):
            return ""
        return unasked(self.task, str(cmd.args.get("name") or ""), control or {}, self._page)

    async def _sends_unasked(self, cmd: Command, control: dict, frame: Frame) -> str:
        """What a click or Return of the model would send, hand in or pay for, and the user's words do not ask for it.
        Confirmations can be off, so this does not wait for the gate."""
        if not getattr(self.provider, "brief", False):
            return ""
        if cmd.verb in CLICKS:
            x, y = cmd.args.get("x"), cmd.args.get("y")
            under = []
            if x is not None and not control:
                under = [el for el in await self._controls_now(frame) or [] if el.get("role") in ("AXButton", "AXLink", "AXMenuItem") and covers(el, x, y)]
            names = [cards.name_of({**el, "value": ""}) for el in ([control] if control else under)] + [str(cmd.args.get("name") or "")]
            if not (names := [n for n in names if n and ends_it(n)]):
                return ""
            controls = await self._controls_now(frame) or []
            return next((what for n in names if (what := sends_unasked(self.task, n, controls, self._page, self.form_waits))), "")
        if cmd.verb in {"press", "key"} and self._sends_words(cmd, ""):  # Return in a box of a form sends the form
            last = next((c for c in reversed(self._ran) if c.verb in CLICKS and "x" in c.args), None)
            controls = await self._controls_now(frame) or []
            box = last and next((el for el in controls if el.get("role") in ("AXTextField", "AXIncrementor") and covers(el, last.args["x"], last.args["y"])), None)
            if box and not re.search(r"\bsearch", f"{cards.name_of(box)} {box.get('placeholder') or ''}", re.I):
                return sends_unasked(self.task, "submit", controls, self._page, self.form_waits)
        return ""

    @staticmethod
    def _sends_words(p: Command, who: str) -> bool:
        """Typing a message, or Return: either may send it to whoever's chat is open.
        Typing the person's name (into Search) is how to find them."""
        if p.verb in TEXT_VERBS | {"write", "paste"}:
            return who.lower() not in str(p.args.get("text", "")).lower() or len(p.args.get("text", "")) > 40
        keys = p.args.get("keys") or [p.args.get("key", "")]
        return p.verb in {"press", "key"} and any(str(k).lower() in {"return", "enter"} for k in keys)

    def _repeats(self, cmd: Command) -> bool:
        """Record an action line; True when it should not run: the last two
        turns ran these same actions and this turn is starting a third copy."""
        i = len(self._turn_actions)
        self._turn_actions.append(cmd.as_written)
        return self._repeat_streak >= 1 and self._turn_actions == self._prev_actions[: i + 1]

    def _types_again(self, cmd: Command) -> bool:
        """True for text an earlier turn already put in: the screen changed
        since, and nothing ran in between but that turn's own lines (the click
        into the field, a Return). Small models write the whole step again
        instead of `done`, and typing always changes the screen, so `_repeats`
        never sees it. The lines that went with the text are skipped with it.

        As many copies as the user asked for, two in one reply, the next
        field, and a retry after typing that changed nothing all run. So does
        text that went in before the click into its field worked, the second
        time the model asks for it (see _typed_early)."""
        if self._retyped and cmd.as_written in self._prev_actions:
            return True
        if cmd.verb not in TEXT_VERBS:
            return False
        text = cmd.args.get("text", "")
        if _long(text):
            # A paragraph counts wherever it went in, alone or inside a longer text.
            same = [t for t in self._typed if t.cmd.verb == cmd.verb and text.strip() in t.text]
        else:
            same = [t for t in self._typed if t.cmd.as_written == cmd.as_written]
        same = [t for t in same if not any(t is lost for lost in self._lost)]
        if not same or len(same) * copies_in(text) < copies_asked(self.task):
            return False
        if not self._still_there(same[-1], _long(text)):
            return False
        if self._typed_early(same[-1]):
            if cmd.as_written in self._typed_too_early:
                return False  # told, and it still wants it
            self._typed_too_early.append(cmd.as_written)
        return True

    def _hint_lost_text(self) -> None:
        """Text of the last turn changed nothing on the screen, and the app
        says that what has the keyboard is no text field. A model takes its
        own `type` line for done, so it is told."""
        focus = self.client_focus()
        if not focus or focus.get("role") in TEXT_ROLES:
            return
        now = getattr(self.ring, "changes", None)
        lost = [t for t in self._typed if t.turn == self._turn_no - 1 and now is not None and t.changes >= now]
        if not lost or any(t is lost[0] for t in self._lost):
            return
        self._lost += lost
        self.feedback.append(
            f"This text went nowhere, because no text field had the cursor: {'; '.join(t.cmd.as_written for t in lost)}. "
            "Click the right field first, then type it again."
        )
        self._log("lost_text", lines=len(lost))

    def _typed_early(self, typed: Typed) -> bool:
        """A click failed, `typed` went in all the same, and only then did that
        click work: the text may have gone somewhere else."""
        later = [c for c in self._ran[typed.place + 1 :] if c.verb in CLICKS and "x" in c.args]
        return any(
            place <= typed.place
            and any(same_click(c, missed) for c in later)
            and not any(
                c.verb in CLICKS and "x" in c.args and same_click(c, missed) for c in self._ran[place : typed.place]
            )
            for place, missed in self._missed
        )

    def _clicks_again(self, cmd: Command, landed: bool = False) -> str:
        """Is this click one that already ran, with only clicks and pauses since?
        "loop": written again in the same reply, which shows the model nothing
        new. "again": an earlier turn ran it and the screen changed after it.
        A small model clicks a button, sees the result, and clicks it again;
        a second press of Archive or of a switch does harm. "": run it.

        Next in a setup, or + on a counter, looks the same on screen, so an
        "again" click is skipped once, with the reason; written again after
        that, it runs for the rest of the task."""
        if cmd.verb not in CLICKS or "x" not in cmd.args or self.cfg.dry_run or self.cfg.guide:
            return ""
        near = [
            c for c in self._clicks if c.turn < self._turn_no and (near_click(c.cmd, cmd) or near_click(c.landed, cmd))
        ]
        drifting = any(not same_click(c.cmd, near[0].cmd) for c in near)  # exact copies: the rules below
        if len(near) >= NEAR_TRIES and drifting and self._repeat_streak == 0 and not ASKS_MORE_CLICKS.search(self.task):
            # 17 December: six clicks within 22 px on a Wikipedia page, each a
            # few pixels from the last, so never "the same" one.
            return "again"
        copies = [c for c in self._clicks if c.same(cmd)]
        if self.eyes is not None and not landed and (name := cmd.args.get("name")):
            # Where it goes is up to the click model: another name is another
            # control, though the planner wrote the old place.
            copies = [c for c in copies if c.cmd.args.get("name") == name]
        if not copies or ASKS_MORE_CLICKS.search(self.task):
            return ""
        last = copies[-1]
        if any(c.verb not in CLICKS for c in self._ran[last.place + 1 :]):
            return ""
        if last.turn == self._turn_no:
            if self._placed:
                return ""  # code wrote both: one to bring a window forward, one into it
            if sum(c.turn == self._turn_no for c in copies) >= SOME_COPIES:
                return "loop"
            return "" if ASKS_STEPS.search(self.task) else "loop"
        if last.once(self.task) and self._worked(last):
            return "again"
        if any(same_click(c, cmd) for c in self._click_meant):
            return ""
        if not self._worked(last):
            # One more try is fine. A third is not; _repeats ends the run when
            # whole turns repeat, this holds when other clicks go in between.
            return "again" if self._repeat_streak == 0 and self._dead(cmd) else ""
        if any(same_click(c, cmd) for c in self._prev_reclicked):
            self._click_meant.append(cmd)  # told, and it still wants it
            return ""
        return "again"

    def _worked(self, click: Clicked) -> bool:
        """The screen changed between this click and the next line that ran."""
        after = self._ran_changes[click.place + 1 :]
        now = after[0] if after else getattr(self.ring, "changes", 0)
        if click.selected:
            return True
        if now <= self._ran_changes[click.place]:
            return False
        at = click.landed.args
        shown = click.after if click.after is not None else self._shown_after(click)
        return changed(click.before, shown, at["x"], at["y"]) is not False

    def _shown_after(self, click: Clicked) -> list[Frame]:
        return [f for f in self.ring.latest(8) if shows_after(f, click.t, click.client_t)][-4:]

    async def _click_effect(self) -> bool | None:
        """After a turn that ended with a click: whether it did something.
        Waits a moment for it, and asks the app whether what was clicked is
        selected now. None: the last line was no click."""
        click = self._clicks[-1] if self._clicks else None
        if click is None or click.place != len(self._ran) - 1 or click.after is not None:
            return None
        end = self.clock.now() + EFFECT_S
        while not (did := self._worked(click)) and not self._stopping() and (left := end - self.clock.now()) > 0:
            if click.before and changed(click.before, click.before, 0, 0) is None:
                return None  # no pictures to compare
            newest = self.ring.newest()
            seq = newest.seq if newest else 0
            await self.ring.wait_for(lambda f, seq=seq: f.seq > seq, left)
        if click.landed.verb != "click" or self.cfg.guide:
            return did
        try:
            async with asyncio.timeout(SELECTED_S):
                if self.table is None and self.controls is not None and (frame := self.ring.newest()) is not None:
                    el = selected_at(await self.controls(frame), click.landed.args["x"], click.landed.args["y"])
                    click.selected = (name_of(el) or "it") if el else ""
        except Exception:
            pass  # a slow app: the pictures have to do
        if click.selected:
            what = "it" if click.selected == "it" else f'"{click.selected[:60]}"'
            self.feedback.append(
                f"{click.cmd.as_written} worked: the app says {what} is selected now. Do not click it again. If that "
                'was the whole task, reply with only done "summary".'
            )
        return did or bool(click.selected)

    def _selected_all(self) -> str | None:
        """What to say when the task was to open or select one thing, and the
        app says it is selected: no model turn is needed to see that."""
        last = self._clicks[-1] if self._clicks else None
        if last is None or not last.selected or last.turn != self._turn_no or last.place != len(self._ran) - 1:
            return None
        app = f"{self._opened or ''} {self.frontmost_app() or ''}"
        return f"{last.selected} is selected" if only_selects(self.task, last.selected, app) else None

    def _selects_again(self, cmd: Command, controls: list[dict] | None) -> bool:
        """A click on what an earlier click selected and is selected still. In
        a list that starts renaming, so it never runs, however often it is written."""
        if cmd.verb != "click" or cmd.args.get("button", "left") != "left" or cmd.args.get("count", 1) != 1:
            return False
        before = [c for c in self._clicks if c.same(cmd)]
        if not before or any(c.verb not in CLICKS for c in self._ran[before[-1].place + 1 :]):
            return False
        return selected_at(controls, cmd.args["x"], cmd.args["y"]) is not None

    def _after_reselect(self, result: RunResult) -> bool:
        """True when a second turn in a row only clicked what is selected."""
        self._reselect_turns += 1
        if self._reselect_turns < 2:
            return False
        result.status = "unverified"
        result.error = "the click worked, and the model only tried to make it again"
        return True

    def _dead(self, cmd: Command) -> bool:
        """The last two clicks on this spot changed nothing."""
        copies = [c for c in self._clicks if same_click(c.cmd, cmd)][-2:]
        return len(copies) == 2 and not any(self._worked(c) for c in copies)

    def _just_clicked(self, cmd: Command) -> bool:
        """The last line that ran is this same click."""
        return bool(self._clicks) and (
            self._clicks[-1].place == len(self._ran) - 1 and same_click(self._clicks[-1].cmd, cmd)
        )

    def _hint_reclicked(self) -> None:
        missed = [c for c in self._reclicked if any(same_click(d, c) for d in self._dead_spots)]
        dead = [c for c in self._reclicked if c not in missed and self._dead(c)]
        worked = [c for c in self._reclicked if c not in dead and c not in missed]
        once = [c for c in worked if any(d.same(c) and d.once(self.task) and self._worked(d) for d in self._clicks)]
        worked = [c for c in worked if c not in once]
        if once:
            self.feedback.append(
                f"Already pressed, and it worked: {'; '.join(dict.fromkeys(c.as_written for c in once))}. It is not "
                "pressed a second time, because that would undo it or do it to the next thing. That part of the task is "
                'finished. If nothing else is left, reply with only done "summary".'
            )
        if missed:
            self.feedback.append(
                f"Not clicked again: {'; '.join(dict.fromkeys(c.as_written for c in missed))}. A click there did "
                "nothing, so that is not where the control is. Find it in the new screenshot and click another "
                "spot, or use the keyboard."
            )
        if dead:
            self.feedback.append(
                f"Not clicked a third time: {'; '.join(dict.fromkeys(c.as_written for c in dead))}. It changed nothing "
                'twice. If the task is finished, reply with only done "summary". Otherwise try another way.'
            )
        if worked:
            self.feedback.append(
                f"Already clicked, and not clicked again: {'; '.join(dict.fromkeys(c.as_written for c in worked))}. "
                'It ran before. If the task is finished, reply with only done "summary". Otherwise write the next '
                "step. Only if the task really needs a second press of the same button, write that click again and "
                "it will run."
            )

    def _is_delete(self, cmd: Command) -> bool:
        focus = self.client_focus()
        return deletes(cmd, self.gate.held_keys(), focus.get("role") in TEXT_ROLES if focus else None)

    def _deletes_again(self, cmd: Command) -> bool:
        """True for one delete more than was asked for. After a delete, Finder
        and Mail select the next thing, so a model that writes its last step
        again deletes that too: "delete the highlighted file" pressed
        cmd+delete four times (19 December). Never run, however often it is
        written, and also with confirmations off."""
        return self._deleted > 0 and self._is_delete(cmd) and self._deleted >= deletes_asked(self.task)

    def _after_redelete(self, result: RunResult) -> bool:
        """After a turn that wanted to delete again. True when it did nothing
        else: the run ends there."""
        if len(self._redeleted) == len(self._turn_actions):
            result.status = "unverified"
            result.error = "it was deleted once, and the model only tried to delete again"
            return True
        self._prev_actions = list(self._turn_actions)
        self.feedback.append(
            f"{self._redeleted[-1]} already ran, and it deleted what the user meant. It is not pressed again, because "
            'it would delete the next thing. If nothing else is left to do, reply with only done "summary".'
        )
        return False

    def _creates_again(self, cmd: Command) -> bool:
        """True for the cmd+n or cmd+t an earlier turn already pressed: the
        screen changed since, nothing but opening an app ran after it, and the
        user did not ask for more than one. Each press changes the screen a
        little, so `_repeats` never sees it. After other work a second item is
        often meant (a note for milk, a note for eggs), unless the user named
        one item and this turn is writing the last one again from its start."""
        made = self._created
        if made is None or made.turn == self._turn_no or not creates(cmd, self.cfg.platform):
            return False
        before = {c.as_written for c in self._ran[: made.place]}
        rewritten = self._turn_actions == self._prev_actions[: len(self._turn_actions)] and one_item(self.task)
        return (
            set(cmd.args["keys"]) == set(made.cmd.args["keys"])
            and getattr(self.ring, "changes", made.changes) > made.changes
            and all(
                c.verb == "open" and c.as_written in before or rewritten and c.as_written in self._prev_actions
                for c in self._ran[made.place + 1 :]
            )
            and not several_items(self.task)
        )

    def _after_remake(self, result: RunResult) -> bool:
        """After a turn that pressed cmd+n or cmd+t again. True when it did
        nothing else for the second turn running: the run ends there."""
        if any(a not in self._remade and not a.startswith("open ") for a in self._turn_actions):
            self._remake_turns = 0
            self._prev_actions = list(self._turn_actions)
        else:
            self._remake_turns += 1
            if self._remake_turns >= 2:
                result.status = "unverified"
                result.error = "the new item was opened once, and the model only tried to open it again"
                return True
        keys = self._remade[-1]
        self.feedback.append(
            f"{keys} already ran and the screen changed after it, so it was not pressed again: the new item is open. "
            'If nothing is left to do, reply with only done "summary". Otherwise write the next step. If the '
            "screenshot shows no new item, use the app's File menu."
        )
        return False

    def _opens_again(self, cmd: Command) -> bool:
        """True for a link an earlier turn already opened. Each time is a new
        browser tab and changes the screen, so `_repeats` never sees it."""
        turn = self._links.get(link_key(cmd) or "")
        return turn is not None and turn != self._turn_no and not several_items(self.task)

    def _after_reopen(self, result: RunResult) -> bool:
        """After a turn that opened the same link again. True when it did
        nothing else for the second turn running: the run ends there."""
        if any(a not in self._reopened for a in self._turn_actions):
            self._reopen_turns = 0
            self._prev_actions = list(self._turn_actions)
        else:
            self._reopen_turns += 1
            if self._reopen_turns >= 2:
                result.status = "unverified"
                result.error = "the link was opened once, and the model only tried to open it again"
                return True
        self.feedback.append(
            f"{self._reopened[-1]} already ran, so it was not opened again: the page is in the browser. "
            'If nothing is left to do, reply with only done "summary". Otherwise write the next step on the page.'
        )
        return False

    def _hint_opened(self) -> None:
        """The turn's last line opened a link: say so, or a small model opens it again."""
        if (
            self._ran
            and self._links.get(link_key(self._ran[-1]) or "") == self._turn_no
            and not several_items(self.task)
        ):
            self.feedback.append(
                f"{self._ran[-1].as_written} worked: the page is open in the browser. Do not open it again. If the "
                'task only asked to open it, reply with only done "summary". Otherwise write the next step now.'
            )

    def _results_at_once(self, cmd: Command) -> Command:
        """A small model opens a site's front page, then has to find the search
        field: when the task is one search there, its results open instead."""
        if cmd.verb == "open" and (browser := browser_named(self.task)):
            # "Find it on Orion": the 4B opened www.orion.com.
            host = urlsplit(instant_link(cmd.args["text"].strip()) or "").hostname or ""
            if host.removeprefix("www.").split(".")[0] in {browser.lower(), browser.lower().split()[0]}:
                line = parse_line("open " + quote(browser))
                if isinstance(line, Command):
                    return replace(line, index=cmd.index)
        if cmd.verb != "open" or not getattr(self.provider, "brief", False) or is_question(self.task):
            return cmd
        page = results_address(instant_link(cmd.args["text"].strip()) or "", self.task)
        line = parse_line("open " + quote(page)) if page else None
        return replace(line, index=cmd.index) if isinstance(line, Command) else cmd

    def _typed_search(self, cmd: Command) -> str:
        """The results of the words that a small model types on a search engine's front page; "" when it does something else.
        The address needs no box: a click beside it sent the words nowhere."""
        if cmd.verb != "type" or not getattr(self.provider, "brief", False) or self.cfg.dry_run or self.cfg.guide or not start_page(self._page):
            return ""
        words = cmd.args["text"].strip()
        return searched_from(self._page, words) if words and "\n" not in words and not instant_link(words) else ""

    def _typed_into_another_app(self, cmd: Command) -> str:
        """The results of the words that a small model types into a chat or a document, when the user only wants something found.
        29 December, 00:39, "Find me an image of a seal": it took the box of a chat for a search bar, typed "seal image" and
        pressed Return, which sent it. A search field of that app, and a field for one line, are what they are for."""
        if cmd.verb != "type" or not getattr(self.provider, "brief", False) or self.cfg.dry_run or self.cfg.guide:
            return ""
        front, words = self.frontmost_app() or "", cmd.args["text"].strip()
        s = getattr(self.executor, "s", None)
        if not front or is_browser(front) or getattr(s, "target_app", None) or not words or len(words.split()) > 12 or "\n" in words or instant_link(words):
            return ""
        if not only_finds(self.task) or page_is_here(self.task) or front.lower() in self.task.lower() or not stems(words) & stems(self.task):
            return ""
        focus = self.resting_focus() or {}
        name = str(focus.get("title") or "")
        if focus.get("role") in TEXT_ROLES:
            if focus["role"] == "AXSearchField" or re.search(r"\b(?:search|find|filter|look up)\b", name, re.I):
                return ""
            if focus["role"] != "AXTextArea" and not re.search(r"\b(?:message|chat|ask|reply|prompt|comment|write|compose)\b", name, re.I):
                return ""
        elif front in _HAS_ITS_OWN or finds(self.task) is None and not re.search(r"\b(?:find|show|get|give)\s+(?:me|us)\b", self.task, re.I):
            return ""  # not known what has the keyboard, and "find Clair de Lune" may be for this app
        return picture_search(found[1]) if (found := finds(self.task)) and found[0] == "pictures" else google_search(words)

    def _whole_field(self, cmd: Command) -> Command:
        """A small model's click on a search field, as a triple click: what is
        in the field gets selected, so that the next words replace it. One
        click left the last search there ("mrbeastskeppy"). Empty fields are
        only clicked."""
        a = cmd.args
        if (
            cmd.verb == "click"
            and getattr(self.provider, "brief", False)
            and (a.get("button"), a.get("count")) == ("left", 1)
            and SEARCH_FIELD.search(a.get("name") or "")
        ):
            whole = replace(cmd, args={**a, "count": 3}, source=cmd.as_written)
            return replace(whole, raw=format_command(whole))  # the line the client gets
        return cmd

    def _over_the_page(self, cmd: Command, frame: Frame) -> Command:
        """A small model's scroll, over the page and far enough to show
        something new. 19 December, YouTube: five times `scroll 784 1016 0 200`,
        the last row of the screen, where the pointer brings up the hidden Dock
        and the page stays where it is."""
        a = cmd.args
        if cmd.verb != "scroll" or not getattr(self.provider, "brief", False):
            return cmd
        if self._script is not None:
            return cmd  # apply.py measured it. 24 December: a list at the foot of the window was missed, and others went past lines unread
        x, y, dx, dy = a["x"], a["y"], a["dx"], a["dy"]
        if not SCROLL_EDGE * frame.height <= y <= (1 - SCROLL_EDGE) * frame.height:
            y = frame.height // 2
        if not 0.01 * frame.width <= x <= 0.99 * frame.width:
            x = frame.width // 2
        if dy:
            dx = 0  # `scroll 0 0 500 200` (17 December) meant down, not sideways as well
            # A scroll that code measured goes exactly that far. 21 December, 22:09: 300 to YouTube's Ask panel
            # became 814, three times, and it went past the panel.
            least = 0 if self._measured or self._hunt and self._hunt.nearly else round(SCROLL_LEAST * frame.height)
            dy = max(abs(dy), least) * (1 if dy > 0 else -1)
        if (x, y, dx, dy) == (a["x"], a["y"], a["dx"], a["dy"]):
            return cmd
        moved = replace(cmd, args={**a, "x": x, "y": y, "dx": dx, "dy": dy}, source=cmd.as_written)
        return replace(moved, raw=format_command(moved))  # the line the client gets

    def _search_is_in(self) -> str | None:
        """What to say when the whole task was one search and it just went in:
        the results are what the user asked for. A small model that looks
        again often takes them for a search still to be made."""
        words = search_words(self.task)
        if not (words and self._ran and getattr(self.provider, "brief", False)) or self.cfg.dry_run or self.cfg.guide:
            return None
        # "Look up" can also mean "tell me": with a website named, here or in the task before, it means show.
        where = " ".join([self.task, *(self.hints if FOLLOWS_UP in self.hints else [])])
        if is_question(self.task) or several_items(self.task) or not names_site(where) or plays_one(self.task):
            return None  # "a YouTube video on ...": one is played, the results are only the way there
        last = self._ran[-1]
        if link := link_key(last):
            found = self._links.get(link) == self._turn_no and searched_in(
                instant_link(last.args["text"].strip()) or ""
            )
            return f'Searched for "{words}"' if found and same_words(found, words) else None
        if len(self._ran) < 3 or len(self._ran_changes) != len(self._ran):
            return None
        click, text = self._ran[-3], self._ran[-2]
        ok = (
            last.as_written == "press return"
            and text.verb == "type"
            and same_words(text.args["text"], words)
            and click.verb == "click"
            and SEARCH_FIELD.search(click.args.get("name") or "")
            and getattr(self.ring, "changes", 0) > self._ran_changes[-1]
        )
        return f'Searched for "{words}"' if ok else None

    def _unaimed_search(self, cmd: Command) -> bool:
        """Words typed at a website, or the task's search words, before any
        click into a field: they would join whatever the last search left
        there, or go to the page itself, where each space scrolls. Held back once."""
        if (
            any(c.verb != "open" for c in self._ran)
            or self._aim_asked
            or cmd.verb != "type"
            or not getattr(self.provider, "brief", False)
            or self.cfg.dry_run
        ):
            return False
        searches = same_words(cmd.args["text"], search_words(self.task) or "")
        at_site = link_key(self._ran[-1]) if self._ran else names_site(self.task)
        if not (searches and not self._ran or at_site and not self._in_text_field()):
            return False
        self._aim_asked = True
        return True

    def _types_shortcuts(self, cmd: Command) -> bool:
        """Text for a YouTube page while something else than a field has the keys, as the client says. 25 December: a comment
        was typed that way, and the space bar scrolled far past the comments. Held back three times at most."""
        focus = self.client_focus()
        if (
            cmd.verb not in TEXT_VERBS or not getattr(self.provider, "brief", False) or self.cfg.dry_run or not on_youtube(self._page)
            or not focus or focus.get("role") in TEXT_ROLES or self._held_keys >= 3
        ):  # fmt: skip
            return False
        self._held_keys += 1
        return True

    _held_keys = 0

    def _in_text_field(self) -> bool:
        """The client says that the keyboard is in a text field."""
        return self.focused_name() is not None

    def focused_name(self) -> str | None:
        """The name of the text field that has the keyboard, "" when it has none; None when no such field has it, or
        when that is not known."""
        focus = self.resting_focus() or {}
        return str(focus.get("title") or "") if focus.get("role") in TEXT_ROLES else None

    def _hint_submitted(self) -> None:
        """The turn ended with text and Return, and the screen changed: say so,
        or a small model follows its own older note and submits it again."""
        if (
            len(self._ran) > 1
            and getattr(self.provider, "brief", False)
            and self._ran[-1].as_written == "press return"
            and self._ran[-2].verb == "type"
            and len(self._ran_changes) == len(self._ran)
            and getattr(self.ring, "changes", 0) > self._ran_changes[-1]
            and not several_items(self.task)
        ):
            self.feedback.append(
                "press return worked: the screenshot shows what came of it. Do not press return or type that text "
                'again. If nothing is left to do, reply with only done "summary". Otherwise write the next step.'
            )

    def _hint_created(self) -> None:
        """The turn's last line made a new item: say so, or a small model sees
        an empty page, thinks nothing happened, and presses it again."""
        made = self._created
        if (
            made is None
            or made.turn != self._turn_no
            or made.place != len(self._ran) - 1
            or getattr(self.ring, "changes", made.changes) <= made.changes
            or several_items(self.task)
        ):
            return
        self.feedback.append(
            f"The screen changed after {made.cmd.as_written}: the new empty item is open and the cursor is in it. "
            "Do not press it again and do not click first. If the task only asked for the new item, reply with "
            'only done "summary". Otherwise write the next step now.'
        )

    def _still_there(self, typed: Typed, long: bool) -> bool:
        """The screen changed after `typed` went in, in an earlier turn, and
        no line since then moved on to another field, row or document."""
        if typed.turn == self._turn_no or getattr(self.ring, "changes", typed.changes) <= typed.changes:
            return False
        for c in self._ran[typed.place + 1 :]:
            keys = set(c.args.get("keys", [])) if c.verb == "press" else set()
            if keys & NEXT_FIELD_KEYS:
                return False
            # A click somewhere else can be the next field of a form, but not for
            # a paragraph: the model is only clicking into the same document again.
            same_place = long and (c.verb in ("click", "type") or keys == {"return"})
            if not same_place and c.as_written not in self._prev_actions:
                return False
        return True

    def _answer_in(self, reply: str) -> list[Command]:
        """The solution a small model wrote out without `answer "..."`: asked
        for it again, it wrote a worse one."""
        if not getattr(self.provider, "brief", False) or not self.cfg.draw or self.cfg.dry_run or self.cfg.guide:
            return []
        if not (wants_answer(self.task) or is_question(self.task)):
            return []
        shown = plain_answer(reply)
        return [shown] if shown else []

    def _wants_words(self) -> bool:
        return (
            getattr(self.provider, "brief", False)
            and self.cfg.draw
            and not (self.cfg.dry_run or self.cfg.guide)
            and (wants_answer(self.task) or is_question(self.task) or is_chat(self.task))
        )

    def _ask_for_words(self, turn: int) -> None:
        self._wordless = True
        self._log("wordless", turn=turn)
        self.feedback.append(
            "The user saw nothing of your last reply: it was too long, and notes are not shown. Start over without a note. "
            'Your reply begins with answer " and then has the working in at most 8 short lines, with the result on the last line. '
            "Go through it once; do not check it again in there."
        )

    def _unanswered(self) -> bool:
        """The user asked for words, and got none: a small model may work the
        answer out in a note, or say done when it has only found the place."""
        return (
            self.cfg.draw
            and not (self.cfg.dry_run or self.cfg.guide or self._asked_for_answer or self.answer or self.said)
            and (is_question(self.task) or is_chat(self.task) or wants_answer(self.task) and not self._ran)
        )

    def _as_answer(self, cmd: Command) -> Command | None:
        """The `answer` line for a text the model wants to type (or say, which
        shows only a few lines) although the user asked for words, or None. Short texts stay: a search or a
        field may be a step on the way to the answer.

        Only a line a model wrote. What the code types (a question for Gemini, a form, an exam, a resume's path) goes where
        the code sends it: a list of those jobs here missed one each time a job was added (24 and 28 December)."""
        if (
            not cmd.by_model
            or cmd.verb not in ("type", "say")
            or not self.cfg.draw
            or not _long(cmd.args["text"])
            or not (self.revising or wants_answer(self.task))
        ):
            return None
        shown = parse_line("answer " + quote(cmd.args["text"]))
        return replace(shown, index=cmd.index, source=cmd.as_written, by_model=True) if isinstance(shown, Command) else None

    def _no_return(self, cmd: Command) -> None:
        """The Return that belonged to a text which did not go in: not pressed."""
        self.confirmed.append(f"{cmd.as_written} (skipped: the text before it was not typed)")
        self.print(f"  SKIPPED {cmd.raw}: its text was not typed")
        self._log("return_without_text")

    def _new_part(self, cmd: Command) -> Command | None:
        """`cmd` without the start an earlier turn already typed (the model
        wrote the whole essay again and went on), or None when it has none."""
        text = cmd.args.get("text", "") if cmd.verb == "type" else ""
        if not cmd.by_model or not text or not self._typed or copies_asked(self.task) > 1:
            return None  # what the code types goes in whole: two boxes of a form may begin with the same words
        for t in reversed(self._typed):
            if not (_long(t.text) and t.cmd.verb == "type" and self._still_there(t, True)):
                continue
            head = t.text if text.startswith(t.text) else t.text.rstrip()
            if text.startswith(head) and (rest := text[len(head) :]).strip():
                escaped = rest.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\t", "\\t")
                return replace(cmd, args={**cmd.args, "text": rest}, raw=f'type "{escaped}"', source=None)
        return None

    def _after_retype(self, result: RunResult) -> bool:
        """After a turn that tried to type the same text again. True when it
        had nothing new to do for the second turn running: the run ends there."""
        if len(self._retyped) == len(self._turn_actions) or self._turn_actions == self._prev_actions:
            self._retype_turns += 1
            if self._retype_turns >= 2:
                result.status = "unverified"
                result.error = "the text was typed once, and the model only tried to type it again"
                return True
        else:
            self._retype_turns = 0
            self._prev_actions = list(self._turn_actions)
        if self._typed and self._typed_early(self._typed[-1]):
            self.feedback.append(
                "That text was typed before your click into the field worked, so it may have gone somewhere else. It "
                "was not typed again. Look at the field now: if the text is missing, write the same type line once "
                'more. If it is there, write the next step, or only done "summary" if nothing is left to do.'
            )
            return False
        self.feedback.append(
            "You already typed that text and it is in the app, so it was not typed again. If nothing is left to "
            'do, reply with only done "summary". Otherwise write the next step. If the user wants the text more '
            "than once, write all the remaining copies in one type line."
        )
        return False

    def _after_repeat(self, changes0: int | None, result: RunResult) -> bool:
        """After a turn: update the repeat streak, warn on the first repeat.
        True when the turn only tried to repeat itself again (every action
        was skipped): the run is stuck. A repeat counts only when the screen
        did not change during the turn: the same click on a wizard's Next, or
        the same scroll down a page, that keeps changing the screen is making
        progress, not stuck."""
        self._hint_reclicked()
        acts = self._turn_actions  # without the skipped clicks
        if self._reselected and not acts:
            return self._after_reselect(result)
        if not acts:
            return False  # a turn without actions (say, wait) neither repeats nor resets
        if self._redeleted:
            return self._after_redelete(result)
        if self._retyped:
            return self._after_retype(result)
        self._retype_turns = 0
        if self._remade:
            return self._after_remake(result)
        self._remake_turns = 0
        self._reselect_turns = 0
        if self._reopened:
            return self._after_reopen(result)
        self._reopen_turns = 0
        self._hint_created()
        self._hint_opened()
        self._hint_submitted()
        # Counted, not timed: a changed frame pushed during the turn can carry
        # the same clock reading as the turn's start where the clock is coarse.
        moved = changes0 is not None and getattr(self.ring, "changes", changes0) > changes0
        if acts == self._prev_actions and not moved:
            self._repeat_streak += 1
        else:
            self._repeat_streak = 0
        self._prev_actions = list(acts)
        if len(self._repeat_blocked) == len(acts):
            result.status = "stuck"
            result.error = ("skipped a third attempt at the same actions: " + "; ".join(self._repeat_blocked))[:300]
            return True
        if self._repeat_streak == 1:
            self.feedback.append(
                "You wrote exactly the same actions as last turn: " + "; ".join(acts) + ". They did not finish "
                "the task. Do something different, or say what is blocking you. The same actions again will be "
                "skipped."
            )
        return False

    async def _replan_watch(self, request_t: float) -> None:
        """Mid-stream stale-plan detection: an unexpected screen change (not
        right after our own action) triggers a `needs_replan` question."""
        checked_seq = 0
        base = self.ring.newest()  # what the planner was shown
        while True:
            await asyncio.sleep(0.1)
            f = self.ring.newest()
            if f is None or not f.changed or f.t <= request_t or f.seq <= checked_seq:
                continue
            if self._last_dispatch_t is not None and f.t - self._last_dispatch_t < 1.0:
                continue
            checked_seq = f.seq
            if self._small_change(f, base):
                continue  # a caret, a counter, the pointer: not a stale plan
            if self._already_changing(f) and await self._same_elements(f, base):
                # The area that changed was already changing (a video, a
                # ticker) and accessibility sees nothing new: the plan still
                # holds, and no frame goes to a model. A change in a new area
                # always gets its frame asked about: a dialog drawn only in
                # pixels, a window of another app or a table past its caps
                # leaves the table as it was.
                self.replans_skipped += 1
                self._log("replan_skipped", frame_seq=f.seq, why="same elements, area already changing")
                continue
            plan = "; ".join(self.confirmed[-6:]) or self.task
            answers = await self._decide(
                [dq.needs_replan()], text=f"Task: {self.task}\nPlan so far: {plan}", images=[f]
            )
            if answers and (answers[0].probability or 0) >= 0.6:
                self.print(f"needs_replan p={answers[0].probability:.2f}: stopping this turn")
                self.feedback.append("The screen changed unexpectedly; re-plan from the new screenshot.")
                self.interrupt("needs_replan")
                return

    def _already_changing(self, f: Frame, margin: int = 8) -> bool:
        """True when the area that changed in `f` lies inside an area that
        already changed on its own earlier in this task. Records the area
        either way. False for a first change anywhere, or when the client
        did not say where the frame changed."""
        rect = f.meta.get("changed_rect")
        if not (isinstance(rect, list) and len(rect) == 4 and all(isinstance(v, (int, float)) for v in rect)):
            return False
        x, y, w, h = rect
        known = any(
            x >= ax - margin and y >= ay - margin and x + w <= ax + aw + margin and y + h <= ay + ah + margin
            for ax, ay, aw, ah in self._changing_areas
        )
        if not known:
            self._changing_areas = (self._changing_areas + [list(rect)])[-16:]
        return known

    async def _same_elements(self, f: Frame, base: Frame | None) -> bool:
        """True when the accessibility table read for frame `f` is the one
        this turn planned on: the same elements, names, values, places and
        states. The client reads the tree again after every frame it sends,
        so this costs a short wait (at most 200 ms), not an upload. False
        whenever it cannot tell: no table this turn (full-screen sessions
        send none), no read for this frame yet, a window that opened or
        closed, or a frame of another size."""
        planned = self.table
        if planned is None or self.elements is None or base is None:
            return False
        if f.meta.get("windows") != base.meta.get("windows") or (f.width, f.height) != (base.width, base.height):
            return False
        now = await self.elements.wait_for(f.seq, f.width, f.height, timeout=0.2)
        if now is None or now.frame_seq < f.seq:
            return False
        return now is planned or now.table == planned.table or now.elements == planned.elements

    def _small_change(self, f: Frame, base: Frame | None = None) -> bool:
        """True when the client says only a small region changed ([] = none).

        Never small when, compared with `base`, a window appeared or closed
        (the client's window count) or the captured area changed size: a
        dialog or sheet matters however few pixels it covers."""
        if base is not None and (
            f.meta.get("windows") != base.meta.get("windows") or (f.width, f.height) != (base.width, base.height)
        ):
            return False
        rect = f.meta.get("changed_rect")
        if not isinstance(rect, list):
            return False
        if not rect:
            return True
        if len(rect) != 4:
            return False
        return rect[2] * rect[3] < self.cfg.replan_min_area * f.width * f.height

    async def _wait_reaction(self) -> Frame | None:
        """The first frame that shows the last action, or None when the wait
        ran out. Careful also waits for the screen to go quiet, so a page
        still loading or a menu still opening is not mistaken for the result."""
        t = self._last_dispatch_t
        timeout = self.cfg.app_response_timeout_s * PACE_TIMEOUT[self.cfg.pace]
        if self._waited_for == t:
            timeout = 0  # careful already waited for this one, after its line
        elif self._unseen == t:
            timeout = min(timeout, QUIET_S)  # nothing to see: only time for the app to take it
        changed = await self.ring.wait_change_after(t, timeout, client_t=self._last_dispatch_client_t)
        if self.cfg.pace == "careful" and timeout:
            self._waited_for = t
            end = self.clock.now() + QUIET_MAX_S
            base = self.ring.newest() if changed is not None else None
            while base is not None and not self._stopping() and (left := end - self.clock.now()) > 0:
                seq, shown = base.seq, base
                base = await self.ring.wait_for(
                    lambda f, seq=seq, shown=shown: f.changed and f.seq > seq and not self._small_change(f, shown),
                    min(QUIET_S, left),
                )
        return changed

    async def _settle(self) -> bool:
        """Wait (bounded) until the screen shows a reaction to our last action.
        True when a click or a Return since the last settle changed nothing on
        screen (public #624): the model is told, and a done written after it
        is not taken as done.

        A client's frame can reach the brain before the action's
        acknowledgement; when the client says when it posted the input and
        when each frame was captured, that frame counts (ring.shows_after)."""
        no_change = False
        if not self.cfg.dry_run and self._last_dispatch_t is not None:
            reacted = await self._wait_reaction()
            moved = self._moved_since_mutation(self._last_posted_client_t)
            did = await self._click_effect() if reacted is not None or moved else None
            if (did is False or reacted is None and not moved) and self._last_mutating_cmd is not None:
                cmd = self._last_mutating_cmd
                if cmd.verb == "press" and "return" in cmd.args.get("keys", []):
                    no_change = True
                    self.feedback.append(
                        f"No visible screen change after {cmd.as_written}. "
                        "In web browsers or background mode, Return may not submit the form: "
                        "try clicking the Search or Submit button or focusing the field first."
                    )
                elif cmd.verb in ("click", "double", "el_press"):
                    no_change = True
                    self.feedback.append(
                        f"No visible screen change after {cmd.as_written}. "
                        "Verify the target position or try a different control."
                    )
            self._last_mutating_cmd = None
        return no_change

    def _moved_since_mutation(self, client_t: float | None) -> bool:
        """The ring counted a changed frame since the last click or Return.
        Counted, not timed: a coarse clock (Windows) can stamp the frame that
        shows the change with the input's own time, and a client's frame can
        arrive before the input's acknowledgement.

        With the client's post time (the same client clock as each frame's
        `captured`, as in ring.shows_after), a changed frame captured before
        the input does not count, even when it arrived after the input was
        sent; one captured at the input's own time does."""
        c0 = self._changes_at_mutation
        changes = getattr(self.ring, "changes", 0)
        if c0 is None or changes <= c0:
            return False
        if client_t is None or self._seq_at_mutation is None:
            return True
        new = [f for f in self.ring.latest(1 << 16) if f.changed and f.seq > self._seq_at_mutation]
        if len(new) < changes - c0:
            return True  # some fell out of the ring: their capture time is unknown
        for f in new:
            cap = f.meta.get("captured")
            if not isinstance(cap, (int, float)) or isinstance(cap, bool) or cap >= client_t:
                return True
        return False

    async def _page_shows(self) -> None:
        """A page that is still blank is not worth a look: the 4B said the
        results were there and made them up (18 December), or gave up on it."""
        if self.cfg.dry_run or not getattr(self.provider, "brief", False) or not is_browser(self.frontmost_app()):
            return
        until = time.monotonic() + LOAD_WAIT_S
        while (f := self.ring.newest()) is not None and blank_page(f, self._on_view(f)) and not self._stopping():
            left = until - time.monotonic()
            if left <= 0 or not await self.ring.wait_for(lambda g, seq=f.seq: g.seq > seq, min(left, 1.0)):
                return

    async def _read_reply(self, frame: Frame) -> None:
        """The page with the facts for a message is on the screen: the message
        is written now, once, and goes out when their conversation is open."""
        who = chat_with(self.task)
        if (
            not who
            or self._reply
            or not (self._want or may_need_facts(self.task))
            or not self._links
            or not getattr(self.provider, "brief", False)
            or not is_browser(self.frontmost_app())
            or blank_page(frame, self._on_view(frame))
        ):
            return
        said = await reply_from_page(self.provider, frame, who, self._want, self.task)
        self._log("reply_from_page", who=who, found=bool(said))
        if not said:
            return
        self._reply = self._held_message = f"type {quote(said)}"
        self._in_chat = False  # seen open again before it is sent
        self.feedback = [
            f'The message for {who} is ready; it has the facts from this page. Now write only: open "Messages"'
        ]

    def _say_want(self, who: str) -> None:
        """What to look up for their message, every turn until a page is open."""
        if self._want and not self._links:
            self.feedback.append(
                f"{who} asks for: {self._want}. Look that up now: open {quote(google_search(self._want))}"
            )

    def _engine(self) -> str:
        """The key of the search engine for this task (search_engine.py)."""
        # Not of `task` where the user's own words are known: "Search Google for ..." is also what the code makes of "look it up".
        return search_engine.key_for(getattr(self, "in_their_words", "") or self.task, browser_named(self.task) or self._browser_in_front())

    def _in_their_engine(self, cmd: Command) -> Command:
        """The models and the code write Google's addresses: the search opens in the engine that the user chose or named."""
        link = (instant_link(cmd.args["text"].strip()) or "") if cmd.verb == "open" else ""
        if engine_of(link) != "google":
            return cmd
        page = search_engine.with_engine(link, self._engine())
        line = parse_line("open " + quote(page)) if page != link else None
        return replace(line, index=cmd.index, args={**cmd.args, "text": line.args["text"]}) if isinstance(line, Command) else cmd

    def _browser_in_front(self) -> str:
        """A page that is opened on the way goes where the user is. 23 December: with Safari in front and Zen the
        default browser, "find a video on this channel" went on in Zen, and looked at the wrong page."""
        front = self.frontmost_app() or ""
        return front if is_browser(front) else ""

    async def _skip_in_video(self, frame: Frame) -> str:
        """The keys for "skip to twenty-two minutes", also at the end of a
        longer request, once the video is open. "" for the model to go on."""
        if self._skipped:
            return ""
        alone = self.skip or skip_request(self.task)
        skip = alone or skip_at_the_end(self.task)
        if (
            skip is None
            or self.cfg.dry_run
            or self.cfg.guide
            or not getattr(self.provider, "brief", False)
            or self.space != NORM1000
            or not is_browser(self.frontmost_app())
        ):
            self._skipped = alone is not None or skip is None
            return ""
        if not alone and not any(
            c.verb in CLICKS or c.verb == "open" or c.as_written == "press return" for c in self._ran
        ):
            return ""  # the video has to be opened first
        if not skip.lines():
            self._skipped = True
            return f"say {quote('That is further than I can skip.')}"
        thinks = getattr(self.provider, "think_off", True) is False
        system = (
            self.ahead_prompt or brief_prompt(self.task, self.cfg.language, self.eyes is not None, thinks=thinks) or ""
        )
        until = time.monotonic() + AD_WAIT_S
        listed = False
        while not (listed := player_shows(await self._controls_now(frame))) and (  # an ad too: `_video_bar` waits for it
            (shows := await youtube_video(self.provider, frame, system)) == "ad" and time.monotonic() < until
        ):
            if self._stopping() or self.killswitch.stopped:
                return ""
            await asyncio.sleep(1.0)  # an ad takes no keys
            frame, self._reading = self.ring.newest() or frame, None
        shows = "yes" if listed else shows
        self._log("skip_video", shows=shows, listed=bool(listed))
        if shows == "no":
            self._skipped = alone is not None
            return f"say {quote('I see no open YouTube video to skip in.')}" if alone else ""
        self._skipped = True
        if shows == "ad":
            return f"say {quote('An ad is playing. Ask me again when the video starts.')}"
        self.did_skip = skip
        await self._does("Skipping in the video")
        return await self._skip_keys(skip, frame, away=self._in_text_field())  # in the search box, they would be letters

    async def _write_text(self) -> str:
        """The lines for "type me an essay about ..., 300 words" in an open note."""
        if self.cfg.guide or not getattr(self.provider, "brief", False):
            return ""
        if (asked := writing_request(self.task, self.frontmost_app())) is None:
            return ""
        await self._does("Writing the text")
        text = await write_text(self.provider, *asked)
        self._log("wrote_text", words=len(text.split()), asked=asked[1])
        if not text or self._stopping():
            return ""
        if getattr(self.gate, "confirmations", True):
            text = " ".join(text.split())  # a line break counts as Return, which asks first
        return "\n".join([*type_lines(text), f"done {quote(f'Typed {len(text.split())} words')}"])

    async def _find_video(self, turn: int) -> str:
        """The next line for "find a MrBeast video that was posted at least one
        year ago", or "" when the model is to write it."""
        if turn == 1:
            if (
                self.cfg.dry_run
                or self.cfg.guide
                or not getattr(self.provider, "brief", False)
                or self.space != NORM1000
                or chat_with(self.task)
            ):
                return ""
            self._hunt = hunt_for(self.task) if views_for(self.task) is None else None  # a number of views: pick_for
            here = page_is_here(self.task) or self._hunt is not None and self._hunt.here
            if self._hunt is None and not here:
                self._hunt = await self._someones_video() or await self._about_someone()
            if self._hunt is None or not self._hunt.name and not here:
                self._hunt = pick_for(self.task) or self._hunt
            if (
                (self._hunt is None or not self._hunt.name and self._hunt.views is None)
                and plays_one(self.task)
                and (found := site_search(self.task))
                and "youtube." in found[0]
            ):
                # "Pull up a video about the most recent iPhone": search those words, and play the one that fits (the owner, 20 December).
                self._hunt = Hunt(found[1], Age(0, "any"), True)
            if (
                (self._hunt is None or not self._hunt.name and self._hunt.age.how != "any")
                and not here
                and asks_for_a_video(self.task)
            ):
                await self._does("Working out which video it is")
                self._hunt = await read_hunt(self.provider, self.task) or self._hunt
            if (
                self._hunt is None
                and (wants_some_video(self.task) or plays_one(self.task) and asks_for_a_video(self.task))
                and not here
            ):
                await self._does("Working out what to search for")
                if words := await words_to_search(self.provider, self.task):
                    self._hunt = Hunt(words, Age(0, "any"), True)
            if self._unwatched:
                if on_a_video(await self._read_page() or "") and self.app_title:
                    await self._controls_now(self.ring.newest())  # its answer brings the title too
                    self.played = [*self.played, re.sub(r"^\(\d+\+?\) | - YouTube\b.*$", "", self.app_title() or "")]  # the open one
                if self._hunt is None:
                    self.hints.append("The user wants a video that they have not watched: none with a red bar at the foot of its picture.")
        hunt = self._hunt
        if hunt is not None and hunt.stage == "clicked":
            hunt.stage = "over"
            thinks = getattr(self.provider, "think_off", True) is False
            system = brief_prompt(self.task, self.cfg.language, self.eyes is not None, thinks=thinks) or ""
            for _ in range(3):
                frame = self.ring.newest()
                if await self._on_video_page():
                    shows = "yes"
                else:
                    shows = "no" if blank_page(frame, self._on_view(frame)) else await youtube_video(self.provider, frame, system)
                self._log("hunt_plays", shows=shows)
                if shows != "no" or self._stopping():
                    break
                await self.ring.wait_for(lambda f, seq=frame.seq: f.seq > seq, 1.0)  # it was still loading
            if shows == "no" and (hunt.nth == 1 or hunt.age.how == "any") and not hunt.wrong and not self._stopping():
                # No video opened: most likely an ad's own page. Back, and the next one.
                self._log("hunt_no_video", again=True)
                if self._sought and hunt.nth != 1:
                    hunt.left.append(self._sought)
                hunt.wrong, self._sought, self._same_screens = 1, "", 0
                hunt.stage, hunt.looks, hunt.before = ("start" if hunt.nth == 1 else "page"), 0, self.ring.newest()
                return "press cmd+["
            if shows == "yes" and hunt.nth != 1 and self._sought:
                playing = await self._title_now(self._sought)
                if not same_title(playing, self._sought) and not self._stopping():
                    self._log("hunt_other_video", again=not hunt.wrong)
                    if not hunt.wrong:  # the click was beside it: back, and once more
                        hunt.wrong, hunt.stage, hunt.looks, hunt.before, hunt.titles = (
                            1,
                            "page",
                            0,
                            self.ring.newest(),
                            None,
                        )
                        self._same_screens, self._sought = 0, ""
                        return "press cmd+["
                    return f"done {quote(f'This is playing: {playing}. I was looking for {self._sought}.')}"
            # A small model doubted the video that it had just been told to open.
            newest = (
                f" (the newest about {hunt.topic} that I found)"
                if hunt.target
                else f" ({hunt.seen_views})"
                if hunt.seen_views
                else ""
            )
            return (
                f"done {quote(f'Playing {self._sought}' if hunt.nth == 1 else f'Playing: {self._sought}{newest}')}"
                if shows != "no"
                else ""
            )
        if hunt is not None and hunt.stage == "over" and (playing := await self._plays_now()):
            return f"done {quote(f'Playing: {playing}')}"
        if hunt is None or hunt.stage == "over":
            return ""
        if hunt.stage == "start":
            hunt.before = self.ring.newest()
            if hunt.nth == 1 and self.eyes is not None:
                frame = hunt.before
                spot = None
                if await page_kind(self.provider, frame) == "videos":
                    # 20 December: the first result was an ad, and its page opened.
                    which = FIRST_VIDEO_AGAIN if hunt.wrong else FIRST_VIDEO
                    spot = await find(self.eyes, which, frame)
                if spot is None:
                    self._hunt = None  # no list of videos: the model looks at what it is
                    return ""
                hunt.stage, self._sought = "clicked", "the first video"
                return f"click {round(spot[0] * 1000 / frame.width)} {round(spot[1] * 1000 / frame.height)}"
            if hunt.views and not hunt.name:
                hunt.stage = "list"  # one of those on the page
            elif hunt.age.how == "any" and not hunt.nth and not hunt.channel:
                hunt.stage = "page"
                return "open " + quote(topic_search(hunt.name if " " in hunt.name else f"{hunt.name} video"))  # "funny"
            if hunt.nth:
                hunt.stage = "list"
        if hunt.stage == "start" and hunt.channel:
            hunt.sorted = hunt.known = True
            hunt.search, hunt.topic = hunt.topic, ""  # their channel's own search shows what is about it
            if handle := guessed_handle(hunt.name):
                hunt.stage, hunt.handle = "page", handle
                return "open " + quote(self._channel_page(hunt))
            hunt.stage, hunt.searched = "channels", True
            return "open " + quote(channel_search(hunt.name))
        if hunt.stage == "start":
            if not hunt.topic and not hunt.someones and " " in hunt.name and hunt.name != hunt.name.lower():
                hunt.name, hunt.topic = await name_and_topic(
                    self.provider, hunt.name
                )  # "the latest Skeppy Minecraft video"
            here = page_is_here(self.task) or hunt.here
            if hunt.here and not hunt.name and (url := await self._their_videos()):
                hunt.sorted = hunt.known = True
                hunt.handle = url.removeprefix("https://www.youtube.com/@").removesuffix("/videos") if "/@" in url else ""
                if is_channel_videos(self._page):
                    hunt.stage = "order" if hunt.order else "list"
                else:
                    hunt.stage = "page"
                    return "open " + quote(url)
            elif here and (
                not hunt.name
                or re.search(r"\b(?:don'?t|do not|no need to) open\b", self.task.replace("\u2019", "'"), re.I)
            ):
                hunt.stage, hunt.sorted = "order" if hunt.order else "list", True
                hunt.known = True
            elif not hunt.name:
                self._hunt = None  # "a video from a year ago", of nobody
                return ""
            elif not await is_creator(self.provider, hunt.name):
                if hunt.someones or hunt.age.how in ("new", "first", "top") and hunt.name != hunt.name.lower():
                    # "Mr Who's the Boss", as it was heard, is no channel the model knows. YouTube's search finds it.
                    hunt.sorted = hunt.searched = True
                    hunt.known = hunt.someones
                    hunt.stage = "channels"
                    return "open " + quote(channel_search(hunt.name))
                if hunt.age.how in ("new", "first", "top"):
                    self._hunt = None  # the newest about a topic: a search does not sort by that
                    return ""
                hunt.stage = "page"
                return "open " + quote(topic_search(hunt.name))
            else:
                hunt.sorted = hunt.known = True
                if handle := guessed_handle(hunt.name):
                    hunt.stage, hunt.handle = "page", handle
                    return "open " + quote(videos_page(handle))
                hunt.stage, hunt.searched = "channels", True
                return "open " + quote(channel_search(hunt.name))
        while hunt.stage in ("page", "channels"):
            frame = self.ring.newest()
            if blank_page(frame, self._on_view(frame)) or 0 <= hunt.looks < 4 and self._same_picture(hunt.before, frame):
                kind = "loading"
            elif hunt.stage == "page" and is_channel_videos(await self._read_page() or "") and len(await self._ages_on_page(hunt)) >= 3:
                kind = "videos"  # its own text says so
            else:
                kind = await page_kind(self.provider, frame)
            self._log("hunt_page", kind=kind)
            if self._stopping():
                return ""
            if hunt.stage == "page" and kind == "videos" and hunt.several and not hunt.plays and not hunt.by:
                hunt.stage = "over"
                return f"done {quote(f'These are the videos of {hunt.name}')}"
            if hunt.stage == "page" and kind == "videos":
                hunt.stage = "order" if hunt.order and not hunt.ordered and not hunt.inside else "list"
            elif hunt.stage == "channels" and (kind == "channels" or kind in ("videos", "other") and hunt.looks > 0):
                # With ads between the channels it is taken for a page of videos: looked at twice.
                handle = await first_handle(self.provider, frame, hunt.name)
                if not hunt.known and not like_the_name(handle, hunt.name):
                    # "The latest iPhone 18 video": a topic after all.
                    self._hunt_over("YouTube does not sort by date. Pick the video that fits best.")
                    return "open " + quote(topic_search(f"latest {hunt.name}" if hunt.age.how == "new" else hunt.name))
                if not handle and hunt.channel:
                    return self._search_for_theirs(hunt)
                if not handle or hunt.looks < 0:
                    return self._hunt_over(f"Click the channel {hunt.name} on this page, then its Videos tab.")
                hunt.stage, hunt.looks, hunt.handle = "page", -1, handle  # one more page: then the model goes on
                return "open " + quote(self._channel_page(hunt))
            elif hunt.inside and (kind == "missing" or hunt.looks >= 4):
                hunt.stage = "over"
                return f"say {quote(self._none_fits(hunt))}"
            elif kind == "missing" and not hunt.missing:
                hunt.missing = True  # said of a page that was only slow, too: looked at twice
                await self.ring.wait_for(lambda f, seq=frame.seq: f.seq > seq, 1.0)
            elif kind == "missing" and not hunt.searched:
                hunt.missing = False
                hunt.stage, hunt.searched, hunt.looks, hunt.before = "channels", True, 0, frame
                return "open " + quote(channel_search(hunt.name))
            elif (kind == "missing" or hunt.looks >= 8) and hunt.channel and not hunt.by:
                return self._search_for_theirs(hunt)
            elif kind == "missing" or hunt.looks >= 8:
                return self._hunt_over("This page does not show the videos. Find them another way.")
            else:  # still loading
                hunt.looks += 1
                await self.ring.wait_for(lambda f, seq=frame.seq: f.seq > seq, 1.0)
        if hunt.stage == "order":
            frame, self._reading = self.ring.newest(), None
            spot = next(
                (
                    (el["x"] + el["w"] // 2, el["y"] + el["h"] // 2)
                    for el in await self._controls_now(frame) or []
                    if el.get("role") in ("AXButton", "AXRadioButton", "AXTab") and _usable(el) and name_of(el).strip() == hunt.order
                    and 0 < el["y"] < frame.height
                ),
                None,
            )  # fmt: skip
            if spot is None and self.eyes is not None:
                spot = await find(self.eyes, f'the button "{hunt.order}"', frame)
            if spot is None:
                return self._hunt_over(f'Click "{hunt.order}" above the videos, then the first video.')
            hunt.stage, hunt.before = "ordered", frame
            hunt.titles = tuple(t for t, *_ in await self._ages_on_page(hunt)) or None  # in the order that is to change
            return f"click {round(spot[0] * 1000 / frame.width)} {round(spot[1] * 1000 / frame.height)}"
        if hunt.stage == "ordered":
            for _ in range(5):
                frame = self.ring.newest()
                rows = await self._ages_on_page(hunt)
                if len(rows) >= 3 and tuple(t for t, *_ in rows) != hunt.titles or not rows and (
                    not self._same_picture(hunt.before, frame) and await page_kind(self.provider, frame) == "videos"
                ):  # fmt: skip
                    break
                await self.ring.wait_for(lambda f, seq=frame.seq: f.seq > seq, 1.0)
                if self._stopping():
                    return ""
            else:
                return self._hunt_over(f'Click "{hunt.order}" above the videos, then the first video.')
            hunt.stage, hunt.sorted, hunt.ordered = "list", False, True  # not the newest first any more
        return await self._next_screen(hunt)

    async def _someones_video(self) -> Hunt | None:
        """ "A MrBeast video": the hunt on their channel. "A Minecraft video" is nobody's, and only what is known of
        Minecraft tells the two apart; "a video by ..." says it by itself."""
        if (hunt := whose_video(self.task)) is None:
            return None
        if hunt.someones:
            from_there = re.search(rf"\bfrom\s+(?:the\s+)?{re.escape(hunt.name)}", self.task, re.I)
            return None if from_there and await is_place(self.provider, hunt.name) else hunt
        await self._does("Working out which video it is")
        if not hunt.topic and " " in hunt.name and hunt.name != hunt.name.lower():
            hunt.name, hunt.topic = await name_and_topic(self.provider, hunt.name)  # "a MrBeast Minecraft video"
        return hunt if await is_creator(self.provider, hunt.name) else None

    async def _about_someone(self) -> Hunt | None:
        """ "A video about MrBeast": from anyone, so "about" stays in the words, or the search has his own. Of a topic,
        "a video about cooking" or "about Rome", the words are searched as they are without this."""
        if not (name := about_a_name(self.task)) or not await is_creator(self.provider, name):
            return None
        return Hunt(f"about {name}", Age(0, "any"), True)

    def _channel_page(self, hunt: Hunt) -> str:
        return channel_videos_about(hunt.handle, hunt.search) if hunt.search else videos_page(hunt.handle)

    def _search_for_theirs(self, hunt: Hunt) -> str:
        """Their channel was not found: the ordinary search, where one that they made comes before one about them."""
        hunt.by, hunt.handle, hunt.sorted = hunt.name, "", False
        hunt.stage, hunt.looks, hunt.before = "page", 0, self.ring.newest()
        return "open " + quote(topic_search(f"{hunt.name} {hunt.search}".strip()))

    async def _on_video_page(self) -> bool:
        """The address says that a video is open; it takes a moment after the click."""
        for _ in range(6):
            address = await self._read_page() or ""
            if on_a_video(address) or not address or self._stopping():
                return on_a_video(address)
            await asyncio.sleep(0.35)
        return False

    async def _title_now(self, sought: str) -> str:
        """The title of the video that is open: the window's own, once it is that of `sought`; else as the 4B reads it."""
        first, others = None, 0
        words = self._hunt.name.casefold() if self._hunt else ""
        searched = {words, f"{words} video"}  # the page of the results is called by them
        for _ in range(12 if self.app_title else 0):
            self._reading = None
            await self._controls_now(self.ring.newest())  # its answer brings the title too
            title = self.app_title() or ""
            m = re.match(r"(?:\(\d+\+?\) )?(?P<title>.+?) - YouTube\b", title)
            if m and same_title(m["title"], sought):
                return m["title"]
            # 26 December: Zen's window had the name of the results for 2 to 3 s more, and the right video was left and opened again.
            first = title if first is None else first
            # Another video's title is no late one of the results: four looks at it are enough.
            others += title != first or bool(m) and f"{m['title']} - YouTube" not in self._list_title and m["title"].casefold() not in searched
            if self._stopping() or not title or others >= 4:
                break
            await asyncio.sleep(0.4)
        return await open_title(self.provider, self.ring.newest())

    async def _opened_video(self) -> str:
        """The end, when the model's click opened the video and that was all the user wanted: the address says so. 26 December:
        the video played for 16 s while the 4B was asked what to do next, twice; it wanted to click it once more."""
        if (
            not self._ran
            or self._ran[-1].verb not in CLICKS
            or self.page_address is None
            or not self._leads()
            or not (opens_one_video(self.task) or wants_some_video(self.task))
        ):
            return ""
        before, listed = self._page_before, self._title_before
        for look in range(5):  # it takes a moment after the click
            if look:
                await asyncio.sleep(0.3)
            address = await self._read_page()
            if not before or not address or self._stopping():
                return ""
            if address != before and on_a_video(address):
                break
        else:
            return ""
        title = ""
        for look in range(3 if self.app_title else 0):  # Zen's window keeps the name of the page before for longer
            if look:
                await asyncio.sleep(0.3)
            self._reading = None
            await self._controls_now(self.ring.newest())  # its answer brings the title too
            now = self.app_title() or ""
            if self._stopping():
                return ""
            if now != listed and (m := re.match(r"(?:\(\d+\+?\) )?(?P<title>.+?) - YouTube\b", now)):
                title = m["title"]
                break
        self._log("opened_video", titled=bool(title))
        return f"done {quote(f'Playing: {title}' if title else 'The video is open')}"

    async def _plays_now(self) -> str:
        """The title of the video that the model's own click opened, when a video
        was all the user wanted. Asked again, the 4B clicks the player, which
        pauses it (20 December, a test)."""
        last = self._clicks[-1] if self._clicks else None
        if (
            last is None
            or not last.before
            or not self._ran
            or self._ran[-1].verb not in CLICKS
            or not self._leads()
            or not wants_some_video(self.task)
        ):
            return ""
        frame = await self._new_frame(last.before[-1], 3.0)
        if self._stopping() or self._same_page(last.before[-1], frame) or blank_page(frame, self._on_view(frame)):
            return ""
        system = (
            brief_prompt(self.task, self.cfg.language, True, thinks=getattr(self.provider, "think_off", True) is False)
            or ""
        )
        shows = await youtube_video(self.provider, frame, system)
        self._log("hunt_plays", shows=shows)
        return (await open_title(self.provider, frame) or "the video") if shows == "yes" else ""

    def _hunt_over(self, why: str) -> str:
        self._hunt.stage = "over"
        self.feedback.append(why)
        return ""

    def _none_fits(self, hunt: Hunt) -> str:
        whose = f"{hunt.name}'s videos" if (hunt.sorted or hunt.topic) and hunt.name else "the videos"
        back = f", back to {hunt.oldest}," if hunt.sorted and hunt.oldest else ""
        what = f"none about {hunt.topic}" if hunt.topic else "none that fits"
        return f"I looked through {whose}{back} and found {what}."

    async def _watch_links(self, frame: Frame) -> list[tuple[str, dict]]:
        """The titles of the ordinary videos on a page of results, as the page names
        them for a screen reader: "Tesla's NEW 2027 Model Y Has a HUGE Surprise! 21
        minutes". A Short has no length in its name, and an ad no ordinary one.
        20 December: a Short was clicked, then an ad about the new Tesla."""
        out, controls = [], await self._controls_now(frame) or []
        self._list_title = self.app_title() or "" if self.app_title else ""
        for el in controls:
            name = " ".join(name_of(el).split())
            m = WATCH_LINK.match(name)
            x, y = el["x"] + el["w"] // 2, el["y"] + el["h"] // 2
            if (
                m
                and el.get("role") == "AXLink"
                and _usable(el)
                and 0 < x < frame.width
                and 0 < y < frame.height
                and not AD_WORDS.search(name)
            ):
                out.append((re.sub(r"\s+by\s+.+?\s+[\d.,]+\s*[KMB]?\s+views\b.*$", "", m["title"]).strip(), el))
        return out

    async def _unwatched_button(self, frame: Frame) -> dict | None:
        self._reading = None
        for el in await self._controls_now(frame) or []:
            if el.get("role") in ("AXRadioButton", "AXButton", "AXTab") and name_of(el).strip().lower() == "unwatched" and 0 < el["y"] + el["h"] // 2 < 0.4 * frame.height:
                return el
        return None

    async def _only_unwatched(self) -> str:
        """YouTube's own button "Unwatched" above its results, pressed once; then the list is waited for."""
        if self._chip is None:
            self._chip = ()
            for look in range(3):  # 26 December: it may be listed a moment after the titles
                if look:
                    await asyncio.sleep(0.4)
                if self._stopping():
                    break
                frame = self.ring.newest()
                if el := await self._unwatched_button(frame):
                    if str(el.get("value")) == "1":
                        break
                    self._chip, self._blank = tuple(t for t, _ in await self._watch_links(frame)) or ("",), set()
                    self._log("hunt_unwatched_button", videos=len(self._chip))
                    return self._click(el["x"] + el["w"] // 2, el["y"] + el["h"] // 2, frame, "Unwatched")
        elif self._chip:
            until, last, same = time.monotonic() + 5.0, None, 0
            while time.monotonic() < until and not self._stopping():
                frame = self.ring.newest()
                button = await self._unwatched_button(frame)
                now = [(t, el["y"]) for t, el in await self._watch_links(frame)]
                same = same + 1 if now and now == last else 0
                if same and tuple(t for t, _ in now) != self._chip:
                    break  # the new list, and it stands still
                if same >= 3 and button and str(button.get("value")) == "1":
                    break  # none of these was watched: the new list is the old one, if it does not come in a second more
                last = now
                await asyncio.sleep(0.4)
            self._chip = ()
        return ""

    async def _not_watched(self) -> tuple[Frame, tuple, list[tuple[str, dict]]]:
        """The screen, the titles on it, and the videos of it that were not watched as far as can be seen."""
        await asyncio.sleep(0.5)  # the bars are drawn a moment after the titles
        until = time.monotonic() + 2.0
        while True:
            frame, self._reading = self.ring.newest(), None
            links = [(t, el) for t, el in await self._watch_links(frame) if el["y"] + el["h"] // 2 >= 0.1 * frame.height]
            # 26 December, Safari: two titles stood there before their pictures, and with them the bars.
            empty = await asyncio.to_thread(still_empty, frame, links)
            if not empty or time.monotonic() > until or self._stopping():
                break
            await self.ring.wait_for(lambda f, seq=frame.seq: f.seq > seq, 0.5)
        # Nothing is known of those, unless there was none at the last look either: a black picture on the dark page.
        blank, self._blank = self._blank, {links[i][0] for i in empty}
        bars = await asyncio.to_thread(told_apart, frame, links) | dict.fromkeys(i for i in empty if links[i][0] not in blank)
        new = [(t, el) for i, (t, el) in enumerate(links) if bars.get(i, False) is False and not was_played(t, self.played)]
        self._log("hunt_watched", videos=len(links), bars=sum(b is True for b in bars.values()), hidden=sum(b is None for b in bars.values()), new=len(new))
        return frame, tuple(t for t, _ in links), new

    def _on_down(self, hunt: Hunt, titles: tuple) -> str:
        """The next screen, as all videos of this one were watched."""
        self._same_screens = self._same_screens + 1 if titles == hunt.titles else 0
        hunt.titles = titles
        if self._same_screens > 1 or self._screens >= SEEK_SCREENS or self.clock.now() - self._started > self.cfg.max_seconds - 15:
            hunt.stage = "over"
            whose = f"of {hunt.name}" if hunt.channel else "about it"
            return f"say {quote(f'I found no video {whose} that you have not watched.')}"
        self._screens += 1
        return self._mid_scroll(600)

    async def _next_with_views(self, hunt: Hunt) -> str:
        """The first video on the page with that many views, further down when
        none on the screen has them. The page's own text says how many."""
        for _ in range(4):
            frame = self.ring.newest()
            links = [
                (t, el) for t, el in await self._watch_links(frame) if el["y"] + el["h"] // 2 >= 0.13 * frame.height
            ]  # not behind the bar at the top
            rows = with_views(links, await self._controls_now(frame) or [], frame.height)
            if rows or self._stopping():
                break
            self._reading = None  # the page may still be loading: its controls are read again
            await self.ring.wait_for(lambda f, seq=frame.seq: f.seq > seq, 1.0)
        if self._stopping():
            return ""
        gone = {" ".join(t.casefold().split()) for t in hunt.left}
        fit = [row for row in rows if hunt.views.fits(row[2]) and " ".join(row[0].casefold().split()) not in gone]
        if self._unwatched and fit:
            new = {t for t, _ in (await self._not_watched())[2]}
            fit = [row for row in fit if row[0] in new]
        self._log("hunt_views", videos=len(links), counted=len(rows), fit=len(fit))
        if fit:
            title, el, _, hunt.seen_views = fit[best_title(hunt.name, [row[0] for row in fit])]
            hunt.stage, self._sought = "clicked", title
            x, y = el["x"] + min(el["w"] // 2, 200), el["y"] + el["h"] // 2
            return f"click {round(x * 1000 / frame.width)} {round(y * 1000 / frame.height)}"
        titles = tuple(t for t, _ in links)
        if not titles and not hunt.titles:
            if hunt.titles is None and not hunt.name:
                self._hunt = None  # no list of videos: the model looks at what it is
                return ""
            return self._hunt_over("The number of views is in the small grey text under each title.")
        self._same_screens = self._same_screens + 1 if titles == hunt.titles else 0
        hunt.titles = titles
        if (
            self._same_screens > 1
            or self._screens >= SEEK_SCREENS
            or self.clock.now() - self._started > self.cfg.max_seconds - 15
        ):
            hunt.stage = "over"
            return f"say {quote('I looked through the videos on this page and found none with that many views.' if hunt.views.low else 'I looked through the videos on this page and found none with so few views.')}"
        self._screens += 1
        return self._mid_scroll(600)

    async def _ages_on_page(self, hunt: Hunt) -> list[tuple[str, dict, str]]:
        """The videos on the screen with their ages, as the page's own text has them. [] when it lists too few:
        the 4B reads the picture then (10 s a screen; 23 December: on a channel with several videos a day it ran
        out of time a month back)."""
        rows, frame = [], self.ring.newest()
        for _ in range(5):
            frame, self._reading = self.ring.newest() or frame, None
            links = [
                (t, el) for t, el in await self._watch_links(frame) if el["y"] + el["h"] // 2 >= 0.13 * frame.height
            ]  # not behind the bar at the top
            rows = with_ages(links, await self._controls_now(frame) or [], frame.height)
            if self._stopping() or not links and not hunt.by_page or rows and tuple(t for t, *_ in rows) != hunt.titles:
                break
            await self.ring.wait_for(lambda f, seq=frame.seq: f.seq > seq, 0.6)  # the next ones are still loading
        return rows if len(rows) >= 2 else []

    async def _next_screen(self, hunt: Hunt) -> str:
        """Reads the videos on the screen: the one that fits, or on down the page."""
        if self._unwatched and (line := await self._only_unwatched()):
            return line
        if hunt.views:
            return await self._next_with_views(hunt)
        if (
            hunt.age.how == "any"
            and not hunt.nth
            and not hunt.topic
            and hunt.plays
            and not re.search(r"\bshorts?\b", self.task, re.I)
        ):
            frame = self.ring.newest()
            gone = {" ".join(t.casefold().split()) for t in hunt.left}
            links = [(t, el) for t, el in await self._watch_links(frame) if " ".join(t.casefold().split()) not in gone]
            self._log("hunt_links", videos=len(links))
            if self._unwatched and links:
                frame, seen, links = await self._not_watched()
                links = [(t, el) for t, el in links if " ".join(t.casefold().split()) not in gone]
                if not links:
                    return self._on_down(hunt, seen)
            if links and hunt.by:
                controls = await self._controls_now(frame) or []
                links = sorted(links, key=lambda row: not made_by(hunt.by, row[1], controls))
            if links:
                title, el = links[0 if hunt.channel else best_title(hunt.name, [t for t, _ in links])]
                hunt.stage, self._sought = "clicked", title
                self._placed = True  # 26 December: what a card holds was offered instead, and the line "6:04 ..." under the title was clicked
                x, y = el["x"] + min(el["w"] // 2, 200), el["y"] + el["h"] // 2
                return f"click {round(x * 1000 / frame.width)} {round(y * 1000 / frame.height)}"
        rows = await self._ages_on_page(hunt) if not hunt.topic else []  # a topic is told by the pictures
        if self._stopping():
            return ""
        hunt.by_page = bool(rows)
        spots = {t: el for t, el, _ in reversed(rows)}  # of two with one title, the one listed first
        listed = [(t, a) for t, _, a in rows] or await videos_on(
            self.provider, self.ring.newest(), hunt.sorted, *([hunt.topic] if hunt.topic else [])
        )
        about = {(t, a) for t, a, *fits in listed if not hunt.topic or fits and fits[0]}  # going by the pictures
        gone = {" ".join(t.casefold().split()) for t in hunt.left}  # exactly: similar titles are other videos
        listed = [(t, a) for t, a, *_ in listed if " ".join(t.casefold().split()) not in gone]
        self._log("hunt_list", screen=self._screens, videos=len(listed), about=len(about), by_page=hunt.by_page)
        if hunt.age.how == "first" and any(days_old(a) > days_old(listed[0][1]) + 0.01 for _, a in listed):
            return self._hunt_over('Click "Oldest" above the videos, then the first video.')  # not in that order
        if hunt.age.how == "any":
            at = hunt.nth - 1 if hunt.nth else 0 if hunt.channel else best_title(hunt.name, [t for t, _ in listed])
            if at >= len(listed):
                return self._hunt_over("Click the picture of the video that the user wants.")
            listed = [listed[at], *(listed if self._unwatched else [])]
        titles = tuple(t for t, _ in listed)
        if self._unwatched and listed:
            _, seen, new = await self._not_watched()
            old = [t for t in seen if t not in [n for n, _ in new]]
            listed = [row for row in listed if not was_played(row[0], self.played) and not any(row[0] == t if rows else same_title(row[0], t) for t in old)]
            if not listed and hunt.age.how == "any":
                return self._on_down(hunt, titles)
        if hunt.age.how == "any" and not hunt.nth:
            listed = listed[:1]
        self._same_screens = self._same_screens + 1 if titles == hunt.titles else 0
        hunt.titles = titles
        hunt.oldest = max((a for _, a in listed), key=days_old, default=hunt.oldest)
        places = [i for i, row in enumerate(listed) if hunt.age.fits(row[1]) and row in about]
        if hunt.inside and hunt.age.how == "new" and not hunt.target:
            at = self._screens - hunt.searched_at
            # "The BEST Phone of 2026" was turned down on the Videos page. The search shows it too, and there the
            # model said that it is about Nothing. What is that new counts only with the topic in its title.
            back = days_old(hunt.covered) - 0.01 if hunt.covered else 0.0
            hunt.found += [
                (*listed[i], at) for i in places if days_old(listed[i][1]) >= back or in_title(hunt.topic, listed[i][0])
            ]
            if at < SEARCH_SCREENS - 1 and not self._same_screens:
                self._screens += 1
                return self._mid_scroll(600)
            if hunt.found:
                # Several are "1y ago": then the one that has the topic in its title.
                title, _, seen = min(
                    hunt.found, key=lambda row: (round(days_old(row[1]), 2), -in_title(hunt.topic, row[0]))
                )
                hunt.target = title
                if not any(same_title(title, t) for t, _ in listed):
                    self._screens += 1
                    return self._mid_scroll(-600 * max(1, at - seen))
        if hunt.target:
            places = [i for i, (t, _) in enumerate(listed) if same_title(hunt.target, t)]
            places.sort(key=lambda i: listed[i][0] != hunt.target)
        place = places[0] if places else None
        if place is not None and (
            place < len(listed) - 4
            or hunt.by_page  # with its title and its age: not cut off
            or hunt.inside
            or hunt.nearly
            or self._same_screens
            or not self._screens
            and len(listed) < 5
        ):
            title, age = listed[place]
            hunt.stage, self._sought = "over", title
            if hunt.plays and (title in spots or self.eyes is not None):
                frame, el = self.ring.newest(), spots.get(title)
                if spot := (
                    (el["x"] + min(el["w"] // 2, 200), el["y"] + el["h"] // 2)
                    if el
                    else await find(self.eyes, f"the thumbnail of the video {quote(title)}", frame)
                ):
                    if hunt.age.how == "any" or only_plays(self.task):  # "... and how it was created" is the topic
                        hunt.stage = "clicked"
                    return f"click {round(spot[0] * 1000 / frame.width)} {round(spot[1] * 1000 / frame.height)}"
            if hunt.plays or acts_on_it(self.task):
                self.feedback.append(
                    f"The video the user wants is on the screen now: {quote(title)} ({age}). Do not scroll and do not open "
                    "another page. Click its picture now, then do the rest of the task, if there is any."
                )
                return ""
            return f"done {quote(f'Found it: {title} ({age})')}"
        hunt.nearly = place is not None
        passed = (
            hunt.sorted and hunt.age.how in ("is", "max") and listed and days_old(listed[0][1]) > hunt.age.days + 0.01
        )
        # The oldest are listed first and the first is too new: so are all that follow (23 December).
        passed = passed or hunt.ordered and hunt.age.how == "first" and bool(hunt.age.days and listed) and not places
        late = self.clock.now() - self._started > self.cfg.max_seconds - 15
        end = self._same_screens > 1 or self._screens >= SEEK_SCREENS * (2 if hunt.by_page else 1)
        if (
            hunt.sorted and hunt.age.how == "min" and hunt.by_page and not hunt.nearly and not hunt.ordered and not late
            and self._screens >= FAR_SCREENS and days_old(hunt.oldest) < 0.35 * hunt.age.days
        ):  # fmt: skip
            # Hundreds of videos on: YouTube's own button shows the oldest first, and those are old enough.
            hunt.age, hunt.stage, self._same_screens = Age(hunt.age.days, "first"), "order", 0
            self._screens += 1
            return self._mid_scroll(-3000 * self._screens)
        if (
            hunt.topic
            and hunt.handle
            and not hunt.nearly
            and not hunt.inside
            and not late
            and hunt.age.how in ("new", "first", "top")
            and (end or self._screens >= TOPIC_SCREENS)
        ):
            # Too far down, or no picture shows it: YouTube searches the channel for the topic.
            hunt.covered = hunt.oldest if hunt.sorted else ""
            hunt.inside, hunt.sorted, hunt.stage, hunt.looks, hunt.before = True, False, "page", 0, self.ring.newest()
            hunt.titles, hunt.searched_at, self._same_screens = None, self._screens, 0  # `_screens` also gives it turns
            return "open " + quote(channel_videos_about(hunt.handle, hunt.topic))
        if not hunt.nearly and (
            passed or late or end or hunt.inside and self._screens >= hunt.searched_at + SEARCH_SCREENS
        ):
            hunt.stage = "over"
            return f"say {quote(self._none_fits(hunt))}"
        self._screens += 1
        # Far from old enough: nothing is missed by going faster, as all that follow are older.
        fast = hunt.sorted and hunt.age.how == "min" and not hunt.nearly and days_old(hunt.oldest) < 0.6 * hunt.age.days
        return self._mid_scroll(1800 if fast else NEARLY_PX if hunt.nearly else 600)

    async def _seek(self, frame: Frame) -> str:
        """ "Scroll down and find me ...": looks for it on every screen, and
        writes the next line itself. "" when the model is to write it. A 4B that
        plans copies its last scroll and goes past what it looks for."""
        if self._sought and self._ran and self._ran[-1].verb in CLICKS and getattr(self.ring, "changes", 0) > self._ran_changes[-1]:
            # Looking for it again, it scrolled on and clicked into the video that played.
            self.feedback.append(
                f"{quote(self._sought)} was found and clicked, and the screen changed. Do not scroll and do not click it "
                'again. If the screenshot shows it open or playing and nothing else is left, reply with only done "summary".'
            )
        if (
            self._sought
            or self.cfg.dry_run
            or self.cfg.guide
            or not getattr(self.provider, "brief", False)
            or self.space != NORM1000
            or not scrolls_to_find(self.task)
        ):
            return ""
        last = self._ran[-1] if self._ran else None
        found_bar, self._found_bar = self._found_bar, False
        if last is None and not page_is_here(self.task) or last is not None and last.verb != "scroll" and not found_bar:
            return ""
        if last is None and is_browser(self.frontmost_app()) and (words := words_on_page(self.task)):
            # The browser finds a name on the whole page at once (cmd+f): five
            # screens took a 4B 18 s. Not there: the screens, as before.
            self._found_bar = True
            self._screens += 1
            return f"press cmd+f\ntype {quote(words)}\nwait 400\npress escape"
        if found_bar:
            last = None
        if last is not None and getattr(self.ring, "changes", 0) <= self._ran_changes[-1]:
            self._same_screens += 1
        else:
            self._same_screens = 0
            self._sought = await find_on_page(self.provider, frame, self.task)
            self._log("seek", screen=self._screens, found=bool(self._sought))
        if self._sought and acts_on_it(self.task):
            self.feedback.append(
                f"What the user is looking for is on the screen now: {quote(self._sought)}. Do not scroll any further. "
                "Do the rest of the task with it now."
            )
            return ""
        if self._sought:
            return f"done {quote('Found it: ' + self._sought)}"
        if self._same_screens > 1 or self._screens >= SEEK_SCREENS:
            where = "to the end of the page" if self._same_screens > 1 else f"through {self._screens} screens"
            return f"say {quote(f'I scrolled {where} and did not find it.')}"
        self._screens += 1
        up = last.args["dy"] < 0 if last else re.search(r"\bscroll\w* (?:back )?up\b", self.task, re.I)
        x, y = (last.args["x"], last.args["y"]) if last else (frame.width // 2, frame.height // 2)
        return f"scroll {round(x * 1000 / frame.width)} {round(y * 1000 / frame.height)} 0 {-SEEK_SCROLL if up else SEEK_SCROLL}"

    def _unread(self, line: Rejected) -> None:
        """A line of the reply that is no command; the session says so in its log."""

    async def _read_answer(self, frame: Frame) -> None:
        """The page a look-up opened is on the screen: its answer is written
        from the page, before the model goes on to another search."""
        if (
            self._page_answer
            or not self._links
            or chat_with(self.task)
            or not looks_up(self.task)
            or self.cfg.guide
            or not getattr(self.provider, "brief", False)
            or not is_browser(self.frontmost_app())
            or blank_page(frame, self._on_view(frame))
        ):
            return
        # "Those classes" are in the answer before, when this follows up on it.
        before = next((h for h in self.hints if "Earlier tasks" in h), "") if FOLLOWS_UP in self.hints else ""
        self._page_answer = await answer_from_page(self.provider, frame, self.task, before)
        self._log("answer_from_page", found=bool(self._page_answer))
        if self._page_answer:
            self.feedback = [
                "The page answers it. Write only these two lines, exactly: "
                f'answer {quote(self._page_answer)} and done "answered"'
            ]

    def _copy_is_in(self) -> str | None:
        """What to say when the whole task was to put a text from the screen
        into a note, and it was just typed there. A 4B that looks again makes
        a second, empty note (18 December)."""
        if not self._copied or self.cfg.dry_run or len(self._ran) < 2 or not only_copies(self.task):
            return None
        new, last = self._ran[-2], self._ran[-1]
        ok = last.verb == "type" and self._copied in last.args["text"] and new.as_written == "press cmd+n"
        return "Saved in a new note" if ok else None

    async def _check_chat(self, frame: Frame) -> None:
        """Whose conversation is open, before a message goes into it: after
        the click on the person, and when a message was held back because
        nobody clicked them, though theirs may be the one that is open."""
        # What they want is in their message, and theirs may be open already.
        look = (
            not self._chat_looked
            and not self._reply
            and getattr(self.provider, "brief", False)
            and self.frontmost_app() == "Messages"
            and asks_us(self.task)
            and bool(chat_with(self.task))
        )
        if self._in_chat:
            self._say_want(chat_with(self.task))
        if self._in_chat or not (self._held_message or self._chat_clicked or look) or is_browser(self.frontmost_app()):
            return
        if self._chat_find in ("picked", "over") and not self._chat_clicked:
            return  # their conversation is about to be clicked, or there is none: looked at in vain (22 December, 4 s)
        self._chat_looked = True
        line, self._held_message = self._held_message, ""
        clicked, self._chat_clicked = self._chat_clicked, False
        who = chat_with(self.task)
        # The small pointing model reads it in a moment; the planner's model
        # looks again when that name is another one.
        # The window's own title comes before both: 22 December, the 2B read "Nora" in the search field, and
        # another conversation was open.
        # With the surname, when the request has one: "Nora Jones" is not the Nora Smith that was meant.
        meant = self._chat_pick[0] or search_name(self.task, who)
        if title := await self._chat_title(meant, 2.0 if clicked else 0.0):
            ok = is_their_chat(meant, title)
        else:
            seen = await open_chat(self.eyes, frame) if self.eyes else ""
            if not (seen and is_their_chat(meant, seen)):
                seen = await open_chat(self.provider, frame) or seen
            ok = is_their_chat(meant, seen) if seen else clicked and (bool(self._chat_pick[0]) or meant == who)
        self._log("chat_open", who=who, ok=ok, by="title" if title else "picture")
        if not ok:
            if line:
                # Kept: the page its facts came from is gone.
                self._held_message = line
                self.feedback = [f for f in self.feedback if line not in f]
                self.feedback.append(
                    f'Another conversation is open. Now only click {meant} in the list on the left, with label "{meant}". '
                    f"The message is ready for after that: {line}"
                )
            elif clicked:
                self.feedback = [f for f in self.feedback if not f.startswith("You clicked ")]
                self.feedback.append(
                    f"That click did not open {meant}'s conversation: another one is open. Find {meant} in the list on the "
                    f'left, or click Search and type the name, and click it, with label "{meant}".'
                )
            return
        self._in_chat = True
        if not line:
            if getattr(self.provider, "brief", False) and asks_us(self.task) and not self._want:
                self._reading = None  # what was read before may be of the conversation that was open then
                self._want = await what_they_want(self.provider, frame, who, last_message(await self._controls_now(frame)), self.home_state)
                self._log("they_want", who=who, want=self._want)
                self._say_want(who)
            return
        self.feedback = [f for f in self.feedback if line not in f]
        self.feedback.append(
            f"{who}'s conversation is open now, so the message may be sent. Write these two lines: {line} and press return"
        )

    async def _app_state(self, frame: Frame) -> str:
        """Element names and values for a step_done question, so a decider
        can read the result label instead of only squinting at pixels."""
        if self.elements is None:
            return ""
        # Never wait here (a decision is on the critical path) and never use a
        # table read before this frame: its values could contradict the image.
        table = self.elements.for_frame(frame.width, frame.height)
        state = table.state_text() if table and table.frame_seq >= frame.seq else ""
        return f"\nApp state from accessibility (untrusted app text): {state}" if state else ""

    def frontmost_app(self) -> str | None:
        """The frontmost app's name, when the client reports it (None: unknown)."""
        return None

    def notes_app(self) -> str | None:
        """The app whose notes this turn may see (None: no notes)."""
        return self.frontmost_app()

    def _app_check(self) -> str | None:
        """After `open "X"`: why the screen does not show X in front, or None.
        Unknown (no report, dry run) is None: step_done still judges the frame.
        Only where `open` activates the app (Drive). Background opens it
        without bringing it forward, so another app in front is normal there."""
        if self._opened is None or self.cfg.dry_run or self.cfg.background:
            return None
        front = self.frontmost_app()
        if not front or same_app(self._opened, front):
            return None
        return f'"{self._opened}" is not in front (the frontmost app is "{front}")'

    async def _comes_to_front(self) -> str | None:
        """Keys written right after `open "X"` wait until X is in front, or
        they reach the app used before it. Why it is not, or None."""
        until = time.monotonic() + FRONT_WAIT_S
        waited = False
        while self._app_check() and time.monotonic() < until and not self._stopping():
            waited = True
            await asyncio.sleep(0.05)
        if waited:
            await asyncio.sleep(FRONT_SETTLE_S)  # in front, but its window may not take keys yet
        return self._app_check()

    async def _early_done(self) -> float | None:
        """step_done about the whole task on the settled frame."""
        frame = self.ring.newest()
        if frame is None:
            return None
        if self._app_check():
            return 0.0
        answers = await self._decide(
            [dq.step_done()],
            text=f"Task: {self.task}\nExpected effect: everything the task asks for is complete."
            + await self._app_state(frame),
            images=[frame],
        )
        if not answers or answers[0].probability is None:
            return None
        self.print(f"early step_done p={answers[0].probability:.2f} ({answers[0].latency_ms:.0f} ms)")
        return answers[0].probability

    async def _verify_done(self, summary: str) -> float | None:
        # The caller settled: the done turn may have acted, judge the frame that shows it.
        if why := self._app_check():
            self.print(f"done refused: {why}")
            self._log("done_check", ok=False, reason=why)
            self.feedback.append(f"You wrote done, but {why}. Check the screen and continue, or say what went wrong.")
            return 0.0
        frame = self.ring.newest()
        if frame is None:
            return None
        answers = await self._decide(
            [dq.step_done()],
            text=f"Task: {self.task}\nExpected effect: {summary}" + await self._app_state(frame),
            images=[frame],
        )
        if not answers or answers[0].probability is None:
            return None
        p = answers[0].probability
        self.print(f"step_done p={p:.2f} ({answers[0].backend}, {answers[0].latency_ms:.0f} ms)")
        return p

    # -------------------------------------------------------------------- run
    async def run(self, task: str) -> RunResult:
        """Run a task. Held keys and buttons are released however it ends,
        including a cancel (user stop, session closed) or an unexpected error."""
        try:
            return await self._run(task)
        except BaseException:
            for w in self._watchers:
                w.cancel()
            self._watchers = []
            await self._let_go_bounded("run ended with an error or a cancel")
            released = self.executor.release_all()
            if released:
                self.print(f"released held input: {' '.join(e.describe() for e in released)}")
            raise

    async def _run(self, task: str) -> RunResult:
        plain = without_the_wish(task) if getattr(self.provider, "brief", False) and not self.cfg.guide else ""
        self.task, self._unwatched, self._chip, self._blank = plain or task, bool(plain), None, set()
        start = self._started = self.clock.now()
        if self.tasks.active() is None:
            if self.note_task_id is None:
                self.tasks.add(task, activate=True)
            else:
                # Another CLI job may have taken and released the active slot.
                self.tasks.activate(self.note_task_id)
        first = await self.ring.wait_first()
        if first is None:
            return RunResult("error", error="no picture of the screen came, after several new tries. "
                             "Is Tantis allowed under Screen & System Audio Recording in System Settings?")
        utterance = self.transcript[-1] if self.transcript else task
        await self.ground_target(utterance, self.ring.newest() or first)
        result = RunResult("max_turns")
        turn = 0
        while turn < self.cfg.max_turns + self._screens:
            if self.killswitch.stopped:
                result.status = "stopped"
                result.summary = self.killswitch.reason or "stopped"
                break
            if self.clock.now() - start > self.cfg.max_seconds:
                result.status = "timeout"
                break
            if self.interrupted.is_set():
                await self._let_go_before_exit("interrupted")
                released = self.executor.release_all()
                if released:
                    self.print(f"released held input: {' '.join(e.describe() for e in released)}")
                self.print("interrupted: waiting for the user to be idle for 1.5 s")
                while self.user_idle and self.user_idle() < 1.5 and not self.killswitch.stopped:
                    await asyncio.sleep(0.1)
                self.interrupted.clear()
                self._typed.clear()  # they may have removed the text themselves
                self._created = None
                self._carried = False  # tabs the run opened stay open: _links is kept
                self._clicks.clear()
                self.feedback.append("The user interrupted; re-check the screen before acting.")
            turn += 1
            early = None
            if (
                self._turn_mutated
                and not self._refused_turn  # let the planner act on the refusal before judging completion
                and not self._stroke_capped  # a drawing cut at the stroke limit is not finished
                and self.cfg.early_done_threshold is not None
                and self.decider is not None
                and not self.cfg.dry_run
                and not page_about(self.task)  # the results are not the page; code goes on to one and says so
            ):
                # Overlap: the planner starts on the same frame while step_done
                # judges it; the planner's commands wait for the answer.
                self._hold = asyncio.Event()
                early = asyncio.create_task(self._early_done())
            self._turn_mutated = False
            self._inspected = self._showed = self._refused_turn = self._said_no = False
            self._turn_strokes = self._stroke_points = 0
            self._stroke_capped = False
            self._turn_verbs = set()
            self._answered = False
            self._turn_actions, self._repeat_blocked, self._retyped, self._remade = [], [], [], []
            self._reopened, self._reselected, self._redeleted = [], [], []
            self._prev_reclicked, self._reclicked = self._reclicked, []
            self._skip_lines.clear()
            self._looping = False
            self._turn_no = turn
            changes0 = getattr(self.ring, "changes", None)
            self._model_failed = False
            turn_task = asyncio.create_task(self._turn(turn))
            if early is not None:
                try:
                    p = await early
                except BaseException:
                    turn_task.cancel()
                    await asyncio.gather(turn_task, return_exceptions=True)
                    raise
                if p is not None and p >= self.cfg.early_done_threshold:
                    turn_task.cancel()
                    await asyncio.gather(turn_task, return_exceptions=True)
                    self._hold = None
                    self._log("early_done", turn=turn, p=p)
                    result.status, result.verified_p = "done", p
                    result.summary = f"verified complete by step_done (p={p:.2f}) without another planner turn"
                    turn -= 1  # that planner turn was abandoned before it acted
                    break
                self._hold.set()
                self._hold = None
            try:
                n, stopped = await turn_task
            except Exception as exc:
                result.status, result.error = "error", error_text(exc)
                if self._model_failed:
                    result.failed_model = str(getattr(self.provider, "name", "") or "the model")[:80]
                break
            result.commands += n
            if self.killswitch.stopped:  # also when a line stopped it after the stream ended
                result.status, result.summary = "stopped", self.killswitch.reason or "stopped"
                break
            if self.cfg.guide and self._showed and (self._done_summary is not None or not self._inspected):
                # Answered (or nothing more to look at): the user acts next.
                # Nothing changed on screen, so there is nothing to verify.
                # A turn whose lines were all refused gets another turn, with
                # the refusals as feedback.
                result.status = "done"
                result.summary = self._done_summary or " ".join(self.said[-2:]) or "answered"
                break
            if self._answered and (
                self.revising or wants_answer(self.task) or is_chat(self.task) or self.said.count(self.answer) > 1
            ):
                # The words the user asked for are on screen: nothing to check
                # there, and another turn would only answer again. 20 December:
                # the 4B wrote the same answer four turns in a row.
                result.status, result.summary = "done", self._done_summary or "answered"
                break
            if self._done_summary is None and self._asked():
                # The model needs the user (the prompt says: use say). Another
                # turn would only ask again on the same screen; the user
                # answers with a new request.
                result.status, result.summary = "asked", self.said[-1]
                self._log("asked", turn=turn, said=self.said[-1])
                break
            if self._done_summary is not None and self._unanswered() and turn < self.cfg.max_turns:
                self._asked_for_answer = True
                self._done_summary = None
                self._log("no_answer", turn=turn)
                self.feedback.append(
                    "You wrote done, but the user has not seen an answer: they cannot read your notes. Now write the "
                    'whole answer with answer "...", then done "answered". Do not click or type anything.'
                )
                continue
            if self._done_summary is not None:
                summary = self._done_summary
                acted = self._last_mutating_cmd is not None
                by_code = self._result is not None and self._result.about  # "a website about X": code looked at the page itself
                if not by_code and (left := await self._only_results()):
                    # 28 December: "Done", with nothing but Google's results open.
                    self._log("done_check", ok=False, reason="only a page of results is in front")
                    self.feedback.append(f"You wrote done, but only a page of search results is open. Open one of the results that is about {left}, then write done.")
                    if turn < self.cfg.max_turns:
                        self._done_summary = None
                        continue
                    result.status, result.summary = "unverified", f"Only the search for {left} is open, no page about it"
                    result.error = "model said done with only a page of results in front (no turns left)"
                    break
                if not by_code and (first := await self._nothing_searched()):
                    # 28 December, 23:12: "found an ARRI microfiber cloth", with Google's empty front page in front.
                    self._log("done_check", ok=False, reason="only a search engine's front page is in front")
                    self.feedback.append(f"You wrote done, but nothing was searched for: the page in front is the empty front page of a search engine. Do not click or type there. Write only: open {quote(first)}")
                    if turn < self.cfg.max_turns:
                        self._done_summary = None
                        continue
                    result.status, result.summary = "unverified", "I did not find it: only the front page of the search engine is open"
                    result.error = "model said done on a search engine's front page (no turns left)"
                    break
                if not by_code and (self.cfg.verify_done or acted) and await self._settle():
                    # The done turn's own action changed nothing on screen
                    # (public #624): that is not done, whatever the summary says.
                    self.print("done refused: the last action changed nothing on screen")
                    self._log("done_check", ok=False, reason="no visible change after the last action")
                    self.feedback.append(
                        "You wrote done, but your last action changed nothing on screen, so it did not take "
                        "effect. If the task was already complete before it, reply with done alone; "
                        "otherwise try another way."
                    )
                    if self._after_repeat(changes0, result):
                        break
                    if turn < self.cfg.max_turns:
                        self._done_summary = None
                        continue
                    result.status, result.summary = "unverified", summary
                    result.error = "model said done but its last action changed nothing on screen (no turns left)"
                    break
                # Code's own done after "a website about X": doubted, the model went on by itself (to sony.com).
                check = self.cfg.verify_done and not by_code
                p = await self._verify_done(summary) if check else None
                result.verified_p = p
                if check and not self.cfg.dry_run and p is None:
                    # The action may have succeeded. A missing verdict is no reason to repeat it.
                    result.status, result.summary = "unverified", summary
                    result.error = "model said done but step_done returned no verdict"
                    break
                if p is not None and p < self.cfg.done_threshold:
                    # Verification already waited for the screen. Count this
                    # attempt before a retry, including a skipped last turn.
                    if not self.cfg.dry_run and self._after_repeat(changes0, result):
                        break
                    if not self.cfg.dry_run and turn < self.cfg.max_turns:
                        self.print(f"not done yet: step_done p={p:.2f} < {self.cfg.done_threshold}, continuing")
                        self.feedback.append(
                            f"Verifier thinks the task is not done yet (p={p:.2f}). Check the screen and continue."
                        )
                        self._done_summary = None
                        continue
                    why = "dry-run: the screen never changes" if self.cfg.dry_run else "no turns left"
                    result.status = "unverified"
                    result.summary = summary
                    result.error = (
                        f"model said done but step_done p={p:.2f} < {self.cfg.done_threshold} "
                        f"(the latest screenshot does not show the claimed effect; {why})"
                    )
                    break
                result.status, result.summary = "done", summary
                break
            # Let the screen react before the next observation.
            await self._settle()
            await self._page_shows()
            if (what := self._selected_all() or self._search_is_in() or self._copy_is_in()) is not None:
                result.status, result.summary = "done", what
                break
            if self._after_repeat(changes0, result):
                break
        result.turns = turn
        # Clocks still waiting for a screen change are not worth waiting for.
        for w in self._watchers:
            w.cancel()
        await asyncio.gather(*self._watchers, return_exceptions=True)
        self._watchers = []
        await self._let_go_before_exit(f"run ended: {result.status}")
        released = self.executor.release_all()
        if released:
            self.print(f"released held input: {' '.join(e.describe() for e in released)}")
        result.timings = self.timings
        for t in self.timings:
            self._log("timing", **t.to_dict())
        self._log(
            "run_done",
            status=result.status,
            summary=result.summary,
            turns=turn,
            commands=result.commands,
            error=result.error,
        )
        return result


def timing_table(timings: list[ActionTiming]) -> str:
    cols = ["observation", "transport", "inference", "line", "dispatch", "app_response", "feedback", "total"]
    short = ["obs", "net", "inf", "line", "disp", "app", "fb", "total"]
    head = f"{'#':>5}  {'command':<34}" + "".join(f"{s:>7}" for s in short)
    rows = [head, "-" * len(head)]
    for t in timings:
        c = t.clocks()
        cells = "".join(f"{'-' if c[k] is None else f'{c[k]:.0f}':>7}" for k in cols)
        cmd = t.command if len(t.command) <= 34 else t.command[:31] + "..."
        rows.append(f"{t.turn}.{t.index:<3}  {cmd:<34}{cells}")
    return "\n".join(rows)
